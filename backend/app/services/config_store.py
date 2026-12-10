"""Serves the current weights.yaml, re-reading it whenever the file changes."""

from __future__ import annotations

import threading
from pathlib import Path

from app.scoring.config import ScoringConfig, load_config


class ConfigStore:
    """Caches the parsed config keyed on the file's mtime and size, so an edit to
    weights.yaml takes effect on the next request with no restart. An invalid edit
    raises ConfigError instead of silently scoring with stale weights."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._key: tuple[int, int] | None = None
        self._config: ScoringConfig | None = None

    def get(self) -> ScoringConfig:
        stat = self.path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if self._config is None or key != self._key:
                self._config = load_config(self.path)
                self._key = key
            return self._config
