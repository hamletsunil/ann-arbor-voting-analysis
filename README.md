# Ann Arbor Voting Analysis

Reproducible analysis of Ann Arbor City Council voting records from the
public Legistar API. Companion code for ["The City That Won't Agree"](https://district.myhamlet.com/articles/ann-arbor-divided),
published in *The District*.

The article's headline finding: between 2008 and 2024, Ann Arbor's
council had a **dissent rate of 18.19 %** — the highest of the 142 U.S.
cities Legistar covers. This repository contains the data and the code
needed to verify that number, plus the four supporting analyses (yearly
trend, individual-member dissent, pairwise agreement, razor-thin votes).

If you have Python 3.11 installed, you can reproduce every chart in the
article in roughly 30 seconds. If you don't trust our snapshot, you can
re-fetch it from `a2gov.legistar.com` yourself in about an hour.

## Quickstart

```bash
git clone https://github.com/hamletsunil/ann-arbor-voting-analysis.git
cd ann-arbor-voting-analysis
pip install -e ".[notebook]"

# Walk through the analysis end-to-end
jupyter lab notebooks/ann_arbor_dissent.ipynb

# Or print the headline numbers from the command line
a2-voting analyze
```

The shipped snapshot in `data/snapshot/` is the same one used to write
the article. Its SHA256 hashes are recorded in
`data/snapshot/snapshot_manifest.json`.

## What this repo computes

| Metric                         | Article value      | Source                 |
| ------------------------------ | ------------------ | ---------------------- |
| Ann Arbor dissent rate         | 18.19 %            | `metrics.city_dissent_rate` |
| Yearly dissent (2008–2024)     | 12.3–22.2 %        | `metrics.yearly_dissent`    |
| Top member dissent (Hayner)    | 46.9 %             | `metrics.member_dissent`    |
| Pairwise low (Hayner / Disch)  | 32.4 % over 293    | `metrics.pairwise_agreement`|
| Razor-thin votes               | 30 (6-5 / 5-5)     | `razor_thin.razor_thin_votes` |

The within-Ann-Arbor numbers are computed over the full Ann Arbor record
(City Council plus commissions and committees) — that's how the article
arrives at 53,207 votes and 18.19 % dissent. The cross-city ranking the
article cites is computed over each city's council only, but that
comparison is out of scope for v1 of this repo.

See [`METHODOLOGY.md`](./METHODOLOGY.md) for definitions, the
normalization table, the pairwise threshold, and known limitations.

## Refreshing the data

The shipped snapshot is frozen at v1.0.0. To pull a fresh one:

```bash
a2-voting scrape --output data/snapshot
pytest tests/test_snapshot_integrity.py
```

A full scrape takes 30–60 minutes (rate-limited to 0.25 s between
requests, several thousand event-item nested calls). Re-running is
idempotent: it overwrites the snapshot in place. The integrity tests
will warn you if a refresh moves the numbers far enough to be worth
re-checking against the article.

## Repo layout

```
ann-arbor-voting-analysis/
├── README.md                  # This file
├── METHODOLOGY.md             # Definitions, formulas, caveats
├── CITATION.cff               # How to cite this work
├── pyproject.toml             # Dependencies, lint/type config
├── notebooks/
│   └── ann_arbor_dissent.ipynb
├── src/a2_voting/
│   ├── scrape.py              # Single-city Legistar client
│   ├── load.py                # CSV → typed DataFrames
│   ├── normalize.py           # Vote-value enum + mapping table
│   ├── metrics.py             # Rate, yearly, member, pairwise
│   ├── razor_thin.py          # 6-5 / 5-5 detection
│   └── cli.py                 # `a2-voting` entry point
├── data/snapshot/             # Frozen CSVs + SHA256 manifest
├── data/derived/              # Reproduced from snapshot by the notebook
├── tests/
│   ├── expected_values.py     # Frozen article numbers (regression spec)
│   ├── test_normalize.py
│   ├── test_metrics.py
│   ├── test_razor_thin.py
│   └── test_snapshot_integrity.py
└── figures/                   # PNG exports for GitHub preview
```

## Development

```bash
pip install -e ".[dev]"
ruff check src tests
ruff format --check src tests
mypy
pytest -v
```

CI (`.github/workflows/ci.yml`) runs the same checks on every PR
against Python 3.11 and 3.12.

## Licensing

- **Code**: MIT (see `LICENSE`).
- **Snapshot data** in `data/snapshot/`: dedicated to the public domain
  under CC0 (see `LICENSE-DATA`). The data is derived from public
  records published by the City of Ann Arbor.

Attribution is appreciated but not required. A suggested citation lives
in `CITATION.cff`.

## Caveats worth reading before quoting numbers

1. The cross-city ranking (142 cities, 1.59 % national average) is
   reported in the article from a broader dataset and is **not**
   recomputed here. v1 of this repo focuses on within-Ann-Arbor
   metrics; cross-city replication would require the full Hamlet
   warehouse.
2. Faction labels ("Protector" / "Striver") are journalist-assigned, not
   algorithmic. Don't treat them as a feature of the data.
3. Several long-serving members appear under multiple `person_id`s in
   Legistar due to system imports. We do not de-duplicate; the
   aggregate effect is < 0.05 pp.

Full caveats in [`METHODOLOGY.md`](./METHODOLOGY.md) §9.

## Questions / corrections

Open an issue on GitHub. If you spot a methodology error or a number
that doesn't reproduce, that's exactly the kind of feedback this repo
exists for.
