from __future__ import annotations

from datetime import datetime, timezone

from backend.schemas.brief import Claim, EvidencePage
from backend.tools.source_discipline import (
    check_duplicate_content,
    classify_source_tier,
    enforce_domain_diversity,
    evaluate_recency,
)


def test_source_tiering_classification() -> None:
    t1_gov, _ = classify_source_tier("https://www.iea.org/reports/ev-2026")
    t1_edu, _ = classify_source_tier("https://energy.mit.edu/research/paper")
    t2_firm, _ = classify_source_tier("https://www.mckinsey.com/industries/ev")
    t3_blog, _ = classify_source_tier("https://medium.com/@author/ev-thoughts")
    t3_unknown, _ = classify_source_tier("https://random-startup-xyz.io/post")

    assert t1_gov == 1
    assert t1_edu == 1
    assert t2_firm == 2
    assert t3_blog == 3
    assert t3_unknown == 3


def test_recency_policy() -> None:
    ref = datetime(2026, 12, 6, tzinfo=timezone.utc)
    assert evaluate_recency("2026-05-01", reference_now=ref) == "current"
    assert evaluate_recency("2024-03-01", reference_now=ref) == "stale_flagged"
    assert evaluate_recency("2019-06-01", reference_now=ref) == "rejected_old"
    assert evaluate_recency("2019-06-01", allow_historical=True, reference_now=ref) == "stale_flagged"


def test_duplicate_detection_hash_and_similarity() -> None:
    now = datetime.now(timezone.utc).isoformat()
    base_text = (
        "Capital intensive buildouts are driving consolidation across independent charging "
        "operators in Europe and North America during the first half of 2026."
    )
    is_dup, dup_of, h1 = check_duplicate_content(base_text, [])
    assert not is_dup

    existing = EvidencePage(
        page_id="pg_orig",
        run_id="r1",
        url="https://reuters.com/1",
        domain="reuters.com",
        title="Orig",
        publisher="Reuters",
        fetched_at=now,
        content_hash=h1,
        cleaned_text=base_text,
        tier=2,
        status="fetched",
    )
    is_dup2, dup_of2, _ = check_duplicate_content(base_text, [existing])
    assert is_dup2
    assert dup_of2 == "pg_orig"


def test_domain_diversity_caps_single_domain_at_40_percent() -> None:
    claims = [
        Claim(
            claim_id=f"c{i}",
            statement="Stat",
            value=str(i),
            unit="%",
            year_or_period="2025",
            source_url=f"https://reuters.com/a{i}",
            source_title="R",
            publisher="Reuters",
            supporting_quote=f"grew {i}% in 2025",
            tier=2,
            verification_status="verified",
        )
        for i in range(1, 7)
    ] + [
        Claim(
            claim_id="c7",
            statement="Stat",
            value="7",
            unit="%",
            year_or_period="2025",
            source_url="https://iea.org/1",
            source_title="IEA",
            publisher="IEA",
            supporting_quote="grew 7% in 2025",
            tier=1,
            verification_status="verified",
        ),
        Claim(
            claim_id="c8",
            statement="Stat",
            value="8",
            unit="%",
            year_or_period="2025",
            source_url="https://mckinsey.com/1",
            source_title="M",
            publisher="McKinsey",
            supporting_quote="grew 8% in 2025",
            tier=2,
            verification_status="verified",
        ),
        Claim(
            claim_id="c9",
            statement="Stat",
            value="9",
            unit="%",
            year_or_period="2025",
            source_url="https://energy.gov/1",
            source_title="DOE",
            publisher="DOE",
            supporting_quote="grew 9% in 2025",
            tier=1,
            verification_status="verified",
        ),
    ]
    trimmed, warnings = enforce_domain_diversity(claims, max_share=0.40, min_domains=5)
    reuters_count = sum(1 for c in trimmed if "reuters.com" in c.source_url)
    assert reuters_count / len(trimmed) <= 0.40
    assert any("distinct source domains" in w for w in warnings)
