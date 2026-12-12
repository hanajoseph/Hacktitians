"""Deterministic, explainable rule-based email category classifier (TASK-05)."""

from dataclasses import dataclass
import re
from typing import Any

from app.services.industry_profiles import INDUSTRY_DOMAIN_SIGNALS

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
    domain_intent: str | None = None


def classify_email(
    subject: str,
    body: str,
    *,
    industry: str = "ecommerce",
    custom_config: dict[str, Any] | None = None,
) -> ClassificationResult:
    """Classify an email into bug_report, refund_request, general_inquiry, or spam.

    Applies baseline PS01 weighted patterns plus optional organization industry
    domain signals and custom category keyword rules.
    """
    subject_text = (subject or "").strip()
    body_text = (body or "").strip()

    scores: dict[str, float] = {cat: 0.0 for cat in VALID_CATEGORIES}
    matched_tags: dict[str, list[str]] = {cat: [] for cat in VALID_CATEGORIES}
    hit_counts: dict[str, int] = {cat: 0 for cat in VALID_CATEGORIES}
    domain_hits: dict[str, list[str]] = {cat: [] for cat in VALID_CATEGORIES}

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

    # Apply industry-specific domain signals mapped to baseline categories
    for regex, baseline_cat, weight, label in INDUSTRY_DOMAIN_SIGNALS.get(
        (industry or "ecommerce").lower(), []
    ):
        in_subject = bool(regex.search(subject_text))
        in_body = bool(regex.search(body_text))
        if not (in_subject or in_body):
            continue
        hit_counts[baseline_cat] += 1
        if in_subject:
            scores[baseline_cat] += round(weight * 1.35, 2)
            matched_tags[baseline_cat].append(f"industry_subject:{label}")
        if in_body:
            scores[baseline_cat] += weight
            matched_tags[baseline_cat].append(f"industry_body:{label}")
        domain_hits[baseline_cat].append(label)

    # Apply custom workspace category keyword rules
    for rule in (custom_config or {}).get("custom_categories") or []:
        if not isinstance(rule, dict):
            continue
        baseline_cat = rule.get("baseline_category", "general_inquiry")
        if baseline_cat not in scores:
            continue
        keywords = [str(k).strip() for k in (rule.get("keywords") or []) if str(k).strip()]
        rule_key = str(rule.get("key") or "custom").strip()
        for kw in keywords:
            pat = re.compile(rf"\b{re.escape(kw)}\b", re.I)
            in_subject = bool(pat.search(subject_text))
            in_body = bool(pat.search(body_text))
            if in_subject or in_body:
                hit_counts[baseline_cat] += 1
                scores[baseline_cat] += 3.2 if in_subject else 2.4
                matched_tags[baseline_cat].append(f"custom:{rule_key}:{kw}")
                domain_hits[baseline_cat].append(f"custom:{rule_key}")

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
            domain_intent=None,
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
    detected_domain = domain_hits[top_cat][0] if domain_hits[top_cat] else None

    return ClassificationResult(
        category=top_cat,
        confidence=confidence,
        reasoning_tags=tags,
        scores=rounded_scores,
        domain_intent=detected_domain,
    )
