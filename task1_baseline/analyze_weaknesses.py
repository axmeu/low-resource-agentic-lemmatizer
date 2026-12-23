import argparse
import json
from collections import Counter

from common.data import ROOT, load_dev_sentences, load_test_sentences, make_task
from common.metrics import conflation, consistency, error_types, flatten, paired_bootstrap, per_upos, score, sentence_hits, summarize

OUT = ROOT / "results" / "task1"


def load_predictions():
    out = {}
    for path in sorted(list((OUT / "predictions").glob("*.json")) + list((ROOT / "results" / "task3" / "predictions").glob("*.json"))):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["system"].startswith("test_mock"):
            continue
        out[f"{record['system']}__{record['condition']}"] = record
    return out


def pct(x):
    return f"{x * 100:.1f}%"


def changed_forms_missed(tokens, predictions, limit=15):
    counter = Counter()
    for item, guess in zip(tokens, predictions):
        if guess != item[1]:
            counter[(item[0], item[1], guess, item[2])] += 1
    return counter.most_common(limit)


def closed_tabulation(tokens):
    changed = Counter((t[0], t[1]) for t in tokens if t[2] in {"ADP", "AUX", "CCONJ", "DET", "NUM", "PART", "PRON", "SCONJ"} and t[0] != t[1])
    total = sum(changed.values())
    ranked = [n for _, n in changed.most_common()]
    cumulative = lambda k: sum(ranked[:k]) / total if total else 0.0
    return {"changed_tokens": total, "distinct_pairs": len(ranked), "top20": cumulative(20), "top50": cumulative(50)}


def open_rule_coverage(tokens):
    changed = [t for t in tokens if t[2] in {"ADJ", "ADV", "INTJ", "NOUN", "PROPN", "VERB"} and t[0] != t[1]]
    suffixes = Counter()
    for form, lemma, _ in changed:
        i = 0
        while i < min(len(form), len(lemma)) and form[i] == lemma[i]:
            i += 1
        suffixes[(form[i:], lemma[i:])] += 1
    total = sum(suffixes.values())
    ranked = [n for _, n in suffixes.most_common()]
    return {"changed_tokens": total, "distinct_edit_scripts": len(ranked), "top5": sum(ranked[:5]) / total if total else 0.0, "top20": sum(ranked[:20]) / total if total else 0.0}


