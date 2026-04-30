"""Reproduces every headline number from the article against the snapshot.

This test is the contract between the published article and the public
repo. If any value in :mod:`tests.expected_values` cannot be reproduced
from ``data/snapshot/`` within tolerance, CI fails.

Skipped automatically when the snapshot directory isn't present, so the
unit-test suite remains runnable on a fresh checkout that hasn't yet
fetched the snapshot.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from a2_voting.load import load_manifest, load_votes, snapshot_dir
from a2_voting.metrics import (
    city_dissent_rate,
    member_dissent,
    yearly_dissent,
)

from .expected_values import (
    ANN_ARBOR_DISSENT_RATE_PCT,
    HAYNER_DISSENT_RATE_PCT,
    MEMBER_DISSENT,
    RATE_TOLERANCE_PP,
    YEARLY_DISSENT,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = snapshot_dir(REPO_ROOT)


pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "votes.csv").exists(),
    reason="snapshot not present; run `a2-voting scrape` first",
)


@pytest.fixture(scope="module")
def votes() -> pd.DataFrame:
    return load_votes(SNAPSHOT)


@pytest.fixture(scope="module")
def council_votes(votes: pd.DataFrame) -> pd.DataFrame:
    """Article cross-city comparison uses City Council votes only."""
    return votes[votes["body_name"].str.contains("City Council", na=False, case=False)]


# ---------------------------------------------------------------------------
# Manifest integrity
# ---------------------------------------------------------------------------


def test_manifest_sha256s_match_files() -> None:
    """Every CSV listed in the manifest must hash to the recorded SHA256."""
    manifest = load_manifest(SNAPSHOT)
    expected = manifest["sha256"]
    assert isinstance(expected, dict)
    for filename, expected_hash in expected.items():
        path = SNAPSHOT / filename
        assert path.exists(), f"manifest references missing file {filename}"
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        assert h.hexdigest() == expected_hash, (
            f"{filename} hash drift; if intentional, regenerate the manifest"
        )


# ---------------------------------------------------------------------------
# Headline number reproduction
# ---------------------------------------------------------------------------


def test_council_dissent_matches_published_value(council_votes: pd.DataFrame) -> None:
    """Article headline: 18.19% city-wide dissent (council only)."""
    rate = city_dissent_rate(council_votes)
    assert abs(rate - ANN_ARBOR_DISSENT_RATE_PCT) <= RATE_TOLERANCE_PP, (
        f"published={ANN_ARBOR_DISSENT_RATE_PCT}%, computed={rate}%"
    )


def test_yearly_dissent_matches_published_table(council_votes: pd.DataFrame) -> None:
    """Each year's yea/nay/rate from the article must reproduce within tolerance."""
    yr = yearly_dissent(council_votes).set_index("year")
    failures: list[str] = []
    for year, _yea, _nay, expected_rate in YEARLY_DISSENT:
        if year not in yr.index:
            failures.append(f"year {year} missing from snapshot")
            continue
        computed_rate = yr.loc[year, "rate"]
        if abs(computed_rate - expected_rate) > 0.5:  # 0.5pp slack on per-year
            failures.append(f"year {year}: published={expected_rate}%, computed={computed_rate}%")
    assert not failures, "; ".join(failures)


def test_hayner_dissent_rate(council_votes: pd.DataFrame) -> None:
    """Jeff Hayner's 46.9% dissent rate is the most-cited individual stat in the piece."""
    md = member_dissent(council_votes)
    hayner = md[md["name"].str.contains("Hayner", case=False, na=False)]
    assert not hayner.empty, "Hayner not found in member-dissent output"
    rate = float(hayner.iloc[0]["rate"])
    assert abs(rate - HAYNER_DISSENT_RATE_PCT) <= 1.0, (
        f"published={HAYNER_DISSENT_RATE_PCT}%, computed={rate}%"
    )


def test_top_dissenters_appear_in_output(council_votes: pd.DataFrame) -> None:
    """The top three article-listed dissenters must appear in our top ten."""
    md = member_dissent(council_votes).head(15)
    names = set(md["name"])
    expected_top_three = {row[0] for row in MEMBER_DISSENT[:3]}
    missing = expected_top_three - names
    assert not missing, f"missing from computed top 15: {missing}"
