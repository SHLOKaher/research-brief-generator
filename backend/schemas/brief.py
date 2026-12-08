from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator


def _split_sentences(text: str) -> list[str]:
    """Split prose into sentences without breaking decimal numbers like 18.5 or $1.2B."""
    if not text.strip():
        return []
    # Split on sentence-ending punctuation followed by whitespace (avoiding digit.digit)
    parts = re.split(r"(?<!\d)(?<=[.!?])\s+(?=[A-Z0-9\"'(\[$€£¥])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _extract_non_citation_numbers(text: str) -> list[str]:
    """Return numeric tokens in text excluding citation markers like [1], [2]."""
    cleaned = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", text)
    # Match numbers with optional currency/percent/unit suffixes or commas/decimals
    return re.findall(r"(?<![A-Za-z_])\d[\d,]*(?:\.\d+)?%?", cleaned)


def _extract_citation_ids(text: str) -> list[int]:
    """Return all integer citation markers [n] found in text."""
    ids: list[int] = []
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text):
        for part in group.split(","):
            ids.append(int(part.strip()))
    return ids


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class BriefRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=300)
    region: str | None = Field(default=None, max_length=120)
    time_range: str | None = Field(default=None, max_length=120)
    max_sources: int = Field(default=8, ge=3, le=15)
    demo_mode: bool | None = None


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str = ""
    published_date: str | None = None
    domain: str
    raw_content: str | None = None


class EvidencePage(BaseModel):
    page_id: str
    run_id: str
    url: str
    domain: str
    title: str
    publisher: str
    published_date: str | None = None
    fetched_at: str
    content_hash: str
    cleaned_text: str
    tier: Literal[1, 2, 3]
    tier_reason: str = ""
    recency_status: Literal["current", "stale_flagged", "rejected_old", "unknown"] = "unknown"
    is_duplicate: bool = False
    duplicate_of: str | None = None
    status: Literal["fetched", "skipped", "failed"] = "fetched"
    error_reason: str | None = None


class Claim(BaseModel):
    claim_id: str
    run_id: str = ""
    page_id: str = ""
    statement: str
    value: str
    unit: str = ""
    year_or_period: str
    source_url: str
    source_title: str
    publisher: str
    published_date: str | None = None
    supporting_quote: str
    tier: Literal[1, 2, 3] = 2
    verification_status: Literal["verified", "unverified", "mismatch", "pending"] = "pending"
    verification_details: str = ""
    entailment_status: Literal["supported", "unsupported", "not_checked"] = "not_checked"
    entailment_reason: str = ""
    conflict_group_id: str | None = None

    @field_validator("supporting_quote")
    @classmethod
    def quote_max_40_words(cls, v: str) -> str:
        words = v.strip().split()
        if len(words) > 40:
            raise ValueError(
                f"supporting_quote must be at most 40 words (got {len(words)} words)"
            )
        return v.strip()


class KeyFigure(BaseModel):
    label: str
    value: str
    unit: str = ""
    period: str
    citation_ids: list[int] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)


class BriefSection(BaseModel):
    heading: str
    text: str
    citation_ids: list[int] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)


class ConflictEntry(BaseModel):
    metric: str
    values: list[dict[str, Any]]
    citation_ids: list[int]
    note: str = ""


class SourceEntry(BaseModel):
    id: int
    title: str
    publisher: str
    url: str
    published_date: str | None = None
    accessed_at: str
    tier: Literal[1, 2, 3]
    domain: str = ""
    recency_status: Literal["current", "stale_flagged", "rejected_old", "unknown"] = "unknown"


class FactCheckSummary(BaseModel):
    claims_extracted: int = 0
    verified: int = 0
    unverified: int = 0
    dropped: int = 0
    conflicts: int = 0


