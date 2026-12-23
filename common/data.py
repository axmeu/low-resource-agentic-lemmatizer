import json
import os
import random
import re
from collections import Counter
from pathlib import Path

TOKEN_PATTERN = re.compile(r"\w+(?:[-'’]\w+)*")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def language_dir(language):
    return DATA / language


def hidden_path(language):
    if os.environ.get("HIDDEN_DIR"):
        base = Path(os.environ["HIDDEN_DIR"])
    else:
        base = ROOT / ".hidden"
        legacy = Path.home() / ".spelll_hidden"
        if not (base / language / "hidden_test.json").exists() and (legacy / language / "hidden_test.json").exists():
            base = legacy
    return base / language / "hidden_test.json"


def read_conllu(path, keep_upos=None, skip_upos=("PUNCT", "SYM", "NUM")):
    sentences = []
    tokens = []
    text = ""

    def flush():
        if tokens:
            sentences.append({"text": text or " ".join(f for f, _ in tokens), "tokens": list(tokens)})

    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if not line:
                flush()
                tokens.clear()
                text = ""
                continue
            if line.startswith("# text = "):
                text = line[len("# text = "):]
                continue
            if line.startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) < 4 or "-" in cols[0] or "." in cols[0]:
                continue
            form, lemma, upos = cols[1], cols[2], cols[3]
            if lemma == "_" or form == "_":
                continue
            if keep_upos and upos not in keep_upos:
                continue
            if skip_upos and upos in skip_upos:
                continue
            tokens.append((form.lower(), lemma.lower(), upos))
    flush()
    return sentences


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def prepare(language, description, pool, dev, test):
    folder = language_dir(language)
    write_json(folder / "meta.json", {"language": language, "description": description})
    write_json(folder / "pool.json", pool)
    write_json(folder / "dev.json", dev)
    write_json(hidden_path(language), test)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_meta(language):
    return read_json(language_dir(language) / "meta.json")


def types_of(sentences):
    return sorted({tuple(t[:2]) for s in sentences for t in s["tokens"]})


def load_test_triples(language):
    return [tuple(t) for s in read_json(hidden_path(language)) for t in s["tokens"]]


def load_test_sentences(language):
    return [{"text": s["text"], "tokens": [tuple(t) for t in s["tokens"]]} for s in read_json(hidden_path(language))]


def load_dev_sentences(language):
    return [{"text": s["text"], "tokens": [tuple(t) for t in s["tokens"]]} for s in read_json(language_dir(language) / "dev.json")]


def load_test_tokens(language):
    return [t[:2] for t in load_test_triples(language)]


def pool_types(language):
    return types_of(read_json(language_dir(language) / "pool.json"))


def distinct_pairs(tokens, rng, limit):
    tokens = list(tokens)
    rng.shuffle(tokens)
    return list(dict.fromkeys(tokens))[:limit]


def distinct_triples(tokens, rng, limit):
    tokens = list(tokens)
    rng.shuffle(tokens)
    seen = {}
    for form, lemma, upos in tokens:
        seen.setdefault((form, lemma), upos)
    return [(form, lemma, upos) for (form, lemma), upos in list(seen.items())[:limit]]


def tokenize(text):
    return TOKEN_PATTERN.findall(text.lower())


def count_forms(texts):
    counts = Counter()
    for text in texts:
        counts.update(tokenize(text))
    return dict(counts)


def build_raw(pool, chosen, n_raw, seed):
    seed_texts = [s["text"] for s in chosen]
    if not n_raw:
        return seed_texts
    taken = {id(s) for s in chosen}
    others = [s["text"] for s in pool if id(s) not in taken]
    random.Random(seed + 7919).shuffle(others)
    extra = others if n_raw < 0 else others[: max(0, n_raw - len(seed_texts))]
    return seed_texts + extra


def make_task(language, n_sentences=300, n_pairs=100, n_dev=200, seed=0, seed_sampling="token", n_raw=0, holdout=0):
    rng = random.Random(seed)
    pool = read_json(language_dir(language) / "pool.json")
    dev = read_json(language_dir(language) / "dev.json")
    chosen = rng.sample(pool, min(n_sentences, len(pool)))
    if seed_sampling == "token":
        pairs = distinct_pairs([tuple(t[:2]) for s in chosen for t in s["tokens"]], rng, n_pairs)
    else:
        seed_types = types_of(chosen)
        pairs = rng.sample(seed_types, min(n_pairs, len(seed_types)))
    seed_forms = {form for form, _ in pairs}
    dev_tokens = [tuple(t[:3]) for s in dev for t in s["tokens"] if t[0] not in seed_forms]
    dev_triples = distinct_triples(dev_tokens, rng, n_dev)
    upos = {(t[0], t[1]): t[2] for s in chosen for t in s["tokens"]}
    raw_text = build_raw(pool, chosen, n_raw, seed)
    external = language_dir(language) / "external.json"
    if n_raw and os.environ.get("EXTERNAL_RAW") == "1":
        raw_text = raw_text + read_json(external)
    meta = load_meta(language)
    order = sorted({form for form, _ in pairs})
    random.Random(seed + 101).shuffle(order)
    hidden = set()
    for form in order:
        if sum(f in hidden for f, _ in pairs) >= holdout:
            break
        hidden.add(form)
    val = [p for p in pairs if p[0] in hidden]
    pairs = [p for p in pairs if p[0] not in hidden]
    return {
        "language": meta["language"],
        "description": meta["description"],
        "seed_text": [s["text"] for s in chosen],
        "raw_text": raw_text,
        "raw_counts": count_forms(raw_text),
        "seed_pairs": [list(p) for p in pairs],
        "seed_upos": [upos[tuple(p)] for p in pairs],
        "val_pairs": [list(p) for p in val or pairs],
        "val_upos": [upos[tuple(p)] for p in val or pairs],
        "dev_pairs": [[f, l] for f, l, _ in dev_triples],
        "dev_upos": [u for _, _, u in dev_triples],
    }
