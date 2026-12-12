"""Deterministic, explainable rule-based email category classifier (TASK-05)."""

from dataclasses import dataclass
import re

VALID_CATEGORIES = ("bug_report", "refund_request", "general_inquiry", "spam")

# Weighted phrase patterns: (compiled_regex, weight, tag_label)
BUG_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:application|app|system|server|site)\s+(?:crash(?:ing|ed|es)?|down|unavailable|frozen)\b", re.I), 3.0, "app_crash_or_down"),
    (re.compile(r"\b(?:production\s+down|outage|service\s+unavailable|500\s+error|502|503|stack\s+trace|exception)\b", re.I), 3.2, "critical_technical_failure"),
    (re.compile(r"\b(?:login\s+fail(?:ure|ed|ing)?|cannot\s+log\s*in|can'?t\s+log\s*in|unable\s+to\s+sign\s*in|2fa\s+broken)\b", re.I), 2.5, "login_failure"),
    (re.compile(r"\b(?:not\s+working|doesn'?t\s+work|broken|bug|glitch|defect|error\s+message|timed?\s*out)\b", re.I), 2.0, "functional_error"),
    (re.compile(r"\b(?:technical\s+issue|ui\s+freeze|blank\s+screen|page\s+won'?t\s+load|api\s+error)\b", re.I), 2.2, "technical_issue"),
]

REFUND_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:refund|money\s+back|reimburse(?:ment)?|credit\s+back)\b", re.I), 3.0, "refund_requested"),
    (re.compile(r"\b(?:charged\s+twice|double\s+charge|duplicate\s+charge|overcharged|unauthorized\s+charge)\b", re.I), 3.2, "billing_overcharge"),
    (re.compile(r"\b(?:payment\s+reversal|chargeback|reverse\s+the\s+charge|billing\s+dispute)\b", re.I), 2.8, "payment_reversal"),
    (re.compile(r"\b(?:cancel(?:lation)?\s+(?:and\s+)?refund|cancel\s+my\s+subscription|cancel\s+order)\b", re.I), 2.4, "cancellation_refund"),
    (re.compile(r"\b(?:invoice\s+discrepancy|failed\s+payout|not\s+received\s+(?:my\s+)?refund)\b", re.I), 2.6, "refund_followup_cue"),
]

INQUIRY_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:how\s+to|how\s+do\s+i|could\s+you\s+explain|can\s+you\s+share|clarify)\b", re.I), 2.2, "how_to_question"),
    (re.compile(r"\b(?:account\s+question|general\s+question|inquiry|query|information\s+about|details\s+about)\b", re.I), 2.4, "information_request"),
    (re.compile(r"\b(?:assistance|help\s+with\s+upgrading|pricing|plan\s+options|documentation|guide)\b", re.I), 1.9, "assistance_request"),
    (re.compile(r"\b(?:feature\s+request|suggestion|feedback|update\s+my\s+email|change\s+plan)\b", re.I), 1.8, "account_or_feature_inquiry"),
]

SPAM_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:congratulations|you\s+(?:have\s+)?won|claim\s+your\s+prize|free\s+gift\s+card|lottery)\b", re.I), 3.4, "prize_or_bait"),
    (re.compile(r"\b(?:verify\s+your\s+password\s+immediately|suspended\s+click\s+here|urgent\s+wire\s+transfer|crypto\s+giveaway)\b", re.I), 3.5, "phishing_language"),
    (re.compile(r"\b(?:unsolicited|limited\s+time\s+offer|act\s+now|buy\s+followers|seo\s+backlinks|guaranteed\s+roi|100%\s+free)\b", re.I), 2.8, "promotional_spam"),
    (re.compile(r"https?://(?:bit\.ly|tinyurl\.com|[^\s]*\.(?:ru|tk|xyz|top|click))/[^\s]*", re.I), 3.0, "suspicious_short_or_untrusted_link"),
    (re.compile(r"\b(?:unsubscribe\s+here|exclusive\s+discount\s+deal|earn\s+\$\d+[,\d]*\s+(?:daily|weekly))\b", re.I), 2.6, "marketing_blast"),
]

