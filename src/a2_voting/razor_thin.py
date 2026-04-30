"""Detection of razor-thin votes (one-vote margins).

A "razor-thin" vote in this analysis is an agenda item that passed or
failed by a margin of one vote or less — that is, a 6-5 split (passes
by one) or a 5-5 tie (fails for lack of a majority on a typical 11-seat
council). On Ann Arbor's council these are the items where a single
member could have changed the outcome.

The function below operates on the same normalized votes DataFrame as
:mod:`a2_voting.metrics`, joined to a matters DataFrame for the title
and matter type. Only YEA and NAY votes are counted toward the margin;
abstentions and absences shrink the effective body for that item but do
not directly determine pass/fail.

See ``METHODOLOGY.md`` §7 ("Razor-thin classification").
"""

from __future__ import annotations

from typing import Final

import pandas as pd

from a2_voting.normalize import VoteValue

# A vote is "razor-thin" when |yea - nay| <= this value.
# 0 = ties. 1 = one-vote-margin (e.g., 6-5).
RAZOR_THIN_MARGIN: Final[int] = 1


def razor_thin_votes(
    votes: pd.DataFrame,
    *,
    items: pd.DataFrame | None = None,
    margin: int = RAZOR_THIN_MARGIN,
) -> pd.DataFrame:
    """Identify agenda items decided by a one-vote (or tied) margin.

    Args:
        votes: Normalized votes DataFrame (see :mod:`a2_voting.metrics`).
        items: Optional event_items DataFrame with columns ``event_item_id``,
            ``title``, ``matter_id``, and ``event_date``. When provided,
            the result is joined for human-readable output. The function
            still works without it; you just lose the title column.
        margin: The maximum absolute difference between yea and nay votes
            for an item to qualify. Defaults to
            :data:`RAZOR_THIN_MARGIN` (1) — covers both 6-5 splits and 5-5
            ties.

    Returns:
        DataFrame with one row per qualifying item, columns:

            event_item_id  int
            event_date     datetime
            yea            int
            nay            int
            split          str        e.g. "6-5"
            result         str        "Passed" if yea > nay else "Failed"
            title          str        (only present if `items` was passed)

        Sorted by ``event_date`` descending (most recent first).

    Examples:
        Article DATA: 2024-09-16 Leaf blower ordinance, 5-5, Failed.
    """
    sub = votes[votes["value"].isin([VoteValue.YEA, VoteValue.NAY])]
    if sub.empty:
        cols = ["event_item_id", "event_date", "yea", "nay", "split", "result"]
        if items is not None:
            cols.append("title")
        return pd.DataFrame(columns=cols)

    by_item = sub.groupby("event_item_id").agg(
        yea=("value", lambda s: (s == VoteValue.YEA).sum()),
        nay=("value", lambda s: (s == VoteValue.NAY).sum()),
        event_date=("event_date", "first"),
    )
    by_item["margin"] = (by_item["yea"] - by_item["nay"]).abs()
    razor = by_item[by_item["margin"] <= margin].copy()
    razor["split"] = razor["yea"].astype(str) + "-" + razor["nay"].astype(str)
    razor["result"] = razor.apply(lambda r: "Passed" if r["yea"] > r["nay"] else "Failed", axis=1)
    razor = razor.drop(columns=["margin"]).reset_index()

    if items is not None:
        razor = razor.merge(
            items[["event_item_id", "title"]],
            on="event_item_id",
            how="left",
        )

    return razor.sort_values("event_date", ascending=False).reset_index(drop=True)
