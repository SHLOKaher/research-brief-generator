from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod

import httpx

from backend.app.config import get_settings
from backend.schemas.brief import SearchResult
from backend.tools.demo_data import get_demo_pages_for_topic
from backend.tools.source_discipline import extract_domain

logger = logging.getLogger(__name__)


class SearchProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, retryable: bool = True) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class SearchProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        raise NotImplementedError


class TavilySearchProvider(SearchProvider):
    name = "tavily"

    def __init__(self, api_key: str, timeout: float = 12.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        if not self.api_key or self.api_key == "your_tavily_api_key_here":
            raise SearchProviderError("Tavily API key not configured", retryable=False)

        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "advanced",
            "max_results": max_results,
            "include_answer": False,
            "include_raw_content": True,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://api.tavily.com/search", json=payload)
            if resp.status_code == 429:
                raise SearchProviderError("Tavily rate limit (429)", status_code=429, retryable=True)
            if resp.status_code >= 500:
                raise SearchProviderError(
                    f"Tavily upstream error ({resp.status_code})",
                    status_code=resp.status_code,
                    retryable=True,
                )
            if resp.status_code >= 400:
                raise SearchProviderError(
                    f"Tavily client error ({resp.status_code}): {resp.text[:200]}",
                    status_code=resp.status_code,
                    retryable=False,
                )
            data = resp.json()

        results: list[SearchResult] = []
        for item in data.get("results", [])[:max_results]:
            url = item.get("url", "")
            if not url:
                continue
            results.append(
                SearchResult(
                    title=item.get("title") or url,
                    url=url,
                    snippet=item.get("content") or "",
                    published_date=item.get("published_date"),
                    domain=extract_domain(url),
                    raw_content=item.get("raw_content"),
                )
            )
        return results


class SerperSearchProvider(SearchProvider):
    name = "serper"

    def __init__(self, api_key: str, timeout: float = 12.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        if not self.api_key or self.api_key == "your_serper_api_key_here":
            raise SearchProviderError("Serper API key not configured", retryable=False)

        headers = {"X-API-KEY": self.api_key, "Content-Type": "application/json"}
        payload = {"q": query, "num": max_results}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://google.serper.dev/search", headers=headers, json=payload)
            if resp.status_code == 429:
                raise SearchProviderError("Serper rate limit (429)", status_code=429, retryable=True)
            if resp.status_code >= 500:
                raise SearchProviderError(
                    f"Serper upstream error ({resp.status_code})",
                    status_code=resp.status_code,
                    retryable=True,
                )
            if resp.status_code >= 400:
                raise SearchProviderError(
                    f"Serper client error ({resp.status_code})",
                    status_code=resp.status_code,
                    retryable=False,
                )
            data = resp.json()

        results: list[SearchResult] = []
        for item in data.get("organic", [])[:max_results]:
            url = item.get("link", "")
            if not url:
                continue
            results.append(
                SearchResult(
                    title=item.get("title") or url,
                    url=url,
                    snippet=item.get("snippet") or "",
                    published_date=item.get("date"),
                    domain=extract_domain(url),
                )
            )
        return results


class DemoSearchProvider(SearchProvider):
    name = "demo"

    def __init__(self, topic: str = "") -> None:
        self.topic = topic

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        fixtures = get_demo_pages_for_topic(self.topic or query)
        q_tokens = set(query.lower().split())

        def score(f) -> int:
            hay = (f.title + " " + f.snippet + " " + f.publisher).lower()
            return sum(1 for t in q_tokens if len(t) > 2 and t in hay)

        # Keep diverse ranking while ensuring every fixture can be surfaced
        ranked = sorted(fixtures, key=score, reverse=True)
        return [
            SearchResult(
                title=f.title,
                url=f.url,
                snippet=f.snippet,
                published_date=f.published_date,
                domain=extract_domain(f.url),
            )
            for f in ranked[:max_results]
        ]


async def search_with_resilience(
    query: str,
    topic: str,
    max_results: int = 8,
    demo_mode: bool = False,
    providers: list[SearchProvider] | None = None,
    max_retries: int = 2,
    base_delay: float = 0.5,
) -> tuple[list[SearchResult], str, list[str]]:
    """
    Execute search with exponential backoff, fallback provider switching, and Demo mode fallback.
    Returns (results, provider_used, warnings).
    """
    warnings: list[str] = []
    if demo_mode:
        demo = DemoSearchProvider(topic=topic)
        return await demo.search(query, max_results=max_results), "demo", warnings

    if providers is None:
        settings = get_settings()
        providers = []
        if settings.search_provider == "serper":
            if settings.serper_api_key and settings.serper_api_key != "your_serper_api_key_here":
                providers.append(SerperSearchProvider(settings.serper_api_key))
            if settings.tavily_api_key and settings.tavily_api_key != "your_tavily_api_key_here":
                providers.append(TavilySearchProvider(settings.tavily_api_key))
        else:
            if settings.tavily_api_key and settings.tavily_api_key != "your_tavily_api_key_here":
                providers.append(TavilySearchProvider(settings.tavily_api_key))
            if settings.serper_api_key and settings.serper_api_key != "your_serper_api_key_here":
                providers.append(SerperSearchProvider(settings.serper_api_key))
        providers.append(DemoSearchProvider(topic=topic))

    for provider in providers:
        if isinstance(provider, DemoSearchProvider):
            results = await provider.search(query, max_results=max_results)
            if warnings:
                warnings.append("Switched to Demo search provider after live provider failures.")
            return results, provider.name, warnings

        for attempt in range(max_retries + 1):
            try:
                results = await provider.search(query, max_results=max_results)
                return results, provider.name, warnings
            except (SearchProviderError, httpx.TimeoutException, httpx.RequestError) as exc:
                retryable = getattr(exc, "retryable", True)
                msg = f"{provider.name} search failed (attempt {attempt + 1}): {exc}"
                logger.warning(msg)
                if retryable and attempt < max_retries:
                    await asyncio.sleep(base_delay * (2**attempt))
                    continue
                warnings.append(f"{provider.name} failed ({exc}); switching to fallback provider.")
                break

    demo = DemoSearchProvider(topic=topic)
    warnings.append("All live search providers failed; fell back to Demo mode.")
    return await demo.search(query, max_results=max_results), "demo", warnings
