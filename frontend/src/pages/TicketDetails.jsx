import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  GitMerge,
  Loader2,
  Mail,
  RotateCcw,
  Save,
  Scissors,
  Send,
  ShieldCheck,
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
  fetchTickets,
  generateTicketReply,
  mergeTickets,
  reopenTicket,
  resolveTicket,
  sendTicketReply,
  splitTicket,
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
  const navigate = useNavigate();
  const [ticket, setTicket] = useState(null);
  const [otherTickets, setOtherTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [draftText, setDraftText] = useState("");
  const [replyTone, setReplyTone] = useState("professional");
  const [notesText, setNotesText] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [mergeSourceId, setMergeSourceId] = useState("");
  const [splitEmailIds, setSplitEmailIds] = useState([]);
  const [busyAction, setBusyAction] = useState("");
  const [confirmResolveOpen, setConfirmResolveOpen] = useState(false);
  const [confirmSendOpen, setConfirmSendOpen] = useState(false);
  const [confirmMergeOpen, setConfirmMergeOpen] = useState(false);

  const loadTicket = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [data, allTickets] = await Promise.all([
        fetchTicket(ticketId),
        fetchTickets().catch(() => []),
      ]);
      setTicket(data);
      setDraftText(data.reply_draft || "");
      setNotesText(data.internal_notes || "");
      setSplitEmailIds([]);
      setOtherTickets(
        (allTickets || []).filter((item) => String(item.id) !== String(ticketId))
      );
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
      const updated = await generateTicketReply(ticketId, replyTone);
      setTicket(updated);
      setDraftText(updated.reply_draft || "");
      onNotify?.({
        type: "success",
        title: "Reply draft generated",
        message: `Generated ${replyTone} draft grounded in full conversation history.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Generation failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleCopyDraft() {
    if (!draftText.trim()) return;
    try {
      await navigator.clipboard.writeText(draftText);
      onNotify?.({
        type: "success",
        title: "Copied reply",
        message: "Reply draft copied to clipboard.",
      });
    } catch {
      onNotify?.({
        type: "error",
        title: "Copy blocked",
        message: "Could not access clipboard; select text manually.",
      });
    }
  }

  async function handleSendViaGmail() {
    setConfirmSendOpen(false);
    if (!draftText.trim()) return;
    setBusyAction("send_gmail");
    try {
      const res = await sendTicketReply(ticketId, {
        reply_text: draftText,
        confirm_send: true,
      });
      setTicket(res.ticket);
      onNotify?.({
        type: "success",
        title: "Reply sent via Gmail",
        message: res.detail,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Gmail send failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleFieldOverride(field, value) {
    setBusyAction(`override_${field}`);
    try {
      const updated = await updateTicket(ticketId, {
        [field]: value,
        reason: overrideReason.trim() || `Manual ${field} override from Ticket Details`,
      });
      setTicket(updated);
      setOverrideReason("");
      onNotify?.({
        type: "success",
        title: "Human correction saved",
        message: `${field} updated to ${value} and logged to audit history.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Override failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  async function handleMergeTicket() {
    setConfirmMergeOpen(false);
    if (!mergeSourceId) return;
    setBusyAction("merge");
    try {
      const updated = await mergeTickets(ticketId, {
        source_ticket_id: Number(mergeSourceId),
        reason: overrideReason.trim() || "Manual ticket merge by operator",
      });
      setTicket(updated);
      setMergeSourceId("");
      setOverrideReason("");
      const allTickets = await fetchTickets().catch(() => []);
      setOtherTickets(
        (allTickets || []).filter((item) => String(item.id) !== String(ticketId))
      );
      onNotify?.({
        type: "success",
        title: "Tickets merged",
        message: `Selected ticket merged into ${updated.ticket_number}.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Merge failed", message: err.message });
    } finally {
      setBusyAction("");
    }
  }

  function toggleSplitEmail(emailId) {
    setSplitEmailIds((prev) =>
      prev.includes(emailId) ? prev.filter((id) => id !== emailId) : [...prev, emailId]
    );
  }

  async function handleSplitSelected() {
    if (splitEmailIds.length === 0) return;
    setBusyAction("split");
    try {
      const res = await splitTicket(ticketId, {
        email_ids: splitEmailIds,
        reason: overrideReason.trim() || "Manual ticket split by operator",
      });
      setTicket(res.source_ticket);
      setSplitEmailIds([]);
      onNotify?.({
        type: "success",
        title: "Ticket split",
        message: `Created ${res.new_ticket.ticket_number} from selected email(s).`,
      });
      navigate(`/tickets/${res.new_ticket.id}`);
    } catch (err) {
      onNotify?.({ type: "error", title: "Split failed", message: err.message });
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
              className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-3.5 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0]"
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
  const auditLogs = ticket.audit_logs || [];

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
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-[#182740] px-3 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0]"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Board</span>
            </Link>

            <select
              aria-label="Ticket workflow status"
              value={ticket.status}
              disabled={Boolean(busyAction)}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="rounded-lg border border-line bg-surface px-3 py-2 text-sm font-medium text-ink focus:border-[#20B8C0] focus:outline-none"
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
                className="inline-flex items-center gap-1.5 rounded-lg me-primary-glow disabled:opacity-60 px-3.5 py-2 text-sm font-medium text-white transition-all"
              >
                <CheckCircle2 className="h-4 w-4" />
                <span>Resolve Ticket</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={handleReopen}
                className="inline-flex items-center gap-1.5 rounded-lg border border-gold/45 bg-gold-soft hover:bg-gold-soft/80 disabled:opacity-60 px-3.5 py-2 text-sm font-medium text-gold-ink transition-colors"
              >
                <RotateCcw className="h-4 w-4" />
                <span>Reopen Ticket</span>
              </button>
            )}
          </div>
        }
      />

      <div className="me-card rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={ticket.status} />
          <CategoryBadge category={ticket.category} />
          <PriorityBadge urgency={ticket.urgency} />
          <SentimentBadge sentiment={ticket.sentiment} />
          <span className="rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-medium text-ink tabular-nums">
            {ticket.followup_count} follow-up{ticket.followup_count === 1 ? "" : "s"}
          </span>
        </div>

        <SLATimer
          slaStatus={ticket.sla_status}
          remainingText={ticket.sla_remaining_text}
          elapsedPercent={ticket.sla_elapsed_percent}
          isEscalated={ticket.is_escalated}
          deadlineText={
            ticket.sla_deadline_ist
              ? `Due ${formatIST(ticket.sla_deadline_ist)} IST`
              : undefined
          }
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <div className="lg:col-span-2 space-y-6">
          <section className="me-card rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-ink">
                Conversation History ({emails.length} message{emails.length === 1 ? "" : "s"})
              </h2>
              {emails.length > 1 && (
                <button
                  type="button"
                  disabled={Boolean(busyAction) || splitEmailIds.length === 0 || splitEmailIds.length >= emails.length}
                  onClick={handleSplitSelected}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface hover:bg-surface-muted disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-ink transition-colors"
                >
                  <Scissors className="h-3.5 w-3.5 text-[#20B8C0]" />
                  <span>
                    Split Selected ({splitEmailIds.length}) to New Ticket
                  </span>
                </button>
              )}
            </div>

            <div className="space-y-4">
              {emails.map((msg, index) => (
                <article
                  key={msg.id}
                  className="rounded-xl border border-line bg-canvas p-4 space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2 font-medium text-ink">
                      {emails.length > 1 && (
                        <input
                          type="checkbox"
                          aria-label={`Select message #${index + 1} for splitting`}
                          checked={splitEmailIds.includes(msg.id)}
                          onChange={() => toggleSplitEmail(msg.id)}
                          className="h-3.5 w-3.5 rounded border-line accent-[#20B8C0]"
                        />
                      )}
                      <Mail className="h-3.5 w-3.5 text-[#20B8C0]" />
                      <span>
                        #{index + 1} ·{" "}
                        {msg.sender_name ? `${msg.sender_name} <${msg.sender_email}>` : msg.sender_email}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-ink-muted tabular-nums">
                      {msg.gmail_message_id && (
                        <span className="rounded bg-[#20B8C0]/10 border border-[#20B8C0]/30 px-1.5 py-0.5 text-[10px] font-medium text-[#0E7C82]">
                          Gmail Sync
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" />
                        {formatIST(msg.received_at_ist || msg.received_at)} IST
                      </span>
                      <Link
                        to={`/inbox?email_id=${msg.id}`}
                        className="inline-flex items-center gap-1 rounded border border-line bg-surface px-2 py-0.5 text-[11px] font-medium text-[#0E7C82] hover:border-[#20B8C0] transition-colors"
                      >
                        <span>Original Email</span>
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    </div>
                  </div>

                  <div className="text-sm font-semibold text-ink">{msg.subject}</div>
                  <pre className="whitespace-pre-wrap font-sans text-sm text-ink bg-surface rounded-lg border border-line p-3.5">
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
                          className="rounded bg-surface border border-line px-2 py-0.5 text-[11px] text-ink-muted"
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

          <section className="me-card rounded-xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-ink">Safe AI Reply Draft</h2>
                <p className="text-xs text-ink-muted">
                  Analyzes full conversation history; never invents order status or unverified refunds.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Reply draft tone"
                  value={replyTone}
                  onChange={(e) => setReplyTone(e.target.value)}
                  className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink focus:border-[#20B8C0] focus:outline-none"
                >
                  <option value="professional">Professional Tone</option>
                  <option value="friendly">Friendly Tone</option>
                  <option value="concise">Concise Tone</option>
                </select>
                <button
                  type="button"
                  disabled={Boolean(busyAction)}
                  onClick={handleGenerateReply}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#20B8C0]/40 bg-sage hover:bg-sage/80 disabled:opacity-60 px-3 py-1.5 text-xs font-medium text-ice transition-colors"
                >
                  {busyAction === "generate" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5 text-[#20B8C0]" />
                  )}
                  <span>{draftText ? "Regenerate Draft" : "Generate Draft"}</span>
                </button>
              </div>
            </div>

            <textarea
              rows={8}
              aria-label="Editable reply draft"
              value={draftText}
              onChange={(e) => setDraftText(e.target.value)}
              placeholder="Click Generate Draft or write your reply here..."
              className="w-full rounded-lg border border-line bg-canvas p-3 text-sm text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                disabled={!draftText.trim()}
                onClick={handleCopyDraft}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface hover:bg-surface-muted disabled:opacity-50 px-3 py-2 text-xs font-medium text-ink transition-colors"
              >
                <Copy className="h-3.5 w-3.5" />
                <span>Copy</span>
              </button>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={Boolean(busyAction)}
                  onClick={handleSaveDraft}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-ink hover:bg-ink/90 disabled:opacity-60 px-4 py-2 text-sm font-medium text-surface transition-all"
                >
                  <Save className="h-4 w-4" />
                  <span>{busyAction === "save_draft" ? "Saving..." : "Save Draft"}</span>
                </button>
                <button
                  type="button"
                  disabled={Boolean(busyAction) || !draftText.trim() || ticket.category === "spam"}
                  onClick={() => setConfirmSendOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg me-primary-glow disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-all"
                >
                  <Send className="h-4 w-4" />
                  <span>{busyAction === "send_gmail" ? "Sending..." : "Send via Gmail"}</span>
                </button>
              </div>
            </div>
          </section>
        </div>

        <div className="space-y-6">
          <section className="me-card rounded-xl p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">Why This Priority?</h2>
              <span className="rounded-full bg-surface-muted border border-line px-2 py-0.5 text-[11px] font-medium text-ink-muted">
                {ticket.manual_priority_override ? "Manual Override" : "Auto-Scored"}
              </span>
            </div>

            <div className="flex items-center justify-between gap-2">
              <PriorityBadge urgency={ticket.urgency} />
              <span className="text-xs font-semibold text-ink tabular-nums">
                Score: {Math.round(ticket.urgency_score ?? 40)} / 100
              </span>
            </div>

            <div className="h-2 w-full rounded-full bg-surface-muted overflow-hidden">
              <div
                className="h-full rounded-full bg-[#20B8C0] transition-all"
                style={{ width: `${Math.min(100, Math.max(5, Math.round(ticket.urgency_score ?? 40)))}%` }}
              />
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs pt-1 border-t border-line">
              <div>
                <div className="text-ink-muted">Follow-ups</div>
                <div className="font-semibold text-ink tabular-nums">{ticket.followup_count ?? 0}</div>
              </div>
              <div>
                <div className="text-ink-muted">Remaining Time</div>
                <div className="font-semibold text-ink tabular-nums">{ticket.sla_remaining_text}</div>
              </div>
              <div className="col-span-2">
                <div className="text-ink-muted">SLA Deadline (IST)</div>
                <div className="font-medium text-ink tabular-nums">
                  {ticket.sla_deadline_ist ? `${formatIST(ticket.sla_deadline_ist)} IST` : "No active SLA"}
                </div>
              </div>
            </div>

            <div className="pt-1 border-t border-line space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                Evidence &amp; Contributing Factors
              </div>
              {ticket.urgency_factors?.length > 0 ? (
                <ul className="space-y-1.5 text-xs">
                  {ticket.urgency_factors.map((item, idx) => (
                    <li
                      key={`${item.factor}-${idx}`}
                      className="flex items-start justify-between gap-2 rounded-lg bg-canvas px-2.5 py-1.5 border border-line/70"
                    >
                      <span className="text-ink">{item.factor}</span>
                      <span className="font-mono text-[11px] font-semibold text-[#0E7C82] shrink-0">
                        {item.impact}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-ink-muted">
                  Baseline priority assigned from category and sentiment.
                </p>
              )}
            </div>
          </section>

          <section className="me-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">Extracted Issue Details</h2>
            <dl className="text-xs space-y-2.5">
              <div>
                <dt className="text-ink-muted">Issue Summary</dt>
                <dd className="mt-0.5 text-ink font-medium">{ticket.summary || "—"}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Requested Action</dt>
                <dd className="mt-0.5 text-ink">{ticket.requested_action || "—"}</dd>
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1 border-t border-line">
                <div>
                  <dt className="text-ink-muted">Order ID</dt>
                  <dd className="mt-0.5 font-medium text-ink">
                    {ticket.order_id || "Not provided"}
                  </dd>
                </div>
                <div>
                  <dt className="text-ink-muted">Account ID</dt>
                  <dd className="mt-0.5 font-medium text-ink">
                    {ticket.account_id || "Not provided"}
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-ink-muted">Phone</dt>
                  <dd className="mt-0.5 font-medium text-ink">
                    {ticket.phone || "Not provided"}
                  </dd>
                </div>
              </div>
            </dl>
          </section>

          <section className="me-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">Internal Notes</h2>
            <textarea
              rows={4}
              aria-label="Internal operator notes"
              value={notesText}
              onChange={(e) => setNotesText(e.target.value)}
              placeholder="Add internal triage or escalation notes..."
              className="w-full rounded-lg border border-line bg-canvas p-2.5 text-xs text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
            <button
              type="button"
              disabled={Boolean(busyAction)}
              onClick={handleSaveNotes}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border border-line bg-surface hover:bg-surface-muted px-3 py-2 text-xs font-medium text-ink transition-colors"
            >
              <Save className="h-3.5 w-3.5" />
              <span>{busyAction === "save_notes" ? "Saving..." : "Save Notes"}</span>
            </button>
          </section>

          <section className="me-card rounded-xl p-5 space-y-3">
            <div className="flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-[#20B8C0]" />
              <h2 className="text-sm font-semibold text-ink">Human Corrections &amp; Merge</h2>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="text-[11px] text-ink-muted space-y-1">
                <span>Override Priority</span>
                <select
                  aria-label="Override ticket priority"
                  value={ticket.urgency}
                  disabled={Boolean(busyAction)}
                  onChange={(e) => handleFieldOverride("urgency", e.target.value)}
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink focus:border-[#20B8C0] focus:outline-none"
                >
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </label>

              <label className="text-[11px] text-ink-muted space-y-1">
                <span>Override Category</span>
                <select
                  aria-label="Override ticket category"
                  value={ticket.category}
                  disabled={Boolean(busyAction)}
                  onChange={(e) => handleFieldOverride("category", e.target.value)}
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink focus:border-[#20B8C0] focus:outline-none"
                >
                  <option value="bug_report">Bug Report</option>
                  <option value="refund_request">Refund Request</option>
                  <option value="general_inquiry">General Inquiry</option>
                  <option value="spam">Spam</option>
                </select>
              </label>
            </div>

            <input
              type="text"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Optional audit reason (recorded in history)..."
              className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />

            {otherTickets.length > 0 && (
              <div className="pt-2 border-t border-line space-y-2">
                <div className="text-[11px] font-medium text-ink-muted">
                  Merge Another Ticket Into {ticket.ticket_number}
                </div>
                <div className="flex items-center gap-2">
                  <select
                    aria-label="Select source ticket to merge"
                    value={mergeSourceId}
                    onChange={(e) => setMergeSourceId(e.target.value)}
                    className="flex-1 min-w-0 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-[#20B8C0] focus:outline-none"
                  >
                    <option value="">Select source ticket...</option>
                    {otherTickets.map((other) => (
                      <option key={other.id} value={other.id}>
                        {other.ticket_number} · {other.customer_email} ({other.subject.slice(0, 28)})
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={!mergeSourceId || Boolean(busyAction)}
                    onClick={() => setConfirmMergeOpen(true)}
                    className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface hover:bg-surface-muted disabled:opacity-50 px-2.5 py-1.5 text-xs font-medium text-ink shrink-0"
                  >
                    <GitMerge className="h-3.5 w-3.5 text-[#20B8C0]" />
                    <span>Merge</span>
                  </button>
                </div>
              </div>
            )}
          </section>

          <section className="me-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">
              Audit History ({auditLogs.length})
            </h2>
            {auditLogs.length === 0 ? (
              <p className="text-xs text-ink-muted">
                No manual overrides recorded for this ticket yet.
              </p>
            ) : (
              <ul className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
                {auditLogs.map((log) => (
                  <li
                    key={log.id}
                    className="rounded-lg border border-line bg-canvas px-3 py-2 text-xs space-y-0.5"
                  >
                    <div className="font-semibold text-ink">
                      {log.action} · <span className="font-normal text-ink-muted">{log.field_name}</span>
                    </div>
                    <div className="text-[11px] text-ink">
                      {log.previous_value ? `${log.previous_value} -> ` : ""}
                      <span className="font-medium text-[#0E7C82]">{log.new_value || "—"}</span>
                    </div>
                    {log.reason && (
                      <div className="text-[11px] text-ink-muted italic">{log.reason}</div>
                    )}
                    <div className="text-[10px] text-ink-muted tabular-nums">
                      {formatIST(log.created_at)} IST
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="me-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">Activity Timeline</h2>
            {activities.length === 0 ? (
              <p className="text-xs text-ink-muted">No activity recorded yet.</p>
            ) : (
              <ul className="space-y-2.5">
                {activities.map((act) => (
                  <li key={act.id} className="text-xs border-l-2 border-[#20B8C0] pl-3 py-0.5">
                    <div className="font-medium text-ink">{act.description}</div>
                    <div className="text-[11px] text-ink-muted tabular-nums mt-0.5">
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

      <ConfirmDialog
        open={confirmSendOpen}
        title={`Send Reply via Gmail to ${ticket.customer_email}?`}
        description={`This will transmit your edited reply for "${ticket.subject}" through your connected Gmail account. Confirm only after verifying every detail.`}
        confirmLabel="Confirm & Send Email"
        onConfirm={handleSendViaGmail}
        onCancel={() => setConfirmSendOpen(false)}
      />

      <ConfirmDialog
        open={confirmMergeOpen}
        title={`Merge selected ticket into ${ticket.ticket_number}?`}
        description="All emails from the selected source ticket will be moved into this ticket's conversation timeline and logged in the audit trail."
        confirmLabel="Merge Tickets"
        onConfirm={handleMergeTicket}
        onCancel={() => setConfirmMergeOpen(false)}
      />
    </div>
  );
}
