import json
import shutil
from pathlib import Path


class ArtefactStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.history_path = self.root / "history.json"
        self.notes_path = self.root / "notes.md"
        self.history = json.loads(self.history_path.read_text(encoding="utf-8")) if self.history_path.exists() else []
        self.notes = []
        self.best = {}

    def next_version(self):
        return len(self.history) + 1

    def path_for(self, version, track):
        return self.root / f"{track}_v{version}.py"

    def record(self, track, version, module_text, source_text, metrics, objective):
        path = self.path_for(version, track)
        path.write_text(module_text, encoding="utf-8")
        entry = {"version": version, "track": track, "objective": objective, **metrics}
        self.history.append(entry)
        improved = track not in self.best or objective > self.best[track]["entry"]["objective"]
        if improved:
            self.best[track] = {"entry": entry, "source": source_text, "module": module_text}
            (self.root / f"best_{track}.py").write_text(source_text, encoding="utf-8")
            shutil.copy(path, self.root / "rules.py")
        self.history_path.write_text(json.dumps(self.history, indent=2), encoding="utf-8")
        return entry, improved

    def best_source(self, track):
        return self.best[track]["source"] if track in self.best else None

    def best_entry(self, track):
        return self.best[track]["entry"] if track in self.best else None

    def put_json(self, name, value):
        (self.root / name).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")

    def get_json(self, name, default=None):
        path = self.root / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    def add_note(self, text):
        self.notes.append(text)
        self.notes_path.write_text("\n".join(f"- {n}" for n in self.notes), encoding="utf-8")
        return len(self.notes)

    def listing(self):
        return sorted(p.name for p in self.root.iterdir())
