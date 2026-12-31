"""Optional per-profile cache. Only translations and opaque lookup keys go to disk."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .scene import Scene

# Change it when prompts or grouping change, so that old translations are not reused.
VERSION = 7
LIMITS = (0, 500, 5000, 20000)


def _trim(db: sqlite3.Connection, limit: int) -> None:
    db.execute(
        "DELETE FROM entries WHERE rowid <= "
        "(SELECT rowid FROM entries ORDER BY rowid DESC LIMIT 1 OFFSET ?)",
        (limit,),
    )


def configure(folder: Path, limit: int | None = None, *, clear: bool = False) -> dict[str, int]:
    if limit is not None and (type(limit) is not int or limit not in LIMITS):
        raise ValueError("Invalid cache limit")
    path = folder / "translations.sqlite3"
    if not path.exists():
        if not limit:
            return {"cacheLimit": 0, "cacheCount": 0}
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600)
    with closing(sqlite3.connect(path, timeout=0.1)) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS entries (key BLOB UNIQUE, value TEXT NOT NULL)")
        previous = db.execute("PRAGMA user_version").fetchone()[0]
        if limit is None:
            limit = previous if previous in LIMITS else 0
        if limit != previous:
            db.execute("BEGIN IMMEDIATE")
            db.execute(f"PRAGMA user_version={limit}")
        if clear or limit < previous:
            _trim(db, 0 if clear else limit)
            db.commit()
            db.execute("VACUUM")
        count = db.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        return {"cacheLimit": limit, "cacheCount": count}


def attach(
    scene: "Scene",
    folder: Path,
    target: str,
    ai: dict[str, Any],
    rules: dict[str, str],
    source: str = "en",
) -> None:
    """Give a session the saved translations of its profile, if the user keeps them."""
    try:
        # Without a choice of models, the cache could not tell their translations apart.
        if ai and configure(folder)["cacheLimit"]:
            scene.blocks.memory = TranslationCache(folder, target, ai, rules, source)
    except (OSError, sqlite3.Error):
        scene.warning = "Translation cache unavailable."


class TranslationCache:
    def __init__(
        self,
        folder: Path,
        target: str,
        ai: dict[str, Any],
        rules: dict[str, str],
        source: str = "en",
    ):
        self.path = folder / "translations.sqlite3"
        self.failed = False
        # A custom endpoint can resolve the same model name differently. Never include a token.
        self.scope = [VERSION, target, ai.get("display"), ai.get("story")]
        for role in ("translation", "analysis"):
            choice = ai.get(role, {})
            self.scope.append([choice.get(k) for k in ("provider", "model", "base", "effort")])
        if source != "en":  # The only one of the translations saved up to 0.8.0.
            self.scope.append(source)
        self.glossary(rules)

    def glossary(self, rules: dict[str, str]) -> None:
        self.prefix = hashlib.sha256(
            json.dumps([self.scope, rules], sort_keys=True).encode()
        ).digest()

    def _key(self, source: str) -> bytes:
        return hashlib.sha256(self.prefix + source.encode()).digest()

    def read(self, sources: set[str]) -> dict[str, str]:
        if not sources or self.failed:
            return {}
        keys = {self._key(s): s for s in sources}
        params = ",".join("?" for _ in keys)
        try:
            with closing(sqlite3.connect(self.path, timeout=0.05)) as db:
                rows = db.execute(
                    f"SELECT key, value FROM entries WHERE key IN ({params})", tuple(keys)
                )
                # Up to 0.8.0 an answer that only repeated a sentence was saved too.
                return {
                    keys[k]: v for k, v in rows if isinstance(v, str) and v.strip() and v != keys[k]
                }
        except sqlite3.Error:
            self.failed = True
            return {}

    def save(self, rows: dict[str, str]) -> None:
        if not rows or self.failed:
            return
        try:
            with closing(sqlite3.connect(self.path, timeout=0.05)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                limit = db.execute("PRAGMA user_version").fetchone()[0]
                if limit not in LIMITS or not limit:
                    return
                # Replacing a hit moves it to the most recently used end of the rowid index.
                db.executemany(
                    "INSERT OR REPLACE INTO entries VALUES (?, ?)",
                    ((self._key(k), v) for k, v in rows.items() if 0 < len(v) <= 4096),
                )
                _trim(db, limit)
        except sqlite3.Error:
            self.failed = True
