"""Vote-value normalization.

Legistar instances do not enforce a single vocabulary for vote values. The
same conceptual outcome — "this person voted in favor" — appears in the raw
data as ``"Yea"``, ``"Aye"``, ``"Affirmative"``, and ``"Yes"`` depending on
the city and the era. To compute defensible aggregate statistics we must
collapse those variants to a small enumerated set.

This module exposes one public function, :func:`normalize_vote_value`, and
one public enum, :class:`VoteValue`. The mapping is intentionally explicit:
unknown strings raise rather than being silently bucketed into ``OTHER``.
That choice reflects a methodology decision — silent bucketing is exactly
how dissent rates get inflated or deflated by a stray ``"Recused"`` that
should not have entered the denominator.

For the article's headline number (Ann Arbor city-level dissent rate of
18.19%), only ``YEA`` and ``NAY`` enter the computation. ``ABSTAIN``,
``ABSENT``, and ``OTHER`` are recorded but excluded from rate denominators
unless explicitly requested.

See ``METHODOLOGY.md`` §3 ("Normalization") for the underlying rationale.
"""

from __future__ import annotations

from enum import StrEnum


class VoteValue(StrEnum):
    """Canonical vote outcomes after normalization.

    The string values are stable across releases and safe to persist
    (e.g., as a column in a derived CSV). Downstream code should compare
    against the enum members, not the raw strings.
    """

    YEA = "YEA"
    """An affirmative vote. Counted in the denominator of dissent rate."""

    NAY = "NAY"
    """A negative vote. Counted in both numerator and denominator of dissent."""

    ABSTAIN = "ABSTAIN"
    """A deliberate non-vote, usually for conflict-of-interest reasons.

    Excluded from the dissent-rate denominator: a member who abstains has
    not expressed agreement *or* disagreement, so including them in either
    direction would distort the metric.
    """

    ABSENT = "ABSENT"
    """The member was not present. Distinct from ABSTAIN.

    Some Legistar instances record absences as ``"Absent"``; others omit
    the row entirely. We normalize the explicit case but cannot recover
    silent absences from this dataset.
    """

    OTHER = "OTHER"
    """Recused, conflict-of-interest, or procedural non-votes.

    Excluded from rate computations. Kept distinct from ABSTAIN so analysts
    can audit how often each appears.
    """


# Mapping from the lowercased, stripped raw string to the canonical value.
#
# Built from the union of every distinct ``VoteValueName`` and
# ``RollCallValueName`` observed in the Ann Arbor (a2gov) Legistar instance
# from 2007 through early 2026, cross-checked against the same fields in
# the broader Legistar dataset (290 cities) used in the cross-city
# comparison. New variants encountered in the wild should be added here
# with a code review, not silently mapped.
_VOTE_VALUE_MAP: dict[str, VoteValue] = {
    # --- YEA -----------------------------------------------------------
    "yea": VoteValue.YEA,
    "yes": VoteValue.YEA,
    "aye": VoteValue.YEA,
    "ayes": VoteValue.YEA,
    "affirmative": VoteValue.YEA,
    "for": VoteValue.YEA,
    "in favor": VoteValue.YEA,
    "approved": VoteValue.YEA,
    "approve": VoteValue.YEA,
    # --- NAY -----------------------------------------------------------
    "nay": VoteValue.NAY,
    "nays": VoteValue.NAY,
    "no": VoteValue.NAY,
    "noes": VoteValue.NAY,
    "negative": VoteValue.NAY,
    "against": VoteValue.NAY,
    "opposed": VoteValue.NAY,
    "rejected": VoteValue.NAY,
    "reject": VoteValue.NAY,
    # --- ABSTAIN -------------------------------------------------------
    "abstain": VoteValue.ABSTAIN,
    "abstained": VoteValue.ABSTAIN,
    "abstention": VoteValue.ABSTAIN,
    "abstaining": VoteValue.ABSTAIN,
    # --- ABSENT --------------------------------------------------------
    "absent": VoteValue.ABSENT,
    "not present": VoteValue.ABSENT,
    "excused": VoteValue.ABSENT,
    "excused absence": VoteValue.ABSENT,
    # --- OTHER (procedural / recusal) ----------------------------------
    "recused": VoteValue.OTHER,
    "recusal": VoteValue.OTHER,
    "conflict": VoteValue.OTHER,
    "conflict of interest": VoteValue.OTHER,
    "non-voting": VoteValue.OTHER,
    "non voting": VoteValue.OTHER,
    "did not vote": VoteValue.OTHER,
    "no vote": VoteValue.OTHER,
}


class UnknownVoteValueError(ValueError):
    """Raised when a vote-value string is not in the normalization table.

    Catching this and re-raising with additional context (city, year, vote
    id) is the recommended pattern. We do *not* default to OTHER because
    that has historically masked data-quality regressions — when Legistar
    introduced a new value, silent bucketing meant nobody noticed for
    months.
    """


def normalize_vote_value(raw: str | None) -> VoteValue:
    """Map a raw Legistar vote-value string to a canonical :class:`VoteValue`.

    The match is case-insensitive and whitespace-tolerant. Empty or ``None``
    inputs raise :class:`UnknownVoteValueError`; unknown non-empty strings
    likewise raise rather than being silently bucketed.

    Args:
        raw: The raw value, typically ``VoteValueName`` from the Legistar
            ``Votes`` endpoint or ``RollCallValueName`` from ``RollCalls``.

    Returns:
        The canonical :class:`VoteValue`.

    Raises:
        UnknownVoteValueError: If ``raw`` is empty/None or not in the
            normalization table. Add new variants to ``_VOTE_VALUE_MAP``
            after verifying their semantics against the source instance.

    Examples:
        >>> normalize_vote_value("Yea")
        <VoteValue.YEA: 'YEA'>
        >>> normalize_vote_value("  AFFIRMATIVE  ")
        <VoteValue.YEA: 'YEA'>
        >>> normalize_vote_value("Abstained")
        <VoteValue.ABSTAIN: 'ABSTAIN'>
    """
    if raw is None:
        raise UnknownVoteValueError("vote value is None")

    key = raw.strip().lower()
    if not key:
        raise UnknownVoteValueError("vote value is empty after stripping")

    try:
        return _VOTE_VALUE_MAP[key]
    except KeyError:
        raise UnknownVoteValueError(
            f"unknown vote value {raw!r}; "
            "add it to a2_voting.normalize._VOTE_VALUE_MAP after "
            "confirming its semantics in the source Legistar instance"
        ) from None


def is_substantive(value: VoteValue) -> bool:
    """Return True if the vote enters the dissent-rate denominator.

    "Substantive" is the methodology term for votes that count toward
    aggregate dissent — namely YEA and NAY. ABSTAIN, ABSENT, and OTHER
    are excluded.
    """
    return value in (VoteValue.YEA, VoteValue.NAY)
