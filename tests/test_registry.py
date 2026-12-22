"""Every catalog assertion is about local metadata, never broker operation."""

import csv
import io
import json
from collections import Counter

import pytest

from app import registry
from app.config import settings


def test_pinned_inventory_reconciliation_and_maturity():
    records = registry.load_catalog()
    report = registry.coverage(records)
    assert len(records) == len({r["id"] for r in records}) == 2161
    assert report["tiers"] == {
        "Core": 162,
        "Extended": 179,
        "Ultimate": 80,
        "Expanded Reach": 227,
        "Custom Removals": 303,
        "Additional": 1209,
        "Historical": 1,
    }
    assert report["sources"] == {
        "optery": 942,
        "delistd": 1455,
        "historical": 2,
        "reconstruction": 10,
        "cppa-2026": 42,
        "company": 1,
    }
    assert report["capabilities"]["researched"] == 40
    for field in set(registry.CAPABILITIES) - {"cataloged", "researched", "unsupported"}:
        assert report["capabilities"][field] == 0
    assert all(r["sources"] and r["contact_status"] == "quarantined" for r in records)
    assert len([r for r in records if r.get("pilot")]) == 23
    for record in records:
        if record["domains"]:
            assert registry.reconcile(record["name"], record["domains"][0]) == record["id"]


def test_reviewed_pilots_and_ownership_do_not_grant_authority():
    for broker in (
        "intelius",
        "ussearch",
        "fastpeoplesearch",
        "usphonebook",
        "spokeo",
        "thatsthem",
    ):
        row = registry.pilot(broker)
        assert row["instructions"] and row["researched"] and not row["removal_supported"]
        for sibling in row["same_filing"]:
            assert sibling != broker
            assert registry.pilot(sibling)["parent"] == row["parent"]
    assert "whitepages" in registry.pilot("411-com")["possible_shared_route"]
    assert registry.pilot("411-com")["parent"] is None
    assert "route" in registry.pilot("whitepages")["conflicts"]
    assert registry.pilot("whitepages")["opt_out_url"] is None
    assert registry.pilot("clustrmaps")["opt_out_url"] is None
    for key in ("unpan", "leadocean"):
        row = registry.pilot(key)
        assert row["domains"] and row["confidence"] == "secondary_review"
        assert not row["contact_validated"] and not row["opt_out_url"]
    assert registry.pilot("missing") is None


def test_strict_match_and_disambiguation():
    assert registry.reconcile("US Search") == "ussearch"
    assert (
        registry.reconcile("Instant Checkmate", "HTTPS://WWW.INSTANTCHECKMATE.COM/")
        == "instantcheckmate"
    )
    assert registry.reconcile("ZoomInfo Technologies, LLC", "zoominfo.com") == "zoominfo"
    assert registry.reconcile("ZoomInfo", "thatsthem.com") is None
    assert registry.reconcile("ZoomInfo", "zoominfo.com.invalid") is None
    assert registry.reconcile("ZoomInfo", "https://zoominfo.com@spokeo.com/") is None
    assert registry.reconcile("ZoomInfo", "127.0.0.1") is None
    assert registry.reconcile("", "dnb.com") is None
    assert registry.reconcile("Search Quarry") is None
    assert registry.reconcile("InMobi", "inmobi.com") != registry.reconcile(
        "InMobi", "trufactor.io"
    )
    assert registry.reconcile("Radaris Germany") != registry.reconcile("Radaris")
    assert registry.reconcile("", "") is None


def test_full_public_csv_replay_idempotent():
    # Generate the documented public directory schema from the pinned projection.
    content = io.StringIO()
    writer = csv.writer(content)
    writer.writerow(["title", "website", "optery_support_tier", "is_expanded_reach", "type"])
    for row in registry._read("optery.jsonl"):
        expanded = row["tier"] == "Expanded Reach"
        writer.writerow(
            [
                row["name"],
                "https://www." + row["domain"],
                "Core" if expanded else row["tier"],
                expanded,
                row["category"],
            ]
        )
    data = content.getvalue().encode("utf-8-sig")
    first = registry.import_csv(data)
    assert first == registry.import_csv(data)
    assert len(first) == 942
    assert all(any(s.startswith("optery:") for s in r["sources"]) for r in first)
    assert [r["name"] for r in first if "tier" in r["conflicts"]] == ["Weekday"]


