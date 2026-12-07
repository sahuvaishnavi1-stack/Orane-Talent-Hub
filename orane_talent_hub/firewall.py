"""Application firewall: rate limit, RBAC, sanitisation, state guards, audit log.

Order of checks: unknown role -> per-role rate limit -> permission -> input
validation -> business/stage guards. Every call is logged with a reason code.
Attempts rejected for RATE_LIMITED are not added to the window (so it slides);
all other attempts count toward the role's 20-per-60s budget.
"""
from __future__ import annotations
import re
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable
from .models import ROLES, Store

RATE_LIMIT, WINDOW_SECONDS = 20, 60.0

PERMISSIONS: dict[str, frozenset[str]] = {
    "Hiring Manager": frozenset({"create_requisition", "view_pipeline"}),
    "HR Head": frozenset({"approve_requisition", "view_pipeline", "analytics"}),
    "Recruiter": frozenset({"register_candidate", "manual_shortlist", "reject_candidate",
                            "schedule_interview", "issue_offer", "mark_hired", "view_pipeline"}),
    "Interview Panel": frozenset({"schedule_interview", "view_pipeline"}),
    "HR Analytics": frozenset({"analytics", "export_csv", "view_pipeline"}),
}


class Reject(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Decision:
    ts: float
    role: str
    action: str
    allowed: bool
    code: str
    detail: str = ""
    params: dict[str, Any] = field(default_factory=dict)


# ---- sanitisation helpers -------------------------------------------------
def _text(p: dict, k: str, n: int = 80) -> str:
    v = str(p.get(k, "")).strip()
    if not v or len(v) > n or any(ord(ch) < 32 for ch in v):
        raise Reject("INVALID_INPUT", f"'{k}' must be 1-{n} printable characters")
    return v


def _id(p: dict, k: str) -> str:
    v = _text(p, k, 20)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", v):
        raise Reject("INVALID_INPUT", f"'{k}' may contain only letters, digits, _ and -")
    return v


def _num(p: dict, k: str, lo: float, hi: float = 1e7, exclusive: bool = False, cast=float):
    try:
        v = cast(str(p.get(k)).strip())
    except (TypeError, ValueError):
        raise Reject("INVALID_INPUT", f"'{k}' must be a number") from None
    if v != v or v > hi or v < lo or (exclusive and v == lo):
        raise Reject("INVALID_INPUT", f"'{k}' out of bounds")
    return v


def _skills(p: dict, k: str, required: bool) -> list[str]:
    raw = p.get(k, [])
    items = raw.split(",") if isinstance(raw, str) else list(raw)
    out = [_text({"s": i}, "s", 30) for i in items if str(i).strip()]
    if required and not out:
        raise Reject("INVALID_INPUT", f"'{k}' needs at least one skill")
    return out


def _date(p: dict, k: str) -> date:
    try:
        return date.fromisoformat(str(p.get(k, "")).strip())
    except ValueError:
        raise Reject("INVALID_INPUT", f"'{k}' must be YYYY-MM-DD") from None


def _email(p: dict, k: str) -> str:
    v = _text(p, k, 120)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", v):
        raise Reject("INVALID_INPUT", "email must contain '@' with text on both sides")
    return v


def _key(p: dict) -> dict:
    return {"cand_id": _id(p, "cand_id"), "req_id": _id(p, "req_id")}


class Firewall:
    """Intercepts every action before any state mutation."""

    def __init__(self, store: Store, clock: Callable[[], float] = time.monotonic,
                 limit: int = RATE_LIMIT, window: float = WINDOW_SECONDS) -> None:
        self.store, self._clock, self.limit, self.window = store, clock, limit, window
        self._hits: dict[str, deque[float]] = {r: deque() for r in ROLES}
        self.log: list[Decision] = []

    def remaining(self, role: str) -> int:
        now, q = self._clock(), self._hits[role]
        return self.limit - sum(1 for t in q if now - t < self.window)

    def inspect(self, role: str, action: str, params: dict[str, Any]) -> Decision:
        now = self._clock()
        try:
            if role not in self._hits:
                raise Reject("UNKNOWN_ROLE", f"unknown role '{role}'")
            q = self._hits[role]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise Reject("RATE_LIMITED", f"{self.limit} actions/{int(self.window)}s exceeded for {role}")
            q.append(now)
            if action not in PERMISSIONS[role]:
                raise Reject("ROLE_DENIED", f"{role} may not perform '{action}'")
            clean = self._validate(action, params)
            self._guard(action, clean)
        except Reject as r:
            d = Decision(now, role, action, False, r.code, r.detail)
        else:
            d = Decision(now, role, action, True, "ALLOWED", "", clean)
        self.log.append(d)
        return d

    # ---- validation ----
    def _validate(self, a: str, p: dict) -> dict[str, Any]:
        if a == "create_requisition":
            return {"req_id": _id(p, "req_id"), "title": _text(p, "title"),
                    "department": _text(p, "department", 50),
                    "openings": _num(p, "openings", 1, 1000, cast=int),
                    "budget_lpa": _num(p, "budget_lpa", 0, 1000, exclusive=True),
                    "required_skills": _skills(p, "required_skills", True)}
        if a == "approve_requisition":
            return {"req_id": _id(p, "req_id")}
        if a == "register_candidate":
            return {**_key(p), "name": _text(p, "name"), "email": _email(p, "email"),
                    "source": _text(p, "source", 40),
                    "experience_yrs": _num(p, "experience_yrs", 0, 60),
                    "expected_ctc_lpa": _num(p, "expected_ctc_lpa", 0, 1000, exclusive=True),
                    "skills": _skills(p, "skills", False),
                    "applied_on": _date(p, "applied_on") if p.get("applied_on") else date.today()}
        if a in ("manual_shortlist", "reject_candidate", "issue_offer"):
            return _key(p)
        if a == "schedule_interview":
            return {**_key(p), "interview_date": _date(p, "interview_date"), "panel": _text(p, "panel", 100)}
        if a == "mark_hired":
            return {**_key(p), "hired_on": _date(p, "hired_on")}
        if a == "export_csv":
            rep, path = _text(p, "report", 20), _text(p, "path", 60)
            if rep not in ("pipeline", "sources", "departments"):
                raise Reject("INVALID_INPUT", "report must be pipeline|sources|departments")
            if not re.fullmatch(r"[\w-]+\.csv", path):
                raise Reject("INVALID_INPUT", "path must be a plain file name ending in .csv")
            return {"report": rep, "path": path}
        return {}  # view_pipeline, analytics

    # ---- state / stage guards ----
    def _guard(self, a: str, p: dict) -> None:
        s = self.store
        if a == "create_requisition" and p["req_id"] in s.reqs:
            raise Reject("DUPLICATE", "requisition id already exists")
        if "req_id" in p and a != "create_requisition" and p["req_id"] not in s.reqs:
            raise Reject("NOT_FOUND", "requisition not found")
        if a == "approve_requisition" and s.reqs[p["req_id"]].status != "Pending Approval":
            raise Reject("STAGE_VIOLATION", "requisition is not Pending Approval")
        if a == "register_candidate":
            if s.reqs[p["req_id"]].status != "Open":
                raise Reject("REQ_NOT_OPEN", "requisition is not Open")
            if (p["cand_id"], p["req_id"]) in s.cands:
                raise Reject("DUPLICATE", "candidate already applied to this requisition")
            return
        needs = {"manual_shortlist": {"Screened"}, "schedule_interview": {"Shortlisted"},
                 "issue_offer": {"Interview"}, "mark_hired": {"Offer"},
                 "reject_candidate": {"Screened", "Shortlisted", "Interview", "Offer"}}
        if a in needs:
            c = s.cands.get((p["cand_id"], p["req_id"]))
            if c is None:
                raise Reject("NOT_FOUND", "candidate/requisition pair not found")
            if c.stage not in needs[a]:
                raise Reject("STAGE_VIOLATION", f"'{a}' requires stage {sorted(needs[a])}, candidate is {c.stage}")
            if a == "mark_hired" and s.reqs[p["req_id"]].status != "Open":
                raise Reject("REQ_NOT_OPEN", "requisition is not Open")
