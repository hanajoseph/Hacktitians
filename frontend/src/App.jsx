import { useEffect, useState } from "react";
import { Activity, CheckCircle2, Mail, RefreshCw, AlertTriangle } from "lucide-react";
import { fetchHealth } from "./services/api";

export default function App() {
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function checkBackend() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(err.message || "Unable to reach backend API.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    checkBackend();
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex">
      {/* Minimal TASK-01 foundation shell in navy & cyan/teal */}
      <aside className="hidden md:flex w-64 flex-col bg-slate-950 text-slate-100 border-r border-slate-800 p-5">
        <div className="flex items-center gap-3 pb-6 border-b border-slate-800">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-cyan-400 to-teal-500 flex items-center justify-center text-slate-950 font-bold shadow-sm">
            <Mail className="h-5 w-5" />
          </div>
          <div>
            <div className="font-semibold tracking-tight text-white">MailPilot</div>
            <div className="text-xs text-cyan-400">Support Triage OS</div>
          </div>
        </div>
        <div className="mt-6 text-xs uppercase tracking-wider text-slate-400">
          Setup Foundation
        </div>
        <div className="mt-2 rounded-lg bg-slate-900/90 border border-cyan-500/30 px-3 py-2 text-sm text-cyan-300 flex items-center gap-2">
          <Activity className="h-4 w-4" />
          <span>System Health Shell</span>
        </div>
      </aside>

      <main className="flex-1 flex flex-col">
        <header className="bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-lg font-semibold text-slate-900">MailPilot</h1>
            <p className="text-xs text-slate-500">Architecture &amp; API Connectivity Check</p>
          </div>
          <button
            type="button"
            onClick={checkBackend}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-3.5 py-2 text-sm font-medium text-white transition"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Recheck Health</span>
          </button>
        </header>

        <section className="p-6 max-w-3xl">
          <div className="rounded-xl bg-white border border-slate-200 shadow-sm p-6">
            <h2 className="text-base font-semibold text-slate-900">Backend Connection Status</h2>
            <p className="mt-1 text-sm text-slate-600">
              Verifies that the React + Vite frontend can communicate with the FastAPI backend at{" "}
              <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-800">
                /api/health
              </code>
              .
            </p>

            <div className="mt-5">
              {loading && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
                  Checking backend health endpoint...
                </div>
              )}

              {!loading && error && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 flex items-start gap-3 text-rose-800">
                  <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
                  <div>
                    <div className="font-medium text-sm">Backend unreachable</div>
                    <div className="text-xs mt-1">{error}</div>
                  </div>
                </div>
              )}

              {!loading && health && (
                <div className="rounded-lg border border-teal-200 bg-teal-50/70 p-4 flex items-start gap-3 text-teal-900">
                  <CheckCircle2 className="h-5 w-5 text-teal-600 shrink-0 mt-0.5" />
                  <div className="text-sm space-y-1">
                    <div className="font-medium">
                      Connected: {health.service} ({health.status})
                    </div>
                    <div className="text-xs text-teal-800">
                      Version: {health.version} · Timezone: {health.timezone} · Server time:{" "}
                      {health.timestamp}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
