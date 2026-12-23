import random
from collections import Counter, defaultdict

OPEN_CLASS = {"ADJ", "ADV", "INTJ", "NOUN", "PROPN", "VERB"}
CLOSED_CLASS = {"ADP", "AUX", "CCONJ", "DET", "NUM", "PART", "PRON", "SCONJ"}
BUCKETS = ["all", "changed", "unchanged", "seen", "unseen", "open", "closed"]


def as_predictions(predict, tokens):
    if callable(predict):
        out = []
        for item in tokens:
            try:
                out.append(predict(item[0]))
            except Exception:
                out.append(item[0])
        return out
    return list(predict)


def class_of(upos):
    if upos in OPEN_CLASS:
        return "open"
    if upos in CLOSED_CLASS:
        return "closed"
    return "other"


def buckets_of(form, lemma, upos, known_forms):
    names = ["all", "unchanged" if form == lemma else "changed", "seen" if form in known_forms else "unseen"]
    group = class_of(upos)
    if group != "other":
        names.append(group)
    return names


def score(predict, tokens, known_forms=frozenset()):
    predictions = as_predictions(predict, tokens)
    counts = defaultdict(lambda: [0, 0])
    for item, guess in zip(tokens, predictions):
        form, lemma = item[0], item[1]
        upos = item[2] if len(item) > 2 else None
        hit = int(guess == lemma)
        for name in buckets_of(form, lemma, upos, known_forms):
            counts[name][0] += 1
            counts[name][1] += hit
    return {b: {"n": counts[b][0], "acc": (counts[b][1] / counts[b][0] if counts[b][0] else 0.0)} for b in BUCKETS}


def per_upos(predictions, tokens):
    counts = defaultdict(lambda: [0, 0])
    for item, guess in zip(tokens, predictions):
        counts[item[2]][0] += 1
        counts[item[2]][1] += int(guess == item[1])
    return {u: {"n": n, "acc": ok / n} for u, (n, ok) in sorted(counts.items())}


def error_types(predictions, tokens):
    result = {name: Counter() for name in ("all", "open", "closed")}
    for item, guess in zip(tokens, predictions):
        form, lemma = item[0], item[1]
        if guess == lemma:
            continue
        if form == lemma:
            kind = "over_change"
        elif guess == form:
            kind = "missed_change"
        else:
            kind = "wrong_change"
        result["all"][kind] += 1
        group = class_of(item[2])
        if group in result:
            result[group][kind] += 1
    return {name: dict(counter) for name, counter in result.items()}


def sentence_hits(predictions, sentences):
    out, index = [], 0
    for sentence in sentences:
        n = len(sentence["tokens"])
        hits = sum(1 for token, guess in zip(sentence["tokens"], predictions[index : index + n]) if guess == token[1])
        out.append((hits, n))
        index += n
    return out


def bootstrap_ci(per_sentence, n_boot=1000, seed=0):
    rng = random.Random(seed)
    size = len(per_sentence)
    values = []
    for _ in range(n_boot):
        ok = total = 0
        for _ in range(size):
            hits, n = per_sentence[rng.randrange(size)]
            ok += hits
            total += n
        values.append(ok / total)
    values.sort()
    return values[int(0.025 * n_boot)], values[int(0.975 * n_boot) - 1]


def paired_bootstrap(a, b, n_boot=1000, seed=0):
    rng = random.Random(seed)
    size = len(a)
    diffs = []
    for _ in range(n_boot):
        oa = ob = total = 0
        for _ in range(size):
            i = rng.randrange(size)
            oa += a[i][0]
            ob += b[i][0]
            total += a[i][1]
        diffs.append((oa - ob) / total)
    diffs.sort()
    mean = sum(diffs) / n_boot
    return {"diff": mean, "low": diffs[int(0.025 * n_boot)], "high": diffs[int(0.975 * n_boot) - 1]}


def pair_count(counter):
    return sum(n * (n - 1) // 2 for n in counter.values())


def conflation(tokens, predictions):
    gold_votes, pred_votes = defaultdict(Counter), defaultdict(Counter)
    for item, guess in zip(tokens, predictions):
        gold_votes[item[0]][item[1]] += 1
        pred_votes[item[0]][guess] += 1
    forms = sorted(gold_votes)
    gold = [gold_votes[f].most_common(1)[0][0] for f in forms]
    pred = [pred_votes[f].most_common(1)[0][0] for f in forms]
    true_pairs = pair_count(Counter(zip(pred, gold)))
    predicted_pairs, gold_pairs = pair_count(Counter(pred)), pair_count(Counter(gold))
    precision = true_pairs / predicted_pairs if predicted_pairs else 1.0
    recall = true_pairs / gold_pairs if gold_pairs else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "forms": len(forms)}


def consistency(tokens, predictions):
    gold, pred = defaultdict(set), defaultdict(set)
    for item, guess in zip(tokens, predictions):
        gold[item[0]].add(item[1])
        pred[item[0]].add(guess)
    n = len(gold)
    return {
        "forms": n,
        "gold_ambiguous": sum(len(v) > 1 for v in gold.values()) / n,
        "pred_inconsistent": sum(len(v) > 1 for v in pred.values()) / n,
    }


def flatten(sentences):
    return [token for sentence in sentences for token in sentence["tokens"]]


def summarize(predictions, sentences, known_forms=frozenset(), n_boot=1000):
    tokens = flatten(sentences)
    per_sentence = sentence_hits(predictions, sentences)
    low, high = bootstrap_ci(per_sentence, n_boot)
    return {
        "score": score(predictions, tokens, known_forms),
        "ci_all": [low, high],
        "per_upos": per_upos(predictions, tokens),
        "error_types": error_types(predictions, tokens),
        "conflation": conflation(tokens, predictions),
        "consistency": consistency(tokens, predictions),
    }


def format_row(name, metrics):
    s = metrics["score"] if "score" in metrics else metrics
    return (
        f"{name}  all {s['all']['acc'] * 100:5.1f}%  changed {s['changed']['acc'] * 100:5.1f}%  "
        f"unseen {s['unseen']['acc'] * 100:5.1f}%  open {s['open']['acc'] * 100:5.1f}%  closed {s['closed']['acc'] * 100:5.1f}%"
    )


def print_table(rows):
    width = max(len(name) for name, _ in rows)
    header = f"{'system'.ljust(width)}  {'all':>7}  {'lemma!=form':>11}  {'unseen forms':>12}  {'open class':>10}  {'closed class':>12}"
    print(header)
    print("-" * len(header))
    for name, metrics in rows:
        s = metrics["score"] if "score" in metrics else metrics
        print(
            f"{name.ljust(width)}  "
            f"{s['all']['acc'] * 100:6.1f}%  "
            f"{s['changed']['acc'] * 100:10.1f}%  "
            f"{s['unseen']['acc'] * 100:11.1f}%  "
            f"{s['open']['acc'] * 100:9.1f}%  "
            f"{s['closed']['acc'] * 100:11.1f}%"
        )
    first = rows[0][1]
    first = first["score"] if "score" in first else first
    print(f"\ntest tokens: {first['all']['n']} | lemma!=form: {first['changed']['n']} | open class: {first['open']['n']} | closed class: {first['closed']['n']}")
