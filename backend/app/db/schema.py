SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS api_keys (
        id SERIAL PRIMARY KEY,
        key UUID UNIQUE NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        rate_limit INT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS request_logs (
        id BIGSERIAL PRIMARY KEY,
        api_key UUID NOT NULL,
        endpoint TEXT NOT NULL,
        method TEXT NOT NULL,
        status_code INT NOT NULL,
        response_time_ms INT NOT NULL,
        timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_request_logs_timestamp ON request_logs (timestamp);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_request_logs_api_key_timestamp
    ON request_logs (api_key, timestamp);
    """,
]
