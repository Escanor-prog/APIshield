from typing import Annotated
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.core.limiter import get_limiter
from app.deps import get_pool, require_admin

limiter = get_limiter()

router = APIRouter(prefix="/admin", tags=["admin"])


class CreateKeyBody(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    rate_limit: int = Field(ge=1, le=1_000_000)


def _mask_key(k: UUID) -> str:
    s = str(k)
    return s[:8] + "…" + s[-4:]


@router.post("/keys")
@limiter.limit("60/minute")
async def create_api_key(
    request: Request,
    body: CreateKeyBody,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    import uuid as uuid_mod

    key = uuid_mod.uuid4()
    row = await pool.fetchrow(
        """
        INSERT INTO api_keys (key, name, rate_limit)
        VALUES ($1, $2, $3)
        RETURNING id, key, name, rate_limit, is_active, created_at
        """,
        key,
        body.name,
        body.rate_limit,
    )
    return {
        "data": {
            "id": row["id"],
            "key": str(row["key"]),
            "name": row["name"],
            "rate_limit": row["rate_limit"],
            "is_active": row["is_active"],
            "created_at": row["created_at"].isoformat(),
        }
    }


@router.get("/keys")
@limiter.limit("120/minute")
async def list_api_keys(
    request: Request,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    rows = await pool.fetch(
        """
        SELECT id, key, name, is_active, rate_limit, created_at
        FROM api_keys
        ORDER BY id DESC
        """
    )
    items = []
    for r in rows:
        items.append(
            {
                "id": r["id"],
                "key_masked": _mask_key(r["key"]),
                "name": r["name"],
                "is_active": r["is_active"],
                "rate_limit": r["rate_limit"],
                "created_at": r["created_at"].isoformat(),
            }
        )
    return {"data": items}


@router.patch("/keys/{key_id}/block")
@limiter.limit("120/minute")
async def block_key(
    request: Request,
    key_id: int,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    row = await pool.fetchrow(
        """
        UPDATE api_keys SET is_active = FALSE WHERE id = $1
        RETURNING id, key, name, is_active, rate_limit, created_at
        """,
        key_id,
    )
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail={"error": "not_found"})
    return {
        "data": {
            "id": row["id"],
            "key_masked": _mask_key(row["key"]),
            "name": row["name"],
            "is_active": row["is_active"],
            "rate_limit": row["rate_limit"],
            "created_at": row["created_at"].isoformat(),
        }
    }


@router.patch("/keys/{key_id}/unblock")
@limiter.limit("120/minute")
async def unblock_key(
    request: Request,
    key_id: int,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    row = await pool.fetchrow(
        """
        UPDATE api_keys SET is_active = TRUE WHERE id = $1
        RETURNING id, key, name, is_active, rate_limit, created_at
        """,
        key_id,
    )
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail={"error": "not_found"})
    return {
        "data": {
            "id": row["id"],
            "key_masked": _mask_key(row["key"]),
            "name": row["name"],
            "is_active": row["is_active"],
            "rate_limit": row["rate_limit"],
            "created_at": row["created_at"].isoformat(),
        }
    }


@router.get("/alerts")
@limiter.limit("60/minute")
async def list_alerts(
    request: Request,
    _: Annotated[None, Depends(require_admin)],
    pool: Annotated[asyncpg.Pool, Depends(get_pool)],
):
    rows = await pool.fetch(
        """
        SELECT DISTINCT api_key
        FROM request_logs
        WHERE status_code = 429
          AND timestamp > NOW() - INTERVAL '10 minutes'
        ORDER BY api_key
        """
    )
    return {
        "data": {
            "keys_with_recent_429": [str(r["api_key"]) for r in rows],
        }
    }
