# Methodology

This document is the source-of-truth for every number reported in the
companion article, ["The City That Won't Agree"](https://district.myhamlet.com/articles/ann-arbor-divided),
published in *The District* in 2026. The code in this repository implements
the procedures described below; if the two ever disagree, the code is
authoritative and this document is a bug.

The aim is twofold: a curious resident with a Python install should be
able to reproduce the headline numbers in under five minutes from the
snapshot we ship; an analyst who wants to verify the data against the
public record should be able to refresh the snapshot from
`a2gov.legistar.com` themselves.

---

## 1. Data source

All voting data comes from the public Legistar Web API:

- **Base URL**: `https://webapi.legistar.com/v1/a2gov/`
- **Instance**: Ann Arbor's Legistar deployment, `a2gov.legistar.com`
- **Coverage window**: Council and committee meetings from 2007 (the
  earliest event in the API) through the snapshot capture date (see
  `data/snapshot/snapshot_manifest.json`).

The Legistar API is unauthenticated and publicly documented. We touch
six endpoints: `Persons`, `Events`, `Matters`, `Events/{id}/EventItems`,
`EventItems/{id}/Votes`, `EventItems/{id}/RollCalls`. The full scrape is
implemented in `src/a2_voting/scrape.py` and writes plain CSV files to
`data/snapshot/`.

We deliberately do **not** preserve the full raw JSON response. Each
field that survives into the snapshot is named explicitly in
`scrape.py`. Adding a column requires a code change, which makes schema
drift visible in version control rather than silent.

## 2. Sample

The within-Ann-Arbor metrics in this repository — overall dissent rate,
yearly trend, individual-member rate, pairwise agreement — are computed
over **every Ann Arbor body**: City Council plus all commissions,
boards, and committees that record roll-call votes through Legistar.
That matches the article's headline numbers (53,207 individual votes,
409 unique people, 5,440 meetings, 18.19 % overall dissent).

The article's **cross-city** comparison is a different sample: it
restricts every city to its own City Council to avoid an apples-to-
oranges problem (some cities push contentious items down to commissions,
others handle them at council, consent agendas vary). That cross-city
restriction is **not implemented in this repository**. The cross-city
numbers (142 cities, 8.1 million votes, 1.59 % national average) come
from the broader Hamlet warehouse and are out of scope for v1.

The one place where this repo does filter to City Council:

- The **9-member Protector-majority heatmap** (2018–2020). The members
  are City Council members and the article's heatmap shows their
  council-vote agreement, so the notebook applies the council filter
  there.
- **Razor-thin classification.** A 6-5 or 5-5 split only meaningfully
  describes the typical 11-seat council. Smaller bodies (5-member
  commissions etc.) would generate spurious "razor-thin" hits at every
  3-2 vote.

Snapshot row counts ship in `snapshot_manifest.json`. Approximate scale:

| Entity        | Count     |
| ------------- | --------- |
| Persons       | 1,756     |
| Events        | 5,440     |
| Matters       | 30,675    |
| Event items   | 121,469   |
| Votes         | 53,207    |
| Roll calls    | 32,884    |

## 3. Normalization

Legistar instances do not enforce a single vocabulary for vote values.
Across the dataset we observe `Yea`, `Aye`, `Affirmative`, `Yes` for the
same conceptual outcome, plus several variants of `Abstain`, `Absent`,
and `Recused`. We collapse them to a five-value enum:

| Canonical value | Aliases (case-insensitive)                                      | Use in metrics             |
| --------------- | --------------------------------------------------------------- | -------------------------- |
| `YEA`           | yea, yes, aye, ayes, affirmative, for, in favor, approved       | numerator and denominator  |
| `NAY`           | nay, nays, no, noes, negative, against, opposed, rejected       | numerator and denominator  |
| `ABSTAIN`       | abstain, abstained, abstention, abstaining                      | excluded from both         |
| `ABSENT`        | absent, not present, excused                                    | excluded from both         |
| `OTHER`         | recused, conflict (of interest), non-voting, did not vote       | excluded from both         |

The mapping is in `src/a2_voting/normalize.py`. Unknown strings raise
rather than being silently bucketed: silent bucketing is exactly how
dissent rates get inflated when Legistar introduces a new value and
nobody notices for months.

A vote is **substantive** when it normalizes to YEA or NAY. Only
substantive votes enter rate denominators.

## 4. Definitions

Let *V* be the multiset of substantive votes. For an entity *e* (the
whole city, a year, a member, a pair of members), let *Vₑ* be the votes
attributable to *e*, and let *Nₑ* be the count of NAY votes within *Vₑ*.

### Dissent rate

```
dissent_rate(e) = |Nₑ| / |Vₑ|     (expressed as a percentage)
```

For the city headline, *e* is the entire Ann Arbor vote set across all
bodies, 2007–present. The article's published value is **18.19 %**;
this repository's snapshot reproduces it within 0.5 percentage points
(see §10).

For yearly trend, *e* is all Ann Arbor votes within a single calendar
year. For member dissent, *e* is the substantive votes cast by one
person (`person_id`).

### Worked example

A council member casts 200 substantive votes — 150 YEA and 50 NAY — and
also abstains 20 times. Their dissent rate is `50 / (150 + 50) = 25.0 %`.
The 20 abstentions are not in the denominator: had we included them, an
otherwise consistent voter who happens to recuse from one in ten items
(say, every conflicted real-estate matter) would appear less dissenting
than they truly are on the items they did vote on.

### Pairwise agreement

