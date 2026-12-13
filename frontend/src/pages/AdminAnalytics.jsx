import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { ChartCard } from "../components/Charts";
import { fetchAdminAnalytics } from "../services/api";

const RANGES = [
  { value: "today", label: "Today" },
  { value: "7d", label: "Last 7 Days" },
  { value: "30d", label: "Last 30 Days" },
  { value: "90d", label: "Last 90 Days" },
  { value: "all", label: "All Time" },
];

export default function AdminAnalytics() {
  const [range, setRange] = useState("30d");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetchAdminAnalytics(range);
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load Platform Analytics.");
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const totals = data?.totals || {};
  const timeline = data?.timeline || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Analytics"
        subtitle="Cross-platform registration, email processing, AI classification, ticket creation, and feedback trends computed from live database records."
        actions={
          <>
            <select
              aria-label="Select analytics range"
              value={range}
              onChange={(e) => setRange(e.target.value)}
              className="rounded-lg border border-white/15 bg-[#182740] px-3 py-2 text-sm text-[#F7F8FA]"
            >
              {RANGES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={loadAnalytics}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
          </>
        }
      />

      {loading && <LoadingState message="Calculating platform analytics..." rows={4} />}
      {!loading && error && <ErrorState title="Unable to load analytics" message={error} onRetry={loadAnalytics} />}

      {!loading && !error && data && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              { label: "Registrations", val: totals.registrations ?? 0 },
              { label: "Emails Processed", val: totals.emails ?? 0 },
              { label: "AI Classifications", val: totals.ai_classifications ?? 0 },
              { label: "Tickets Created", val: totals.tickets ?? 0 },
              { label: "Gmail Connected", val: totals.gmail_connected ?? 0 },
              { label: "Feedback Entries", val: totals.feedback_count ?? 0 },
            ].map((k) => (
              <div key={k.label} className="me-card rounded-xl p-3.5">
                <div className="text-xs text-ink-muted">{k.label}</div>
                <div className="mt-1 text-xl font-bold text-ink tabular-nums">{k.val}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <ChartCard
              title="Email, AI & Ticket Volume Trends"
              subtitle="Daily counts over selected period"
            >
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={timeline}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Area type="monotone" dataKey="emails" name="Emails" stroke="#20B8C0" fill="#20B8C0" fillOpacity={0.2} />
                    <Area type="monotone" dataKey="ai_classifications" name="AI Classified" stroke="#101B2D" fill="#101B2D" fillOpacity={0.12} />
                    <Area type="monotone" dataKey="tickets" name="Tickets" stroke="#D6A84F" fill="#D6A84F" fillOpacity={0.18} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title="Registrations & Industry Breakdown"
              subtitle="Accounts created and industry segmentation"
            >
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.industry_distribution || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Accounts" fill="#101B2D" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>
        </>
      )}
    </div>
  );
}
