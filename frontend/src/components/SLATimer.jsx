import { AlertCircle, CheckCircle2, Clock, ShieldOff } from "lucide-react";

const SLA_STYLES = {
  on_track: {
    label: "On Track",
    classes: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35",
    Icon: Clock,
  },
  approaching: {
    label: "Approaching Deadline",
    classes: "bg-[#FACC15]/15 text-[#FACC15] border-[#FACC15]/45",
    Icon: AlertCircle,
  },
  overdue: {
    label: "Overdue",
    classes: "bg-[#EF4444]/20 text-[#EF4444] border-[#EF4444]/50",
    Icon: AlertCircle,
  },
  resolved: {
    label: "Resolved",
    classes: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/40",
    Icon: CheckCircle2,
  },
  no_sla: {
    label: "No Active SLA",
    classes: "bg-nav text-ink-muted border-line",
    Icon: ShieldOff,
  },
};

export function SLATimer({ slaStatus = "on_track", remainingText, deadlineText }) {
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
      {deadlineText && (
        <span className="text-xs text-ink-muted tabular-nums">{deadlineText}</span>
      )}
    </div>
  );
}
