import { ArrowRight, Loader2, MessageSquare } from "lucide-react";
import { Link } from "react-router-dom";
import { CategoryBadge, PriorityBadge, SentimentBadge, StatusBadge } from "./PriorityBadge";
import { SLATimer } from "./SLATimer";

export function TicketCard({ ticket, onStatusChange, updating = false, onDragStart }) {
  const borderAccent =
    ticket.sla_status === "overdue"
      ? "border-l-4 border-l-rose-500"
      : ticket.sla_status === "approaching"
      ? "border-l-4 border-l-amber-500"
      : "";

  return (
    <div
      draggable={Boolean(onDragStart) && !updating}
      onDragStart={(e) => onDragStart?.(e, ticket)}
      className={`rounded-xl bg-white border border-slate-200 ${borderAccent} p-4 shadow-sm hover:border-cyan-300 hover:shadow transition space-y-3`}
    >
      <div className="flex items-center justify-between gap-2">
        <Link
          to={`/tickets/${ticket.id}`}
          className="text-xs font-semibold tracking-wide text-teal-700 hover:text-teal-800 tabular-nums"
        >
          {ticket.ticket_number}
        </Link>
        <StatusBadge status={ticket.status} />
      </div>

      <div className="min-w-0">
        <Link
          to={`/tickets/${ticket.id}`}
          className="block text-sm font-semibold text-slate-900 hover:text-teal-800 break-words"
        >
          {ticket.subject}
        </Link>
        <p className="mt-1 text-xs text-slate-600 break-all">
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
      />

      <div className="pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-1 text-slate-600 tabular-nums">
          <MessageSquare className="h-3.5 w-3.5 text-slate-400" />
          <span>
            {ticket.followup_count ?? 0} follow-up{(ticket.followup_count ?? 0) === 1 ? "" : "s"}
          </span>
        </span>

        <div className="flex items-center gap-2">
          {onStatusChange && (
            <div className="inline-flex items-center gap-1">
              {updating && <Loader2 className="h-3.5 w-3.5 animate-spin text-teal-600" />}
              <select
                aria-label={`Change status for ${ticket.ticket_number}`}
                value={ticket.status}
                disabled={updating}
                onChange={(e) => onStatusChange(ticket.id, e.target.value)}
                className="rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-xs text-slate-800 disabled:opacity-60"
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
            className="inline-flex items-center gap-1 font-medium text-teal-700 hover:text-teal-800"
          >
            <span>Open</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </div>
  );
}