CATEGORY_RULES: dict[str, list[tuple[re.Pattern[str], float, str]]] = {
    "bug_report": BUG_PATTERNS,
    "refund_request": REFUND_PATTERNS,
    "general_inquiry": INQUIRY_PATTERNS,
    "spam": SPAM_PATTERNS,
}

# Tie-break priority when two categories score identically
TIE_BREAK_ORDER = ("bug_report", "refund_request", "spam", "general_inquiry")


@dataclass(frozen=True)
class ClassificationResult:
    """Structured category classification output."""

    category: str
    confidence: float
    reasoning_tags: list[str]
    scores: dict[str, float]


def classify_email(subject: str, body: str) -> ClassificationResult:
    """Classify an email into bug_report, refund_request, general_inquiry, or spam.

    Subject matches receive a 1.4x weight boost; multiple distinct matches in a
    category add a multi-signal bonus so single weak hits do not dominate alone.
    Ambiguous emails with no strong category signal fall back to ``general_inquiry``.
    """
    subject_text = (subject or "").strip()
    body_text = (body or "").strip()

    scores: dict[str, float] = {cat: 0.0 for cat in VALID_CATEGORIES}
    matched_tags: dict[str, list[str]] = {cat: [] for cat in VALID_CATEGORIES}
    hit_counts: dict[str, int] = {cat: 0 for cat in VALID_CATEGORIES}

    for category, patterns in CATEGORY_RULES.items():
        for regex, weight, label in patterns:
            in_subject = bool(regex.search(subject_text))
            in_body = bool(regex.search(body_text))
            if not (in_subject or in_body):
                continue

            hit_counts[category] += 1
            if in_subject:
                scores[category] += round(weight * 1.4, 2)
                matched_tags[category].append(f"subject:{label}")
            if in_body:
                scores[category] += weight
                matched_tags[category].append(f"body:{label}")

        # Reward multi-cue agreement (2+ distinct signals in the same category)
        if hit_counts[category] >= 2:
            scores[category] += round(0.6 * (hit_counts[category] - 1), 2)

    rounded_scores = {cat: round(val, 2) for cat, val in scores.items()}
    ranked = sorted(
        VALID_CATEGORIES,
        key=lambda c: (rounded_scores[c], -TIE_BREAK_ORDER.index(c)),
        reverse=True,
    )
    top_cat = ranked[0]
    runner_up_cat = ranked[1]
    top_score = rounded_scores[top_cat]
    runner_up_score = rounded_scores[runner_up_cat]

    # Documented fallback when no category meets the minimum evidence threshold
    if top_score < 1.5:
        tags = matched_tags[top_cat] + ["fallback:insufficient_category_signal"]
        return ClassificationResult(
            category="general_inquiry",
            confidence=40.0,
            reasoning_tags=tags,
            scores=rounded_scores,
        )

    # Confidence scales from base signal strength and margin over runner-up, clamped [0, 100]
    margin = max(0.0, top_score - runner_up_score)
    raw_confidence = 52.0 + min(top_score * 5.0, 28.0) + min(margin * 4.5, 18.0)
    if runner_up_score > 0 and margin < 1.0:
        # Close competition reduces confidence slightly and is recorded explicitly
        raw_confidence -= 8.0
        matched_tags[top_cat].append(
            f"ambiguous_margin:{top_cat}_vs_{runner_up_cat}"
        )

    confidence = round(max(0.0, min(100.0, raw_confidence)), 1)
    tags = matched_tags[top_cat] + [f"top_score:{top_cat}={top_score}"]

    return ClassificationResult(
        category=top_cat,
        confidence=confidence,
        reasoning_tags=tags,
        scores=rounded_scores,
    )
