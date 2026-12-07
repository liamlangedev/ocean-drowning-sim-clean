"""Shared design system: every surface links the same tokens, and the local servers expose them."""
import re
import unittest
from pathlib import Path

from ocean_sim import ui

from scripts import sync_docs_assets

ROOT = Path(__file__).resolve().parents[1]
SURFACES = {
    'station': ROOT/'src/ocean_sim/station_web/index.html',
    'review': ROOT/'src/ocean_sim/review_web/index.html',
    'replay': ROOT/'src/ocean_sim/web/index.html',
    'pipeline': ROOT/'docs/pipeline.html',
}
APP_STYLESHEETS = (
    ROOT/'src/ocean_sim/station_web/station.css',
    ROOT/'src/ocean_sim/review_web/review.css',
    ROOT/'src/ocean_sim/web/style.css',
)
COLOUR = re.compile(r'#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(')


class DesignSystemTests(unittest.TestCase):
    def test_every_surface_uses_the_shared_stylesheets(self):
        for name, path in SURFACES.items():
            html = path.read_text(encoding='utf-8')
            with self.subTest(surface=name):
                self.assertRegex(html, r'href="[^"]*ui/tokens\.css"')
                self.assertRegex(html, r'href="[^"]*ui/base\.css"')
                self.assertIn('<html lang="de">', html)
                self.assertIn('class="skip-link"', html)
                self.assertIn('name="viewport"', html)

    def test_app_stylesheets_contain_no_colour_literals(self):
        for path in APP_STYLESHEETS:
            with self.subTest(stylesheet=path.name):
                self.assertIsNone(COLOUR.search(path.read_text(encoding='utf-8')))

    def test_inline_styles_never_set_colours(self):
        for name, path in SURFACES.items():
            for style in re.findall(r'style="([^"]*)"', path.read_text(encoding='utf-8')):
                with self.subTest(surface=name, style=style):
                    self.assertIsNone(COLOUR.search(style))

    def test_tokens_define_every_property_the_components_use(self):
        tokens = (ROOT/'src/ocean_sim/ui/tokens.css').read_text(encoding='utf-8')
        base = (ROOT/'src/ocean_sim/ui/base.css').read_text(encoding='utf-8')
        defined = set(re.findall(r'(--[a-z0-9-]+):', tokens))
        used = set(re.findall(r'var\((--[a-z0-9-]+)', base))
        self.assertEqual(used - defined, set())

    def test_asset_allowlist(self):
        for name in ui.ASSETS:
            data, mime = ui.asset(name)
            with self.subTest(asset=name):
                self.assertTrue(data)
                self.assertTrue(mime)
        for name in ('../pyproject.toml', 'fonts/Inter-LICENSE.txt', 'tokens.css/../tokens.css'):
            with self.subTest(asset=name):
                with self.assertRaises(KeyError):
                    ui.asset(name)

    def test_pipeline_page_is_rewritten_for_a_served_site(self):
        page, mime = ui.pipeline_page()
        text = page.decode('utf-8')
        self.assertEqual(mime, 'text/html; charset=utf-8')
        self.assertNotIn(ui.PIPELINE_ASSET_PREFIX, text)
        self.assertIn('href="ui/tokens.css"', text)
        self.assertIn('href="ui/base.css"', text)
        self.assertIn('Von der Welle bis zum Hinweis', text)

class DocsAssetsTests(unittest.TestCase):
    """Was unter docs/ liegt, muss für sich allein funktionieren — so liefert es GitHub Pages aus."""

    def test_published_pages_live_below_docs(self):
        for page in ('pipeline.html', 'review-gallery/index.html'):
            with self.subTest(page=page):
                self.assertTrue((ROOT / 'docs' / page).is_file())

    def test_pipeline_page_links_only_relative_assets(self):
        html = (ROOT / 'docs' / 'pipeline.html').read_text(encoding='utf-8')
        for href in re.findall(r'(?:href|src)="([^"]+)"', html):
            with self.subTest(href=href):
                self.assertFalse(href.startswith('/'), 'absoluter Pfad bricht unter einem Unterpfad')
                self.assertNotIn('..', href, 'über docs/ hinaus ist auf Pages nicht erreichbar')

    def test_published_design_system_matches_the_source(self):
        problems = sync_docs_assets.check()
        self.assertEqual(problems, [], 'docs/ui/ neu schreiben: python3 scripts/sync_docs_assets.py')


if __name__ == '__main__':
    unittest.main()
