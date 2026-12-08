from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Literal
from urllib.parse import urlparse

from backend.schemas.brief import Claim, EvidencePage

# Tier 1: government/regulator/statistics bodies, company filings, peer-reviewed
TIER_1_DOMAINS = {
    "iea.org",
    "eia.gov",
    "energy.gov",
    "sec.gov",
    "census.gov",
    "bls.gov",
    "europa.eu",
    "ec.europa.eu",
    "eurostat.ec.europa.eu",
    "worldbank.org",
    "imf.org",
    "oecd.org",
    "un.org",
    "who.int",
    "federalreserve.gov",
    "bea.gov",
    "nist.gov",
    "nih.gov",
    "ncbi.nlm.nih.gov",
    "nature.com",
    "science.org",
    "ieee.org",
    "arxiv.org",
    "gov.uk",
    "ons.gov.uk",
    "nrel.gov",
    "epa.gov",
    "faa.gov",
    "fda.gov",
    "ftc.gov",
    "itu.int",
    "wto.org",
    "bis.org",
}

TIER_1_SUFFIXES = (".gov", ".edu", ".ac.uk", ".gov.uk", ".europa.eu", ".int")

# Tier 2: established industry bodies, major news and research firms
TIER_2_DOMAINS = {
    "reuters.com",
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "economist.com",
    "cnbc.com",
    "apnews.com",
    "bbc.com",
    "bbc.co.uk",
    "nytimes.com",
    "mckinsey.com",
    "bcg.com",
    "bain.com",
    "deloitte.com",
    "pwc.com",
    "ey.com",
    "kpmg.com",
    "gartner.com",
    "idc.com",
    "forrester.com",
    "statista.com",
    "spglobal.com",
    "moodys.com",
    "fitchratings.com",
    "goldmansachs.com",
    "jpmorgan.com",
    "morganstanley.com",
    "woodmac.com",
    "bnef.com",
    "grandviewresearch.com",
    "marketsandmarkets.com",
    "fortunebusinessinsights.com",
    "precedenceresearch.com",
    "mordorintelligence.com",
    "counterpointresearch.com",
    "canalys.com",
    "gsma.com",
    "semiconductors.org",
    "semi.org",
    "wsts.org",
    "seia.org",
    "acea.auto",
    "afdc.energy.gov",
    "techcrunch.com",
    "theverge.com",
    "arstechnica.com",
    "hbr.org",
    "mitsloan.mit.edu",
    "pitchbook.com",
    "cbinsights.com",
    "crunchbase.com",
    "businesswire.com",
    "globenewswire.com",
    "prnewswire.com",
    "forbes.com",
    "axios.com",
    "zdnet.com",
    "venturebeat.com",
    "asia.nikkei.com",
    "nikkei.com",
    "imarcgroup.com",
    "verifiedmarketresearch.com",
    "researchandmarkets.com",
    "strategicmarketresearch.com",
    "alliedmarketresearch.com",
    "transparencymarketresearch.com",
    "polarismarketresearch.com",
    "databridgemarketresearch.com",
    "technavio.com",
    "frost.com",
    "trendforce.com",
    "yolegroup.com",
    "utilitydive.com",
    "pv-magazine.com",
    "electrek.co",
    "canarymedia.com",
    "cleantechnica.com",
}

TIER_3_DOMAINS = {
    "medium.com",
    "substack.com",
    "reddit.com",
    "quora.com",
    "wordpress.com",
    "blogspot.com",
    "linkedin.com",
    "x.com",
    "twitter.com",
    "facebook.com",
    "youtube.com",
    "wikipedia.org",
    "wikia.com",
}


