import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import sitemapq

URLSET = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://example.com/</loc>
    <lastmod>2026-12-01</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>https://example.com/about.html</loc>
    <lastmod>2026-11-15T10:30:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://example.com/blog/post.html</loc>
    <lastmod>2025-06-20</lastmod>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://example.com/blog/post.html</loc>
    <lastmod>2025-06-20</lastmod>
  </url>
  <url>
    <loc>https://www.example.com/logo.png</loc>
  </url>
  <url>
    <loc>https://www.example.com/guide.pdf</loc>
    <lastmod>2026-12-10</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.5</priority>
  </url>
</urlset>
"""

INDEX = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap>
    <loc>https://example.com/sitemap-pages.xml</loc>
    <lastmod>2026-12-01</lastmod>
  </sitemap>
  <sitemap>
    <loc>https://example.com/sitemap-posts.xml.gz</loc>
    <lastmod>2026-12-02</lastmod>
  </sitemap>
</sitemapindex>
"""


class ParseTests(unittest.TestCase):
    def test_urlset_type_and_count(self):
        parsed = sitemapq.parse_sitemap(URLSET.encode())
        self.assertEqual(parsed["type"], "urlset")
        self.assertEqual(len(parsed["entries"]), 6)

    def test_entry_fields(self):
        entry = sitemapq.parse_sitemap(URLSET.encode())["entries"][0]
        self.assertEqual(entry["loc"], "https://example.com/")
        self.assertEqual(entry["lastmod"], "2026-12-01")
        self.assertEqual(entry["changefreq"], "daily")
        self.assertEqual(entry["priority"], 1.0)

    def test_missing_fields_are_none(self):
        entry = sitemapq.parse_sitemap(URLSET.encode())["entries"][4]
        self.assertIsNone(entry["lastmod"])
        self.assertIsNone(entry["priority"])

    def test_sitemapindex(self):
        parsed = sitemapq.parse_sitemap(INDEX.encode())
        self.assertEqual(parsed["type"], "sitemapindex")
        self.assertEqual(len(parsed["entries"]), 2)

    def test_gzipped_input(self):
        parsed = sitemapq.parse_sitemap(gzip.compress(URLSET.encode()))
        self.assertEqual(len(parsed["entries"]), 6)

    def test_no_namespace(self):
        xml = "<urlset><url><loc>https://example.com/a</loc></url></urlset>"
        parsed = sitemapq.parse_sitemap(xml.encode())
        self.assertEqual(parsed["entries"][0]["loc"], "https://example.com/a")

    def test_invalid_xml_raises(self):
        with self.assertRaises(ValueError):
            sitemapq.parse_sitemap(b"not xml at all")

    def test_unknown_root_raises(self):
        with self.assertRaises(ValueError):
            sitemapq.parse_sitemap(b"<feed></feed>")

    def test_entries_without_loc_skipped(self):
        xml = ("<urlset><url><lastmod>2026-01-01</lastmod></url>"
               "<url><loc>https://example.com/</loc></url></urlset>")
        self.assertEqual(len(sitemapq.parse_sitemap(xml.encode())["entries"]), 1)

    def test_bad_priority_becomes_none(self):
        xml = ("<urlset><url><loc>https://example.com/</loc>"
               "<priority>high</priority></url></urlset>")
        entry = sitemapq.parse_sitemap(xml.encode())["entries"][0]
        self.assertIsNone(entry["priority"])


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.summary = sitemapq.analyze(sitemapq.parse_sitemap(URLSET.encode()))

    def test_total_and_unique(self):
        self.assertEqual(self.summary["total"], 6)
        self.assertEqual(self.summary["unique_urls"], 5)

    def test_by_host(self):
        self.assertEqual(self.summary["by_host"],
                         {"example.com": 4, "www.example.com": 2})

    def test_by_extension(self):
        self.assertEqual(self.summary["by_extension"][".html"], 3)
        self.assertEqual(self.summary["by_extension"]["(none)"], 1)
        self.assertEqual(self.summary["by_extension"][".png"], 1)

    def test_lastmod_year_and_month(self):
        self.assertEqual(self.summary["by_lastmod_year"],
                         {"2025": 2, "2026": 3})
        self.assertEqual(self.summary["by_lastmod_month"]["2026-12"], 2)

    def test_missing_lastmod(self):
        self.assertEqual(self.summary["missing_lastmod"], 1)

    def test_priority_and_changefreq_counts(self):
        self.assertEqual(self.summary["by_priority"],
                         {"0.5": 1, "0.8": 2, "1.0": 1})
        self.assertEqual(self.summary["by_changefreq"]["daily"], 1)
        self.assertEqual(self.summary["by_changefreq"]["monthly"], 1)

    def test_duplicates_detected(self):
        self.assertEqual(self.summary["duplicate_url_count"], 1)
        self.assertEqual(self.summary["duplicates"], [{
            "url": "https://example.com/blog/post.html", "count": 2}])


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        script = os.path.join(os.path.dirname(__file__), "..", "sitemapq.py")
        return subprocess.run([sys.executable, script] + list(args),
                              capture_output=True, text=True)

    def test_cli_json(self):
        with tempfile.NamedTemporaryFile(
                "wb", suffix=".xml.gz", delete=False) as fh:
            fh.write(gzip.compress(URLSET.encode()))
            path = fh.name
        try:
            proc = self.run_cli(path, "--json")
            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout)
            self.assertEqual(data["total"], 6)
            self.assertEqual(data["duplicate_url_count"], 1)
        finally:
            os.unlink(path)

    def test_cli_duplicates_flag(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".xml", delete=False) as fh:
            fh.write(URLSET)
            path = fh.name
        try:
            proc = self.run_cli(path, "--duplicates")
            self.assertEqual(proc.returncode, 0)
            self.assertIn("2x https://example.com/blog/post.html", proc.stdout)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
