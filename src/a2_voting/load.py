"""Load snapshot CSVs into typed pandas DataFrames.

Every function here is the *only* entrypoint for converting on-disk CSVs
into the in-memory schema documented in :mod:`a2_voting.metrics`. Doing
the loading and normalization in one place keeps the rest of the package
free of string-to-enum coercion and date parsing.

The expected directory layout is::

    data/snapshot/
    ├── persons.csv
    ├── events.csv
    ├── matters.csv
    ├── event_items.csv
    ├── votes.csv
    ├── roll_calls.csv
    └── snapshot_manifest.json

A snapshot frozen at v1.0.0 ships with the package; readers can rebuild
it from scratch with ``a2-voting scrape``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from a2_voting.normalize import normalize_vote_value


def snapshot_dir(root: Path | None = None) -> Path:
    """Return the snapshot directory, defaulting to ``./data/snapshot``."""
    if root is None:
        root = Path.cwd()
    return root / "data" / "snapshot"


def load_persons(snapshot: Path) -> pd.DataFrame:
    """Load the persons CSV.

    Columns: ``person_id`` (int), ``full_name`` (str), ``active`` (bool).
    """
    df = pd.read_csv(snapshot / "persons.csv")
    df["person_id"] = df["person_id"].astype("int64")
    df["full_name"] = df["full_name"].astype("string")
    if "active" in df.columns:
        df["active"] = df["active"].astype("boolean")
    return df


def load_events(snapshot: Path) -> pd.DataFrame:
    """Load the events CSV.

    Columns: ``event_id``, ``event_date`` (datetime), ``body_id``,
    ``body_name``.
    """
    df = pd.read_csv(snapshot / "events.csv", parse_dates=["event_date"])
    df["event_id"] = df["event_id"].astype("int64")
    df["body_id"] = df["body_id"].astype("Int64")
    df["body_name"] = df["body_name"].astype("string")
    return df


def load_matters(snapshot: Path) -> pd.DataFrame:
    """Load the matters CSV.

    Columns: ``matter_id``, ``title``, ``type_name``, ``status_name``,
    ``intro_date`` (datetime, nullable).
    """
    df = pd.read_csv(snapshot / "matters.csv", parse_dates=["intro_date"])
    df["matter_id"] = df["matter_id"].astype("int64")
    return df


def load_event_items(snapshot: Path) -> pd.DataFrame:
    """Load the event_items CSV (agenda items within each meeting).

    Columns: ``event_item_id``, ``event_id``, ``matter_id`` (nullable),
    ``title``, ``action_name``.
    """
    df = pd.read_csv(snapshot / "event_items.csv")
    df["event_item_id"] = df["event_item_id"].astype("int64")
    df["event_id"] = df["event_id"].astype("int64")
    df["matter_id"] = df["matter_id"].astype("Int64")
    return df


def load_votes(snapshot: Path) -> pd.DataFrame:
    """Load the votes CSV and normalize vote values.

    Joins events for ``event_date``, ``body_id``, ``body_name``. The
    resulting DataFrame matches the schema documented in
    :mod:`a2_voting.metrics`.

    Rows with a null ``value_name`` are dropped: they correspond to
    placeholder Vote records the API returns where no vote was actually
    cast (e.g., the body recorded the matter but no roll-call took
    place). They are not "unknown vote values" — they are absent votes.

    Otherwise, unknown vote values raise: if a row has a string we have
    not seen before, the load fails loudly so the new variant can be
    added to the normalization table rather than silently bucketed.
    """
    votes = pd.read_csv(snapshot / "votes.csv")
    votes["vote_id"] = votes["vote_id"].astype("int64")
    votes["event_item_id"] = votes["event_item_id"].astype("int64")
    votes["person_id"] = votes["person_id"].astype("Int64")
    votes["person_name"] = votes["person_name"].astype("string")
    votes["value_name"] = votes["value_name"].astype("string")

    # Drop rows where Legistar recorded a Vote object with no value cast.
    # These are not substantive votes and don't belong in any rate calculation.
    votes = votes[votes["value_name"].notna()].reset_index(drop=True)

    # Normalize once, at load time. Downstream code should never see raw strings.
    votes["value"] = votes["value_name"].map(normalize_vote_value)

    # Join event_items -> events for date/body context.
    items = load_event_items(snapshot)[["event_item_id", "event_id"]]
    events = load_events(snapshot)[["event_id", "event_date", "body_id", "body_name"]]
    return votes.merge(items, on="event_item_id", how="left").merge(
        events, on="event_id", how="left"
    )


def load_manifest(snapshot: Path) -> dict[str, object]:
    """Return the snapshot manifest (capture date, row counts, SHA256s)."""
    with (snapshot / "snapshot_manifest.json").open() as f:
        manifest: dict[str, object] = json.load(f)
        return manifest
