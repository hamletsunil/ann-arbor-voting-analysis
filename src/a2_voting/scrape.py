"""Single-city Legistar scraper for Ann Arbor.

Hits the public Legistar Web API (``https://webapi.legistar.com/v1/a2gov/``)
and writes six CSVs plus a SHA256 manifest into a snapshot directory.
The shape and pagination are taken directly from the upstream
``legistar-data`` warehouse scraper, but everything specific to that
project's PostgreSQL warehouse, multi-city orchestration, and resumable
scrape-progress table has been removed.

Why CSV and not SQLite or PostgreSQL? Two reasons:

1. **Auditability.** A reader can open ``votes.csv`` in any spreadsheet,
   sort by ``person_name``, and verify a specific member's votes against
   the published meeting minutes on a2gov.legistar.com. Binary databases
   need a tool to inspect.

2. **Reproducibility.** A SHA256 manifest of plain CSVs is trivially
   reproducible across machines; a SQLite file's bytes depend on insert
   order, page allocation, and journal mode.

Pagination, retry, and rate-limiting follow the Legistar Web API's
documented limits (250ms between requests, exponential backoff on 5xx).

See ``METHODOLOGY.md`` §1 ("Data source") and §10 ("Reproducibility").
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import time
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LEGISTAR_API_BASE: Final[str] = "https://webapi.legistar.com/v1"
"""Base URL of the public Legistar Web API."""

CITY_SLUG: Final[str] = "a2gov"
"""Ann Arbor's Legistar instance slug. Visible in the meeting-portal URL."""

PAGE_SIZE: Final[int] = 500
"""OData ``$top`` page size. 500 is the largest the API reliably honors."""

RATE_LIMIT_DELAY: Final[float] = 0.25
"""Seconds between requests. Respects the upstream's published guidance."""

MAX_RETRIES: Final[int] = 5
"""How many times to retry a 5xx or transport error before giving up."""

REQUEST_TIMEOUT: Final[int] = 60
"""Per-request HTTP timeout, in seconds."""

USER_AGENT: Final[str] = (
    "a2-voting-analysis/1.0 (+https://github.com/hamletsunil/ann-arbor-voting-analysis)"
)

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Rate-limited HTTP client
# ---------------------------------------------------------------------------


class LegistarClient:
    """Minimal, polite HTTP client for the Legistar Web API.

    Enforces a configurable inter-request delay and retries 429 / 5xx
    responses with exponential backoff. Other 4xx responses surface as
    ``None`` rather than exceptions, matching the upstream warehouse's
    contract.
    """

    def __init__(self, *, delay: float = RATE_LIMIT_DELAY) -> None:
        """Initialize the client with a configurable inter-request delay (seconds)."""
        self.delay = delay
        self._last_request: float = 0.0
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    def get(self, url: str, params: dict[str, str] | None = None) -> Any:
        """Issue a rate-limited GET, returning the parsed JSON body or None."""
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)

        for attempt in range(1, MAX_RETRIES + 1):
            self._last_request = time.monotonic()
            try:
                resp = self._session.get(url, params=params, timeout=REQUEST_TIMEOUT)
            except requests.RequestException as exc:
                wait = min(2**attempt, 10)
                log.warning(
                    "transport error attempt %d/%d (wait %ds): %s", attempt, MAX_RETRIES, wait, exc
                )
                time.sleep(wait)
                continue

            if resp.ok:
                return resp.json()

            if resp.status_code == 429:
                wait = float(resp.headers.get("Retry-After", 2**attempt))
                log.warning("rate limited (429), sleeping %.1fs", wait)
                time.sleep(wait)
                continue

            if resp.status_code >= 500:
                wait = min(2**attempt, 10)
                log.warning(
                    "server %d on %s, retry %d/%d in %ds",
                    resp.status_code,
                    url,
                    attempt,
                    MAX_RETRIES,
                    wait,
                )
                time.sleep(wait)
                continue

            # 4xx other than 429 — give up. The upstream API uses 404 to
            # signal "no nested records for this parent", which is normal.
            return None

        log.warning("retries exhausted for %s", url)
        return None

    def paged(self, url: str) -> Iterator[dict[str, Any]]:
        """Yield records from a paginated endpoint until exhausted."""
        skip = 0
        while True:
            page = self.get(url, params={"$top": str(PAGE_SIZE), "$skip": str(skip)})
            if not page or not isinstance(page, list):
                return
            yield from page
            if len(page) < PAGE_SIZE:
                return
            skip += PAGE_SIZE