def test_standard_reconstruction_and_original_inventory_headers():
    records = registry.load_catalog()
    standard = [
        r for r in records if r["tier"] in {"Core", "Extended", "Ultimate", "Expanded Reach"}
    ]
    assert len(standard) == 648
    assert registry.coverage(standard)["standard_leads"] == {
        "https": 405,
        "policy_review": 9,
        "email_only": 206,
        "http_blocked": 14,
        "unresolved": 12,
        "guide_only": 2,
    }
    rows = registry.import_csv(
        b"Wave,Broker,Working group,Category hint,Website,Listed URL,Dispatch\n3,Weekday,Expanded Reach,B2B Lead Generation,weekday.works,,Enabled\n0,UNPAN,Ultimate,People Search Site,,,Enabled"
    )
    assert {r["name"] for r in rows} == {"Weekday", "UNPAN"}
    for r in rows:
        assert r["claims"][-1]["tier"] == r["tier"]
        assert r["claims"][-1]["wave"] in {0, 3}
        assert not r["automated"]
    assert registry.reconcile("Customers.ai") == registry.reconcile("MobileMonkey, Inc")
    assert registry.reconcile("", "leadfeeder.com") is None


def test_repeated_rows_candidates_and_overlay_isolation(tmp_path, monkeypatch):
    data = b"""Broker Name,Website,Tier,Is Expanded Reach,Opt Out URL,Email,automated,contact_validated,id
SYNTHETIC Site,HTTPS://WWW.SYNTHETIC.TEST/,Core,true,https://synthetic.test/optout,secret@example.test,true,true,whitepages
Synthetic Site,synthetic.test,Ultimate,,javascript:alert(1),,,,
Spokeo,spokeo.com,Ultimate,,https://unrelated.test/claim,,true,true,other
"""
    overlay = registry.import_csv(data)
    assert len(overlay) == 2
    assert registry.reconciliation_report(overlay) == {
        "rows": 3,
        "unique_ids": 2,
        "matched_existing": 1,
        "new_candidates": 1,
        "repeated_ids": 1,
        "tier_disagreements": 2,
        "waves": {},
        "omitted_routes": 1,
    }
    local, spokeo = overlay
    assert local["id"].startswith("local-")
    assert local["tier"] == "Expanded Reach" and "tier" in local["conflicts"]
    assert len(local["claims"]) == 2
    assert not local["opt_out_url"] and local["claims"][1]["route_omitted"]
    assert "secret@example.test" not in json.dumps(local) and "javascript" not in json.dumps(local)
    assert spokeo["id"] == "spokeo" and spokeo["tier"] == "Core"
    assert spokeo["opt_out_url"] is None and "route" in spokeo["conflicts"]
    assert registry.get_broker("spokeo")["opt_out_url"] is not None
    assert not any(r["automated"] or r["contact_validated"] for r in overlay)
    assert registry.reconcile("Synthetic Site") is None
    path = tmp_path / "catalog.csv"
    path.write_bytes(data)
    monkeypatch.setattr(settings, "catalog_file", str(path))
    assert registry.reconcile("Synthetic Site") == local["id"]
    assert len(registry.load_catalog()) == 2162
    assert registry.get_broker("spokeo")["opt_out_url"] is None
    # No mutable caller reference or unreviewed hot update.
    registry.get_broker("spokeo")["sources"].clear()
    registry.load_catalog()[0]["name"] = "changed"
    path.write_text("irrelevant")
    assert registry.get_broker("spokeo")["sources"]
    assert registry.get_broker(local["id"]) == local


def test_csv_stable_ids_without_silent_guessing():
    a = registry.import_csv(b"Name,Domain\nSpokeo,unrelated.test\n")
    b = registry.import_csv(b"Name,Domain\nspokeo,www.unrelated.test\n")
    assert a[0]["id"] == b[0]["id"] != "spokeo"
    assert "possible_duplicate" in a[0]["conflicts"]
    assert registry.import_csv(b"Name\nSearch Quarry\n")[0]["id"].startswith("local-")


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff",
        b"Name\n",
        b"unknown\nBroker",
        b"Name,Name\nx,y",
        b"Name\n000-00-0000",
        b"Name\n0000 0000 0000 0000",
        b"Name,Listing URL\nExample,https://example.test",
        b"Name\n<script>alert(1)</script>",
        b"Broker\n=cmd",
        b"Broker\n+1",
        b'Name\n"unfinished',
        b"Name,URL\nExample,127.0.0.1",
        b"Name\n\x00",
        b"Name,Domain\nExample,https://metadata.google.internal/",
        b"Name,Domain\nExample,https://internal:443",
        b"Name,Domain\nExample,https://a.test@b.test",
        b"Name,Domain\nExample,https://a.test\\@b.test",
        b"Name,Domain\nExample,ftp://example.test",
        b"Name,Domain\nExample,https://[::1]/",
        b"Name,Domain\nExample,a.test,extra",
        b"Name\n" + b"Example\n" * 65,
    ],
)
def test_invalid_inventory_fails_closed(data):
    with pytest.raises(ValueError):
        registry.import_csv(data)


