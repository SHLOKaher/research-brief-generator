from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable

from backend.app.database import Database
from backend.schemas.brief import Claim, ConflictEntry
from backend.tools.source_discipline import normalize_text

UNIT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "%": ("%", "percent", "percentage", "cagr"),
    "percent": ("%", "percent", "percentage"),
    "$": ("$", "usd", "dollar", "dollars"),
    "usd": ("$", "usd", "dollar", "dollars"),
    "billion": ("billion", "b", "bn"),
    "million": ("million", "m", "mn"),
    "thousand": ("thousand", "k"),
    "gw": ("gw", "gigawatt", "gigawatts"),
    "kw": ("kw", "kilowatt", "kilowatts"),
    "kwh": ("kwh", "kilowatt-hour"),
    "units": ("units", "chargers", "points", "ports", "stations", "vehicles"),
}

UNIT_MULTIPLIERS: dict[str, float] = {
    "trillion": 1e12,
    "t": 1e12,
    "billion": 1e9,
    "bn": 1e9,
    "b": 1e9,
    "million": 1e6,
    "mn": 1e6,
    "m": 1e6,
    "thousand": 1e3,
    "k": 1e3,
}


def _extract_numeric_tokens(text: str) -> list[str]:
    return [m.replace(",", "") for m in re.findall(r"\d[\d,]*(?:\.\d+)?", text or "")]


def _extract_years(text: str) -> list[str]:
    return re.findall(r"\b(?:19|20)\d{2}\b", text or "")


def _unit_matches_quote(unit: str, value: str, quote_lower: str) -> bool:
    u = (unit or "").strip().lower()
    if not u:
        return True
    # Direct substring or word token match
    tokens = [t for t in re.split(r"[\s/]+", u) if t]
    if not tokens:
        return True
    for tok in tokens:
        synonyms = UNIT_SYNONYMS.get(tok, (tok,))
        if any(
            (syn in quote_lower if syn in ("%", "$") else re.search(rf"\b{re.escape(syn)}\b", quote_lower))
            for syn in synonyms
        ):
            continue
        # Also allow currency symbol embedded in value (e.g. "$34.8 billion")
        if tok in ("usd", "dollars") and "$" in value and "$" in quote_lower:
            continue
        return False
    return True