class Brief(BaseModel):
    title: str
    topic: str
    generated_at: str
    executive_summary: str
    key_figures: list[KeyFigure] = Field(default_factory=list)
    sections: list[BriefSection] = Field(default_factory=list)
    conflicts: list[ConflictEntry] = Field(default_factory=list)
    sources: list[SourceEntry] = Field(default_factory=list)
    fact_check_summary: FactCheckSummary = Field(default_factory=FactCheckSummary)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_citations_and_numbers(self, info: ValidationInfo) -> "Brief":
        valid_source_ids = {s.id for s in self.sources}

        # Validate key figures have valid citation_ids
        for kf in self.key_figures:
            if not kf.citation_ids:
                raise ValueError(f"Key figure '{kf.label}' must have at least one citation_id")
            missing = [cid for cid in kf.citation_ids if cid not in valid_source_ids]
            if missing:
                raise ValueError(
                    f"Key figure '{kf.label}' references unknown citation_ids: {missing}"
                )

        # Validate conflicts reference valid citation_ids
        for conflict in self.conflicts:
            if not conflict.citation_ids:
                raise ValueError(
                    f"Conflict '{conflict.metric}' must reference at least one citation_id"
                )
            missing = [cid for cid in conflict.citation_ids if cid not in valid_source_ids]
            if missing:
                raise ValueError(
                    f"Conflict '{conflict.metric}' references unknown citation_ids: {missing}"
                )

        # Validate executive_summary numbers map to valid citation_ids
        self._validate_text_block(
            block_name="executive_summary",
            text=self.executive_summary,
            valid_source_ids=valid_source_ids,
            declared_citation_ids=None,
        )

        # Validate each section's numbers and citation_ids
        for idx, section in enumerate(self.sections):
            missing_declared = [
                cid for cid in section.citation_ids if cid not in valid_source_ids
            ]
            if missing_declared:
                raise ValueError(
                    f"Section '{section.heading}' references unknown citation_ids: {missing_declared}"
                )
            self._validate_text_block(
                block_name=f"sections[{idx}] ({section.heading})",
                text=section.text,
                valid_source_ids=valid_source_ids,
                declared_citation_ids=set(section.citation_ids),
            )

        # Optional strict claim-backing validation when caller passes verified_claims in context
        ctx = info.context or {}
        if "verified_claims" in ctx and ctx["verified_claims"] is not None:
            self._validate_claim_backing(ctx["verified_claims"])

        return self

    @staticmethod
    def _validate_text_block(
        block_name: str,
        text: str,
        valid_source_ids: set[int],
        declared_citation_ids: set[int] | None,
    ) -> None:
        all_markers = _extract_citation_ids(text)
        unknown = [cid for cid in all_markers if cid not in valid_source_ids]
        if unknown:
            raise ValueError(
                f"Uncited/unknown citation marker(s) {unknown} in {block_name}"
            )
        if declared_citation_ids is not None:
            undeclared = [cid for cid in all_markers if cid not in declared_citation_ids]
            if undeclared:
                raise ValueError(
                    f"Citation marker(s) {undeclared} in {block_name} text are missing from section.citation_ids"
                )

        for sentence in _split_sentences(text):
            numbers = _extract_non_citation_numbers(sentence)
            if not numbers:
                continue
            sentence_cites = _extract_citation_ids(sentence)
            if not sentence_cites:
                raise ValueError(
                    f"Uncited number(s) {numbers} in {block_name}: '{sentence}'"
                )
            # Also ensure no numeric claim appears in a trailing clause after the last citation
            # e.g. "Revenue hit $5B [1], and profit rose 12%." -> 12% has no citation after it
            last_cite_pos = -1
            for m in re.finditer(r"\[\d+(?:\s*,\s*\d+)*\]", sentence):
                last_cite_pos = m.end()
            trailing = sentence[last_cite_pos:].strip()
            trailing_nums = _extract_non_citation_numbers(trailing)
            if trailing_nums:
                raise ValueError(
                    f"Uncited trailing number(s) {trailing_nums} after last citation in {block_name}: '{sentence}'"
                )

    def _validate_claim_backing(self, verified_claims: list[Claim]) -> None:
        """Verify every numeric token in summary and sections appears in a verified claim."""
        allowed_tokens: set[str] = set()
        for claim in verified_claims:
            if claim.verification_status != "verified":
                continue
            for field in (claim.value, claim.year_or_period, claim.supporting_quote):
                for num in re.findall(r"\d[\d,]*(?:\.\d+)?", field):
                    allowed_tokens.add(num.replace(",", ""))

        blocks = [("executive_summary", self.executive_summary)] + [
            (f"section:{s.heading}", s.text) for s in self.sections
        ]
        for name, text in blocks:
            for num in _extract_non_citation_numbers(text):
                normalized = num.rstrip("%").replace(",", "")
                if normalized not in allowed_tokens:
                    raise ValueError(
                        f"Number '{num}' in {name} is not backed by any verified claim"
                    )


class TraceEvent(BaseModel):
    event_id: str
    run_id: str
    step: str
    tool_name: str = ""
    status: Literal["started", "completed", "warning", "error", "skipped"] = "completed"
    message: str
    duration_ms: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: str


class RunRecord(BaseModel):
    run_id: str
    topic: str
    region: str | None = None
    time_range: str | None = None
    status: Literal["running", "completed", "failed", "clarification_needed"] = "running"
    demo_mode: bool = False
    created_at: str
    completed_at: str | None = None
    brief: Brief | None = None
    error: ErrorResponse | None = None
    trace: list[TraceEvent] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    pages: list[EvidencePage] = Field(default_factory=list)
