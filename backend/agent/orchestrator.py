from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from backend.app.config import get_settings
from backend.app.database import Database
from backend.schemas.brief import (
    Brief,
    BriefSection,
    Claim,
    ConflictEntry,
    ErrorResponse,
    EvidencePage,
    FactCheckSummary,
    KeyFigure,
    SourceEntry,
    TraceEvent,
)
from backend.tools.extraction import extract_claims_from_page
from backend.tools.fetch import fetch_page
from backend.tools.search import search_with_resilience
from backend.tools.source_discipline import enforce_domain_diversity, extract_domain
from backend.tools.verify import cross_check_claims, verify_claim_deterministic

logger = logging.getLogger(__name__)

VAGUE_TOPICS = {
    "market",
    "markets",
    "research",
    "brief",
    "business",
    "industry",
    "data",
    "trends",
    "help",
    "test",
    "hello",
    "hi",
    "ai",
    "tech",
    "energy",
    "finance",
    "something",
    "anything",
}


class DraftKeyFigure(BaseModel):
    label: str
    claim_id: str


class DraftSection(BaseModel):
    heading: str
    text: str
    claim_ids: list[str] = Field(default_factory=list)


class DraftBriefPayload(BaseModel):
    title: str
    executive_summary: str
    key_figures: list[DraftKeyFigure] = Field(default_factory=list)
    sections: list[DraftSection] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def validate_topic(topic: str) -> str | None:
    """Return a clarification message if the topic is empty or too vague; otherwise None."""
    cleaned = re.sub(r"\s+", " ", (topic or "").strip())
    if not cleaned or len(cleaned) < 4:
        return (
            "Your topic is too short. Please specify a clear market or industry "
            "(e.g. 'Global Electric Vehicle Charging Infrastructure Market')."
        )
    alpha_tokens = re.findall(r"[A-Za-z]+", cleaned.lower())
    if not alpha_tokens:
        return "Please enter a descriptive market topic containing words, not only numbers or symbols."
    if len(alpha_tokens) == 1 and alpha_tokens[0] in VAGUE_TOPICS:
        return (
            f"The topic '{cleaned}' is too broad for a one-page market brief. "
            "Please add sector, product, or geographic scope (e.g. 'Enterprise Generative AI Software Market')."
        )
    return None


def plan_research(topic: str, region: str | None = None, time_range: str | None = None) -> list[str]:
    """Generate 4-6 structured research sub-questions covering all brief dimensions."""
    scope_parts = [topic.strip()]
    if region:
        scope_parts.append(f"in {region.strip()}")
    if time_range:
        scope_parts.append(f"({time_range.strip()})")
    scoped = " ".join(scope_parts)

    return [
        f"{scoped} market size revenue 2025 2026 official statistics",
        f"{scoped} CAGR growth rate forecast 2030 McKinsey Gartner",
        f"{scoped} key players market share leading companies filings",
        f"{scoped} market segments regional breakdown adoption trends",
        f"{scoped} regulatory risks supply chain bottlenecks headwinds",
    ]


def _build_sources_from_claims(
    claims: list[Claim],
    pages_by_id: dict[str, EvidencePage],
) -> tuple[list[SourceEntry], dict[str, int]]:
    """Build deduplicated SourceEntry list strictly from actually fetched EvidencePages."""
    sources: list[SourceEntry] = []
    url_to_id: dict[str, int] = {}
    for claim in claims:
        if claim.source_url in url_to_id:
            continue
        page = pages_by_id.get(claim.page_id)
        if page is None or page.status != "fetched":
            continue
        cid = len(sources) + 1
        url_to_id[claim.source_url] = cid
        sources.append(
            SourceEntry(
                id=cid,
                title=page.title,
                publisher=page.publisher,
                url=page.url,
                published_date=page.published_date,
                accessed_at=page.fetched_at,
                tier=page.tier,
                domain=page.domain,
                recency_status=page.recency_status,
            )
        )
    return sources, url_to_id


