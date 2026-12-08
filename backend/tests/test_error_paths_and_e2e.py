from __future__ import annotations

import io
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.agent.orchestrator import (
    ResearchAgentOrchestrator,
    compose_brief_from_claims,
    reverify_and_recompose,
)
from backend.app.database import Database
from backend.app.export import render_brief_pdf
from backend.app.main import app
from backend.schemas.brief import Claim, EvidencePage, SearchResult
from backend.tools.fetch import fetch_page
from backend.tools.search import SearchProvider, SearchProviderError, search_with_resilience
from backend.tools.verify import verify_claim_deterministic


class FailingSearchProvider(SearchProvider):
    name = "failing_primary"

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        raise SearchProviderError("Rate limited", status_code=429, retryable=True)


class FallbackSearchProvider(SearchProvider):
    name = "fallback_serper"

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        return [
            SearchResult(
                title="Fallback Result",
                url="https://www.iea.org/fallback",
                snippet="Fallback snippet",
                published_date="2026-01-01",
                domain="iea.org",
            )
        ]


@pytest.mark.asyncio
async def test_search_backoff_and_fallback_to_second_provider_and_demo() -> None:
    # Switches from FailingSearchProvider -> FallbackSearchProvider
    results, used, warnings = await search_with_resilience(
        query="EV charging",
        topic="EV charging",
        demo_mode=False,
        providers=[FailingSearchProvider(), FallbackSearchProvider()],
        max_retries=1,
        base_delay=0.01,
    )
    assert used == "fallback_serper"
    assert len(results) == 1
    assert any("switching to fallback" in w.lower() for w in warnings)

    # Switches all the way to Demo mode if all live providers fail
    results2, used2, warnings2 = await search_with_resilience(
        query="EV charging",
        topic="Global Electric Vehicle Charging Infrastructure Market",
        demo_mode=False,
        providers=[FailingSearchProvider()],
        max_retries=0,
        base_delay=0.01,
    )
    assert used2 == "demo"
    assert len(results2) > 0
    assert any("demo" in w.lower() for w in warnings2)


@pytest.mark.asyncio
async def test_fetch_handles_403_404_non_html_and_timeout(tmp_path) -> None:
    db = Database(str(tmp_path / "fetch.db"))
    db.create_run("r_fetch", "EV", None, None, False, "2026-12-06T00:00:00Z")

    def handler(request: httpx.Request) -> httpx.Response:
        if "403" in str(request.url):
            return httpx.Response(403, text="Forbidden")
        if "404" in str(request.url):
            return httpx.Response(404, text="Not Found")
        if "pdf" in str(request.url):
            return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF-1.4")
        if "timeout" in str(request.url):
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html><body><p>OK</p></body></html>")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        p403 = await fetch_page("https://ft.com/403", "r_fetch", db, http_client=client)
        p404 = await fetch_page("https://spglobal.com/404", "r_fetch", db, http_client=client)
        ppdf = await fetch_page("https://iea.org/report.pdf", "r_fetch", db, http_client=client)
        pto = await fetch_page("https://reuters.com/timeout", "r_fetch", db, http_client=client)

    assert p403.status == "skipped"
    assert p404.status == "failed"
    assert ppdf.status == "skipped"
    assert pto.status == "failed"


