#!/usr/bin/env python3
"""Generator and UTXO-page tests. Python stdlib only: python3 -m unittest discover -s tests."""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402


def visible(source):
    """Normalize generated HTML for text assertions (tags removed, entities decoded)."""
    return html.unescape(re.sub(r"<[^>]*>", " ", source)).lower()


def contains(source, phrase):
    return phrase.lower() in visible(source)


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = build.render_site(build.Site())

    def test_site_references_and_schema(self):
        site = build.Site()
        self.assertEqual(site.errors, [])
        self.assertGreaterEqual(len(site.tools), 30)
        self.assertTrue(all(t["evidence_url"].startswith("https://") for t in site.tools))
        self.assertTrue(all(t["url"].startswith("https://") for t in site.tools))
        for path in build.NAV:
            self.assertIn(path[0], self.pages)

    def test_every_page_has_relative_links_and_no_forbidden_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, html in self.pages.items():
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(html)
            (root / "assets").mkdir(parents=True, exist_ok=True)
            for asset in ("style.css", "app.js", "utxo.js"):
                (root / "assets" / asset).write_bytes((ROOT / "assets" / asset).read_bytes())
            files = list(self.pages)
            self.assertEqual(build.check_links(files, root), [])
            for rel, html in self.pages.items():
                self.assertNotRegex(html, re.compile(r"interview|employer", re.I), rel)
                self.assertNotIn('aria-expanded="false"', html, rel)
                self.assertNotRegex(html, re.compile(r'(?:href|src)="/'), rel)

    def test_historical_table_is_pinned_and_clearly_historical(self):
        data = json.loads((ROOT / "data" / "utxo.json").read_text())
        historical = data["historical"]
        self.assertEqual(historical["block_height"], 892385)
        self.assertEqual(historical["date"], "2025-04-14")
        self.assertEqual(historical["total_outputs"], 173190861)
        self.assertEqual(sum(b["count"] for b in historical["bins"]), 173190861)
        self.assertEqual(historical["bins"][0]["btc_rounded"], 419)
        self.assertEqual(historical["bins"][-1]["count"], 24154)
        page = self.pages["bitcoin.html"]
        self.assertIn("Historical data is not current.", page)
        self.assertIn("85,072,471", page)
        self.assertIn("10,899,587", page)
        self.assertTrue(contains(page, "counts and rounded BTC values"))
        self.assertNotIn("978264", page)  # a checked feed observation is not a stale live badge

    def test_live_feed_is_on_request_and_not_denomination_data(self):
        data = json.loads((ROOT / "data" / "utxo.json").read_text())
        page = self.pages["bitcoin.html"]
        self.assertEqual(data["live"]["endpoint"], "https://bitview.space/api/utxo-set")
        self.assertEqual(data["live"]["license"], "CC BY 4.0")
        self.assertIn("No request has been made.", page)
        self.assertTrue(contains(page, "This is not live value-band data."))
        self.assertTrue(contains(page, "creation height, not denomination"))
        self.assertIn("id=\"utxo-load\"", page)
        self.assertIn("rel=\"noopener\"", page)
        self.assertIn("privacy policy", page)
        self.assertEqual(data["chain_tip"]["endpoint"], "https://mempool.space/api/blocks/tip/height")
        self.assertNotIn("setInterval", page)
        self.assertNotIn("978264", page)

    def test_tag_snapshot_has_provenance_and_safe_lookup_copy(self):
        tags = json.loads((ROOT / "data" / "tags.json").read_text())
        self.assertEqual(tags["license"], "MIT")
        self.assertEqual(len(tags["tags"]), 8)
        self.assertEqual(len({t["address"] for t in tags["tags"]}), 8)
        for tag in tags["tags"]:
            self.assertTrue(tag["source"].startswith("https://"))
            self.assertTrue(tag["pack_url"].startswith("https://"))
            self.assertTrue(re.fullmatch(r"\d{4}-\d{2}-\d{2}", tag["lastmod"]))
            self.assertIn("conflict", tag)
        page = self.pages["bitcoin.html"]
        self.assertTrue(contains(page, "not proof of UTXO ownership"))
        self.assertTrue(contains(page, "does not mean unowned"))
        self.assertTrue(contains(page, "No label has been joined"))
        self.assertTrue(contains(page, "no OFAC status field"))
        self.assertIn(tags["commit"], page)

    def test_tool_pages_describe_use_cost_limits_and_evidence(self):
        for tool in build.Site().tools:
            page = self.pages[f"tools/{tool['slug']}.html"]
            for phrase in ("How to start", "Limits to keep in mind", "Access model", "Verification note"):
                self.assertIn(phrase, page, tool["name"])
            self.assertTrue(contains(page, tool["status_note"]))
            self.assertIn(tool["evidence_url"], page)
            self.assertNotRegex(page, re.compile(r"\$\s*\d"), tool["name"])
        self.assertNotIn("verified tools", self.pages["tools/index.html"])
        self.assertNotIn("checked as live", self.pages["tools/index.html"])

    def test_redirect_and_domain_scout_preserved(self):
        redirect = self.pages["projects/onchain-tracing/index.html"]
        self.assertIn('content="0; url=../../tools/index.html"', redirect)
        self.assertIn('href="../../tools/index.html"', redirect)
        expected = {
            "domain_scout.py": "c0fab01025c08a3ea38804a65f47d2edf5b43d333b1912ec1b4378fa9c871ee5",
            "manifest.json": "ae69b6af5ff7d51413f0004900d7cc759702cddb0f38a942a1384f64f5875fbf",
            "results.json": "44ca3ae6e2223449e14f04427e9c9934b368e4305224e6e2eec2986228ba6e2e",
        }
        for name, digest in expected.items():
            actual = hashlib.sha256((ROOT / "projects" / "domain-scout" / name).read_bytes()).hexdigest()
            self.assertEqual(actual, digest, name)

    def test_cli_build_and_check(self):
        result = subprocess.run([sys.executable, "build.py", "--check"], cwd=ROOT,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("built", result.stdout)


if __name__ == "__main__":
    unittest.main()