def _deterministic_compose_brief(
    topic: str,
    verified_claims: list[Claim],
    all_claims: list[Claim],
    conflicts: list[ConflictEntry],
    pages_by_id: dict[str, EvidencePage],
    extra_limitations: list[str] | None = None,
    region: str | None = None,
) -> Brief:
    """
    Compose a strictly verified one-page Brief deterministically from verified claims.
    Used in Demo mode and as a guaranteed-valid fallback if LLM composition fails after retries.
    """
    sources, url_to_id = _build_sources_from_claims(verified_claims, pages_by_id)
    now_iso = datetime.now(timezone.utc).isoformat()

    # Build key figures (up to 6 distinct verified claims)
    key_figures: list[KeyFigure] = []
    used_claim_ids: set[str] = set()
    for c in verified_claims:
        if c.claim_id in used_claim_ids:
            continue
        cid = url_to_id.get(c.source_url)
        if cid is None:
            continue
        label_words = c.statement.split()[:7]
        label = " ".join(label_words).rstrip(".,;:")
        if len(c.statement.split()) > 7:
            label = f"{c.publisher}: {c.year_or_period} Metric"
            # Better concise label from statement keywords
            low = c.statement.lower()
            is_pct = "%" in c.unit
            if is_pct and "cagr" in low:
                label = f"Projected CAGR ({c.publisher})"
            elif not is_pct and ("reach" in low or "forecast" in low) and ("2030" in c.year_or_period or "2029" in c.year_or_period):
                label = f"Forecast Market Size ({c.publisher})"
            elif not is_pct and ("billion" in c.unit.lower() or "$" in c.value) and "2025" in c.year_or_period:
                label = f"Market Revenue ({c.year_or_period})"
            elif "charging points" in low or "charging ports" in low:
                label = f"Charging Infrastructure ({c.year_or_period})"
            elif "capacity" in low or "additions" in low:
                label = f"Installed Capacity ({c.year_or_period})"
            elif "cost" in low or "price" in low or "funding" in low or "expenditures" in low:
                label = f"Cost / Capital Benchmark ({c.year_or_period})"
            elif "deployed" in low or "adopted" in low or "accounted" in low or "captured" in low:
                label = f"Share / Adoption ({c.year_or_period})"
            elif "mergers" in low or "failed" in low or "regulators" in low:
                label = f"Industry Risk / Activity ({c.year_or_period})"

        key_figures.append(
            KeyFigure(
                label=label,
                value=c.value,
                unit=c.unit,
                period=c.year_or_period,
                citation_ids=[cid],
                claim_ids=[c.claim_id],
            )
        )
        used_claim_ids.add(c.claim_id)
        if len(key_figures) >= 6:
            break

    # Build executive summary (2-3 sentences, every number cited with [n])
    summary_sentences: list[str] = []
    seen_summary_stmts: set[str] = set()
    for c in verified_claims:
        stmt = c.statement.rstrip(". ")
        if stmt in seen_summary_stmts:
            continue
        cid = url_to_id.get(c.source_url)
        if cid is None:
            continue
        seen_summary_stmts.add(stmt)
        summary_sentences.append(f"{stmt} [{cid}].")
        if len(summary_sentences) >= 2:
            break
    if conflicts:
        c0 = conflicts[0]
        cites_str = "".join(f"[{cid}]" for cid in c0.citation_ids)
        summary_sentences.append(
            f"Independent estimates show a notable divergence on {c0.metric.lower()}, "
            f"which is retained below with full source attribution {cites_str}."
        )
    elif len(verified_claims) < 5:
        summary_sentences.append(
            "Available verified evidence was limited, so unverified figures were omitted under strict source discipline."
        )
    if not summary_sentences:
        summary_sentences.append(
            f"Verified quantitative evidence for {topic} was insufficient to report reliable market figures."
        )

    # Group verified claims into 3 concise analyst sections
    size_claims: list[Claim] = []
    segment_claims: list[Claim] = []
    risk_claims: list[Claim] = []

    for c in verified_claims:
        low = c.statement.lower()
        if any(k in low for k in ("risk", "bottleneck", "headwind", "vandalism", "delay", "congestion", "barrier", "mergers", "failed", "consolidation")):
            risk_claims.append(c)
        elif any(k in low for k in ("captured", "accounted", "segment", "leading", "deployed", "netherlands", "texas", "china", "europe", "lfp", "copilots", "utilization", "adopted")):
            segment_claims.append(c)
        else:
            size_claims.append(c)

    def _build_section(heading: str, bucket: list[Claim]) -> BriefSection | None:
        if not bucket:
            return None
        sentences: list[str] = []
        seen_stmts: set[str] = set()
        cite_ids: list[int] = []
        claim_ids: list[str] = []
        for c in bucket:
            stmt = c.statement.rstrip(". ")
            if stmt in seen_stmts:
                continue
            cid = url_to_id.get(c.source_url)
            if cid is None:
                continue
            seen_stmts.add(stmt)
            sentences.append(f"{stmt} [{cid}].")
            if cid not in cite_ids:
                cite_ids.append(cid)
            claim_ids.append(c.claim_id)
            if len(sentences) >= 4:
                break
        if not sentences:
            return None
        return BriefSection(
            heading=heading,
            text=" ".join(sentences),
            citation_ids=cite_ids,
            claim_ids=claim_ids,
        )

    sections: list[BriefSection] = []
    for heading, bucket in (
        ("Market Scale & Growth Trajectory", size_claims),
        ("Key Segments, Players & Regional Footprint", segment_claims),
        ("Operational Risks & Structural Headwinds", risk_claims),
    ):
        sec = _build_section(heading, bucket)
        if sec is not None:
            sections.append(sec)

    if not sections and verified_claims:
        sec = _build_section("Verified Market Findings", verified_claims)
        if sec:
            sections.append(sec)

    # Fact-check summary
    verified_count = sum(1 for c in all_claims if c.verification_status == "verified")
    unverified_count = sum(
        1 for c in all_claims if c.verification_status in ("unverified", "mismatch")
    )
    dropped_count = sum(
        1
        for p in pages_by_id.values()
        if p.status != "fetched" or p.tier == 3 or p.is_duplicate
    )

    limitations = list(extra_limitations or [])
    if len(verified_claims) < 5:
        limitations.append(
            f"Only {len(verified_claims)} verified quantitative claims passed deterministic checking; "
            "unverified or unsourced statistics were omitted."
        )
    stale_sources = [s for s in sources if s.recency_status == "stale_flagged"]
    if stale_sources:
        limitations.append(
            f"{len(stale_sources)} cited source(s) are older than 24 months and are flagged as aging context."
        )
    rejected_old = [p for p in pages_by_id.values() if p.recency_status == "rejected_old"]
    if rejected_old:
        limitations.append(
            f"{len(rejected_old)} source(s) older than 5 years were excluded per recency policy."
        )
    tier3_pages = [p for p in pages_by_id.values() if p.tier == 3 and p.status == "fetched"]
    if tier3_pages:
        limitations.append(
            f"{len(tier3_pages)} Tier 3 blog/community source(s) were barred from supplying quantitative figures."
        )
    skipped_pages = [p for p in pages_by_id.values() if p.status in ("skipped", "failed") and not p.is_duplicate and p.recency_status != "rejected_old"]
    if skipped_pages:
        limitations.append(
            f"{len(skipped_pages)} unreachable, paywalled, or dead link(s) were skipped and omitted from citations."
        )

    scope_suffix = (
        f" ({region.strip()})"
        if region and region.strip().lower() not in ("global", "worldwide")
        and region.strip().lower() not in topic.lower()
        else ""
    )

    return Brief(
        title=f"{topic}{scope_suffix}: Verified Market Brief",
        topic=topic,
        generated_at=now_iso,
        executive_summary=" ".join(summary_sentences),
        key_figures=key_figures,
        sections=sections,
        conflicts=conflicts,
        sources=sources,
        fact_check_summary=FactCheckSummary(
            claims_extracted=len(all_claims),
            verified=verified_count,
            unverified=unverified_count,
            dropped=dropped_count,
            conflicts=len(conflicts),
        ),
        limitations=limitations,
    )


