import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  Database,
  Mail,
  MessageSquareHeart,
  RefreshCw,
  Server,
  ShieldAlert,
  Star,
  Ticket,
  UserCheck,
  UserPlus,
  Users,
  UserX,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { ChartCard } from "../components/Charts";
import { fetchAdminDashboard } from "../services/api";

const RANGE_OPTIONS = [
  { value: "today", label: "Today" },
  { value: "7d", label: "Last 7 Days" },
  { value: "30d", label: "Last 30 Days" },
  { value: "90d", label: "Last 90 Days" },
  { value: "all", label: "All Time" },
];

const INDUSTRY_COLORS = ["#20B8C0", "#101B2D", "#D6A84F", "#22C55E", "#C56B4A", "#64748B"];

export default function AdminDashboard() {
  const [range, setRange] = useState("all");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetchAdminDashboard(range);
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load Platform Administration Dashboard.");
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const stats = data?.stats || {};
  const health = data?.system_health || {};
  const ua = data?.user_analytics || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Administration Dashboard"
        subtitle="Monitor registered accounts, platform activity, system performance, customer feedback and overall application health."
        actions={
          <>
            <select
              aria-label="Admin analytics date range"
              value={range}
              onChange={(e) => setRange(e.target.value)}
              className="rounded-lg border border-white/15 bg-[#182740] px-3 py-2 text-sm text-[#F7F8FA] focus:border-[#20B8C0] focus:outline-none"
            >
              {RANGE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={loadDashboard}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-60 px-4 py-2 text-sm font-medium text-white"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh Platform</span>
            </button>
          </>
        }
      />

      {loading && <LoadingState message="Loading live platform telemetry from database..." rows={5} />}
      {!loading && error && (
        <ErrorState title="Could not load Admin Dashboard" message={error} onRetry={loadDashboard} />
      )}

      {!loading && !error && data && (
        <>
          {/* 10 Platform Statistics Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3.5">
            {[
              { label: "Total Registered Users", value: stats.total_users, icon: Users, to: "/admin/users" },
              { label: "Active Users", value: stats.active_users, icon: UserCheck, to: "/admin/users?status=active" },
              { label: "Inactive Users", value: stats.inactive_users, icon: UserX, to: "/admin/users?status=inactive" },
              { label: "New Registrations", value: stats.new_registrations, icon: UserPlus, to: "/admin/users" },
              { label: "Gmail Connected", value: stats.total_gmail_connected, icon: Mail, to: "/admin/system" },
              { label: "Emails Processed", value: stats.total_emails_processed, icon: Activity, to: "/admin/analytics" },
              { label: "Support Tickets", value: stats.total_tickets_created, icon: Ticket, to: "/admin/analytics" },
              { label: "AI Classifications", value: stats.total_ai_classifications, icon: Server, to: "/admin/analytics" },
              { label: "Customer Feedback", value: stats.total_feedback, icon: MessageSquareHeart, to: "/admin/feedback" },
              {
                label: "Avg Platform Rating",
                value:
                  stats.average_platform_rating !== null && stats.average_platform_rating !== undefined
                    ? `${stats.average_platform_rating} ★`
                    : "—",
                icon: Star,
                to: "/admin/feedback",
              },
            ].map(({ label, value, icon: Icon, to }) => (
              <Link
                key={label}
                to={to}
                className="me-card rounded-xl p-4 hover:border-[#20B8C0] transition-colors space-y-1.5"
              >
                <div className="flex items-center justify-between text-xs text-ink-muted">
                  <span className="truncate">{label}</span>
                  <Icon className="h-4 w-4 text-[#20B8C0] shrink-0" />
                </div>
                <div className="text-2xl font-bold text-ink tabular-nums">{value ?? 0}</div>
              </Link>
            ))}
          </div>

          {/* Real System Health Strip */}
          <section className="me-card rounded-xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Database className="h-4 w-4 text-[#20B8C0]" />
                <h2 className="text-sm font-semibold text-ink">Real-Time System Health</h2>
              </div>
              <Link to="/admin/system" className="text-xs font-medium text-[#0E7C82] hover:underline">
                Full Health &amp; Audit Logs
              </Link>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
              <div className="rounded-lg border border-line bg-canvas p-3">
                <div className="text-ink-muted">Backend API</div>
                <div className="mt-1 font-semibold text-ink uppercase">{health.backend_api}</div>
              </div>
              <div className="rounded-lg border border-line bg-canvas p-3">
                <div className="text-ink-muted">Database ({health.database?.dialect})</div>
                <div className="mt-1 font-semibold text-ink">
                  {health.database?.status === "ok"
                    ? `OK · ${health.database.latency_ms} ms`
                    : `Error: ${health.database?.error}`}
                </div>
              </div>
              <div className="rounded-lg border border-line bg-canvas p-3">
                <div className="text-ink-muted">Gmail OAuth Config</div>
                <div className="mt-1 font-semibold text-ink">
                  {health.gmail_integration?.oauth_configured
                    ? `Configured (${health.gmail_integration.connected_count} active)`
                    : "Not Configured (.env missing)"}
                </div>
              </div>
              <div className="rounded-lg border border-line bg-canvas p-3">
                <div className="text-ink-muted">Background Sync</div>
                <div className="mt-1 font-semibold text-ink capitalize">
                  {health.background_sync?.status} · {health.background_sync?.last_synced_at_ist}
                </div>
              </div>
              <div className="rounded-lg border border-line bg-canvas p-3">
                <div className="text-ink-muted">AI Classification Engine</div>
                <div className="mt-1 font-semibold text-ink capitalize">
                  {health.ai_service?.status} ({health.ai_service?.classifications_count} runs)
                </div>
              </div>
            </div>
            {health.recent_errors?.length > 0 && (
              <div className="rounded-lg border border-terracotta/40 bg-terracotta-soft px-3 py-2 text-xs text-terracotta-ink flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>
                  {health.recent_errors.length} Gmail sync warning/error(s) detected. Review in System Health.
                </span>
              </div>
            )}
          </section>

          {/* User Analytics Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <ChartCard
              title="Registrations Over Time (IST)"
              subtitle="Account creation activity in selected date window"
            >
              {ua.registration_trends?.length ? (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={ua.registration_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="registrations" fill="#20B8C0" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="h-44 flex items-center justify-center text-xs text-ink-muted">
                  No registrations recorded in this date window.
                </div>
              )}
            </ChartCard>

            <ChartCard
              title="Industry-wise User Distribution"
              subtitle="Active vs Inactive and industry split across registered accounts"
            >
              {ua.industry_distribution?.length ? (
                <div className="h-60 flex items-center">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={ua.industry_distribution}
                        dataKey="count"
                        nameKey="label"
                        cx="50%"
                        cy="50%"
                        innerRadius={50}
                        outerRadius={80}
                        paddingAngle={3}
                      >
                        {ua.industry_distribution.map((entry, idx) => (
                          <Cell
                            key={entry.industry}
                            fill={INDUSTRY_COLORS[idx % INDUSTRY_COLORS.length]}
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="h-44 flex items-center justify-center text-xs text-ink-muted">
                  No user industry data yet.
                </div>
              )}
            </ChartCard>
          </div>

          {/* Recently Registered, Recently Active & Platform Activity */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <section className="me-card rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">Recently Registered Users</h2>
                <Link to="/admin/users" className="text-xs font-medium text-[#0E7C82] hover:underline">
                  All Users
                </Link>
              </div>
              <ul className="space-y-2 text-xs">
                {(ua.recently_registered_users || []).map((u) => (
                  <li key={u.id} className="rounded-lg border border-line bg-canvas px-3 py-2 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-ink truncate">{u.full_name}</div>
                      <div className="text-[11px] text-ink-muted truncate">{u.email}</div>
                    </div>
                    <span className="text-[11px] text-ink-muted shrink-0 capitalize">{u.industry}</span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="me-card rounded-xl p-5 space-y-3">
              <h2 className="text-sm font-semibold text-ink">Recently Active Users</h2>
              {ua.recently_active_users?.length ? (
                <ul className="space-y-2 text-xs">
                  {ua.recently_active_users.map((u) => (
                    <li key={u.id} className="rounded-lg border border-line bg-canvas px-3 py-2 flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-semibold text-ink truncate">{u.full_name}</div>
                        <div className="text-[11px] text-ink-muted truncate">{u.last_login_at_ist} IST</div>
                      </div>
                      <span className="rounded bg-surface border border-line px-1.5 py-0.5 text-[10px] font-medium text-ink">
                        {u.active_sessions} sess
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-ink-muted">No login timestamps recorded yet.</p>
              )}
            </section>

            <section className="me-card rounded-xl p-5 space-y-3">
              <h2 className="text-sm font-semibold text-ink">Platform Activity Stream</h2>
              {data.platform_activity?.length ? (
                <ul className="space-y-2 text-xs max-h-64 overflow-y-auto pr-1">
                  {data.platform_activity.slice(0, 10).map((act) => (
                    <li key={act.id} className="border-l-2 border-[#20B8C0] pl-3 py-0.5">
                      <div className="text-ink">{act.description}</div>
                      <div className="text-[10px] text-ink-muted tabular-nums">
                        {act.activity_type} · {act.created_at_ist} IST
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-ink-muted">No platform events logged yet.</p>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
