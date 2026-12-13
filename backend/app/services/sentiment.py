"""Deterministic, negation-aware urgency, flags, and sentiment analysis engine (TASK-06 & Stage 4)."""

from dataclasses import dataclass, field
import re
from typing import Any

URGENCY_ORDER = ("low", "medium", "high", "critical")
VALID_SENTIMENTS = ("negative", "neutral", "positive")
VALID_EMAIL_FLAGS = ("starred", "important", "urgent", "critical", "spam", "promotional")

NEGATION_PREFIX_RE = re.compile(
    r"(?:\b(?:not|no|never|neither|without|hardly|scarcely|isn't|is\s+not|aren't|are\s+not|"
    r"wasn't|was\s+not|weren't|don't|do\s+not|doesn't|does\s+not|didn't|won't)\b[\w\s'-]{0,24}$|\bnon-$)",
    re.I,
)

CRITICAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:production\s+down|production\s+server\s+(?:is\s+)?(?:currently\s+)?unavailable|cluster\s+is\s+(?:currently\s+)?unavailable|system\s+(?:is\s+)?(?:completely\s+)?unavailable|outage|major\s+outage)\b", re.I), "critical:production_outage"),
    (re.compile(r"\b(?:urgent\s+security\s+issue|security\s+breach|data\s+leak|unauthorized\s+access|account\s+compromised|fraudulent\s+charge)\b", re.I), "critical:security_incident"),
    (re.compile(r"\b(?:cannot\s+access\s+essential|all\s+users\s+blocked|checkout\s+(?:completely\s+)?down|total\s+failure)\b", re.I), "critical:service_blocked"),
    (re.compile(r"\b(?:application\s+crashing|app\s+crashing\s+for\s+everyone|500\s+error\s+across)\b", re.I), "critical:system_crash"),
]

HIGH_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:charged\s+twice|double\s+charge|duplicate\s+charge|serious\s+payment|payment\s+failed|arrived\s+damaged|received\s+damaged|has\s+not\s+arrived|significantly\s+delayed|did\s+not\s+match\s+the\s+product)\b", re.I), "high:payment_or_damage_issue"),
    (re.compile(r"\b(?:repeated\s+failures|multiple\s+complaints|still\s+not\s+working|keeps?\s+crashing|api\s+integration\s+(?:is\s+)?(?:failing|failure)|integration\s+failure|500\s+errors?)\b", re.I), "high:repeated_failure"),
    (re.compile(r"\b(?:urgent\s+refund|urgent|asap|immediately|critical\s+deadline|blocked|required\s+by\s+tomorrow|release\s+deadline|deployment\s+approval\s+required)\b", re.I), "high:urgent_request"),
    (re.compile(r"\b(?:login\s+failure|cannot\s+log\s*in|can'?t\s+log\s*in|locked\s+out|suspicious\s+login|brute[- ]?force|authentication\s+failures?|high\s+priority)\b", re.I), "high:access_failure"),
]

LOW_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:feature\s+suggestion|feature\s+request|informational|curious|no\s+rush|when\s+convenient|whenever\s+you\s+have\s+time)\b", re.I), "low:informational_or_suggestion"),
    (re.compile(r"\b(?:general\s+question|pricing\s+info|documentation)\b", re.I), "low:general_info"),
]

FOLLOWUP_CUE_RE = re.compile(
    r"\b(?:follow(?:ing)?\s+up|still\s+waiting|still\s+not\s+(?:received|resolved|fixed)|second\s+time|third\s+time|again|no\s+response\s+yet|any\s+update)\b",
    re.I,
)

NEGATIVE_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:furious|unacceptable|terrible|worst|horrible|disappointed|frustrated|angry|ridiculous|fed\s+up|damaged|broken)\b", re.I), 2.2, "sentiment:strong_negative_emotion"),
    (re.compile(r"\b(?:still\s+waiting|no\s+response|crashing|failed|charged\s+twice|useless|problem|issue|money\s+back)\b", re.I), 1.3, "sentiment:negative_experience"),
    (re.compile(r"\b(?:cancel|complaint|dispute|lost\s+money|missed\s+deadline)\b", re.I), 1.4, "sentiment:dissatisfaction"),
]

