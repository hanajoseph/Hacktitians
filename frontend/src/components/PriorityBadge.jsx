import {
  AlertOctagon,
  AlertTriangle,
  Bell,
  Briefcase,
  Bug,
  CheckCircle2,
  CircleDot,
  FileEdit,
  Flag,
  Frown,
  HeartPulse,
  HelpCircle,
  Landmark,
  Layers,
  Meh,
  MinusCircle,
  Receipt,
  RefreshCcw,
  ShieldAlert,
  ShoppingBag,
  Smile,
  Sparkles,
  Star,
  Tag,
  User,
} from "lucide-react";

const URGENCY_STYLES = {
  critical: {
    label: "Critical",
    classes: "bg-terracotta-soft text-terracotta-ink border-terracotta/40",
    Icon: AlertOctagon,
  },
  high: {
    label: "High",
    classes: "bg-terracotta-soft/80 text-terracotta-ink border-terracotta/30",
    Icon: AlertTriangle,
  },
  medium: {
    label: "Medium",
    classes: "bg-gold-soft text-gold-ink border-gold/40",
    Icon: CircleDot,
  },
  low: {
    label: "Low",
    classes: "bg-priority-green-soft text-priority-green-ink border-priority-green/40",
    Icon: MinusCircle,
  },
};

const CATEGORY_STYLES = {
  bug_report: {
    label: "Bug Report",
    classes: "bg-surface-muted text-ink border-line",
    Icon: Bug,
  },
  refund_request: {
    label: "Refund Request",
    classes: "bg-gold-soft/75 text-gold-ink border-gold/35",
    Icon: RefreshCcw,
  },
  general_inquiry: {
    label: "General Inquiry",
    classes: "bg-sage text-ice border-[#20B8C0]/35",
    Icon: HelpCircle,
  },
  spam: {
    label: "Spam",
    classes: "bg-surface-muted text-ink-muted border-line",
    Icon: ShieldAlert,
  },
};

const SENTIMENT_STYLES = {
  negative: {
    label: "Negative",
    classes: "bg-terracotta-soft/85 text-terracotta-ink border-terracotta/30",
    Icon: Frown,
  },
  neutral: {
    label: "Neutral",
    classes: "bg-surface-muted text-ink-muted border-line",
    Icon: Meh,
  },
  positive: {
    label: "Positive",
    classes: "bg-priority-green-soft text-priority-green-ink border-priority-green/35",
    Icon: Smile,
  },
};

const STATUS_STYLES = {
  new: {
    label: "New",
    classes: "bg-sage text-ice border-[#20B8C0]/40",
    Icon: Sparkles,
  },
  draft_ready: {
    label: "Draft Ready",
    classes: "bg-gold-soft text-gold-ink border-gold/40",
    Icon: FileEdit,
  },
  ticket_created: {
    label: "Ticket Created",
    classes: "bg-ink text-surface border-ink",
    Icon: Layers,
  },
  resolved: {
    label: "Resolved",
    classes: "bg-priority-green-soft text-priority-green-ink border-priority-green/40",
    Icon: CheckCircle2,
  },
};

const EMAIL_CATEGORY_STYLES = {
  personal: { label: "Personal", classes: "bg-surface-muted text-ink border-line", Icon: User },
  professional_work: { label: "Professional / Work", classes: "bg-[#101B2D] text-[#F7F8FA] border-[#101B2D]", Icon: Briefcase },
  transactional: { label: "Transactional", classes: "bg-sage text-ice border-[#20B8C0]/35", Icon: Receipt },
  promotional: { label: "Promotional", classes: "bg-gold-soft/75 text-gold-ink border-gold/35", Icon: Tag },
  shopping: { label: "Shopping", classes: "bg-sage text-ice border-[#20B8C0]/35", Icon: ShoppingBag },
  financial_security: { label: "Financial / Security", classes: "bg-terracotta-soft text-terracotta-ink border-terracotta/40", Icon: Landmark },
  healthcare: { label: "Healthcare", classes: "bg-[#20B8C0]/15 text-[#0E7C82] border-[#20B8C0]/40", Icon: HeartPulse },
  notifications: { label: "Notifications", classes: "bg-surface-muted text-ink-muted border-line", Icon: Bell },
  spam: { label: "Spam", classes: "bg-surface-muted text-ink-muted border-line", Icon: ShieldAlert },
  other: { label: "Other", classes: "bg-surface-muted text-ink-muted border-line", Icon: CircleDot },
};

const FLAG_STYLES = {
  starred: { label: "Starred", classes: "bg-gold-soft text-gold-ink border-gold/50", Icon: Star },
  important: { label: "Important", classes: "bg-[#101B2D]/10 text-ink border-ink/25", Icon: Flag },
  urgent: { label: "Urgent", classes: "bg-terracotta-soft/80 text-terracotta-ink border-terracotta/30", Icon: AlertTriangle },
  critical: { label: "Critical", classes: "bg-terracotta-soft text-terracotta-ink border-terracotta/40", Icon: AlertOctagon },
  spam: { label: "Spam", classes: "bg-surface-muted text-ink-muted border-line", Icon: ShieldAlert },
  promotional: { label: "Promotional", classes: "bg-gold-soft/75 text-gold-ink border-gold/35", Icon: Tag },
};

function BadgePill({ config, fallback }) {
  const item = config || {
    label: fallback || "Unknown",
    classes: "bg-surface-muted text-ink-muted border-line",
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

export function EmailCategoryBadge({ emailCategory }) {
  if (!emailCategory) return null;
  return <BadgePill config={EMAIL_CATEGORY_STYLES[emailCategory]} fallback={emailCategory} />;
}

export function EmailFlagBadge({ flag }) {
  if (!flag) return null;
  return <BadgePill config={FLAG_STYLES[flag]} fallback={flag} />;
}

export function NeedsReviewBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-gold/50 bg-gold-soft px-2.5 py-0.5 text-xs font-medium text-gold-ink whitespace-nowrap">
      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
      <span>Needs Review</span>
    </span>
  );
}
