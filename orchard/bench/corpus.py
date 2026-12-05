"""Loads bench/corpus.toml."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import BENCH_DIR


@dataclass
class CorpusApp:
    id: str
    path: Path
    project: str
    scheme: str
    kind: str
    categories: list[str] = field(default_factory=list)
    args: list[str] = field(default_factory=list)
    tests: bool = False
    touch: str | None = None
    screens: list[str] = field(default_factory=list)
    dark: list[str] = field(default_factory=list)
    shot_at: list[float] = field(default_factory=lambda: [3.0, 3.8])
    configuration: str = "Debug"
    expected_tests: dict[str, str] = field(default_factory=dict)
    timeout: float = 180


@dataclass
class Corpus:
    apps: list[CorpusApp]
    defaults: dict[str, Any]

    def select(self, ids: list[str] | None) -> list[CorpusApp]:
        if not ids:
            return self.apps
        unknown = set(ids) - {a.id for a in self.apps}
        if unknown:
            raise SystemExit(f"unknown corpus app(s): {', '.join(sorted(unknown))}")
        return [a for a in self.apps if a.id in ids]


def load(path: Path | None = None) -> Corpus:
    """bench/corpus.toml plus every bench/corpus.d/*.toml (extra apps, one file per group)."""
    path = path or BENCH_DIR / "corpus.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    base = path.parent
    entries = list(data.get("app", []))
    for extra in sorted((base / "corpus.d").glob("*.toml")):
        entries += tomllib.loads(extra.read_text(encoding="utf-8")).get("app", [])
    apps = []
    for a in entries:
        a = dict(a)
        a["path"] = (base / a["path"]).resolve()
        apps.append(CorpusApp(**a))
    ids = [a.id for a in apps]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise SystemExit(f"duplicate corpus app ids: {', '.join(sorted(dup))}")
    return Corpus(apps, data.get("defaults", {}))
