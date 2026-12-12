import { AlertCircle, CheckCircle2, Clock, ShieldOff, TrendingUp } from "lucide-react";

const SLA_STYLES = {
  on_track: {
    label: "On Track",
    classes: "bg-priority-green-soft text-priority-green-ink border-priority-green/35",
    Icon: Clock,
  },
  approaching: {
    label: "Approaching Deadline",
    classes: "bg-gold-soft text-gold-ink border-gold/45",
    Icon: AlertCircle,
  },
  overdue: {
    label: "Overdue",
    classes: "bg-terracotta-soft text-terracotta-ink border-terracotta/45",
    Icon: AlertCircle,
  },
  resolved: {
    label: "Resolved",
    classes: "bg-sage text-ice border-[#20B8C0]/40",
    Icon: CheckCircle2,
  },
  no_sla: {
    label: "No Active SLA",
    classes: "bg-surface-muted text-ink-muted border-line",
    Icon: ShieldOff,
  },
};

export function SLATimer({
  slaStatus = "on_track",
  remainingText,
  deadlineText,
  elapsedPercent = null,
  isEscalated = false,
}) {
  const cfg = SLA_STYLES[slaStatus] || SLA_STYLES.on_track;
  const { Icon, label, classes } = cfg;

  return (
    <div className="inline-flex flex-wrap items-center gap-2">
      <span
        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium tabular-nums ${classes}`}
      >
        <Icon className="h-3.5 w-3.5 shrink-0" />
        <span>{label}</span>
        {remainingText && <span className="font-semibold">· {remainingText}</span>}
      </span>
      {isEscalated && slaStatus !== "resolved" && slaStatus !== "no_sla" && (
        <span className="inline-flex items-center gap-1 rounded-full bg-terracotta-soft border border-terracotta/40 px-2 py-0.5 text-[11px] font-medium text-terracotta-ink">
          <TrendingUp className="h-3 w-3" />
          <span>Escalated</span>
        </span>
      )}
      {typeof elapsedPercent === "number" && slaStatus !== "resolved" && slaStatus !== "no_sla" && (
        <span className="text-[11px] text-ink-muted tabular-nums">
          {Math.min(999, Math.round(elapsedPercent))}% elapsed
        </span>
      )}
      {deadlineText && (
        <span className="text-xs text-ink-muted tabular-nums">{deadlineText}</span>
      )}
    </div>
  );
}
