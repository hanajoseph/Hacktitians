import { Check, CheckCheck, Clock, GitMerge, Lock, Mail, MailOpen, Ticket } from "lucide-react";
import { Link } from "react-router-dom";
import {
  CategoryBadge,
  EmailCategoryBadge,
  EmailFlagBadge,
  NeedsReviewBadge,
  PriorityBadge,
  SentimentBadge,
} from "./PriorityBadge";

function formatIST(isoStr) {
  if (!isoStr) return "—";
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(isoStr));
  } catch {
    return isoStr;
  }
}

export function EmailCard({ email, selected, onSelect, onToggleRead }) {
  const isFollowup = Boolean(email.reasoning_tags?.threading);
  const isUnread = !email.is_read;

  return (
    <div
      className={`rounded-xl p-4 transition-all ${
        selected
          ? "me-selected"
          : isUnread
            ? "me-card-interactive border-l-4 border-l-[#20B8C0]"
            : "me-card-interactive opacity-95"
      }`}
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2 text-xs text-ink-muted flex-wrap">
            {isUnread ? (
              <span
                className="h-2.5 w-2.5 rounded-full bg-[#20B8C0] shrink-0"
                title="Unread message"
              />
            ) : (
              <MailOpen className="h-3.5 w-3.5 text-ink-muted shrink-0" title="Read" />
            )}
            <span className={`${isUnread ? "font-semibold text-ink" : "font-medium text-ink"} break-all`}>
              {email.sender_name ? `${email.sender_name} <${email.sender_email}>` : email.sender_email}
            </span>
            {isUnread && (
              <span className="rounded-full bg-[#20B8C0]/15 border border-[#20B8C0]/40 px-2 py-0.5 text-[10px] font-semibold text-[#0E7C82]">
                Unread
              </span>
            )}
            {!email.is_opened && (
              <span className="rounded-full bg-surface-muted border border-line px-2 py-0.5 text-[10px] font-medium text-ink-muted">
                Not opened
              </span>
            )}
            {typeof email.confidence === "number" && (
              <span className="rounded bg-surface-muted px-1.5 py-0.5 text-[11px] font-medium text-ink-muted tabular-nums">
                {Math.round(email.confidence)}% conf
              </span>
            )}
          </div>
          <h3 className={`text-sm ${isUnread ? "font-bold text-ink" : "font-medium text-ink"} break-words`}>
            {email.subject}
          </h3>
          {email.body && (
            <p className="text-xs text-ink-muted line-clamp-2 break-words">{email.body}</p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          {email.email_category && <EmailCategoryBadge emailCategory={email.email_category} />}
          {email.category && <CategoryBadge category={email.category} />}
          {email.urgency && <PriorityBadge urgency={email.urgency} />}
          {email.sentiment && <SentimentBadge sentiment={email.sentiment} />}
          {email.needs_review && <NeedsReviewBadge />}
          {(email.flags || [])
            .filter((f) => f === "starred" || f === "important" || f === "promotional")
            .map((flag) => (
              <EmailFlagBadge key={flag} flag={flag} />
            ))}
          {(email.manual_category_override || email.manual_priority_override || email.manual_flag_override) && (
            <span
              title="Manual override active (preserved across automatic industry re-evaluation)"
              className="inline-flex items-center gap-1 rounded-full border border-[#20B8C0]/40 bg-[#20B8C0]/10 px-2 py-0.5 text-[11px] font-medium text-[#0E7C82]"
            >
              <Lock className="h-3 w-3" />
              <span>Manual</span>
            </span>
          )}
        </div>
      </div>

      <div className="mt-3 pt-3 border-t border-line/70 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
        <div className="flex items-center gap-3 flex-wrap tabular-nums">
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3.5 w-3.5" />
            <span>{formatIST(email.received_at_ist || email.received_at)} IST</span>
          </span>
          {isFollowup && (
            <span className="inline-flex items-center gap-1 rounded-full bg-sage border border-[#20B8C0]/35 px-2 py-0.5 text-[11px] font-medium text-ice">
              <GitMerge className="h-3 w-3" />
              <span>Follow-up merged</span>
            </span>
          )}
        </div>

        <div className="flex items-center gap-3">
          {email.is_read ? (
            <span
              className="inline-flex items-center gap-1 text-[11px] text-[#0E7C82]"
              title="Opened / marked read in your workspace"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              <span>Read</span>
            </span>
          ) : (
            <span
              className="inline-flex items-center gap-1 text-[11px] text-ink-muted"
              title="Unread in your workspace"
            >
              <Check className="h-3.5 w-3.5" />
              <span>Delivered</span>
            </span>
          )}
          {onToggleRead && (
            <button
              type="button"
              onClick={() => onToggleRead(email)}
              className="text-xs font-medium text-ink-muted hover:text-[#20B8C0]"
            >
              {email.is_read ? "Mark unread" : "Mark read"}
            </button>
          )}
          {email.ticket_id ? (
            <Link
              to={`/tickets/${email.ticket_id}`}
              className="inline-flex items-center gap-1 font-medium text-ice hover:text-[#20B8C0]"
            >
              <Ticket className="h-3.5 w-3.5" />
              <span>{email.ticket_number || `Ticket #${email.ticket_id}`}</span>
            </Link>
          ) : (
            <span className="rounded bg-surface-muted px-2 py-0.5 text-[11px] text-ink-muted">
              Inbox Only (No Ticket)
            </span>
          )}
          {onSelect && (
            <button
              type="button"
              onClick={() => onSelect(email)}
              className="font-medium text-ink hover:text-[#20B8C0]"
            >
              {selected ? "Hide details" : "Inspect"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