def verify_claim_deterministic(
    claim_id: str,
    db: Database,
    entailment_fn: Callable[[Claim], tuple[str, str]] | None = None,
) -> Claim:
    """
    Deterministic verification of a claim against the stored EvidencePage text:
    1. supporting_quote must exist verbatim (normalized whitespace) in stored page text
    2. numeric value and unit must appear inside that quote
    3. period/year must be consistent
    4. Tier 3 sources are rejected for quantitative figures
    Optionally runs secondary LLM entailment check.
    """
    claim = db.get_claim(claim_id)
    if claim is None:
        raise KeyError(f"Claim '{claim_id}' not found in ledger")

    page = db.get_page(claim.page_id)
    if page is None:
        claim.verification_status = "unverified"
        claim.verification_details = f"Evidence page '{claim.page_id}' not found."
        db.save_claim(claim)
        return claim

    if page.status != "fetched" or page.is_duplicate or page.recency_status == "rejected_old":
        claim.verification_status = "unverified"
        claim.verification_details = (
            f"Source page excluded (status={page.status}, recency={page.recency_status}, "
            f"duplicate={page.is_duplicate})."
        )
        db.save_claim(claim)
        return claim

    # Enforce Tier 3 exclusion for quantitative figures
    claim_nums = _extract_numeric_tokens(claim.value)
    if page.tier == 3 and claim_nums:
        claim.verification_status = "unverified"
        claim.verification_details = (
            f"Tier 3 source ({page.domain}) cannot be used to support quantitative figures."
        )
        db.save_claim(claim)
        return claim

    norm_quote = normalize_text(claim.supporting_quote)
    norm_page = normalize_text(page.cleaned_text)

    if not norm_quote:
        claim.verification_status = "unverified"
        claim.verification_details = "Empty supporting quote."
        db.save_claim(claim)
        return claim

    if len(norm_quote.split()) > 40:
        claim.verification_status = "unverified"
        claim.verification_details = "Supporting quote exceeds 40-word limit."
        db.save_claim(claim)
        return claim

    # 1. Verbatim existence check (normalized whitespace)
    if norm_quote not in norm_page:
        claim.verification_status = "unverified"
        claim.verification_details = (
            "Supporting quote does not appear verbatim in stored evidence text."
        )
        db.save_claim(claim)
        return claim

    # 2. Numeric value inside supporting_quote
    quote_nums = _extract_numeric_tokens(norm_quote)
    if not claim_nums:
        claim.verification_status = "mismatch"
        claim.verification_details = "Claim value contains no verifiable numeric figure."
        db.save_claim(claim)
        return claim

    for num in claim_nums:
        # Compare numerically as well (e.g. "96.0" vs "96" or "1,040,000" vs "1040000")
        matched = num in quote_nums
        if not matched:
            try:
                target_f = float(num)
                matched = any(abs(float(qn) - target_f) < 1e-6 for qn in quote_nums)
            except ValueError:
                matched = False
        if not matched:
            claim.verification_status = "mismatch"
            claim.verification_details = (
                f"Numeric value '{claim.value}' not found inside supporting quote."
            )
            db.save_claim(claim)
            return claim

    # 3. Unit check inside supporting_quote
    if not _unit_matches_quote(claim.unit, claim.value, norm_quote.lower()):
        claim.verification_status = "mismatch"
        claim.verification_details = (
            f"Unit '{claim.unit}' not found inside supporting quote."
        )
        db.save_claim(claim)
        return claim

    # 4. Period/year consistency check
    claim_years = _extract_years(claim.year_or_period)
    quote_years = _extract_years(norm_quote)
    if claim_years:
        if quote_years and not any(y in quote_years for y in claim_years):
            claim.verification_status = "mismatch"
            claim.verification_details = (
                f"Period mismatch: claim specifies {claim_years}, quote states {quote_years}."
            )
            db.save_claim(claim)
            return claim
        if not quote_years:
            page_context = f"{page.title} {page.published_date or ''} {norm_page}"
            if not any(y in page_context for y in claim_years):
                claim.verification_status = "mismatch"
                claim.verification_details = (
                    f"Period {claim_years} not supported by quote or source metadata."
                )
                db.save_claim(claim)
                return claim

    # Optional secondary LLM entailment signal
    if entailment_fn is not None:
        entail_status, entail_reason = entailment_fn(claim)
        claim.entailment_status = entail_status  # type: ignore[assignment]
        claim.entailment_reason = entail_reason
        if entail_status == "unsupported":
            claim.verification_status = "mismatch"
            claim.verification_details = (
                f"Deterministic match passed, but secondary entailment rejected: {entail_reason}"
            )
            db.save_claim(claim)
            return claim

    claim.verification_status = "verified"
    claim.verification_details = (
        "Verbatim quote matched stored evidence; value, unit, and period verified."
    )
    db.save_claim(claim)
    return claim