POSITIVE_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:thank\s+you|thanks|appreciate|grateful|helpful|love\s+the|great\s+service|awesome|wonderful)\b", re.I), 1.8, "sentiment:appreciation"),
    (re.compile(r"\b(?:happy|pleased|smooth|works\s+great|resolved\s+quickly|good\s+job)\b", re.I), 1.5, "sentiment:positive_feedback"),
]

INDUSTRY_RISK_PATTERNS: dict[str, list[tuple[re.Pattern[str], str, str]]] = {
    "healthcare": [
        (re.compile(r"\b(?:emergency\s+appointment|medical\s+emergency|immediate\s+(?:medical\s+)?(?:assistance|emergency)|patient\s+safety|critical\s+lab|missing\s+report)\b", re.I), "critical", "industry_risk:healthcare_clinical"),
        (re.compile(r"\b(?:patient\s+portal\s+(?:down|error)|telehealth\s+broken|insurance\s+denied|incorrect\s+patient\s+report|serious\s+discrepancy)\b", re.I), "high", "industry_risk:healthcare_access"),
    ],
    "ecommerce": [
        (re.compile(r"\b(?:checkout\s+down|payment\s+gateway\s+down)\b", re.I), "critical", "industry_risk:ecommerce_checkout"),
        (re.compile(r"\b(?:damaged|wrong\s+item|missing\s+package)\b", re.I), "high", "industry_risk:ecommerce_fulfillment"),
    ],
    "corporate": [
        (re.compile(r"\b(?:erp\s+down|vpn\s+down|company[- ]wide\s+outage)\b", re.I), "critical", "industry_risk:corporate_ops_outage"),
    ],
}


@dataclass(frozen=True)
class UrgencySentimentResult:
    """Explainable urgency, numeric score, evidence factors, and sentiment result."""

    urgency: str
    sentiment: str
    urgency_tags: list[str]
    sentiment_tags: list[str]
    urgency_score: float = 0.0
    urgency_factors: list[dict[str, Any]] = field(default_factory=list)
    negation_detected: bool = False


def max_urgency(level_a: str, level_b: str) -> str:
    """Return the higher of two urgency levels without downgrading."""
    idx_a = URGENCY_ORDER.index(level_a) if level_a in URGENCY_ORDER else 1
    idx_b = URGENCY_ORDER.index(level_b) if level_b in URGENCY_ORDER else 1
    return URGENCY_ORDER[max(idx_a, idx_b)]


def bump_urgency(level: str, steps: int = 1) -> str:
    """Escalate urgency upward by ``steps``, capped at critical."""
    idx = URGENCY_ORDER.index(level) if level in URGENCY_ORDER else 1
    return URGENCY_ORDER[min(len(URGENCY_ORDER) - 1, idx + max(0, steps))]


def has_active_non_negated_match(text: str, pattern: re.Pattern[str]) -> tuple[bool, bool]:
    """Return (has_non_negated_hit, saw_negated_hit) checking same-clause negation prefixes."""
    saw_negated = False
    for match in pattern.finditer(text or ""):
        prefix = text[max(0, match.start() - 45) : match.start()]
        clause_prefix = re.split(r"[.!?;,\n]", prefix)[-1]
        if NEGATION_PREFIX_RE.search(clause_prefix):
            saw_negated = True
        else:
            return True, saw_negated
    return False, saw_negated


def compute_email_flags(
    *,
    email_category: str | None,
    support_category: str,
    urgency: str,
    existing_flags: list[str] | None = None,
) -> list[str]:
    """Compute standardized inbox flags while preserving starred markers."""
    flags: set[str] = set()
    if existing_flags and "starred" in existing_flags:
        flags.add("starred")

    if email_category == "spam" or support_category == "spam":
        flags.add("spam")
        return sorted(flags)

    if email_category == "promotional":
        flags.add("promotional")

    if urgency == "critical":
        flags.add("critical")
        flags.add("urgent")
        flags.add("important")
    elif urgency == "high":
        flags.add("urgent")
        flags.add("important")
    elif email_category == "financial_security" or (
        urgency == "medium"
        and (
            email_category in ("healthcare", "professional_work", "shopping")
            or support_category in ("bug_report", "refund_request")
        )
    ):
        flags.add("important")

    return sorted(flags)


