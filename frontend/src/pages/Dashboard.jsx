import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertOctagon,
  CheckCircle2,
  Inbox,
  RefreshCw,
  Ticket,
} from "lucide-react";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { StatCard } from "../components/StatCard";
import {
  CategoryBreakdownBars,
  ChartCard,
  EmailVolumeChart,
  SlaPerformanceChart,
  UrgencyDistributionChart,
} from "../components/Charts";
import { CategoryBadge, PriorityBadge } from "../components/PriorityBadge";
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

function VolumeSparkline({ points }) {
  const values = (points || []).map((p) => p.email_count || 0);
  const series = values.length >= 2 ? values : [0, values[0] || 1, values[0] || 1];
  const maxVal = Math.max(1, ...series);
  const width = 200;
  const height = 40;
  const step = width / Math.max(1, series.length - 1);
  const coords = series.map((v, i) => {
    const x = (i * step).toFixed(1);
    const y = (height - 6 - (v / maxVal) * (height - 12)).toFixed(1);
    return `${x},${y}`;
  });
  const linePath = `M ${coords.join(" L ")}`;
  const areaPath = `${linePath} L ${width},${height} L 0,${height} Z`;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-10 overflow-visible" aria-hidden="true">
      <defs>
        <linearGradient id="sparkWave" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#32B5FF" stopOpacity="0.45" />
          <stop offset="100%" stopColor="#1265D8" stopOpacity="0.0" />
        </linearGradient>
      </defs>
      <path d={areaPath} fill="url(#sparkWave)" />
      <path d={linePath} fill="none" stroke="#32B5FF" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function OpenDotMatrix({ openCount = 0, totalCount = 0 }) {
  const ratio = totalCount > 0 ? Math.min(1, openCount / totalCount) : 0;
  const activeDots = Math.round(ratio * 24);
  return (
    <div className="grid grid-cols-12 gap-1.5 pt-1" aria-hidden="true">
      {Array.from({ length: 24 }).map((_, i) => (
        <span
          key={i}
          className={`h-1.5 w-1.5 rounded-full ${
            i < activeDots ? "bg-neon shadow-[0_0_6px_rgba(50,181,255,0.75)]" : "bg-line/70"
          }`}
        />
      ))}
    </div>
  );
}

function SlaCurveVisual({ compliance = 0, resolved = 0 }) {
  const pct = Math.max(8, Math.min(100, compliance ?? (resolved > 0 ? 75 : 20)));
  const endY = Math.round(34 - (pct / 100) * 26);
  const path = `M 0,34 C 35,30 55,14 90,18 C 125,22 155,8 200,${endY}`;
  const area = `${path} L 200,40 L 0,40 Z`;
  return (
    <svg viewBox="0 0 200 40" className="w-full h-10 overflow-visible" aria-hidden="true">
      <defs>
        <linearGradient id="slaGreenCurve" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#22C55E" stopOpacity="0.42" />
          <stop offset="100%" stopColor="#22C55E" stopOpacity="0.0" />
        </linearGradient>
      </defs>
      <path d={area} fill="url(#slaGreenCurve)" />
      <path d={path} fill="none" stroke="#22C55E" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function RiskNodeLine({ critical = 0, overdue = 0, approaching = 0, open = 0 }) {
  const vals = [open, approaching + overdue + 1, overdue + critical, critical];
  const maxV = Math.max(1, ...vals);
  const pts = vals.map((v, i) => ({
    x: 10 + i * 60,
    y: 32 - Math.round((v / maxV) * 22),
  }));
  const d = `M ${pts.map((p) => `${p.x},${p.y}`).join(" L ")}`;
  return (
    <div className="space-y-1">
      <svg viewBox="0 0 200 40" className="w-full h-8 overflow-visible" aria-hidden="true">
        <path d={d} fill="none" stroke="#8BCBFF" strokeWidth="1.6" strokeOpacity="0.7" />
        {pts.map((p, idx) => (
          <circle
            key={idx}
            cx={p.x}
            cy={p.y}
            r="3"
            fill={idx >= 2 && (critical + overdue > 0) ? "#EF4444" : "#8BCBFF"}
          />
        ))}
      </svg>
      <div className="flex justify-between text-[10px] text-ink-muted tabular-nums">
        <span>{critical} critical</span>
        <span>{overdue} overdue</span>
      </div>
    </div>
  );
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
        subtitle="Live support intelligence computed from persisted SQLite emails, tickets, and SLA deadlines."
        actions={
          <>
            <button
              type="button"
              onClick={loadDashboard}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg border border-electric/25 bg-surface px-3.5 py-2 text-sm font-medium text-ink hover:border-electric/50 disabled:opacity-60 transition-colors"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
            <Link
              to="/inbox"
              className="inline-flex items-center gap-2 rounded-lg bg-royal hover:bg-electric me-primary-glow px-3.5 py-2 text-sm font-medium text-ink transition-all"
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
          {/* Top 4 Command KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <StatCard
              label="Total Emails"
              value={overview.total_emails}
              hint={`${overview.duplicates_prevented} duplicates blocked`}
              live
              visual={<VolumeSparkline points={overview.daily_volume} />}
            />
            <StatCard
              label="Open Tickets"
              value={overview.open_tickets}
              hint={`${overview.merged_followups} follow-ups merged`}
              icon={Ticket}
              accent="forest"
              visual={
                <OpenDotMatrix
                  openCount={overview.open_tickets}
                  totalCount={overview.total_tickets}
                />
              }
            />
            <StatCard
              label="SLA Compliance"
              value={
                overview.sla_compliance_percent !== null
                  ? `${overview.sla_compliance_percent}%`
                  : "—"
              }
              hint={`${overview.resolved_tickets} resolved · avg ${formatHours(overview.avg_resolution_hours)}`}
              icon={CheckCircle2}
              accent="green"
              visual={
                <SlaCurveVisual
                  compliance={overview.sla_compliance_percent}
                  resolved={overview.resolved_tickets}
                />
              }
            />
            <StatCard
              label="Critical & Overdue"
              value={`${overview.critical_tickets} / ${overview.overdue_tickets}`}
              hint={`${overview.approaching_tickets} approaching deadline`}
              icon={AlertOctagon}
              accent="terracotta"
              visual={
                <RiskNodeLine
                  critical={overview.critical_tickets}
                  overdue={overview.overdue_tickets}
                  approaching={overview.approaching_tickets}
                  open={overview.open_tickets}
                />
              }
            />
          </div>

          {overview.total_emails === 0 ? (
            <EmptyState
              icon={Inbox}
              title="Workspace has no emails yet"
              description="Ingest an email or load the synthetic sample inbox to activate live triage metrics, charts, and SLA countdowns."
              action={
                <Link
                  to="/inbox"
                  className="inline-flex items-center gap-2 rounded-lg bg-royal hover:bg-electric me-primary-glow px-4 py-2 text-sm font-medium text-ink transition-all"
                >
                  <Inbox className="h-4 w-4" />
                  <span>Go to Smart Inbox</span>
                </Link>
              }
            />
          ) : (
            <>
              {/* Row 2: 5-col Urgency Donut + 7-col Gradient Volume Area Chart */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <div className="lg:col-span-5">
                  <ChartCard
                    title="Tickets by Urgency"
                    subtitle="Red: Critical/High · Yellow: Medium · Green: Low"
                    headerRight={
                      <span className="rounded-md border border-electric/25 bg-nav px-2 py-0.5 text-[11px] text-ice">
                        Live
                      </span>
                    }
                  >
                    <UrgencyDistributionChart data={urgency} />
                  </ChartCard>
                </div>

                <div className="lg:col-span-7">
                  <ChartCard
                    title="Triage Pipeline & Email Volume (IST)"
                    subtitle="Inbound funnel efficiency and daily message vs ticket velocity"
                    headerRight={
                      <span className="rounded-md border border-electric/25 bg-nav px-2 py-0.5 text-[11px] text-ink-muted">
                        Asia/Kolkata
                      </span>
                    }
                  >
                    <div className="space-y-4">
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                        {[
                          {
                            step: "1. Emails",
                            val: overview.total_emails,
                            pct: "100%",
                          },
                          {
                            step: "2. Tickets",
                            val: overview.total_tickets,
                            pct:
                              overview.total_emails > 0
                                ? `${Math.round((overview.total_tickets / overview.total_emails) * 100)}%`
                                : "0%",
                          },
                          {
                            step: "3. Open",
                            val: overview.open_tickets,
                            pct:
                              overview.total_tickets > 0
                                ? `${Math.round((overview.open_tickets / overview.total_tickets) * 100)}%`
                                : "0%",
                          },
                          {
                            step: "4. Resolved",
                            val: overview.resolved_tickets,
                            pct:
                              overview.total_tickets > 0
                                ? `${Math.round((overview.resolved_tickets / overview.total_tickets) * 100)}%`
                                : "0%",
                          },
                        ].map((stage) => (
                          <div
                            key={stage.step}
                            className="rounded-lg border border-line/70 bg-nav/60 px-2.5 py-2"
                          >
                            <div className="text-[11px] text-ink-muted">{stage.step}</div>
                            <div className="mt-0.5 flex items-baseline justify-between gap-1">
                              <span className="text-base font-semibold text-ink tabular-nums">
                                {stage.val}
                              </span>
                              <span className="rounded border border-electric/25 bg-surface px-1.5 py-0.5 text-[10px] text-ice tabular-nums">
                                {stage.pct}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>

                      <EmailVolumeChart data={overview.daily_volume} />

                      <div className="flex items-center justify-between rounded-lg border border-electric/20 bg-nav/70 px-3 py-2 text-xs">
                        <span className="text-ink-muted">Overall Resolution Rate</span>
                        <span className="font-semibold text-[#22C55E] tabular-nums">
                          {overview.total_tickets > 0
                            ? `${((overview.resolved_tickets / overview.total_tickets) * 100).toFixed(1)}%`
                            : "0.0%"}
                        </span>
                      </div>
                    </div>
                  </ChartCard>
                </div>
              </div>

              {/* Row 3: 3-up Intelligence Row */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <ChartCard
                  title="Top Issue Categories"
                  subtitle="PS01 classification distribution across workspace"
                >
                  <CategoryBreakdownBars data={categories} />
                </ChartCard>

                <ChartCard
                  title="SLA Status Breakdown"
                  subtitle="On Track, Approaching, Overdue, Resolved, and No SLA"
                >
                  <SlaPerformanceChart data={slaData?.distribution || []} />
                </ChartCard>

                <section className="me-card rounded-xl p-5 space-y-3 flex flex-col">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-ink">Recent Triage Activity</h2>
                    <Link to="/tickets" className="text-xs font-medium text-ice hover:text-neon">
                      View all
                    </Link>
                  </div>
                  {overview.recent_activity.length === 0 ? (
                    <p className="text-xs text-ink-muted">No activity recorded yet.</p>
                  ) : (
                    <ul className="space-y-2.5 flex-1">
                      {overview.recent_activity.slice(0, 5).map((act) => (
                        <li
                          key={act.id}
                          className="text-xs border-l-2 border-electric pl-3 py-0.5"
                        >
                          <div className="text-ink line-clamp-2">{act.description}</div>
                          <div className="text-[11px] text-ink-muted mt-0.5">
                            {act.activity_type}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>

              {/* Row 4: Tickets Requiring Attention Table (matching reference bottom strip) */}
              <section className="me-card rounded-xl overflow-hidden">
                <div className="px-5 py-4 border-b border-line flex items-center justify-between gap-3">
                  <div>
                    <h2 className="text-sm font-semibold text-ink">
                      Tickets Requiring Immediate Attention
                    </h2>
                    <p className="text-xs text-ink-muted">
                      Active critical/high severity issues and nearest SLA deadlines.
                    </p>
                  </div>
                  <Link to="/board" className="text-xs font-medium text-ice hover:text-neon">
                    Open Action Board
                  </Link>
                </div>

                {overview.critical_priority_tickets.length === 0 &&
                overview.upcoming_sla_deadlines.length === 0 ? (
                  <div className="p-5 text-xs text-ink-muted">
                    No active priority tickets or pending SLA deadlines.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-line bg-nav/80 text-[11px] uppercase tracking-wider text-ink-muted">
                          <th className="py-2.5 px-4">Ticket</th>
                          <th className="py-2.5 px-4">Customer &amp; Subject</th>
                          <th className="py-2.5 px-4">Category</th>
                          <th className="py-2.5 px-4">Priority</th>
                          <th className="py-2.5 px-4">SLA Timer</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-line/60">
                        {[
                          ...overview.critical_priority_tickets,
                          ...overview.upcoming_sla_deadlines.filter(
                            (u) => !overview.critical_priority_tickets.some((c) => c.id === u.id)
                          ),
                        ]
                          .slice(0, 6)
                          .map((t) => (
                            <tr key={t.id} className="hover:bg-nav/60 transition-colors">
                              <td className="py-2.5 px-4 whitespace-nowrap">
                                <Link
                                  to={`/tickets/${t.id}`}
                                  className="font-semibold text-ice hover:text-neon hover:underline tabular-nums"
                                >
                                  {t.ticket_number}
                                </Link>
                              </td>
                              <td className="py-2.5 px-4 max-w-md">
                                <Link
                                  to={`/tickets/${t.id}`}
                                  className="font-medium text-ink hover:text-neon block truncate"
                                >
                                  {t.subject}
                                </Link>
                                <span className="text-[11px] text-ink-muted">
                                  {t.customer_email}
                                </span>
                              </td>
                              <td className="py-2.5 px-4 whitespace-nowrap">
                                <CategoryBadge category={t.category} />
                              </td>
                              <td className="py-2.5 px-4 whitespace-nowrap">
                                <PriorityBadge urgency={t.urgency} />
                              </td>
                              <td className="py-2.5 px-4 whitespace-nowrap">
                                <SLATimer
                                  slaStatus={t.sla_status}
                                  remainingText={t.sla_remaining_text}
                                />
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
