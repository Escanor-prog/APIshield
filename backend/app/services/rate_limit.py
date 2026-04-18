import time
import uuid

from redis.asyncio import Redis


WINDOW_MS = 60_000


async def sliding_window_allow(
    redis_client: Redis,
    api_key_str: str,
    limit_per_minute: int,
) -> tuple[bool, int | None]:
    """
    Returns (allowed, retry_after_seconds_or_none).
    Redis key: gateway:{api_key}:window
    """
    if limit_per_minute <= 0:
        return True, None

    key = f"gateway:{api_key_str}:window"
    now_ms = time.time() * 1000
    window_start = now_ms - WINDOW_MS

    await redis_client.zremrangebyscore(key, 0, window_start)
    count = await redis_client.zcard(key)

    if count >= limit_per_minute:
        oldest = await redis_client.zrange(key, 0, 0, withscores=True)
        if oldest:
            oldest_ms = float(oldest[0][1])
            retry_after = max(1, int((oldest_ms + WINDOW_MS - now_ms) / 1000) or 1)
        else:
            retry_after = 60
        return False, retry_after

    member = f"{now_ms}:{uuid.uuid4()}"
    await redis_client.zadd(key, {member: now_ms})
    await redis_client.expire(key, 120)
    return True, None
