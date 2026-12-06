"""Shared static assets of the Seewacht web surfaces: design system, font and the pipeline page.

The three surfaces (station demo, watch console, replay dashboard) are served by different stdlib servers.
They all link the same files below `ocean_sim/ui`, so this module is the single allow-list for them.
Unknown paths raise KeyError, so a handler can answer 404 without touching the file system.
"""
from importlib.resources import files
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_PAGE = ROOT/'docs'/'pipeline.html'
# The page is written for the repository layout; the built demo serves the design system from ./ui/.
PIPELINE_ASSET_PREFIX = '../src/ocean_sim/ui/'

ASSETS = {
    'tokens.css': 'text/css; charset=utf-8',
    'base.css': 'text/css; charset=utf-8',
    'ui.js': 'text/javascript; charset=utf-8',
    'fonts/InterVariable.woff2': 'font/woff2',
}


def asset(name):
    """(bytes, mime) for a design-system file below `ui/`. Raises KeyError for anything else."""
    if name not in ASSETS:
        raise KeyError(name)
    return files('ocean_sim').joinpath('ui', *name.split('/')).read_bytes(), ASSETS[name]


def pipeline_page():
    """(bytes, mime) of the pipeline explainer, with asset URLs rewritten for a served site."""
    if not PIPELINE_PAGE.is_file():
        raise FileNotFoundError(PIPELINE_PAGE)
    page = PIPELINE_PAGE.read_text(encoding='utf-8').replace(PIPELINE_ASSET_PREFIX, 'ui/')
    return page.encode('utf-8'), 'text/html; charset=utf-8'
