"""Frozen regression spec from the published article.

The numbers below appeared in "The City That Won't Agree" (The District,
2026) and are the contract this codebase honors. ``test_snapshot_integrity.py``
recomputes each of them from ``data/snapshot/`` and asserts the match
within a documented tolerance.

If a new snapshot is captured (more recent votes ingested), some values
may legitimately drift — for example, the city-wide dissent rate moves
slightly when new votes are added. In that case:

1. Update the SNAPSHOT_VERSION constant below to a new tag.
2. Re-freeze the affected values from the new snapshot.
3. Update METHODOLOGY.md with the new capture window.

Do *not* simply loosen tolerances to make the test pass. The whole
point of this file is to make drift visible.
"""

from __future__ import annotations

from typing import Final

# The snapshot version these expectations were frozen against. When the
# scraper is re-run and the snapshot meaningfully updated, bump this and
# re-derive any values that legitimately changed.
SNAPSHOT_VERSION: Final[str] = "1.0.0"

# Tolerance (percentage points) when comparing recomputed rates against
# the article's published values. The shipped snapshot is captured from
# the upstream warehouse on a date later than article publication, so a
# small amount of legitimate drift (recategorized votes, late-indexed
# meetings) is expected. We permit 0.5pp slack on aggregate metrics; if
# drift exceeds that, something has changed materially and the gap
# should be investigated rather than papered over.
RATE_TOLERANCE_PP: Final[float] = 0.5

# ---------------------------------------------------------------------------
# Headline summary (article DATA.summary)
# ---------------------------------------------------------------------------

ANN_ARBOR_DISSENT_RATE_PCT: Final[float] = 18.19
"""Council-only dissent rate, 2008–2024."""

NATIONAL_DISSENT_RATE_PCT: Final[float] = 1.59
"""Cross-city average across 142 Legistar instances. Out of scope for v1
to recompute — depends on the broader 290-city dataset."""

ANN_ARBOR_TOTAL_VOTES: Final[int] = 53_207
ANN_ARBOR_TOTAL_PERSONS: Final[int] = 409
ANN_ARBOR_RAZOR_THIN_VOTES: Final[int] = 30
HAYNER_DISSENT_RATE_PCT: Final[float] = 46.9

# ---------------------------------------------------------------------------
# Yearly dissent (article DATA.yearlyDissent)
# ---------------------------------------------------------------------------

# (year, yea, nay, dissent_rate_pct)
YEARLY_DISSENT: Final[tuple[tuple[int, int, int, float], ...]] = (
    (2008, 686, 185, 21.2),
    (2009, 1202, 180, 13.0),
    (2010, 1427, 227, 13.7),
    (2011, 1681, 362, 17.7),
    (2012, 1900, 418, 18.0),
    (2013, 2284, 361, 13.6),
    (2014, 2565, 498, 16.3),
    (2015, 1694, 482, 22.2),
    (2016, 1743, 393, 18.4),
    (2017, 1607, 291, 15.3),
    (2018, 2507, 553, 18.1),
    (2019, 2844, 725, 20.3),
    (2020, 3088, 748, 19.5),
    (2021, 2745, 774, 22.0),
    (2022, 1795, 443, 19.8),
    (2023, 781, 110, 12.3),
    (2024, 355, 80, 18.4),
)

# ---------------------------------------------------------------------------
# Top members by dissent rate (article DATA.members, 200+ votes)
# ---------------------------------------------------------------------------

# (name, total_substantive_votes, nay_votes, dissent_rate_pct)
MEMBER_DISSENT: Final[tuple[tuple[str, int, int, float], ...]] = (
    ("Jeff Hayner", 994, 342, 46.9),
    ("Jack Eaton", 1279, 303, 32.0),
    ("Jane Lumm", 1648, 362, 32.0),
    ("Ali Ramlawi", 949, 233, 31.5),
    ("Sumi Kailasapathy", 885, 177, 30.6),
    ("Anne Bannister", 696, 166, 30.1),
    ("Kathy Griswold", 938, 218, 29.7),
    ("Chip Smith", 950, 198, 29.2),
    ("Mike Anglin", 1099, 202, 28.1),
    ("Julie Grand", 1686, 310, 26.7),
    ("Elizabeth Nelson", 1083, 230, 26.4),
    ("Christopher Taylor", 2630, 450, 25.4),
    ("Travis Radina", 688, 101, 25.1),
    ("Sabra Briere", 1612, 202, 17.9),
    ("Lisa Disch", 849, 106, 18.4),
    ("Zachary Ackerman", 1277, 160, 16.3),
    ("Erica Briggs", 1249, 134, 16.2),
)

# ---------------------------------------------------------------------------
# Pairwise agreement extremes (article DATA.pairsLow / pairsHigh)
# ---------------------------------------------------------------------------

# (member_a, member_b, shared_substantive_votes, agreement_pct)
PAIRS_LOW: Final[tuple[tuple[str, str, int, float], ...]] = (
    ("Jeff Hayner", "Lisa Disch", 293, 32.4),
    ("Jeff Hayner", "Jen Eyer", 289, 33.6),
    ("Erica Briggs", "Jeff Hayner", 289, 34.9),
    ("Jeff Hayner", "Linh Song", 286, 35.0),
    ("Jeff Hayner", "Travis Radina", 294, 37.1),
)

PAIRS_HIGH: Final[tuple[tuple[str, str, int, float], ...]] = (
    ("Sara Hammerschmidt", "Shannan Gibb-Randall", 204, 98.5),
    ("Elizabeth Sauve", "Sara Hammerschmidt", 213, 98.6),
    ("Anna Epperson", "David Rochlen", 214, 98.6),
    ("Erica Briggs", "Julie Weatherbee", 110, 99.1),
)

# ---------------------------------------------------------------------------
# Razor-thin votes (article DATA.closestVotes — sample, not exhaustive)
# ---------------------------------------------------------------------------

# (date_iso, title_substring, split, result)
RAZOR_THIN_SAMPLES: Final[tuple[tuple[str, str, str, str], ...]] = (
    ("2024-09-16", "Leaf blower", "5-5", "Failed"),
    ("2022-12-05", "Stadium/Maple", "6-5", "Passed"),
    ("2022-10-03", "COVID-19 local emergency", "6-5", "Passed"),
    ("2022-05-16", "FY2023 budget", "5-5", "Failed"),
    ("2021-05-17", "FY2022 budget", "6-5", "Passed"),
    ("2020-10-19", "Gelman", "6-5", "Passed"),
    ("2020-06-01", "water rate", "6-5", "Passed"),
)