async def compose_brief_from_claims(
    topic: str,
    all_claims: list[Claim],
    pages_by_id: dict[str, EvidencePage],
    gemini_client: Any = None,
    model_name: str = "gemini-3.5-flash-lite",
    demo_mode: bool = False,
    max_retries: int = 3,
    on_retry: Callable[[str], None] | None = None,
    region: str | None = None,
) -> Brief:
    """
    Compose the final Brief strictly from verified claims.
    Enforces domain diversity, conflict surfacing, Pydantic citation validation,
    and max 3 LLM regeneration retries if any uncited number slips through.
    """
    verified_claims = [c for c in all_claims if c.verification_status == "verified"]
    diverse_claims, diversity_warnings = enforce_domain_diversity(verified_claims)

    sources, url_to_id = _build_sources_from_claims(diverse_claims, pages_by_id)
    diverse_claims, conflicts = cross_check_claims(
        diverse_claims, url_to_citation_id=url_to_id
    )

    # Persist conflict_group_id updates back to any original claim objects
    conflict_map = {c.claim_id: c.conflict_group_id for c in diverse_claims}
    for c in all_claims:
        if c.claim_id in conflict_map:
            c.conflict_group_id = conflict_map[c.claim_id]

    if demo_mode or gemini_client is None or not diverse_claims:
        brief = _deterministic_compose_brief(
            topic=topic,
            verified_claims=diverse_claims,
            all_claims=all_claims,
            conflicts=conflicts,
            pages_by_id=pages_by_id,
            extra_limitations=diversity_warnings,
            region=region,
        )
        return Brief.model_validate(
            brief.model_dump(), context={"verified_claims": diverse_claims}
        )

    from google.genai import types

    claims_payload = [
        {
            "claim_id": c.claim_id,
            "citation_id": url_to_id[c.source_url],
            "publisher": c.publisher,
            "value": c.value,
            "unit": c.unit,
            "year_or_period": c.year_or_period,
            "statement": c.statement,
        }
        for c in diverse_claims
        if c.source_url in url_to_id
    ]

    last_error = ""
    for attempt in range(1, max_retries + 1):
        feedback = (
            f"\nPREVIOUS ATTEMPT FAILED VALIDATION WITH ERROR:\n{last_error}\n"
            "Fix this error strictly: do NOT include any number unless it comes from a claim_id above and has a [citation_id] marker in the same sentence.\n"
            if last_error
            else ""
        )
        scope_instruction = (
            f"Geographic Scope: Focus specifically on {region.strip()} country-level data. "
            "If some verified figures are only available globally, state that clearly.\n"
            if region and region.strip().lower() not in ("global", "worldwide")
            else "Geographic Scope: Global market coverage.\n"
        )
        prompt = (
            f"You are a senior market analyst composing a concise ONE-PAGE brief on: {topic}.\n"
            f"{scope_instruction}"
            "STRICT EVIDENCE RULES:\n"
            "1. Use ONLY the verified claims listed below. NEVER introduce any number, year, percentage, "
            "or dollar amount that is not present in those verified claims.\n"
            "2. Every sentence in executive_summary and sections that contains ANY number MUST include "
            "the corresponding [citation_id] marker (e.g. [1]) at the end of the clause/sentence, and "
            "include the used claim_ids in section.claim_ids.\n"
            "3. executive_summary must be 2-3 crisp sentences.\n"
            "4. Produce 3 short sections: Market Size & Growth, Segments & Key Players, Risks & Headwinds.\n"
            "5. Avoid unverified numeric ordinals like 'top 3' or '5 key trends'; write 'leading players' or 'key trends'.\n"
            f"{feedback}\n"
            f"Verified Claims JSON:\n{json.dumps(claims_payload, indent=2)}\n"
            f"Detected Conflicts JSON:\n{json.dumps([c.model_dump() for c in conflicts], indent=2)}"
        )
        try:
            resp = gemini_client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=DraftBriefPayload,
                    temperature=0.1,
                ),
            )
            draft = DraftBriefPayload.model_validate_json(resp.text or "{}")
            claims_by_id = {c.claim_id: c for c in diverse_claims}

            key_figures: list[KeyFigure] = []
            for dkf in draft.key_figures[:6]:
                c = claims_by_id.get(dkf.claim_id)
                if not c or c.source_url not in url_to_id:
                    continue
                key_figures.append(
                    KeyFigure(
                        label=dkf.label,
                        value=c.value,
                        unit=c.unit,
                        period=c.year_or_period,
                        citation_ids=[url_to_id[c.source_url]],
                        claim_ids=[c.claim_id],
                    )
                )

            sections: list[BriefSection] = []
            for ds in draft.sections:
                cites = sorted(
                    {
                        int(m)
                        for m in re.findall(r"\[(\d+)\]", ds.text)
                    }
                )
                sections.append(
                    BriefSection(
                        heading=ds.heading,
                        text=ds.text,
                        citation_ids=cites,
                        claim_ids=[cid for cid in ds.claim_ids if cid in claims_by_id],
                    )
                )

            base_det = _deterministic_compose_brief(
                topic=topic,
                verified_claims=diverse_claims,
                all_claims=all_claims,
                conflicts=conflicts,
                pages_by_id=pages_by_id,
                extra_limitations=diversity_warnings,
                region=region,
            )

            candidate = Brief(
                title=draft.title or base_det.title,
                topic=topic,
                generated_at=datetime.now(timezone.utc).isoformat(),
                executive_summary=draft.executive_summary,
                key_figures=key_figures or base_det.key_figures,
                sections=sections or base_det.sections,
                conflicts=conflicts,
                sources=sources,
                fact_check_summary=base_det.fact_check_summary,
                limitations=list(dict.fromkeys(base_det.limitations + draft.limitations)),
            )
            return Brief.model_validate(
                candidate.model_dump(), context={"verified_claims": diverse_claims}
            )
        except (ValidationError, ValueError, Exception) as exc:
            last_error = str(exc)
            logger.warning("compose_brief attempt %d failed validation: %s", attempt, last_error)
            if on_retry:
                on_retry(f"Compose retry {attempt}/{max_retries}: {last_error[:180]}")

    # Guaranteed valid deterministic fallback after max retries
    fallback = _deterministic_compose_brief(
        topic=topic,
        verified_claims=diverse_claims,
        all_claims=all_claims,
        conflicts=conflicts,
        pages_by_id=pages_by_id,
        extra_limitations=diversity_warnings,
        region=region,
    )
    return Brief.model_validate(
        fallback.model_dump(), context={"verified_claims": diverse_claims}
    )


