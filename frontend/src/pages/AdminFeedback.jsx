import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { MessageSquareHeart, RefreshCw, Search } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { ChartCard } from "../components/Charts";
import { fetchAdminFeedback, updateAdminFeedback } from "../services/api";

export default function AdminFeedback({ onNotify }) {
  const [searchParams] = useSearchParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [rating, setRating] = useState("");
  const [category, setCategory] = useState(searchParams.get("category") || "all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [notes, setNotes] = useState({});
  const [busyId, setBusyId] = useState(null);

  useEffect(() => {
    const c = searchParams.get("category");
    if (c) setCategory(c);
  }, [searchParams]);

  const loadFeedback = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetchAdminFeedback({ q, rating, category, status: statusFilter });
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load customer feedback.");
    } finally {
      setLoading(false);
    }
  }, [category, q, rating, statusFilter]);

  useEffect(() => {
    loadFeedback();
  }, [loadFeedback]);

  async function handleStatusChange(item, nextStatus) {
    setBusyId(item.id);
    try {
      const updated = await updateAdminFeedback(item.id, {
        status: nextStatus,
        admin_note: notes[item.id] ?? item.admin_note ?? null,
      });
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((row) => (row.id === item.id ? updated : row)),
            }
          : prev
      );
      onNotify?.({
        type: "success",
        title: "Feedback updated",
        message: `Marked review #${item.id} as ${nextStatus}.`,
      });
      loadFeedback();
    } catch (err) {
      onNotify?.({ type: "error", title: "Update failed", message: err.message });
    } finally {
      setBusyId(null);
    }
  }

  const s = data?.summary || {};
  const items = data?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Customer Reviews & Feedback"
        subtitle="Inspect genuine 1–5 star ratings, suggestions, and feature requests submitted by MailPilot users."
        actions={
          <button
            type="button"
            onClick={loadFeedback}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh Reviews</span>
          </button>
        }
      />

      {loading && <LoadingState message="Loading reviews and rating breakdown..." rows={4} />}
      {!loading && error && <ErrorState title="Unable to load feedback" message={error} onRetry={loadFeedback} />}

      {!loading && !error && data && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              { label: "Total Reviews", val: s.total_reviews ?? 0 },
              {
                label: "Average Rating",
                val: s.average_rating !== null && s.average_rating !== undefined ? `${s.average_rating} ★` : "—",
              },
              { label: "Positive (4–5 ★)", val: s.positive_feedback ?? 0 },
              { label: "Negative (1–2 ★)", val: s.negative_feedback ?? 0 },
              { label: "Pending", val: s.pending_feedback ?? 0 },
              { label: "Resolved", val: s.resolved_feedback ?? 0 },
            ].map((k) => (
              <div key={k.label} className="me-card rounded-xl p-3.5">
                <div className="text-xs text-ink-muted">{k.label}</div>
                <div className="mt-1 text-xl font-bold text-ink tabular-nums">{k.val}</div>
              </div>
            ))}
          </div>

          <ChartCard
            title="Star Rating Distribution"
            subtitle={`5★ (${s.five_star ?? 0}) · 4★ (${s.four_star ?? 0}) · 3★ (${s.three_star ?? 0}) · 2★ (${s.two_star ?? 0}) · 1★ (${s.one_star ?? 0})`}
          >
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.rating_distribution || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="stars" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#20B8C0" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <div className="me-card rounded-xl p-4 flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="h-4 w-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search review title, message, or user..."
                className="w-full rounded-lg border border-line bg-canvas pl-9 pr-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              />
            </div>
            <select
              aria-label="Filter by rating"
              value={rating}
              onChange={(e) => setRating(e.target.value)}
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink"
            >
              <option value="">All Ratings</option>
              {[5, 4, 3, 2, 1].map((r) => (
                <option key={r} value={r}>
                  {r} Star{r > 1 ? "s" : ""}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by feedback category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink"
            >
              <option value="all">All Categories</option>
              {[
                "User Experience",
                "Design and Interface",
                "Email Management",
                "AI Classification",
                "Customer Support",
                "Performance",
                "Bug Report",
                "Feature Request",
                "Other",
              ].map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by feedback status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink"
            >
              <option value="all">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="reviewed">Reviewed</option>
              <option value="resolved">Resolved</option>
            </select>
          </div>

          {items.length === 0 ? (
            <EmptyState
              icon={MessageSquareHeart}
              title="No customer reviews found"
              description="No reviews match the current filter criteria, or users have not submitted feedback yet."
            />
          ) : (
            <div className="space-y-3">
              {items.map((item) => (
                <article key={item.id} className="me-card rounded-xl p-5 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-gold-ink text-sm">
                          {"★".repeat(item.rating)}
                          {"☆".repeat(5 - item.rating)}
                        </span>
                        <span className="rounded-full bg-surface-muted border border-line px-2 py-0.5 text-[11px] font-medium text-ink">
                          {item.category}
                        </span>
                        <span className="text-xs text-ink-muted">
                          by <strong className="text-ink">{item.user_name}</strong> ({item.user_email})
                        </span>
                      </div>
                      <h3 className="mt-1 text-base font-semibold text-ink">{item.title}</h3>
                    </div>
                    <div className="text-right text-xs text-ink-muted">
                      <div className="font-semibold capitalize text-ink">{item.status}</div>
                      <div>{item.created_at_ist} IST</div>
                    </div>
                  </div>
                  <p className="text-sm text-ink">{item.message}</p>
                  {item.suggestions && (
                    <p className="text-xs text-ink-muted">
                      <strong className="text-ink">Suggestion:</strong> {item.suggestions}
                    </p>
                  )}
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-line">
                    <input
                      type="text"
                      value={notes[item.id] ?? item.admin_note ?? ""}
                      onChange={(e) => setNotes((p) => ({ ...p, [item.id]: e.target.value }))}
                      placeholder="Internal admin note..."
                      className="flex-1 min-w-[200px] rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs text-ink"
                    />
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => handleStatusChange(item, "reviewed")}
                      className="rounded-lg border border-line bg-surface hover:bg-surface-muted px-3 py-1.5 text-xs font-medium text-ink"
                    >
                      Mark Reviewed
                    </button>
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => handleStatusChange(item, "resolved")}
                      className="rounded-lg bg-[#20B8C0] hover:bg-[#199BA2] px-3 py-1.5 text-xs font-medium text-white"
                    >
                      Mark Resolved
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