def build_report(language, n_boot):
    sentences = load_test_sentences(language)
    tokens = flatten(sentences)
    task = make_task(language)
    seed_forms = {f for f, _ in task["seed_pairs"]}
    records = load_predictions()
    summaries, hits = {}, {}
    for name, record in records.items():
        predictions = record["tokens"]
        if len(predictions) != len(tokens):
            continue
        summaries[name] = summarize(predictions, sentences, set(record.get("known_forms", seed_forms)), n_boot)
        hits[name] = sentence_hits(predictions, sentences)
    lines = [f"# Task 1 weakness analysis ({language})", "", f"Test tokens: {len(tokens)} in {len(sentences)} sentences (hidden, never shown to any model).", ""]
    lines += ["## 1. Results", "", "| system | all (95% CI) | lemma!=form | unseen | open | closed | conflation F1 | format failures | cost/usage |", "|---|---|---|---|---|---|---|---|---|"]
    for name, s in summaries.items():
        sc, record = s["score"], records[name]
        usage = record.get("usage", {})
        cost = record.get("cost_estimate", 0)
        lines.append(
            f"| {name} | {pct(sc['all']['acc'])} [{pct(s['ci_all'][0])}, {pct(s['ci_all'][1])}] | {pct(sc['changed']['acc'])} | {pct(sc['unseen']['acc'])} | "
            f"{pct(sc['open']['acc'])} | {pct(sc['closed']['acc'])} | {s['conflation']['f1']:.3f} | {record.get('failures', 0)} | "
            f"{usage.get('input', 0)}+{usage.get('output', 0)} tok, ${cost:.2f} |"
        )
    lines.append("")
    reference = "identity__nonllm" if "identity__nonllm" in hits else None
    if reference:
        lines += ["## 2. Paired difference to identity (accuracy points, 95% bootstrap)", ""]
        for name in hits:
            if name != reference:
                d = paired_bootstrap(hits[name], hits[reference], n_boot)
                lines.append(f"- {name}: {d['diff'] * 100:+.1f} [{d['low'] * 100:+.1f}, {d['high'] * 100:+.1f}]")
        lines.append("")
    lines += ["## 3. Error taxonomy (counts)", "", "| system | scope | over_change | missed_change | wrong_change |", "|---|---|---|---|---|"]
    for name, s in summaries.items():
        for scope in ("open", "closed"):
            e = s["error_types"].get(scope, {})
            lines.append(f"| {name} | {scope} | {e.get('over_change', 0)} | {e.get('missed_change', 0)} | {e.get('wrong_change', 0)} |")
    lines.append("")
    closed, opened = closed_tabulation(tokens), open_rule_coverage(tokens)
    lines += [
        "## 4. Structure of the task (computed on gold test labels, for diagnosis only)",
        "",
        f"- Closed class: {closed['changed_tokens']} changed tokens, {closed['distinct_pairs']} distinct (form, lemma) pairs; top 20 pairs cover {pct(closed['top20'])}, top 50 cover {pct(closed['top50'])}.",
        f"- Open class: {opened['changed_tokens']} changed tokens, {opened['distinct_edit_scripts']} distinct suffix edit scripts; top 5 cover {pct(opened['top5'])}, top 20 cover {pct(opened['top20'])}.",
        "",
    ]
    dev_tokens = [t for t in flatten(load_dev_sentences(language)) if t[2] not in {"PUNCT", "SYM", "NUM"}]
    dev_closed, dev_open = closed_tabulation(dev_tokens), open_rule_coverage(dev_tokens)
    lines += [
        "## 4b. Same structure computed on the dev set (usable for design decisions)",
        "",
        f"- Closed class: {dev_closed['changed_tokens']} changed tokens, {dev_closed['distinct_pairs']} distinct pairs; top 20 cover {pct(dev_closed['top20'])}, top 50 cover {pct(dev_closed['top50'])}.",
        f"- Open class: {dev_open['changed_tokens']} changed tokens, {dev_open['distinct_edit_scripts']} distinct suffix edit scripts; top 5 cover {pct(dev_open['top5'])}, top 20 cover {pct(dev_open['top20'])}.",
        "",
    ]
    best = max(summaries, key=lambda n: summaries[n]["score"]["all"]["acc"] if records[n]["model"] != "none" else -1, default=None)
    if best and records[best]["model"] != "none":
        s = summaries[best]
        lines += [f"## 5. Where the best LLM system fails ({best})", ""]
        lines += ["| UPOS | n | acc |", "|---|---|---|"] + [f"| {u} | {v['n']} | {pct(v['acc'])} |" for u, v in s["per_upos"].items()]
        lines += ["", "Most frequent errors (form, gold, prediction, UPOS):", ""]
        for (form, gold, guess, upos), n in changed_forms_missed(tokens, records[best]["tokens"]):
            lines.append(f"- {form} -> gold {gold}, predicted {guess} ({upos}) x{n}")
        lines += ["", f"- Consistency: {pct(s['consistency']['pred_inconsistent'])} of forms get different lemmas in different contexts (gold: {pct(s['consistency']['gold_ambiguous'])} genuinely ambiguous).", ""]
    lines += [
        "## 6. Decision table: which subtasks need agentic decomposition or artefact persistence",
        "",
        "| observation | implication | candidate component |",
        "|---|---|---|",
        f"| closed class is small and tabulatable (top 50 pairs = {pct(dev_closed['top50'])} of changed closed tokens on dev) | a persisted lookup table can replace per-call model judgement | CLOSED table artefact |",
        f"| open class changes concentrate on few suffix edit scripts (on dev: top 5 = {pct(dev_open['top5'])}, top 20 = {pct(dev_open['top20'])}) | rules can be induced, validated on dev and re-applied deterministically | rule module artefact + validator tool |",
        "| LLM calls give inconsistent lemmas for the same form across contexts | persistence of decisions removes the variance | lexicon artefact |",
        "| format failures and cost grow with corpus size | applying code is free, only inducing it costs tokens | code artefact instead of per-token calls |",
        "| convention mismatch with UD gold is the dominant LLM error | feedback on dev gold or retrieval of attested forms is needed, not more reasoning | dev-feedback tool, corpus tools |",
        "",
        "Interpretation rules: a row only counts as a justified decomposition if the numbers above support it on this run.",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--n-boot", type=int, default=1000)
    args = parser.parse_args()
    report = build_report(args.language, args.n_boot)
    (OUT / "weaknesses.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
