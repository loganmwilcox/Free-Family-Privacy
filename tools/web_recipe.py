"""Offline v2 authoring and review. The only executable inputs are repository tests."""

import argparse
import difflib
import json
import subprocess
import sys
from pathlib import Path

from app.workflows.web import Recipe

REPLAYS = {
    "login": ["tests/test_web_visits.py", "-k", "peopleconnect"],
    "removal": ["tests/test_removal_replay.py"],
    "standing": ["tests/test_standing.py", "tests/test_web_fallback.py"],
}


def read(path):
    with path.open("rb") as stream:
        raw = stream.read(131073)
    if len(raw) > 131072:
        raise ValueError
    return Recipe.model_validate_json(raw)


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("schema")
    for action in ("validate", "explain", "author", "diff"):
        cmd = sub.add_parser(action)
        cmd.add_argument("path", type=Path)
        if action == "diff":
            cmd.add_argument("other", type=Path)
    sub.add_parser("replay").add_argument("fixture", choices=REPLAYS)
    opts = parser.parse_args(args)
    if opts.command == "schema":
        print(json.dumps(Recipe.model_json_schema(), indent=2))
        return
    if opts.command == "replay":
        raise SystemExit(
            subprocess.run(
                [sys.executable, "-m", "pytest", "-q", *REPLAYS[opts.fixture]],
                cwd=Path(__file__).resolve().parents[1],
            ).returncode
        )
    try:
        rule = read(opts.path)
        if opts.command == "diff":
            other = read(opts.other)
            print(
                "".join(
                    difflib.unified_diff(
                        (rule.model_dump_json(indent=2) + "\n").splitlines(True),
                        (other.model_dump_json(indent=2) + "\n").splitlines(True),
                        fromfile=rule.digest,
                        tofile=other.digest,
                    )
                ),
                end="",
            )
            return
    except (OSError, ValueError, RecursionError):
        parser.error("Invalid v2 recipe or unreadable file. No changes applied.")
    if opts.command == "author":
        # Fork a reviewed contract as an unqualified draft on stdout. Remove
        # earlier equivalence and review dates whenever the revision changes.
        print(
            rule.model_copy(
                update=dict(
                    revision=rule.revision + 1, mail_scope=None, reviewed=None, expires=None
                )
            ).model_dump_json(indent=2)
        )
        return
    result = dict(site=rule.site, revision=rule.revision, digest=rule.digest, goal=rule.goal)
    if opts.command == "explain":
        result.update(
            start=rule.start,
            hosts=rule.hosts,
            terms=rule.terms,
            fields=rule.fields,
            disclosures=rule.disclosures(),
            reviewed=rule.reviewed,
            expires=rule.expires,
            steps=[
                dict(action=s.action, page=s.host, get=s.get or s.url, post=s.post, submit=s.submit)
                for s in rule.steps
            ],
            positive=rule.success,
            negative=rule.failure,
            follow_up=rule.confirmation.model_dump() if rule.confirmation else None,
            mail_scope=rule.mail_scope,
        )
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
