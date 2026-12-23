import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from common.data import load_test_sentences

LEMMAS = {}
for sentence in load_test_sentences("wolof"):
    for form, lemma, _ in sentence["tokens"]:
        LEMMAS.setdefault(form, lemma)

STATE = {"calls": 0}


def answer(messages, drop_every):
    payload = json.loads(messages[-1]["content"])
    STATE["calls"] += 1
    if "forms" in payload:
        items = payload["forms"]
        lemmas = [LEMMAS.get(f, f) for f in items]
        if drop_every and STATE["calls"] % drop_every == 0:
            lemmas = lemmas[:-1]
    else:
        lemmas = [[LEMMAS.get(f, f) for f in row] for row in payload["sentences"]]
    return json.dumps({"lemmas": lemmas})


class Handler(BaseHTTPRequestHandler):
    drop_every = 0

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        content = answer(body["messages"], Handler.drop_every)
        if self.path.endswith("/chat/completions"):
            out = {
                "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "completion_tokens_details": {"reasoning_tokens": 0}},
            }
        else:
            out = {"message": {"content": content}, "done_reason": "stop", "prompt_eval_count": 100, "eval_count": 50}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    Handler.drop_every = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
