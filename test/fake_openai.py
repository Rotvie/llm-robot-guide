"""Test double. Fake OpenAI chat endpoint: maps the last prompt line to a canned action, like the real model would."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
RULES = [("lamp in", {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "lamp"}}, "schedule": 3}),
         ("lamp", {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "lamp"}}, "schedule": 0}),
         ("chair", {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "chair"}}, "schedule": 0}),
         ("forward", {"action": "move", "params": {"distance": 1, "is_forward": True}, "schedule": 0}),
         ("rotate", {"action": "rotate", "params": {"angle": 90, "is_clockwise": False}, "schedule": 0}),
         ("where", {"action": "status", "params": {"is_battery": False, "is_pose": True, "is_time": False, "is_ongoing": False}}),
         ("doing", {"action": "status", "params": {"is_battery": False, "is_pose": False, "is_time": False, "is_ongoing": True}}),
         ("stop", {"action": "interrupt", "params": {"is_interrupt": True}, "schedule": 0})]
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        cmd = body["messages"][-1]["content"].rsplit("prompt: ", 1)[-1].lower()
        action = next((a for k, a in RULES if k in cmd), {"action": "none"})
        out = {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
               "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(action)}}]}
        data = json.dumps(out).encode(); self.send_response(200)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", 8999), H).serve_forever()
