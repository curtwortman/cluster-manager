"""Tests to verify the dashboard works fully offline.

Checks:
  1. No external URLs (CDN/network) in any HTML page
  2. All referenced local assets (fonts, JS, CSS) exist on disk
  3. The API server can serve every static asset with correct MIME types
  4. All @font-face declarations use font-display: block (no text flash)
"""

import os
import re
import threading
import time
import unittest
import urllib.request
from http.server import HTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PAGES_DIR = REPO_ROOT / "pages"
HTML_FILES = sorted(PAGES_DIR.glob("*.html"))

EXTERNAL_URL_RE = re.compile(
    r'''(?:src|href)\s*=\s*["'](https?://[^"']+)["']''',
    re.IGNORECASE,
)

LOCAL_ASSET_RE = re.compile(
    r'''(?:src|href)\s*=\s*["'](?!https?://|data:|#|javascript:)([^"']+)["']''',
    re.IGNORECASE,
)

FONT_FACE_RE = re.compile(
    r"@font-face\s*\{[^}]*font-display\s*:\s*(\w+)",
    re.DOTALL,
)

FONT_SRC_RE = re.compile(
    r"@font-face\s*\{[^}]*src\s*:\s*url\(([^)]+)\)",
    re.DOTALL,
)

PRELOAD_RE = re.compile(
    r'''<link[^>]+rel\s*=\s*["']preload["'][^>]*href\s*=\s*["']([^"']+)["']''',
    re.IGNORECASE,
)


class TestNoExternalURLs(unittest.TestCase):
    """Ensure no HTML page references external CDN or network resources."""

    def test_no_external_script_or_link_tags(self):
        violations = []
        for html_file in HTML_FILES:
            content = html_file.read_text(encoding="utf-8")
            for match in EXTERNAL_URL_RE.finditer(content):
                violations.append(f"{html_file.name}: {match.group(1)}")
        self.assertEqual(
            violations, [],
            f"External URLs found in HTML pages:\n" + "\n".join(violations),
        )


class TestLocalAssetsExist(unittest.TestCase):
    """Ensure every locally-referenced asset file exists on disk."""

    SKIP_PREFIXES = ("#", "javascript:", "data:")

    def _resolve_asset(self, html_file: Path, href: str) -> Path:
        """Resolve an asset path relative to how the server serves it."""
        if href.startswith("/"):
            return REPO_ROOT / href.lstrip("/")
        return REPO_ROOT / href

    def test_css_files_exist(self):
        css_refs = set()
        for html_file in HTML_FILES:
            content = html_file.read_text(encoding="utf-8")
            for match in LOCAL_ASSET_RE.finditer(content):
                ref = match.group(1)
                if ref.endswith(".css"):
                    css_refs.add(ref)

        for ref in sorted(css_refs):
            if "skins/" in ref:
                continue
            path = REPO_ROOT / ref
            self.assertTrue(path.exists(), f"CSS file missing: {ref} (expected at {path})")

    def test_js_files_exist(self):
        js_refs = set()
        for html_file in HTML_FILES:
            content = html_file.read_text(encoding="utf-8")
            for match in LOCAL_ASSET_RE.finditer(content):
                ref = match.group(1)
                if ref.endswith(".js"):
                    js_refs.add(ref)

        for ref in sorted(js_refs):
            path = REPO_ROOT / ref
            self.assertTrue(path.exists(), f"JS file missing: {ref} (expected at {path})")

    def test_font_files_exist(self):
        font_refs = set()
        for html_file in HTML_FILES:
            content = html_file.read_text(encoding="utf-8")
            for match in FONT_SRC_RE.finditer(content):
                ref = match.group(1).strip().strip("'\"")
                font_refs.add(ref)

        for ref in sorted(font_refs):
            path = REPO_ROOT / ref
            self.assertTrue(path.exists(), f"Font file missing: {ref} (expected at {path})")

    def test_font_file_not_trivially_small(self):
        font_path = REPO_ROOT / "css" / "fonts" / "material-symbols-outlined.woff2"
        self.assertTrue(font_path.exists(), "Font file does not exist")
        size = font_path.stat().st_size
        self.assertGreater(
            size, 100_000,
            f"Font file suspiciously small ({size} bytes) — likely a failed download",
        )

    def test_skin_css_files_exist(self):
        skins_dir = REPO_ROOT / "css" / "skins"
        expected = [
            "matte-dark.css", "blue.css", "glass-dark.css",
            "amber.css", "minimal-monochrome.css", "soft-neutral-light.css",
        ]
        for skin in expected:
            path = skins_dir / skin
            self.assertTrue(path.exists(), f"Skin CSS missing: {path}")


