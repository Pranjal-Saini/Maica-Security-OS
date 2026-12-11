"""ML checkpoint: how well the detector finds each kind of personal data, on a fixed set of labelled,
made-up cases (tests/detector_cases.jsonl). A change to detect.py, Presidio, spaCy or the model must
not push any score below its floor. Raise a floor when the detector gets better; never lower one
without writing down why (rules: testing-rules.md in the vault).

    uv run python tests/test_detector_eval.py     # prints the scoreboard
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so it also runs as a plain script
from sos_agent.detect import CATEGORIES, detect  # noqa: E402

CASES = Path(__file__).with_name("detector_cases.jsonl")

# Floors, set from the scores measured on 11 Dec 2026. Precision: of what it flagged, how much was right.
# Recall: of what was really there, how much it found.
FLOOR = {  # code: (precision, recall)
    "IN_AADHAAR": (1.0, 1.0), "IN_PAN": (1.0, 1.0), "IN_GSTIN": (1.0, 1.0), "IN_UPI": (1.0, 1.0),
    "IN_MOBILE": (1.0, 1.0), "EMAIL_ADDRESS": (1.0, 1.0), "CREDIT_CARD": (1.0, 1.0),
    "PERSON": (0.66, 0.72),   # spaCy's small English model: weak on Indian names, flags stray words
}


def load() -> list[dict]:
    return [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]


def scores(cases=None) -> tuple[dict, list]:
    """{code: (precision, recall, true positives, false positives, misses)} and the cases it got wrong."""
    tally = {c: [0, 0, 0] for c in CATEGORIES}   # tp, fp, fn
    wrong = []
    for case in cases or load():
        got, want = detect(case["text"]), set(case["expect"])
        for c in got & want:
            tally[c][0] += 1
        for c in got - want:
            tally[c][1] += 1
        for c in want - got:
            tally[c][2] += 1
        if got != want:
            wrong.append((case["text"], sorted(want), sorted(got)))
    out = {}
    for c, (tp, fp, fn) in tally.items():
        out[c] = (tp / (tp + fp) if tp + fp else 1.0, tp / (tp + fn) if tp + fn else 1.0, tp, fp, fn)
    return out, wrong


def test_cases_are_well_formed():
    cases = load()
    assert len(cases) >= 60
    for case in cases:
        assert set(case) <= {"text", "expect", "note"} and set(case["expect"]) <= set(CATEGORIES), case
    for c in CATEGORIES:   # every category has things to find and things to ignore
        assert sum(c in x["expect"] for x in cases) >= 4, c


def test_detector_meets_its_floors():
    got, wrong = scores()
    below = {c: got[c][:2] for c, (p, r) in FLOOR.items() if got[c][0] < p or got[c][1] < r}
    assert not below, f"below the floor: {below}; wrong cases: {wrong}"


if __name__ == "__main__":
    got, wrong = scores()
    print(f"{'category':15} precision  recall   found  false  missed")
    for c, (p, r, tp, fp, fn) in got.items():
        print(f"{c:15} {p:9.2f} {r:7.2f} {tp:7} {fp:6} {fn:7}")
    for text, want, found in wrong:
        print(f"WRONG  wanted {want} got {found}: {text!r}")
