"""Hand-computed unit tests for a2_voting.metrics.

Each test uses a tiny in-memory DataFrame whose expected outputs were
computed by hand. If a future refactor changes a denominator or a
filter, these tests will fail in a way that makes the change obvious
in the diff.
"""

from __future__ import annotations

import pandas as pd
import pytest

from a2_voting.metrics import (
    city_dissent_rate,
    member_dissent,
    pairwise_agreement,
    yearly_dissent,
)
from a2_voting.normalize import VoteValue


def _make_votes(rows: list[dict[str, object]]) -> pd.DataFrame:
    """Build a votes DataFrame from a list of dicts.

    Tests pass only the columns they need; missing columns are filled
    with sensible defaults so we don't repeat boilerplate.
    """
    df = pd.DataFrame(rows)
    defaults: dict[str, object] = {
        "person_id": 1,
        "person_name": "Test Person",
        "event_item_id": 100,
        "event_id": 10,
        "body_id": 1,
        "body_name": "City Council",
        "event_date": pd.Timestamp("2020-01-15"),
        "value": VoteValue.YEA,
    }
    for col, default in defaults.items():
        if col not in df.columns:
            df[col] = default
    return df


# ---------------------------------------------------------------------------
# city_dissent_rate
# ---------------------------------------------------------------------------


def test_city_dissent_rate_basic() -> None:
    """8 yea + 2 nay -> 20.00%."""
    votes = _make_votes([{"value": VoteValue.YEA}] * 8 + [{"value": VoteValue.NAY}] * 2)
    assert city_dissent_rate(votes) == 20.00


def test_city_dissent_rate_excludes_abstain_and_absent() -> None:
    """Abstain/absent/other do not enter the denominator."""
    votes = _make_votes(
        [{"value": VoteValue.YEA}] * 4
        + [{"value": VoteValue.NAY}] * 1
        + [{"value": VoteValue.ABSTAIN}] * 5  # ignored
        + [{"value": VoteValue.ABSENT}] * 5  # ignored
        + [{"value": VoteValue.OTHER}] * 5  # ignored
    )
    # 1 nay / (4 yea + 1 nay) = 20.00%
    assert city_dissent_rate(votes) == 20.00


def test_city_dissent_rate_empty_returns_zero() -> None:
    """An empty DataFrame yields 0.0 — explicit, not NaN."""
    votes = pd.DataFrame(columns=["value"])
    assert city_dissent_rate(votes) == 0.0


def test_city_dissent_rate_all_abstain_returns_zero() -> None:
    """No substantive votes -> denominator is zero -> 0.0."""
    votes = _make_votes([{"value": VoteValue.ABSTAIN}] * 10)
    assert city_dissent_rate(votes) == 0.0


# ---------------------------------------------------------------------------
# yearly_dissent
# ---------------------------------------------------------------------------


def test_yearly_dissent_groups_correctly() -> None:
    votes = _make_votes(
        [
            {"value": VoteValue.YEA, "event_date": pd.Timestamp("2020-03-01")},
            {"value": VoteValue.YEA, "event_date": pd.Timestamp("2020-04-01")},
            {"value": VoteValue.NAY, "event_date": pd.Timestamp("2020-05-01")},
            {"value": VoteValue.YEA, "event_date": pd.Timestamp("2021-01-01")},
            {"value": VoteValue.NAY, "event_date": pd.Timestamp("2021-02-01")},
            {"value": VoteValue.NAY, "event_date": pd.Timestamp("2021-03-01")},
            # Abstentions are excluded from both the numerator and denominator.
            {"value": VoteValue.ABSTAIN, "event_date": pd.Timestamp("2021-06-01")},
        ]
    )
    result = yearly_dissent(votes)
    assert list(result.columns) == ["year", "yea", "nay", "rate"]
    rows = result.set_index("year").to_dict("index")

    # 2020: 2 yea, 1 nay -> 33.3%
    assert rows[2020] == {"yea": 2, "nay": 1, "rate": 33.3}
    # 2021: 1 yea, 2 nay -> 66.7%
    assert rows[2021] == {"yea": 1, "nay": 2, "rate": 66.7}


def test_yearly_dissent_empty_returns_empty_with_columns() -> None:
    result = yearly_dissent(pd.DataFrame(columns=["value", "event_date"]))
    assert list(result.columns) == ["year", "yea", "nay", "rate"]
    assert len(result) == 0


# ---------------------------------------------------------------------------
# member_dissent
# ---------------------------------------------------------------------------


def test_member_dissent_filters_below_min_votes() -> None:
    """A member with too few substantive votes should not appear."""
    votes = _make_votes(
        [
            # Person 1: 200 yea + 50 nay -> 20.0%, qualifies (250 >= 200)
            *[{"person_id": 1, "person_name": "Alice", "value": VoteValue.YEA} for _ in range(200)],
            *[{"person_id": 1, "person_name": "Alice", "value": VoteValue.NAY} for _ in range(50)],
            # Person 2: only 10 substantive votes — below min_votes=200
            *[{"person_id": 2, "person_name": "Bob", "value": VoteValue.YEA} for _ in range(10)],
        ]
    )
    result = member_dissent(votes)
    assert list(result["name"]) == ["Alice"]
    assert result.iloc[0]["votes"] == 250
    assert result.iloc[0]["nay"] == 50
    assert result.iloc[0]["rate"] == 20.0


