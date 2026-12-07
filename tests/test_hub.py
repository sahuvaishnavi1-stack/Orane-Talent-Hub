import unittest
from datetime import date
from orane_talent_hub.hub import Hub, FirewallBlock
from orane_talent_hub.screening import experience_points, salary_points
from orane_talent_hub.seed import seed


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


def mk_req(h, role="Hiring Manager", rid="R9", openings=1):
    return h.execute("create_requisition", role=role, req_id=rid, title="T", department="D",
                     openings=openings, budget_lpa=10, required_skills="python,sql")


def cand(h, cid="C9", rid="R9", **kw):
    base = dict(cand_id=cid, name="N", email="n@x.com", req_id=rid, source="Portal", experience_yrs=10,
                expected_ctc_lpa=10, skills="python,sql", applied_on="2026-01-01")
    base.update(kw)
    return h.execute("register_candidate", role="Recruiter", **base)


def code(h, *a, **k):
    with h_assert.assertRaises(FirewallBlock) as cm:
        h.execute(*a, **k)
    return cm.exception.decision.code


class T(unittest.TestCase):
    def setUp(self):
        global h_assert
        h_assert = self
        self.clk = Clock()
        self.h = Hub(clock=self.clk)

    def open_req(self, **kw):
        mk_req(self.h, **kw)
        self.h.execute("approve_requisition", role="HR Head", req_id=kw.get("rid", "R9"))

    def test_role_switching(self):
        self.h.switch_role("Recruiter")
        self.assertEqual(self.h.role, "Recruiter")
        self.assertEqual(code(self.h, "create_requisition", req_id="X", title="t", department="d",
                              openings=1, budget_lpa=5, required_skills="a"), "ROLE_DENIED")
        self.h.switch_role("Hiring Manager")
        self.assertEqual(mk_req(self.h, role=None).status, "Pending Approval")
        with self.assertRaises(ValueError):
            self.h.switch_role("Intern")

    def test_rate_limit_per_role(self):
        for _ in range(20):
            self.h.execute("view_pipeline", role="Recruiter")
        self.assertEqual(code(self.h, "view_pipeline", role="Recruiter"), "RATE_LIMITED")
        self.h.execute("view_pipeline", role="HR Head")  # independent budget
        self.clk.t = 60.0
        self.h.execute("view_pipeline", role="Recruiter")  # window slid

    def test_approval_and_open_requirement(self):
        mk_req(self.h)
        self.assertEqual(code(self.h, "register_candidate", role="Recruiter", cand_id="C", name="n", email="a@b",
                              req_id="R9", source="s", experience_yrs=1, expected_ctc_lpa=1, skills=""), "REQ_NOT_OPEN")
        self.h.execute("approve_requisition", role="HR Head", req_id="R9")
        self.assertEqual(self.h.store.reqs["R9"].status, "Open")

    def test_salary_steps(self):
        self.assertEqual(salary_points(10, 10), 25.0)
        self.assertEqual(salary_points(12, 10), 12.5)      # exactly 120%
        self.assertEqual(salary_points(12.01, 10), 0.0)

    def test_experience_baseline(self):
        self.assertEqual(experience_points(10), 35.0)
        self.assertEqual(experience_points(25), 35.0)
        self.assertEqual(experience_points(5), 17.5)
        self.assertEqual(experience_points(-3), 0.0)

    def test_scoring_and_stage(self):
        self.open_req()
        c = cand(self.h)
        self.assertEqual((c.score, c.stage), (100.0, "Shortlisted"))
        low = cand(self.h, cid="C2", skills="java", experience_yrs=10, expected_ctc_lpa=10)
        self.assertEqual(low.score, 60.0)                  # 0 + 35 + 25 but no skill match
        self.assertEqual(low.stage, "Screened")

    def test_validation_and_duplicates(self):
        self.open_req()
        cand(self.h)
        self.assertEqual(code(self.h, "register_candidate", role="Recruiter", cand_id="C9", name="n",
                              email="a@b", req_id="R9", source="s", experience_yrs=1, expected_ctc_lpa=1,
                              skills=""), "DUPLICATE")
        self.assertEqual(code(self.h, "register_candidate", role="Recruiter", cand_id="C8", name="n",
                              email="bad", req_id="R9", source="s", experience_yrs=1, expected_ctc_lpa=1,
                              skills=""), "INVALID_INPUT")
        self.assertEqual(code(self.h, "create_requisition", role="Hiring Manager", req_id="Z", title="t",
                              department="d", openings=0, budget_lpa=5, required_skills="a"), "INVALID_INPUT")

    def test_stage_guards_and_fill(self):
        self.open_req()
        cand(self.h)
        k = dict(role="Recruiter", cand_id="C9", req_id="R9")
        self.assertEqual(code(self.h, "issue_offer", **k), "STAGE_VIOLATION")
        self.assertEqual(code(self.h, "mark_hired", hired_on="2026-02-01", **k), "STAGE_VIOLATION")
        self.h.execute("schedule_interview", interview_date="2026-01-10", panel="A,B", **k)
        self.assertEqual(code(self.h, "mark_hired", hired_on="2026-02-01", **k), "STAGE_VIOLATION")
        self.h.execute("issue_offer", **k)
        self.h.execute("mark_hired", hired_on="2026-02-01", **k)
        r = self.h.store.reqs["R9"]
        self.assertEqual((r.filled_openings, r.status), (1, "Filled"))
        self.assertEqual(code(self.h, "schedule_interview", interview_date="2026-01-10", panel="A", **k),
                         "STAGE_VIOLATION")

    def test_seed_and_analytics(self):
        seed(self.h)
        data = self.h.execute("analytics", role="HR Analytics")
        self.assertEqual(sum(data["pipeline"].values()), 4)
        self.assertTrue(any(d["department"] == "Engineering" for d in data["departments"]))


if __name__ == "__main__":
    unittest.main()
