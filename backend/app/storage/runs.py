"""MongoDB records for scan runs and their failure/detail rows."""

from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.reporting.runs import RunContext
from app.storage.base import BaseStore

log = logging.getLogger(__name__)

# Public detail kinds exposed by the dashboard and ops API.
DETAIL_KINDS = ("resolved", "failures", "no_logo", "unnormalized", "filtered", "validation", "attempts")

# Attempt rows are high-volume telemetry (one per outbound probe per package),
# so let MongoDB expire them instead of growing the collection forever.
ATTEMPT_TTL_SECONDS = 14 * 24 * 60 * 60

_SEARCH_FIELDS = {
    "resolved": ("norm_name", "slug"),
    "failures": ("norm_name", "raw_name", "slug_tried", "reason"),
    "no_logo": ("norm_name", "raw_name", "slug_tried", "reason"),
    "unnormalized": ("cleaned_name", "raw_name"),
    "filtered": ("raw_name", "cleaned_name", "norm_name"),
    "validation": ("url", "reason"),
    "attempts": ("package", "source", "url", "failure_reason"),
}

_MAX_LIST_LIMIT = 200
_MAX_DETAIL_LIMIT = 5000
_ATTEMPT_PREVIEW_LIMIT = 2000
_TOTAL_FIELDS = (
    "repo_count",
    "package_count",
    "resolved_count",
    "failed_count",
    "no_logo_expected_count",
    "unnormalized_count",
    "filtered_count",
    "validation_failure_count",
)

_SECRET_PATTERN = re.compile(
    r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{16,})"
)
_SECRET_QUERY_PATTERN = re.compile(r"(?i)\b(token|access_token|password|secret)=([^&\s]+)")


