import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from task3_agent.mock_script import SOLO

REPLIES = list(SOLO)
SEEN = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append({"format": isinstance(body.get("format"), dict), "think": body.get("think"), "num_ctx": body["options"]["num_ctx"], "temperature": body["options"]["temperature"]})
        content = REPLIES.pop(0)
        out = {"message": {"content": content}, "done_reason": "stop", "prompt_eval_count": 500, "eval_count": 60}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        data = json.dumps(SEEN).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