class TestFontDisplayBlock(unittest.TestCase):
    """Ensure all @font-face rules use font-display: block to prevent FOUT."""

    def test_no_font_display_swap(self):
        violations = []
        for html_file in HTML_FILES:
            content = html_file.read_text(encoding="utf-8")
            for match in FONT_FACE_RE.finditer(content):
                display = match.group(1)
                if display != "block":
                    violations.append(f"{html_file.name}: font-display: {display}")
        self.assertEqual(
            violations, [],
            f"Pages with non-block font-display:\n" + "\n".join(violations),
        )

    def test_preload_hint_present(self):
        missing = []
        for html_file in HTML_FILES:
            content = html_file.read_text(encoding="utf-8")
            if "Material Symbols" not in content:
                continue
            preloads = PRELOAD_RE.findall(content)
            font_preloaded = any("woff2" in p for p in preloads)
            if not font_preloaded:
                missing.append(html_file.name)
        self.assertEqual(
            missing, [],
            f"Pages missing font preload hint:\n" + "\n".join(missing),
        )


class TestServerStaticServing(unittest.TestCase):
    """Start the real API server and verify it serves all static assets."""

    server = None
    port = 0

    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from cluster_manager_api import ClusterManagerApiHandler

        cls.server = HTTPServer(("127.0.0.1", 0), ClusterManagerApiHandler)
        cls.server.repo_root = REPO_ROOT
        cls.server.start_time = time.time()
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        if cls.server:
            cls.server.shutdown()

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        req = urllib.request.Request(url)
        return urllib.request.urlopen(req, timeout=5)

    def test_health_endpoint(self):
        resp = self._get("/api/health")
        self.assertEqual(resp.status, 200)

    def test_serves_index(self):
        resp = self._get("/dashboard")
        self.assertEqual(resp.status, 200)
        self.assertIn("text/html", resp.headers["Content-Type"])

    def test_serves_all_pages(self):
        for page in ["install", "network", "test", "monitor", "debug", "fabric", "present"]:
            resp = self._get(f"/{page}.html")
            self.assertEqual(resp.status, 200, f"Failed to serve {page}.html")
            self.assertIn("text/html", resp.headers["Content-Type"])

    def test_serves_base_css(self):
        resp = self._get("/css/base.css")
        self.assertEqual(resp.status, 200)
        self.assertIn("text/css", resp.headers["Content-Type"])

    def test_serves_skin_css(self):
        resp = self._get("/css/skins/matte-dark.css")
        self.assertEqual(resp.status, 200)
        self.assertIn("text/css", resp.headers["Content-Type"])

    def test_serves_font_file(self):
        resp = self._get("/css/fonts/material-symbols-outlined.woff2")
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.headers["Content-Type"], "font/woff2")
        data = resp.read()
        self.assertGreater(len(data), 100_000, "Font file too small")

    def test_serves_vendor_js(self):
        for name in ["html2canvas.min.js", "pptxgen.bundle.js"]:
            resp = self._get(f"/js/{name}")
            self.assertEqual(resp.status, 200, f"Failed to serve js/{name}")
            self.assertIn("javascript", resp.headers["Content-Type"])

    def test_no_external_urls_in_served_html(self):
        """Fetch every page from the server and verify no external URLs."""
        pages = ["dashboard", "install.html", "network.html", "test.html",
                 "monitor.html", "debug.html", "fabric.html", "present.html"]
        violations = []
        for page in pages:
            resp = self._get(f"/{page}")
            html = resp.read().decode("utf-8")
            for match in EXTERNAL_URL_RE.finditer(html):
                violations.append(f"{page}: {match.group(1)}")
        self.assertEqual(
            violations, [],
            f"External URLs in served pages:\n" + "\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
