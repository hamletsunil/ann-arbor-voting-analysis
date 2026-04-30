"""Tests for a2_voting.normalize."""

from __future__ import annotations

import pytest

from a2_voting.normalize import (
    UnknownVoteValueError,
    VoteValue,
    is_substantive,
    normalize_vote_value,
)


@pytest.mark.parametrize(
    "raw",
    ["Yea", "yea", "YEA", "Yes", "Aye", "Affirmative", "  AFFIRMATIVE  ", "Approved", "For"],
)
def test_yea_variants_map_to_yea(raw: str) -> None:
    assert normalize_vote_value(raw) is VoteValue.YEA


@pytest.mark.parametrize(
    "raw",
    ["Nay", "nay", "No", "Negative", "Against", "Opposed", "Rejected"],
)
def test_nay_variants_map_to_nay(raw: str) -> None:
    assert normalize_vote_value(raw) is VoteValue.NAY


@pytest.mark.parametrize("raw", ["Abstain", "Abstained", "ABSTENTION"])
def test_abstain_variants(raw: str) -> None:
    assert normalize_vote_value(raw) is VoteValue.ABSTAIN


@pytest.mark.parametrize("raw", ["Absent", "Excused", "Not Present"])
def test_absent_variants(raw: str) -> None:
    assert normalize_vote_value(raw) is VoteValue.ABSENT


@pytest.mark.parametrize("raw", ["Recused", "Recusal", "Conflict", "Did not vote"])
def test_other_variants(raw: str) -> None:
    assert normalize_vote_value(raw) is VoteValue.OTHER


@pytest.mark.parametrize("raw", [None, "", "   ", "supportive", "lukewarm"])
def test_unknown_or_empty_raises(raw: str | None) -> None:
    with pytest.raises(UnknownVoteValueError):
        normalize_vote_value(raw)


def test_is_substantive_only_yea_and_nay() -> None:
    assert is_substantive(VoteValue.YEA)
    assert is_substantive(VoteValue.NAY)
    assert not is_substantive(VoteValue.ABSTAIN)
    assert not is_substantive(VoteValue.ABSENT)
    assert not is_substantive(VoteValue.OTHER)


def test_enum_values_are_stable_strings() -> None:
    """Enum string values are persisted in derived CSVs; renaming breaks downstream readers."""
    assert VoteValue.YEA.value == "YEA"
    assert VoteValue.NAY.value == "NAY"
    assert VoteValue.ABSTAIN.value == "ABSTAIN"
    assert VoteValue.ABSENT.value == "ABSENT"
    assert VoteValue.OTHER.value == "OTHER"
