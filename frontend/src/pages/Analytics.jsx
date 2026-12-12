import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BarChart3,
  CheckCircle2,
  Clock,
  CopyX,
  GitMerge,
  Inbox,
  Mail,
  RefreshCw,
  ShieldCheck,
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

export default function Analytics() {
  const [overview, setOverview] = useState(null);
  const [categories, setCategories] = useState([]);
  const [urgency, setUrgency] = useState([]);
  const [sla, setSla] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ov, cats, urg, slaRes] = await Promise.all([
        fetchAnalyticsOverview(),
        fetchAnalyticsCategories(),
        fetchAnalyticsUrgency(),
        fetchAnalyticsSLA(),
      ]);
      setOverview(ov);
      setCategories(cats);
      setUrgency(urg);
      setSla(slaRes);
    } catch (err) {
      setError(err.message || "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        subtitle="Real-time metrics across classification, urgency, SLA compliance, duplicate prevention, and follow-up threading."
        actions={
          <button
            type="button"
            onClick={loadAnalytics}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60 transition"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh Analytics</span>
          </button>
        }
      />

      {loading && <LoadingState message="Loading analytics from SQLite..." rows={4} />}

      {!loading && error && (
        <ErrorState title="Could not load Analytics" message={error} onRetry={loadAnalytics} />
      )}

      {!loading && !error && overview && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            <StatCard
              label="Processed Emails"
              value={overview.total_emails}
              hint={`${overview.total_tickets} total tickets`}
              icon={Mail}
              accent="cyan"
            />
            <StatCard
              label="Resolved / Open"
              value={`${overview.resolved_tickets} / ${overview.open_tickets}`}
              hint="Ticket lifecycle ratio"
              icon={CheckCircle2}
              accent="teal"
            />
            <StatCard
              label="SLA Compliance"
              value={
                overview.sla_compliance_percent !== null
                  ? `${overview.sla_compliance_percent}%`
                  : "—"
              }
              hint="Tracked non-spam tickets"
              icon={ShieldCheck}
              accent="teal"
            />
            <StatCard
              label="Avg Resolution"
              value={formatHours(overview.avg_resolution_hours)}
              hint="Mean hours to resolve"
              icon={Clock}
              accent="slate"
            />
            <StatCard
              label="Duplicates Blocked"
              value={overview.duplicates_prevented}
              hint="Prevented at ingestion"
              icon={CopyX}
              accent="amber"
            />
            <StatCard
              label="Merged Follow-ups"
              value={overview.merged_followups}
              hint="Context-threaded replies"
              icon={GitMerge}
              accent="cyan"
            />
          </div>

          {overview.total_emails === 0 ? (
            <EmptyState
              icon={BarChart3}
              title="No analytics data yet"
              description="Ingest emails or load the synthetic sample dataset in Smart Inbox to populate charts."
              action={
                <Link
                  to="/inbox"
                  className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 px-4 py-2 text-sm font-medium text-white"
                >
                  <Inbox className="h-4 w-4" />
                  <span>Open Smart Inbox</span>
                </Link>
              }
            />
          ) : (
            <>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <ChartCard
                  title="Category-wise Distribution"
                  subtitle="Processed emails and tickets by category"
                >
                  <CategoryDistributionChart data={categories} />
                </ChartCard>

                <ChartCard
                  title="Urgency-wise Distribution"
                  subtitle="Ticket counts across Critical, High, Medium, and Low"
                >
                  <UrgencyDistributionChart data={urgency} />
                </ChartCard>

                <ChartCard
                  title="Daily Email Volume (IST)"
                  subtitle="Emails received and tickets created per day"
                >
                  <EmailVolumeChart data={overview.daily_volume} />
                </ChartCard>

                <ChartCard
                  title="SLA Status Breakdown"
                  subtitle="On Track, Approaching Deadline, Overdue, Resolved, and No Active SLA"
                >
                  <SlaPerformanceChart data={sla?.distribution || []} />
                </ChartCard>
              </div>

              <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm overflow-x-auto">
                <h2 className="text-sm font-semibold text-slate-900 mb-3">
                  Category Summary Table
                </h2>
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Category</th>
                      <th className="py-2 px-4">Emails</th>
                      <th className="py-2 px-4">Tickets</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {categories.map((row) => (
                      <tr key={row.category}>
                        <td className="py-2.5 pr-4 font-medium text-slate-900">{row.label}</td>
                        <td className="py-2.5 px-4 tabular-nums text-slate-700">{row.email_count}</td>
                        <td className="py-2.5 px-4 tabular-nums text-slate-700">{row.ticket_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
