const API_BASE =
  import.meta.env.VITE_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export function adminHeaders(adminKey: string): HeadersInit {
  return {
    "Content-Type": "application/json",
    "X-Admin-Key": adminKey,
  };
}

export async function fetchSummary(adminKey: string) {
  const r = await fetch(`${API_BASE}/stats/summary`, {
    headers: adminHeaders(adminKey),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{
    data: {
      total_calls_24h: number;
      error_rate: number;
      calls_per_minute: number;
    };
  }>;
}

export async function fetchTimeline(adminKey: string) {
  const r = await fetch(`${API_BASE}/stats/timeline`, {
    headers: adminHeaders(adminKey),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{
    data: { series: { t: string; calls: number }[] };
  }>;
}

export async function fetchTopEndpoints(adminKey: string) {
  const r = await fetch(`${API_BASE}/stats/top-endpoints`, {
    headers: adminHeaders(adminKey),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{
    data: { endpoints: { endpoint: string; count: number }[] };
  }>;
}

export async function listKeys(adminKey: string) {
  const r = await fetch(`${API_BASE}/admin/keys`, {
    headers: adminHeaders(adminKey),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{
    data: {
      id: number;
      key_masked: string;
      name: string;
      is_active: boolean;
      rate_limit: number;
      created_at: string;
    }[];
  }>;
}

export async function createKey(adminKey: string, name: string, rateLimit: number) {
  const r = await fetch(`${API_BASE}/admin/keys`, {
    method: "POST",
    headers: adminHeaders(adminKey),
    body: JSON.stringify({ name, rate_limit: rateLimit }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{
    data: {
      id: number;
      key: string;
      name: string;
      rate_limit: number;
      is_active: boolean;
      created_at: string;
    };
  }>;
}

export async function blockKey(adminKey: string, id: number) {
  const r = await fetch(`${API_BASE}/admin/keys/${id}/block`, {
    method: "PATCH",
    headers: adminHeaders(adminKey),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function unblockKey(adminKey: string, id: number) {
  const r = await fetch(`${API_BASE}/admin/keys/${id}/unblock`, {
    method: "PATCH",
    headers: adminHeaders(adminKey),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
