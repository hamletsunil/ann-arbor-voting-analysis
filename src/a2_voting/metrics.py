"""Vote-aggregation metrics.

Pure DataFrame functions. Each takes a normalized votes DataFrame in,
returns a DataFrame out. No I/O, no globals, no implicit normalization
— callers are expected to have run :func:`a2_voting.normalize.normalize_vote_value`
on the ``value_name`` column before calling anything here.

The expected input DataFrame schema (``votes``) is:

    person_id          int        Legistar PersonId
    person_name        str        VotePersonName
    event_item_id      int        Legistar EventItemId (groups votes into items)
    event_id           int        Legistar EventId (groups items into meetings)
    body_id            int        Legistar BodyId (City Council, commissions, etc.)
    body_name          str        Legistar BodyName
    event_date         datetime   EventDate
    value              VoteValue  Normalized vote value

Every public function in this module is pure: same DataFrame in, same
DataFrame out. Tests rely on that.

See ``METHODOLOGY.md`` §4 ("Definitions") for formulas.
"""

from __future__ import annotations

from typing import Final

import pandas as pd

from a2_voting.normalize import VoteValue

# Minimum number of substantive votes a member-pair must share before
# their pairwise agreement is reported. Below this threshold the rate is
# too noisy to interpret. The article uses 50; we expose it as a named
# constant so the methodology and the code stay aligned.
MIN_SHARED_SUBSTANTIVE_VOTES: Final[int] = 50

# Minimum substantive vote count for an individual member to appear in
# the member-dissent table. The article uses 200 to filter out members
# who served briefly or attended few meetings.
MIN_MEMBER_SUBSTANTIVE_VOTES: Final[int] = 200


def _filter_substantive(votes: pd.DataFrame) -> pd.DataFrame:
    """Return only YEA/NAY votes (the dissent-rate denominator)."""
    return votes[votes["value"].isin([VoteValue.YEA, VoteValue.NAY])]


def city_dissent_rate(votes: pd.DataFrame) -> float:
    """Compute the headline dissent rate for the entire dataset.

    Dissent rate is::

        nay / (yea + nay)

    expressed as a percentage. Abstentions, absences, and procedural
    non-votes are excluded from the denominator, in keeping with the
    article methodology.

    Args:
        votes: Normalized votes DataFrame (see module docstring).

    Returns:
        The dissent rate as a percentage, rounded to two decimal places.
        Returns ``0.0`` if the substantive-vote denominator is zero.

    Examples:
        Article headline: Ann Arbor's dissent rate is 18.19%.
    """
    sub = _filter_substantive(votes)
    if sub.empty:
        return 0.0
    nay = (sub["value"] == VoteValue.NAY).sum()
    total = len(sub)
    return round(100.0 * nay / total, 2)


def yearly_dissent(votes: pd.DataFrame) -> pd.DataFrame:
    """Compute dissent rate per calendar year.

    Args:
        votes: Normalized votes DataFrame with ``event_date`` populated.

    Returns:
        DataFrame with columns ``year``, ``yea``, ``nay``, ``rate`` (the
        rate as a percentage rounded to one decimal). Sorted by year
        ascending.

    Examples:
        The article shows years 2008 through 2024, with 2008 at 21.2%
        and 2023 dipping to 12.3% on a smaller sample.
    """
    if votes.empty:
        return pd.DataFrame(columns=["year", "yea", "nay", "rate"])

    sub = _filter_substantive(votes).copy()
    sub["year"] = pd.to_datetime(sub["event_date"]).dt.year

    yea_by_year = sub[sub["value"] == VoteValue.YEA].groupby("year").size()
    nay_by_year = sub[sub["value"] == VoteValue.NAY].groupby("year").size()

    out = pd.DataFrame({"yea": yea_by_year, "nay": nay_by_year}).fillna(0).astype(int)
    out["rate"] = (100.0 * out["nay"] / (out["yea"] + out["nay"])).round(1)
    return out.reset_index().sort_values("year").reset_index(drop=True)


