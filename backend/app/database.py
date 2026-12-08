from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from backend.app.config import get_settings
from backend.schemas.brief import (
    Brief,
    Claim,
    ErrorResponse,
    EvidencePage,
    RunRecord,
    TraceEvent,
)


class Database:
    """SQLite persistence for research runs, evidence store, claims, and trace events."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or get_settings().database_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    region TEXT,
                    time_range TEXT,
                    status TEXT NOT NULL,
                    demo_mode INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    brief_json TEXT,
                    error_json TEXT
                );

                CREATE TABLE IF NOT EXISTS evidence_pages (
                    page_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    title TEXT NOT NULL,
                    publisher TEXT NOT NULL,
                    published_date TEXT,
                    fetched_at TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    cleaned_text TEXT NOT NULL,
                    tier INTEGER NOT NULL,
                    tier_reason TEXT NOT NULL DEFAULT '',
                    recency_status TEXT NOT NULL DEFAULT 'unknown',
                    is_duplicate INTEGER NOT NULL DEFAULT 0,
                    duplicate_of TEXT,
                    status TEXT NOT NULL DEFAULT 'fetched',
                    error_reason TEXT,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS claims (
                    claim_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    page_id TEXT NOT NULL,
                    statement TEXT NOT NULL,
                    value TEXT NOT NULL,
                    unit TEXT NOT NULL DEFAULT '',
                    year_or_period TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    source_title TEXT NOT NULL,
                    publisher TEXT NOT NULL,
                    published_date TEXT,
                    supporting_quote TEXT NOT NULL,
                    tier INTEGER NOT NULL DEFAULT 2,
                    verification_status TEXT NOT NULL DEFAULT 'pending',
                    verification_details TEXT NOT NULL DEFAULT '',
                    entailment_status TEXT NOT NULL DEFAULT 'not_checked',
                    entailment_reason TEXT NOT NULL DEFAULT '',
                    conflict_group_id TEXT,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS trace_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    step TEXT NOT NULL,
                    tool_name TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    message TEXT NOT NULL,
                    duration_ms INTEGER,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    timestamp TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
                );
                """
            )

    def create_run(
        self,
        run_id: str,
        topic: str,
        region: str | None,
        time_range: str | None,
        demo_mode: bool,
        created_at: str,
        status: str = "running",
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (run_id, topic, region, time_range, status, demo_mode, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, topic, region, time_range, status, int(demo_mode), created_at),
            )

    def update_run_result(
        self,
        run_id: str,
        status: str,
        completed_at: str,
        brief: Brief | None = None,
        error: ErrorResponse | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET status = ?, completed_at = ?, brief_json = ?, error_json = ?
                WHERE run_id = ?
                """,
                (
                    status,
                    completed_at,
                    brief.model_dump_json() if brief else None,
                    error.model_dump_json() if error else None,
                    run_id,
                ),
            )

    def save_page(self, page: EvidencePage) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO evidence_pages (
                    page_id, run_id, url, domain, title, publisher, published_date,
                    fetched_at, content_hash, cleaned_text, tier, tier_reason,
                    recency_status, is_duplicate, duplicate_of, status, error_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    page.page_id,
                    page.run_id,
                    page.url,
                    page.domain,
                    page.title,
                    page.publisher,
                    page.published_date,
                    page.fetched_at,
                    page.content_hash,
                    page.cleaned_text,
                    page.tier,
                    page.tier_reason,
                    page.recency_status,
                    int(page.is_duplicate),
                    page.duplicate_of,
                    page.status,
                    page.error_reason,
                ),
            )

    def get_page(self, page_id: str) -> EvidencePage | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM evidence_pages WHERE page_id = ?", (page_id,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_page(row)

    def list_pages(self, run_id: str) -> list[EvidencePage]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evidence_pages WHERE run_id = ? ORDER BY fetched_at ASC",
                (run_id,),
            ).fetchall()
            return [self._row_to_page(r) for r in rows]

    def save_claim(self, claim: Claim) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO claims (
                    claim_id, run_id, page_id, statement, value, unit, year_or_period,
                    source_url, source_title, publisher, published_date, supporting_quote,
                    tier, verification_status, verification_details, entailment_status,
                    entailment_reason, conflict_group_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.claim_id,
                    claim.run_id,
                    claim.page_id,
                    claim.statement,
                    claim.value,
                    claim.unit,
                    claim.year_or_period,
                    claim.source_url,
                    claim.source_title,
                    claim.publisher,
                    claim.published_date,
                    claim.supporting_quote,
                    claim.tier,
                    claim.verification_status,
                    claim.verification_details,
                    claim.entailment_status,
                    claim.entailment_reason,
                    claim.conflict_group_id,
                ),
            )

    def get_claim(self, claim_id: str) -> Claim | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_claim(row)

    def list_claims(self, run_id: str) -> list[Claim]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM claims WHERE run_id = ? ORDER BY rowid ASC",
                (run_id,),
            ).fetchall()
            return [self._row_to_claim(r) for r in rows]

    def add_trace_event(self, event: TraceEvent) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO trace_events (
                    event_id, run_id, step, tool_name, status, message,
                    duration_ms, details_json, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.run_id,
                    event.step,
                    event.tool_name,
                    event.status,
                    event.message,
                    event.duration_ms,
                    json.dumps(event.details),
                    event.timestamp,
                ),
            )

    def list_trace_events(self, run_id: str) -> list[TraceEvent]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM trace_events WHERE run_id = ? ORDER BY seq ASC",
                (run_id,),
            ).fetchall()
            return [
                TraceEvent(
                    event_id=r["event_id"],
                    run_id=r["run_id"],
                    step=r["step"],
                    tool_name=r["tool_name"],
                    status=r["status"],
                    message=r["message"],
                    duration_ms=r["duration_ms"],
                    details=json.loads(r["details_json"] or "{}"),
                    timestamp=r["timestamp"],
                )
                for r in rows
            ]

    def get_run(self, run_id: str) -> RunRecord | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if not row:
                return None

        brief = (
            Brief.model_validate_json(row["brief_json"])
            if row["brief_json"]
            else None
        )
        error = (
            ErrorResponse.model_validate_json(row["error_json"])
            if row["error_json"]
            else None
        )
        return RunRecord(
            run_id=row["run_id"],
            topic=row["topic"],
            region=row["region"],
            time_range=row["time_range"],
            status=row["status"],
            demo_mode=bool(row["demo_mode"]),
            created_at=row["created_at"],
            completed_at=row["completed_at"],
            brief=brief,
            error=error,
            trace=self.list_trace_events(run_id),
            claims=self.list_claims(run_id),
            pages=self.list_pages(run_id),
        )

    def list_runs(self, limit: int = 50) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            items = []
            for r in rows:
                brief_data = json.loads(r["brief_json"]) if r["brief_json"] else None
                items.append(
                    {
                        "run_id": r["run_id"],
                        "topic": r["topic"],
                        "region": r["region"],
                        "time_range": r["time_range"],
                        "status": r["status"],
                        "demo_mode": bool(r["demo_mode"]),
                        "created_at": r["created_at"],
                        "completed_at": r["completed_at"],
                        "title": brief_data["title"] if brief_data else r["topic"],
                        "fact_check_summary": (
                            brief_data["fact_check_summary"] if brief_data else None
                        ),
                        "source_count": len(brief_data["sources"]) if brief_data else 0,
                    }
                )
            return items

    def delete_run(self, run_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
            return cur.rowcount > 0

    def clear_runs(self) -> int:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM runs")
            return cur.rowcount

    @staticmethod
    def _row_to_page(row: sqlite3.Row) -> EvidencePage:
        return EvidencePage(
            page_id=row["page_id"],
            run_id=row["run_id"],
            url=row["url"],
            domain=row["domain"],
            title=row["title"],
            publisher=row["publisher"],
            published_date=row["published_date"],
            fetched_at=row["fetched_at"],
            content_hash=row["content_hash"],
            cleaned_text=row["cleaned_text"],
            tier=row["tier"],
            tier_reason=row["tier_reason"],
            recency_status=row["recency_status"],
            is_duplicate=bool(row["is_duplicate"]),
            duplicate_of=row["duplicate_of"],
            status=row["status"],
            error_reason=row["error_reason"],
        )

    @staticmethod
    def _row_to_claim(row: sqlite3.Row) -> Claim:
        return Claim(
            claim_id=row["claim_id"],
            run_id=row["run_id"],
            page_id=row["page_id"],
            statement=row["statement"],
            value=row["value"],
            unit=row["unit"],
            year_or_period=row["year_or_period"],
            source_url=row["source_url"],
            source_title=row["source_title"],
            publisher=row["publisher"],
            published_date=row["published_date"],
            supporting_quote=row["supporting_quote"],
            tier=row["tier"],
            verification_status=row["verification_status"],
            verification_details=row["verification_details"],
            entailment_status=row["entailment_status"],
            entailment_reason=row["entailment_reason"],
            conflict_group_id=row["conflict_group_id"],
        )
