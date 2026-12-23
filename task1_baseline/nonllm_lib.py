from collections import Counter, defaultdict


def identity(form):
    return form


class Lookup:
    def __init__(self, pairs, fallback=identity):
        votes = defaultdict(Counter)
        for form, lemma in pairs:
            votes[form][lemma] += 1
        self.table = {form: counter.most_common(1)[0][0] for form, counter in votes.items()}
        self.fallback = fallback

    def __call__(self, form):
        if form in self.table:
            return self.table[form]
        return self.fallback(form)


class SuffixRules:
    def __init__(self, pairs, max_context=3, max_key=8):
        self.max_key = max_key + max_context
        self.table = defaultdict(Counter)
        for form, lemma in pairs:
            prefix = 0
            limit = min(len(form), len(lemma))
            while prefix < limit and form[prefix] == lemma[prefix]:
                prefix += 1
            strip, add = len(form) - prefix, lemma[prefix:]
            for context in range(max_context + 1):
                start = prefix - context
                if start < 0:
                    break
                key = form[start:]
                if key:
                    self.table[key][(strip, add)] += 1

    def __call__(self, form):
        for size in range(min(len(form), self.max_key), 0, -1):
            rules = self.table.get(form[-size:])
            if rules:
                (strip, add), _ = rules.most_common(1)[0]
                return form[: len(form) - strip] + add
        return form


class LexiconThenRules:
    def __init__(self, pairs):
        self.model = Lookup(pairs, fallback=SuffixRules(pairs))

    def __call__(self, form):
        return self.model(form)