def extract_domain(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def infer_publisher(domain: str, title: str = "") -> str:
    known = {
        "iea.org": "International Energy Agency (IEA)",
        "eia.gov": "U.S. Energy Information Administration",
        "energy.gov": "U.S. Department of Energy",
        "sec.gov": "U.S. SEC EDGAR Filings",
        "europa.eu": "European Commission",
        "ec.europa.eu": "European Commission",
        "worldbank.org": "World Bank",
        "oecd.org": "OECD",
        "reuters.com": "Reuters",
        "bloomberg.com": "Bloomberg",
        "ft.com": "Financial Times",
        "mckinsey.com": "McKinsey & Company",
        "gartner.com": "Gartner",
        "idc.com": "IDC",
        "spglobal.com": "S&P Global",
        "deloitte.com": "Deloitte",
        "pwc.com": "PwC",
        "grandviewresearch.com": "Grand View Research",
        "marketsandmarkets.com": "MarketsandMarkets",
        "statista.com": "Statista",
        "nrel.gov": "NREL",
        "census.gov": "U.S. Census Bureau",
        "bls.gov": "U.S. Bureau of Labor Statistics",
        "federalreserve.gov": "Federal Reserve",
        "nature.com": "Nature",
        "ieee.org": "IEEE",
    }
    if domain in known:
        return known[domain]
    for k, v in known.items():
        if domain.endswith("." + k):
            return v
    if domain:
        base = domain.split(".")[0]
        return base.replace("-", " ").title()
    return title or "Unknown Publisher"


def classify_source_tier(url: str, title: str = "", text: str = "") -> tuple[Literal[1, 2, 3], str]:
    """Classify a source into Tier 1, 2, or 3 according to source discipline rules."""
    domain = extract_domain(url)
    if not domain:
        return 3, "Missing or invalid domain"

    if domain in TIER_3_DOMAINS or any(domain.endswith("." + d) for d in TIER_3_DOMAINS):
        return 3, f"Community/blog/user-generated domain ({domain})"

    if domain in TIER_1_DOMAINS or any(domain.endswith("." + d) for d in TIER_1_DOMAINS):
        return 1, f"Official statistics/government/peer-reviewed body ({domain})"

    if any(domain.endswith(suffix) for suffix in TIER_1_SUFFIXES):
        return 1, f"Government/academic TLD ({domain})"

    lowered_title = (title + " " + url).lower()
    if any(k in lowered_title for k in ("10-k", "10-q", "annual-report", "sec filing", "form 10-k")):
        return 1, "Company regulatory filing"

    if domain in TIER_2_DOMAINS or any(domain.endswith("." + d) for d in TIER_2_DOMAINS):
        return 2, f"Established research firm, industry body, or major news ({domain})"

    # Unknown domains default to Tier 3 unless clearly an official/major research site
    if "blog" in domain or "forum" in domain or "wiki" in domain:
        return 3, f"Blog/forum/wiki indicator in domain ({domain})"

    return 3, f"Unverified/unknown publisher domain ({domain}); excluded from quantitative figures"


def parse_published_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    s = date_str.strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    # ISO timestamp fallback
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass
    m = re.search(r"\b(20\d{2}|19\d{2})\b", s)
    if m:
        return datetime(int(m.group(1)), 6, 15, tzinfo=timezone.utc)
    return None


def evaluate_recency(
    published_date: str | None,
    allow_historical: bool = False,
    reference_now: datetime | None = None,
) -> Literal["current", "stale_flagged", "rejected_old", "unknown"]:
    """Flag sources > 24 months old; reject > 5 years unless historical context is requested."""
    dt = parse_published_date(published_date)
    if dt is None:
        return "unknown"
    now = reference_now or datetime.now(timezone.utc)
    age_days = (now - dt).days
    if age_days > 365 * 5 and not allow_historical:
        return "rejected_old"
    if age_days > 365 * 2:
        return "stale_flagged"
    return "current"


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def compute_content_hash(text: str) -> str:
    normalized = normalize_text(text).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def check_duplicate_content(
    cleaned_text: str,
    existing_pages: list[EvidencePage],
    similarity_threshold: float = 0.88,
) -> tuple[bool, str | None, str]:
    """Check content hash and shingle/sequence similarity against previously fetched pages."""
    content_hash = compute_content_hash(cleaned_text)
    norm_new = normalize_text(cleaned_text).lower()
    new_words = set(norm_new.split())

    for page in existing_pages:
        if page.status != "fetched" or page.is_duplicate:
            continue
        if page.content_hash == content_hash:
            return True, page.page_id, content_hash
        norm_old = normalize_text(page.cleaned_text).lower()
        if not norm_old or not norm_new:
            continue
        # Fast Jaccard pre-check on 5-word shingles before SequenceMatcher
        old_words = set(norm_old.split())
        if new_words and old_words:
            jaccard = len(new_words & old_words) / len(new_words | old_words)
            if jaccard >= 0.72:
                ratio = SequenceMatcher(None, norm_new[:4000], norm_old[:4000]).ratio()
                if ratio >= similarity_threshold:
                    return True, page.page_id, content_hash
    return False, None, content_hash


def enforce_domain_diversity(
    claims: list[Claim],
    max_share: float = 0.40,
    min_domains: int = 5,
) -> tuple[list[Claim], list[str]]:
    """
    Ensure no single domain accounts for > 40% of cited claims when multiple domains exist,
    and note if fewer than `min_domains` distinct domains are represented.
    """
    warnings: list[str] = []
    if not claims:
        return claims, ["No verified claims available."]

    by_domain: dict[str, list[Claim]] = {}
    for c in claims:
        dom = extract_domain(c.source_url)
        by_domain.setdefault(dom, []).append(c)

    distinct_domains = len(by_domain)
    if distinct_domains < min_domains:
        warnings.append(
            f"Only {distinct_domains} distinct source domains met verification and tier rules "
            f"(target minimum: {min_domains})."
        )

    if distinct_domains <= 2:
        return claims, warnings

    # Iteratively cap the most over-represented domain so no domain exceeds 40% of citations
    # while keeping at least 1 claim per domain.
    selected = list(claims)
    while True:
        total = len(selected)
        counts: dict[str, list[Claim]] = {}
        for c in selected:
            counts.setdefault(extract_domain(c.source_url), []).append(c)
        max_allowed = max(1, int(total * max_share))
        over = [(dom, lst) for dom, lst in counts.items() if len(lst) > max_allowed]
        if not over:
            break
        # Drop the lowest-priority claim (highest tier number, or last) from the largest domain
        over.sort(key=lambda item: len(item[1]), reverse=True)
        dom_to_trim, lst = over[0]
        if len(lst) <= 1:
            break
        lst_sorted = sorted(lst, key=lambda c: c.tier, reverse=True)
        to_remove = lst_sorted[0]
        selected = [c for c in selected if c.claim_id != to_remove.claim_id]

    return selected, warnings
