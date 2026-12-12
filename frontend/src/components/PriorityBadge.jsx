import {
  AlertOctagon,
  AlertTriangle,
  Bug,
  CheckCircle2,
  CircleDot,
  FileEdit,
  Frown,
  HelpCircle,
  Layers,
  Meh,
  MinusCircle,
  RefreshCcw,
  ShieldAlert,
  Smile,
  Sparkles,
} from "lucide-react";

const URGENCY_STYLES = {
  critical: {
    label: "Critical",
    classes: "bg-rose-50 text-rose-800 border-rose-200",
    Icon: AlertOctagon,
  },
  high: {
    label: "High",
    classes: "bg-orange-50 text-orange-800 border-orange-200",
    Icon: AlertTriangle,
  },
  medium: {
    label: "Medium",
    classes: "bg-amber-50 text-amber-800 border-amber-200",
    Icon: CircleDot,
  },
  low: {
    label: "Low",
    classes: "bg-teal-50 text-teal-800 border-teal-200",
    Icon: MinusCircle,
  },
};

const CATEGORY_STYLES = {
  bug_report: {
    label: "Bug Report",
    classes: "bg-slate-100 text-slate-800 border-slate-200",
    Icon: Bug,
  },
  refund_request: {
    label: "Refund Request",
    classes: "bg-cyan-50 text-cyan-900 border-cyan-200",
    Icon: RefreshCcw,
  },
  general_inquiry: {
    label: "General Inquiry",
    classes: "bg-teal-50 text-teal-900 border-teal-200",
    Icon: HelpCircle,
  },
  spam: {
    label: "Spam",
    classes: "bg-slate-100 text-slate-600 border-slate-300",
    Icon: ShieldAlert,
  },
};

const SENTIMENT_STYLES = {
  negative: {
    label: "Negative",
    classes: "bg-rose-50 text-rose-700 border-rose-200",
    Icon: Frown,
  },
  neutral: {
    label: "Neutral",
    classes: "bg-slate-100 text-slate-700 border-slate-200",
    Icon: Meh,
  },
  positive: {
    label: "Positive",
    classes: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Icon: Smile,
  },
};

const STATUS_STYLES = {
  new: {
    label: "New",
    classes: "bg-cyan-50 text-cyan-800 border-cyan-200",
    Icon: Sparkles,
  },
  draft_ready: {
    label: "Draft Ready",
    classes: "bg-amber-50 text-amber-800 border-amber-200",
    Icon: FileEdit,
  },
  ticket_created: {
    label: "Ticket Created",
    classes: "bg-slate-100 text-slate-800 border-slate-300",
    Icon: Layers,
  },
  resolved: {
    label: "Resolved",
    classes: "bg-teal-50 text-teal-800 border-teal-200",
    Icon: CheckCircle2,
  },
};

function BadgePill({ config, fallback }) {
  const item = config || {
    label: fallback || "Unknown",
    classes: "bg-slate-100 text-slate-700 border-slate-200",
    Icon: CircleDot,
  };
  const { Icon, label, classes } = item;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${classes}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      <span>{label}</span>
    </span>
  );
}

export function PriorityBadge({ urgency }) {
  return <BadgePill config={URGENCY_STYLES[urgency]} fallback={urgency} />;
}

export function CategoryBadge({ category }) {
  return <BadgePill config={CATEGORY_STYLES[category]} fallback={category} />;
}

export function SentimentBadge({ sentiment }) {
  return <BadgePill config={SENTIMENT_STYLES[sentiment]} fallback={sentiment} />;
}

export function StatusBadge({ status }) {
  return <BadgePill config={STATUS_STYLES[status]} fallback={status} />;
}
