"""Public examples and local asset contracts for all three runtime trees."""
import hashlib
import re
import unittest

import media
import transport


class PublicationTests(unittest.TestCase):
    def test_asset_inventory(self):
        for name in transport.ASSETS:
            with self.subTest(name=name):
                asset = transport.WEB / name
                self.assertTrue(asset.is_file() and not asset.is_symlink())
        for private in (".env", "settings.json", "routes.json", "local.csv", "proxymania-key.json"):
            self.assertNotIn(private, transport.ASSETS)

    def test_example_button(self):
        page = (transport.WEB / "index.html").read_text(encoding="utf-8")
        button, = re.findall(r'<button [^>]*\bid="demo"[^>]*>', page)
        self.assertIn('type="button"', button)
        self.assertIn('aria-controls="url"', button)
        link, = re.findall(r'\bvalue="([^"]+)"', button)
        self.assertTrue(media.post_id(link))
        # Pin the one reviewed public example without repeating the address.
        self.assertEqual(hashlib.sha256(link.encode()).hexdigest(),
                         "f88524655eab9d14922c793d70d5ccf908f1e7302c7455d2ed40f40f1529d60e")

    def test_only_reviewed_example_in_ui(self):
        for name in transport.ASSETS:
            if name.endswith((".html", ".js")):
                text = (transport.WEB / name).read_text(encoding="utf-8")
                if name == "index.html":
                    text = re.sub(r'(<button [^>]*\bid="demo"[^>]*?\bvalue=")[^"]+"', r'\1"', text, count=1)
                self.assertNotRegex(text, r"/status/[0-9]{16,}")

    def test_ui_does_not_embed_external_resources(self):
        for name in ("style.css", "index.html"):
            text = (transport.WEB / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, re.compile(
                r"""(?:url\(\s*|@import\s+|\b(?:src|srcset|poster)\s*=\s*|<link\b[^>]*?href=)["']?(?:https?:)?//""",
                re.I))
