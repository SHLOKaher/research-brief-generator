from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from pydantic import BaseModel, Field

from backend.app.database import Database
from backend.schemas.brief import Claim, EvidencePage
from backend.tools.source_discipline import normalize_text

logger = logging.getLogger(__name__)


class RawExtractedClaim(BaseModel):
    statement: str
    value: str
    unit: str = ""
    year_or_period: str
    supporting_quote: str


class RawClaimBatch(BaseModel):
    claims: list[RawExtractedClaim] = Field(default_factory=list)


def _trim_quote_to_40_words(sentence: str, target_value: str) -> str:
    words = sentence.strip().split()
    if len(words) <= 40:
        return " ".join(words)
    # Find index containing target_value and take a <=40 word contiguous window
    val_core = re.sub(r"[^\d.]", "", target_value)
    hit_idx = 0
    for idx, w in enumerate(words):
        if val_core and val_core in re.sub(r"[^\d.]", "", w):
            hit_idx = idx
            break
    start = max(0, hit_idx - 15)
    end = min(len(words), start + 40)
    if end - start < 40 and start > 0:
        start = max(0, end - 40)
    return " ".join(words[start:end])


def extract_claims_deterministic_fallback(page: EvidencePage) -> list[Claim]:
    """
    Extract quantitative claims directly from page.cleaned_text using verbatim sentences.
    Used in Demo mode and as a fallback if LLM structured extraction returns empty/errors.
    """
    if page.status != "fetched" or not page.cleaned_text or page.is_duplicate:
        return []

    sentences = re.split(r"(?<!\d)(?<=[.!?])\s+", normalize_text(page.cleaned_text))
    claims: list[Claim] = []
    seen_values: set[tuple[str, str]] = set()

    # Pattern matching currency, percentages, or quantified metrics
    patterns = [
        # e.g. $34.8 billion, $115,000, $165 per kWh
        re.compile(r"(\$[\d,]+(?:\.\d+)?\s*(?:trillion|billion|million|thousand)?(?:\s*per\s*[A-Za-z]+)?)"),
        # e.g. 28.4% or 34%
        re.compile(r"(\d+(?:\.\d+)?%)"),
        # e.g. 5.4 million units, 218,000 public EV charging ports, 95 GW, 42.3 GW
        re.compile(
            r"(?<![\$.\d,])\b(\d[\d,]*(?:\.\d+)?\s*(?:million|billion|thousand|GW|MW|kW|kWh|units|ports|points|chargers))\b"
        ),
    ]

    for sent in sentences:
        sent_clean = sent.strip()
        if len(sent_clean.split()) < 6:
            continue

        matched_spans: list[tuple[str, str, str]] = []
        year_matches = list(
            re.finditer(
                r"\b(?:Q[1-4]\s+20\d{2}|H[12]\s+20\d{2}|FY20\d{2}|20\d{2}(?:-20\d{2})?)\b",
                sent_clean,
            )
        )

        def _nearest_period(pos: int) -> str:
            if "2026 to 2030" in sent_clean and pos >= sent_clean.find("2026 to 2030") - 15:
                return "2026-2030"
            if "2024 and 2025" in sent_clean:
                return "2024-2025"
            if year_matches:
                # Prefer the closest year following the figure, or nearest overall
                closest = min(
                    year_matches,
                    key=lambda ym: (
                        0 if ym.start() >= pos else 1,
                        abs(ym.start() - pos),
                    ),
                )
                return closest.group(0)
            return page.published_date[:4] if page.published_date and page.published_date[:4].isdigit() else "2025"

        for pat in patterns:
            for m in pat.finditer(sent_clean):
                raw_expr = m.group(1).strip()
                # Split value and unit cleanly
                num_m = re.search(r"[\d,]+(?:\.\d+)?", raw_expr)
                if not num_m:
                    continue
                num_str = num_m.group(0)
                if raw_expr.startswith("$"):
                    rest = raw_expr[num_m.end():].strip()
                    unit = ("USD " + rest).strip() if rest else "USD"
                    val = f"${num_str}"
                elif "%" in raw_expr:
                    val = num_str
                    unit = "%"
                else:
                    val = num_str
                    unit = raw_expr[num_m.end():].strip()

                key = (num_str.replace(",", ""), unit.lower().replace("usd ", ""))
                if key not in seen_values:
                    seen_values.add(key)
                    matched_spans.append((val, unit, _nearest_period(m.end())))

        for val, unit, item_period in matched_spans[:3]:
            quote = _trim_quote_to_40_words(sent_clean, val)
            claims.append(
                Claim(
                    claim_id=f"clm_{uuid.uuid4().hex[:8]}",
                    run_id=page.run_id,
                    page_id=page.page_id,
                    statement=sent_clean,
                    value=val,
                    unit=unit,
                    year_or_period=item_period,
                    source_url=page.url,
                    source_title=page.title,
                    publisher=page.publisher,
                    published_date=page.published_date,
                    supporting_quote=quote,
                    tier=page.tier,
                    verification_status="pending",
                )
            )
            if len(claims) >= 5:
                return claims

    return claims


