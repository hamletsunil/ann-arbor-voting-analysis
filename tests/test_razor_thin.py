"""Tests for a2_voting.razor_thin."""

from __future__ import annotations

import pandas as pd

from a2_voting.normalize import VoteValue
from a2_voting.razor_thin import razor_thin_votes


def _votes_for_item(
    item_id: int, yea: int, nay: int, date: str = "2020-01-01"
) -> list[dict[str, object]]:
    """Build vote rows for a single item with the requested yea/nay counts."""
    rows: list[dict[str, object]] = []
    for i in range(yea):
        rows.append(
            {
                "person_id": 100 + i,
                "person_name": f"Member {i}",
                "event_item_id": item_id,
                "event_id": item_id,
                "body_id": 1,
                "body_name": "City Council",
                "event_date": pd.Timestamp(date),
                "value": VoteValue.YEA,
            }
        )
    for i in range(nay):
        rows.append(
            {
                "person_id": 200 + i,
                "person_name": f"Member {200 + i}",
                "event_item_id": item_id,
                "event_id": item_id,
                "body_id": 1,
                "body_name": "City Council",
                "event_date": pd.Timestamp(date),
                "value": VoteValue.NAY,
            }
        )
    return rows


def test_six_five_qualifies_as_razor_thin() -> None:
    """A 6-5 split (margin 1) must be flagged."""
    votes = pd.DataFrame(_votes_for_item(item_id=1, yea=6, nay=5))
    result = razor_thin_votes(votes)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["yea"] == 6
    assert row["nay"] == 5
    assert row["split"] == "6-5"
    assert row["result"] == "Passed"


def test_five_five_qualifies_and_fails() -> None:
    """A 5-5 tie (margin 0) qualifies and the result is Failed."""
    votes = pd.DataFrame(_votes_for_item(item_id=1, yea=5, nay=5))
    result = razor_thin_votes(votes)
    assert len(result) == 1
    assert result.iloc[0]["split"] == "5-5"
    assert result.iloc[0]["result"] == "Failed"


def test_seven_four_does_not_qualify() -> None:
    """A 7-4 split has margin 3 — not razor-thin under default margin=1."""
    votes = pd.DataFrame(_votes_for_item(item_id=1, yea=7, nay=4))
    result = razor_thin_votes(votes)
    assert len(result) == 0


def test_unanimous_does_not_qualify() -> None:
    votes = pd.DataFrame(_votes_for_item(item_id=1, yea=11, nay=0))
    result = razor_thin_votes(votes)
    assert len(result) == 0


def test_abstentions_dont_count_toward_margin() -> None:
    """An abstention should not move the margin: 5 yea / 5 nay / 1 abstain is still 5-5."""
    rows = _votes_for_item(item_id=1, yea=5, nay=5)
    rows.append(
        {
            "person_id": 999,
            "person_name": "Abstainer",
            "event_item_id": 1,
            "event_id": 1,
            "body_id": 1,
            "body_name": "City Council",
            "event_date": pd.Timestamp("2020-01-01"),
            "value": VoteValue.ABSTAIN,
        }
    )
    result = razor_thin_votes(pd.DataFrame(rows))
    assert len(result) == 1
    assert result.iloc[0]["split"] == "5-5"


def test_items_join_adds_title_column() -> None:
    votes = pd.DataFrame(_votes_for_item(item_id=42, yea=6, nay=5))
    items = pd.DataFrame(
        [
            {"event_item_id": 42, "title": "Leaf blower ordinance"},
            {"event_item_id": 99, "title": "Other unrelated item"},
        ]
    )
    result = razor_thin_votes(votes, items=items)
    assert "title" in result.columns
    assert result.iloc[0]["title"] == "Leaf blower ordinance"


def test_sort_order_is_most_recent_first() -> None:
    rows = (
        _votes_for_item(item_id=1, yea=6, nay=5, date="2020-01-01")
        + _votes_for_item(item_id=2, yea=5, nay=6, date="2024-12-31")
        + _votes_for_item(item_id=3, yea=5, nay=5, date="2022-06-15")
    )
    result = razor_thin_votes(pd.DataFrame(rows))
    assert list(result["event_item_id"]) == [2, 3, 1]


def test_empty_input_returns_empty_with_columns() -> None:
    empty = pd.DataFrame(columns=["value", "event_item_id", "event_date"])
    result = razor_thin_votes(empty)
    expected_cols = {"event_item_id", "event_date", "yea", "nay", "split", "result"}
    assert expected_cols.issubset(result.columns)
    assert len(result) == 0
