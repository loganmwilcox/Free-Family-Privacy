from copy import deepcopy
from datetime import date

from app import backlog
from app.workflows import assisted
from tools import route_audit

SEARCH = {
    "clustrmaps",
    "intelius",
    "thatsthem",
    "beenverified",
    "optery-21234",
    "familytreenow",
    "fastpeoplesearch",
    "mylife",
    "peoplefinders",
    "optery-21212",
    "spokeo",
    "truepeoplesearch",
    "usphonebook",
    "whitepages",
}
FORMS = {
    "clustrmaps",
    "thatsthem",
    "optery-21234",
    "fastpeoplesearch",
    "peoplefinders",
    "optery-21212",
    "usphonebook",
}


def test_product_baseline_and_action_gaps(monkeypatch):
    describe = assisted.describe
    monkeypatch.setattr(assisted, "describe", lambda b: describe(b, date(2026, 12, 22)))
    report = backlog.inventory()
    assert report["sample"] == dict(
        date="2026-12-22", rendered=3, inaccessible=17, in_scope=11, conflicts=1, no_match=4, held=1
    )
    assert report["held"][0]["broker"] == "radaris"
    products = route_audit.index({"backlog": report})
    assert set(next(iter(products["optery-21237"]["scope_conflicts"].values()))) == {
        "delistd-mississippi-tornado-alley-llc"
    }
    assert products["intelius"]["program"] == "verification_email"
    assert products["optery-22236"]["sample"] == "listing_and_email"
    assert products["optery-21374"]["sample"] == "alternative_searches"
    assert report["v2_operations"] == 3 and not report["owner_qualified_revisions"]
    assert report["inspection_contracts"] == 6 and report["request_pilots"] == 2
    assert {k for k, p in products.items() if p["inspection"]} == {
        "peoplefinders",
        "spokeo",
        "fastpeoplesearch",
        "usphonebook",
        "thatsthem",
        "whitepages",
    }
    for site in ("peoplefinders", "spokeo"):
        assert products[site]["program"] == "request"
        assert not products[site]["live_qualified"]
    assert not any(p["approved_fallback"] for p in products.values())
    assert [d["rank"] for d in report["destinations"]] == list(range(1, 180))
    assert all(d["affected_products"] == len(d["products"]) for d in report["destinations"])
    assert products["spokeo"]["steps"] == ["discovery", "research"]
    assert products["optery-21232"]["steps"] == []
    check_capabilities(products)


def check_capabilities(products):
    for capability, required in (
        ("research", SEARCH),
        ("discovery", SEARCH),
        ("helper", FORMS),
        ("agent_form", FORMS),
    ):
        actual = {k for k, p in products.items() if capability in p["steps"]}
        assert required <= actual, f"Review {capability} loss for {required - actual}"


def test_drift_in_one_product_cannot_hide_behind_new_coverage(monkeypatch):
    describe = assisted.describe
    monkeypatch.setattr(assisted, "describe", lambda b: describe(b, date(2026, 12, 22)))
    before = {"backlog": backlog.inventory()}
    after = deepcopy(before)
    assert route_audit.compare(before, after) == []
    for group in after["backlog"]["destinations"]:
        for product in group["products"]:
            if product["broker"] == "spokeo":
                product["steps"].remove("discovery")
            if product["broker"] == "optery-21232":
                product["steps"].append("discovery")
            if product["broker"] == "usphonebook":
                product["mail_candidates"] = ["changed"]
            if product["broker"] == "peoplefinders":
                product["active_revision"] = False
                product["inspection"] = None
                # Exercise expiry even after the calendar has passed the real review.
                for item in before["backlog"]["destinations"]:
                    for prior in item["products"]:
                        if prior["broker"] == "peoplefinders":
                            prior["active_revision"] = True
    diff = {p["broker"]: p for p in route_audit.compare(before, after)}
    assert set(diff) == {"spokeo", "optery-21232", "usphonebook", "peoplefinders"}
    assert diff["peoplefinders"]["lost"] == ["active_revision", "inspection"]
    assert diff["peoplefinders"]["quarantine"]
    assert diff["spokeo"]["lost"] == ["discovery"]
    assert diff["usphonebook"]["quarantine"]
    assert not diff["optery-21232"]["lost"]


def test_second_stage_public_health_facts_only():
    from tools.health_diff import Reading, Snapshot, compare

    base = Reading(
        site="first",
        on=date(2026, 12, 22),
        source="1" * 64,
        state="available",
        destination="2" * 64,
    )
    other = base.model_copy(update={"site": "second"})
    initial = Snapshot(rows=[base, other])

    def diff(**facts):
        seen = base.model_copy(update=dict(source="3" * 64, **facts))
        return compare(initial, Snapshot(rows=[other, seen]))

    assert diff() == diff(advisory="4" * 64) == []
    for key in ("recipient", "mx", "controls", "agreement", "receipt", "redirect", "destination"):
        assert diff(**{key: "5" * 64}) == [
            dict(site="first", reason="quarantine", fields=[key], before="1" * 64, after="3" * 64)
        ]
    for failure in ("provider_down", "network_error", "restricted"):
        assert diff(state=failure, destination=None)[0]["reason"] == "inconclusive"
    assert diff(on=date(2026, 12, 21))[0]["reason"] == "inconclusive"
    assert compare(initial, Snapshot(rows=[other]))[0]["fields"] == ["missing"]
