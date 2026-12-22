import pytest

from app.matching import match


@pytest.fixture
def fields():
    return [
        {"kind": k, "value": v, "discover": True}
        for k, v in {
            "first_name": "Avery",
            "last_name": "Bennett",
            "email": "avery@example.test",
            "phone": "+1 202-555-0173",
            "alias": "Avery Lake",
            "address": "100 Example Lane",
            "city": "Testville",
            "state": "TN",
            "birth_date": "1985-04-02",
        }.items()
    ]


PERSON = {"name": "Avery Bennett", "email": "avery@example.test", "birth_year": "1985"}


@pytest.mark.parametrize(
    ("row", "status"),
    [
        (PERSON, "confirmed"),
        ({**PERSON, "name": "  AVERY   lake "}, "confirmed"),
        (
            {"name": "Avery Bennett", "phone": "2025550173", "address": "100 example lane"},
            "possible",
        ),
        (
            {"name": "Avery Bennett", "phone": "2025550173", "birth_year": "1985"},
            "confirmed",
        ),
        ({**PERSON, "name": "Avery Bennet"}, "possible"),
        ({"name": "Avery Bennett"}, "possible"),
        ({"name": "Avery Bennett", "city": "Testville", "state": "TN"}, "possible"),
        ({"name": "Avery Bennett", "address": "100 Example Lane"}, "possible"),
        ({"name": "Jordan Bennett", "address": "100 Example Lane"}, "rejected"),
        ({**PERSON, "email": "jordan@example.test"}, "rejected"),
        ({**PERSON, "birth_year": "1987"}, "rejected"),
        ({**PERSON, "phone": "202-555-0155"}, "rejected"),
        ({**PERSON, "year": "unknown"}, "rejected"),
    ],
)
def test_multi_signal_policy(fields, row, status):
    result = match(fields, row)
    assert result.status == status
    assert "@" not in repr(result)


def test_discovery_permissions_and_time_intervals(fields):
    for f in fields:
        if f["kind"] in {"birth_date", "phone"}:
            f["discover"] = False
    assert match(fields, PERSON).status == "possible"
    fields.append(
        {
            "kind": "address",
            "value": "12 Former Street",
            "from_year": 2010,
            "to_year": 2017,
            "discover": True,
        }
    )
    row = dict(PERSON, year=2014, address="12 Former Street")
    result = match(fields, row)
    assert result.status == "confirmed"
    assert "historical_address" in result.signals
    assert match(fields, dict(row, year=2022)).conflicts == ("address_period",)


def test_recombined_former_name_is_only_a_hint(fields):
    fields.append({"kind": "previous_last_name", "value": "Rivers", "discover": True})
    result = match(fields, {**PERSON, "name": "Avery Rivers"})
    assert result.status == "possible"
    assert "inferred_former_name" in result.signals
    fields.append({"kind": "previous_name", "value": "Avery Rivers", "discover": True})
    assert match(fields, {**PERSON, "name": "Avery Rivers"}).status == "confirmed"


def test_malformed_candidates_are_rejected_without_truncation(fields):
    assert match(fields, {**PERSON, "birth_year": "1985?"}).status == "rejected"
    assert match(fields, {**PERSON, "name": "Avery Bennett" + " " * 513}).status == "rejected"


def test_listed_birth_year_the_vault_cannot_check_never_confirms(fields):
    """A parent and adult child can share a name, home address and landline."""
    relative = {
        "name": "Avery Bennett",
        "phone": "2025550173",
        "address": "100 Example Lane",
        "birth_year": "1958",
    }
    assert match(fields, relative).status == "rejected"
    unknown = [f for f in fields if f["kind"] != "birth_date"]
    result = match(unknown, relative)
    assert result.status == "possible" and "birth_year_unchecked" in result.signals
    known = {**relative, "email": "avery@example.test"}
    assert match(unknown, known).status == "confirmed"  # An email address is personal.
    del relative["birth_year"]
    assert match(unknown, relative).status == "possible"


def test_no_year_does_not_join_incompatible_eras(fields):
    fields.extend(
        [
            dict(kind="previous_name", value="Avery Rivers", discover=True, to_year=2011),
            dict(kind="address", value="2 New Street", discover=True, from_year=2020),
        ]
    )
    row = dict(PERSON, name="Avery Rivers", address="2 New Street")
    assert match(fields, row).status != "confirmed"
    fields[-1]["from_year"] = 2011
    assert match(fields, row).status == "confirmed"
