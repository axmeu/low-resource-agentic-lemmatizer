import argparse
import json
import os
import re

from common.data import ROOT, load_dev_sentences, make_task
from common.llm import CachedClient, make_client
from common.metrics import flatten, summarize
from task1_baseline.analyze_weaknesses import changed_forms_missed, pct
from task1_baseline.nonllm_lib import Lookup, identity
from task1_baseline.run_llm_baseline import CONDITIONS, run_condition

OUT = ROOT / "results" / "task1_dev"
CACHE = ROOT / "results" / "task1"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["openai", "ollama"], required=True)
    parser.add_argument("--model", default=None)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()

    task = make_task("wolof")
    sentences = load_dev_sentences("wolof")
    tokens = flatten(sentences)
    seed_pairs = [tuple(p) for p in task["seed_pairs"]]
    seed_forms = {form for form, _ in seed_pairs}
    base = make_client(args.provider, args.model, reasoning_effort=None, num_ctx=16384, max_completion_tokens=8000)
    if args.provider == "openai" and not args.offline and not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set in the environment")
    name = re.sub(r"[^A-Za-z0-9.]+", "-", base.model).strip("-")
    client = CachedClient(base, CACHE / f"cache_{name}.jsonl", offline=args.offline)

    runs = []
    for label, predict in (("identity", identity), ("lookup_100", Lookup(seed_pairs))):
        runs.append((label, [predict(t[0]) for t in tokens], 0))
    for condition, (kind, _) in CONDITIONS.items():
        size = 80 if kind == "forms" else 20
        predictions, _, stats, _ = run_condition(client, task, sentences, condition, size, 0, False)
        runs.append((f"{name}__{condition}", predictions, stats["failures"]))

    lines = [f"# Dev analysis ({name}), {len(tokens)} tokens", "", "| system | all [95% CI] | lemma!=form | unseen | open | closed | failures |", "|---|---|---|---|---|---|---|"]
    details = []
    for label, predictions, failures in runs:
        s = summarize(predictions, sentences, seed_forms)
        sc = s["score"]
        lines.append(
            f"| {label} | {pct(sc['all']['acc'])} [{pct(s['ci_all'][0])}, {pct(s['ci_all'][1])}] | {pct(sc['changed']['acc'])} | "
            f"{pct(sc['unseen']['acc'])} | {pct(sc['open']['acc'])} | {pct(sc['closed']['acc'])} | {failures} |"
        )
        if "__" not in label:
            continue
        details += ["", f"## {label}", "", f"Error types: {json.dumps(s['error_types'])}", "", "| UPOS | n | acc |", "|---|---|---|"]
        details += [f"| {u} | {v['n']} | {pct(v['acc'])} |" for u, v in s["per_upos"].items()]
        details += ["", "Most frequent errors (form, gold, prediction, UPOS):", ""]
        details += [f"- {f} -> gold {g}, predicted {p} ({u}) x{n}" for (f, g, p, u), n in changed_forms_missed(tokens, predictions)]

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"analysis_{name}.md"
    path.write_text("\n".join(lines + details), encoding="utf-8")
    print("\n".join(lines))
    print(f"Written: {path}")


if __name__ == "__main__":
    main()