from contextlib import asynccontextmanager

import httpx
import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import admin, proxy, stats
from app.core.config import get_settings
from app.core.jwt_util import verify_jwt_secret
from app.core.limiter import get_limiter
from app.db.pool import create_pool, init_schema


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    verify_jwt_secret(settings)

    pool = await create_pool(settings)
    await init_schema(pool)
    app.state.pool = pool

    app.state.redis = redis.from_url(settings.redis_url, decode_responses=True)
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.proxy_timeout_seconds),
        follow_redirects=True,
    )

    yield

    await app.state.http_client.aclose()
    await app.state.redis.close()
    await pool.close()


app = FastAPI(title="APIShield", lifespan=lifespan)

limiter = get_limiter()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Dashboard may run on 5173, 5174, or another Vite port — match localhost / 127.0.0.1 with any port.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(proxy.router, prefix="/proxy")
app.include_router(admin.router)
app.include_router(stats.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
