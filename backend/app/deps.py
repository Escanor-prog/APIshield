from typing import Annotated

import asyncpg
from fastapi import Header, HTTPException, Request
from redis.asyncio import Redis

from app.core.config import get_settings


async def get_pool(request: Request) -> asyncpg.Pool:
    pool = getattr(request.app.state, "pool", None)
    if pool is None:
        raise HTTPException(status_code=500, detail={"error": "database not configured"})
    return pool


async def get_redis(request: Request) -> Redis:
    r = getattr(request.app.state, "redis", None)
    if r is None:
        raise HTTPException(status_code=500, detail={"error": "redis not configured"})
    return r


async def require_admin(
    x_admin_key: str | None = Header(None, alias="X-Admin-Key"),
) -> None:
    s = get_settings()
    if not x_admin_key or x_admin_key != s.admin_api_key:
        raise HTTPException(
            status_code=401,
            detail={"error": "unauthorized", "message": "Invalid or missing X-Admin-Key"},
        )


PoolDep = Annotated[asyncpg.Pool, get_pool]
RedisDep = Annotated[Redis, get_redis]
