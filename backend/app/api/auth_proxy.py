from uuid import UUID

import asyncpg
from fastapi import HTTPException

from app.models.api_key import ApiKeyContext


async def fetch_api_key_context(
    pool: asyncpg.Pool,
    x_api_key: str | None,
) -> ApiKeyContext:
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail={"error": "unauthorized", "message": "Missing X-API-Key header"},
        )
    try:
        key_uuid = UUID(x_api_key.strip())
    except ValueError:
        raise HTTPException(
            status_code=401,
            detail={"error": "unauthorized", "message": "Invalid API key format"},
        )

    row = await pool.fetchrow(
        """
        SELECT id, key, is_active, rate_limit
        FROM api_keys
        WHERE key = $1
        """,
        key_uuid,
    )
    if row is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "unauthorized", "message": "Unknown API key"},
        )
    if not row["is_active"]:
        raise HTTPException(
            status_code=403,
            detail={"error": "forbidden", "message": "API key is blocked"},
        )
    return ApiKeyContext(
        id=row["id"],
        key=row["key"],
        rate_limit=row["rate_limit"],
    )
