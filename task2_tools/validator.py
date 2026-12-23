import json

from common.metrics import score
from common.rules_exec import run_rules
from common.sandbox import run_python as sandbox_run

CLOSED_HEADER = "CLOSED = {table}\n\n\n"
OPEN_WRAPPER = (
    "\n\n\n_open_lemmatize = lemmatize\n\n\ndef lemmatize(form):\n"
    "    if form in CLOSED:\n        return CLOSED[form]\n    return _open_lemmatize(form)\n"
)
IDENTITY = "def lemmatize(form):\n    return form\n"


def compose(table, open_code=None):
    header = CLOSED_HEADER.format(table=json.dumps(table, ensure_ascii=False))
    if open_code is None:
        return header + "def lemmatize(form):\n    return CLOSED.get(form, form)\n"
    return header + open_code.rstrip() + OPEN_WRAPPER


def extract_closed(code, sandbox_dir):
    script = sandbox_dir / "closed_snippet.py"
    script.write_text(code + "\n\nimport json as _json\nprint(_json.dumps(CLOSED, ensure_ascii=False))\n", encoding="utf-8")
    try:
        result = sandbox_run([str(script)], cwd=sandbox_dir, mounts=[(sandbox_dir, "/work", "rw")], timeout=20)
    except Exception as error:
        return f"sandbox error: {type(error).__name__}: {error}"
    if result.returncode != 0:
        return "error: " + (result.stderr.strip()[-800:] or "CLOSED could not be read")
    try:
        table = json.loads(result.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return "error: CLOSED could not be read"
    if not isinstance(table, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in table.items()):
        return "error: CLOSED must be a dict mapping str to str"
    return {k.lower(): v.lower() for k, v in table.items()}


class RuleValidator:
    def __init__(self, task, store, sandbox_dir, resources):
        self.task = task
        self.store = store
        self.sandbox_dir = sandbox_dir
        self.resources = resources
        self.gold = [(f, l, u) for (f, l), u in zip(task["val_pairs"], task["val_upos"])]
        self.seed_pairs = [tuple(p) for p in task["seed_pairs"]]

    def measure(self, path):
        forms = [f for f, _ in self.seed_pairs] + [f for f, _, _ in self.gold]
        predictions = run_rules(path, forms, resources=self.resources)
        seed_acc = sum(predictions[f] == l for f, l in self.seed_pairs) / len(self.seed_pairs)
        metrics = score(predictions.__getitem__, self.gold)
        errors = [(f, predictions[f], l) for f, l in self.seed_pairs if predictions[f] != l]
        return seed_acc, metrics, errors

    def validate(self, code, kind="rules", feedback="score"):
        version = self.store.next_version()
        table = self.store.get_json("closed_table.json", {})
        if kind == "closed":
            table = extract_closed(code, self.sandbox_dir)
            if isinstance(table, str):
                return {"ok": False, "message": table}
            module = compose(table)
        elif kind == "open":
            module = compose(table, code)
        else:
            module = code
        path = self.store.path_for(version, kind)
        path.write_text(module, encoding="utf-8")
        try:
            seed_acc, metrics, errors = self.measure(path)
        except Exception as error:
            return {"ok": False, "message": f"error while running the code: {str(error)[-800:]}"}
        key = "closed" if kind == "closed" and metrics["closed"]["n"] else "all"
        objective = metrics[key]["acc"]
        summary = {
            "seed_acc": seed_acc,
            "dev_acc": metrics["all"]["acc"],
            "dev_open": metrics["open"]["acc"],
            "dev_closed": metrics["closed"]["acc"],
            "dev_changed": metrics["changed"]["acc"],
            "objective_key": key,
        }
        entry, improved = self.store.record(kind, version, module, code, summary, objective)
        if kind == "closed" and improved:
            self.store.put_json("closed_table.json", table)
        best = self.store.best_entry(kind)
        head = (
            f"version {version} ({kind}): visible acc {seed_acc:.3f}, held-out acc {metrics['all']['acc']:.3f}, "
            f"open-class {metrics['open']['acc']:.3f} (n={metrics['open']['n']}), "
            f"closed-class {metrics['closed']['acc']:.3f} (n={metrics['closed']['n']}), "
            f"lemma!=form {metrics['changed']['acc']:.3f} (n={metrics['changed']['n']}); "
            f"best {key} so far {best['objective']:.3f} (v{best['version']})"
        )
        if feedback != "errors":
            return {"ok": True, "improved": improved, "message": head, "entry": entry}
        shown = "\n".join(f"{f} -> {p} (gold {l})" for f, p, l in errors[:8])
        return {"ok": True, "improved": improved, "message": f"{head}\nerrors on visible pairs:\n{shown or 'none'}", "entry": entry}
