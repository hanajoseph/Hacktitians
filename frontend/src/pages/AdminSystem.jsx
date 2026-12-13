import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Activity, AlertTriangle, Database, Mail, RefreshCw, Server, ShieldCheck } from "lucide-react";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { fetchAdminSystem } from "../services/api";

export default function AdminSystem() {
  const [searchParams] = useSearchParams();
  const initialTab = searchParams.get("tab") === "audit" ? "audit" : "health";
  const [tab, setTab] = useState(initialTab);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setTab(searchParams.get("tab") === "audit" ? "audit" : "health");
  }, [searchParams]);

  const loadSystem = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetchAdminSystem();
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load system diagnostics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSystem();
  }, [loadSystem]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health & Audit Logs"
        subtitle="Real database diagnostics, Gmail sync error logs, API activity stream, and administrator audit trail."
        actions={
          <button
            type="button"
            onClick={loadSystem}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Run Health Check</span>
          </button>
        }
      />

      <div className="flex flex-wrap gap-2">
        {[
          { id: "health", label: "System Health & Errors" },
          { id: "audit", label: "Audit Logs & Platform Activity" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-4 py-2 text-xs font-semibold border transition-colors ${
              tab === t.id
                ? "bg-[#101B2D] text-white border-[#101B2D]"
                : "bg-surface text-ink border-line hover:border-[#20B8C0]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading && <LoadingState message="Probing database and service health..." rows={4} />}
      {!loading && error && <ErrorState title="Health check failed" message={error} onRetry={loadSystem} />}

      {!loading && !error && data && tab === "health" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="me-card rounded-xl p-4 space-y-1">
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <Database className="h-4 w-4 text-[#20B8C0]" />
                <span>Database Connection</span>
              </div>
              <div className="text-base font-bold text-ink uppercase">
                {data.database?.dialect} · {data.database?.status}
              </div>
              <div className="text-xs text-ink-muted">
                Query ping: {data.database?.latency_ms ?? "—"} ms
              </div>
            </div>

            <div className="me-card rounded-xl p-4 space-y-1">
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <Mail className="h-4 w-4 text-[#20B8C0]" />
                <span>Gmail OAuth Integration</span>
              </div>
              <div className="text-base font-bold text-ink">
                {data.gmail_oauth?.configured ? "OAuth Configured" : "Missing Credentials"}
              </div>
              <div className="text-xs text-ink-muted">
                {data.gmail_oauth?.connected_mailboxes ?? 0} connected ·{" "}
                {data.gmail_oauth?.revoked_or_errored ?? 0} warning(s)
              </div>
            </div>

            <div className="me-card rounded-xl p-4 space-y-1">
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <Server className="h-4 w-4 text-[#20B8C0]" />
                <span>AI Classification Engine</span>
              </div>
              <div className="text-base font-bold text-ink capitalize">
                {data.ai_engine?.status}
              </div>
              <div className="text-xs text-ink-muted">
                {data.ai_engine?.classified_emails ?? 0} classified ·{" "}
                {data.ai_engine?.incident_clusters ?? 0} Pulse clusters
              </div>
            </div>

            <div className="me-card rounded-xl p-4 space-y-1">
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <Activity className="h-4 w-4 text-[#20B8C0]" />
                <span>Active Auth Sessions</span>
              </div>
              <div className="text-base font-bold text-ink tabular-nums">
                {data.active_sessions ?? 0}
              </div>
              <div className="text-xs text-ink-muted">Server-persisted SHA-256 tokens</div>
            </div>
          </div>

          <section className="me-card rounded-xl p-5 space-y-3">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-gold-ink" />
              <h2 className="text-sm font-semibold text-ink">
                Processing &amp; Sync Error Logs ({data.error_logs?.length || 0})
              </h2>
            </div>
            {data.error_logs?.length ? (
              <ul className="space-y-2 text-xs">
                {data.error_logs.map((err) => (
                  <li key={err.id} className="rounded-lg border border-terracotta/40 bg-terracotta-soft px-3 py-2 text-terracotta-ink">
                    <div className="font-semibold">
                      [{err.source}] {err.user_email} · {err.status}
                    </div>
                    <div>{err.message}</div>
                    <div className="text-[11px] opacity-80">{err.timestamp_ist} IST</div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ink-muted">
                No Gmail sync or background job errors logged.
              </p>
            )}
          </section>
        </div>
      )}

      {!loading && !error && data && tab === "audit" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <section className="me-card rounded-xl p-5 space-y-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#20B8C0]" />
              <h2 className="text-sm font-semibold text-ink">
                Administrative &amp; Security Audit Logs ({data.audit_logs?.length || 0})
              </h2>
            </div>
            {data.audit_logs?.length ? (
              <ul className="space-y-2 text-xs max-h-96 overflow-y-auto pr-1">
                {data.audit_logs.map((l) => (
                  <li key={l.id} className="rounded-lg border border-line bg-canvas px-3 py-2 space-y-0.5">
                    <div className="font-semibold text-ink">
                      {l.action} · {l.entity_type} #{l.entity_id}
                    </div>
                    <div className="text-ink-muted">
                      Actor: {l.actor_email} · {l.previous_value ? `${l.previous_value} -> ` : ""}
                      <span className="text-[#0E7C82] font-medium">{l.new_value || "—"}</span>
                    </div>
                    {l.reason && <div className="italic text-ink-muted">{l.reason}</div>}
                    <div className="text-[10px] text-ink-muted">{l.timestamp_ist} IST</div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ink-muted">No audit log entries recorded yet.</p>
            )}
          </section>

          <section className="me-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">
              Platform Activity Logs ({data.recent_activities?.length || 0})
            </h2>
            {data.recent_activities?.length ? (
              <ul className="space-y-2 text-xs max-h-96 overflow-y-auto pr-1">
                {data.recent_activities.map((a) => (
                  <li key={a.id} className="border-l-2 border-[#20B8C0] pl-3 py-0.5">
                    <div className="text-ink">{a.description}</div>
                    <div className="text-[10px] text-ink-muted">
                      {a.activity_type} · {a.timestamp_ist} IST
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ink-muted">No platform activities logged yet.</p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
