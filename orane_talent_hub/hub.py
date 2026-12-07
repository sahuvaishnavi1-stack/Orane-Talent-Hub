"""Hub service: every action goes through the Firewall before touching state."""
from __future__ import annotations
from typing import Any, Callable
from . import analytics
from .firewall import Decision, Firewall
from .models import Candidate, Requisition, Store
from .screening import decide_stage, score_candidate


class FirewallBlock(Exception):
    def __init__(self, decision: Decision) -> None:
        super().__init__(f"[{decision.code}] {decision.detail}")
        self.decision = decision


class Hub:
    def __init__(self, store: Store | None = None, clock: Callable[[], float] | None = None) -> None:
        self.store = store or Store()
        self.firewall = Firewall(self.store, clock) if clock else Firewall(self.store)
        self.role: str | None = None

    def switch_role(self, role: str) -> None:
        from .models import ROLES
        if role not in ROLES:
            raise ValueError(f"unknown role '{role}'")
        self.role = role

    def execute(self, action: str, role: str | None = None, **params: Any) -> Any:
        role = role or self.role
        d = self.firewall.inspect(role or "", action, params)
        if not d.allowed:
            raise FirewallBlock(d)
        return getattr(self, "_" + action)(**d.params)

    # ---- handlers (only reached after firewall approval) ----
    def _create_requisition(self, **p) -> Requisition:
        r = self.store.reqs[p["req_id"]] = Requisition(**p)
        return r

    def _approve_requisition(self, req_id: str) -> Requisition:
        r = self.store.reqs[req_id]
        r.status = "Open"
        return r

    def _register_candidate(self, **p) -> Candidate:
        c = Candidate(**p)
        c.score, matched = score_candidate(self.store.reqs[c.req_id], c)
        c.stage = decide_stage(c.score, matched)
        self.store.cands[(c.cand_id, c.req_id)] = c
        return c

    def _c(self, p) -> Candidate:
        return self.store.cands[(p["cand_id"], p["req_id"])]

    def _manual_shortlist(self, **p) -> Candidate:
        c = self._c(p); c.stage = "Shortlisted"; return c

    def _reject_candidate(self, **p) -> Candidate:
        c = self._c(p); c.stage = "Rejected"; return c

    def _schedule_interview(self, **p) -> Candidate:
        c = self._c(p); c.stage, c.interview_date, c.panel = "Interview", p["interview_date"], p["panel"]; return c

    def _issue_offer(self, **p) -> Candidate:
        c = self._c(p); c.stage = "Offer"; return c

    def _mark_hired(self, **p) -> Candidate:
        c, r = self._c(p), self.store.reqs[p["req_id"]]
        c.stage, c.hired_on = "Hired", p["hired_on"]
        r.filled_openings += 1
        if r.filled_openings == r.openings:
            r.status = "Filled"
        return c

    def _view_pipeline(self) -> list[Candidate]:
        return sorted(self.store.cands.values(), key=lambda c: (c.req_id, -c.score))

    def _analytics(self) -> dict:
        return {"pipeline": analytics.pipeline_counts(self.store),
                "sources": analytics.source_effectiveness(self.store),
                "departments": analytics.department_fill_rates(self.store)}

    def _export_csv(self, report: str, path: str) -> str:
        return analytics.export_csv(self.store, report, path)
