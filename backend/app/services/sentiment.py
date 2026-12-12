"""Deterministic urgency and sentiment analysis engine (TASK-06)."""

from dataclasses import dataclass
import re
from typing import Any

URGENCY_ORDER = ("low", "medium", "high", "critical")
VALID_SENTIMENTS = ("negative", "neutral", "positive")

CRITICAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:production\s+down|system\s+(?:is\s+)?(?:completely\s+)?unavailable|outage|major\s+outage)\b", re.I), "critical:production_outage"),
    (re.compile(r"\b(?:urgent\s+security\s+issue|security\s+breach|data\s+leak|unauthorized\s+access)\b", re.I), "critical:security_incident"),
    (re.compile(r"\b(?:cannot\s+access\s+essential|all\s+users\s+blocked|checkout\s+(?:completely\s+)?down|total\s+failure)\b", re.I), "critical:service_blocked"),
    (re.compile(r"\b(?:application\s+crashing|app\s+crashing\s+for\s+everyone|500\s+error\s+across)\b", re.I), "critical:system_crash"),
]

HIGH_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:charged\s+twice|double\s+charge|duplicate\s+charge|serious\s+payment|payment\s+failed)\b", re.I), "high:payment_issue"),
    (re.compile(r"\b(?:repeated\s+failures|multiple\s+complaints|still\s+not\s+working|keeps?\s+crashing)\b", re.I), "high:repeated_failure"),
    (re.compile(r"\b(?:urgent\s+refund|urgent|asap|immediately|critical\s+deadline|blocked)\b", re.I), "high:urgent_request"),
    (re.compile(r"\b(?:login\s+failure|cannot\s+log\s*in|can'?t\s+log\s*in|locked\s+out)\b", re.I), "high:access_failure"),
]

LOW_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:feature\s+suggestion|feature\s+request|informational|curious|no\s+rush|when\s+convenient)\b", re.I), "low:informational_or_suggestion"),
    (re.compile(r"\b(?:general\s+question|pricing\s+info|documentation)\b", re.I), "low:general_info"),
]

FOLLOWUP_CUE_RE = re.compile(
    r"\b(?:follow(?:ing)?\s+up|still\s+waiting|still\s+not\s+(?:received|resolved|fixed)|second\s+time|third\s+time|again|no\s+response\s+yet)\b",
    re.I,
)

NEGATIVE_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:furious|unacceptable|terrible|worst|horrible|disappointed|frustrated|angry|ridiculous|fed\s+up)\b", re.I), 2.2, "sentiment:strong_negative_emotion"),
    (re.compile(r"\b(?:still\s+waiting|no\s+response|broken|crashing|failed|charged\s+twice|useless|problem|issue)\b", re.I), 1.3, "sentiment:negative_experience"),
    (re.compile(r"\b(?:cancel|complaint|dispute|lost\s+money|missed\s+deadline)\b", re.I), 1.4, "sentiment:dissatisfaction"),
]

POSITIVE_PATTERNS: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:thank\s+you|thanks|appreciate|grateful|helpful|love\s+the|great\s+service|awesome|wonderful)\b", re.I), 1.8, "sentiment:appreciation"),
    (re.compile(r"\b(?:happy|pleased|smooth|works\s+great|resolved\s+quickly|good\s+job)\b", re.I), 1.5, "sentiment:positive_feedback"),
]


@dataclass(frozen=True)
class UrgencySentimentResult:
    """Explainable urgency and sentiment scoring result."""

    urgency: str
    sentiment: str
    urgency_tags: list[str]
    sentiment_tags: list[str]


def max_urgency(level_a: str, level_b: str) -> str:
    """Return the higher of two urgency levels without downgrading."""
    idx_a = URGENCY_ORDER.index(level_a) if level_a in URGENCY_ORDER else 1
    idx_b = URGENCY_ORDER.index(level_b) if level_b in URGENCY_ORDER else 1
    return URGENCY_ORDER[max(idx_a, idx_b)]


