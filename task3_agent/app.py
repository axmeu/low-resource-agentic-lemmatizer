import argparse
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common.data import ROOT

OUT = ROOT / "results" / "task3"
RUNS = {}

PAGE = """<!doctype html><meta charset=utf-8><title>Lemmatization agent</title>
<style>body{font:14px system-ui;max-width:980px;margin:24px auto;padding:0 12px}label{display:inline-block;margin:4px 12px 4px 0}
pre{background:#f4f4f4;padding:8px;overflow:auto;max-height:420px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:3px 8px}</style>
<h2>Agentic lemmatization (Task 3)</h2>
<form id=f>
<label>language <input name=language value=wolof size=8></label>
<label>provider <select name=provider><option>ollama</option><option>openai</option><option>mock</option></select></label>
<label>model <input name=model value="qwen3:8b" size=12></label>
<label>mode <select name=mode><option>react</option><option>react2</option><option>multi</option></select></label>
<label>steps <input name=steps value=15 size=3></label>
<label>raw <input name=raw value=all size=5></label>
<label>feedback <select name=feedback><option>errors</option><option>score</option></select></label>
<label>seed <input name=seed value=0 size=3></label>
<button>start</button></form>
<h3 id=title></h3><div id=metrics></div><h3>Trace</h3><pre id=trace></pre>
<script>
let name=null;
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.target));
const r=await fetch('/start',{method:'POST',body:JSON.stringify(d)});name=(await r.json()).name;poll();};
async function poll(){if(!name)return;const r=await fetch('/status?name='+name);const s=await r.json();
document.getElementById('title').textContent=name+(s.running?' (running)':' (finished)');
document.getElementById('trace').textContent=s.trace;
let h='';if(s.metrics){h='<table><tr><th>system</th><th>all</th><th>changed</th><th>open</th><th>closed</th></tr>';
for(const m of s.metrics){h+=`<tr><td>${m.name}</td><td>${m.all}</td><td>${m.changed}</td><td>${m.open}</td><td>${m.closed}</td></tr>`}h+='</table>'}
document.getElementById('metrics').innerHTML=h;if(s.running)setTimeout(poll,2000);}
</script>"""


def tail_trace(name):
    path = OUT / name / "trace.jsonl"
    if not path.exists():
        log = OUT / name / "run.log"
        return log.read_text(encoding="utf-8")[-4000:] if log.exists() else "starting..."
    lines = path.read_text(encoding="utf-8").splitlines()[-25:]
    rows = []
    for line in lines:
        e = json.loads(line)
        rows.append(f"[{e['time']}] {e['role']}/{e['stage']} #{e['step']} {e['action']}\n  thought: {e['thought'][:200]}\n  -> {e['observation'][:300]}")
    return "\n".join(rows)


def metrics_for(name):
    path = ROOT / "results" / "experiments.jsonl"
    if not path.exists():
        return None
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("task") == "task3" and r["name"].startswith(name):
            m = r["metrics"]
            rows.append({"name": r["name"], **{k: f"{m[k]['acc'] * 100:.1f}%" for k in ("all", "changed", "open", "closed")}})
    return rows or None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, kind="application/json"):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.send(200, PAGE, "text/html")
        elif self.path.startswith("/status"):
            name = self.path.split("name=")[-1]
            proc = RUNS.get(name)
            running = proc is not None and proc.poll() is None
            self.send(200, json.dumps({"running": running, "trace": tail_trace(name), "metrics": metrics_for(name)}))
        else:
            self.send(404, "{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        name = f"web_{body['mode']}_{body['provider']}_{len(RUNS) + 1}"
        command = [
            sys.executable, "-m", "task3_agent.run_experiment", "--language", body["language"], "--provider", body["provider"],
            "--mode", body["mode"], "--steps", str(int(body["steps"])), "--raw", body["raw"], "--feedback", body["feedback"],
            "--seed", str(int(body["seed"])), "--label", name,
        ]
        if body.get("model") and body["provider"] != "mock":
            command += ["--model", body["model"]]
        RUNS[name] = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.send(200, json.dumps({"name": name}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    print(f"web interface on http://127.0.0.1:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
