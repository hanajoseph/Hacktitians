import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Columns3, Inbox, RefreshCw, Search } from "lucide-react";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { SimulationBanner } from "../components/SimulationBanner";
import { TicketCard } from "../components/TicketCard";
import { fetchTickets, updateTicketStatus } from "../services/api";

const COLUMNS = [
  { id: "new", title: "New", accent: "border-t-ink" },
  { id: "draft_ready", title: "Draft Ready", accent: "border-t-[#F59E0B]" },
  { id: "ticket_created", title: "Ticket Created", accent: "border-t-[#20B8C0]" },
  { id: "resolved", title: "Resolved", accent: "border-t-[#22C55E]" },
];

const URGENCY_RANK = { critical: 0, high: 1, medium: 2, low: 3 };
const SLA_RANK = { overdue: 0, approaching: 1, on_track: 2, no_sla: 3, resolved: 4 };

export default function TicketBoard({ onNotify }) {
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [updatingId, setUpdatingId] = useState(null);
  const [dragOverCol, setDragOverCol] = useState("");

  const [searchText, setSearchText] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("");
  const [slaFilter, setSlaFilter] = useState("");
  const [sortBy, setSortBy] = useState("priority");

  const loadTickets = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchTickets();
      setTickets(data);
    } catch (err) {
      setError(err.message || "Failed to load tickets.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTickets();
  }, [loadTickets]);

  async function handleStatusChange(ticketId, nextStatus) {
    const existing = tickets.find((t) => t.id === ticketId);
    if (!existing || existing.status === nextStatus) return;

    setUpdatingId(ticketId);
    try {
      const updated = await updateTicketStatus(ticketId, nextStatus);
      setTickets((prev) => prev.map((t) => (t.id === ticketId ? updated : t)));
      onNotify?.({
        type: "success",
        title: "Ticket moved",
        message: `${updated.ticket_number} moved to ${updated.status}.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Status update failed", message: err.message });
    } finally {
      setUpdatingId(null);
    }
  }

  function handleDragStart(e, ticket) {
    e.dataTransfer.setData("text/plain", String(ticket.id));
  }

  function handleDrop(e, columnId) {
    e.preventDefault();
    setDragOverCol("");
    const idStr = e.dataTransfer.getData("text/plain");
    const parsedId = Number(idStr);
    if (!Number.isNaN(parsedId) && parsedId > 0) {
      handleStatusChange(parsedId, columnId);
    }
  }

  const filteredAndSorted = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    const filtered = tickets.filter((t) => {
      if (categoryFilter && t.category !== categoryFilter) return false;
      if (urgencyFilter && t.urgency !== urgencyFilter) return false;
      if (slaFilter && t.sla_status !== slaFilter) return false;
      if (q) {
        const hay = `${t.ticket_number} ${t.subject} ${t.customer_email} ${t.customer_name || ""} ${
          t.order_id || ""
        }`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    return [...filtered].sort((a, b) => {
      if (sortBy === "followups") {
        return (b.followup_count || 0) - (a.followup_count || 0);
      }
      if (sortBy === "newest") {
        return new Date(b.created_at) - new Date(a.created_at);
      }
      const slaDiff = (SLA_RANK[a.sla_status] ?? 9) - (SLA_RANK[b.sla_status] ?? 9);
      if (slaDiff !== 0) return slaDiff;
      const urgDiff = (URGENCY_RANK[a.urgency] ?? 9) - (URGENCY_RANK[b.urgency] ?? 9);
      if (urgDiff !== 0) return urgDiff;
      return new Date(b.created_at) - new Date(a.created_at);
    });
  }, [tickets, searchText, categoryFilter, urgencyFilter, slaFilter, sortBy]);

  const byColumn = useMemo(() => {
    const map = { new: [], draft_ready: [], ticket_created: [], resolved: [] };
    for (const ticket of filteredAndSorted) {
      if (map[ticket.status]) {
        map[ticket.status].push(ticket);
      }
    }
    return map;
  }, [filteredAndSorted]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Action Board"
        subtitle="Manage support tickets across workflow stages with live SLA priority and status moves."
        actions={
          <button
            type="button"
            onClick={loadTickets}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-3.5 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0] disabled:opacity-60 transition-colors"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh Board</span>
          </button>
        }
      />

      <SimulationBanner onSimulated={loadTickets} onNotify={onNotify} />

      <div className="me-card rounded-xl p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="h-4 w-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search ticket #, customer, subject, order ID..."
              aria-label="Search tickets on board"
              className="w-full rounded-lg border border-line bg-canvas pl-9 pr-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter board by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All Categories</option>
            <option value="bug_report">Bug Report</option>
            <option value="refund_request">Refund Request</option>
            <option value="general_inquiry">General Inquiry</option>
            <option value="spam">Spam</option>
          </select>

          <select
            aria-label="Filter board by urgency"
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All Urgencies</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>

          <select
            aria-label="Filter board by SLA state"
            value={slaFilter}
            onChange={(e) => setSlaFilter(e.target.value)}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All SLA States</option>
            <option value="overdue">Overdue</option>
            <option value="approaching">Approaching Deadline</option>
            <option value="on_track">On Track</option>
            <option value="resolved">Resolved</option>
            <option value="no_sla">No Active SLA</option>
          </select>

          <select
            aria-label="Sort board tickets"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="priority">Sort: SLA &amp; Urgency</option>
            <option value="newest">Sort: Newest First</option>
            <option value="followups">Sort: Most Follow-ups</option>
          </select>
        </div>
      </div>

      {loading && <LoadingState message="Loading tickets and live SLA timers..." rows={4} />}

      {!loading && error && (
        <ErrorState title="Could not load Action Board" message={error} onRetry={loadTickets} />
      )}

      {!loading && !error && tickets.length === 0 && (
        <EmptyState
          icon={Columns3}
          title="No tickets on the board yet"
          description="Ingest an email or load the synthetic sample inbox in Smart Inbox to create prioritized support tickets."
          action={
            <Link
              to="/inbox"
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white transition-all"
            >
              <Inbox className="h-4 w-4" />
              <span>Go to Smart Inbox</span>
            </Link>
          }
        />
      )}

      {!loading && !error && tickets.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 items-start">
          {COLUMNS.map((col) => {
            const colTickets = byColumn[col.id] || [];
            const isOver = dragOverCol === col.id;
            return (
              <section
                key={col.id}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOverCol(col.id);
                }}
                onDragLeave={() => setDragOverCol("")}
                onDrop={(e) => handleDrop(e, col.id)}
                className={`rounded-xl bg-surface-muted/85 border border-t-4 ${col.accent} ${
                  isOver
                    ? "border-[#20B8C0] bg-sage"
                    : "border-line"
                } p-3.5 shadow-sm min-h-[300px] flex flex-col gap-3 transition-all`}
              >
                <div className="flex items-center justify-between px-1 pb-2 border-b border-line">
                  <h2 className="text-sm font-semibold text-ink">{col.title}</h2>
                  <span className="rounded-full bg-surface border border-line px-2.5 py-0.5 text-xs font-semibold text-ice tabular-nums">
                    {colTickets.length}
                  </span>
                </div>

                {colTickets.length === 0 ? (
                  <div className="flex-1 flex items-center justify-center py-10 text-center">
                    <p className="text-xs text-ink-muted">No tickets in {col.title}</p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {colTickets.map((ticket) => (
                      <TicketCard
                        key={ticket.id}
                        ticket={ticket}
                        updating={updatingId === ticket.id}
                        onStatusChange={handleStatusChange}
                        onDragStart={handleDragStart}
                      />
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
