import argparse
import json
import shutil
import tempfile
from pathlib import Path

from common.data import load_test_triples
from common.metrics import print_table, score
from common.sandbox import run_python

RUNNER = Path(__file__).resolve().parent / "runner.py"


def run_rules(path, forms, timeout=120, resources=None):
    unique = list(dict.fromkeys(forms))
    path = Path(path).resolve()
    if resources is None:
        candidate = path.parent / "resources.json"
        if candidate.exists():
            resources = json.loads(candidate.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        (tmp / "forms.json").write_text(json.dumps(unique, ensure_ascii=False), encoding="utf-8")
        shutil.copy(RUNNER, tmp / "runner.py")
        arguments = [str(tmp / "runner.py"), str(path), str(tmp / "forms.json")]
        if resources:
            (tmp / "resources.json").write_text(json.dumps(resources, ensure_ascii=False), encoding="utf-8")
            arguments.append(str(tmp / "resources.json"))
        mounts = [(tmp, "/io", "ro"), (path.parent, "/rules", "ro")]
        result = run_python(arguments, cwd=tmp, mounts=mounts, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[-1500:])
    predictions = json.loads(result.stdout.strip().splitlines()[-1])
    return dict(zip(unique, predictions))


def evaluate_variants(path, language, known_forms, lexicon, resources=None):
    tokens = load_test_triples(language)
    predictions = run_rules(path, [t[0] for t in tokens], resources=resources)
    return {
        "rules": score(predictions.__getitem__, tokens, known_forms),
        "rules+lexicon": score(lambda form: lexicon.get(form, predictions[form]), tokens, known_forms),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rules")
    parser.add_argument("--language", required=True)
    args = parser.parse_args()
    tokens = load_test_triples(args.language)
    predictions = run_rules(args.rules, [t[0] for t in tokens])
    print_table([(Path(args.rules).name, score(predictions.__getitem__, tokens))])


if __name__ == "__main__":
    main()
