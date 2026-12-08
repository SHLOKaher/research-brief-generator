from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import httpx
import trafilatura
from bs4 import BeautifulSoup

from backend.app.config import get_settings
from backend.app.database import Database
from backend.schemas.brief import EvidencePage
from backend.tools.demo_data import get_demo_pages_for_topic
from backend.tools.source_discipline import (
    check_duplicate_content,
    classify_source_tier,
    compute_content_hash,
    evaluate_recency,
    extract_domain,
    infer_publisher,
    normalize_text,
)

logger = logging.getLogger(__name__)

PAYWALL_SIGNATURES = (
    "subscribe to read",
    "subscription required",
    "sign in to continue reading",
    "create a free account to read",
    "this article is for subscribers",
)


def _extract_html_content(html: str, url: str) -> tuple[str, str, str | None]:
    """Extract cleaned text, title, and published date from HTML using trafilatura + BS4 fallback."""
    title = ""
    published_date: str | None = None

    extracted = trafilatura.extract(
        html,
        url=url,
        include_comments=False,
        include_tables=True,
        no_fallback=False,
        favor_precision=False,
    )
    meta = trafilatura.extract_metadata(html, default_url=url)
    if meta:
        title = (meta.title or "").strip()
        if meta.date:
            published_date = str(meta.date).strip()

    soup = BeautifulSoup(html, "lxml")
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()

    if not published_date:
        for attr in (
            {"property": "article:published_time"},
            {"name": "pubdate"},
            {"name": "publishdate"},
            {"name": "date"},
            {"itemprop": "datePublished"},
        ):
            tag = soup.find("meta", attrs=attr)
            if tag and tag.get("content"):
                published_date = str(tag["content"]).strip()
                break

    if not extracted:
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            tag.decompose()
        extracted = soup.get_text(" ", strip=True)

    return normalize_text(extracted or ""), title or url, published_date


async def fetch_page(
    url: str,
    run_id: str,
    db: Database,
    topic: str = "",
    hint_title: str = "",
    hint_published_date: str | None = None,
    demo_mode: bool = False,
    allow_historical: bool = False,
    http_client: httpx.AsyncClient | None = None,
    fallback_raw_content: str | None = None,
) -> EvidencePage:
    """
    Fetch a URL (or cached Demo page), apply source tiering, recency, and deduplication,
    and persist the EvidencePage in the SQLite evidence store.
    """
    settings = get_settings()
    now_iso = datetime.now(timezone.utc).isoformat()
    domain = extract_domain(url)
    page_id = f"pg_{uuid.uuid4().hex[:10]}"

    # Avoid re-fetching the exact same URL within the same run
    existing_pages = db.list_pages(run_id)
    for existing in existing_pages:
        if existing.url == url:
            return existing

    cleaned_text = ""
    title = hint_title or url
    published_date = hint_published_date
    error_reason: str | None = None
    fetch_status: str = "fetched"

    if demo_mode:
        fixtures = {f.url: f for f in get_demo_pages_for_topic(topic)}
        fixture = fixtures.get(url)
        if fixture is None:
            fetch_status = "failed"
            error_reason = "URL not found in Demo cached evidence store"
        elif fixture.simulate_error:
            fetch_status = "skipped"
            error_reason = f"Simulated HTTP {fixture.simulate_error} (paywall/dead link skipped)"
            title = fixture.title
            published_date = fixture.published_date
        else:
            cleaned_text = normalize_text(fixture.text)
            title = fixture.title
            published_date = fixture.published_date
    else:
        try:
            owns_client = http_client is None
            client = http_client or httpx.AsyncClient(
                timeout=settings.fetch_timeout_seconds,
                follow_redirects=True,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                },
            )
            try:
                resp = await client.get(url)
            finally:
                if owns_client:
                    await client.aclose()

            if resp.status_code in (401, 403, 451):
                if (
                    resp.status_code == 403
                    and fallback_raw_content
                    and len(fallback_raw_content.split()) >= 60
                    and not any(sig in fallback_raw_content.lower()[:1200] for sig in PAYWALL_SIGNATURES)
                ):
                    cleaned_text = normalize_text(fallback_raw_content)
                else:
                    fetch_status = "skipped"
                    error_reason = f"HTTP {resp.status_code} access denied / paywall"
            elif resp.status_code == 404:
                fetch_status = "failed"
                error_reason = "HTTP 404 dead link"
            elif resp.status_code >= 400:
                fetch_status = "failed"
                error_reason = f"HTTP {resp.status_code} fetch error"
            else:
                content_type = (resp.headers.get("content-type") or "").lower()
                if "html" not in content_type and "text/plain" not in content_type:
                    fetch_status = "skipped"
                    error_reason = f"Unsupported non-HTML content-type: {content_type}"
                elif len(resp.content) > settings.max_page_bytes:
                    fetch_status = "skipped"
                    error_reason = (
                        f"Page exceeds size limit ({len(resp.content)} > {settings.max_page_bytes} bytes)"
                    )
                else:
                    extracted_text, extracted_title, extracted_date = _extract_html_content(
                        resp.text, url
                    )
                    cleaned_text = extracted_text
                    if extracted_title:
                        title = extracted_title
                    if extracted_date and not published_date:
                        published_date = extracted_date

                    lowered = cleaned_text.lower()
                    if len(cleaned_text.split()) < 25 or any(
                        sig in lowered[:1200] for sig in PAYWALL_SIGNATURES
                    ):
                        fetch_status = "skipped"
                        error_reason = "Paywall or insufficient readable text detected"
        except httpx.TimeoutException:
            fetch_status = "failed"
            error_reason = f"Request timeout after {settings.fetch_timeout_seconds}s"
        except httpx.RequestError as exc:
            fetch_status = "failed"
            error_reason = f"Network error: {exc}"

    tier, tier_reason = classify_source_tier(url, title=title, text=cleaned_text)
    publisher = infer_publisher(domain, title=title)
    recency_status = evaluate_recency(published_date, allow_historical=allow_historical)

    is_duplicate = False
    duplicate_of: str | None = None
    content_hash = compute_content_hash(cleaned_text)

    if fetch_status == "fetched" and cleaned_text:
        is_duplicate, duplicate_of, content_hash = check_duplicate_content(
            cleaned_text, existing_pages
        )
        if is_duplicate:
            fetch_status = "skipped"
            error_reason = f"Duplicate/syndicated content matching {duplicate_of}"

    if fetch_status == "fetched" and recency_status == "rejected_old":
        fetch_status = "skipped"
        error_reason = f"Source older than 5 years ({published_date}); rejected by recency policy"

    page = EvidencePage(
        page_id=page_id,
        run_id=run_id,
        url=url,
        domain=domain,
        title=title,
        publisher=publisher,
        published_date=published_date,
        fetched_at=now_iso,
        content_hash=content_hash,
        cleaned_text=cleaned_text,
        tier=tier,
        tier_reason=tier_reason,
        recency_status=recency_status,
        is_duplicate=is_duplicate,
        duplicate_of=duplicate_of,
        status=fetch_status,  # type: ignore[arg-type]
        error_reason=error_reason,
    )
    db.save_page(page)
    return page
