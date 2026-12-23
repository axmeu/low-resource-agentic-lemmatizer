import argparse
import json
import os
import re
import time

from common.data import ROOT, load_test_sentences, make_task
from common.llm import CachedClient, extract_json, make_client
from common.metrics import flatten, print_table, score, summarize
from common.tracker import log_experiment

OUT = ROOT / "results" / "task1"
CONDITIONS = {"forms0": ("forms", False), "forms100": ("forms", True), "sent100": ("sentences", True)}

FORMS_SCHEMA = {
    "type": "object",
    "properties": {"lemmas": {"type": "array", "items": {"type": "string"}}},
    "required": ["lemmas"],
    "additionalProperties": False,
}
SENTENCES_SCHEMA = {
    "type": "object",
    "properties": {"lemmas": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}},
    "required": ["lemmas"],
    "additionalProperties": False,
}

SYSTEM = (
    "You are an expert linguist annotating {language} ({description}). "
    "Give the lemma of each word, following the lemma conventions of Universal Dependencies treebanks. "
    "All words are lowercase. Reply with one JSON object and nothing else."
)
FORMS_TASK = 'The user message is {"forms": [...]}. Reply {"lemmas": [...]} with exactly one lemma per form, in the same order.'
SENTENCES_TASK = (
    'The user message is {"sentences": [[token, ...], ...]}. Tokens are already segmented; use the sentence as context. '
    'Reply {"lemmas": [[...], ...]} with the same structure: one lemma per token, same order.'
)


def system_prompt(task, kind, with_examples):
    text = SYSTEM.format(language=task["language"], description=task["description"]) + " " + (FORMS_TASK if kind == "forms" else SENTENCES_TASK)
    if with_examples:
        examples = "\n".join(f"{f} -> {l}" for f, l in task["seed_pairs"])
        text += "\n\nAnnotated examples (form -> lemma) that show the lemma convention:\n" + examples
    return text


def valid(lemmas, items, kind):
    if not isinstance(lemmas, list) or len(lemmas) != len(items):
        return False
    if kind == "forms":
        return all(isinstance(x, str) for x in lemmas)
    return all(isinstance(row, list) and len(row) == len(item) and all(isinstance(x, str) for x in row) for row, item in zip(lemmas, items))


def clean(lemmas, kind):
    if kind == "forms":
        return [x.strip().lower() for x in lemmas]
    return [[x.strip().lower() for x in row] for row in lemmas]


def solve(client, system, items, kind, stats):
    schema = FORMS_SCHEMA if kind == "forms" else SENTENCES_SCHEMA
    payload = {"forms": items} if kind == "forms" else {"sentences": items}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]
    parsed = extract_json(client.chat(messages, schema=schema))
    lemmas = parsed.get("lemmas") if isinstance(parsed, dict) else None
    if valid(lemmas, items, kind):
        return clean(lemmas, kind)
    stats["invalid_batches"] += 1
    if len(items) > 1:
        middle = len(items) // 2
        return solve(client, system, items[:middle], kind, stats) + solve(client, system, items[middle:], kind, stats)
    stats["failures"] += 1
    return list(items)


def batches(items, size):
    return [items[i : i + size] for i in range(0, len(items), size)]


