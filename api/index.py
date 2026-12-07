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
            self._send(200, {"app": "Orane Talent Hub",
                             "usage": "/?role=Recruiter&action=view_pipeline",
                             "roles_and_actions": {r: sorted(a) for r, a in PERMISSIONS.items()}})
        else:
            self._run(role, action, q)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(size) or b"{}")
            self._run(req["role"], req["action"], req.get("params", {}))
        except (KeyError, ValueError):
            self._send(400, {"ok": False, "error": "body needs role, action and optional params"})
