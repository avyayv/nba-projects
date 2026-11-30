"""Where data lives, and the cached downloads from the nba-data repo."""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
# gitignored: large files fetched from avyayv/nba-data. Override with NBA_CACHE_DIR when
# the package is installed somewhere read-only (e.g. pip-installed into site-packages).
CACHE = Path(os.environ.get("NBA_CACHE_DIR", DATA / "cache"))
SITE_DATA = ROOT / "site" / "data"

NBA_DATA_RAW = "https://raw.githubusercontent.com/avyayv/nba-data/master"


def fetch(rel_path: str) -> Path:
    """A file from the nba-data repo: from a local clone if ``NBA_DATA_DIR`` points at
    one, otherwise downloaded once into data/cache/."""
    local = os.environ.get("NBA_DATA_DIR")
    if local and (Path(local) / rel_path).exists():
        src = Path(local) / rel_path
        dest = CACHE / rel_path
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(src.resolve())
        return dest
    dest = CACHE / rel_path
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(f"{NBA_DATA_RAW}/{rel_path}", tmp)
        tmp.rename(dest)
    return dest


def extract_7z(archive: Path, members: list[str] | None = None) -> Path:
    """Extract (some of) a .7z archive next to itself; needs the ``py7zr`` extra."""
    import py7zr

    out = archive.with_suffix("")
    with py7zr.SevenZipFile(archive) as z:
        names = z.getnames()
        wanted = names if members is None else [n for n in names if any(m in n for m in members)]
        missing = [n for n in wanted if not (out / n).exists()]
        if missing:
            z.extract(out, targets=missing)
    return out