For a pair of members (a, b), let *S* be the set of agenda items where
*both* cast a substantive vote. Let *A* be the subset of *S* on which
they cast the same value:

```
agreement(a, b) = |A| / |S|       (percentage)
```

Items where only one of the pair voted substantively are excluded from
*both* numerator and denominator for that pair. We require `|S| ≥ 50`
before reporting; below that, the rate is too noisy to interpret. The
threshold is a named constant (`MIN_SHARED_SUBSTANTIVE_VOTES`) in
`src/a2_voting/metrics.py`.

### Razor-thin votes

An agenda item is razor-thin when `|YEA - NAY| ≤ 1`. That covers both
6-5 splits (one-vote margin, passed) and 5-5 ties (failed for lack of
majority on a typical 11-seat council). Implemented in
`src/a2_voting/razor_thin.py`.

## 5. Pairwise constraint

The 50-vote minimum is empirical, not theoretical. Below 50 shared
substantive votes, the standard error on a binary-outcome proportion is
large enough that 95 % confidence intervals span tens of percentage
points, which would let visually striking pairs into the chart on the
strength of statistical noise. Members with overlapping council tenure
typically share several hundred substantive votes; pairs with fewer
than 50 are usually transient overlaps not worth featuring.

## 6. Faction labels

The "Protector" and "Striver" labels in the article are **not
algorithmic**. They originate from local political analysis by Sam
Firke (2020), the *Ann Arbor Observer*, and Dave Askins (2019), and are
used in the article as conventional shorthand. Askins' own
multidimensional-scaling analysis found that only 14 of 100 roll-call
votes split strictly along these lines, cautioning against
oversimplified two-faction framing. We use the labels because they are
the lingua franca of Ann Arbor council-watchers; we do not attempt to
classify members by an algorithm.

This repository therefore does **not** ship a faction-assignment
function. Members appear in `member_dissent` output unlabeled.

Sources:

- Sam Firke, ["The Factions of Ann Arbor City Politics and Why They're a Problem"](https://samfirke.com/2020/06/29/the-factions-of-ann-arbor-city-politics-and-why-theyre-a-problem/)
- Dave Askins, ["Analysis: Breaking Down the Two-Faction Framing"](https://daveaskins.com/2019/06/09/analysis-breaking-down-the-two-faction-framing-of-ann-arbors-city-council-politics/)

## 7. Razor-thin classification

A razor-thin item is one whose absolute YEA-NAY margin is at most one.
The constant `RAZOR_THIN_MARGIN` in `razor_thin.py` is exposed in case
analysts want to widen the threshold (e.g., `2` for 7-4 votes), but the
article's count of 30 razor-thin votes uses the default `1`. Each item
in the article was cross-checked against the published meeting minutes
on `a2gov.legistar.com` before publication.

## 8. Yearly trend caveat

The 2023 dissent rate of **12.3 %** is computed over a much smaller
sample than other years (only 891 substantive votes vs. 3,000+ in
typical years). The dip is real in the data but the year-over-year
variance is meaningfully wider than the surrounding years. The article
footnotes this; the snapshot integrity test allows ±0.5pp slack on
per-year values for that reason.

## 9. Limitations

1. **Vote-value encoding varies.** We normalize what we can see;
   rare values that don't appear in the test fixture may surface in
   future snapshots and cause the loader to error. Add new variants to
   `_VOTE_VALUE_MAP` after verifying their semantics.
2. **Consent agendas distort cross-city comparison.** Cities with
   aggressive consent practices report many fewer recorded NAYs than
   cities that vote on every item individually. This is a meaningful
   confound for the 142-city ranking the article cites; it is *not* a
   confound for the within-Ann-Arbor metrics this repo computes.
3. **Keyword matching against agenda titles is imprecise.** An item
   titled "Police Department budget" may not be "about" policing in any
   contentious sense. The article uses keyword analysis only as
   illustrative color; the headline numbers do not depend on it.
4. **The Legistar API is the only source.** Some councils discuss items
   that never receive a roll-call vote (consent agenda, voice votes
   without dissent, items pulled). These do not appear in our analysis
   and could not, by definition, contribute to a "dissent" measure.
5. **Identity drift.** A handful of long-serving members appear in
   Legistar under multiple `person_id`s due to imports from older
   systems. We do not de-duplicate; the effect on aggregate rates is
   negligible (less than 0.05pp).

## 10. Reproducibility

The shipped snapshot (`data/snapshot/`) was captured at the date and
git commit recorded in `snapshot_manifest.json`. To reproduce from
scratch:

```bash
pip install -e .
a2-voting scrape --output data/snapshot
pytest tests/test_snapshot_integrity.py
```

A full scrape of Ann Arbor takes 30–60 minutes on a typical residential
connection, dominated by the per-event-item nested calls (one for
Votes, one for RollCalls). The scraper is idempotent: re-running
overwrites the snapshot. SHA256 hashes in the manifest let any reader
detect whether their snapshot matches the one used for the article.

For the published article specifically, we cite the v1.0.0 tag of this
repository, which captures the exact snapshot underpinning every
quoted number.

## 11. How to cite

Machine-readable citation metadata is in `CITATION.cff`. Suggested
human-readable forms:

> Rajaraman, S. (2026). *Ann Arbor Voting Analysis* (v1.0.0)
> [Computer software]. https://github.com/hamletsunil/ann-arbor-voting-analysis

> Rajaraman, S. (2026). The City That Won't Agree: Ann Arbor's
> Contentious Council. *The District*.
> https://district.myhamlet.com/articles/ann-arbor-divided
