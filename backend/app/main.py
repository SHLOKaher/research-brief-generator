from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sse_starlette.sse import EventSourceResponse

from backend.agent.orchestrator import ResearchAgentOrchestrator, reverify_and_recompose, validate_topic
from backend.app.config import get_settings
from backend.app.database import Database
from backend.app.export import brief_to_markdown, render_brief_pdf
from backend.schemas.brief import BriefRequest, ErrorResponse, TraceEvent

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
)
logger = logging.getLogger("research_brief.api")

app = FastAPI(
    title="Research Brief Generator API",
    version="1.0.0",
    description="Fact-checked, citation-grounded one-page market brief generator.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = Database()
orchestrator = ResearchAgentOrchestrator(db)

# In-memory pub/sub queues for live SSE streaming per run_id
_run_queues: dict[str, list[asyncio.Queue]] = {}
_active_tasks: dict[str, asyncio.Task] = {}


def _publish_event(run_id: str, payload: dict) -> None:
    for q in _run_queues.get(run_id, []):
        q.put_nowait(payload)


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "code" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    err = ErrorResponse(code=f"HTTP_{exc.status_code}", message=str(exc.detail))
    return JSONResponse(status_code=exc.status_code, content=err.model_dump())


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception")
    err = ErrorResponse(
        code="INTERNAL_ERROR",
        message="An unexpected server error occurred. Please retry.",
        details={},
    )
    return JSONResponse(status_code=500, content=err.model_dump())


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "demo_mode": settings.effective_demo_mode,
        "gemini_configured": bool(
            settings.gemini_api_key and settings.gemini_api_key != "your_gemini_api_key_here"
        ),
        "search_provider": settings.search_provider,
        "model": settings.gemini_model,
    }


@app.post("/api/briefs")
async def create_brief(req: BriefRequest) -> dict:
    clarification = validate_topic(req.topic)
    if clarification:
        err = ErrorResponse(
            code="TOPIC_TOO_VAGUE",
            message=clarification,
            details={"topic": req.topic},
        )
        raise HTTPException(status_code=400, detail=err.model_dump())

    run_id = f"run_{uuid.uuid4().hex[:12]}"
    demo_mode = req.demo_mode if req.demo_mode is not None else settings.effective_demo_mode
    created_at = datetime.now(timezone.utc).isoformat()
    db.create_run(
        run_id=run_id,
        topic=req.topic.strip(),
        region=req.region,
        time_range=req.time_range,
        demo_mode=demo_mode,
        created_at=created_at,
        status="running",
    )

    async def _runner() -> None:
        def on_event(evt: TraceEvent) -> None:
            _publish_event(run_id, {"type": "trace", "event": evt.model_dump()})

        brief = await orchestrator.run(
            run_id=run_id,
            topic=req.topic.strip(),
            region=req.region,
            time_range=req.time_range,
            max_sources=req.max_sources,
            force_demo=demo_mode,
            on_event=on_event,
        )
        run_record = db.get_run(run_id)
        _publish_event(
            run_id,
            {
                "type": "done",
                "status": run_record.status if run_record else "failed",
                "has_brief": brief is not None,
                "error": run_record.error.model_dump() if (run_record and run_record.error) else None,
            },
        )

    _active_tasks[run_id] = asyncio.create_task(_runner())
    return {
        "run_id": run_id,
        "status": "running",
        "demo_mode": demo_mode,
        "stream_url": f"/api/briefs/{run_id}/stream",
    }


