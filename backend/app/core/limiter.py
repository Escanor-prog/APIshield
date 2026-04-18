from functools import lru_cache

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings


@lru_cache
def get_limiter() -> Limiter:
    s = get_settings()
    return Limiter(
        key_func=get_remote_address,
        storage_uri=s.redis_url,
        default_limits=["300/minute"],
    )