def bump_urgency(level: str, steps: int = 1) -> str:
    """Escalate urgency upward by ``steps``, capped at critical."""
    idx = URGENCY_ORDER.index(level) if level in URGENCY_ORDER else 1
    return URGENCY_ORDER[min(len(URGENCY_ORDER) - 1, idx + max(0, steps))]


def analyze_urgency_and_sentiment(
    subject: str,
    body: str,
    *,
    category: str = "general_inquiry",
    followup_count: int = 0,
    custom_config: dict[str, Any] | None = None,
) -> UrgencySentimentResult:
    """Determine urgency (critical/high/medium/low) and sentiment (negative/neutral/positive)."""
    text = f"{subject or ''}\n{body or ''}".strip()

    # 1. Sentiment scoring
    neg_score = 0.0
    pos_score = 0.0
    sentiment_tags: list[str] = []

    for regex, weight, tag in NEGATIVE_PATTERNS:
        if regex.search(text):
            neg_score += weight
            sentiment_tags.append(tag)

    for regex, weight, tag in POSITIVE_PATTERNS:
        if regex.search(text):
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

    # 2. Urgency scoring
    urgency_tags: list[str] = []

    if category == "spam":
        return UrgencySentimentResult(
            urgency="low",
            sentiment=sentiment,
            urgency_tags=["low:spam_deprioritized"],
            sentiment_tags=sentiment_tags,
        )

    matched_critical = [tag for regex, tag in CRITICAL_PATTERNS if regex.search(text)]
    matched_high = [tag for regex, tag in HIGH_PATTERNS if regex.search(text)]
    matched_low = [tag for regex, tag in LOW_PATTERNS if regex.search(text)]

    if matched_critical:
        urgency = "critical"
        urgency_tags.extend(matched_critical)
    elif matched_high:
        urgency = "high"
        urgency_tags.extend(matched_high)
    elif matched_low and sentiment != "negative":
        urgency = "low"
        urgency_tags.extend(matched_low)
    elif category == "general_inquiry" and sentiment != "negative":
        urgency = "low"
        urgency_tags.append("low:routine_inquiry")
    else:
        urgency = "medium"
        urgency_tags.append(f"medium:standard_{category}")

    # 3. Custom workspace priority keywords
    priority_rules = (custom_config or {}).get("priority_keywords") or {}
    for kw in priority_rules.get("critical") or []:
        clean_kw = str(kw).strip()
        if clean_kw and re.search(rf"\b{re.escape(clean_kw)}\b", text, re.I):
            urgency = "critical"
            urgency_tags.append(f"custom_priority:critical:{clean_kw.lower()}")
    for kw in priority_rules.get("high") or []:
        clean_kw = str(kw).strip()
        if clean_kw and re.search(rf"\b{re.escape(clean_kw)}\b", text, re.I):
            urgency = max_urgency(urgency, "high")
            urgency_tags.append(f"custom_priority:high:{clean_kw.lower()}")

    # 4. Context & follow-up escalation
    if sentiment == "negative" and neg_score >= 3.0 and urgency == "medium":
        urgency = bump_urgency(urgency, 1)
        urgency_tags.append("escalated:strong_negative_sentiment")

    has_followup_cue = bool(FOLLOWUP_CUE_RE.search(text))
    if followup_count >= 1 or has_followup_cue:
        if urgency in ("low", "medium"):
            urgency = bump_urgency(urgency, 1)
            urgency_tags.append("escalated:customer_followup")
        elif urgency == "high" and followup_count >= 2:
            urgency = "critical"
            urgency_tags.append("escalated:repeated_followups")

    return UrgencySentimentResult(
        urgency=urgency,
        sentiment=sentiment,
        urgency_tags=urgency_tags,
        sentiment_tags=sentiment_tags,
    )
