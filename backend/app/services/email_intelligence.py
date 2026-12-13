"""Hybrid 10-category Email Intelligence classifier (Naive Bayes TF ML + contextual rules) (Stage 4)."""

from collections import defaultdict
from dataclasses import dataclass
import math
import re
from typing import Any

EMAIL_INTELLIGENCE_CATEGORIES: tuple[str, ...] = (
    "personal",
    "professional_work",
    "transactional",
    "promotional",
    "shopping",
    "financial_security",
    "healthcare",
    "notifications",
    "spam",
    "other",
)

EMAIL_CATEGORY_LABELS: dict[str, str] = {
    "personal": "Personal",
    "professional_work": "Professional / Work",
    "transactional": "Transactional",
    "promotional": "Promotional",
    "shopping": "Shopping",
    "financial_security": "Financial / Security",
    "healthcare": "Healthcare",
    "notifications": "Notifications",
    "spam": "Spam",
    "other": "Other",
}

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

# Curated multi-industry training corpus for deterministic zero-dependency Naive Bayes scoring.
TRAINING_CORPUS: dict[str, list[str]] = {
    "personal": [
        "dinner this weekend family birthday plans call me",
        "hey friend photos from trip catch up coffee tomorrow",
        "happy anniversary mom dad weekend visit home",
        "thanks for helping move apartment see you sunday",
        "checking in how have you been personal note",
    ],
    "professional_work": [
        "quarterly roadmap review meeting agenda slide deck",
        "pull request code review deployment schedule sprint planning",
        "production server outage 500 error login failure sso",
        "vendor contract nda procurement approval hr onboarding",
        "project update client deliverable feedback action items",
    ],
    "transactional": [
        "receipt invoice confirmation payment successful transaction id",
        "subscription renewal billing statement paid amount",
        "verification code otp one time password account activity",
        "booking confirmed itinerary e-ticket reference number",
        "refund request duplicate charge reversal receipt",
    ],
    "promotional": [
        "exclusive newsletter seasonal sale 30 percent off new collection",
        "product launch webinar invitation early access discount code",
        "summer clearance deals storewide offers unsubscribe newsletter",
        "flash sale weekend specials member perks loyalty rewards",
        "new arrivals catalog curated picks promo code",
    ],
    "shopping": [
        "order shipped tracking number delivery courier package arrived",
        "order damaged wrong item delivered return replacement exchange",
        "order ord refund not received checkout cart failed",
        "estimated delivery date warehouse dispatch carrier update",
        "return label package missing order status inquiry",
    ],
    "financial_security": [
        "unauthorized transaction credit card alert bank fraud",
        "double charge payment reversal chargeback billing dispute",
        "security incident suspicious login attempt account compromised",
        "two factor authentication reset password security advisory",
        "wire transfer failed payout bank settlement discrepancy",
    ],
    "healthcare": [
        "clinic appointment reschedule doctor consultation slot",
        "patient portal telehealth lab results medical report",
        "hospital bill copay insurance claim verification",
        "prescription refill pharmacy clinic desk checkup",
        "diagnostic imaging health check appointment confirmation",
    ],
    "notifications": [
        "automated digest system alert status report notification",
        "calendar reminder event starts soon weekly summary",
        "password changed account settings notification do not reply",
        "comment mentioned you issue tracker github jira alert",
        "backup completed nightly cron monitoring notification",
    ],
    "spam": [
        "congratulations you won lottery prize claim gift card",
        "verify your password immediately suspended click here link",
        "guaranteed roi earn daily crypto giveaway wire transfer",
        "buy followers seo backlinks urgent unsolicited offer",
        "nigerian prince inheritance unclaimed funds reply bank details",
    ],
    "other": [
        "hello checking in regarding previous note",
        "general correspondence miscellaneous attachment enclosed",
        "please let me know your availability",
    ],
}


