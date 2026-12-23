# sitemapq

A small, dependency-free Python CLI that analyzes a `sitemap.xml` file —
or a sitemap index — and summarizes what's actually in it: which hosts and
file types dominate, how fresh the `lastmod` dates are, and whether any
URLs are duplicated. Gzipped input (`.xml.gz`) is detected automatically.

## What it reports

- Total entries and **unique** URL count (works for both `urlset` and
  `sitemapindex` files, with or without the sitemap XML namespace)
- Counts by **host** and by **file extension**
- Counts by **lastmod year** and **year-month**, plus how many entries are
  missing a parseable `lastmod`
- Counts by **priority** and **changefreq** value
- **Duplicate URLs** — count by default, full list with `--duplicates`
- `--json` output for scripting

## Requirements

Python 3.8+. No third-party packages.

## Usage

```bash
python3 sitemapq.py sitemap.xml
python3 sitemapq.py sitemap.xml.gz --duplicates
python3 sitemapq.py sitemap-index.xml --json
cat sitemap.xml | python3 sitemapq.py -
```

Example output:

```
$ python3 sitemapq.py sitemap.xml --duplicates
Type: urlset
URLs: 3 (2 unique)
Missing/unparseable lastmod: 0

By host:
  example.com: 3
By extension:
  .html: 2
  (none): 1
By lastmod year:
  2026: 3
By lastmod month:
  2026-11: 2
  2026-12: 1
By priority:
  0.8: 1
  1.0: 1
By changefreq:
  daily: 1
Duplicate URLs: 1
  2x https://example.com/about.html
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
