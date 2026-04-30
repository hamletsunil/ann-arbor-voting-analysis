"""Reproducible analysis of Ann Arbor City Council voting records.

This package implements the methodology behind "The City That Won't Agree"
(The District, 2026). Given a snapshot of vote records pulled from the
Ann Arbor Legistar instance (``a2gov.legistar.com``), it computes:

* City-level dissent rate
* Yearly dissent trend
* Individual council-member dissent
* Pairwise agreement between members
* Razor-thin (one-vote-margin) item detection

See ``METHODOLOGY.md`` for definitions, formulas, and limitations.
"""

from __future__ import annotations

__all__ = ["__version__"]
__version__ = "1.0.0"
