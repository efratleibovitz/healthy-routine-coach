"""Pack the project for submission: ../healthy-routine-coach.zip
(skips .venv, data/, caches and secrets).

    python make_zip.py
"""

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".git"}   # plus the top-level data/ (runtime state)
SKIP_FILES = {".env"}

out = ROOT.parent / f"{ROOT.name}.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if (path.is_dir() or SKIP_DIRS & set(rel.parts) or rel.parts[0] == "data"
                or path.name in SKIP_FILES or path.suffix == ".tmp"):
            continue
        z.write(path, Path(ROOT.name) / rel)
print(f"{out}  ({out.stat().st_size / 1024:.0f} KB)")
