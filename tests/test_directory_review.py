import json

import pytest

from tools import directory_review as review

HEADER = f"Broker ID,{review.SITE},{review.MAIL}\n"
ROWS = "1,other.test,private@example.test\n3,added.test,next@example.test\n"


def test_filing_proposals_cannot_emit_untrusted_fields():
    result = review.compare(
        (HEADER + ROWS).encode(),
        [dict(host="broker.test", mailbox="privacy@broker.test", filing=1)],
        [dict(host="two.test", filing=2)],
    )
    assert result["proposals"] == [
        {
            "filing": 1,
            "signals": ["website_mismatch", "contact_changed"],
            "proposal": "quarantine_change",
        },
        {"filing": 2, "signals": ["missing_filing"], "proposal": "quarantine_change"},
        {"filing": 3, "signals": ["unmapped_filing"], "proposal": "review_source"},
    ]
    assert not result["matches_pin"] and ".test" not in json.dumps(result)


@pytest.mark.parametrize(
    "data", [HEADER + ROWS * 2, HEADER + "=formula,broker.test,mail\n", HEADER, ROWS]
)
def test_ambiguous_source_is_inert(data):
    with pytest.raises(ValueError):
        review.compare(data.encode(), [], [])
