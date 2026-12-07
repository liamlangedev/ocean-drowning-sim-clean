"""Beide veröffentlichte Seiten unter docs/ tragen das Designsystem selbst.

`docs/pipeline.html` und die Review-Galerie werden von GitHub Pages ausgeliefert, also aus
`docs/`. Alles, was außerhalb von `docs/` liegt, ist dort nicht erreichbar: ein Verweis auf
`../src/ocean_sim/ui/tokens.css` ergibt eine Seite ohne jede Formatierung. Darum kopiert
dieses Skript tokens.css, base.css und die Schrift neben die Seiten und berechnet die
Prüfsummen, die `tests/test_ui.py` beim Testlauf prüft.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / 'src' / 'ocean_sim' / 'ui'
DOCS = ROOT / 'docs'
SHARED = ('tokens.css', 'base.css', 'home.css', 'gallery.css')
PAGES = ('pipeline.html',)
# Seiten, die auf docs/ liegen und damit nur relativ adressieren dürfen.
LEGACY_PREFIX = '../src/ocean_sim/ui/'


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sync_shared() -> list[Path]:
    """Kopiert das Designsystem nach docs/ui/ und schreibt den Stempel."""
    target = DOCS / 'ui'
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name in SHARED:
        shutil.copyfile(UI / name, target / name)
        written.append(target / name)
    if (UI / 'fonts').is_dir():
        shutil.copytree(UI / 'fonts', target / 'fonts', dirs_exist_ok=True)
        written.append(target / 'fonts')
    stamp = '\n'.join(f'{name}  {sha256(target / name)}' for name in SHARED) + '\n'
    (target / 'SOURCES.sha256').write_text(stamp, encoding='utf-8')
    return written


def check() -> list[str]:
    """Abweichungen zwischen Quelle und veröffentlichter Kopie."""
    problems = []
    for name in SHARED:
        source, published = UI / name, DOCS / 'ui' / name
        if not published.is_file():
            problems.append(f'docs/ui/{name} fehlt')
        elif sha256(source) != sha256(published):
            problems.append(f'docs/ui/{name} weicht von src/ocean_sim/ui/{name} ab')
    for page in PAGES:
        text = (DOCS / page).read_text(encoding='utf-8')
        if LEGACY_PREFIX in text:
            problems.append(f'docs/{page} verweist auf {LEGACY_PREFIX} statt auf docs/ui/')
    return problems


def main() -> None:
    sync_shared()
    problems = check()
    print('\n'.join(problems) if problems else 'docs/ui/ ist aktuell')


if __name__ == '__main__':
    main()