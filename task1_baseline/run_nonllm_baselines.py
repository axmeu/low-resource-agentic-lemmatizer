import argparse
import json
import random

from common.data import ROOT, load_test_sentences, make_task, pool_types
from common.metrics import flatten, print_table, summarize
from task1_baseline.nonllm_lib import LexiconThenRules, Lookup, SuffixRules, identity

OUT = ROOT / "results" / "task1"


def save(name, predictions, known):
    folder = OUT / "predictions"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"system": name, "condition": "nonllm", "model": "none", "tokens": predictions, "failures": 0, "usage": {}, "known_forms": sorted(known)}
    (folder / f"{name}__nonllm.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--pairs", type=int, default=100)
    parser.add_argument("--sentences", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--tag", default="")
    args = parser.parse_args()

    task = make_task(args.language, n_sentences=args.sentences, n_pairs=args.pairs, seed=args.seed)
    sentences = load_test_sentences(args.language)
    tokens = flatten(sentences)
    seed_pairs = [tuple(p) for p in task["seed_pairs"]]
    seed_forms = {form for form, _ in seed_pairs}
    n = len(seed_pairs)
    systems = [
        ("identity", identity, seed_forms),
        (f"lookup_{n}", Lookup(seed_pairs), seed_forms),
        (f"suffix_{n}", SuffixRules(seed_pairs), seed_forms),
        (f"lookup_rules_{n}", LexiconThenRules(seed_pairs), seed_forms),
    ]
    train_types = pool_types(args.language)
    for size in (1000, 3000, len(train_types)):
        if args.tag or size <= n or size > len(train_types):
            continue
        sample = random.Random(0).sample(train_types, size)
        label = "all" if size == len(train_types) else str(size)
        systems.append((f"supervised_lookup_rules_{label}_types", LexiconThenRules(sample), {f for f, _ in sample}))
    rows, summaries = [], {}
    suffix = f"_{args.tag}" if args.tag else ""
    for name, predict, known in systems:
        name = name + suffix
        predictions = [predict(t[0]) for t in tokens]
        summary = summarize(predictions, sentences, known, args.n_boot)
        save(name, predictions, known)
        summaries[name] = summary
        rows.append((name, summary))
    print_table(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "nonllm_summary.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    print(f"\nwritten to {OUT}")


if __name__ == "__main__":
    main()
