import argparse
import json
import sys

from common.data import make_task
from task2_tools.morphtools import TOOL_SPECS, ToolBox, mcp_schema

PROTOCOL = "2024-11-05"


def handle(toolbox, message):
    method, ident = message.get("method"), message.get("id")
    if method == "initialize":
        return {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": "spelll-morphology-tools", "version": "1.0"}}
    if method == "tools/list":
        return {"tools": [{"name": n, "description": TOOL_SPECS[n]["description"], "inputSchema": mcp_schema(n)} for n in TOOL_SPECS]}
    if method == "tools/call":
        params = message.get("params", {})
        text = toolbox.call(params.get("name"), params.get("arguments", {}))
        return {"content": [{"type": "text", "text": str(text)}], "isError": False}
    if method == "ping":
        return {}
    if ident is None:
        return None
    raise KeyError(method)


def serve(toolbox, source=sys.stdin, sink=sys.stdout):
    for line in source:
        line = line.strip()
        if not line:
            continue
        message = json.loads(line)
        try:
            result = handle(toolbox, message)
        except KeyError as error:
            response = {"jsonrpc": "2.0", "id": message.get("id"), "error": {"code": -32601, "message": f"method not found: {error}"}}
        else:
            if result is None:
                continue
            response = {"jsonrpc": "2.0", "id": message.get("id"), "result": result}
        sink.write(json.dumps(response, ensure_ascii=False) + "\n")
        sink.flush()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--raw", default="all")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workdir", default="results/mcp_server")
    args = parser.parse_args()
    task = make_task(args.language, seed=args.seed, n_raw=-1 if args.raw == "all" else int(args.raw), holdout=30)
    serve(ToolBox(task, args.workdir))


if __name__ == "__main__":
    main()
