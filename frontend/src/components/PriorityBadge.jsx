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

/* Strict urgency palette: Critical & High = #EF4444, Medium = #FACC15, Low = #22C55E (zero blue) */
const URGENCY_STYLES = {
  critical: {
    label: "Critical",
    classes: "bg-[#EF4444]/20 text-[#EF4444] border-[#EF4444]/55",
    Icon: AlertOctagon,
  },
  high: {
    label: "High",
    classes: "bg-[#EF4444]/12 text-[#EF4444] border-[#EF4444]/35",
    Icon: AlertTriangle,
  },
  medium: {
    label: "Medium",
    classes: "bg-[#FACC15]/15 text-[#FACC15] border-[#FACC15]/45",
    Icon: CircleDot,
  },
  low: {
    label: "Low",
    classes: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/40",
    Icon: MinusCircle,
  },
};

const CATEGORY_STYLES = {
  bug_report: {
    label: "Bug Report",
    classes: "bg-nav text-ice border-electric/35",
    Icon: Bug,
  },
  refund_request: {
    label: "Refund Request",
    classes: "bg-surface-muted text-[#FACC15] border-[#FACC15]/35",
    Icon: RefreshCcw,
  },
  general_inquiry: {
    label: "General Inquiry",
    classes: "bg-sage text-ice border-electric/30",
    Icon: HelpCircle,
  },
  spam: {
    label: "Spam",
    classes: "bg-nav text-ink-muted border-line",
    Icon: ShieldAlert,
  },
};

const SENTIMENT_STYLES = {
  negative: {
    label: "Negative",
    classes: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/35",
    Icon: Frown,
  },
  neutral: {
    label: "Neutral",
    classes: "bg-nav text-ink-muted border-line",
    Icon: Meh,
  },
  positive: {
    label: "Positive",
    classes: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35",
    Icon: Smile,
  },
};

const STATUS_STYLES = {
  new: {
    label: "New",
    classes: "bg-sage text-ice border-electric/40",
    Icon: Sparkles,
  },
  draft_ready: {
    label: "Draft Ready",
    classes: "bg-[#FACC15]/15 text-[#FACC15] border-[#FACC15]/40",
    Icon: FileEdit,
  },
  ticket_created: {
    label: "Ticket Created",
    classes: "bg-royal/20 text-ice border-electric/50",
    Icon: Layers,
  },
  resolved: {
    label: "Resolved",
    classes: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/40",
    Icon: CheckCircle2,
  },
};

function BadgePill({ config, fallback }) {
  const item = config || {
    label: fallback || "Unknown",
    classes: "bg-nav text-ink-muted border-line",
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
