import argparse

from common.data import ROOT, load_test_sentences, make_task
from common.metrics import paired_bootstrap, sentence_hits, summarize
from task1_baseline.analyze_weaknesses import load_predictions, pct

OUT = ROOT / "results" / "task1"


def build(language, n_boot):
    sentences = load_test_sentences(language)
    n_tokens = sum(len(s["tokens"]) for s in sentences)
    seed_forms = {f for f, _ in make_task(language)["seed_pairs"]}
    records = load_predictions()
    rows, hits = [], {}
    for name, record in records.items():
        if len(record["tokens"]) != n_tokens:
            continue
        hits[name] = sentence_hits(record["tokens"], sentences)
        rows.append((name, record, summarize(record["tokens"], sentences, set(record.get("known_forms", seed_forms)), n_boot)))
    reference = hits.get("identity__nonllm")
    lines = [
        f"# Task 1 summary ({language}), test tokens: {n_tokens}",
        "",
        "| system | all [95% CI] | lemma!=form | unseen | open | closed | diff vs identity [95% CI] | failures | tokens in+out | cost USD |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, record, s in rows:
        sc = s["score"]
        diff = "-"
        if reference is not None and name != "identity__nonllm":
            d = paired_bootstrap(hits[name], reference, n_boot)
            diff = f"{d['diff'] * 100:+.1f} [{d['low'] * 100:+.1f}, {d['high'] * 100:+.1f}]"
        usage = record.get("usage", {})
        lines.append(
            f"| {name} | {pct(sc['all']['acc'])} [{pct(s['ci_all'][0])}, {pct(s['ci_all'][1])}] | {pct(sc['changed']['acc'])} | {pct(sc['unseen']['acc'])} | "
            f"{pct(sc['open']['acc'])} | {pct(sc['closed']['acc'])} | {diff} | {record.get('failures', 0)} | "
            f"{usage.get('input', 0)}+{usage.get('output', 0)} | {record.get('cost_estimate', 0):.3f} |"
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", default="wolof")
    parser.add_argument("--n-boot", type=int, default=1000)
    args = parser.parse_args()
    report = build(args.language, args.n_boot)
    (OUT / "summary.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