def _redact(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    value = _SECRET_PATTERN.sub("[redacted]", value)
    return _SECRET_QUERY_PATTERN.sub(r"\1=[redacted]", value)


def _as_timestamp(value: Any) -> float:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return 0.0
    return 0.0


def _normalize_timestamps(doc: dict[str, Any]) -> dict[str, Any]:
    """Mongo returns naive UTC datetimes; make them explicit for API clients."""
    for field in ("started_at", "finished_at"):
        value = doc.get(field)
        if isinstance(value, datetime) and value.tzinfo is None:
            doc[field] = value.replace(tzinfo=timezone.utc)
    return doc


def _public_run(doc: dict[str, Any]) -> dict[str, Any]:
    """Strip request params and anything token-like before exposing a run."""
    _normalize_timestamps(doc)
    doc.pop("params", None)
    for key in list(doc):
        lowered = key.lower()
        if any(part in lowered for part in ("token", "password", "secret", "authorization")):
            doc.pop(key, None)
    if "error" in doc:
        doc["error"] = _redact(doc["error"])
    return doc


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    public = {key: _redact(value) for key, value in row.items()}
    # Manifest paths can contain owner/repo names; keep only the filename.
    origin = public.get("origin_path")
    if isinstance(origin, str) and origin:
        public["origin_path"] = origin.replace("\\", "/").rsplit("/", 1)[-1]
    return public


class RunStore(BaseStore):
    """Persist one run summary plus its detail rows for the ops dashboard."""

    MAX_MEM_RUNS = 100
    MAX_MEM_DETAILS = 50

    def __init__(self, db: AsyncIOMotorDatabase):
        super().__init__(db)
        self.runs = db["runs"]
        self.resolved = db["run_resolved"]
        self.failures = db["run_failures"]
        self.unnormalized = db["run_unnormalized"]
        self.filtered = db["run_filtered"]
        self.validation = db["run_validation"]
        self.no_logo = db["run_no_logo"]
        self.attempts = db["run_attempts"]
        self._indexes_ready = False
        self._mem_runs: dict[str, dict] = {}
        self._mem_details: dict[str, dict[str, list[dict]]] = {}

    def _remember_run(self, run_id: str, doc: dict) -> dict:
        """Store a run doc in the bounded in-memory LRU cache."""
        return self._lru_set(self._mem_runs, run_id, doc, self.MAX_MEM_RUNS)

    def _remember_details(self, run_id: str, details: dict[str, list[dict]]) -> dict[str, list[dict]]:
        """Store run details in the bounded in-memory LRU cache."""
        return self._lru_set(self._mem_details, run_id, details, self.MAX_MEM_DETAILS)

    async def ensure_indexes(self):
        if self._indexes_ready or not self._db_available:
            return
        try:
            await self.runs.create_index("run_id", unique=True)
            await self.runs.create_index([("username", 1), ("started_at", -1)])
            await self.failures.create_index("run_id")
            await self.failures.create_index([("username", 1), ("norm_name", 1)])
            await self.unnormalized.create_index("run_id")
            await self.unnormalized.create_index([("username", 1), ("cleaned_name", 1)])
            await self.resolved.create_index("run_id")
            await self.filtered.create_index("run_id")
            await self.validation.create_index("run_id")
            await self.no_logo.create_index("run_id")
            await self.no_logo.create_index([("username", 1), ("norm_name", 1)])
            await self.attempts.create_index("run_id")
            await self.attempts.create_index([("username", 1), ("package", 1)])
            await self.attempts.create_index(
                "created_at",
                expireAfterSeconds=ATTEMPT_TTL_SECONDS,
                name="idx_run_attempts_ttl",
            )
            self._mark_db_ok()
            self._indexes_ready = True
        except Exception as e:
            self._warn_db(e)

    async def start_run(self, run: RunContext, params: Optional[dict] = None):
        doc = {
            "run_id": run.run_id,
            "username": run.username,
            "started_at": run.started_at,
            "finished_at": None,
            "status": "running",
            "params": params or {},
        }
        self._remember_run(run.run_id, doc)
        await self.ensure_indexes()
        await self._upsert_run(doc)

    async def finish_run(
        self,
        run: RunContext,
        summary: dict[str, Any],
        *,
        resolved: Iterable[dict] = (),
        failures: Iterable[dict] = (),
        no_logo: Iterable[dict] = (),
        unnormalized: Iterable[dict] = (),
        filtered: Iterable[dict] = (),
        validation: Iterable[dict] = (),
        attempts: Iterable[dict] = (),
    ):
        doc = {
            **summary,
            "run_id": run.run_id,
            "username": run.username,
            "started_at": run.started_at,
        }
        self._remember_run(run.run_id, doc)
        await self.ensure_indexes()
        await self._upsert_run(doc)

        details = {
            "resolved": list(resolved),
            "failures": list(failures),
            "no_logo": list(no_logo),
            "unnormalized": list(unnormalized),
            "filtered": list(filtered),
            "validation": list(validation),
            "attempts": list(attempts),
        }
        self._remember_details(run.run_id, details)
        for kind, rows in details.items():
            await self._insert_details(kind, run, rows)

    def _build_summary_payload(
        self,
        total_runs: int,
        statuses: dict[str, int],
        totals: dict[str, int],
        users: Iterable[dict[str, Any]],
        recent: list[dict[str, Any]],
    ) -> dict[str, Any]:
        attempts = totals["resolved_count"] + totals["failed_count"]
        return {
            "generated_at": datetime.now(timezone.utc),
            "runs": {
                "total": total_runs,
                "completed": statuses.get("completed", 0),
                "failed": statuses.get("failed", 0),
                "cancelled": statuses.get("cancelled", 0),
                "running": statuses.get("running", 0),
            },
            "totals": totals,
            "rates": {
                "resolved": self._rate(totals["resolved_count"], attempts),
                "failed": self._rate(totals["failed_count"], attempts),
            },
            "users": sorted(
                users,
                key=lambda item: _as_timestamp(item["last_started_at"]),
                reverse=True,
            ),
            "recent": recent,
        }

    async def get_summary(self) -> dict[str, Any]:
        """Aggregate counts for the overview page, Mongo-first with memory fallback."""
        if self._db_available and hasattr(self.runs, "aggregate"):
            try:
                pipeline = [
                    {
                        "$facet": {
                            "statuses": [
                                {"$group": {"_id": "$status", "count": {"$sum": 1}}}
                            ],
                            "totals": [
                                {
                                    "$group": {
                                        "_id": None,
                                        "total_runs": {"$sum": 1},
                                        **{
                                            field: {"$sum": {"$ifNull": [f"${field}", 0]}}
                                            for field in _TOTAL_FIELDS
                                        },
                                    }
                                }
                            ],
                            "users": [
                                {
                                    "$group": {
                                        "_id": "$username",
                                        "runs": {"$sum": 1},
                                        "last_started_at": {"$max": "$started_at"},
                                    }
                                },
                                {"$sort": {"last_started_at": -1}},
                            ],
                        }
                    }
                ]
                cursor = self.runs.aggregate(pipeline)
                agg_list = await cursor.to_list(1)
                if agg_list:
                    data = agg_list[0]
                    statuses_map = {item["_id"] or "unknown": item["count"] for item in data.get("statuses", [])}
                    totals_row = data.get("totals", [{}])[0] if data.get("totals") else {}
                    totals = {field: int(totals_row.get(field, 0)) for field in _TOTAL_FIELDS}
                    total_runs = int(totals_row.get("total_runs", 0))
                    users_list = [
                        {"username": u["_id"] or "unknown", "runs": u["runs"], "last_started_at": u["last_started_at"]}
                        for u in data.get("users", [])
                    ]
                    recent_cursor = self.runs.find({}, {"_id": 0}).sort("started_at", -1).limit(15)
                    recent_runs = [_public_run(doc) for doc in await recent_cursor.to_list(15)]
                    self._mark_db_ok()
                    return self._build_summary_payload(
                        total_runs, statuses_map, totals, users_list, recent_runs
                    )
            except Exception as e:
                self._warn_db(e)

        runs = [_public_run(dict(doc)) for doc in self._mem_runs.values()]
        runs.sort(key=lambda doc: _as_timestamp(doc.get("started_at")), reverse=True)

        statuses = Counter((doc.get("status") or "unknown") for doc in runs)
        totals = {field: sum(int(doc.get(field) or 0) for doc in runs) for field in _TOTAL_FIELDS}

        users: dict[str, dict[str, Any]] = {}
        for doc in runs:
            username = doc.get("username") or "unknown"
            entry = users.setdefault(username, {"username": username, "runs": 0, "last_started_at": None})
            entry["runs"] += 1
            started = doc.get("started_at")
            if entry["last_started_at"] is None or _as_timestamp(started) > _as_timestamp(entry["last_started_at"]):
                entry["last_started_at"] = started

        return self._build_summary_payload(
            len(runs), statuses, totals, users.values(), runs[:15]
        )

    async def list_runs(self, username: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), _MAX_LIST_LIMIT))
        username = (username or "").strip().lower() or None

        if self._db_available:
            query = {"username": username} if username else {}
            try:
                cursor = self.runs.find(query, {"_id": 0}).sort("started_at", -1).limit(limit)
                docs = await cursor.to_list(None)
                self._mark_db_ok()
                return [_public_run(doc) for doc in docs]
            except Exception as e:
                self._warn_db(e)

        runs = [
            dict(doc)
            for doc in self._mem_runs.values()
            if not username or doc.get("username") == username
        ]
        runs.sort(key=lambda doc: _as_timestamp(doc.get("started_at")), reverse=True)
        return [_public_run(doc) for doc in runs[:limit]]

    async def get_run(self, run_id: str) -> Optional[dict[str, Any]]:
        if self._db_available:
            try:
                doc = await self.runs.find_one({"run_id": run_id}, {"_id": 0})
                self._mark_db_ok()
                if doc:
                    return _public_run(doc)
            except Exception as e:
                self._warn_db(e)

        doc = self._mem_runs.get(run_id)
        return _public_run(dict(doc)) if doc else None

    async def get_details(
        self, run_id: str, *, attempt_limit: int = _ATTEMPT_PREVIEW_LIMIT
    ) -> dict[str, list[dict]]:
        memory = self._memory_details(run_id)
        if len(memory.get("attempts", [])) > attempt_limit:
            memory["attempts"] = memory["attempts"][:attempt_limit]

        if not self._db_available:
            return memory

        async def _fetch_kind(kind: str) -> tuple[str, list[dict]]:
            collection = getattr(self, kind)
            cursor = collection.find({"run_id": run_id}, {"_id": 0})
            # Attempt rows are much denser than the other detail kinds. Keep the
            # run payload browsable; the full set is available via CSV export
            # and the /details/{kind} endpoint.
            if kind == "attempts":
                cursor = cursor.limit(attempt_limit)
            return kind, [_public_row(row) for row in await cursor.to_list(None)]

        try:
            pairs = await asyncio.gather(*(_fetch_kind(kind) for kind in DETAIL_KINDS))
            details = dict(pairs)
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
            return memory

        # Supplement anything missing from Mongo with rows still held in memory.
        for kind, rows in memory.items():
            if not details.get(kind) and rows:
                details[kind] = rows
        return details

    async def list_detail(
        self,
        kind: str,
        *,
        username: Optional[str] = None,
        run_id: Optional[str] = None,
        limit: int = 2000,
    ) -> list[dict[str, Any]]:
        if kind not in DETAIL_KINDS:
            raise ValueError(f"Unknown detail kind: {kind}")
        limit = max(1, min(int(limit), _MAX_DETAIL_LIMIT))
        username = (username or "").strip().lower() or None

        if self._db_available:
            query: dict[str, Any] = {}
            if username:
                query["username"] = username
            if run_id:
                query["run_id"] = run_id
            try:
                collection = getattr(self, kind)
                cursor = collection.find(query, {"_id": 0})
                if kind == "attempts":
                    # Preserve resolution order: package A's attempts, then B's.
                    cursor = cursor.sort("_id", 1).limit(limit)
                else:
                    cursor = cursor.sort("count", -1).limit(limit)
                rows = await cursor.to_list(None)
                self._mark_db_ok()
                return [_public_row(row) for row in rows]
            except Exception as e:
                self._warn_db(e)

        rows = self._memory_detail_rows(kind)
        if username:
            rows = [row for row in rows if row.get("username") == username]
        if run_id:
            rows = [row for row in rows if row.get("run_id") == run_id]
        if kind != "attempts":
            rows.sort(key=lambda row: int(row.get("count") or 0), reverse=True)
        return [_public_row(row) for row in rows[:limit]]

    async def search(self, query: str, limit: int = 100) -> list[dict[str, Any]]:
        query = (query or "").strip()
        if not query or len(query) > 100:
            return []
        limit = max(1, min(int(limit), _MAX_LIST_LIMIT))
        pattern = re.escape(query)

        if self._db_available:
            async def _search_kind(kind: str) -> list[dict[str, Any]]:
                fields = _SEARCH_FIELDS[kind]
                collection = getattr(self, kind)
                cursor = collection.find(
                    {"$or": [{field: {"$regex": pattern, "$options": "i"}} for field in fields]},
                    {"_id": 0},
                ).sort("count", -1).limit(limit)
                return [_public_row({**row, "kind": kind}) for row in await cursor.to_list(None)]

            try:
                batches = await asyncio.gather(*(_search_kind(kind) for kind in DETAIL_KINDS))
                results = [row for batch in batches for row in batch]
                self._mark_db_ok()
                results.sort(key=lambda row: int(row.get("count") or 0), reverse=True)
                return results[:limit]
            except Exception as e:
                self._warn_db(e)

        needle = query.casefold()
        results = []
        for kind in DETAIL_KINDS:
            fields = _SEARCH_FIELDS[kind]
            for row in self._memory_detail_rows(kind):
                if any(needle in str(row.get(field, "")).casefold() for field in fields):
                    results.append(_public_row({**row, "kind": kind}))
        results.sort(key=lambda row: int(row.get("count") or 0), reverse=True)
        return results[:limit]

    def _memory_details(self, run_id: str) -> dict[str, list[dict]]:
        stored = self._mem_details.get(run_id) or {}
        return {
            kind: [_public_row(dict(row)) for row in stored.get(kind, [])]
            for kind in DETAIL_KINDS
        }

    def _memory_detail_rows(self, kind: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for run_id, stored in self._mem_details.items():
            run = self._mem_runs.get(run_id, {})
            for row in stored.get(kind, []):
                rows.append({**row, "run_id": run_id, "username": run.get("username", "")})
        return rows

    @staticmethod
    def _rate(part: int, total: int) -> float:
        return round(part / total, 4) if total else 0.0

    async def _upsert_run(self, doc: dict):
        if not self._db_available:
            return
        try:
            await self.runs.update_one(
                {"run_id": doc["run_id"]},
                {"$set": doc},
                upsert=True,
            )
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)

    async def _insert_details(self, kind: str, run: RunContext, rows: list[dict]):
        if not self._db_available:
            return
        collection = getattr(self, kind)
        created_at = datetime.now(timezone.utc)
        docs = [
            {
                **row,
                "run_id": run.run_id,
                "username": run.username,
                **({"created_at": created_at} if kind == "attempts" else {}),
            }
            for row in rows
        ]
        try:
            await collection.delete_many({"run_id": run.run_id})
            if docs:
                await collection.insert_many(docs)
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
