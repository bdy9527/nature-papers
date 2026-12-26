#!/usr/bin/env python3
"""Fetch unseen Nature NMI/NCS/NMeth items + full text/abstracts into data/inbox.json.

Intended to run in GitHub Actions (with outbound internet) so downstream
Antigravity Cloud Automations can summarize completely offline from the repo.
Uses Python standard library only.
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
from datetime import datetime, timedelta, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import fetch_nature  # noqa: E402

SGT = timezone(timedelta(hours=8))

LISTING_RETRY_BACKOFFS = (5, 15, 30)
ARTICLE_RETRY_BACKOFFS = (3, 10)
REQUEST_DELAY_SECS = 0.8

CAND_TYPES = {
    "Article",
    "Analysis",
    "Brief Communication",
    "Resource",
    "Registered Report",
    "Review Article",
    "Perspective",
    "Primer",
}
COMM_TYPES = {"News & Views", "Research Briefing"}


def load_json(path: str, default):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_seen_ids(data_dir: str) -> set[str]:
    papers = load_json(os.path.join(data_dir, "papers.json"), {})
    commentary = load_json(os.path.join(data_dir, "commentary.json"), {})
    skipped = load_json(os.path.join(data_dir, "skipped.json"), {})
    legacy = load_json(os.path.join(data_dir, "legacy_dedup_ids.json"), [])
    seen = set()
    if isinstance(papers, dict):
        seen.update(papers.keys())
    if isinstance(commentary, dict):
        seen.update(commentary.keys())
    if isinstance(skipped, dict):
        seen.update(skipped.keys())
    if isinstance(legacy, list):
        seen.update(str(x) for x in legacy if x)
    return seen


def fetch_listing_with_retry(
    journal: str, section: str, base_url: str, page: int, cutoff_date
) -> tuple[list[dict], bool, str | None]:
    url = base_url if page == 1 else f"{base_url}?searchType=journalSearch&sort=PubDate&page={page}"
    last_err = None
    max_attempts = len(LISTING_RETRY_BACKOFFS) + 1
    for attempt in range(max_attempts):
        if attempt > 0:
            time.sleep(LISTING_RETRY_BACKOFFS[attempt - 1])
        try:
            page_html = fetch_nature.fetch_html(url)
            items = fetch_nature.parse_listing(page_html, journal, section)
            total_on_page = len(items)
            all_within = total_on_page > 0
            filtered = []
            for it in items:
                pdate = it.get("published", "")
                in_win = True
                if pdate:
                    try:
                        d = datetime.strptime(pdate, "%Y-%m-%d").date()
                        in_win = d >= cutoff_date
                    except ValueError:
                        in_win = True
                if not in_win:
                    all_within = False
                else:
                    filtered.append(it)
            return filtered, all_within, None
        except (urllib.error.URLError, Exception) as exc:
            last_err = str(exc)
    return [], False, last_err


def fetch_preprint_excerpt(preprint_url: str, max_chars: int = 4000) -> str:
    if not preprint_url:
        return ""
    lower = preprint_url.lower()
    if not ("arxiv.org" in lower or "biorxiv.org" in lower or "medrxiv.org" in lower):
        return ""
    try:
        page_html = fetch_nature.fetch_html(preprint_url, timeout=20)
        m = re.search(r'<meta\s+name="citation_abstract"\s+content="([^"]+)"', page_html, flags=re.I)
        if m:
            return html.unescape(m.group(1)).strip()[:max_chars]
        m = re.search(r'<blockquote\s+class="abstract[^"]*"[^>]*>(.*?)</blockquote>', page_html, flags=re.S | re.I)
        if m:
            return fetch_nature.strip_tags(m.group(1))[:max_chars]
        m = re.search(r'<div[^>]*class="[^"]*abstract[^"]*"[^>]*>(.*?)</div>', page_html, flags=re.S | re.I)
        if m:
            return fetch_nature.strip_tags(m.group(1))[:max_chars]
    except Exception:
        return ""
    return ""


def enrich_item(item: dict) -> dict:
    enriched = dict(item)
    url = item["url"]
    last_err = None
    max_attempts = len(ARTICLE_RETRY_BACKOFFS) + 1
    for attempt in range(max_attempts):
        if attempt > 0:
            time.sleep(ARTICLE_RETRY_BACKOFFS[attempt - 1])
        try:
            page_html = fetch_nature.fetch_html(url, timeout=25)
            details = fetch_nature.parse_article_page(page_html, url)
            enriched["abstract"] = details.get("abstract", "")
            enriched["body_excerpt"] = details.get("body_excerpt", "")
            enriched["preprint_url"] = details.get("preprint_url", "")
            enriched["linked_target_ids"] = details.get("linked_target_ids", [])
            if details.get("type"):
                enriched["type"] = details["type"]
            if details.get("published"):
                enriched["published"] = details["published"]
            if isinstance(details.get("open_access"), bool):
                enriched["open_access"] = details["open_access"]
            last_err = None
            break
        except (urllib.error.URLError, Exception) as exc:
            last_err = str(exc)
    if last_err:
        enriched["fetch_error"] = last_err
        enriched.setdefault("abstract", "")
        enriched.setdefault("body_excerpt", "")
        enriched.setdefault("preprint_url", "")
        enriched.setdefault("linked_target_ids", [])

    if not enriched.get("open_access") and enriched.get("preprint_url"):
        pre_abs = fetch_preprint_excerpt(enriched["preprint_url"])
        if pre_abs:
            enriched["preprint_excerpt"] = pre_abs
    return enriched


def index_unseen_items(items, seen: set[str]) -> dict[str, dict]:
    indexed: dict[str, dict] = {}
    if not isinstance(items, list):
        return indexed
    for it in items:
        if not isinstance(it, dict):
            continue
        aid = it.get("article_id", "")
        if aid and aid not in seen:
            indexed[aid] = it
    return indexed


def merge_enriched(
    fresh_items_by_id: dict[str, dict],
    prev_items_by_id: dict[str, dict],
) -> list[dict]:
    merged: dict[str, dict] = {}
    # Start with previously fetched unseen items so transient failures never lose queued items.
    for aid, prev_it in prev_items_by_id.items():
        merged[aid] = prev_it

    for aid, raw_it in fresh_items_by_id.items():
        prev_it = prev_items_by_id.get(aid)
        if prev_it and not prev_it.get("fetch_error") and (prev_it.get("abstract") or prev_it.get("body_excerpt")):
            merged[aid] = prev_it
            continue
        time.sleep(REQUEST_DELAY_SECS)
        enriched = enrich_item(raw_it)
        if enriched.get("fetch_error") and prev_it and not prev_it.get("fetch_error"):
            merged[aid] = prev_it
        else:
            merged[aid] = enriched

    result = list(merged.values())
    result.sort(key=lambda x: (x.get("published", ""), x.get("article_id", "")), reverse=True)
    return result


def main():
    parser = argparse.ArgumentParser(description="Fetch unseen Nature papers into data/inbox.json.")
    parser.add_argument("--days", type=int, default=10, help="Lookback window in days (default: 10).")
    parser.add_argument("--data-dir", default=os.path.join(REPO_ROOT, "data"), help="Path to data/ directory.")
    parser.add_argument("--output", default="", help="Output path (default: <data-dir>/inbox.json).")
    args = parser.parse_args()

    out_path = args.output or os.path.join(args.data_dir, "inbox.json")
    now_sgt = datetime.now(SGT)
    today_date = now_sgt.date()
    cutoff_date = today_date - timedelta(days=max(args.days - 1, 0))

    seen = load_seen_ids(args.data_dir)
    prev_inbox = load_json(out_path, {})
    if not isinstance(prev_inbox, dict):
        prev_inbox = {}
    prev_candidates = index_unseen_items(prev_inbox.get("new_candidates"), seen)
    prev_commentaries = index_unseen_items(prev_inbox.get("new_commentaries"), seen)

    listing_errors = []
    succeeded_listings = 0
    candidates_by_id = {}
    commentaries_by_id = {}

    for idx, (journal, section, base_url) in enumerate(fetch_nature.LISTINGS):
        if idx > 0:
            time.sleep(REQUEST_DELAY_SECS)
        items_p1, all_within, err = fetch_listing_with_retry(journal, section, base_url, 1, cutoff_date)
        if err:
            listing_errors.append({"journal": journal, "section": section, "page": 1, "url": base_url, "error": err})
            continue
        succeeded_listings += 1
        collected = list(items_p1)
        if all_within:
            time.sleep(REQUEST_DELAY_SECS)
            items_p2, _aw2, err2 = fetch_listing_with_retry(journal, section, base_url, 2, cutoff_date)
            if err2:
                listing_errors.append({"journal": journal, "section": section, "page": 2, "url": base_url, "error": err2})
            else:
                collected.extend(items_p2)

        for it in collected:
            aid = it.get("article_id", "")
            if not aid or aid in seen:
                continue
            atype = (it.get("type") or "").strip()
            if atype in CAND_TYPES:
                candidates_by_id.setdefault(aid, it)
            elif atype in COMM_TYPES:
                commentaries_by_id.setdefault(aid, it)

    all_listings_failed = succeeded_listings == 0
    prev_clean_today = (
        prev_inbox.get("today_sgt") == today_date.isoformat()
        and not prev_inbox.get("listing_errors")
    )

    if all_listings_failed and prev_clean_today:
        print(
            json.dumps(
                {
                    "output": out_path,
                    "fetched_at_sgt": now_sgt.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                    "seen_ids": len(seen),
                    "listing_errors": len(listing_errors),
                    "preserved_previous_clean_inbox": True,
                    "new_candidates": len(prev_candidates),
                    "new_commentaries": len(prev_commentaries),
                },
                ensure_ascii=False,
            )
        )
        sys.exit(2)

    new_candidates = merge_enriched(candidates_by_id, prev_candidates)
    new_commentaries = merge_enriched(commentaries_by_id, prev_commentaries)

    inbox = {
        "fetched_at_sgt": now_sgt.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "today_sgt": today_date.isoformat(),
        "cutoff_sgt": cutoff_date.isoformat(),
        "listing_errors": listing_errors,
        "new_candidates": new_candidates,
        "new_commentaries": new_commentaries,
    }

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(inbox, fh, ensure_ascii=False, indent=2)

    print(
        json.dumps(
            {
                "output": out_path,
                "fetched_at_sgt": inbox["fetched_at_sgt"],
                "seen_ids": len(seen),
                "succeeded_listings": succeeded_listings,
                "listing_errors": len(listing_errors),
                "new_candidates": len(new_candidates),
                "new_commentaries": len(new_commentaries),
            },
            ensure_ascii=False,
        )
    )

    if all_listings_failed:
        sys.exit(2)


if __name__ == "__main__":
    main()
