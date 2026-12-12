import { ArrowRight, Loader2, MessageSquare } from "lucide-react";
import { Link } from "react-router-dom";
import { CategoryBadge, PriorityBadge, SentimentBadge, StatusBadge } from "./PriorityBadge";
import { SLATimer } from "./SLATimer";

export function TicketCard({ ticket, onStatusChange, updating = false, onDragStart }) {
  const borderAccent =
    ticket.sla_status === "overdue"
      ? "border-l-4 border-l-[#EF4444]"
      : ticket.sla_status === "approaching"
      ? "border-l-4 border-l-[#F59E0B]"
      : "";

  return (
    <div
      draggable={Boolean(onDragStart) && !updating}
      onDragStart={(e) => onDragStart?.(e, ticket)}
      className={`me-card-interactive rounded-xl ${borderAccent} p-4 space-y-3`}
    >
      <div className="flex items-center justify-between gap-2">
        <Link
          to={`/tickets/${ticket.id}`}
          className="text-xs font-semibold tracking-wide text-ice hover:text-[#20B8C0] tabular-nums"
        >
          {ticket.ticket_number}
        </Link>
        <StatusBadge status={ticket.status} />
      </div>

      <div className="min-w-0">
        <Link
          to={`/tickets/${ticket.id}`}
          className="block text-sm font-semibold text-ink hover:text-[#20B8C0] break-words"
        >
          {ticket.subject}
        </Link>
        <p className="mt-1 text-xs text-ink-muted break-all">
          {ticket.customer_name
            ? `${ticket.customer_name} · ${ticket.customer_email}`
            : ticket.customer_email}
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5">
        <CategoryBadge category={ticket.category} />
        <PriorityBadge urgency={ticket.urgency} />
        <SentimentBadge sentiment={ticket.sentiment} />
      </div>

      <SLATimer
        slaStatus={ticket.sla_status}
        remainingText={ticket.sla_remaining_text}
        elapsedPercent={ticket.sla_elapsed_percent}
        isEscalated={ticket.is_escalated}
      />

      <div className="pt-2.5 border-t border-line/70 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-1 text-ink-muted tabular-nums">
          <MessageSquare className="h-3.5 w-3.5 text-ink-muted" />
          <span>
            {ticket.followup_count ?? 0} follow-up{(ticket.followup_count ?? 0) === 1 ? "" : "s"}
          </span>
        </span>

        <div className="flex items-center gap-2">
          {onStatusChange && (
            <div className="inline-flex items-center gap-1">
              {updating && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#20B8C0]" />}
              <select
                aria-label={`Change status for ${ticket.ticket_number}`}
                value={ticket.status}
                disabled={updating}
                onChange={(e) => onStatusChange(ticket.id, e.target.value)}
                className="rounded-md border border-line bg-canvas px-2 py-1 text-xs text-ink focus:border-[#20B8C0] disabled:opacity-60"
              >
                <option value="new">New</option>
                <option value="draft_ready">Draft Ready</option>
                <option value="ticket_created">Ticket Created</option>
                <option value="resolved">Resolved</option>
              </select>
            </div>
          )}
          <Link
            to={`/tickets/${ticket.id}`}
            className="inline-flex items-center gap-1 font-medium text-ice hover:text-[#20B8C0]"
          >
            <span>Open</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </div>
  );
}
