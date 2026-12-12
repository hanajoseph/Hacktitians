import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Loader2,
  Mail,
  RotateCcw,
  Save,
  Sparkles,
} from "lucide-react";
import {
  ConfirmDialog,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/Feedback";
import {
  CategoryBadge,
  PriorityBadge,
  SentimentBadge,
  StatusBadge,
} from "../components/PriorityBadge";
import { SLATimer } from "../components/SLATimer";
import {
  fetchTicket,
  generateTicketReply,
  reopenTicket,
  resolveTicket,
  updateTicket,
  updateTicketStatus,
} from "../services/api";

function formatIST(isoStr) {
  if (!isoStr) return "—";
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(isoStr));
  } catch {
    return isoStr;
  }
}

export default function TicketDetails({ onNotify }) {
  const { ticketId } = useParams();
  const [ticket, setTicket] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [draftText, setDraftText] = useState("");
  const [notesText, setNotesText] = useState("");
  const [busyAction, setBusyAction] = useState("");
  const [confirmResolveOpen, setConfirmResolveOpen] = useState(false);

  const loadTicket = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchTicket(ticketId);
      setTicket(data);
      setDraftText(data.reply_draft || "");
      setNotesText(data.internal_notes || "");
    } catch (err) {
      setError(err.message || "Failed to load ticket.");
    } finally {
      setLoading(false);
    }
  }, [ticketId]);

  useEffect(() => {
    loadTicket();
  }, [loadTicket]);

  async function handleStatusChange(nextStatus) {
    setBusyAction("status");
    try {
      const updated = await updateTicketStatus(ticketId, nextStatus);
      setTicket(updated);
      onNotify?.({
        type: "success",
        title: "Status updated",
        message: `${updated.ticket_number} moved to ${updated.status}.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Status update failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleGenerateReply() {
    setBusyAction("generate");
    try {
      const updated = await generateTicketReply(ticketId);
      setTicket(updated);
      setDraftText(updated.reply_draft || "");
      onNotify?.({
        type: "success",
        title: "Reply draft generated",
        message: "Draft grounded in ticket context and conversation history.",
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Generation failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleSaveDraft() {
    setBusyAction("save_draft");
    try {
      const updated = await updateTicket(ticketId, { reply_draft: draftText });
      setTicket(updated);
      onNotify?.({
        type: "success",
        title: "Draft saved",
        message: `Reply draft updated for ${updated.ticket_number}.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Could not save draft", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleSaveNotes() {
    setBusyAction("save_notes");
    try {
      const updated = await updateTicket(ticketId, { internal_notes: notesText });
      setTicket(updated);
      onNotify?.({
        type: "success",
        title: "Notes saved",
        message: "Internal notes persisted.",
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Could not save notes", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleResolve() {
    setConfirmResolveOpen(false);
    setBusyAction("resolve");
    try {
      const updated = await resolveTicket(ticketId, notesText);
      setTicket(updated);
      onNotify?.({
        type: "success",
        title: "Ticket resolved",
        message: `${updated.ticket_number} resolved and active SLA stopped.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Resolve failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleReopen() {
    setBusyAction("reopen");
    try {
      const updated = await reopenTicket(ticketId, "ticket_created");
      setTicket(updated);
      onNotify?.({
        type: "success",
        title: "Ticket reopened",
        message: `${updated.ticket_number} reopened and SLA resumed.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Reopen failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <PageHeader title="Ticket Details" subtitle="Loading conversation and SLA context..." />
        <LoadingState message="Fetching ticket details..." rows={5} />
      </div>
    );
  }

  if (error || !ticket) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Ticket Details"
          actions={
            <Link
              to="/board"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Back to Action Board</span>
            </Link>
          }
        />
        <ErrorState
          title="Unable to load ticket"
          message={error || "Ticket not found."}
          onRetry={loadTicket}
        />
      </div>
    );
  }

  const emails = ticket.emails || [];
  const activities = ticket.activities || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${ticket.ticket_number} · ${ticket.subject}`}
        subtitle={`Customer: ${
          ticket.customer_name ? `${ticket.customer_name} (${ticket.customer_email})` : ticket.customer_email
        } · Created ${formatIST(ticket.created_at_ist || ticket.created_at)} IST`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/board"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Board</span>
            </Link>

            <select
              aria-label="Ticket workflow status"
              value={ticket.status}
              disabled={Boolean(busyAction)}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800"
            >
              <option value="new">New</option>
              <option value="draft_ready">Draft Ready</option>
              <option value="ticket_created">Ticket Created</option>
              <option value="resolved">Resolved</option>
            </select>

            {ticket.status !== "resolved" ? (
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => setConfirmResolveOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition"
              >
                <CheckCircle2 className="h-4 w-4" />
                <span>Resolve Ticket</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={handleReopen}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 disabled:opacity-60 px-3.5 py-2 text-sm font-medium text-amber-900 transition"
              >
                <RotateCcw className="h-4 w-4" />
                <span>Reopen Ticket</span>
              </button>
            )}
          </div>
        }
      />

      {/* Status + SLA Banner */}
      <div className="rounded-xl bg-white border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={ticket.status} />
          <CategoryBadge category={ticket.category} />
          <PriorityBadge urgency={ticket.urgency} />
          <SentimentBadge sentiment={ticket.sentiment} />
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 tabular-nums">
            {ticket.followup_count} follow-up{ticket.followup_count === 1 ? "" : "s"}
          </span>
        </div>

        <SLATimer
          slaStatus={ticket.sla_status}
          remainingText={ticket.sla_remaining_text}
          deadlineText={
            ticket.sla_deadline_ist
              ? `Due ${formatIST(ticket.sla_deadline_ist)} IST`
              : undefined
          }
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        {/* Left/Center: Conversation Thread + Editable Reply Draft */}
        <div className="lg:col-span-2 space-y-6">
          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">
                Conversation History ({emails.length} message{emails.length === 1 ? "" : "s"})
              </h2>
            </div>

            <div className="space-y-4">
              {emails.map((msg, index) => (
                <article
                  key={msg.id}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2 font-medium text-slate-800">
                      <Mail className="h-3.5 w-3.5 text-teal-600" />
                      <span>
                        #{index + 1} ·{" "}
                        {msg.sender_name ? `${msg.sender_name} <${msg.sender_email}>` : msg.sender_email}
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-1 text-slate-500 tabular-nums">
                      <Clock className="h-3.5 w-3.5" />
                      {formatIST(msg.received_at_ist || msg.received_at)} IST
                    </span>
                  </div>

                  <div className="text-sm font-semibold text-slate-900">{msg.subject}</div>
                  <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700 bg-white rounded-lg border border-slate-200 p-3.5">
                    {msg.body}
                  </pre>

                  {msg.reasoning_tags && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {[
                        ...(msg.reasoning_tags.category || []),
                        ...(msg.reasoning_tags.urgency || []),
                        ...(msg.reasoning_tags.sentiment || []),
                        ...(msg.reasoning_tags.threading?.reasons || []),
                      ].map((tag, idx) => (
                        <span
                          key={`${tag}-${idx}`}
                          className="rounded bg-white border border-slate-200 px-2 py-0.5 text-[11px] text-slate-600"
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </article>
              ))}
            </div>
          </section>

          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Reply Draft</h2>
                <p className="text-xs text-slate-500">
                  Grounded in ticket context without inventing order status or unauthorized refunds.
                </p>
              </div>
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={handleGenerateReply}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-300 bg-cyan-50 hover:bg-cyan-100 disabled:opacity-60 px-3 py-1.5 text-xs font-medium text-cyan-900 transition"
              >
                {busyAction === "generate" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                <span>{draftText ? "Regenerate Draft" : "Generate Draft"}</span>
              </button>
            </div>

            <textarea
              rows={7}
              aria-label="Editable reply draft"
              value={draftText}
              onChange={(e) => setDraftText(e.target.value)}
              placeholder="Click Generate Draft or write your reply here..."
              className="w-full rounded-lg border border-slate-300 p-3 text-sm text-slate-800 focus:border-cyan-500 focus:outline-none"
            />

            <div className="flex justify-end">
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={handleSaveDraft}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-60 px-4 py-2 text-sm font-medium text-cyan-300 transition"
              >
                <Save className="h-4 w-4" />
                <span>{busyAction === "save_draft" ? "Saving..." : "Save Draft"}</span>
              </button>
            </div>
          </section>
        </div>

        {/* Right Column: Extracted Info, Notes, Activity Log */}
        <div className="space-y-6">
          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Extracted Issue Details</h2>
            <dl className="text-xs space-y-2.5">
              <div>
                <dt className="text-slate-500">Issue Summary</dt>
                <dd className="mt-0.5 text-slate-900 font-medium">{ticket.summary || "—"}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Requested Action</dt>
                <dd className="mt-0.5 text-slate-900">{ticket.requested_action || "—"}</dd>
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1 border-t border-slate-100">
                <div>
                  <dt className="text-slate-500">Order ID</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    {ticket.order_id || "Not provided"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Account ID</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    {ticket.account_id || "Not provided"}
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Phone</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    {ticket.phone || "Not provided"}
                  </dd>
                </div>
              </div>
            </dl>
          </section>

          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Internal Notes</h2>
            <textarea
              rows={4}
              aria-label="Internal operator notes"
              value={notesText}
              onChange={(e) => setNotesText(e.target.value)}
              placeholder="Add internal triage or escalation notes..."
              className="w-full rounded-lg border border-slate-300 p-2.5 text-xs text-slate-800 focus:border-cyan-500 focus:outline-none"
            />
            <button
              type="button"
              disabled={Boolean(busyAction)}
              onClick={handleSaveNotes}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 transition"
            >
              <Save className="h-3.5 w-3.5" />
              <span>{busyAction === "save_notes" ? "Saving..." : "Save Notes"}</span>
            </button>
          </section>

          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Activity Timeline</h2>
            {activities.length === 0 ? (
              <p className="text-xs text-slate-500">No activity recorded yet.</p>
            ) : (
              <ul className="space-y-2.5">
                {activities.map((act) => (
                  <li key={act.id} className="text-xs border-l-2 border-cyan-500 pl-3 py-0.5">
                    <div className="font-medium text-slate-800">{act.description}</div>
                    <div className="text-[11px] text-slate-500 tabular-nums mt-0.5">
                      {act.activity_type} · {formatIST(act.created_at)} IST
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      <ConfirmDialog
        open={confirmResolveOpen}
        title={`Resolve ${ticket.ticket_number}?`}
        description="Resolving this ticket will mark it Resolved and stop its active SLA countdown."
        confirmLabel="Resolve Ticket"
        onConfirm={handleResolve}
        onCancel={() => setConfirmResolveOpen(false)}
      />
    </div>
  );
}
