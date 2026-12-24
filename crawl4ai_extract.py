#!/usr/bin/env python3
"""CRAWL4AI_EXTRACT_V1: fetch URL and return 'fit_markdown' (main content only, no navigation/ads).

Usage:
  crawl4ai_extract.py <url> [limit]
stdout = cleaned text (max `limit` characters). exit 0 and empty stdout on failure.
Runs in an ISOLATED venv (~/.gamacode-crawl4ai/venv) so it doesn't touch the harness's system Python.
"""
import sys
import os
import asyncio
import json

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.expanduser("~/.cache/ms-playwright"))
os.environ.setdefault("CRAWL4_AI_BASE_DIRECTORY", "~/.gamacode-crawl4ai/c4ai-data")


async def _run(url, limit):
    from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
    from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

    try:  # ~10x brzi lxml filter (crawl4ai >=0.9.4)
        from crawl4ai.content_filter_strategy import PruningContentFilterLXML as _PCF
    except Exception:
        from crawl4ai.content_filter_strategy import PruningContentFilter as _PCF

    mgen = DefaultMarkdownGenerator(
        content_filter=_PCF(
            threshold=0.45, threshold_type="dynamic", min_word_threshold=0
        ),
    )
    cfg = CrawlerRunConfig(
        markdown_generator=mgen,
        cache_mode=CacheMode.BYPASS,
        page_timeout=20000,
        word_count_threshold=10,
        verbose=False,
    )
    async with AsyncWebCrawler(verbose=False, headless=True, browser_type="chromium") as crawler:
        r = await crawler.arun(url=url, config=cfg)
        if not getattr(r, "success", False):
            return ""
        res = r.markdown
        if hasattr(res, "fit_markdown") and res.fit_markdown:
            return res.fit_markdown
        if hasattr(res, "raw_markdown") and res.raw_markdown:
            return res.raw_markdown
        return str(res or "")


def main():
    if len(sys.argv) < 2:
        return ""
    url = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 6000
    try:
        out = asyncio.run(asyncio.wait_for(_run(url, limit), timeout=45))
    except Exception as e:
        sys.stderr.write("ERR %s\n" % str(e)[:200])
        return ""
    return (out or "").strip()[:limit]


if __name__ == "__main__":
    sys.stdout.write(main())
