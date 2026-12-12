import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Inbox,
  Mail,
  RefreshCw,
  Ticket,
} from "lucide-react";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { StatCard } from "../components/StatCard";
import {
  CategoryDistributionChart,
  ChartCard,
  EmailVolumeChart,
  SlaPerformanceChart,
  UrgencyDistributionChart,
} from "../components/Charts";
import { PriorityBadge } from "../components/PriorityBadge";
import { SLATimer } from "../components/SLATimer";
import {
  fetchAnalyticsCategories,
  fetchAnalyticsOverview,
  fetchAnalyticsSLA,
  fetchAnalyticsUrgency,
} from "../services/api";

function formatHours(hours) {
  if (hours === null || hours === undefined) return "—";
  if (hours < 1) return `${Math.round(hours * 60)}m`;
  return `${hours.toFixed(1)}h`;
}

export default function Dashboard() {
  const [overview, setOverview] = useState(null);
  const [categories, setCategories] = useState([]);
  const [urgency, setUrgency] = useState([]);
  const [slaData, setSlaData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ov, cats, urg, sla] = await Promise.all([
        fetchAnalyticsOverview(),
        fetchAnalyticsCategories(),
        fetchAnalyticsUrgency(),
        fetchAnalyticsSLA(),
      ]);
      setOverview(ov);
      setCategories(cats);
      setUrgency(urg);
      setSlaData(sla);
    } catch (err) {
      setError(err.message || "Failed to load dashboard metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations Overview"
        subtitle="Live support metrics computed from persisted SQLite tickets, emails, and SLA deadlines."
        actions={
          <>
            <button
              type="button"
              onClick={loadDashboard}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60 transition"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
            <Link
              to="/inbox"
              className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition"
            >
              <Inbox className="h-4 w-4" />
              <span>Open Smart Inbox</span>
            </Link>
          </>
        }
      />

      {loading && <LoadingState message="Calculating live operational metrics..." rows={4} />}

      {!loading && error && (
        <ErrorState title="Could not load Overview" message={error} onRetry={loadDashboard} />
      )}

      {!loading && !error && overview && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            <StatCard
              label="Total Emails"
              value={overview.total_emails}
              hint={`${overview.duplicates_prevented} duplicates blocked`}
              icon={Mail}
              accent="cyan"
            />
            <StatCard
              label="Open Tickets"
              value={overview.open_tickets}
              hint={`${overview.merged_followups} follow-ups merged`}
              icon={Ticket}
              accent="teal"
            />
            <StatCard
              label="Critical Tickets"
              value={overview.critical_tickets}
              hint="Active critical severity"
              icon={AlertOctagon}
              accent="rose"
            />
            <StatCard
              label="Overdue Tickets"
              value={overview.overdue_tickets}
              hint={`${overview.approaching_tickets} approaching SLA`}
              icon={AlertTriangle}
              accent="amber"
            />
            <StatCard
              label="Resolved Tickets"
              value={overview.resolved_tickets}
              hint={
                overview.sla_compliance_percent !== null
                  ? `${overview.sla_compliance_percent}% SLA compliance`
                  : "No SLA data yet"
              }
              icon={CheckCircle2}
              accent="teal"
            />
            <StatCard
              label="Avg Resolution"
              value={formatHours(overview.avg_resolution_hours)}
              hint="Mean time to resolve"
              icon={Clock}
              accent="slate"
            />
          </div>

          {overview.total_emails === 0 ? (
            <EmptyState
              icon={Inbox}
              title="Workspace has no emails yet"
              description="Ingest an email or load the 22-email synthetic sample inbox to see live triage metrics, charts, and SLA alerts."
              action={
                <Link
                  to="/inbox"
                  className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 px-4 py-2 text-sm font-medium text-white"
                >
                  <Inbox className="h-4 w-4" />
                  <span>Go to Smart Inbox</span>
                </Link>
              }
            />
          ) : (
            <>
              {/* 4 Live Charts */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <ChartCard
                  title="Email & Ticket Volume (IST)"
                  subtitle="Daily inbound messages vs created issue tickets"
                >
                  <EmailVolumeChart data={overview.daily_volume} />
                </ChartCard>

                <ChartCard
                  title="Ticket Category Distribution"
                  subtitle="Bug Reports, Refund Requests, General Inquiries, and Spam"
                >
                  <CategoryDistributionChart data={categories} />
                </ChartCard>

                <ChartCard
                  title="Urgency Distribution"
                  subtitle="Ticket breakdown across Critical, High, Medium, and Low"
                >
                  <UrgencyDistributionChart data={urgency} />
                </ChartCard>

                <ChartCard
                  title="SLA Performance"
                  subtitle="On Track vs Approaching Deadline vs Overdue vs Resolved"
                >
                  <SlaPerformanceChart data={slaData?.distribution || []} />
                </ChartCard>
              </div>

              {/* Priority Queues & Recent Activity */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <section className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-slate-900">
                      Critical &amp; High Priority
                    </h2>
                    <Link to="/board" className="text-xs font-medium text-teal-700 hover:text-teal-800">
                      View Board
                    </Link>
                  </div>
                  {overview.critical_priority_tickets.length === 0 ? (
                    <p className="text-xs text-slate-500">No open critical or high priority tickets.</p>
                  ) : (
                    <ul className="space-y-2.5">
                      {overview.critical_priority_tickets.map((t) => (
                        <li
                          key={t.id}
                          className="rounded-lg border border-slate-200 p-3 hover:border-cyan-300 transition"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <Link
                              to={`/tickets/${t.id}`}
                              className="text-xs font-semibold text-teal-700 hover:underline tabular-nums"
                            >
                              {t.ticket_number}
                            </Link>
                            <PriorityBadge urgency={t.urgency} />
                          </div>
                          <div className="mt-1 text-xs font-medium text-slate-900 line-clamp-1">
                            {t.subject}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm space-y-3">
                  <h2 className="text-sm font-semibold text-slate-900">Upcoming SLA Deadlines</h2>
                  {overview.upcoming_sla_deadlines.length === 0 ? (
                    <p className="text-xs text-slate-500">No active SLA deadlines.</p>
                  ) : (
                    <ul className="space-y-2.5">
                      {overview.upcoming_sla_deadlines.map((t) => (
                        <li
                          key={t.id}
                          className="rounded-lg border border-slate-200 p-3 space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <Link
                              to={`/tickets/${t.id}`}
                              className="text-xs font-semibold text-teal-700 hover:underline tabular-nums"
                            >
                              {t.ticket_number}
                            </Link>
                            <span className="text-[11px] text-slate-500 truncate">
                              {t.customer_email}
                            </span>
                          </div>
                          <div className="text-xs font-medium text-slate-900 line-clamp-1">
                            {t.subject}
                          </div>
                          <SLATimer
                            slaStatus={t.sla_status}
                            remainingText={t.sla_remaining_text}
                          />
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm space-y-3">
                  <h2 className="text-sm font-semibold text-slate-900">Recent Activity</h2>
                  {overview.recent_activity.length === 0 ? (
                    <p className="text-xs text-slate-500">No activity recorded yet.</p>
                  ) : (
                    <ul className="space-y-2.5">
                      {overview.recent_activity.map((act) => (
                        <li
                          key={act.id}
                          className="text-xs border-l-2 border-cyan-500 pl-3 py-0.5"
                        >
                          <div className="text-slate-800">{act.description}</div>
                          <div className="text-[11px] text-slate-500 mt-0.5">
                            {act.activity_type}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