@pytest.mark.asyncio
async def test_compose_brief_retries_on_uncited_number_then_succeeds(tmp_path) -> None:
    db = Database(str(tmp_path / "retry.db"))
    now = "2026-12-06T00:00:00Z"
    db.create_run("r_ret", "EV Charging", None, None, False, now)
    page = EvidencePage(
        page_id="pg_1",
        run_id="r_ret",
        url="https://www.iea.org/ev",
        domain="iea.org",
        title="IEA EV Report",
        publisher="IEA",
        published_date="2026-04-22",
        fetched_at=now,
        content_hash="h1",
        cleaned_text="Global public EV charging points reached 5.4 million units in 2025.",
        tier=1,
        recency_status="current",
        status="fetched",
    )
    db.save_page(page)
    claim = Claim(
        claim_id="clm_1",
        run_id="r_ret",
        page_id="pg_1",
        statement="Global public EV charging points reached 5.4 million units in 2025.",
        value="5.4",
        unit="million units",
        year_or_period="2025",
        source_url=page.url,
        source_title=page.title,
        publisher=page.publisher,
        supporting_quote="Global public EV charging points reached 5.4 million units in 2025.",
        tier=1,
        verification_status="verified",
    )
    db.save_claim(claim)

    # Mock Gemini returning invalid uncited number on first 2 attempts, valid cited brief on 3rd
    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, **_kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                # Invalid uncited hallucinated number 99.9
                return SimpleNamespace(
                    text='{"title":"EV Brief","executive_summary":"Market hit 99.9 million in 2025.","key_figures":[{"label":"Chargers","claim_id":"clm_1"}],"sections":[],"limitations":[]}'
                )
            return SimpleNamespace(
                text='{"title":"EV Brief","executive_summary":"Global public EV charging points reached 5.4 million units in 2025 [1].","key_figures":[{"label":"Chargers","claim_id":"clm_1"}],"sections":[{"heading":"Scale","text":"Public charging points reached 5.4 million units in 2025 [1].","claim_ids":["clm_1"]}],"limitations":[]}'
            )

    fake_client = SimpleNamespace(models=FakeModels())
    retry_logs: list[str] = []

    brief = await compose_brief_from_claims(
        topic="EV Charging",
        all_claims=[claim],
        pages_by_id={"pg_1": page},
        gemini_client=fake_client,
        demo_mode=False,
        max_retries=3,
        on_retry=retry_logs.append,
    )
    assert calls["n"] == 2
    assert len(retry_logs) == 1
    assert "5.4 million" in brief.executive_summary
    # Fewer than 5 verified figures -> honest limitation added
    assert any("Only 1 verified" in lim for lim in brief.limitations)


@pytest.mark.asyncio
async def test_demo_end_to_end_tampering_and_single_page_pdf(tmp_path) -> None:
    db = Database(str(tmp_path / "e2e.db"))
    orch = ResearchAgentOrchestrator(db)
    topic = "Global Electric Vehicle Charging Infrastructure Market"
    run_id = "run_e2e_demo"
    db.create_run(run_id, topic, "Global", "2024-2026 Current", True, "2026-12-06T00:00:00Z")

    brief = await orch.run(run_id=run_id, topic=topic, max_sources=8, force_demo=True)
    assert brief is not None
    assert len(brief.sources) >= 5
    assert brief.fact_check_summary.verified >= 5
    assert brief.fact_check_summary.conflicts >= 1

    # Verify PDF exports cleanly as strictly 1 A4 page
    pdf_bytes = await render_brief_pdf(brief)
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) == 1

    # Tampering test: locate the $34.8 claim in SQLite, tamper with its supporting_quote,
    # re-run verify_claim + compose_brief, and confirm $34.8 disappears from the brief!
    claims = db.list_claims(run_id)
    target = next(c for c in claims if "$34.8" in c.value)
    assert target.verification_status == "verified"
    assert any("$34.8" in kf.value for kf in brief.key_figures)

    target.supporting_quote = "Tampered quote that does not match stored text ($34.8 billion in 2025)"
    db.save_claim(target)

    checked = verify_claim_deterministic(target.claim_id, db)
    assert checked.verification_status == "unverified"

    recomposed = await reverify_and_recompose(run_id, db)
    assert all("$34.8" not in kf.value for kf in recomposed.key_figures)
    assert "$34.8" not in recomposed.executive_summary
    assert all("$34.8" not in s.text for s in recomposed.sections)


def test_api_vague_topic_returns_400() -> None:
    client = TestClient(app)
    resp = client.post("/api/briefs", json={"topic": "market"})
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "TOPIC_TOO_VAGUE"
    assert "too broad" in body["message"].lower()


def test_api_delete_single_run_and_clear_history(tmp_path, monkeypatch) -> None:
    import backend.app.main as main_mod

    test_db = Database(str(tmp_path / "hist.db"))
    test_db.create_run("r_del_1", "Topic One", None, None, True, "2026-12-06T00:00:00Z", status="completed")
    test_db.create_run("r_del_2", "Topic Two", None, None, True, "2026-12-06T00:01:00Z", status="completed")
    monkeypatch.setattr(main_mod, "db", test_db)

    client = TestClient(app)
    assert len(client.get("/api/briefs").json()["items"]) == 2

    del_resp = client.delete("/api/briefs/r_del_1")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    remaining = client.get("/api/briefs").json()["items"]
    assert [r["run_id"] for r in remaining] == ["r_del_2"]

    missing_resp = client.delete("/api/briefs/nonexistent")
    assert missing_resp.status_code == 404

    clear_resp = client.delete("/api/briefs")
    assert clear_resp.status_code == 200
    assert clear_resp.json()["deleted_count"] == 1
    assert client.get("/api/briefs").json()["items"] == []
