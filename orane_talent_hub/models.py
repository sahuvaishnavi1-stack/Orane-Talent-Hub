"""Domain models and in-memory store for Orane Talent Hub (synthetic data only)."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

ROLES = ("Hiring Manager", "HR Head", "Recruiter", "Interview Panel", "HR Analytics")
STAGES = ("Screened", "Shortlisted", "Interview", "Offer", "Hired", "Rejected")


@dataclass
class Requisition:
    req_id: str
    title: str
    department: str
    openings: int
    budget_lpa: float
    required_skills: list[str]
    status: str = "Pending Approval"  # Pending Approval -> Open -> Filled
    filled_openings: int = 0


@dataclass
class Candidate:
    cand_id: str
    name: str
    email: str
    req_id: str
    source: str
    experience_yrs: float
    expected_ctc_lpa: float
    skills: list[str]
    applied_on: date
    stage: str = "Screened"
    score: float = 0.0
    interview_date: Optional[date] = None
    panel: str = ""
    hired_on: Optional[date] = None


@dataclass
class Store:
    """Keeps requisitions by id and candidates by (cand_id, req_id)."""
    reqs: dict[str, Requisition] = field(default_factory=dict)
    cands: dict[tuple[str, str], Candidate] = field(default_factory=dict)
