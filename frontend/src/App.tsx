import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  blockKey,
  createKey,
  fetchSummary,
  fetchTimeline,
  fetchTopEndpoints,
  listKeys,
  unblockKey,
} from "./api";

const STORAGE_KEY = "apishield_admin_key";

export default function App() {
  const [adminKey, setAdminKey] = useState(() => {
    try {
      return sessionStorage.getItem(STORAGE_KEY) || "";
    } catch {
      return "";
    }
  });
  const [newKeyName, setNewKeyName] = useState("demo");
  const [newKeyRate, setNewKeyRate] = useState(60);
  const [lastCreatedKey, setLastCreatedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<{
    total_calls_24h: number;
    error_rate: number;
    calls_per_minute: number;
  } | null>(null);
  const [timeline, setTimeline] = useState<{ t: string; calls: number }[]>([]);
  const [topEndpoints, setTopEndpoints] = useState<
    { endpoint: string; count: number }[]
  >([]);
  const [keys, setKeys] = useState<
    {
      id: number;
      key_masked: string;
      name: string;
      is_active: boolean;
      rate_limit: number;
      created_at: string;
    }[]
  >([]);

  const persistAdmin = useCallback((k: string) => {
    setAdminKey(k);
    try {
      sessionStorage.setItem(STORAGE_KEY, k);
    } catch {
      /* ignore */
    }
  }, []);

  const refresh = useCallback(async () => {
    if (!adminKey) return;
    setError(null);
    try {
      const [s, tl, te, ks] = await Promise.all([
        fetchSummary(adminKey),
        fetchTimeline(adminKey),
        fetchTopEndpoints(adminKey),
        listKeys(adminKey),
      ]);
      setSummary(s.data);
      setTimeline(tl.data.series);
      setTopEndpoints(te.data.endpoints);
      setKeys(ks.data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    }
  }, [adminKey]);

  useEffect(() => {
    if (!adminKey) return;
    void refresh();
    const id = window.setInterval(refresh, 5000);
    return () => window.clearInterval(id);
  }, [adminKey, refresh]);

  const chartData = useMemo(
    () =>
      timeline.map((p) => ({
        ...p,
        label: new Date(p.t).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
      })),
    [timeline],
  );

  const barData = useMemo(
    () =>
      topEndpoints.map((e) => ({
        name:
          e.endpoint.length > 36
            ? e.endpoint.slice(0, 34) + "…"
            : e.endpoint,
        count: e.count,
      })),
    [topEndpoints],
  );

  async function onGenerate() {
    if (!adminKey) return;
    setError(null);
    try {
      const res = await createKey(adminKey, newKeyName, newKeyRate);
      setLastCreatedKey(res.data.key);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    }
  }

  async function onBlock(id: number) {
    if (!adminKey) return;
    setError(null);
    try {
      await blockKey(adminKey, id);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    }
  }

  async function onUnblock(id: number) {
    if (!adminKey) return;
    setError(null);
    try {
      await unblockKey(adminKey, id);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    }
  }

  return (
    <div style={{ maxWidth: 1100, margin: "0 auto", padding: "1.25rem" }}>
      <header
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "0.75rem",
          alignItems: "center",
          marginBottom: "1.25rem",
        }}
      >
        <h1 style={{ flex: "1 1 200px" }}>APIShield</h1>
        <label className="muted" style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          Admin key
          <input
            type="password"
            value={adminKey}
            onChange={(e) => persistAdmin(e.target.value)}
            placeholder="X-Admin-Key"
            autoComplete="off"
          />
        </label>
        <button type="button" onClick={() => void refresh()} disabled={!adminKey}>
          Refresh now
        </button>
      </header>

      {error && <p className="error">{error}</p>}

      {!adminKey && (
        <p className="muted">Enter your admin key to load live monitoring data.</p>
      )}

      {adminKey && (
        <>
          <div className="grid grid-3" style={{ marginBottom: "1rem" }}>
            <div className="card">
              <h2>Total calls (24h)</h2>
              <div style={{ fontSize: "1.75rem" }}>
                {summary?.total_calls_24h ?? "—"}
              </div>
            </div>
            <div className="card">
              <h2>Error rate</h2>
              <div style={{ fontSize: "1.75rem" }}>
                {summary != null
                  ? `${(summary.error_rate * 100).toFixed(2)}%`
                  : "—"}
              </div>
            </div>
            <div className="card">
              <h2>Calls / minute</h2>
              <div style={{ fontSize: "1.75rem" }}>
                {summary?.calls_per_minute ?? "—"}
              </div>
            </div>
          </div>

          <div className="grid" style={{ marginBottom: "1rem" }}>
            <div className="card">
              <h2>Calls per minute (last 30 min)</h2>
              <div style={{ width: "100%", height: 280 }}>
                <ResponsiveContainer>
                  <LineChart data={chartData}>
                    <CartesianGrid stroke="#2d3139" strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={{ fill: "#9aa0a6", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#9aa0a6", fontSize: 11 }} allowDecimals={false} />
                    <Tooltip
                      contentStyle={{ background: "#1a1d24", border: "1px solid #2d3139" }}
                    />
                    <Line type="monotone" dataKey="calls" stroke="#8ab4f8" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="card">
              <h2>Top endpoints (24h)</h2>
              <div style={{ width: "100%", height: 280 }}>
                <ResponsiveContainer>
                  <BarChart data={barData}>
                    <CartesianGrid stroke="#2d3139" strokeDasharray="3 3" />
                    <XAxis dataKey="name" tick={{ fill: "#9aa0a6", fontSize: 10 }} />
                    <YAxis tick={{ fill: "#9aa0a6", fontSize: 11 }} allowDecimals={false} />
                    <Tooltip
                      contentStyle={{ background: "#1a1d24", border: "1px solid #2d3139" }}
                    />
                    <Bar dataKey="count" fill="#81c995" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card">
            <h2>API keys</h2>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "0.5rem",
                alignItems: "center",
                marginBottom: "0.75rem",
              }}
            >
              <input
                value={newKeyName}
                onChange={(e) => setNewKeyName(e.target.value)}
                placeholder="Name"
              />
              <input
                type="number"
                min={1}
                value={newKeyRate}
                onChange={(e) => setNewKeyRate(Number(e.target.value))}
                style={{ minWidth: 100 }}
              />
              <button type="button" onClick={() => void onGenerate()}>
                Generate key
              </button>
            </div>
            {lastCreatedKey && (
              <p className="muted">
                Last created key (copy now): <code>{lastCreatedKey}</code>
              </p>
            )}
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Masked key</th>
                  <th>Name</th>
                  <th>Rate / min</th>
                  <th>Active</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {keys.map((k) => (
                  <tr key={k.id}>
                    <td>{k.id}</td>
                    <td>{k.key_masked}</td>
                    <td>{k.name}</td>
                    <td>{k.rate_limit}</td>
                    <td>{k.is_active ? "yes" : "no"}</td>
                    <td>
                      {k.is_active ? (
                        <button type="button" onClick={() => void onBlock(k.id)}>
                          Block
                        </button>
                      ) : (
                        <button type="button" onClick={() => void onUnblock(k.id)}>
                          Unblock
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