@app.get("/api/briefs/{run_id}/stream")
async def stream_brief_events(run_id: str, request: Request) -> EventSourceResponse:
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(code="NOT_FOUND", message=f"Run '{run_id}' not found").model_dump(),
        )

    queue: asyncio.Queue = asyncio.Queue()
    _run_queues.setdefault(run_id, []).append(queue)

    async def event_generator() -> AsyncGenerator[dict, None]:
        try:
            # Replay existing trace events first so late subscribers never miss anything
            sent_ids: set[str] = set()
            for evt in db.list_trace_events(run_id):
                sent_ids.add(evt.event_id)
                yield {"event": "trace", "data": json.dumps(evt.model_dump())}

            latest = db.get_run(run_id)
            if latest and latest.status in ("completed", "failed", "clarification_needed"):
                yield {
                    "event": "done",
                    "data": json.dumps(
                        {
                            "type": "done",
                            "status": latest.status,
                            "has_brief": latest.brief is not None,
                            "error": latest.error.model_dump() if latest.error else None,
                        }
                    ),
                }
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    continue

                if msg.get("type") == "trace":
                    evt_data = msg["event"]
                    if evt_data["event_id"] in sent_ids:
                        continue
                    sent_ids.add(evt_data["event_id"])
                    yield {"event": "trace", "data": json.dumps(evt_data)}
                elif msg.get("type") == "done":
                    yield {"event": "done", "data": json.dumps(msg)}
                    break
        finally:
            if run_id in _run_queues and queue in _run_queues[run_id]:
                _run_queues[run_id].remove(queue)

    return EventSourceResponse(event_generator())


@app.get("/api/briefs")
async def list_briefs() -> dict:
    return {"items": db.list_runs()}


@app.delete("/api/briefs")
async def clear_briefs() -> dict:
    for task in list(_active_tasks.values()):
        if not task.done():
            task.cancel()
    _active_tasks.clear()
    deleted_count = db.clear_runs()
    return {"deleted_count": deleted_count}


@app.delete("/api/briefs/{run_id}")
async def delete_brief(run_id: str) -> dict:
    task = _active_tasks.pop(run_id, None)
    if task and not task.done():
        task.cancel()
    deleted = db.delete_run(run_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(code="NOT_FOUND", message=f"Run '{run_id}' not found").model_dump(),
        )
    return {"deleted": True, "run_id": run_id}


@app.get("/api/briefs/{run_id}")
async def get_brief(run_id: str) -> dict:
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(code="NOT_FOUND", message=f"Run '{run_id}' not found").model_dump(),
        )
    return run.model_dump()


@app.get("/api/briefs/{run_id}/claims")
async def get_brief_claims(run_id: str) -> dict:
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(code="NOT_FOUND", message=f"Run '{run_id}' not found").model_dump(),
        )
    pages_by_id = {p.page_id: p for p in run.pages}
    enriched = []
    for c in run.claims:
        pg = pages_by_id.get(c.page_id)
        enriched.append(
            {
                **c.model_dump(),
                "evidence_excerpt": pg.cleaned_text if pg else "",
                "recency_status": pg.recency_status if pg else "unknown",
            }
        )
    return {"run_id": run_id, "claims": enriched}


@app.post("/api/briefs/{run_id}/reverify")
async def reverify_run(run_id: str) -> dict:
    """Re-run deterministic verification on ledger claims and re-compose the Brief."""
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(code="NOT_FOUND", message=f"Run '{run_id}' not found").model_dump(),
        )
    brief = await reverify_and_recompose(run_id, db)
    return {"run_id": run_id, "brief": brief.model_dump()}


@app.get("/api/briefs/{run_id}/export")
async def export_brief(
    run_id: str,
    format: str = Query(default="json", pattern="^(pdf|md|json)$"),
) -> Response:
    run = db.get_run(run_id)
    if run is None or run.brief is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(
                code="BRIEF_NOT_READY",
                message=f"Brief for run '{run_id}' is not available",
            ).model_dump(),
        )

    safe_slug = "".join(ch if ch.isalnum() else "-" for ch in run.topic.lower()).strip("-")[:48] or "brief"
    if format == "json":
        return Response(
            content=run.brief.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.json"'},
        )
    if format == "md":
        md = brief_to_markdown(run.brief)
        return Response(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.md"'},
        )
    if format == "pdf":
        pdf_bytes = await render_brief_pdf(run.brief)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported format")