def run_condition(client, task, sentences, condition, batch_size, limit_batches, dry_run):
    kind, with_examples = CONDITIONS[condition]
    system = system_prompt(task, kind, with_examples)
    tokens = flatten(sentences)
    stats = {"invalid_batches": 0, "failures": 0}
    if kind == "forms":
        units = list(dict.fromkeys(t[0] for t in tokens))
    else:
        units = [[t[0] for t in s["tokens"]] for s in sentences]
    groups = batches(units, batch_size)
    if dry_run:
        first = json.dumps({"forms": groups[0]} if kind == "forms" else {"sentences": groups[0]}, ensure_ascii=False)
        chars = len(system) + len(first)
        print(f"[{condition}] {len(groups)} batches of up to {batch_size}; first prompt ~{chars // 3} input tokens")
        print(f"--- system prompt (head) ---\n{system[:700]}\n--- first user message (head) ---\n{first[:300]}")
        return None
    if limit_batches:
        groups = groups[:limit_batches]
    solved = []
    for index, group in enumerate(groups, 1):
        solved += solve(client, system, group, kind, stats)
        print(f"[{condition}] batch {index}/{len(groups)} done (invalid so far {stats['invalid_batches']}, failures {stats['failures']})", flush=True)
    if kind == "forms":
        mapping = dict(zip(units[: len(solved)], solved))
        covered = [t for t in tokens if t[0] in mapping]
        predictions = [mapping[t[0]] for t in covered]
    else:
        covered = [t for s in sentences[: len(solved)] for t in s["tokens"]]
        predictions = [lemma for row in solved for lemma in row]
    return predictions, covered, stats, len(groups) == len(batches(units, batch_size))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--provider", choices=["openai", "ollama"], required=True)
    parser.add_argument("--model", default=None)
    parser.add_argument("--conditions", nargs="+", default=["forms0", "forms100", "sent100"], choices=list(CONDITIONS))
    parser.add_argument("--pairs", type=int, default=100)
    parser.add_argument("--sentences", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--forms-batch", type=int, default=80)
    parser.add_argument("--sentence-batch", type=int, default=20)
    parser.add_argument("--limit-batches", type=int, default=0)
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--num-ctx", type=int, default=16384)
    parser.add_argument("--extra-body", default=None)
    parser.add_argument("--max-completion-tokens", type=int, default=8000)
    parser.add_argument("--think", action="store_true")
    parser.add_argument("--tag", default="")
    parser.add_argument("--price-in", type=float, default=0.0)
    parser.add_argument("--price-out", type=float, default=0.0)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()

    task = make_task(args.language, n_sentences=args.sentences, n_pairs=args.pairs, seed=args.seed)
    sentences = load_test_sentences(args.language)
    seed_forms = {f for f, _ in task["seed_pairs"]}
    options = {"reasoning_effort": args.reasoning_effort, "num_ctx": args.num_ctx, "max_completion_tokens": args.max_completion_tokens}
    if args.extra_body:
        options["extra_body"] = json.loads(args.extra_body)
    if args.think:
        options["think"] = True
    base = make_client(args.provider, args.model, **options)
    system_name = re.sub(r"[^A-Za-z0-9.]+", "-", base.model).strip("-")
    if args.tag:
        system_name = f"{system_name}-{args.tag}"
    if args.provider == "openai" and not (args.dry_run or args.offline):
        if not os.environ.get("OPENAI_API_KEY"):
            raise SystemExit("OPENAI_API_KEY is not set in the environment")
        if not args.yes:
            raise SystemExit("This calls a paid API. Run with --dry-run first, then add --yes.")
    client = CachedClient(base, OUT / f"cache_{system_name}.jsonl", offline=args.offline)
    rows = []
    for condition in args.conditions:
        kind = CONDITIONS[condition][0]
        size = args.forms_batch if kind == "forms" else args.sentence_batch
        client.reset_session()
        started = time.time()
        result = run_condition(client, task, sentences, condition, size, args.limit_batches, args.dry_run)
        if result is None:
            continue
        predictions, covered, stats, complete = result
        name = f"{system_name}__{condition}"
        if not complete:
            partial = score(predictions, covered, seed_forms)
            print(f"partial run, not saved. {name}: all {partial['all']['acc'] * 100:.1f}% on {partial['all']['n']} covered tokens, usage {client.session}")
            continue
        summary = summarize(predictions, sentences, seed_forms, args.n_boot)
        cost = client.session["input"] / 1e6 * args.price_in + client.session["output"] / 1e6 * args.price_out
        record = {
            "system": system_name,
            "condition": condition,
            "model": base.model,
            "provider": args.provider,
            "tokens": predictions,
            "known_forms": sorted(seed_forms),
            "failures": stats["failures"],
            "invalid_batches": stats["invalid_batches"],
            "usage": dict(client.session),
            "cost_estimate": cost,
            "seconds": round(time.time() - started, 1),
            "params": base.params(),
        }
        folder = OUT / "predictions"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}__{args.provider}.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        log_experiment(
            {
                "task": "task1",
                "name": name,
                "label": "baseline",
                "model": base.model,
                "condition": condition,
                "split": "test",
                "metrics": summary["score"],
                "ci_all": summary["ci_all"],
                "conflation_f1": summary["conflation"]["f1"],
                "usage": dict(client.session),
                "failures": stats["failures"],
                "cost_estimate": cost,
            }
        )
        rows.append((name, summary))
        print(f"{name}: usage {client.session}, estimated cost {cost:.3f}, failures {stats['failures']}, invalid batches {stats['invalid_batches']}")
    if rows:
        print_table(rows)
    print(f"cache total for {system_name}: {client.cache.cumulative()}")


if __name__ == "__main__":
    main()
