from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.schemas.brief import (
    Brief,
    BriefSection,
    Claim,
    FactCheckSummary,
    KeyFigure,
    SourceEntry,
)


def _sample_sources() -> list[SourceEntry]:
    return [
        SourceEntry(
            id=1,
            title="IEA Outlook",
            publisher="IEA",
            url="https://www.iea.org/test",
            published_date="2026-04-01",
            accessed_at="2026-12-06T00:00:00Z",
            tier=1,
            domain="iea.org",
            recency_status="current",
        )
    ]


def test_brief_rejects_uncited_number_in_executive_summary() -> None:
    with pytest.raises(ValidationError, match="Uncited number"):
        Brief(
            title="Test Brief",
            topic="EV Charging",
            generated_at="2026-12-06T00:00:00Z",
            executive_summary="The market reached $45.2 billion in 2025 without a citation.",
            key_figures=[],
            sections=[],
            sources=_sample_sources(),
            fact_check_summary=FactCheckSummary(),
        )


def test_brief_rejects_uncited_number_in_section() -> None:
    with pytest.raises(ValidationError, match="Uncited number"):
        Brief(
            title="Test Brief",
            topic="EV Charging",
            generated_at="2026-12-06T00:00:00Z",
            executive_summary="Global public chargers reached 5.4 million in 2025 [1].",
            sections=[
                BriefSection(
                    heading="Growth",
                    text="Fast chargers grew 42% year-over-year.",
                    citation_ids=[1],
                )
            ],
            sources=_sample_sources(),
            fact_check_summary=FactCheckSummary(),
        )


def test_brief_rejects_trailing_uncited_number_after_citation() -> None:
    with pytest.raises(ValidationError, match="Uncited trailing number"):
        Brief(
            title="Test Brief",
            topic="EV Charging",
            generated_at="2026-12-06T00:00:00Z",
            executive_summary="Chargers reached 5.4 million in 2025 [1], and rose 99% later.",
            sources=_sample_sources(),
            fact_check_summary=FactCheckSummary(),
        )


def test_brief_rejects_unbacked_number_with_verified_claims_context() -> None:
    verified_claim = Claim(
        claim_id="clm_1",
        statement="Global public chargers reached 5.4 million in 2025.",
        value="5.4",
        unit="million",
        year_or_period="2025",
        source_url="https://www.iea.org/test",
        source_title="IEA Outlook",
        publisher="IEA",
        supporting_quote="reached 5.4 million in 2025",
        verification_status="verified",
    )
    payload = {
        "title": "Test Brief",
        "topic": "EV Charging",
        "generated_at": "2026-12-06T00:00:00Z",
        "executive_summary": "Global public chargers reached 9.9 million in 2025 [1].",
        "key_figures": [
            KeyFigure(
                label="Chargers",
                value="5.4",
                unit="million",
                period="2025",
                citation_ids=[1],
            ).model_dump()
        ],
        "sections": [],
        "sources": [s.model_dump() for s in _sample_sources()],
        "fact_check_summary": FactCheckSummary().model_dump(),
    }
    with pytest.raises(ValidationError, match="not backed by any verified claim"):
        Brief.model_validate(payload, context={"verified_claims": [verified_claim]})


def test_brief_accepts_fully_cited_summary_and_sections() -> None:
    brief = Brief(
        title="Test Brief",
        topic="EV Charging",
        generated_at="2026-12-06T00:00:00Z",
        executive_summary="Global public chargers reached 5.4 million units in 2025 [1].",
        key_figures=[
            KeyFigure(
                label="Public Chargers",
                value="5.4",
                unit="million units",
                period="2025",
                citation_ids=[1],
            )
        ],
        sections=[
            BriefSection(
                heading="Deployment",
                text="Public installations reached 5.4 million units in 2025 [1].",
                citation_ids=[1],
            )
        ],
        sources=_sample_sources(),
        fact_check_summary=FactCheckSummary(claims_extracted=1, verified=1),
    )
    assert brief.sources[0].id == 1