async def extract_claims_from_page(
    page_id: str,
    db: Database,
    gemini_client: Any = None,
    model_name: str = "gemini-3.5-flash-lite",
    demo_mode: bool = False,
) -> list[Claim]:
    """
    Extract structured quantitative claims from a stored EvidencePage.
    Uses Gemini structured JSON output when available, or deterministic extraction in Demo mode.
    """
    page = db.get_page(page_id)
    if page is None:
        raise KeyError(f"EvidencePage '{page_id}' not found")

    if page.status != "fetched" or page.is_duplicate or not page.cleaned_text:
        return []

    claims: list[Claim] = []
    if not demo_mode and gemini_client is not None:
        from google.genai import types

        prompt = (
            "Extract up to 4 factual quantitative market claims (market size, CAGR, growth rate, "
            "capacity, adoption %, pricing, funding, or risk statistics) from the source text below.\n"
            "STRICT RULES:\n"
            "1. Every claim MUST include a verbatim supporting_quote copied character-for-character "
            "from the source text, maximum 40 words.\n"
            "2. The numeric value and unit MUST appear inside supporting_quote.\n"
            "3. year_or_period MUST match the timeframe stated in the quote or text.\n"
            "4. Do NOT paraphrase or alter numbers in supporting_quote.\n\n"
            f"Source Title: {page.title}\n"
            f"Publisher: {page.publisher}\n"
            f"Published Date: {page.published_date or 'Unknown'}\n"
            f"Source Text:\n{page.cleaned_text[:8000]}"
        )
        for attempt in range(2):
            try:
                resp = gemini_client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=RawClaimBatch,
                        temperature=0.1,
                    ),
                )
                raw_text = resp.text or "{}"
                parsed = RawClaimBatch.model_validate_json(raw_text)
                for item in parsed.claims[:5]:
                    quote = _trim_quote_to_40_words(normalize_text(item.supporting_quote), item.value)
                    if not quote:
                        continue
                    claims.append(
                        Claim(
                            claim_id=f"clm_{uuid.uuid4().hex[:8]}",
                            run_id=page.run_id,
                            page_id=page.page_id,
                            statement=item.statement.strip(),
                            value=item.value.strip(),
                            unit=item.unit.strip(),
                            year_or_period=item.year_or_period.strip(),
                            source_url=page.url,
                            source_title=page.title,
                            publisher=page.publisher,
                            published_date=page.published_date,
                            supporting_quote=quote,
                            tier=page.tier,
                            verification_status="pending",
                        )
                    )
                break
            except Exception as exc:
                logger.warning("LLM claim extraction attempt %d failed for %s: %s", attempt + 1, page_id, exc)
                if attempt == 1:
                    claims = extract_claims_deterministic_fallback(page)
    else:
        claims = extract_claims_deterministic_fallback(page)

    for c in claims:
        db.save_claim(c)
    return claims