def _tokenize_ngrams(text: str) -> list[str]:
    words = TOKEN_RE.findall((text or "").lower())
    grams = list(words)
    for i in range(len(words) - 1):
        grams.append(f"{words[i]}_{words[i + 1]}")
    return grams


class _MultinomialNBTextModel:
    """Lightweight deterministic Naive Bayes classifier over unigrams + bigrams."""

    def __init__(self, corpus: dict[str, list[str]], alpha: float = 1.0) -> None:
        self.alpha = alpha
        self.classes = tuple(corpus.keys())
        self.vocab: set[str] = set()
        self.token_counts: dict[str, dict[str, int]] = {}
        self.class_total_tokens: dict[str, int] = {}
        self.log_priors: dict[str, float] = {}

        total_docs = sum(len(docs) for docs in corpus.values())
        for label, docs in corpus.items():
            counts: dict[str, int] = defaultdict(int)
            total = 0
            for doc in docs:
                for tok in _tokenize_ngrams(doc):
                    counts[tok] += 1
                    self.vocab.add(tok)
                    total += 1
            self.token_counts[label] = counts
            self.class_total_tokens[label] = total
            self.log_priors[label] = math.log(max(len(docs), 1) / max(total_docs, 1))

    def predict_probs(self, text: str) -> dict[str, float]:
        tokens = _tokenize_ngrams(text)
        vocab_size = max(len(self.vocab), 1)
        log_scores: dict[str, float] = {}
        for label in self.classes:
            score = self.log_priors[label]
            denom = self.class_total_tokens[label] + self.alpha * vocab_size
            counts = self.token_counts[label]
            for tok in tokens:
                score += math.log((counts.get(tok, 0) + self.alpha) / denom)
            log_scores[label] = score

        max_log = max(log_scores.values())
        exp_scores = {k: math.exp(v - max_log) for k, v in log_scores.items()}
        total_exp = sum(exp_scores.values()) or 1.0
        return {k: round(v / total_exp, 4) for k, v in exp_scores.items()}


_NB_MODEL = _MultinomialNBTextModel(TRAINING_CORPUS)

