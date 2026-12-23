import json
import os
import re
import time
from pathlib import Path

from common.llm import extract_code, extract_invoke, extract_json
from task3_agent import prompts
from task2_tools.validator import IDENTITY

VERSION_PATTERN = re.compile(r"version (\d+) \((\w+)\):.*best \w+ so far ([0-9.]+) \(v(\d+)\)")


def portable(text):
    return re.sub(r'File "[^"]*[/\\]', 'File "', str(text)).replace(str(Path(__file__).resolve().parents[1]), ".")


class ReactAgent:
    def __init__(self, client, tools, task, workdir, role="solo", allowed=None, max_steps=15, patience=4, ctx_chars=36000, log=print, notes_reader=None):
        self.client = client
        self.tools = tools
        self.task = task
        self.role = role
        self.allowed = allowed or [a for a in prompts.ACTIONS]
        self.max_steps = max_steps
        self.patience = patience
        self.ctx_chars = ctx_chars
        self.emit = log
        self.notes_reader = notes_reader
        self.workdir = Path(workdir)
        self.trace_path = self.workdir / "trace.jsonl"
        self.diagnostics_path = self.workdir / "diagnostics.json"
        self.diagnostics = []
        self.invalid = 0
        self.steps_done = 0
        self.stop_reason = None
        self.best_objective = -1.0
        self.since_best = 0
        self.notes = []

    def parse(self, reply):
        parsed = extract_json(reply)
        if parsed is None:
            parsed = extract_invoke(reply)
        if not isinstance(parsed, dict) or "action" not in parsed:
            return None
        args = parsed.get("args")
        parsed["args"] = args if isinstance(args, dict) else {}
        if "code" not in parsed["args"]:
            fenced = extract_code(reply)
            if fenced:
                parsed["args"]["code"] = fenced
        return parsed

    def record(self, step, stage, parsed, observation):
        entry = {
            "time": time.strftime("%H:%M:%S"),
            "role": self.role,
            "stage": stage,
            "step": step,
            "thought": (parsed.get("thought") or "")[:600],
            "action": parsed["action"],
            "args": {k: (v[:600] if isinstance(v, str) else v) for k, v in parsed["args"].items()},
            "observation": str(observation)[:1500],
            "usage": dict(self.client.usage),
        }
        with open(self.trace_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.emit(f"[{self.role}/{stage} step {step}] {parsed['action']}: {str(observation).splitlines()[0][:160] if str(observation) else ''}")

    def shrink(self, messages):
        total = sum(len(m["content"]) for m in messages)
        if total <= self.ctx_chars:
            return messages
        keep = messages[-6:]
        head = messages[:2]
        middle = [{"role": m["role"], "content": m["content"][:300] + (" ...[truncated]" if len(m["content"]) > 300 else "")} for m in messages[2:-6]]
        shrunk = head + middle + keep
        while sum(len(m["content"]) for m in shrunk) > self.ctx_chars and len(shrunk) > 8:
            del shrunk[2:4]
        return shrunk

    def system_text(self, template, stage):
        return prompts.fill(template, self.task, stage)

    def objective_of(self, observation):
        match = VERSION_PATTERN.search(str(observation))
        if not match:
            return None
        return float(match.group(3)), int(match.group(1)) == int(match.group(4))

    def loop(self, template, stage, first_message, max_steps=None, forced_kind=None):
        steps = max_steps or self.max_steps
        system = self.system_text(template, stage)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": first_message}]
        self.best_objective, self.since_best = -1.0, 0
        every = int(os.environ.get("VALIDATE_EVERY", "3"))
        idle = 0
        for step in range(1, steps + 1):
            notes = self.notes_reader() if self.notes_reader else ""
            window = self.shrink(messages)
            if notes:
                window = window[:1] + [{"role": "system", "content": "Notes so far:\n" + notes}] + window[1:]
            reply = self.client.chat(window)
            parsed = self.parse(reply)
            if parsed is None or parsed["action"] not in self.allowed + ["finish"]:
                self.invalid += 1
                self.diagnostics.append({"role": self.role, "stage": stage, "step": step, "reply": reply[:800], "stop_reason": getattr(self.client, "stop_reason", None)})
                self.diagnostics_path.write_text(json.dumps(self.diagnostics, indent=1, ensure_ascii=False), encoding="utf-8")
                messages.append({"role": "assistant", "content": reply[:400] or "(empty)"})
                messages.append({"role": "user", "content": f"Invalid reply. Answer with one JSON object with action in {self.allowed + ['finish']}."})
                if self.invalid >= 6:
                    self.stop_reason = "too_many_invalid_replies"
                    return
                continue
            self.steps_done += 1
            if parsed["action"] == "finish":
                self.record(step, stage, parsed, "finish")
                self.stop_reason = "finish"
                return
            args = dict(parsed["args"])
            if parsed["action"] in ("validate_rules", "show_rules") and forced_kind:
                args["kind"] = forced_kind
            observation = portable(self.tools.call(parsed["action"], args))
            self.record(step, stage, parsed, observation)
            if parsed["action"] == "validate_rules":
                outcome = self.objective_of(observation)
                if outcome and outcome[1] and outcome[0] > self.best_objective:
                    self.best_objective, self.since_best = outcome[0], 0
                else:
                    self.since_best += 1
                if self.since_best >= self.patience:
                    self.stop_reason = "patience"
                    return
            messages.append({"role": "assistant", "content": json.dumps({"thought": (parsed.get("thought") or "")[:300], "action": parsed["action"], "args": {k: (v[:1500] if isinstance(v, str) else v) for k, v in args.items()}}, ensure_ascii=False)})
            idle = 0 if parsed["action"] == "validate_rules" else idle + 1
            reminder = ""
            if every and idle >= every and "validate_rules" in self.allowed:
                reminder = f"\n\nYou have not tested any code for {idle} steps. Your next action must be validate_rules, with a complete module in args.code."
            messages.append({"role": "user", "content": str(observation)[:3000] + reminder})
        self.stop_reason = "max_steps"


def final_module(artefact_dir):
    root = Path(artefact_dir)
    history = json.loads((root / "history.json").read_text(encoding="utf-8")) if (root / "history.json").exists() else []
    best = {}
    for entry in history:
        track = entry["track"]
        if track not in best or entry["objective"] > best[track]["objective"]:
            best[track] = entry
    for track in ("open", "rules", "closed"):
        if track in best:
            return root / f"{track}_v{best[track]['version']}.py", best
    return None, best


def run_solo(client, tools, task, workdir, stages="one", max_steps=15, patience=4, log=print, ctx_chars=36000):
    notes_path = Path(workdir) / "artefacts" / "notes.md"
    read_notes = lambda: notes_path.read_text(encoding="utf-8") if notes_path.exists() else ""
    agent = ReactAgent(client, tools, task, workdir, "solo", max_steps=max_steps, patience=patience, ctx_chars=ctx_chars, log=log, notes_reader=read_notes)
    intro = "Start by looking at the data."
    reasons = []
    if stages == "two":
        agent.loop(prompts.BASE, "closed", intro, max_steps=max_steps // 2 or 1, forced_kind="closed")
        reasons.append(("closed", agent.stop_reason))
        tools.call("validate_rules", {"code": IDENTITY, "kind": "open"})
        agent.loop(prompts.BASE, "open", "The closed table is saved. Work on open-class words.", max_steps=max_steps - (max_steps // 2 or 1), forced_kind="open")
        reasons.append(("open", agent.stop_reason))
    else:
        agent.loop(prompts.BASE, "rules", intro, forced_kind="rules")
        reasons.append(("rules", agent.stop_reason))
    return agent, reasons


def run_multi(client, tools, task, workdir, rounds=2, explorer_steps=8, coder_steps=10, critic_steps=3, patience=4, log=print, ctx_chars=36000):
    notes_path = Path(workdir) / "artefacts" / "notes.md"
    read_notes = lambda: notes_path.read_text(encoding="utf-8") if notes_path.exists() else ""
    reasons = []
    total_invalid = 0
    last = None
    for index in range(1, rounds + 1):
        explorer = ReactAgent(client, tools, task, workdir, f"explorer{index}", allowed=["concordance", "pairs", "attested", "stem_candidates", "edit_scripts", "run_python", "note"], max_steps=explorer_steps, patience=99, ctx_chars=ctx_chars, log=log, notes_reader=read_notes)
        explorer.loop(prompts.EXPLORER, "rules", "Investigate the data now." if index == 1 else "Investigate what the critic asked for.", max_steps=explorer_steps)
        coder = ReactAgent(client, tools, task, workdir, f"coder{index}", allowed=["validate_rules", "show_rules", "run_python", "attested", "stem_candidates", "pairs", "note"], max_steps=coder_steps, patience=patience, ctx_chars=ctx_chars, log=log, notes_reader=read_notes)
        coder.loop(prompts.CODER, "rules", "Write and improve the lemmatizer using the team notes.", max_steps=coder_steps, forced_kind="rules")
        critic = ReactAgent(client, tools, task, workdir, f"critic{index}", allowed=["show_rules", "run_python", "note"], max_steps=critic_steps, patience=99, ctx_chars=ctx_chars, log=log, notes_reader=read_notes)
        critic.loop(prompts.CRITIC, "rules", "Review the history and the best code.", max_steps=critic_steps)
        reasons += [(explorer.role, explorer.stop_reason), (coder.role, coder.stop_reason), (critic.role, critic.stop_reason)]
        total_invalid += explorer.invalid + coder.invalid + critic.invalid
        last = coder
    return last, reasons, total_invalid
