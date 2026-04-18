import asyncio
import logging
from uuid import UUID

import asyncpg

logger = logging.getLogger(__name__)


async def insert_request_log(
    pool: asyncpg.Pool,
    api_key: UUID,
    endpoint: str,
    method: str,
    status_code: int,
    response_time_ms: int,
) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO request_logs (api_key, endpoint, method, status_code, response_time_ms)
            VALUES ($1, $2, $3, $4, $5)
            """,
            api_key,
            endpoint,
            method,
            status_code,
            response_time_ms,
        )


def schedule_request_log(
    pool: asyncpg.Pool,
    api_key: UUID,
    endpoint: str,
    method: str,
    status_code: int,
    response_time_ms: int,
) -> None:
    async def _run() -> None:
        try:
            await insert_request_log(
                pool, api_key, endpoint, method, status_code, response_time_ms
            )
        except Exception:
            logger.exception("Failed to insert request log")

    asyncio.create_task(_run())
