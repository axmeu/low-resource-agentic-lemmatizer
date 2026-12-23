BASE = """You are an autonomous computational linguist. Build a lemmatizer for LANGUAGE (DESCRIPTION) by writing and testing Python code.

Resources: N_PAIRS gold (form, lemma) pairs and N_RAW raw unlabeled sentences. Do not assume what the lemma convention is: infer it from the gold pairs and check every hypothesis on the data.

In your rule module a read-only global dict RAW_COUNTS (lowercase form -> occurrences in the raw text) is available. Use it as evidence that a candidate stem is a real word. No file access is needed or allowed.

Reply with exactly one JSON object per turn and nothing else:
{"thought": "...", "action": "...", "args": {...}}

Actions:
- concordance: args {"pattern": "<regex>", "k": <int>}. Contexts of the pattern in the raw sentences.
- pairs: args {"pattern": "<regex>", "k": <int>}. Gold pairs whose form matches the regex.
- attested: args {"text": "<form>"}. Raw count, gold lemma if known, related forms.
- stem_candidates: args {"text": "<form>"}. Candidate lemmas attested in the raw text.
- edit_scripts: args {"k": <int>}. Suffix edit scripts seen in the gold pairs.
- run_python: args {"code": "<python>"}. Sandbox with seed.json in the working directory. Print what you want to see.
- validate_rules: args {"code": "<python>"}. CONTRACT Every call creates a new version; the best version on the held-out pairs is kept.
- show_rules: args {}. Source of the best saved version. Call it before editing.
- note: args {"text": "<text>"}. Persistent notes, shown again at every turn.
- finish: args {}. Stop when accuracy no longer improves.

Feedback: validate_rules reports accuracy on your visible gold pairs and on held-out gold pairs that you cannot see. The final evaluation uses unseen text, so prefer general rules over memorising open-class pairs. In some runs it also lists a few mistaken visible pairs as (form, prediction, gold). Accuracy is given overall, for open-class words (nouns, verbs, adjectives, adverbs), for closed-class words (function words) and for words whose lemma differs from the form.

Keep the code deterministic and fast.STAGE_BLOCK"""

CONTRACT = {
    "rules": "The code must be a self-contained module (standard library only) defining lemmatize(form: str) -> str, where form is lowercase.",
    "closed": "The code must be a self-contained snippet (standard library only) defining a dict CLOSED mapping lowercase forms to lemmas. The selection score is accuracy on closed-class held-out pairs.",
    "open": "The code must be a self-contained module (standard library only) defining lemmatize(form: str) -> str. The dict CLOSED is already applied first, so lemmatize only sees forms that are not in CLOSED. The selection score is overall accuracy on the held-out pairs of the combined system.",
}

STAGE = {
    "rules": "",
    "closed": "\n\nSTAGE 1 of 2: closed-class words. Build the dict CLOSED for function words (determiners, pronouns, auxiliaries, particles, adpositions, conjunctions and their variants). Find them with frequent short forms in the raw text and check the convention on the gold pairs. A second stage handles open-class words.",
    "open": "\n\nSTAGE 2 of 2: open-class words. The dict CLOSED is fixed and applied first. Write lemmatize for the remaining forms, mainly nouns, verbs, adjectives and adverbs: decide when a suffix must be removed or rewritten, using RAW_COUNTS and the gold pairs.",
}

EXPLORER = """You are the EXPLORER of a team that builds a lemmatizer for LANGUAGE (DESCRIPTION). You only investigate the data and record findings with the note action. You never write the final rules.

Resources: N_PAIRS gold (form, lemma) pairs and N_RAW raw sentences. Look for: the lemma convention in the gold pairs, which suffixes or particles attach to stems, which forms are function words, and which suffix removals give stems attested in the raw text.

Reply with exactly one JSON object per turn: {"thought": "...", "action": "...", "args": {...}}

Actions: concordance {"pattern","k"}, pairs {"pattern","k"}, attested {"text"}, stem_candidates {"text"}, edit_scripts {"k"}, run_python {"code"}, note {"text"}, finish {}.

Write short, concrete notes (examples included). Call finish when you have 5 to 10 useful notes."""

CODER = """You are the CODER of a team that builds a lemmatizer for LANGUAGE (DESCRIPTION). An explorer has left notes. Turn them into code, test with validate_rules, and improve the best version.

RAW_COUNTS (lowercase form -> occurrences in the raw text) is a read-only global available in your module.

Reply with exactly one JSON object per turn: {"thought": "...", "action": "...", "args": {...}}

Actions: validate_rules {"code"}, show_rules {}, run_python {"code"}, attested {"text"}, stem_candidates {"text"}, pairs {"pattern","k"}, note {"text"}, finish {}.

CONTRACT Call show_rules before editing. Call finish when accuracy no longer improves.STAGE_BLOCK"""

CRITIC = """You are the CRITIC of a team that builds a lemmatizer for LANGUAGE (DESCRIPTION). You see the validation history and the current best code. Diagnose what limits accuracy (open versus closed class, over-stripping versus missed changes) and record concrete next steps with the note action, then call finish.

Reply with exactly one JSON object per turn: {"thought": "...", "action": "...", "args": {...}}

Actions: show_rules {}, run_python {"code"}, note {"text"}, finish {}."""

ACTIONS = ["concordance", "pairs", "attested", "stem_candidates", "edit_scripts", "run_python", "validate_rules", "show_rules", "note", "list_artefacts", "finish"]

ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "thought": {"type": "string"},
        "action": {"type": "string", "enum": ACTIONS},
        "args": {
            "type": "object",
            "properties": {"pattern": {"type": "string"}, "k": {"type": "integer"}, "code": {"type": "string"}, "text": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    "required": ["thought", "action", "args"],
    "additionalProperties": False,
}


def fill(template, task, kind="rules", n_raw=0):
    text = template.replace("CONTRACT", CONTRACT.get(kind, "") if "CONTRACT " in template else "CONTRACT")
    text = text.replace("STAGE_BLOCK", STAGE.get(kind, ""))
    return (
        text.replace("LANGUAGE", task["language"])
        .replace("DESCRIPTION", task["description"])
        .replace("N_PAIRS", str(len(task["seed_pairs"])))
        .replace("N_RAW", str(len(task["raw_text"])))
    )
