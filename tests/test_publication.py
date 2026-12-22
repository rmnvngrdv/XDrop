"""Public examples and local asset contracts for all three runtime trees."""
import re
import unittest

import transport


class PublicationTests(unittest.TestCase):
    def test_asset_inventory(self):
        for name in transport.ASSETS:
            with self.subTest(name=name):
                asset = transport.WEB / name
                self.assertTrue(asset.is_file() and not asset.is_symlink())
        for private in (".env", "settings.json", "routes.json", "local.csv", "proxymania-key.json"):
            self.assertNotIn(private, transport.ASSETS)

    def test_local_sample(self):
        page = (transport.WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('aria-controls="sampleLink" aria-expanded="false"', page)
        self.assertIn('<code dir="ltr">https://x.com/Example/status/123456</code>', page)
        for name in transport.ASSETS:
            if name.endswith((".html", ".js")):
                text = (transport.WEB / name).read_text(encoding="utf-8")
                self.assertNotRegex(text, r"/status/[0-9]{16,}")

    def test_ui_does_not_embed_external_resources(self):
        for name in ("style.css", "index.html"):
            text = (transport.WEB / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, re.compile(
                r"""(?:url\(\s*|@import\s+|\b(?:src|srcset|poster)\s*=\s*|<link\b[^>]*?href=)["']?(?:https?:)?//""",
                re.I))
