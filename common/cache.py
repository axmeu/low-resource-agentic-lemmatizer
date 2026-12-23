import hashlib
import json
from pathlib import Path


class ResponseCache:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.entries = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    self.entries[item["key"]] = item

    @staticmethod
    def key_for(payload):
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

    def get(self, key):
        return self.entries.get(key)

    def put(self, key, reply, usage):
        item = {"key": key, "reply": reply, "usage": usage}
        self.entries[key] = item
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    def cumulative(self):
        total = {"input": 0, "output": 0, "reasoning": 0, "calls": len(self.entries)}
        for item in self.entries.values():
            for name in ("input", "output", "reasoning"):
                total[name] += item["usage"].get(name, 0)
        return total
