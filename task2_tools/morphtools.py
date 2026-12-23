import json
import re
from collections import Counter
from pathlib import Path

from common.sandbox import run_python as sandbox_run
from task2_tools.artefacts import ArtefactStore
from task2_tools.validator import IDENTITY, RuleValidator

TOOL_SPECS = {
    "concordance": {
        "description": "Contexts of a regex in the raw sentences.",
        "properties": {"pattern": {"type": "string"}, "k": {"type": "integer"}},
        "required": ["pattern"],
    },
    "pairs": {
        "description": "Gold (form, lemma) pairs whose form matches a regex.",
        "properties": {"pattern": {"type": "string"}, "k": {"type": "integer"}},
        "required": ["pattern"],
    },
    "attested": {
        "description": "Raw-text count of a form, its gold lemma if known, and related forms sharing its beginning.",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
    "stem_candidates": {
        "description": "Candidate lemmas of a form from suffix stripping and gold edit scripts, with raw-text counts of each candidate.",
        "properties": {"text": {"type": "string"}, "k": {"type": "integer"}},
        "required": ["text"],
    },
    "edit_scripts": {
        "description": "Inventory of suffix edit scripts (old suffix -> new suffix) seen in the gold pairs, with counts.",
        "properties": {"k": {"type": "integer"}},
        "required": [],
    },
    "run_python": {
        "description": "Run Python in a sandbox whose working directory contains seed.json.",
        "properties": {"code": {"type": "string"}},
        "required": ["code"],
    },
    "validate_rules": {
        "description": "Save and score a rule module on gold and held-out dev pairs. kind: rules (single module), closed (dict CLOSED) or open (lemmatize applied after CLOSED).",
        "properties": {"code": {"type": "string"}, "kind": {"type": "string", "enum": ["rules", "closed", "open"]}},
        "required": ["code"],
    },
    "show_rules": {
        "description": "Source of the best saved version of a track (rules, closed or open).",
        "properties": {"kind": {"type": "string", "enum": ["rules", "closed", "open"]}},
        "required": [],
    },
    "note": {
        "description": "Store a persistent note.",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
    "list_artefacts": {"description": "List persisted artefacts.", "properties": {}, "required": []},
}


def mcp_schema(name):
    spec = TOOL_SPECS[name]
    return {"type": "object", "properties": spec["properties"], "required": spec["required"]}


def edit_script_counter(pairs):
    scripts = Counter()
    for form, lemma in pairs:
        if form == lemma:
            continue
        prefix = 0
        limit = min(len(form), len(lemma))
        while prefix < limit and form[prefix] == lemma[prefix]:
            prefix += 1
        scripts[(form[prefix:], lemma[prefix:])] += 1
    return scripts


class ToolBox:
    def __init__(self, task, workdir, feedback="score"):
        self.task = task
        self.workdir = Path(workdir).resolve()
        self.sandbox = self.workdir / "sandbox"
        self.sandbox.mkdir(parents=True, exist_ok=True)
        self.store = ArtefactStore(self.workdir / "artefacts")
        self.raw_counts = task["raw_counts"]
        self.resources = {"RAW_COUNTS": self.raw_counts}
        self.store.put_json("resources.json", self.resources)
        self.feedback = feedback
        self.seed_pairs = [tuple(p) for p in task["seed_pairs"]]
        self.seed_lexicon = {}
        for form, lemma in self.seed_pairs:
            self.seed_lexicon.setdefault(form, lemma)
        self.scripts = edit_script_counter(self.seed_pairs)
        seed = {"seed_text": task["seed_text"], "seed_pairs": task["seed_pairs"], "raw_text": task["raw_text"]}
        (self.sandbox / "seed.json").write_text(json.dumps(seed, ensure_ascii=False), encoding="utf-8")
        self.validator = RuleValidator(task, self.store, self.sandbox, self.resources)
        self.calls = Counter()

    def call(self, name, args):
        if name not in TOOL_SPECS:
            return f"unknown tool {name}"
        self.calls[name] += 1
        try:
            return getattr(self, name)(**{k: v for k, v in (args or {}).items() if k in TOOL_SPECS[name]["properties"]})
        except TypeError as error:
            return f"bad arguments for {name}: {error}"

    def concordance(self, pattern, k=8, width=50):
        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error as error:
            return f"invalid regex: {error}"
        hits = []
        for sentence in self.task["raw_text"]:
            for match in regex.finditer(sentence):
                left = sentence[max(0, match.start() - width) : match.start()]
                right = sentence[match.end() : match.end() + width]
                hits.append(f"{left}[[{match.group(0)}]]{right}")
                if len(hits) >= k:
                    return "\n".join(hits)
        return "\n".join(hits) or "no match"

    def pairs(self, pattern, k=30):
        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error as error:
            return f"invalid regex: {error}"
        hits = [f"{f} -> {l}" for f, l in self.seed_pairs if regex.search(f)]
        return "\n".join(hits[:k]) or "no match"

    def related(self, form, limit=12):
        if len(form) <= 3:
            return []
        stem = form[: max(3, len(form) - 2)]
        found = ((w, c) for w, c in self.raw_counts.items() if w != form and w.startswith(stem))
        return sorted(found, key=lambda item: (-item[1], item[0]))[:limit]

    def attested(self, text):
        form = (text or "").strip().lower()
        if not form:
            return "give the form in args.text"
        shown = ", ".join(f"{w} ({c})" for w, c in self.related(form)) or "none"
        return f"{form}: {self.raw_counts.get(form, 0)} occurrences in raw text; gold lemma: {self.seed_lexicon.get(form, 'none')}; related forms: {shown}"

    def candidates(self, form, scripts=None):
        scripts = self.scripts if scripts is None else scripts
        options = {(form[-size:], "") for size in range(1, min(4, len(form) - 1) + 1)}
        for (old, new), _ in scripts.most_common():
            if form.endswith(old) and len(form) > len(old):
                options.add((old, new))
        rows = []
        for old, new in options:
            candidate = form[: len(form) - len(old)] + new
            if candidate != form and len(candidate) >= 2:
                rows.append((self.raw_counts.get(candidate, 0), candidate, old, new))
        rows.sort(key=lambda row: (-row[0], row[1]))
        return rows

    def stem_candidates(self, text, k=10):
        form = (text or "").strip().lower()
        if not form:
            return "give the form in args.text"
        found = [row for row in self.candidates(form) if row[0] > 0][:k]
        header = f"{form}: {self.raw_counts.get(form, 0)} occurrences in raw text"
        if not found:
            return header + "\nno candidate is attested in the raw text"
        lines = [f"{count} x {candidate} (remove -{old}, add +{new})" for count, candidate, old, new in found]
        return header + "\ncandidates attested in the raw text:\n" + "\n".join(lines)

    def edit_scripts(self, k=30):
        rows = [f"{old or '(empty)'} -> {new or '(empty)'}: {n}" for (old, new), n in self.scripts.most_common(k)]
        return "\n".join(rows) or "no edit script in the gold pairs"

    def run_python(self, code, timeout=20):
        script = self.sandbox / "snippet.py"
        script.write_text(code, encoding="utf-8")
        try:
            result = sandbox_run([str(script)], cwd=self.sandbox, mounts=[(self.sandbox, "/work", "rw")], timeout=timeout)
        except Exception as error:
            return f"sandbox error: {type(error).__name__}: {error}"
        return (result.stdout + result.stderr).strip()[:3000] or "(no output)"

    def validate_rules(self, code, kind="rules"):
        outcome = self.validator.validate(code, kind, self.feedback)
        return outcome["message"]

    def show_rules(self, kind="rules"):
        return self.store.best_source(kind) or "no rules saved yet for this track"

    def note(self, text):
        return f"{self.store.add_note(text)} notes stored"

    def list_artefacts(self):
        return "\n".join(self.store.listing())
