import json
import os
import sys
from dataclasses import asdict, is_dataclass
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from orane_talent_hub.firewall import PERMISSIONS
from orane_talent_hub.hub import FirewallBlock, Hub
from orane_talent_hub.seed import seed

HUB = Hub()
seed(HUB)

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Orane Talent Hub</title>
<style>
:root{color-scheme:light dark}
body{font-family:system-ui,sans-serif;max-width:900px;margin:0 auto;padding:20px;line-height:1.4}
h1{margin:0 0 4px} .sub{opacity:.7;margin-bottom:16px}
h3{margin:18px 0 8px}
button{padding:8px 14px;margin:0 6px 6px 0;border:1px solid #888;border-radius:6px;background:transparent;color:inherit;cursor:pointer;font-size:14px}
button:hover{background:#8883}
button.on{background:#2563eb;color:#fff;border-color:#2563eb}
button.run{background:#16a34a;color:#fff;border-color:#16a34a}
label{display:block;margin:6px 0;font-size:14px}
input{width:100%;max-width:420px;padding:7px;border:1px solid #888;border-radius:6px;background:transparent;color:inherit;box-sizing:border-box}
#status{font-weight:600;margin:10px 0}
.ok{color:#16a34a}.bad{color:#dc2626}
pre{background:#8881;padding:12px;border-radius:6px;overflow:auto}
.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{border:1px solid #8886;padding:6px 8px;text-align:left}
</style></head><body>
<h1>Orane Talent Hub</h1>
<div class="sub">Synthetic recruiting prototype. Pick a role, then an action.</div>
<h3>1. Choose a role</h3><div id="roles"></div>
<h3 id="who"></h3><div id="actions"></div>
<div id="form"></div>
<div id="status"></div><div id="out"></div>
<script>
const PERMS = __PERMS__;
const FIELDS = {
  create_requisition:["req_id","title","department","openings","budget_lpa","required_skills"],
  approve_requisition:["req_id"],
  register_candidate:["cand_id","name","email","req_id","source","experience_yrs","expected_ctc_lpa","skills","applied_on"],
  manual_shortlist:["cand_id","req_id"], reject_candidate:["cand_id","req_id"],
  schedule_interview:["cand_id","req_id","interview_date","panel"],
  issue_offer:["cand_id","req_id"], mark_hired:["cand_id","req_id","hired_on"]
};
const COLS = ["req_id","cand_id","name","source","stage","score"];
let role = null;
const $ = id => document.getElementById(id);

function mk(label, key, fn, cls) {
  const b = document.createElement("button");
  b.textContent = label; b.dataset.k = key; b.onclick = fn;
  if (cls) b.className = cls;
  return b;
}
function mark(boxId, key) {
  for (const b of $(boxId).children) b.classList.toggle("on", b.dataset.k === key);
}
Object.keys(PERMS).forEach(r => $("roles").appendChild(mk(r, r, () => pickRole(r))));

function pickRole(r) {
  role = r; mark("roles", r);
  $("who").textContent = "2. Choose an action as " + r;
  $("form").innerHTML = ""; $("status").textContent = ""; $("out").innerHTML = "";
  const box = $("actions"); box.innerHTML = "";
  PERMS[r].filter(a => a !== "export_csv")
    .forEach(a => box.appendChild(mk(a.replace(/_/g, " "), a, () => pickAction(a))));
}
function pickAction(a) {
  mark("actions", a);
  const fields = FIELDS[a] || [];
  const form = $("form"); form.innerHTML = "";
  if (!fields.length) { run(a, {}); return; }
  const inputs = {};
  fields.forEach(f => {
    const l = document.createElement("label"); l.textContent = f.replace(/_/g, " ");
    const i = document.createElement("input");
    i.placeholder = (f.includes("date") || f.endsWith("_on")) ? "YYYY-MM-DD"
                  : (f === "skills" || f === "required_skills") ? "comma,separated" : "";
    inputs[f] = i; l.appendChild(i); form.appendChild(l);
  });
  form.appendChild(mk("Run", "run", () => {
    const p = {}; for (const f in inputs) p[f] = inputs[f].value;
    run(a, p);
  }, "run"));
}
function run(action, params) {
  fetch("/", {method: "POST", headers: {"Content-Type": "application/json"},
              body: JSON.stringify({role, action, params})})
    .then(r => r.json()).then(show)
    .catch(e => show({ok: false, error: String(e)}));
}
function show(d) {
  const st = $("status"), out = $("out"); out.innerHTML = "";
  st.className = d.ok ? "ok" : "bad";
  st.textContent = d.ok ? "Allowed" : "Blocked: " + (d.code || d.error || "") + " " + (d.detail || "");
  if (!d.ok) return;
  const res = d.result;
  if (Array.isArray(res) && res.length && typeof res[0] === "object") {
    const cols = COLS.filter(c => c in res[0]);
    const t = document.createElement("table");
    const hr = t.insertRow();
    cols.forEach(c => { const th = document.createElement("th"); th.textContent = c; hr.appendChild(th); });
    res.forEach(row => { const tr = t.insertRow();
      cols.forEach(c => { tr.insertCell().textContent = row[c]; }); });
    const w = document.createElement("div"); w.className = "wrap"; w.appendChild(t); out.appendChild(w);
  } else {
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(res, null, 2); out.appendChild(pre);
  }
}
</script></body></html>"""


def _plain(o):
    if isinstance(o, list):
        return [_plain(i) for i in o]
    return asdict(o) if is_dataclass(o) else o


class handler(BaseHTTPRequestHandler):
    def _send(self, status, payload):
        body = json.dumps(payload, default=str, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def _html(self):
        perms = {r: sorted(a) for r, a in PERMISSIONS.items()}
        body = PAGE.replace("__PERMS__", json.dumps(perms)).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def _run(self, role, action, params):
        try:
            result = HUB.execute(action, role=role, **params)
            self._send(200, {"ok": True, "role": role, "action": action, "result": _plain(result)})
        except FirewallBlock as e:
            status = 429 if e.decision.code == "RATE_LIMITED" else 403
            self._send(status, {"ok": False, "code": e.decision.code, "detail": e.decision.detail})
        except Exception as e:
            self._send(400, {"ok": False, "error": str(e)})

    def do_GET(self):
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        role, action = q.pop("role", None), q.pop("action", None)
        if not role or not action:
            self._html()
        else:
            self._run(role, action, q)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(size) or b"{}")
            self._run(req["role"], req["action"], req.get("params", {}))
        except (KeyError, ValueError):
            self._send(400, {"ok": False, "error": "body needs role, action and optional params"})
