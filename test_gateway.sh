#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${GATEWAY_URL:-http://localhost:8000}"
ADMIN_KEY="${ADMIN_API_KEY:-dev-admin-key}"

pretty_json() {
  if command -v jq >/dev/null 2>&1; then
    jq .
  else
    python3 -m json.tool
  fi
}

echo "== Health"
curl -sf "${BASE_URL}/health" | pretty_json

echo "== Create API key (rate_limit=5 for quick 429)"
CREATE_JSON=$(curl -sf -X POST "${BASE_URL}/admin/keys" \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: ${ADMIN_KEY}" \
  -d '{"name":"test-script","rate_limit":5}')
echo "${CREATE_JSON}" | pretty_json

API_KEY=$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['data']['key'])" "${CREATE_JSON}")
if [[ -z "${API_KEY}" || "${API_KEY}" == "null" ]]; then
  echo "Failed to obtain API key" >&2
  exit 1
fi

echo "== 10 proxied GETs (weather)"
for i in $(seq 1 10); do
  code=$(curl -s -o /tmp/apishield_body -w "%{http_code}" \
    -H "X-API-Key: ${API_KEY}" \
    "${BASE_URL}/proxy/weather/London?format=3" || true)
  echo "req ${i}: HTTP ${code}"
done

echo "== Burst to trigger rate limit (429)"
for i in $(seq 1 15); do
  code=$(curl -s -o /dev/null -w "%{http_code}" \
    -H "X-API-Key: ${API_KEY}" \
    "${BASE_URL}/proxy/weather/London?format=3" || true)
  echo "burst ${i}: HTTP ${code}"
  if [[ "${code}" == "429" ]]; then
    echo "(got 429 as expected)"
    break
  fi
done

echo "== Stats summary"
curl -sf "${BASE_URL}/stats/summary" -H "X-Admin-Key: ${ADMIN_KEY}" | pretty_json

echo "== Admin alerts (recent 429)"
curl -sf "${BASE_URL}/admin/alerts" -H "X-Admin-Key: ${ADMIN_KEY}" | pretty_json

echo "Done. Open dashboard at http://localhost:5173 with admin key: ${ADMIN_KEY}"