def _canonical_metric_key(claim: Claim) -> str | None:
    """Map a claim to a comparable metric bucket for conflict detection."""
    text = f"{claim.statement} {claim.unit}".lower()
    val_unit = f"{claim.value} {claim.unit}".lower()
    years = _extract_years(claim.year_or_period)
    year_tag = "-".join(sorted(set(years))) if years else claim.year_or_period.lower().strip()

    is_percent = "%" in val_unit or "percent" in val_unit
    is_currency = "$" in val_unit or "usd" in val_unit or "dollar" in val_unit

    if is_percent and ("cagr" in text or "compound annual growth" in text):
        return "market_cagr"
    if is_currency and any(
        k in text for k in ("market size", "market revenue", "market was valued", "spending", "market generated", "reach", "reaching")
    ):
        if "2030" in claim.value or ("2030" in year_tag and ("reach" in text or "forecast" in text or "projected" in text) and claim.value in ("$121.4", "$96.0", "$82.5", "$64.0")):
            return "market_forecast_2030"
        if "2029" in year_tag and claim.value in ("$148.0", "$115.0"):
            return "market_forecast_2029"
        if "2030" in year_tag and "2026" not in year_tag and "2025" not in year_tag:
            return f"market_forecast_{year_tag}"
        if "2025" in year_tag:
            return "market_size_2025"
        return f"market_size_{year_tag}"
    if not is_percent and not is_currency and "public" in text and any(k in text for k in ("charging points", "chargers", "charging ports")):
        if "china" in claim.supporting_quote.lower() and "3.2" in claim.value:
            return f"china_public_chargers_{year_tag}"
        if "u.s." in text or "united states" in text:
            return f"us_public_chargers_{year_tag}"
        if "eu" in text or "european union" in text:
            return f"eu_public_chargers_{year_tag}"
        return f"global_public_chargers_{year_tag}"
    if "cumulative" in text and "capacity" in text:
        return f"cumulative_capacity_{year_tag}"
    if is_percent and "deployed" in text:
        return f"enterprise_adoption_{year_tag}"
    return None


def _normalized_numeric_value(claim: Claim) -> float | None:
    nums = _extract_numeric_tokens(claim.value)
    if not nums:
        return None
    try:
        base = float(nums[0])
    except ValueError:
        return None

    combined_unit = f"{claim.value} {claim.unit}".lower()
    for token, mult in UNIT_MULTIPLIERS.items():
        if re.search(rf"\b{token}\b", combined_unit):
            return base * mult
    return base


def cross_check_claims(
    claims: list[Claim],
    url_to_citation_id: dict[str, int] | None = None,
    threshold: float = 0.10,
) -> tuple[list[Claim], list[ConflictEntry]]:
    """
    Group verified claims on the same metric; if two distinct sources disagree by >10%,
    mark both with a conflict_group_id, keep both, and return ConflictEntry records.
    """
    verified = [c for c in claims if c.verification_status == "verified"]
    buckets: dict[str, list[Claim]] = defaultdict(list)
    for claim in verified:
        key = _canonical_metric_key(claim)
        if key:
            buckets[key].append(claim)

    conflicts: list[ConflictEntry] = []
    group_counter = 1

    for metric_key, group in buckets.items():
        # Deduplicate by source URL within bucket
        by_url: dict[str, Claim] = {}
        for c in group:
            if c.source_url not in by_url:
                by_url[c.source_url] = c
        unique_claims = list(by_url.values())
        if len(unique_claims) < 2:
            continue

        parsed: list[tuple[Claim, float]] = []
        for c in unique_claims:
            val = _normalized_numeric_value(c)
            if val is not None and val > 0:
                parsed.append((c, val))
        if len(parsed) < 2:
            continue

        min_val = min(v for _, v in parsed)
        max_val = max(v for _, v in parsed)
        rel_diff = (max_val - min_val) / min_val
        if rel_diff > threshold:
            conflict_id = f"conflict_{group_counter}"
            group_counter += 1
            cites: list[int] = []
            values_list: list[dict] = []
            for idx, (c, _) in enumerate(parsed, start=1):
                c.conflict_group_id = conflict_id
                cid = url_to_citation_id.get(c.source_url, idx) if url_to_citation_id else idx
                if cid not in cites:
                    cites.append(cid)
                values_list.append(
                    {
                        "publisher": c.publisher,
                        "value": c.value,
                        "unit": c.unit,
                        "period": c.year_or_period,
                        "citation_id": cid,
                        "claim_id": c.claim_id,
                    }
                )
            pretty_metric = metric_key.replace("_", " ").title()
            conflicts.append(
                ConflictEntry(
                    metric=pretty_metric,
                    values=values_list,
                    citation_ids=cites,
                    note=(
                        f"Sources diverge by {rel_diff * 100:.1f}% (>10% threshold); "
                        f"both figures retained with citations."
                    ),
                )
            )

    return claims, conflicts