def test_member_dissent_sorted_by_rate_desc() -> None:
    rows: list[dict[str, object]] = []
    # Alice: 50% dissent (3 yea, 3 nay across 200 votes)
    for _ in range(100):
        rows.append({"person_id": 1, "person_name": "Alice", "value": VoteValue.YEA})
    for _ in range(100):
        rows.append({"person_id": 1, "person_name": "Alice", "value": VoteValue.NAY})
    # Bob: 25% dissent (150 yea, 50 nay)
    for _ in range(150):
        rows.append({"person_id": 2, "person_name": "Bob", "value": VoteValue.YEA})
    for _ in range(50):
        rows.append({"person_id": 2, "person_name": "Bob", "value": VoteValue.NAY})

    result = member_dissent(_make_votes(rows))
    assert list(result["name"]) == ["Alice", "Bob"]
    assert result.iloc[0]["rate"] == 50.0
    assert result.iloc[1]["rate"] == 25.0


# ---------------------------------------------------------------------------
# pairwise_agreement
# ---------------------------------------------------------------------------


def test_pairwise_agreement_two_members_four_shared_votes() -> None:
    """Two members, four shared items: YY, YN, NY, NN -> 50% agreement.

    Item 1: both YEA       — agree
    Item 2: A YEA, B NAY   — disagree
    Item 3: A NAY, B YEA   — disagree
    Item 4: both NAY       — agree
    => 2/4 = 50.0%
    """
    rows: list[dict[str, object]] = []
    for item_id, (val_a, val_b) in enumerate(
        [
            (VoteValue.YEA, VoteValue.YEA),
            (VoteValue.YEA, VoteValue.NAY),
            (VoteValue.NAY, VoteValue.YEA),
            (VoteValue.NAY, VoteValue.NAY),
        ],
        start=1,
    ):
        rows.append(
            {
                "person_id": 1,
                "person_name": "Alice",
                "event_item_id": item_id,
                "value": val_a,
            }
        )
        rows.append(
            {
                "person_id": 2,
                "person_name": "Bob",
                "event_item_id": item_id,
                "value": val_b,
            }
        )

    result = pairwise_agreement(_make_votes(rows), min_shared=1)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["a_id"] == 1
    assert row["b_id"] == 2
    assert row["shared"] == 4
    assert row["agreement"] == 50.0


def test_pairwise_agreement_excludes_pairs_below_min_shared() -> None:
    """Pairs with too few co-voted items must not appear in output."""
    rows = [
        {
            "person_id": 1,
            "person_name": "Alice",
            "event_item_id": 1,
            "value": VoteValue.YEA,
        },
        {
            "person_id": 2,
            "person_name": "Bob",
            "event_item_id": 1,
            "value": VoteValue.YEA,
        },
    ]
    result = pairwise_agreement(_make_votes(rows), min_shared=10)
    assert len(result) == 0


def test_pairwise_agreement_ignores_items_where_only_one_member_voted() -> None:
    """If only one of the pair voted on an item, the item is dropped from the pair."""
    rows = [
        # Item 1: both vote (agree)
        {
            "person_id": 1,
            "person_name": "Alice",
            "event_item_id": 1,
            "value": VoteValue.YEA,
        },
        {
            "person_id": 2,
            "person_name": "Bob",
            "event_item_id": 1,
            "value": VoteValue.YEA,
        },
        # Item 2: only Alice votes — pair has no observation here
        {
            "person_id": 1,
            "person_name": "Alice",
            "event_item_id": 2,
            "value": VoteValue.NAY,
        },
    ]
    result = pairwise_agreement(_make_votes(rows), min_shared=1)
    assert len(result) == 1
    assert result.iloc[0]["shared"] == 1
    assert result.iloc[0]["agreement"] == 100.0


@pytest.mark.parametrize(
    ("pattern", "expected_pct"),
    [
        # All five items both YEA: 5/5 agreed
        ([(VoteValue.YEA, VoteValue.YEA)] * 5, 100.0),
        # All four items disagree (A YEA / B NAY): 0/4 agreed
        ([(VoteValue.YEA, VoteValue.NAY)] * 4, 0.0),
        # Three disagree, one agree: 1/4 = 25.0%
        (
            [
                (VoteValue.YEA, VoteValue.NAY),
                (VoteValue.YEA, VoteValue.NAY),
                (VoteValue.YEA, VoteValue.NAY),
                (VoteValue.NAY, VoteValue.NAY),
            ],
            25.0,
        ),
    ],
)
def test_pairwise_agreement_extremes(
    pattern: list[tuple[VoteValue, VoteValue]], expected_pct: float
) -> None:
    """Tiny extremes — sanity check that agree/disagree counting is correct."""
    rows: list[dict[str, object]] = []
    for item_id, (val_a, val_b) in enumerate(pattern, start=1):
        rows.append(
            {"person_id": 1, "person_name": "Alice", "event_item_id": item_id, "value": val_a}
        )
        rows.append(
            {"person_id": 2, "person_name": "Bob", "event_item_id": item_id, "value": val_b}
        )

    result = pairwise_agreement(_make_votes(rows), min_shared=1)
    assert len(result) == 1
    assert result.iloc[0]["agreement"] == expected_pct
