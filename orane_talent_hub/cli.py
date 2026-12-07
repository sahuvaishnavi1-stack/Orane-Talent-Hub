"""Interactive terminal UI with startup role switcher."""
from __future__ import annotations
from .firewall import PERMISSIONS
from .hub import FirewallBlock, Hub
from .models import ROLES
from .seed import seed

PROMPTS: dict[str, list[str]] = {
    "create_requisition": ["req_id", "title", "department", "openings", "budget_lpa", "required_skills (comma)"],
    "approve_requisition": ["req_id"],
    "register_candidate": ["cand_id", "name", "email", "req_id", "source", "experience_yrs",
                           "expected_ctc_lpa", "skills (comma)", "applied_on (YYYY-MM-DD, blank=today)"],
    "manual_shortlist": ["cand_id", "req_id"], "reject_candidate": ["cand_id", "req_id"],
    "schedule_interview": ["cand_id", "req_id", "interview_date (YYYY-MM-DD)", "panel"],
    "issue_offer": ["cand_id", "req_id"], "mark_hired": ["cand_id", "req_id", "hired_on (YYYY-MM-DD)"],
    "export_csv": ["report (pipeline|sources|departments)", "path (name.csv)"],
    "view_pipeline": [], "analytics": [],
}


def _key(prompt: str) -> str:
    return prompt.split(" ")[0]


def choose_role() -> str:
    while True:
        for i, r in enumerate(ROLES, 1):
            print(f"  {i}. {r}")
        pick = input("Select role number: ").strip()
        if pick.isdigit() and 1 <= int(pick) <= len(ROLES):
            return ROLES[int(pick) - 1]
        print("Invalid choice.")


def show(result) -> None:
    if isinstance(result, list):
        for c in result:
            print(f"  {c.req_id}/{c.cand_id} {c.name:<14} {c.stage:<12} score={c.score}")
    elif isinstance(result, dict):
        for k, v in result.items():
            print(f"  {k}: {v}")
    else:
        print("  OK:", result)


def main() -> None:
    hub = Hub()
    seed(hub)
    print("== Orane Talent Hub (synthetic prototype) ==")
    hub.switch_role(choose_role())
    while True:
        acts = sorted(PERMISSIONS[hub.role])
        print(f"\nRole: {hub.role} | actions left this minute: {hub.firewall.remaining(hub.role)}")
        for i, a in enumerate(acts, 1):
            print(f"  {i}. {a}")
        print("  s. switch role   l. audit log   q. quit")
        pick = input("> ").strip().lower()
        if pick == "q":
            return
        if pick == "s":
            hub.switch_role(choose_role())
        elif pick == "l":
            for d in hub.firewall.log[-15:]:
                print(f"  {d.role:<16}{d.action:<20}{'ALLOW' if d.allowed else 'BLOCK'} {d.code} {d.detail}")
        elif pick.isdigit() and 1 <= int(pick) <= len(acts):
            action = acts[int(pick) - 1]
            params = {_key(p): input(f"  {p}: ") for p in PROMPTS[action]}
            try:
                show(hub.execute(action, **params))
            except FirewallBlock as e:
                print("  BLOCKED", e)
        else:
            print("Invalid choice.")
