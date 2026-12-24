#!/usr/bin/env python3
"""Fetch NMI / NCS / NMeth listing pages or single Nature article metadata/text.

Uses Python standard library only so it runs anywhere with zero extra packages.
"""

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

SGT = timezone(timedelta(hours=8))

LISTINGS = [
    ("NMI", "research", "https://www.nature.com/natmachintell/research-articles"),
    ("NCS", "research", "https://www.nature.com/natcomputsci/research-articles"),
    ("NMeth", "research", "https://www.nature.com/nmeth/research-articles"),
    ("NMI", "review", "https://www.nature.com/natmachintell/reviews-and-analysis"),
    ("NCS", "review", "https://www.nature.com/natcomputsci/reviews-and-analysis"),
    ("NMeth", "review", "https://www.nature.com/nmeth/reviews-and-analysis"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch_html(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def strip_tags(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def parse_listing(page_html: str, journal: str, section: str) -> list[dict]:
    items = []
    # Nature listing cards live inside <article class="u-full-height c-card ...">
    articles = re.findall(r"<article\b[^>]*>.*?</article>", page_html, flags=re.S | re.I)
    for art in articles:
        link_m = re.search(r'href="(/articles/([a-zA-Z0-9\-]+))"', art)
        if not link_m:
            continue
        rel_url, article_id = link_m.group(1), link_m.group(2)
        url = "https://www.nature.com" + rel_url

        title_m = re.search(r'<h3[^>]*>.*?<a[^>]*>(.*?)</a>', art, flags=re.S | re.I)
        title = strip_tags(title_m.group(1)) if title_m else ""

        type_m = re.search(r'data-test="article-type"[^>]*>(.*?)</', art, flags=re.S | re.I)
        if not type_m:
            type_m = re.search(r'class="c-meta__type"[^>]*>(.*?)</', art, flags=re.S | re.I)
        art_type = strip_tags(type_m.group(1)) if type_m else ""

        date_m = re.search(r'<time[^>]*datetime="(\d{4}-\d{2}-\d{2})"', art, flags=re.I)
        pub_date = date_m.group(1) if date_m else ""

        open_access = bool(
            re.search(r"Open Access", art, flags=re.I)
            or re.search(r"u-color-open-access", art, flags=re.I)
        )

        authors = []
        for am in re.findall(r'<li[^>]*itemprop="name"[^>]*>(.*?)</li>', art, flags=re.S | re.I):
            a = strip_tags(am)
            if a:
                authors.append(a)
        if not authors:
            for am in re.findall(r'<span[^>]*itemprop="name"[^>]*>(.*?)</span>', art, flags=re.S | re.I):
                a = strip_tags(am)
                if a:
                    authors.append(a)

        summary_m = re.search(r'data-test="article-description"[^>]*>(.*?)</', art, flags=re.S | re.I)
        if not summary_m:
            summary_m = re.search(r'class="c-card__summary[^"]*"[^>]*>(.*?)</div>', art, flags=re.S | re.I)
        teaser = strip_tags(summary_m.group(1)) if summary_m else ""

        items.append({
            "journal": journal,
            "section": section,
            "article_id": article_id,
            "doi": f"10.1038/{article_id}",
            "url": url,
            "title": title,
            "type": art_type,
            "published": pub_date,
            "open_access": open_access,
            "authors": "、".join(authors),
            "teaser": teaser,
        })
    return items


def parse_article_page(page_html: str, url: str) -> dict:
    m_id = re.search(r"/articles/([a-zA-Z0-9\-]+)", url)
    article_id = m_id.group(1) if m_id else ""

    title_m = re.search(r'<meta\s+name="citation_title"\s+content="([^"]+)"', page_html, flags=re.I)
    title = html.unescape(title_m.group(1)).strip() if title_m else ""

    type_m = re.search(r'data-test="article-category"[^>]*>(.*?)</', page_html, flags=re.S | re.I)
    if not type_m:
        type_m = re.search(r'<meta\s+name="dc\.type"\s+content="([^"]+)"', page_html, flags=re.I)
    art_type = strip_tags(type_m.group(1)) if type_m else ""

    date_m = re.search(r'<meta\s+name="citation_online_date"\s+content="([^"]+)"', page_html, flags=re.I)
    pub_date = date_m.group(1).replace("/", "-") if date_m else ""

    open_access = bool(
        re.search(r'data-test="open-access"', page_html, flags=re.I)
        or re.search(r'"isOpenAccess"\s*:\s*true', page_html, flags=re.I)
    )

    preprint_m = re.search(
        r"A preprint version of the article is available at\s*<a[^>]*href=\"([^\"]+)\"",
        page_html,
        flags=re.S | re.I,
    )
    preprint_url = html.unescape(preprint_m.group(1)).strip() if preprint_m else ""

    abs_m = re.search(r'id="Abs1-content"[^>]*>(.*?)</div>', page_html, flags=re.S | re.I)
    if not abs_m:
        abs_m = re.search(r'<meta\s+name="dc\.description"\s+content="([^"]+)"', page_html, flags=re.I)
    abstract = strip_tags(abs_m.group(1)) if abs_m else ""

    # Commentary target links (for News & Views / Research Briefing)
    body_m = re.search(r'class="c-article-body"[^>]*>(.*?)</article>', page_html, flags=re.S | re.I)
    body_html = body_m.group(1) if body_m else page_html

    # Prefer extracting full <section data-title="..."> blocks for OA body text
    # so nested </article> cards inside recommendations do not prematurely truncate content.
    sections = re.findall(
        r'<section[^>]*data-title="([^"]+)"[^>]*>(.*?)</section>',
        page_html,
        flags=re.S | re.I,
    )
    preferred_titles = ("main", "introduction", "results", "discussion", "methods", "summary", "abstract")
    kept_parts = []
    if sections:
        for stitle, sbody in sections:
            tl = stitle.strip().lower()
            if any(tl.startswith(pt) for pt in preferred_titles) and "references" not in tl and "similar" not in tl:
                txt = strip_tags(sbody)
                if txt:
                    kept_parts.append(f"[{stitle.strip()}] {txt}")
    full_section_html = " ".join(sbody for _, sbody in sections) if sections else ""
    link_scan_html = full_section_html if len(full_section_html) > len(body_html) else body_html
    target_ids = sorted(set(
        re.findall(r"nature\.com/articles/(s(?:42256|43588|41592)-\d{3}-\d{5}-[0-9a-zA-Z]+)", link_scan_html)
    ))
    target_ids = [t for t in target_ids if t != article_id]

    if open_access:
        if kept_parts:
            excerpt = "\n\n".join(kept_parts)[:12000]
        else:
            body_text = strip_tags(body_html)
            excerpt = (body_text if len(body_text) > len(abstract) else abstract)[:12000]
    else:
        excerpt = abstract

    return {
        "article_id": article_id,
        "url": url,
        "title": title,
        "type": art_type,
        "published": pub_date,
        "open_access": open_access,
        "preprint_url": preprint_url,
        "abstract": abstract,
        "linked_target_ids": target_ids,
        "body_excerpt": excerpt,
    }


def main():
    parser = argparse.ArgumentParser(description="Fetch Nature NMI/NCS/NMeth listings or article details.")
    parser.add_argument("--days", type=int, default=10, help="Lookback window in days (default: 10).")
    parser.add_argument("--page", type=int, default=1, help="Listing page number (default: 1).")
    parser.add_argument("--journal", choices=["NMI", "NCS", "NMeth"], help="Filter to a single journal.")
    parser.add_argument("--section", choices=["research", "review"], help="Filter to a single section.")
    parser.add_argument("--article", help="Fetch details for a single Nature article URL.")
    parser.add_argument("--all", action="store_true", help="Do not filter listings by --days.")
    args = parser.parse_args()

    if args.article:
        try:
            page_html = fetch_html(args.article)
            data = parse_article_page(page_html, args.article)
            print(json.dumps(data, ensure_ascii=False, indent=2))
        except Exception as exc:
            print(json.dumps({"error": str(exc), "url": args.article}, ensure_ascii=False))
            sys.exit(1)
        return

    today = datetime.now(SGT).date()
    cutoff = today - timedelta(days=max(args.days - 1, 0))
    results = []
    errors = []

    for journal, section, base_url in LISTINGS:
        if args.journal and journal != args.journal:
            continue
        if args.section and section != args.section:
            continue
        url = base_url if args.page == 1 else f"{base_url}?searchType=journalSearch&sort=PubDate&page={args.page}"
        try:
            page_html = fetch_html(url)
            items = parse_listing(page_html, journal, section)
            total_on_page = len(items)
            all_within_window = True
            filtered = []
            for it in items:
                pdate = it.get("published", "")
                in_win = True
                if not args.all and pdate:
                    try:
                        d = datetime.strptime(pdate, "%Y-%m-%d").date()
                        in_win = d >= cutoff
                    except ValueError:
                        in_win = True
                if not in_win:
                    all_within_window = False
                else:
                    filtered.append(it)
            results.append({
                "journal": journal,
                "section": section,
                "url": url,
                "total_on_page": total_on_page,
                "all_within_window": (total_on_page > 0 and all_within_window),
                "items": filtered,
            })
        except (urllib.error.URLError, Exception) as exc:
            errors.append({"journal": journal, "section": section, "url": url, "error": str(exc)})

    print(json.dumps({
        "today_sgt": today.isoformat(),
        "cutoff_sgt": cutoff.isoformat(),
        "page": args.page,
        "listings": results,
        "errors": errors,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
