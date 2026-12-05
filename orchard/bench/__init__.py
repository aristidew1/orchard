"""Parity benchmark: run the corpus on a backend (`runner`), compare two runs (`compare`), score (`scores`)
and render the dashboard (`dashboard`)."""

from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[2] / "bench"
