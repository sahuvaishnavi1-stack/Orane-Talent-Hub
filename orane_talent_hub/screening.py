"""Updated auto-screening: 10-year experience baseline, fixed-step salary penalty."""
from __future__ import annotations
from .models import Candidate, Requisition

SKILLS_MAX, EXP_MAX, SALARY_MAX = 40.0, 35.0, 25.0
EXP_BASELINE_YRS = 10.0
OVER_BUDGET_TOLERANCE = 1.20
SHORTLIST_THRESHOLD = 60.0


def matched_skills(required: list[str], have: list[str]) -> list[str]:
    owned = {s.strip().lower() for s in have}
    return [s for s in required if s.strip().lower() in owned]


def skills_points(required: list[str], have: list[str]) -> tuple[float, int]:
    matched = len(matched_skills(required, have))
    if not required or matched == 0:
        return 0.0, 0
    return (matched / len(required)) * SKILLS_MAX, matched


def experience_points(years: float) -> float:
    return min(max(years, 0.0) / EXP_BASELINE_YRS, 1.0) * EXP_MAX


def salary_points(expected_ctc: float, budget: float) -> float:
    """Full points within budget; fixed 12.5 up to 120% of budget; else 0."""
    if expected_ctc <= budget:
        return SALARY_MAX
    if expected_ctc <= budget * OVER_BUDGET_TOLERANCE:
        return SALARY_MAX / 2
    return 0.0


def score_candidate(req: Requisition, c: Candidate) -> tuple[float, int]:
    sp, matched = skills_points(req.required_skills, c.skills)
    total = sp + experience_points(c.experience_yrs) + salary_points(c.expected_ctc_lpa, req.budget_lpa)
    return round(total, 2), matched


def decide_stage(score: float, matched: int) -> str:
    return "Shortlisted" if score >= SHORTLIST_THRESHOLD and matched > 0 else "Screened"
