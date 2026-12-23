#!/usr/bin/env python3
"""sitemapq - analyze a sitemap.xml (or sitemap index) file.

Dependency-free (Python 3.8+ standard library only). Gzipped input is
detected automatically, so ``sitemap.xml.gz`` works as-is.

Reports URL counts by host, file extension, lastmod year/month,
priority and changefreq values, plus duplicate URLs.
"""

import argparse
import gzip
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from urllib.parse import urlsplit

GZIP_MAGIC = b"\x1f\x8b"
LASTMOD_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?")


def _local(tag):
    """Strip any XML namespace from a tag name."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _child_text(element, name):
    for child in element:
        if _local(child.tag) == name:
            text = (child.text or "").strip()
            return text or None
    return None


def parse_sitemap(data):
    """Parse sitemap XML bytes.

    Returns {"type": "urlset"|"sitemapindex", "entries": [...]} where each
    entry is a dict with loc/lastmod/changefreq/priority keys (values may
    be None when absent). Raises ValueError on unrecognized input.
    """
    if data[:2] == GZIP_MAGIC:
        data = gzip.decompress(data)
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError("invalid XML: %s" % exc)

    root_name = _local(root.tag)
    if root_name == "urlset":
        entry_name, kind = "url", "urlset"
    elif root_name == "sitemapindex":
        entry_name, kind = "sitemap", "sitemapindex"
    else:
        raise ValueError("unrecognized root element: %s" % root_name)

    entries = []
    for element in root:
        if _local(element.tag) != entry_name:
            continue
        loc = _child_text(element, "loc")
        if not loc:
            continue
        priority_raw = _child_text(element, "priority")
        try:
            priority = float(priority_raw) if priority_raw is not None else None
        except ValueError:
            priority = None
        entries.append({
            "loc": loc,
            "lastmod": _child_text(element, "lastmod"),
            "changefreq": _child_text(element, "changefreq"),
            "priority": priority,
        })
    return {"type": kind, "entries": entries}


def _extension(url):
    path = urlsplit(url).path
    last = path.rsplit("/", 1)[-1]
    if "." in last:
        return "." + last.rsplit(".", 1)[-1].lower()
    return "(none)"


def analyze(parsed):
    """Compute summary statistics for a parsed sitemap."""
    entries = parsed["entries"]
    hosts = Counter()
    extensions = Counter()
    years = Counter()
    months = Counter()
    priorities = Counter()
    changefreqs = Counter()
    loc_counts = Counter()
    missing_lastmod = 0

    for entry in entries:
        loc = entry["loc"]
        loc_counts[loc] += 1
        hosts[urlsplit(loc).netloc.lower() or "(none)"] += 1
        extensions[_extension(loc)] += 1

        lastmod = entry["lastmod"]
        match = LASTMOD_RE.match(lastmod) if lastmod else None
        if match:
            years[match.group(1)] += 1
            if match.group(2):
                months["%s-%s" % (match.group(1), match.group(2))] += 1
        else:
            missing_lastmod += 1

        if entry["priority"] is not None:
            priorities["%.1f" % entry["priority"]] += 1
        if entry["changefreq"]:
            changefreqs[entry["changefreq"].lower()] += 1

    duplicates = sorted(
        ({"url": url, "count": count}
         for url, count in loc_counts.items() if count > 1),
        key=lambda item: (-item["count"], item["url"]))

    def sorted_counter(counter):
        return dict(sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])))

    return {
        "type": parsed["type"],
        "total": len(entries),
        "unique_urls": len(loc_counts),
        "by_host": sorted_counter(hosts),
        "by_extension": sorted_counter(extensions),
        "by_lastmod_year": dict(sorted(years.items())),
        "by_lastmod_month": dict(sorted(months.items())),
        "missing_lastmod": missing_lastmod,
        "by_priority": dict(sorted(priorities.items())),
        "by_changefreq": sorted_counter(changefreqs),
        "duplicates": duplicates,
        "duplicate_url_count": len(duplicates),
    }


def _print_counter(title, counter):
    if not counter:
        return
    print("%s:" % title)
    for key, count in counter.items():
        print("  %s: %d" % (key, count))


def print_summary(summary, show_duplicates=False):
    label = "URLs" if summary["type"] == "urlset" else "Sitemaps"
    print("Type: %s" % summary["type"])
    print("%s: %d (%d unique)" % (label, summary["total"],
                                  summary["unique_urls"]))
    print("Missing/unparseable lastmod: %d" % summary["missing_lastmod"])
    print()
    _print_counter("By host", summary["by_host"])
    _print_counter("By extension", summary["by_extension"])
    _print_counter("By lastmod year", summary["by_lastmod_year"])
    _print_counter("By lastmod month", summary["by_lastmod_month"])
    _print_counter("By priority", summary["by_priority"])
    _print_counter("By changefreq", summary["by_changefreq"])
    print("Duplicate URLs: %d" % summary["duplicate_url_count"])
    if show_duplicates:
        for dup in summary["duplicates"]:
            print("  %dx %s" % (dup["count"], dup["url"]))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="sitemapq",
        description="Analyze a sitemap.xml / sitemap index file "
                    "(gzip input detected automatically).")
    parser.add_argument("file", help="sitemap file, or - for stdin")
    parser.add_argument("--duplicates", action="store_true",
                        help="list each duplicate URL with its count")
    parser.add_argument("--json", action="store_true",
                        help="emit JSON instead of text")
    args = parser.parse_args(argv)

    try:
        if args.file == "-":
            data = sys.stdin.buffer.read()
        else:
            with open(args.file, "rb") as fh:
                data = fh.read()
    except OSError as exc:
        print("sitemapq: %s" % exc, file=sys.stderr)
        return 2

    try:
        summary = analyze(parse_sitemap(data))
    except (ValueError, OSError) as exc:
        print("sitemapq: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print_summary(summary, show_duplicates=args.duplicates)
    return 0


if __name__ == "__main__":
    sys.exit(main())
