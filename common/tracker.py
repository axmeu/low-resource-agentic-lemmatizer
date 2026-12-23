import json
import time

from common.data import ROOT

EXPERIMENTS = ROOT / "results" / "experiments.jsonl"


def log_experiment(record):
    EXPERIMENTS.parent.mkdir(parents=True, exist_ok=True)
    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **record}
    with open(EXPERIMENTS, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_experiments():
    if not EXPERIMENTS.exists():
        return []
    return [json.loads(line) for line in EXPERIMENTS.read_text(encoding="utf-8").splitlines() if line.strip()]
