"""Command-line entry point.

Two subcommands::

    a2-voting scrape  [--output PATH]   # Re-fetch the snapshot from Legistar
    a2-voting analyze [--snapshot PATH] # Print headline numbers from the snapshot

The scraper and the analysis are decoupled — readers who don't trust
the shipped snapshot can run ``scrape`` to regenerate it (about an
hour) and then re-run ``analyze`` to confirm they get the same headline
numbers as the article.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from a2_voting import __version__
from a2_voting.load import load_votes
from a2_voting.metrics import (
    city_dissent_rate,
    member_dissent,
    yearly_dissent,
)
from a2_voting.scrape import scrape_all


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="a2-voting",
        description="Reproducible analysis of Ann Arbor City Council voting records.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    scrape_p = sub.add_parser(
        "scrape",
        help="Fetch fresh data from a2gov.legistar.com and write a snapshot.",
    )
    scrape_p.add_argument(
        "--output",
        type=Path,
        default=Path("data/snapshot"),
        help="Snapshot directory. Defaults to data/snapshot/ relative to CWD.",
    )

    analyze_p = sub.add_parser(
        "analyze",
        help="Compute headline numbers (city / yearly / member dissent) from the snapshot.",
    )
    analyze_p.add_argument(
        "--snapshot",
        type=Path,
        default=Path("data/snapshot"),
        help="Snapshot directory to load. Defaults to data/snapshot/.",
    )
    return parser


def _cmd_scrape(args: argparse.Namespace) -> int:
    counts = scrape_all(args.output, scraper_version=__version__)
    print(f"Wrote snapshot to {args.output} ({counts['votes']:,} votes).")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    snapshot: Path = args.snapshot
    if not snapshot.exists():
        print(f"snapshot not found: {snapshot}", file=sys.stderr)
        return 2

    votes = load_votes(snapshot)

    print(f"Loaded {len(votes):,} votes from {snapshot}.\n")

    # The article's headline rate and yearly trend are computed over the full
    # Ann Arbor record (all bodies). The "City Council only" filter is reserved
    # for the cross-city comparison (out of scope for this repo).
    print(f"Ann Arbor overall dissent rate:  {city_dissent_rate(votes):.2f}%")

    council = votes[votes["body_name"].str.contains("City Council", na=False, case=False)]
    print(f"City Council subset (reference): {city_dissent_rate(council):.2f}%")

    print("\nYearly dissent (all bodies):")
    yr = yearly_dissent(votes)
    for _, row in yr.iterrows():
        print(
            f"  {int(row['year'])}  yea={int(row['yea']):>5}  "
            f"nay={int(row['nay']):>4}  rate={row['rate']:>5.1f}%"
        )

    print("\nTop dissenting members (>=200 substantive votes):")
    md = member_dissent(votes).head(10)
    for _, row in md.iterrows():
        print(
            f"  {row['name']:<28} votes={int(row['votes']):>5}  "
            f"nay={int(row['nay']):>4}  rate={row['rate']:>5.1f}%"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "scrape":
        return _cmd_scrape(args)
    if args.cmd == "analyze":
        return _cmd_analyze(args)
    parser.error(f"unknown command: {args.cmd}")
    return 2  # unreachable


if __name__ == "__main__":
    raise SystemExit(main())
