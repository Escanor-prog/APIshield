from datetime import datetime, timedelta, timezone
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, Request

from app.core.limiter import get_limiter
from app.deps import get_pool, require_admin

limiter = get_limiter()

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/summary")
@limiter.limit("120/minute")
async def stats_summary(
    request: Request,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    total_row = await pool.fetchrow(
        """
        SELECT COUNT(*)::bigint AS total,
               SUM(CASE WHEN status_code >= 400 THEN 1 ELSE 0 END)::bigint AS errors
        FROM request_logs
        WHERE timestamp > NOW() - INTERVAL '24 hours'
        """
    )
    total = int(total_row["total"] or 0)
    errors = int(total_row["errors"] or 0)
    error_rate = (errors / total) if total > 0 else 0.0

    last_min = await pool.fetchval(
        """
        SELECT COUNT(*)::bigint FROM request_logs
        WHERE timestamp > NOW() - INTERVAL '1 minute'
        """
    )
    calls_per_minute = int(last_min or 0)

    return {
        "data": {
            "total_calls_24h": total,
            "error_rate": round(error_rate, 4),
            "calls_per_minute": calls_per_minute,
        }
    }


@router.get("/top-endpoints")
@limiter.limit("120/minute")
async def top_endpoints(
    request: Request,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    rows = await pool.fetch(
        """
        SELECT endpoint, COUNT(*)::bigint AS c
        FROM request_logs
        WHERE timestamp > NOW() - INTERVAL '24 hours'
        GROUP BY endpoint
        ORDER BY c DESC
        LIMIT 5
        """
    )
    return {
        "data": {
            "endpoints": [
                {"endpoint": r["endpoint"], "count": int(r["c"])} for r in rows
            ]
        }
    }


@router.get("/timeline")
@limiter.limit("120/minute")
async def stats_timeline(
    request: Request,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    rows = await pool.fetch(
        """
        SELECT date_trunc('minute', timestamp) AS bucket, COUNT(*)::bigint AS c
        FROM request_logs
        WHERE timestamp >= NOW() - INTERVAL '30 minutes'
        GROUP BY bucket
        ORDER BY bucket
        """
    )
    counts_by_minute: dict[datetime, int] = {}
    for r in rows:
        b = r["bucket"]
        if b.tzinfo is None:
            b = b.replace(tzinfo=timezone.utc)
        counts_by_minute[b.astimezone(timezone.utc)] = int(r["c"])

    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=30)
    start = start.replace(second=0, microsecond=0)

    points = []
    t = start
    while t <= now:
        points.append(
            {
                "t": t.isoformat(),
                "calls": counts_by_minute.get(t, 0),
            }
        )
        t += timedelta(minutes=1)

    return {"data": {"series": points}}