def analyze_urgency_and_sentiment(
    subject: str,
    body: str,
    *,
    category: str = "general_inquiry",
    email_category: str | None = None,
    industry: str = "ecommerce",
    followup_count: int = 0,
    sla_remaining_ratio: float | None = None,
    custom_config: dict[str, Any] | None = None,
) -> UrgencySentimentResult:
    """Determine negation-aware urgency, numeric score, evidence factors, and sentiment."""
    text = f"{subject or ''}\n{body or ''}".strip()

    # 1. Sentiment scoring (negation-safe on simple positive/negative tone)
    neg_score = 0.0
    pos_score = 0.0
    sentiment_tags: list[str] = []

    for regex, weight, tag in NEGATIVE_PATTERNS:
        active, _ = has_active_non_negated_match(text, regex)
        if active:
            neg_score += weight
            sentiment_tags.append(tag)

    for regex, weight, tag in POSITIVE_PATTERNS:
        active, _ = has_active_non_negated_match(text, regex)
        if active:
            pos_score += weight
            sentiment_tags.append(tag)

    if text.count("!") >= 2 and neg_score > 0:
        neg_score += 0.6
        sentiment_tags.append("sentiment:emphatic_punctuation")

    net_sentiment = pos_score - neg_score
    if net_sentiment <= -1.0:
        sentiment = "negative"
    elif net_sentiment >= 1.2:
        sentiment = "positive"
    else:
        sentiment = "neutral"
        if not sentiment_tags:
            sentiment_tags.append("sentiment:neutral_tone")

    # 2. Negation-aware urgency scoring
    urgency_tags: list[str] = []
    factors: list[dict[str, Any]] = []
    negation_detected = False

    if category == "spam" or email_category == "spam":
        return UrgencySentimentResult(
            urgency="low",
            sentiment=sentiment,
            urgency_tags=["low:spam_deprioritized"],
            sentiment_tags=sentiment_tags,
            urgency_score=5.0,
            urgency_factors=[{"factor": "Spam message deprioritized", "impact": "+5"}],
            negation_detected=False,
        )

    matched_critical: list[str] = []
    for regex, tag in CRITICAL_PATTERNS:
        active, negated = has_active_non_negated_match(text, regex)
        if negated and not active:
            negation_detected = True
            urgency_tags.append(f"negation_ignored:{tag}")
        elif active:
            matched_critical.append(tag)

    matched_high: list[str] = []
    for regex, tag in HIGH_PATTERNS:
        active, negated = has_active_non_negated_match(text, regex)
        if negated and not active:
            negation_detected = True
            urgency_tags.append(f"negation_ignored:{tag}")
        elif active:
            matched_high.append(tag)

    matched_low = [tag for regex, tag in LOW_PATTERNS if regex.search(text)]

    if negation_detected:
        factors.append(
            {
                "factor": "Contextual negation phrase detected (urgency cue suppressed)",
                "impact": "-20",
            }
        )

    score = 20.0
    if matched_critical:
        urgency = "critical"
        urgency_tags.extend(matched_critical)
        score = 88.0
        factors.append({"factor": f"Critical risk signal ({matched_critical[0]})", "impact": "+68"})
    elif matched_high:
        urgency = "high"
        urgency_tags.extend(matched_high)
        score = 66.0
        factors.append({"factor": f"High priority signal ({matched_high[0]})", "impact": "+46"})
    elif matched_low and sentiment != "negative":
        urgency = "low"
        urgency_tags.extend(matched_low)
        score = 18.0
        factors.append({"factor": "Informational or non-urgent cue detected", "impact": "+0"})
    elif (category == "general_inquiry" or email_category in ("personal", "promotional", "notifications")) and sentiment != "negative":
        if (
            email_category in ("healthcare", "shopping", "professional_work", "financial_security")
            and not re.search(
                r"\b(weekly\b.*\bprogress\s+report|product\s+availability|in\s+stock|promotional|discount)\b",
                text,
            )
        ):
            urgency = "medium"
            urgency_tags.append(f"medium:actionable_{email_category}")
            score = 45.0
            factors.append({"factor": f"Actionable {email_category.replace('_', ' ')} request requiring review", "impact": "+25"})
        else:
            urgency = "low"
            urgency_tags.append("low:routine_inquiry")
            score = 20.0
            factors.append({"factor": "Routine correspondence without risk escalation", "impact": "+0"})
    else:
        urgency = "medium"
        urgency_tags.append(f"medium:standard_{category}")
        score = 45.0
        factors.append({"factor": f"Standard {category.replace('_', ' ')} baseline", "impact": "+25"})

    # 2b. Industry-specific risk signals (non-negated)
    for regex, target_level, tag in INDUSTRY_RISK_PATTERNS.get((industry or "ecommerce").lower(), []):
        active, _ = has_active_non_negated_match(text, regex)
        if active:
            urgency = max_urgency(urgency, target_level)
            urgency_tags.append(tag)
            boost = 22.0 if target_level == "critical" else 14.0
            score = min(100.0, score + boost)
            factors.append({"factor": f"{industry.title()} domain risk ({tag})", "impact": f"+{int(boost)}"})

    if email_category == "financial_security" and urgency == "medium":
        urgency = "high"
        urgency_tags.append("category_risk:financial_security")
        score = min(100.0, max(score, 68.0))
        factors.append({"factor": "Financial / security alert category sensitivity", "impact": "+18"})

    # 3. Custom workspace priority keywords
    priority_rules = (custom_config or {}).get("priority_keywords") or {}
    for kw in priority_rules.get("critical") or []:
        clean_kw = str(kw).strip()
        if clean_kw:
            active, _ = has_active_non_negated_match(text, re.compile(rf"\b{re.escape(clean_kw)}\b", re.I))
            if active:
                urgency = "critical"
                urgency_tags.append(f"custom_priority:critical:{clean_kw.lower()}")
                score = min(100.0, max(score, 90.0))
                factors.append({"factor": f"Custom critical trigger '{clean_kw}'", "impact": "+30"})
    for kw in priority_rules.get("high") or []:
        clean_kw = str(kw).strip()
        if clean_kw:
            active, _ = has_active_non_negated_match(text, re.compile(rf"\b{re.escape(clean_kw)}\b", re.I))
            if active:
                urgency = max_urgency(urgency, "high")
                urgency_tags.append(f"custom_priority:high:{clean_kw.lower()}")
                score = min(100.0, max(score, 70.0))
                factors.append({"factor": f"Custom high trigger '{clean_kw}'", "impact": "+18"})

    # 4. Sentiment & follow-up escalation
    if sentiment == "negative":
        score = min(100.0, score + (12.0 if neg_score >= 3.0 else 6.0))
        factors.append({"factor": "Negative customer sentiment detected", "impact": "+12" if neg_score >= 3.0 else "+6"})
        if neg_score >= 3.0 and urgency == "medium":
            urgency = bump_urgency(urgency, 1)
            urgency_tags.append("escalated:strong_negative_sentiment")

    has_followup_cue = bool(FOLLOWUP_CUE_RE.search(text))
    if (followup_count >= 1 or has_followup_cue) and not (negation_detected and urgency == "low"):
        if urgency in ("low", "medium"):
            urgency = bump_urgency(urgency, 1)
            urgency_tags.append("escalated:customer_followup")
            score = min(100.0, score + 14.0)
            factors.append({"factor": f"Customer follow-up activity (count={max(1, followup_count)})", "impact": "+14"})
        elif urgency == "high" and followup_count >= 2:
            urgency = "critical"
            urgency_tags.append("escalated:repeated_followups")
            score = min(100.0, score + 18.0)
            factors.append({"factor": f"Repeated unresolved follow-ups (count={followup_count})", "impact": "+18"})

    # 5. Dynamic SLA remaining time pressure (if caller supplies remaining/total ratio <= 0.25)
    if sla_remaining_ratio is not None and sla_remaining_ratio <= 0.25:
        urgency = bump_urgency(urgency, 1)
        urgency_tags.append("escalated:sla_pressure")
        score = min(100.0, score + 16.0)
        factors.append({"factor": "Less than 25% SLA time remaining", "impact": "+16"})

    return UrgencySentimentResult(
        urgency=urgency,
        sentiment=sentiment,
        urgency_tags=urgency_tags,
        sentiment_tags=sentiment_tags,
        urgency_score=round(min(100.0, max(0.0, score)), 1),
        urgency_factors=factors,
        negation_detected=negation_detected,
    )
