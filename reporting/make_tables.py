import argparse
import json

from common.data import ROOT
from common.tracker import read_experiments

OUT = ROOT / "results"


def pct(x):
    return f"{x * 100:.1f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", nargs="+", default=["task1", "task2", "task3"])
    args = parser.parse_args()
    lines = ["# Experiment tables", ""]
    experiments = [e for e in read_experiments() if e.get("split") == "test" and e["task"] in args.tasks]
    lines += ["## Test results in chronological order (iteration log for the report)", "", "| time | task | name | model | all [95% CI] | lemma!=form | open | closed | conflation F1 | tokens in/out |", "|---|---|---|---|---|---|---|---|---|---|"]
    for e in experiments:
        m, ci, u = e["metrics"], e.get("ci_all", [0, 0]), e.get("usage", {})
        lines.append(
            f"| {e['time']} | {e['task']} | {e['name']} | {e.get('model', '')} | {pct(m['all']['acc'])} [{pct(ci[0])}, {pct(ci[1])}] | {pct(m['changed']['acc'])} | "
            f"{pct(m['open']['acc'])} | {pct(m['closed']['acc'])} | {e.get('conflation_f1', 0):.3f} | {u.get('input', 0)}/{u.get('output', 0)} |"
        )
    lines += ["", "## Dev trajectories of agent runs (design decisions are taken on these, never on test)", ""]
    for history in sorted((OUT / "task3").glob("*/artefacts/history.json")):
        rows = json.loads(history.read_text(encoding="utf-8"))
        lines += [f"### {history.parent.parent.name}", "", "| version | track | dev all | dev open | dev closed | dev lemma!=form | seed acc |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['version']} | {r['track']} | {pct(r['dev_acc'])} | {pct(r['dev_open'])} | {pct(r['dev_closed'])} | {pct(r['dev_changed'])} | {pct(r['seed_acc'])} |")
        lines.append("")
    tool_file = OUT / "task2" / "tool_utility.json"
    if tool_file.exists():
        lines += ["## Tool utility without any LLM (Task 2)", "", "| raw sentences | seed | vocab | n dev | reachable | gold attested | recall@1 | recall@3 | wrong cand. attested |", "|---|---|---|---|---|---|---|---|---|"]
        for r in json.loads(tool_file.read_text(encoding="utf-8")):
            lines.append(f"| {r['raw_sentences']} | {r['seed']} | {r['raw_vocabulary']} | {r['dev_changed_open']} | {pct(r['reachable_by_candidates'])} | {pct(r['gold_lemma_attested'])} | {pct(r['recall_at_1'])} | {pct(r['recall_at_3'])} | {pct(r['wrong_candidates_attested_rate'])} |")
    text = "\n".join(lines)
    (OUT / "tables.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
