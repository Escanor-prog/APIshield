import base64
import json
import time

import httpx
from fastapi import APIRouter, Header, Request, Response
from redis.asyncio import Redis

from app.api.auth_proxy import fetch_api_key_context
from app.core.config import Settings, get_settings
from app.deps import get_pool
from app.services.logging_async import schedule_request_log
from app.services.rate_limit import sliding_window_allow

router = APIRouter(tags=["proxy"])

HOP_BY_HOP_REQUEST = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}

HOP_BY_HOP_RESPONSE = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "content-encoding",
}

CACHE_TTL_SECONDS = 30


def _filter_request_headers(request: Request) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in request.headers.items():
        if k.lower() in HOP_BY_HOP_REQUEST:
            continue
        out[k] = v
    return out


def _filter_response_headers(headers: httpx.Headers) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in headers.items():
        if k.lower() in HOP_BY_HOP_RESPONSE:
            continue
        out[k] = v
    return out


def _build_upstream_url(base: str, path: str) -> str:
    b = base.rstrip("/")
    p = (path or "").lstrip("/")
    if p:
        return f"{b}/{p}"
    return b


def _cache_key(api_key_str: str, path_with_query: str) -> str:
    return f"cache:{api_key_str}:{path_with_query}"


async def _forward(
    request: Request,
    client: httpx.AsyncClient,
    upstream_url: str,
    gateway_path_for_log: str,
    ctx,
    pool,
    redis_client: Redis,
    settings: Settings,
    use_cache: bool,
) -> Response:
    start = time.perf_counter()
    api_key_str = str(ctx.key)

    allowed, retry_after = await sliding_window_allow(
        redis_client, api_key_str, ctx.rate_limit
    )
    if not allowed:
        schedule_request_log(
            pool,
            ctx.key,
            gateway_path_for_log,
            request.method,
            429,
            int((time.perf_counter() - start) * 1000),
        )
        headers = {"Retry-After": str(retry_after or 60)}
        return Response(
            content=json.dumps(
                {"error": "rate_limit_exceeded", "retry_after": retry_after}
            ).encode(),
            status_code=429,
            media_type="application/json",
            headers=headers,
        )

    path_with_query = request.url.path
    if request.url.query:
        path_with_query = f"{request.url.path}?{request.url.query}"

    if (
        use_cache
        and request.method.upper() == "GET"
    ):
        ck = _cache_key(api_key_str, path_with_query)
        cached_raw = await redis_client.get(ck)
        if cached_raw:
            data = json.loads(cached_raw)
            body = base64.b64decode(data["body_b64"])
            resp_headers = dict(data.get("headers") or {})
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            schedule_request_log(
                pool,
                ctx.key,
                gateway_path_for_log,
                request.method,
                int(data["status"]),
                elapsed_ms,
            )
            return Response(
                content=body,
                status_code=int(data["status"]),
                headers=resp_headers,
            )

    body = await request.body()
    req_headers = _filter_request_headers(request)
    parsed = httpx.URL(upstream_url)
    req_headers["Host"] = parsed.host or ""

    try:
        upstream_resp = await client.request(
            request.method,
            upstream_url,
            headers=req_headers,
            content=body if body else None,
            follow_redirects=True,
        )
    except httpx.RequestError:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        schedule_request_log(
            pool,
            ctx.key,
            gateway_path_for_log,
            request.method,
            502,
            elapsed_ms,
        )
        return Response(
            content=json.dumps({"error": "upstream_unreachable"}).encode(),
            status_code=502,
            media_type="application/json",
        )

    resp_body = upstream_resp.content
    out_headers = _filter_response_headers(upstream_resp.headers)
    status_code = upstream_resp.status_code
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    schedule_request_log(
        pool,
        ctx.key,
        gateway_path_for_log,
        request.method,
        status_code,
        elapsed_ms,
    )

    if (
        use_cache
        and request.method.upper() == "GET"
        and 200 <= status_code < 300
    ):
        ck = _cache_key(api_key_str, path_with_query)
        payload = {
            "status": status_code,
            "body_b64": base64.b64encode(resp_body).decode("ascii"),
            "headers": {
                k: v
                for k, v in out_headers.items()
                if k.lower() == "content-type"
            },
        }
        await redis_client.setex(ck, CACHE_TTL_SECONDS, json.dumps(payload))

    return Response(
        content=resp_body,
        status_code=status_code,
        headers=out_headers,
    )


PROXY_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


@router.api_route("", methods=PROXY_METHODS)
async def proxy_root(
    request: Request,
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> Response:
    pool = await get_pool(request)
    redis_client: Redis = request.app.state.redis
    client: httpx.AsyncClient = request.app.state.http_client
    settings = get_settings()
    ctx = await fetch_api_key_context(pool, x_api_key)

    upstream_url = _build_upstream_url(settings.target_api_url, "")
    gateway_path = str(request.url.path)

    return await _forward(
        request,
        client,
        upstream_url,
        gateway_path,
        ctx,
        pool,
        redis_client,
        settings,
        use_cache=True,
    )


@router.api_route(
    "/weather/{path:path}",
    methods=PROXY_METHODS,
)
async def proxy_weather(
    request: Request,
    path: str,
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> Response:
    pool = await get_pool(request)
    redis_client: Redis = request.app.state.redis
    client: httpx.AsyncClient = request.app.state.http_client
    settings = get_settings()
    ctx = await fetch_api_key_context(pool, x_api_key)

    base = settings.weather_api_base
    upstream_url = _build_upstream_url(base, path)
    gateway_path = str(request.url.path)

    return await _forward(
        request,
        client,
        upstream_url,
        gateway_path,
        ctx,
        pool,
        redis_client,
        settings,
        use_cache=True,
    )


@router.api_route(
    "/jokes/{path:path}",
    methods=PROXY_METHODS,
)
async def proxy_jokes(
    request: Request,
    path: str,
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> Response:
    pool = await get_pool(request)
    redis_client: Redis = request.app.state.redis
    client: httpx.AsyncClient = request.app.state.http_client
    settings = get_settings()
    ctx = await fetch_api_key_context(pool, x_api_key)

    base = settings.jokes_api_base
    upstream_url = _build_upstream_url(base, path)
    gateway_path = str(request.url.path)

    return await _forward(
        request,
        client,
        upstream_url,
        gateway_path,
        ctx,
        pool,
        redis_client,
        settings,
        use_cache=True,
    )


@router.api_route(
    "/{path:path}",
    methods=PROXY_METHODS,
)
async def proxy_generic(
    request: Request,
    path: str,
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> Response:
    pool = await get_pool(request)
    redis_client: Redis = request.app.state.redis
    client: httpx.AsyncClient = request.app.state.http_client
    settings = get_settings()
    ctx = await fetch_api_key_context(pool, x_api_key)

    base = settings.target_api_url
    upstream_url = _build_upstream_url(base, path)
    gateway_path = str(request.url.path)

    return await _forward(
        request,
        client,
        upstream_url,
        gateway_path,
        ctx,
        pool,
        redis_client,
        settings,
        use_cache=True,
    )
