import argparse
import json

from common.data import ROOT, make_task
from common.metrics import OPEN_CLASS
from common.tracker import log_experiment
from task2_tools.morphtools import ToolBox

OUT = ROOT / "results" / "task2"


def evaluate(language, seed, raw, ks=(1, 3, 5)):
    task = make_task(language, seed=seed, n_raw=raw)
    box = ToolBox(task, OUT / f"tmp_eval_{language}_{raw}_{seed}")
    rows = [(f, l, u) for (f, l), u in zip(task["dev_pairs"], task["dev_upos"]) if u in OPEN_CLASS and f != l]
    hit = {k: 0 for k in ks}
    covered = 0
    gold_attested = 0
    wrong_attested = []
    for form, lemma, _ in rows:
        ranked = [c for c in box.candidates(form) if c[0] > 0]
        names = [c[1] for c in ranked]
        covered += lemma in {c[1] for c in box.candidates(form)}
        gold_attested += box.raw_counts.get(lemma, 0) > 0
        for k in ks:
            hit[k] += lemma in names[:k]
        wrong = [c for c in box.candidates(form) if c[1] != lemma]
        wrong_attested.append(sum(c[0] > 0 for c in wrong) / len(wrong) if wrong else 0.0)
    n = len(rows) or 1
    return {
        "language": language,
        "seed": seed,
        "raw_sentences": "all" if raw < 0 else raw,
        "raw_vocabulary": len(box.raw_counts),
        "dev_changed_open": len(rows),
        "reachable_by_candidates": covered / n,
        "gold_lemma_attested": gold_attested / n,
        **{f"recall_at_{k}": hit[k] / n for k in ks},
        "wrong_candidates_attested_rate": sum(wrong_attested) / n,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--raw", nargs="+", default=["0", "all"])
    args = parser.parse_args()
    results = []
    for raw in args.raw:
        for seed in args.seeds:
            r = evaluate(args.language, seed, -1 if raw == "all" else int(raw))
            results.append(r)
            print(
                f"raw={r['raw_sentences']:>4} seed={seed} vocab={r['raw_vocabulary']:>6} n={r['dev_changed_open']:>3} "
                f"reachable={r['reachable_by_candidates']:.2f} gold attested={r['gold_lemma_attested']:.2f} "
                f"recall@1={r['recall_at_1']:.2f} @3={r['recall_at_3']:.2f} @5={r['recall_at_5']:.2f} wrong-attested={r['wrong_candidates_attested_rate']:.2f}"
            )
            log_experiment({"task": "task2", "name": f"tool_utility_raw{raw}_s{seed}", "label": "tools_without_llm", "split": "dev", "metrics": r})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tool_utility.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