def test_inventory_limits():
    with pytest.raises(ValueError):
        registry.import_csv(b"n" * (registry.MAX_BYTES + 1))
    data = "Name\n" + "".join(f"Sample{i}\n" for i in range(registry.MAX_ROWS + 1))
    with pytest.raises(ValueError, match="Too many inventory rows"):
        registry.import_csv(data.encode())


def test_tampering_and_history(monkeypatch):
    changes = registry._read("optery-changes.jsonl")
    assert Counter(row["change"] for row in changes) == {"added": 46, "missing": 59, "changed": 93}
    monkeypatch.setitem(registry.PINS, "pilots.json", "unreviewed")
    with pytest.raises(ValueError, match="checksum"):
        registry._read("pilots.json")


def test_offline_guidance_and_host_filings_are_separate():
    rows = registry.load_catalog()
    filings = registry._read("ca-registrations.jsonl")
    assert len(filings) == 669
    assert all(set(row) == {"host", "filing"} for row in filings)
    assert len({row["host"] for row in filings}) == 641
    assert len({row["filing"] for row in filings}) == 602
    assert registry.coverage(rows)["registry_host_matches"] == 787
    for row in rows:
        if row["researched"]:
            assert all(
                row.get(field)
                for field in (
                    "method",
                    "mechanism",
                    "instructions",
                    "checkpoint",
                    "limitation",
                    "reviewed_on",
                )
            )
            assert not row["removal_supported"]
        for source in row["sources"]:
            if source.startswith("cppa-2026:"):
                assert int(source.split(":")[1]) in row["registry_filings"]
    assert "ussearch.com" in registry.get_broker("intelius")["cofiled_hosts"]
    assert registry.get_broker("leadfeeder")["registry_filings"] == [1528, 1529]
    assert "multiple_filings" in registry.get_broker("leadfeeder")["conflicts"]
    assert not registry.get_broker("leadfeeder")["contact_validated"]
    assert registry.pilot("delistd-lexisnexis") is None
    assert registry.get_broker("delistd-lexisnexis")["spec_reference"] == "lexisnexis"


def test_broker_api_real_reference_queues_local_review_only(client, db, monkeypatch):
    import secrets
    import socket

    from sqlalchemy import select

    from app.auth import create_user
    from app.identity import Profile

    def refuse_network(*args, **kwargs):
        raise AssertionError("A local catalog operation attempted a network connection")

    monkeypatch.setattr(socket, "create_connection", refuse_network)
    monkeypatch.setattr(socket, "getaddrinfo", refuse_network)
    credentials = {"username": "synthetic-catalog", "password": secrets.token_urlsafe(32)}
    owner = create_user(db, **credentials, admin=True)
    profile = db.scalar(select(Profile).filter_by(owner_id=owner.id))
    profile.authorized = True
    db.commit()
    assert client.get("/api/brokers/spokeo").status_code == 401
    session = client.post("/api/login", json=credentials)
    assert session.status_code == 200
    client.headers["X-CSRF-Token"] = session.json()["csrf"]
    details = client.get("/api/brokers/spokeo")
    assert details.status_code == 200 and details.json()["registry_filings"] == [1361]
    assert details.json()["checkpoint"] and details.json()["contact_status"] == "quarantined"
    assert details.headers["cache-control"] == "no-store"
    assert client.get("/api/brokers/unregistered").status_code == 404
    body = {"profile_id": profile.id, "broker_id": "spokeo"}
    task = client.post("/api/scan", json=body).json()
    assert task["scanned"] == 0 and task["task_id"]
    assert client.post("/api/scan", json=body).json() == task
    assert client.post("/api/brokers/spokeo/pause", json={"paused": True}).status_code == 200
    assert client.post("/api/scan", json=body).status_code == 409
    state = client.get("/api/state").json()
    assert all("claims" not in item for item in state["brokers"])
    assert len([r for r in state["brokers"] if r["tier"] != "Synthetic"]) == 2161
    assert not state["cases"]


def test_company_identity_and_catalog_disambiguation():
    from app import routes

    broker = registry.get_broker("happierleads")
    assert broker["sources"] == ["company:happierleads"]
    assert registry.reconcile("Happierleads", "happierleads.com") == broker["id"]
    assert registry.reconcile("MaxPreps", "maxpreps.com") == "optery-29484"
    assert broker["unsupported"] and broker["contact_status"] == "quarantined"
    assert not broker["opt_out_url"] and not broker["contact_validated"]
    assert all(broker["id"] not in r.brokers for r in routes.book().values())
    assert all(broker["id"] != site["id"] for site in routes.guided())
    assert routes.summary()["brokers_reachable"] == 1345
    index = registry._bundled()
    assert all(len(ids) == 1 for ids in index.brands.values())
    for key, ids in index.names.items():
        if len(ids) > 1:
            assert registry.reconcile(key) is None
            for bid in ids:
                assert "ambiguous_name" in index.records[bid]["conflicts"]
