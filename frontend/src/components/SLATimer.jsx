import { AlertCircle, CheckCircle2, Clock, ShieldOff } from "lucide-react";

const SLA_STYLES = {
  on_track: {
    label: "On Track",
    classes: "bg-teal-50 text-teal-800 border-teal-200",
    Icon: Clock,
  },
  approaching: {
    label: "Approaching Deadline",
    classes: "bg-amber-50 text-amber-800 border-amber-200",
    Icon: AlertCircle,
  },
  overdue: {
    label: "Overdue",
    classes: "bg-rose-50 text-rose-800 border-rose-200",
    Icon: AlertCircle,
  },
  resolved: {
    label: "Resolved",
    classes: "bg-emerald-50 text-emerald-800 border-emerald-200",
    Icon: CheckCircle2,
  },
  no_sla: {
    label: "No Active SLA",
    classes: "bg-slate-100 text-slate-600 border-slate-200",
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
        <span className="text-xs text-slate-500 tabular-nums">{deadlineText}</span>
      )}
    </div>
  );
}
