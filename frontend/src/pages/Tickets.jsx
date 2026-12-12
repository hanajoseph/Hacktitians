import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Inbox, RefreshCw, Ticket as TicketIcon } from "lucide-react";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { CategoryBadge, PriorityBadge, SentimentBadge, StatusBadge } from "../components/PriorityBadge";
import { SimulationBanner } from "../components/SimulationBanner";
import { SLATimer } from "../components/SLATimer";
import { fetchTickets } from "../services/api";

export default function Tickets({ onNotify }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const urgencyParam = searchParams.get("urgency") || "";
  const statusParam = searchParams.get("status") || "";
  const qParam = searchParams.get("q") || "";

  const loadTickets = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchTickets({
        urgency: urgencyParam,
        status: statusParam,
        q: qParam,
      });
      setTickets(data);
    } catch (err) {
      setError(err.message || "Failed to load tickets.");
    } finally {
      setLoading(false);
    }
  }, [qParam, statusParam, urgencyParam]);

  useEffect(() => {
    loadTickets();
  }, [loadTickets]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tickets"
        subtitle="Structured table view of all support tickets with live SLA deadlines."
        actions={
          <button
            type="button"
            onClick={loadTickets}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-3.5 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0] disabled:opacity-60 transition-colors"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
        }
      />

      <SimulationBanner onSimulated={loadTickets} onNotify={onNotify} />

      {(urgencyParam || statusParam || qParam) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface px-4 py-2.5 text-xs">
          <span className="text-ink">
            Active filter:{" "}
            <strong>
              {[urgencyParam && `urgency=${urgencyParam}`, statusParam && `status=${statusParam}`, qParam && `q=${qParam}`]
                .filter(Boolean)
                .join(", ")}
            </strong>
          </span>
          <button
            type="button"
            onClick={() => setSearchParams({})}
            className="font-medium text-[#0E7C82] hover:underline"
          >
            Clear filter
          </button>
        </div>
      )}

      {loading && <LoadingState message="Loading tickets..." rows={5} />}

      {!loading && error && (
        <ErrorState title="Could not load tickets" message={error} onRetry={loadTickets} />
      )}

      {!loading && !error && tickets.length === 0 && (
        <EmptyState
          icon={TicketIcon}
          title="No tickets yet"
          description="Ingest an email or load the synthetic sample dataset in Smart Inbox to create tickets."
          action={
            <Link
              to="/inbox"
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white transition-all"
            >
              <Inbox className="h-4 w-4" />
              <span>Open Smart Inbox</span>
            </Link>
          }
        />
      )}

      {!loading && !error && tickets.length > 0 && (
        <div className="me-card rounded-xl overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface-muted/70 text-xs uppercase text-ink-muted">
                <th className="py-3 px-4">Ticket</th>
                <th className="py-3 px-4">Customer &amp; Subject</th>
                <th className="py-3 px-4">Classification</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">SLA</th>
                <th className="py-3 px-4">Follow-ups</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {tickets.map((t) => (
                <tr key={t.id} className="hover:bg-canvas transition-colors">
                  <td className="py-3 px-4 whitespace-nowrap">
                    <Link
                      to={`/tickets/${t.id}`}
                      className="font-semibold text-ice hover:text-[#20B8C0] hover:underline tabular-nums"
                    >
                      {t.ticket_number}
                    </Link>
                  </td>
                  <td className="py-3 px-4 max-w-md">
                    <Link to={`/tickets/${t.id}`} className="font-medium text-ink hover:text-[#20B8C0] block">
                      {t.subject}
                    </Link>
                    <div className="text-xs text-ink-muted break-all">
                      {t.customer_name ? `${t.customer_name} · ${t.customer_email}` : t.customer_email}
                    </div>
                  </td>
                  <td className="py-3 px-4">
                    <div className="flex flex-wrap gap-1.5">
                      <CategoryBadge category={t.category} />
                      <PriorityBadge urgency={t.urgency} />
                      <SentimentBadge sentiment={t.sentiment} />
                    </div>
                  </td>
                  <td className="py-3 px-4">
                    <StatusBadge status={t.status} />
                  </td>
                  <td className="py-3 px-4">
                    <SLATimer
                      slaStatus={t.sla_status}
                      remainingText={t.sla_remaining_text}
                      elapsedPercent={t.sla_elapsed_percent}
                      isEscalated={t.is_escalated}
                    />
                  </td>
                  <td className="py-3 px-4 tabular-nums text-ink-muted">{t.followup_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