# Contextual regex patterns: (pattern, email_category, weight, tag)
CONTEXT_PATTERNS: list[tuple[re.Pattern[str], str, float, str]] = [
    # Spam / phishing (kept distinct from legitimate marketing!)
    (
        re.compile(
            r"\b(?:verify\s+your\s+password\s+immediately|account\s+suspended\s+click\s+here|"
            r"claim\s+your\s+prize|claim\s+your\s+reward|you\s+(?:have\s+)?won|lottery|crypto\s+giveaway|"
            r"guaranteed\s+roi|guaranteed\s+to\s+boost|urgent\s+wire\s+transfer|promotional\s+wire|unverified\s+link|"
            r"verify\s+your\s+bank\s+account|exclusive\s+marketing\s+partnership|seo\s+backlinks|buy\s+followers|"
            r"earn\s+\$\d+[,\d]*\s+(?:daily|weekly))\b",
            re.I,
        ),
        "spam",
        4.6,
        "ctx:phishing_or_scam",
    ),
    (
        re.compile(r"https?://(?:bit\.ly|tinyurl\.com|[^\s]*\.(?:ru|tk|xyz|top|click))/[^\s]*", re.I),
        "spam",
        3.2,
        "ctx:suspicious_short_link",
    ),
    # Legitimate Promotional (never blindly tagged Spam)
    (
        re.compile(
            r"\b(?:newsletter|seasonal\s+sale|summer\s+sale|winter\s+sale|flash\s+sale|"
            r"new\s+collection|early\s+access|webinar\s+invitation|discount\s+code|"
            r"promo\s+code|\d+%\s+off|loyalty\s+rewards|member\s+perks|"
            r"creative\s+subscription|pro\s+suite|annual\s+billing|upgrade\s+your\s+creative\s+workspace|"
            r"promotional\s+(?:package|offer|pricing|discount)|limited[- ]time\s+(?:promotional\s+)?offer|"
            r"business\s+promotion|marketing\s+software|marketing\s+supplies|save\s+\d+%|unsubscribe\s+anytime)\b",
            re.I,
        ),
        "promotional",
        5.0,
        "ctx:legit_promotional",
    ),
    # Financial / Security
    (
        re.compile(
            r"\b(?:charged\s+twice|double\s+charge|duplicate\s+charge|unauthorized\s+charge|"
            r"payment\s+reversal|chargeback|fraud|security\s+breach|data\s+leak|"
            r"unauthorized\s+access|billing\s+dispute|money\s+back|suspicious\s+login\s+attempts?|brute[- ]?force)\b",
            re.I,
        ),
        "financial_security",
        3.9,
        "ctx:financial_or_security",
    ),
    # Healthcare
    (
        re.compile(
            r"\b(?:appointment|reschedule|clinic|patient(?:\s+portal|\s+report)?|telehealth|"
            r"lab\s+results|medical\s+(?:report|emergency|assistance)|discharge\s+summary|copay|insurance\s+claim|"
            r"prescription|doctor|diagnosis|nursing\s+staff|duty\s+roster|shift\s+rotation|outpatient|"
            r"hospital\s+staff|clinical\s+staff|ward\s+[a-z0-9]+|cardiology|triage|chest\s+pain|respiratory\s+distress)\b",
            re.I,
        ),
        "healthcare",
        4.0,
        "ctx:healthcare_ops",
    ),
    # Shopping / Orders
    (
        re.compile(
            r"\b(?:ord[-_ ]?[a-z]{0,4}\d+|order\s*#?[a-z]{0,4}\d+|arrived\s+damaged|received\s+damaged|wrong\s+item|"
            r"missing\s+package|shipment|courier|tracking\s+number|replacement|has\s+still\s+not\s+arrived|"
            r"checkout|cart|delivery\s+delay|refund|product\s+availability|wireless\s+headphones|in\s+stock|"
            r"product\s+warranty|warranty\s+period|warranty\s+service)\b",
            re.I,
        ),
        "shopping",
        3.6,
        "ctx:shopping_or_order",
    ),
    # Transactional
    (
        re.compile(
            r"\b(?:receipt|invoice\s+#?\d+|payment\s+confirmation|transaction\s+id|"
            r"verification\s+code|one[- ]time\s+password|\botp\b|booking\s+confirmed)\b",
            re.I,
        ),
        "transactional",
        3.1,
        "ctx:transactional_record",
    ),
    # Notifications
    (
        re.compile(
            r"\b(?:automated\s+notification|do\s+not\s+reply|noreply|digest|reminder|"
            r"mentioned\s+you|status\s+alert|system\s+notification|weekly\s+summary)\b",
            re.I,
        ),
        "notifications",
        3.0,
        "ctx:automated_notification",
    ),
    # Professional / Work
    (
        re.compile(
            r"\b(?:production\s+down|production\s+server|500\s+error|502|503|stack\s+trace|login\s+failure|"
            r"application\s+crashing|system\s+unavailable|\bsso\b|\bapi\b|api\s+integration|sprint|"
            r"pull\s+request|vendor\s+contract|\bnda\b|deployment|roadmap|meeting\s+agenda|"
            r"website\s+design|client\s+project|design\s+submission|updated\s+requirements|"
            r"meeting\s+confirmation|review\s+call|final\s+website\s+delivery|progress\s+report|"
            r"software\s+development)\b",
            re.I,
        ),
        "professional_work",
        3.5,
        "ctx:work_or_technical",
    ),
    # Personal
    (
        re.compile(
            r"\b(?:birthday|anniversary|family|dinner\s+tonight|this\s+weekend|"
            r"catch\s+up|coffee\s+tomorrow|vacation\s+photos|mom|dad|bro|sis)\b",
            re.I,
        ),
        "personal",
        2.9,
        "ctx:personal_social",
    ),
]

