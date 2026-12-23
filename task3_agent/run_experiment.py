import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from common.cache import ResponseCache
from common.data import ROOT, load_dev_sentences, load_test_sentences, make_task
from common.llm import CachedClient, ScriptedClient, make_client
from common.metrics import flatten, print_table, summarize
from common.rules_exec import run_rules
from common.tracker import log_experiment
from task2_tools.morphtools import ToolBox
from task2_tools.tool_client import HttpClient, LocalClient, McpStdioClient
from task3_agent import prompts
from task3_agent.agent import final_module, run_multi, run_solo

OUT = ROOT / "results" / "task3"


def build_tools(transport, task, workdir, args):
    if transport == "local":
        box = ToolBox(task, workdir, feedback=args.feedback)
        return LocalClient(box), None
    if transport == "http":
        return HttpClient(args.tool_url), None
    client = McpStdioClient.for_language(args.language, workdir, "all" if args.raw == "all" else args.raw)
    return client, client


def mock_client(mode, language):
    from task3_agent.mock_script import REPLIES
    return ScriptedClient(REPLIES[mode])


def evaluate_final(language, workdir, label, client, reasons, extra, seed_lexicon, known_forms, n_boot, split):
    path, best = final_module(Path(workdir) / "artefacts")
    sentences = load_dev_sentences(language) if split == "dev" else load_test_sentences(language)
    tokens = flatten(sentences)
    if path is None:
        raise SystemExit("no rule version was saved: the agent produced no valid code")
    resources = json.loads((Path(workdir) / "artefacts" / "resources.json").read_text(encoding="utf-8"))
    mapping = run_rules(path, [t[0] for t in tokens], resources=resources)
    variants = {
        "agent": [mapping[t[0]] for t in tokens],
        "agent+lexicon": [seed_lexicon.get(t[0], mapping[t[0]]) for t in tokens],
    }
    rows = []
    folder = OUT / ("predictions" if split == "test" else "predictions_dev")
    folder.mkdir(parents=True, exist_ok=True)
    for suffix, predictions in variants.items():
        summary = summarize(predictions, sentences, known_forms, n_boot)
        name = f"{label}{'' if suffix == 'agent' else '+lex'}"
        record = {"system": name, "condition": "agentic", "model": getattr(client, "model", "?"), "tokens": predictions, "known_forms": sorted(known_forms), "failures": extra["invalid"], "usage": dict(client.usage), "stop_reasons": reasons, "module": str(path)}
        (folder / f"{name}__agentic.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        log_experiment({"task": "task3", "name": name, "label": extra["mode"], "model": getattr(client, "model", "?"), "split": split, "metrics": summary["score"], "ci_all": summary["ci_all"], "conflation_f1": summary["conflation"]["f1"], "usage": dict(client.usage), "steps": extra["steps"], "stop_reasons": reasons})
        rows.append((name, summary))
    return rows, best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--provider", choices=["ollama", "openai", "mock"], default="ollama")
    parser.add_argument("--model", default=None)
    parser.add_argument("--mode", choices=["react", "react2", "multi"], default="react")
    parser.add_argument("--transport", choices=["local", "http", "mcp"], default="local")
    parser.add_argument("--tool-url", default="http://127.0.0.1:8765")
    parser.add_argument("--steps", type=int, default=15)
    parser.add_argument("--patience", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--raw", default="all")
    parser.add_argument("--pairs", type=int, default=100)
    parser.add_argument("--sentences", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--holdout", type=int, default=30)
    parser.add_argument("--feedback", choices=["score", "errors"], default="errors")
    parser.add_argument("--num-ctx", type=int, default=16384)
    parser.add_argument("--extra-body", default=None)
    parser.add_argument("--max-completion-tokens", type=int, default=8000)
    parser.add_argument("--think", action="store_true")
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--label", default=None)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    raw = -1 if args.raw == "all" else int(args.raw)
    task = make_task(args.language, n_sentences=args.sentences, n_pairs=args.pairs, seed=args.seed, n_raw=raw, holdout=args.holdout)
    label = args.label or f"{args.mode}_{re.sub(r'[^A-Za-z0-9.]+', '-', args.model or args.provider)}_raw{args.raw}_{args.feedback}_s{args.seed}_h{args.holdout}"
    workdir = OUT / label
    if workdir.exists():
        import shutil
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    tools, closer = build_tools(args.transport, task, workdir, args)

    if args.provider == "mock":
        client = mock_client(args.mode, args.language)
    else:
        options = {"num_ctx": args.num_ctx, "reasoning_effort": args.reasoning_effort, "max_completion_tokens": args.max_completion_tokens}
        if args.extra_body:
            options["extra_body"] = json.loads(args.extra_body)
        if args.think:
            options["think"] = True
        base = make_client(args.provider, args.model, **options)
        client = base if args.no_cache else CachedClient(base, OUT / f"cache_{re.sub(r'[^A-Za-z0-9.]+', '-', base.model)}.jsonl", offline=os.environ.get("REPLAY") == "1")
    client.response_schema = prompts.ACTION_SCHEMA
    ctx_chars = int(args.num_ctx * 2.2)

    logfile = open(workdir / "run.log", "a", encoding="utf-8")

    def log(message):
        print(message, flush=True)
        logfile.write(message + "\n")
        logfile.flush()

    started = time.time()
    if args.mode == "multi":
        last, reasons, invalid = run_multi(client, tools, task, workdir, rounds=args.rounds, patience=args.patience, log=log, ctx_chars=ctx_chars)
        steps = sum(1 for _ in open(workdir / "trace.jsonl", encoding="utf-8")) if (workdir / "trace.jsonl").exists() else 0
    else:
        agent, reasons = run_solo(client, tools, task, workdir, "two" if args.mode == "react2" else "one", args.steps, args.patience, log, ctx_chars)
        invalid, steps = agent.invalid, agent.steps_done
    if closer:
        closer.close()

    seed_lexicon = {}
    for form, lemma in task["seed_pairs"] + task["val_pairs"]:
        seed_lexicon.setdefault(form, lemma)
    rows, best = evaluate_final(args.language, workdir, label, client, reasons, {"invalid": invalid, "mode": args.mode, "steps": steps}, seed_lexicon, set(seed_lexicon), args.n_boot, args.split)
    usage = dict(client.usage)
    usage["seconds"] = round(time.time() - started, 1)
    (workdir / "usage.json").write_text(json.dumps({"usage": usage, "stop_reasons": reasons, "invalid_replies": invalid, "steps": steps, "best": best}, indent=2), encoding="utf-8")
    print_table(rows)
    log(f"usage {usage} | stop reasons {reasons} | invalid replies {invalid}")


if __name__ == "__main__":
    main()