class ResearchAgentOrchestrator:
    """
    Executes the 7-step tool-calling research workflow (max 10 iterations)
    with live SSE trace callbacks, Gemini native function calling, and Demo mode.
    """

    def __init__(self, db: Database) -> None:
        self.db = db
        self.settings = get_settings()
        self._demo_fetch_runs: set[str] = set()
        self._run_search_cache: dict[str, dict[str, Any]] = {}

    def _emit_trace(
        self,
        run_id: str,
        step: str,
        tool_name: str,
        status: str,
        message: str,
        duration_ms: int | None = None,
        details: dict[str, Any] | None = None,
        on_event: Callable[[TraceEvent], None] | None = None,
    ) -> TraceEvent:
        evt = TraceEvent(
            event_id=f"evt_{uuid.uuid4().hex[:10]}",
            run_id=run_id,
            step=step,
            tool_name=tool_name,
            status=status,  # type: ignore[arg-type]
            message=message,
            duration_ms=duration_ms,
            details=details or {},
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        self.db.add_trace_event(evt)
        if on_event:
            on_event(evt)
        return evt

    def _get_gemini_client(self) -> Any:
        if (
            not self.settings.gemini_api_key
            or self.settings.gemini_api_key == "your_gemini_api_key_here"
        ):
            return None
        from google import genai

        return genai.Client(api_key=self.settings.gemini_api_key)

    async def run(
        self,
        run_id: str,
        topic: str,
        region: str | None = None,
        time_range: str | None = None,
        max_sources: int = 8,
        force_demo: bool | None = None,
        on_event: Callable[[TraceEvent], None] | None = None,
    ) -> Brief | None:
        use_demo = (
            force_demo
            if force_demo is not None
            else self.settings.effective_demo_mode
        )
        allow_historical = bool(
            time_range and any(k in time_range.lower() for k in ("historical", "archive", "all time", "10 year"))
        )

        # 1. Validate topic
        clarification = validate_topic(topic)
        if clarification:
            err = ErrorResponse(
                code="TOPIC_TOO_VAGUE",
                message=clarification,
                details={"topic": topic},
            )
            self._emit_trace(
                run_id,
                step="plan_research",
                tool_name="plan_research",
                status="warning",
                message=clarification,
                on_event=on_event,
            )
            self.db.update_run_result(
                run_id=run_id,
                status="clarification_needed",
                completed_at=datetime.now(timezone.utc).isoformat(),
                error=err,
            )
            return None

        gemini_client = None if use_demo else self._get_gemini_client()
        if not use_demo and gemini_client is None:
            use_demo = True
            self._emit_trace(
                run_id,
                step="init",
                tool_name="orchestrator",
                status="warning",
                message="GEMINI_API_KEY not configured; switching to Demo mode.",
                on_event=on_event,
            )

        try:
            if not use_demo and gemini_client is not None:
                brief = await self._run_gemini_tool_loop(
                    run_id=run_id,
                    topic=topic,
                    region=region,
                    time_range=time_range,
                    max_sources=max_sources,
                    allow_historical=allow_historical,
                    gemini_client=gemini_client,
                    on_event=on_event,
                )
            else:
                brief = await self._run_pipeline_sequence(
                    run_id=run_id,
                    topic=topic,
                    region=region,
                    time_range=time_range,
                    max_sources=max_sources,
                    allow_historical=allow_historical,
                    demo_mode=True,
                    gemini_client=None,
                    on_event=on_event,
                )

            self.db.update_run_result(
                run_id=run_id,
                status="completed",
                completed_at=datetime.now(timezone.utc).isoformat(),
                brief=brief,
            )
            self._emit_trace(
                run_id,
                step="completed",
                tool_name="orchestrator",
                status="completed",
                message=(
                    f"Brief completed: {brief.fact_check_summary.verified}/"
                    f"{brief.fact_check_summary.claims_extracted} claims verified across "
                    f"{len(brief.sources)} sources."
                ),
                on_event=on_event,
            )
            return brief
        except Exception as exc:
            logger.exception("Run %s failed unexpectedly", run_id)
            err = ErrorResponse(
                code="RUN_FAILED",
                message="Research generation encountered an unexpected error.",
                details={"reason": str(exc)},
            )
            self._emit_trace(
                run_id,
                step="error",
                tool_name="orchestrator",
                status="error",
                message=str(exc),
                on_event=on_event,
            )
            self.db.update_run_result(
                run_id=run_id,
                status="failed",
                completed_at=datetime.now(timezone.utc).isoformat(),
                error=err,
            )
            return None

    async def _run_gemini_tool_loop(
        self,
        run_id: str,
        topic: str,
        region: str | None,
        time_range: str | None,
        max_sources: int,
        allow_historical: bool,
        gemini_client: Any,
        on_event: Callable[[TraceEvent], None] | None,
    ) -> Brief:
        """
        Native Gemini function-calling agent loop (max 10 iterations).
        Handles unknown tools / invalid arguments by returning error JSON back to Gemini (max 3 retries).
        """
        from google.genai import types

        tool_declarations = types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="plan_research",
                    description="Break a market topic into 4-6 structured research sub-questions.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "topic": types.Schema(type=types.Type.STRING),
                        },
                        required=["topic"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="web_search",
                    description="Search the web for a query and return top results with title, url, snippet, published_date, domain.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "query": types.Schema(type=types.Type.STRING),
                        },
                        required=["query"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="fetch_page",
                    description="Fetch and clean a URL into the SQLite evidence store, applying source tiering, recency, and deduplication.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "url": types.Schema(type=types.Type.STRING),
                            "hint_title": types.Schema(type=types.Type.STRING),
                            "hint_published_date": types.Schema(type=types.Type.STRING),
                        },
                        required=["url"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="extract_claims",
                    description="Extract structured quantitative claims with verbatim <=40-word quotes from a fetched page_id.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "page_id": types.Schema(type=types.Type.STRING),
                        },
                        required=["page_id"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="verify_claim",
                    description="Deterministically verify a claim_id against its stored evidence page text.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "claim_id": types.Schema(type=types.Type.STRING),
                        },
                        required=["claim_id"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="cross_check",
                    description="Group verified claims on the same metric and flag >10% conflicts.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={},
                    ),
                ),
                types.FunctionDeclaration(
                    name="compose_brief",
                    description="Compose and validate the final one-page Brief strictly from verified claims.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={},
                    ),
                ),
            ]
        )

        system_instruction = (
            "You are a rigorous market research analyst agent. Follow this exact workflow within 10 iterations:\n"
            "1. Call plan_research(topic).\n"
            "2. Call web_search for 2-3 diverse queries covering market size, CAGR, players, and risks.\n"
            "3. Call fetch_page in parallel on 8-10 credible distinct domains from your search results.\n"
            "4. Call extract_claims in parallel on EVERY fetched page_id (status='fetched').\n"
            "5. Call verify_claim in parallel for EVERY extracted claim_id.\n"
            "6. Call cross_check to detect >10% source conflicts.\n"
            "7. Call compose_brief ONLY AFTER extract_claims, verify_claim, and cross_check have completed."
        )

        contents: list[Any] = [
            f"Generate a verified one-page market research brief for topic: '{topic}'"
            + (f", region: '{region}'" if region else "")
            + (f", time_range: '{time_range}'" if time_range else "")
            + f". Target up to {max_sources} distinct sources."
        ]

        final_brief: Brief | None = None
        bad_tool_errors = 0

        for iteration in range(1, self.settings.max_agent_iterations + 1):
            try:
                response = gemini_client.models.generate_content(
                    model=self.settings.gemini_model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        tools=[tool_declarations],
                        temperature=0.1,
                    ),
                )
            except Exception as exc:
                self._emit_trace(
                    run_id,
                    step="agent_llm",
                    tool_name="gemini",
                    status="warning",
                    message=f"Gemini API call failed at iteration {iteration} ({exc}); completing via structured fallback pipeline.",
                    on_event=on_event,
                )
                break

            candidate = response.candidates[0] if response.candidates else None
            parts = candidate.content.parts if candidate and candidate.content else []
            fn_calls = [p.function_call for p in parts if getattr(p, "function_call", None)]

            if not fn_calls:
                break

            contents.append(candidate.content)
            fn_responses: list[Any] = []

            for fc in fn_calls:
                name = fc.name
                args = dict(fc.args or {})
                t0 = time.perf_counter()
                try:
                    result_payload = await self._dispatch_tool(
                        name=name,
                        args=args,
                        run_id=run_id,
                        topic=topic,
                        region=region,
                        time_range=time_range,
                        allow_historical=allow_historical,
                        gemini_client=gemini_client,
                        on_event=on_event,
                    )
                    if name == "compose_brief" and isinstance(result_payload, Brief):
                        final_brief = result_payload
                        result_payload = {"status": "composed", "title": final_brief.title}
                except Exception as exc:
                    bad_tool_errors += 1
                    err_msg = f"Tool '{name}' error: {exc}"
                    self._emit_trace(
                        run_id,
                        step=name,
                        tool_name=name,
                        status="warning",
                        message=err_msg,
                        duration_ms=int((time.perf_counter() - t0) * 1000),
                        on_event=on_event,
                    )
                    result_payload = {"error": err_msg}
                    if bad_tool_errors > 3:
                        break

                fn_responses.append(
                    types.Part.from_function_response(
                        name=name,
                        response={"result": result_payload},
                    )
                )

            contents.append(types.Content(role="user", parts=fn_responses))
            if final_brief is not None or bad_tool_errors > 3:
                break

        if final_brief is not None:
            return final_brief

        # If loop ended before compose_brief, finish remaining verification & compose deterministically
        all_claims = self.db.list_claims(run_id)
        if not all_claims:
            return await self._run_pipeline_sequence(
                run_id=run_id,
                topic=topic,
                region=region,
                time_range=time_range,
                max_sources=max_sources,
                allow_historical=allow_historical,
                demo_mode=False,
                gemini_client=gemini_client,
                on_event=on_event,
            )

        for c in all_claims:
            if c.verification_status == "pending":
                verify_claim_deterministic(c.claim_id, self.db)
        pages_by_id = {p.page_id: p for p in self.db.list_pages(run_id)}
        return await compose_brief_from_claims(
            topic=topic,
            all_claims=self.db.list_claims(run_id),
            pages_by_id=pages_by_id,
            gemini_client=gemini_client,
            model_name=self.settings.gemini_model,
            demo_mode=False,
            region=region,
        )

    async def _dispatch_tool(
        self,
        name: str,
        args: dict[str, Any],
        run_id: str,
        topic: str,
        region: str | None,
        time_range: str | None,
        allow_historical: bool,
        gemini_client: Any,
        on_event: Callable[[TraceEvent], None] | None,
    ) -> Any:
        t0 = time.perf_counter()
        if name == "plan_research":
            qs = plan_research(args.get("topic", topic), region, time_range)
            self._emit_trace(
                run_id,
                step="plan_research",
                tool_name="plan_research",
                status="completed",
                message=f"Planned {len(qs)} research sub-questions.",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"questions": qs},
                on_event=on_event,
            )
            return {"questions": qs}

        if name == "web_search":
            query = args.get("query")
            if not query or not isinstance(query, str):
                raise ValueError("Missing required string argument 'query'")
            results, provider_used, warnings = await search_with_resilience(
                query=query, topic=topic, max_results=8, demo_mode=False
            )
            if provider_used == "demo":
                self._demo_fetch_runs.add(run_id)
            cache = self._run_search_cache.setdefault(run_id, {})
            for r in results:
                cache[r.url] = r
            self._emit_trace(
                run_id,
                step="web_search",
                tool_name=f"web_search ({provider_used})",
                status="warning" if warnings else "completed",
                message=f"Search '{query[:60]}' returned {len(results)} results.",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"warnings": warnings, "count": len(results)},
                on_event=on_event,
            )
            return {
                "results": [r.model_dump(exclude={"raw_content"}) for r in results],
                "warnings": warnings,
            }

        if name == "fetch_page":
            url = args.get("url")
            if not url or not isinstance(url, str):
                raise ValueError("Missing required string argument 'url'")
            cached_sr = self._run_search_cache.get(run_id, {}).get(url)
            page = await fetch_page(
                url=url,
                run_id=run_id,
                db=self.db,
                topic=topic,
                hint_title=args.get("hint_title") or (cached_sr.title if cached_sr else ""),
                hint_published_date=args.get("hint_published_date")
                or (cached_sr.published_date if cached_sr else None),
                demo_mode=(run_id in self._demo_fetch_runs),
                allow_historical=allow_historical,
                fallback_raw_content=(cached_sr.raw_content if cached_sr else None),
            )
            self._emit_trace(
                run_id,
                step="fetch_page",
                tool_name="fetch_page",
                status="completed" if page.status == "fetched" else "skipped",
                message=(
                    f"Fetched {page.domain} (Tier {page.tier}, {page.recency_status})"
                    if page.status == "fetched"
                    else f"Skipped {page.domain}: {page.error_reason}"
                ),
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"page_id": page.page_id, "url": page.url, "tier": page.tier, "status": page.status},
                on_event=on_event,
            )
            return {
                "page_id": page.page_id,
                "status": page.status,
                "tier": page.tier,
                "recency_status": page.recency_status,
                "error_reason": page.error_reason,
            }

        if name == "extract_claims":
            page_id = args.get("page_id")
            if not page_id:
                raise ValueError("Missing required argument 'page_id'")
            claims = await extract_claims_from_page(
                page_id=page_id,
                db=self.db,
                gemini_client=gemini_client,
                model_name=self.settings.gemini_model,
                demo_mode=False,
            )
            self._emit_trace(
                run_id,
                step="extract_claims",
                tool_name="extract_claims",
                status="completed",
                message=f"Extracted {len(claims)} candidate claims from {page_id}.",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"page_id": page_id, "claim_ids": [c.claim_id for c in claims]},
                on_event=on_event,
            )
            return {"claims": [c.model_dump() for c in claims]}

        if name == "verify_claim":
            claim_id = args.get("claim_id")
            if not claim_id:
                raise ValueError("Missing required argument 'claim_id'")
            verified = verify_claim_deterministic(claim_id, self.db)
            self._emit_trace(
                run_id,
                step="verify_claim",
                tool_name="verify_claim",
                status="completed" if verified.verification_status == "verified" else "warning",
                message=f"Claim {claim_id}: {verified.verification_status} — {verified.verification_details}",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"claim_id": claim_id, "status": verified.verification_status},
                on_event=on_event,
            )
            return verified.model_dump()

        if name == "cross_check":
            all_claims = self.db.list_claims(run_id)
            updated, conflicts = cross_check_claims(all_claims)
            for c in updated:
                self.db.save_claim(c)
            self._emit_trace(
                run_id,
                step="cross_check",
                tool_name="cross_check",
                status="warning" if conflicts else "completed",
                message=f"Cross-check found {len(conflicts)} metric conflict(s) (>10% divergence).",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"conflicts": [c.model_dump() for c in conflicts]},
                on_event=on_event,
            )
            return {"conflicts": [c.model_dump() for c in conflicts]}

        if name == "compose_brief":
            # Ensure all fetched non-duplicate pages have had claims extracted & verified
            # before composing (guards against premature compose_brief calls by smaller models).
            pages = self.db.list_pages(run_id)
            # If fewer than 4 fetched Tier 1/2 pages exist and search cache has unfetched URLs, fetch more
            fetched_t12 = [p for p in pages if p.status == "fetched" and p.tier in (1, 2)]
            if len(fetched_t12) < 5:
                already_urls = {p.url for p in pages}
                for cand_url, cand_sr in list(self._run_search_cache.get(run_id, {}).items()):
                    if cand_url in already_urls:
                        continue
                    extra_page = await fetch_page(
                        url=cand_url,
                        run_id=run_id,
                        db=self.db,
                        topic=topic,
                        hint_title=cand_sr.title,
                        hint_published_date=cand_sr.published_date,
                        demo_mode=(run_id in self._demo_fetch_runs),
                        allow_historical=allow_historical,
                        fallback_raw_content=cand_sr.raw_content,
                    )
                    self._emit_trace(
                        run_id,
                        step="fetch_page",
                        tool_name="fetch_page",
                        status="completed" if extra_page.status == "fetched" else "skipped",
                        message=(
                            f"Fetched {extra_page.domain} (Tier {extra_page.tier}, {extra_page.recency_status})"
                            if extra_page.status == "fetched"
                            else f"Skipped {extra_page.domain}: {extra_page.error_reason}"
                        ),
                        on_event=on_event,
                    )
                    pages = self.db.list_pages(run_id)
                    if len([p for p in pages if p.status == "fetched" and p.tier in (1, 2)]) >= 6:
                        break

            existing_claims = self.db.list_claims(run_id)
            extracted_page_ids = {c.page_id for c in existing_claims}
            for pg in pages:
                if pg.status == "fetched" and not pg.is_duplicate and pg.page_id not in extracted_page_ids:
                    new_claims = await extract_claims_from_page(
                        page_id=pg.page_id,
                        db=self.db,
                        gemini_client=gemini_client,
                        model_name=self.settings.gemini_model,
                        demo_mode=False,
                    )
                    self._emit_trace(
                        run_id,
                        step="extract_claims",
                        tool_name="extract_claims",
                        status="completed",
                        message=f"Extracted {len(new_claims)} candidate claims from {pg.publisher} ({pg.domain}).",
                        on_event=on_event,
                    )

            for c in self.db.list_claims(run_id):
                if c.verification_status == "pending":
                    checked = verify_claim_deterministic(c.claim_id, self.db)
                    self._emit_trace(
                        run_id,
                        step="verify_claim",
                        tool_name="verify_claim",
                        status="completed" if checked.verification_status == "verified" else "warning",
                        message=f"Claim {checked.claim_id}: {checked.verification_status} — {checked.verification_details}",
                        on_event=on_event,
                    )

            updated_claims, conflicts = cross_check_claims(self.db.list_claims(run_id))
            for c in updated_claims:
                self.db.save_claim(c)
            if conflicts:
                self._emit_trace(
                    run_id,
                    step="cross_check",
                    tool_name="cross_check",
                    status="warning",
                    message=f"Cross-check found {len(conflicts)} metric conflict(s) (>10% variance).",
                    on_event=on_event,
                )

            pages_by_id = {p.page_id: p for p in self.db.list_pages(run_id)}
            all_claims = self.db.list_claims(run_id)
            brief = await compose_brief_from_claims(
                topic=topic,
                all_claims=all_claims,
                pages_by_id=pages_by_id,
                gemini_client=gemini_client,
                model_name=self.settings.gemini_model,
                demo_mode=False,
                region=region,
                on_retry=lambda msg: self._emit_trace(
                    run_id,
                    step="compose_brief",
                    tool_name="compose_brief",
                    status="warning",
                    message=msg,
                    on_event=on_event,
                ),
            )
            self._emit_trace(
                run_id,
                step="compose_brief",
                tool_name="compose_brief",
                status="completed",
                message=f"Composed validated one-page brief with {len(brief.sources)} sources.",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                on_event=on_event,
            )
            return brief

        raise ValueError(f"Unknown tool '{name}'. Available tools: plan_research, web_search, fetch_page, extract_claims, verify_claim, cross_check, compose_brief.")

    async def _run_pipeline_sequence(
        self,
        run_id: str,
        topic: str,
        region: str | None,
        time_range: str | None,
        max_sources: int,
        allow_historical: bool,
        demo_mode: bool,
        gemini_client: Any,
        on_event: Callable[[TraceEvent], None] | None,
    ) -> Brief:
        """Deterministic 7-step tool pipeline used in Demo mode and as live fallback."""
        # Step 1: plan_research
        t0 = time.perf_counter()
        questions = plan_research(topic, region, time_range)
        if demo_mode:
            await asyncio.sleep(0.08)
        self._emit_trace(
            run_id,
            step="plan_research",
            tool_name="plan_research",
            status="completed",
            message=f"Planned {len(questions)} sub-questions across market size, growth, players, segments, and risks.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
            details={"questions": questions},
            on_event=on_event,
        )

        # Step 2: web_search
        seen_urls: dict[str, Any] = {}
        use_demo_fetch = demo_mode
        for q in questions[:3]:
            t0 = time.perf_counter()
            results, provider_used, warnings = await search_with_resilience(
                query=q, topic=topic, max_results=12, demo_mode=demo_mode
            )
            if provider_used == "demo":
                use_demo_fetch = True
            for r in results:
                if r.url not in seen_urls:
                    seen_urls[r.url] = r
            self._emit_trace(
                run_id,
                step="web_search",
                tool_name=f"web_search ({provider_used})",
                status="warning" if warnings else "completed",
                message=f"Query '{q[:58]}...' returned {len(results)} candidates ({len(seen_urls)} unique URLs).",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"query": q, "domains": sorted({r.domain for r in results}), "warnings": warnings},
                on_event=on_event,
            )

        # Step 3: fetch_page (respecting max_sources for fetched pages while still logging skipped links)
        fetched_pages: list[EvidencePage] = []
        candidate_list = list(seen_urls.values())
        for sr in candidate_list:
            if len([p for p in fetched_pages if p.status == "fetched" and p.tier in (1, 2)]) >= max_sources + 2:
                break
            t0 = time.perf_counter()
            page = await fetch_page(
                url=sr.url,
                run_id=run_id,
                db=self.db,
                topic=topic,
                hint_title=sr.title,
                hint_published_date=sr.published_date,
                demo_mode=use_demo_fetch,
                allow_historical=allow_historical,
            )
            fetched_pages.append(page)
            status_label = "completed" if page.status == "fetched" else "skipped"
            msg = (
                f"Fetched {page.publisher} ({page.domain}) — Tier {page.tier}, recency={page.recency_status}"
                if page.status == "fetched"
                else f"Skipped {page.domain}: {page.error_reason}"
            )
            self._emit_trace(
                run_id,
                step="fetch_page",
                tool_name="fetch_page",
                status=status_label,
                message=msg,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={
                    "page_id": page.page_id,
                    "url": page.url,
                    "tier": page.tier,
                    "tier_reason": page.tier_reason,
                    "recency_status": page.recency_status,
                    "is_duplicate": page.is_duplicate,
                },
                on_event=on_event,
            )

        # Step 4: extract_claims
        all_claims: list[Claim] = []
        for page in fetched_pages:
            if page.status != "fetched" or page.is_duplicate:
                continue
            t0 = time.perf_counter()
            claims = await extract_claims_from_page(
                page_id=page.page_id,
                db=self.db,
                gemini_client=gemini_client,
                model_name=self.settings.gemini_model,
                demo_mode=demo_mode,
            )
            all_claims.extend(claims)
            self._emit_trace(
                run_id,
                step="extract_claims",
                tool_name="extract_claims",
                status="completed",
                message=f"Extracted {len(claims)} quantitative claim(s) from {page.publisher} ({page.domain}).",
                duration_ms=int((time.perf_counter() - t0) * 1000),
                details={"page_id": page.page_id, "claims_count": len(claims)},
                on_event=on_event,
            )

        # Step 5: verify_claim (deterministic!)
        t0 = time.perf_counter()
        verified_count = 0
        unverified_count = 0
        for c in all_claims:
            checked = verify_claim_deterministic(c.claim_id, self.db)
            if checked.verification_status == "verified":
                verified_count += 1
            else:
                unverified_count += 1
        self._emit_trace(
            run_id,
            step="verify_claim",
            tool_name="verify_claim",
            status="completed" if unverified_count == 0 else "warning",
            message=f"Deterministic check: {verified_count} verified, {unverified_count} rejected/unverified.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
            details={"verified": verified_count, "rejected": unverified_count},
            on_event=on_event,
        )

        # Step 6: cross_check
        t0 = time.perf_counter()
        refreshed_claims = self.db.list_claims(run_id)
        updated_claims, conflicts = cross_check_claims(refreshed_claims)
        for c in updated_claims:
            self.db.save_claim(c)
        self._emit_trace(
            run_id,
            step="cross_check",
            tool_name="cross_check",
            status="warning" if conflicts else "completed",
            message=f"Cross-checked claims across sources: {len(conflicts)} conflict(s) (>10% variance) surfaced.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
            details={"conflicts": [c.model_dump() for c in conflicts]},
            on_event=on_event,
        )

        # Step 7: compose_brief
        t0 = time.perf_counter()
        pages_by_id = {p.page_id: p for p in self.db.list_pages(run_id)}
        brief = await compose_brief_from_claims(
            topic=topic,
            all_claims=self.db.list_claims(run_id),
            pages_by_id=pages_by_id,
            gemini_client=gemini_client,
            model_name=self.settings.gemini_model,
            demo_mode=demo_mode,
            region=region,
        )
        self._emit_trace(
            run_id,
            step="compose_brief",
            tool_name="compose_brief",
            status="completed",
            message=f"Composed validated one-page brief citing {len(brief.sources)} distinct sources.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
            details={"sources": len(brief.sources), "key_figures": len(brief.key_figures)},
            on_event=on_event,
        )
        return brief


async def reverify_and_recompose(run_id: str, db: Database) -> Brief:
    """
    Re-run deterministic verification on all claims in the SQLite ledger for a run
    and re-compose the Brief. Used to prove tampering immediately removes invalidated figures.
    """
    run = db.get_run(run_id)
    if run is None:
        raise KeyError(f"Run '{run_id}' not found")

    for c in db.list_claims(run_id):
        verify_claim_deterministic(c.claim_id, db)

    pages_by_id = {p.page_id: p for p in db.list_pages(run_id)}
    all_claims = db.list_claims(run_id)
    brief = await compose_brief_from_claims(
        topic=run.topic,
        all_claims=all_claims,
        pages_by_id=pages_by_id,
        demo_mode=True,
    )
    db.update_run_result(
        run_id=run_id,
        status="completed",
        completed_at=datetime.now(timezone.utc).isoformat(),
        brief=brief,
    )
    return brief
