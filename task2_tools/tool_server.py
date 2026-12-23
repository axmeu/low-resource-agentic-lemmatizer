import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common.data import make_task
from task2_tools.morphtools import TOOL_SPECS, ToolBox, mcp_schema


def make_handler(toolbox):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, payload):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/tools":
                self.reply(200, {"tools": [{"name": n, "description": TOOL_SPECS[n]["description"], "input_schema": mcp_schema(n)} for n in TOOL_SPECS]})
            elif self.path == "/health":
                self.reply(200, {"ok": True, "calls": dict(toolbox.calls)})
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/call":
                self.reply(404, {"error": "not found"})
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                result = toolbox.call(body["tool"], body.get("args", {}))
            except (KeyError, ValueError) as error:
                self.reply(400, {"error": str(error)})
                return
            self.reply(200, {"result": result})

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--raw", default="all")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workdir", default="results/tool_server")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    raw = -1 if args.raw == "all" else int(args.raw)
    task = make_task(args.language, seed=args.seed, n_raw=raw, holdout=30)
    toolbox = ToolBox(task, args.workdir)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(toolbox))
    print(f"tool server on http://127.0.0.1:{args.port} ({len(TOOL_SPECS)} tools)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
