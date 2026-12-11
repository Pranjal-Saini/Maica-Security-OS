"""PII detection: Presidio with Indian recognizers (checksums where the format has one).

Categories here are the findings contract; the API accepts only these codes.
"""
import re
from functools import cache

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import NlpEngineProvider

# code -> (label, default sensitivity). Mirrors api/app/agents.py CATEGORIES.
CATEGORIES = {
    "IN_AADHAAR": ("Aadhaar number", "high"),
    "IN_PAN": ("PAN", "high"),
    "IN_GSTIN": ("GSTIN", "medium"),
    "IN_UPI": ("UPI ID", "high"),
    "IN_MOBILE": ("Mobile number", "medium"),
    "EMAIL_ADDRESS": ("Email address", "medium"),
    "CREDIT_CARD": ("Card number", "high"),
    "PERSON": ("Person name", "medium"),
}

# Verhoeff tables (Aadhaar's check digit).
_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
      [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
      [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
      [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
      [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
      [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff_ok(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def aadhaar_ok(s: str) -> bool:
    d = re.sub(r"[\s-]", "", s)
    return len(d) == 12 and d[0] not in "01" and verhoeff_ok(d)


def pan_ok(s: str) -> bool:
    # 4th character is the holder type: P person, C company, H HUF, F firm, ...
    return bool(re.fullmatch(r"[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]", s))


_B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_ok(s: str) -> bool:
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", s) or not pan_ok(s[2:12]):
        return False
    total = 0
    for i, ch in enumerate(s[:14]):
        v = _B36.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return s[14] == _B36[(36 - total % 36) % 36]


class _Checked(PatternRecognizer):
    def __init__(self, entity, regex, check, score=0.9):
        super().__init__(supported_entity=entity, patterns=[Pattern(entity, regex, score)])
        self._check = check

    def validate_result(self, pattern_text):
        return self._check(pattern_text)  # False drops the match


INDIAN_RECOGNIZERS = [
    _Checked("IN_AADHAAR", r"(?<!\d)[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?!\d)", aadhaar_ok),
    _Checked("IN_PAN", r"\b[A-Z]{5}\d{4}[A-Z]\b", pan_ok),
    _Checked("IN_GSTIN", r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", gstin_ok),
    # handle@psp with no dot after the PSP, so email addresses don't match
    PatternRecognizer(supported_entity="IN_UPI",
                      patterns=[Pattern("IN_UPI", r"\b[\w.-]{2,256}@[a-zA-Z]{2,64}\b(?![.@\w])", 0.7)]),
    PatternRecognizer(supported_entity="IN_MOBILE",
                      patterns=[Pattern("IN_MOBILE", r"(?<![\d+])(?:\+?91[\s-]?|0)?(?:[6-9]\d{9}|[6-9]\d{4}[\s-]\d{5}"
                                                     r"|[6-9]\d{2}[\s-]\d{3}[\s-]\d{4})(?![\d-])", 0.6)]),   # 10 digits, 5-5 or 3-3-4
]


@cache
def engine() -> AnalyzerEngine:
    nlp = NlpEngineProvider(nlp_configuration={
        "nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}]}).create_engine()
    e = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
    for r in INDIAN_RECOGNIZERS:
        e.registry.add_recognizer(r)
    return e


MIN_SCORE = 0.5


def detect(text: str) -> set[str]:
    """Category codes present in text. Never returns the matched values."""
    if not text or not text.strip():
        return set()
    hits = engine().analyze(text=text[:100_000], language="en", entities=list(CATEGORIES), score_threshold=MIN_SCORE)
    return {h.entity_type for h in hits}


# The shapes the control plane refuses in a location (VALUE_SHAPED in api/app/agents.py; keep in step).
# Masked after Presidio so one odd table or file name can't get a whole scan rejected.
VALUE_SHAPED = re.compile(r"\d{10,}|[A-Z]{5}\d{4}[A-Z]|[^\s/\\]*@[^\s/\\]*")


def redact(text: str) -> str:
    """Replace any PII in an outgoing string (e.g. a file path) with its category code, then mask
    anything else value-shaped."""
    hits = engine().analyze(text=text, language="en", entities=list(CATEGORIES), score_threshold=MIN_SCORE)
    cut = len(text)
    for h in sorted(hits, key=lambda h: h.start, reverse=True):
        if h.end <= cut:  # skip spans overlapping one already replaced
            text = text[:h.start] + f"[{h.entity_type}]" + text[h.end:]
            cut = h.start
    return VALUE_SHAPED.sub("[REDACTED]", text)
