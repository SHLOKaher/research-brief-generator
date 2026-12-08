from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.app.database import Database
from backend.schemas.brief import Claim, EvidencePage
from backend.tools.verify import cross_check_claims, verify_claim_deterministic


def _seed_page_and_claim(
    db: Database,
    page_text: str = "The global market reached $34.8 billion in 2025 according to official estimates.",
    quote: str = "The global market reached $34.8 billion in 2025",
    value: str = "$34.8",
    unit: str = "USD billion",
    period: str = "2025",
    tier: int = 2,
) -> tuple[EvidencePage, Claim]:
    now = datetime.now(timezone.utc).isoformat()
    db.create_run("run_t1", "Test Market", None, None, True, now)
    page = EvidencePage(
        page_id="pg_1",
        run_id="run_t1",
        url="https://www.mckinsey.com/test",
        domain="mckinsey.com",
        title="Test Report",
        publisher="McKinsey & Company",
        published_date="2026-03-01",
        fetched_at=now,
        content_hash="abc",
        cleaned_text=page_text,
        tier=tier,  # type: ignore[arg-type]
        recency_status="current",
        status="fetched",
    )
    db.save_page(page)
    claim = Claim(
        claim_id="clm_1",
        run_id="run_t1",
        page_id="pg_1",
        statement="The global market reached $34.8 billion in 2025.",
        value=value,
        unit=unit,
        year_or_period=period,
        source_url=page.url,
        source_title=page.title,
        publisher=page.publisher,
        published_date=page.published_date,
        supporting_quote=quote,
        tier=tier,  # type: ignore[arg-type]
    )
    db.save_claim(claim)
    return page, claim


def test_verify_claim_exact_and_normalized_whitespace(tmp_path) -> None:
    db = Database(str(tmp_path / "test.db"))
    _seed_page_and_claim(
        db,
        page_text="The   global   market   reached   $34.8   billion   in   2025.",
        quote="The global market reached $34.8 billion in 2025.",
    )
    res = verify_claim_deterministic("clm_1", db)
    assert res.verification_status == "verified"


def test_verify_claim_number_mismatch(tmp_path) -> None:
    db = Database(str(tmp_path / "test.db"))
    _seed_page_and_claim(db, value="$42.0")
    res = verify_claim_deterministic("clm_1", db)
    assert res.verification_status == "mismatch"
    assert "Numeric value" in res.verification_details


def test_verify_claim_altered_quote_fails(tmp_path) -> None:
    db = Database(str(tmp_path / "test.db"))
    _seed_page_and_claim(
        db,
        quote="The global market reached $34.8 billion in 2025 roughly",
    )
    res = verify_claim_deterministic("clm_1", db)
    assert res.verification_status == "unverified"
    assert "verbatim" in res.verification_details.lower()


def test_verify_claim_period_mismatch(tmp_path) -> None:
    db = Database(str(tmp_path / "test.db"))
    _seed_page_and_claim(db, period="2023")
    res = verify_claim_deterministic("clm_1", db)
    assert res.verification_status == "mismatch"
    assert "Period mismatch" in res.verification_details


def test_verify_claim_rejects_tier3_figure(tmp_path) -> None:
    db = Database(str(tmp_path / "test.db"))
    _seed_page_and_claim(db, tier=3)
    res = verify_claim_deterministic("clm_1", db)
    assert res.verification_status == "unverified"
    assert "Tier 3" in res.verification_details


def test_verify_claim_secondary_entailment_check(tmp_path) -> None:
    db = Database(str(tmp_path / "test.db"))
    _seed_page_and_claim(db)
    res = verify_claim_deterministic(
        "clm_1",
        db,
        entailment_fn=lambda _c: ("unsupported", "Quote refers to a regional sub-segment"),
    )
    assert res.verification_status == "mismatch"
    assert res.entailment_status == "unsupported"


def test_cross_check_detects_over_10_percent_conflict() -> None:
    c1 = Claim(
        claim_id="c1",
        statement="Global market revenue is projected to reach $121.4 billion by 2030.",
        value="$121.4",
        unit="USD billion",
        year_or_period="2030",
        source_url="https://grandviewresearch.com/a",
        source_title="GVR",
        publisher="Grand View Research",
        supporting_quote="reach $121.4 billion by 2030",
        verification_status="verified",
    )
    c2 = Claim(
        claim_id="c2",
        statement="McKinsey estimates global market revenue could reach $96.0 billion by 2030.",
        value="$96.0",
        unit="USD billion",
        year_or_period="2030",
        source_url="https://mckinsey.com/b",
        source_title="McKinsey",
        publisher="McKinsey & Company",
        supporting_quote="reach $96.0 billion by 2030",
        verification_status="verified",
    )
    updated, conflicts = cross_check_claims(
        [c1, c2],
        url_to_citation_id={"https://grandviewresearch.com/a": 1, "https://mckinsey.com/b": 2},
    )
    assert len(conflicts) == 1
    assert conflicts[0].citation_ids == [1, 2]
    assert updated[0].conflict_group_id == "conflict_1"
    assert updated[1].conflict_group_id == "conflict_1"


def test_cross_check_ignores_under_10_percent_variance() -> None:
    c1 = Claim(
        claim_id="c1",
        statement="Global market size reached $34.8 billion in 2025.",
        value="$34.8",
        unit="USD billion",
        year_or_period="2025",
        source_url="https://grandviewresearch.com/a",
        source_title="GVR",
        publisher="Grand View Research",
        supporting_quote="valued at $34.8 billion in 2025",
        verification_status="verified",
    )
    c2 = Claim(
        claim_id="c2",
        statement="McKinsey estimates market revenue generated $33.2 billion in 2025.",
        value="$33.2",
        unit="USD billion",
        year_or_period="2025",
        source_url="https://mckinsey.com/b",
        source_title="McKinsey",
        publisher="McKinsey & Company",
        supporting_quote="generated $33.2 billion in 2025",
        verification_status="verified",
    )
    _, conflicts = cross_check_claims([c1, c2])
    assert conflicts == []