INDUSTRY_CATEGORY_PRIORS: dict[str, dict[str, float]] = {
    "personal": {"personal": 0.9, "shopping": 0.4, "promotional": 0.3, "financial_security": 0.4},
    "ecommerce": {"shopping": 1.1, "transactional": 0.7, "financial_security": 0.6},
    "healthcare": {"healthcare": 1.4, "financial_security": 0.5, "notifications": 0.3},
    "corporate": {"professional_work": 1.2, "transactional": 0.5, "financial_security": 0.5},
    "it": {"professional_work": 1.3, "notifications": 0.6, "financial_security": 0.6},
    "education": {"professional_work": 0.8, "transactional": 0.5, "notifications": 0.4},
    "custom": {},
    "other": {},
}

FREE_WEBMAIL_DOMAINS = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com"}


@dataclass(frozen=True)
class EmailIntelligenceResult:
    """Result from classifying an email into the 10 Email Intelligence categories."""

    email_category: str
    label: str
    confidence: float
    needs_review: bool
    reasoning_tags: list[str]
    ml_probabilities: dict[str, float]
    scores: dict[str, float]


def classify_email_intelligence(
    *,
    sender_email: str,
    subject: str,
    body: str,
    industry: str = "personal",
    context_text: str | None = None,
    headers_json: dict[str, Any] | None = None,
    needs_review_threshold: float = 65.0,
) -> EmailIntelligenceResult:
    """Classify an email across the 10 intelligence categories combining ML + contextual rules."""
    clean_sender = (sender_email or "").strip().lower()
    clean_subject = (subject or "").strip()
    clean_body = (body or "").strip()
    clean_context = (context_text or "").strip()
    combined = f"{clean_subject}\n{clean_body}\n{clean_context}".strip()

    ml_probs = _NB_MODEL.predict_probs(combined)
    scores: dict[str, float] = {cat: round(ml_probs[cat] * 3.5, 3) for cat in EMAIL_INTELLIGENCE_CATEGORIES}
    matched_tags: dict[str, list[str]] = {cat: [] for cat in EMAIL_INTELLIGENCE_CATEGORIES}

    # Sender domain / local-part context cues
    local_part, _, domain = clean_sender.partition("@")
    if local_part.startswith(("noreply", "no-reply", "notifications", "alerts", "mailer-daemon")):
        scores["notifications"] += 1.6
        matched_tags["notifications"].append("sender:automated_noreply")
    elif local_part.startswith(("newsletter", "marketing", "offers", "deals", "promo")):
        scores["promotional"] += 1.9
        matched_tags["promotional"].append("sender:marketing_mailbox")
    elif local_part.startswith(("security", "fraud", "billing", "payments")):
        scores["financial_security"] += 1.7
        matched_tags["financial_security"].append("sender:finance_security_desk")
    elif local_part.startswith(("appointments", "clinic", "patient", "care")) or "hospital" in domain or "clinic" in domain:
        scores["healthcare"] += 1.8
        matched_tags["healthcare"].append("sender:healthcare_domain")
    elif local_part.startswith(("orders", "store", "shop", "returns")):
        scores["shopping"] += 1.5
        matched_tags["shopping"].append("sender:retail_desk")

    headers = {str(k).lower(): str(v) for k, v in (headers_json or {}).items()}
    if "list-unsubscribe" in headers:
        scores["promotional"] += 2.2
        matched_tags["promotional"].append("header:list_unsubscribe")
    if headers.get("auto-submitted", "").lower() not in ("", "no"):
        scores["notifications"] += 1.8
        matched_tags["notifications"].append("header:auto_submitted")

    # Contextual weighted phrases (subject weighted slightly higher than body)
    has_phishing_cue = False
    for regex, category, weight, tag in CONTEXT_PATTERNS:
        in_subject = bool(regex.search(clean_subject))
        in_body = bool(regex.search(f"{clean_body}\n{clean_context}"))
        if not (in_subject or in_body):
            continue
        if category == "spam":
            has_phishing_cue = True
        if in_subject:
            scores[category] += round(weight * 1.35, 2)
            matched_tags[category].append(f"subject:{tag}")
        if in_body:
            scores[category] += weight
            matched_tags[category].append(f"body:{tag}")

    # Do not let legitimate promotional marketing be misclassified as spam when no phishing signals exist
    if scores["promotional"] >= 3.0 and not has_phishing_cue:
        scores["spam"] = max(0.0, scores["spam"] - 1.5)
        matched_tags["promotional"].append("rule:legit_promo_not_spam")

    # Apply industry personalization priors only when relevant signal or baseline routing applies
    ind_key = (industry or "personal").strip().lower()
    for cat, bonus in INDUSTRY_CATEGORY_PRIORS.get(ind_key, {}).items():
        if matched_tags[cat] or ml_probs.get(cat, 0.0) >= 0.14:
            scores[cat] += bonus
            matched_tags[cat].append(f"industry_boost:{ind_key}")

    # Short personal greetings from free webmail with zero business/promo cues lean Personal over Other
    if (
        domain in FREE_WEBMAIL_DOMAINS
        and not matched_tags["shopping"]
        and not matched_tags["financial_security"]
        and not matched_tags["spam"]
        and len(clean_body.split()) <= 45
        and matched_tags["personal"]
    ):
        scores["personal"] += 0.8

    ranked = sorted(
        EMAIL_INTELLIGENCE_CATEGORIES,
        key=lambda c: scores[c],
        reverse=True,
    )
    top_cat = ranked[0]
    runner_up = ranked[1]
    top_score = scores[top_cat]
    runner_score = scores[runner_up]
    margin = max(0.0, top_score - runner_score)

    # Very weak overall evidence falls back cleanly to "other" with Needs Review flag
    if top_score < 2.2 and not matched_tags[top_cat]:
        return EmailIntelligenceResult(
            email_category="other",
            label=EMAIL_CATEGORY_LABELS["other"],
            confidence=42.0,
            needs_review=True,
            reasoning_tags=["fallback:weak_classification_signal", "needs_review:low_confidence"],
            ml_probabilities=ml_probs,
            scores={k: round(v, 2) for k, v in scores.items()},
        )

    ml_top_prob = ml_probs.get(top_cat, 0.0)
    raw_conf = 48.0 + min(top_score * 5.2, 30.0) + min(margin * 6.0, 16.0) + min(ml_top_prob * 12.0, 6.0)
    if margin < 0.75:
        raw_conf -= 10.0
        matched_tags[top_cat].append(f"ambiguous:{top_cat}_vs_{runner_up}")

    confidence = round(max(10.0, min(99.0, raw_conf)), 1)
    needs_review = confidence < float(needs_review_threshold)
    tags = matched_tags[top_cat] + [
        f"ml_top_prob:{ml_top_prob:.2f}",
        f"score:{top_cat}={top_score:.2f}",
    ]
    if needs_review:
        tags.append(f"needs_review:below_{int(needs_review_threshold)}")
    if top_cat == "healthcare" and re.search(
        r"\b(?:incorrect\s+patient\s+report|serious\s+discrepancy)\b",
        f"{clean_subject} {clean_body}",
        re.I,
    ):
        needs_review = True
        tags.append("needs_review:clinical_discrepancy")

    return EmailIntelligenceResult(
        email_category=top_cat,
        label=EMAIL_CATEGORY_LABELS.get(top_cat, top_cat),
        confidence=confidence,
        needs_review=needs_review,
        reasoning_tags=tags,
        ml_probabilities=ml_probs,
        scores={k: round(v, 2) for k, v in scores.items()},
    )