# ---------------------------------------------------------------------------
# CSV emitters
# ---------------------------------------------------------------------------
#
# Each function below scrapes one or more Legistar endpoints and writes a
# single CSV. Field projections are deliberate — we keep the columns the
# analysis actually uses, not every field the API returns. The full raw
# JSON is not preserved here on purpose; if you need a field that isn't
# emitted, add it explicitly so the schema change shows up in code review.


def _write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> int:
    """Write rows to a CSV; return the number of rows written."""
    n = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            n += 1
    return n


def scrape_persons(client: LegistarClient, snapshot: Path) -> int:
    """Persons (council members and other named officials)."""
    url = f"{LEGISTAR_API_BASE}/{CITY_SLUG}/Persons"
    rows = (
        {
            "person_id": rec.get("PersonId"),
            "full_name": rec.get("PersonFullName"),
            "first_name": rec.get("PersonFirstName"),
            "last_name": rec.get("PersonLastName"),
            "active": int(rec.get("PersonActiveFlag") or 0),
            "email": rec.get("PersonEmail"),
        }
        for rec in client.paged(url)
        if rec.get("PersonId") is not None
    )
    return _write_csv(
        snapshot / "persons.csv",
        ["person_id", "full_name", "first_name", "last_name", "active", "email"],
        rows,
    )


def scrape_events(client: LegistarClient, snapshot: Path) -> int:
    """Events (meetings of council, committees, commissions)."""
    url = f"{LEGISTAR_API_BASE}/{CITY_SLUG}/Events"
    rows = (
        {
            "event_id": rec.get("EventId"),
            "event_date": rec.get("EventDate"),
            "event_time": rec.get("EventTime"),
            "body_id": rec.get("EventBodyId"),
            "body_name": rec.get("EventBodyName"),
            "location": rec.get("EventLocation"),
        }
        for rec in client.paged(url)
        if rec.get("EventId") is not None
    )
    return _write_csv(
        snapshot / "events.csv",
        ["event_id", "event_date", "event_time", "body_id", "body_name", "location"],
        rows,
    )


def scrape_matters(client: LegistarClient, snapshot: Path) -> int:
    """Matters (the legislative items: ordinances, resolutions, etc.)."""
    url = f"{LEGISTAR_API_BASE}/{CITY_SLUG}/Matters"
    rows = (
        {
            "matter_id": rec.get("MatterId"),
            "file_number": rec.get("MatterFile"),
            "title": (rec.get("MatterTitle") or "")[:2000],
            "type_name": rec.get("MatterTypeName"),
            "status_name": rec.get("MatterStatusName"),
            "intro_date": rec.get("MatterIntroDate"),
        }
        for rec in client.paged(url)
        if rec.get("MatterId") is not None
    )
    return _write_csv(
        snapshot / "matters.csv",
        ["matter_id", "file_number", "title", "type_name", "status_name", "intro_date"],
        rows,
    )


