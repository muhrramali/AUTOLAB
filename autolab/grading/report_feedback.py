"""Heuristic lab-report feedback generator (DOC family, RQ1).

IMPORTANT - what this is and is not:
This is a transparent, rule-based baseline that checks STRUCTURAL rubric
criteria (are the expected sections present, is quantitative evidence
referenced, are figures/tables cited...). It does NOT judge content quality
and it does not pretend to be a language model. In the thesis it serves as
the interpretable baseline against which learned graders are compared, and
as a first-pass checklist for students before submission.
"""
from __future__ import annotations

import re

DEFAULT_RUBRIC = [
    {"criterion": "Aim / objective stated",
     "patterns": [r"\b(aim|objective|purpose|goal)s?\b"]},
    {"criterion": "Equipment / materials listed",
     "patterns": [r"\b(apparatus|equipment|materials|components|instrument)s?\b"]},
    {"criterion": "Procedure / method described",
     "patterns": [r"\b(procedure|method|steps|setup|circuit|experiment)\b"]},
    {"criterion": "Results presented",
     "patterns": [r"\b(results?|readings?|measurements?|observations?)\b"]},
    {"criterion": "Analysis / discussion",
     "patterns": [r"\b(discussion|analysis|compared?|because|therefore|due to)\b"]},
    {"criterion": "Conclusion present",
     "patterns": [r"\b(conclusion|concluded|in summary|to conclude)\b"]},
    {"criterion": "References cited",
     "patterns": [r"\b(references?|bibliography|\[\d+\]|et al\.?)\b"]},
]


def analyze_report(text: str, rubric: list[dict] | None = None,
                   min_words: int = 200) -> dict:
    rubric = rubric or DEFAULT_RUBRIC
    words = len(text.split())
    per = []
    for item in rubric:
        found = any(re.search(p, text, re.IGNORECASE) for p in item["patterns"])
        per.append({"criterion": item["criterion"], "score": 2 if found else 0,
                    "comment": "evidence found" if found else
                    "no evidence of this section/element"})
    numeric_evidence = len(re.findall(r"\b\d+\.?\d*\s*(V|A|mA|k?Ω|ohm|Hz|s|ms|°C|%)\b",
                                      text, re.IGNORECASE))
    fig_refs = len(re.findall(r"\b(figure|fig\.?|table)\s*\d+", text, re.IGNORECASE))
    if numeric_evidence >= 3:
        per.append({"criterion": "Quantitative data with units",
                    "score": 2, "comment": f"{numeric_evidence} measured values with units"})
    elif numeric_evidence >= 1:
        per.append({"criterion": "Quantitative data with units", "score": 1,
                    "comment": f"only {numeric_evidence} measured value(s) with units"})
    else:
        per.append({"criterion": "Quantitative data with units", "score": 0,
                    "comment": "no measured values with units found"})
    if fig_refs >= 1:
        per.append({"criterion": "Figures/tables referenced in text", "score": 2,
                    "comment": f"{fig_refs} figure/table reference(s)"})
    else:
        per.append({"criterion": "Figures/tables referenced in text", "score": 0,
                    "comment": "no 'Figure N' / 'Table N' references found"})

    structure_score = sum(p["score"] for p in per)
    max_score = 2 * len(per)
    length_flag = None
    if words < min_words:
        length_flag = (f"Report is short ({words} words < {min_words} expected); "
                       "most lab reports need more detail.")
    return {
        "word_count": words,
        "rubric_results": per,
        "structure_score_pct": round(100.0 * structure_score / max_score, 1),
        "structure_score": structure_score,
        "max_score": max_score,
        "length_warning": length_flag,
        "notes": ("Heuristic structural baseline - it checks that expected "
                  "sections and evidence exist, not whether they are correct. "
                  "Human review remains required."),
    }


def feedback_markdown(report: dict) -> str:
    lines = [
        f"**Structural rubric score: {report['structure_score']}/{report['max_score']} "
        f"({report['structure_score_pct']}%)** - {report['word_count']} words",
        "",
        "| Criterion | Score | Comment |", "|---|---|---|",
    ]
    for r in report["rubric_results"]:
        lines.append(f"| {r['criterion']} | {r['score']}/2 | {r['comment']} |")
    if report["length_warning"]:
        lines.append("")
        lines.append(f"- {report['length_warning']}")
    lines.append("")
    lines.append(f"*{report['notes']}*")
    return "\n".join(lines)
