"""Synthetic seed data (fictional people and numbers)."""
from __future__ import annotations
from datetime import date
from .hub import Hub


def seed(hub: Hub) -> None:
    """Load data through the real handlers (bypassing the rate limiter)."""
    hub._create_requisition(req_id="R1", title="Backend Engineer", department="Engineering", openings=2,
                            budget_lpa=20.0, required_skills=["python", "sql", "apis"])
    hub._approve_requisition("R1")
    hub._create_requisition(req_id="R2", title="HR Generalist", department="HR", openings=1,
                            budget_lpa=10.0, required_skills=["onboarding", "payroll"])
    hub._approve_requisition("R2")
    hub._create_requisition(req_id="R3", title="Data Analyst", department="Analytics", openings=1,
                            budget_lpa=14.0, required_skills=["sql", "excel"])
    people = [("C1", "Asha Rao", "R1", "Referral", 8, 18, ["python", "sql", "apis"], date(2026, 10, 1)),
              ("C2", "Vikram Nair", "R1", "Portal", 3, 23, ["python"], date(2026, 10, 5)),
              ("C3", "Meera Iyer", "R2", "LinkedIn", 6, 9, ["onboarding", "payroll"], date(2026, 10, 8)),
              ("C4", "Kabir Sen", "R1", "LinkedIn", 1, 30, ["java"], date(2026, 10, 9))]
    for cid, nm, rid, src, exp, ctc, sk, on in people:
        hub._register_candidate(cand_id=cid, name=nm, email=f"{nm.split()[0].lower()}@example.com", req_id=rid,
                                source=src, experience_yrs=exp, expected_ctc_lpa=ctc, skills=sk, applied_on=on)