def member_dissent(
    votes: pd.DataFrame,
    *,
    min_votes: int = MIN_MEMBER_SUBSTANTIVE_VOTES,
) -> pd.DataFrame:
    """Compute dissent rate per council member, filtered by activity.

    Args:
        votes: Normalized votes DataFrame.
        min_votes: Minimum substantive (YEA+NAY) votes a member must have
            cast to be included. Defaults to
            :data:`MIN_MEMBER_SUBSTANTIVE_VOTES` (200), matching the article.

    Returns:
        DataFrame with columns ``person_id``, ``name``, ``votes`` (total
        substantive), ``nay``, ``rate`` (percentage, one decimal). Sorted
        by rate descending.

    Examples:
        Jeff Hayner (article DATA): 994 votes, 342 nay, 46.9% dissent.
    """
    sub = _filter_substantive(votes)
    if sub.empty:
        return pd.DataFrame(columns=["person_id", "name", "votes", "nay", "rate"])

    by_person = sub.groupby(["person_id", "person_name"]).agg(
        votes=("value", "size"),
        nay=("value", lambda s: (s == VoteValue.NAY).sum()),
    )
    by_person["rate"] = (100.0 * by_person["nay"] / by_person["votes"]).round(1)

    by_person = by_person[by_person["votes"] >= min_votes].reset_index()
    by_person = by_person.rename(columns={"person_name": "name"})
    return by_person.sort_values("rate", ascending=False).reset_index(drop=True)


def pairwise_agreement(
    votes: pd.DataFrame,
    *,
    min_shared: int = MIN_SHARED_SUBSTANTIVE_VOTES,
) -> pd.DataFrame:
    """Compute pairwise vote-agreement rates between every pair of members.

    Two members "agree" on an item if they both cast a substantive vote
    (YEA or NAY) and cast the same one. Agreement is measured *only*
    over items where both members voted; abstentions and absences exclude
    that item from both numerator and denominator for that specific pair.

    Args:
        votes: Normalized votes DataFrame. Must contain ``event_item_id``,
            ``person_id``, ``person_name``, and ``value``.
        min_shared: Pairs with fewer than this many co-voted substantive
            items are dropped. Defaults to
            :data:`MIN_SHARED_SUBSTANTIVE_VOTES` (50). Below this threshold
            the rate is too noisy to interpret.

    Returns:
        DataFrame with columns ``a_id``, ``a_name``, ``b_id``, ``b_name``,
        ``shared``, ``agreement`` (percentage, one decimal). Each pair
        appears once with ``a_id < b_id``, sorted by agreement ascending
        (most-divergent pairs first).

    Examples:
        Article DATA: Hayner/Disch agreed on 32.4% of 293 shared substantive
        votes — the lowest-agreement pair in the Ann Arbor record.
    """
    sub = _filter_substantive(votes)[["event_item_id", "person_id", "person_name", "value"]].copy()
    if sub.empty:
        return pd.DataFrame(columns=["a_id", "a_name", "b_id", "b_name", "shared", "agreement"])

    # Self-join on event_item_id, keep only ordered pairs (a_id < b_id) so
    # each unordered pair appears exactly once.
    pairs = sub.merge(sub, on="event_item_id", suffixes=("_a", "_b"))
    pairs = pairs[pairs["person_id_a"] < pairs["person_id_b"]]

    pairs["agree"] = pairs["value_a"] == pairs["value_b"]

    grouped = pairs.groupby(["person_id_a", "person_name_a", "person_id_b", "person_name_b"]).agg(
        shared=("agree", "size"),
        agreed=("agree", "sum"),
    )
    grouped["agreement"] = (100.0 * grouped["agreed"] / grouped["shared"]).round(1)
    grouped = grouped[grouped["shared"] >= min_shared].reset_index()

    grouped = grouped.rename(
        columns={
            "person_id_a": "a_id",
            "person_name_a": "a_name",
            "person_id_b": "b_id",
            "person_name_b": "b_name",
        }
    )
    return (
        grouped[["a_id", "a_name", "b_id", "b_name", "shared", "agreement"]]
        .sort_values("agreement")
        .reset_index(drop=True)
    )