def scrape_event_items_and_votes(
    client: LegistarClient,
    snapshot: Path,
) -> tuple[int, int, int]:
    """Walk every event, fetch its EventItems, then each item's Votes/RollCalls.

    The Legistar API exposes Votes and RollCalls only as nested resources
    under EventItems, not as a top-level endpoint. So we paginate Events,
    then for each Event fetch EventItems, then for each EventItem fetch
    Votes and RollCalls.

    Returns:
        ``(num_event_items, num_votes, num_roll_calls)``.
    """
    # We first need the list of event IDs we just wrote. Re-reading
    # events.csv keeps this function decoupled from the scrape order
    # — if a future reader runs only this step they'll still get the
    # right list.
    import csv as _csv

    with (snapshot / "events.csv").open(encoding="utf-8") as f:
        event_ids = [int(row["event_id"]) for row in _csv.DictReader(f)]

    items_path = snapshot / "event_items.csv"
    votes_path = snapshot / "votes.csv"
    rollcalls_path = snapshot / "roll_calls.csv"

    item_fields = ["event_item_id", "event_id", "matter_id", "title", "action_name", "passed"]
    vote_fields = ["vote_id", "event_item_id", "person_id", "person_name", "value_name"]
    rc_fields = ["roll_call_id", "event_item_id", "person_id", "person_name", "value_name"]

    items_path.parent.mkdir(parents=True, exist_ok=True)
    n_items = n_votes = n_rcs = 0

    with (
        items_path.open("w", newline="", encoding="utf-8") as fi,
        votes_path.open("w", newline="", encoding="utf-8") as fv,
        rollcalls_path.open("w", newline="", encoding="utf-8") as frc,
    ):
        item_writer = csv.DictWriter(fi, fieldnames=item_fields, extrasaction="ignore")
        vote_writer = csv.DictWriter(fv, fieldnames=vote_fields, extrasaction="ignore")
        rc_writer = csv.DictWriter(frc, fieldnames=rc_fields, extrasaction="ignore")
        item_writer.writeheader()
        vote_writer.writeheader()
        rc_writer.writeheader()

        for i, event_id in enumerate(event_ids, 1):
            items = client.get(f"{LEGISTAR_API_BASE}/{CITY_SLUG}/Events/{event_id}/EventItems")
            if not items or not isinstance(items, list):
                continue

            for item in items:
                item_id = item.get("EventItemId")
                if item_id is None:
                    continue
                item_writer.writerow(
                    {
                        "event_item_id": item_id,
                        "event_id": event_id,
                        "matter_id": item.get("EventItemMatterId"),
                        "title": (item.get("EventItemTitle") or "")[:2000],
                        "action_name": item.get("EventItemActionName"),
                        "passed": item.get("EventItemPassedFlag"),
                    }
                )
                n_items += 1

                # Votes
                votes = client.get(f"{LEGISTAR_API_BASE}/{CITY_SLUG}/EventItems/{item_id}/Votes")
                if isinstance(votes, list):
                    for v in votes:
                        if v.get("VoteId") is None:
                            continue
                        vote_writer.writerow(
                            {
                                "vote_id": v.get("VoteId"),
                                "event_item_id": item_id,
                                "person_id": v.get("VotePersonId"),
                                "person_name": v.get("VotePersonName"),
                                "value_name": v.get("VoteValueName"),
                            }
                        )
                        n_votes += 1

                # RollCalls (used for attendance more than vote outcomes;
                # we keep them for completeness so analysts can audit who
                # was present even when no vote was cast).
                rcs = client.get(f"{LEGISTAR_API_BASE}/{CITY_SLUG}/EventItems/{item_id}/RollCalls")
                if isinstance(rcs, list):
                    for r in rcs:
                        if r.get("RollCallId") is None:
                            continue
                        rc_writer.writerow(
                            {
                                "roll_call_id": r.get("RollCallId"),
                                "event_item_id": item_id,
                                "person_id": r.get("RollCallPersonId"),
                                "person_name": r.get("RollCallPersonName"),
                                "value_name": r.get("RollCallValueName"),
                            }
                        )
                        n_rcs += 1

            if i % 100 == 0:
                log.info(
                    "events processed: %d/%d (items=%d votes=%d roll_calls=%d)",
                    i,
                    len(event_ids),
                    n_items,
                    n_votes,
                    n_rcs,
                )

    return n_items, n_votes, n_rcs


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(
    snapshot: Path,
    *,
    counts: dict[str, int],
    scraper_version: str,
) -> None:
    """Write ``snapshot_manifest.json`` recording integrity metadata.

    The manifest is the contract between ``a2-voting scrape`` and every
    downstream test or notebook. ``test_snapshot_integrity.py`` re-hashes
    each CSV against this file; if any number drifts, CI fails.
    """
    files = sorted(p for p in snapshot.iterdir() if p.suffix == ".csv")
    manifest = {
        "captured_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "scraper_version": scraper_version,
        "city_slug": CITY_SLUG,
        "api_base": LEGISTAR_API_BASE,
        "row_counts": counts,
        "sha256": {p.name: _sha256(p) for p in files},
    }
    (snapshot / "snapshot_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def scrape_all(snapshot: Path, *, scraper_version: str = "1.0.0") -> dict[str, int]:
    """Run the full scrape end-to-end.

    Idempotent at the file level — running again overwrites the snapshot
    with fresh data. Takes 30–60 minutes on a typical residential
    connection: roughly 5,500 events × 2 nested calls per event × 250 ms
    minimum spacing dominates the wall time.
    """
    log.info("starting Ann Arbor Legistar scrape -> %s", snapshot)
    snapshot.mkdir(parents=True, exist_ok=True)
    client = LegistarClient()

    n_persons = scrape_persons(client, snapshot)
    log.info("persons: %d", n_persons)

    n_events = scrape_events(client, snapshot)
    log.info("events: %d", n_events)

    n_matters = scrape_matters(client, snapshot)
    log.info("matters: %d", n_matters)

    n_items, n_votes, n_rcs = scrape_event_items_and_votes(client, snapshot)
    log.info("event_items=%d votes=%d roll_calls=%d", n_items, n_votes, n_rcs)

    counts = {
        "persons": n_persons,
        "events": n_events,
        "matters": n_matters,
        "event_items": n_items,
        "votes": n_votes,
        "roll_calls": n_rcs,
    }
    write_manifest(snapshot, counts=counts, scraper_version=scraper_version)
    log.info("manifest written")
    return counts
