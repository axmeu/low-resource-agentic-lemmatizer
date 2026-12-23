import json


def reply(action, args=None, thought="..."):
    return json.dumps({"thought": thought, "action": action, "args": args or {}})


OPEN_CODE_1 = (
    "SUFFIXES = ['oon', 'ul', 'u', 'i']\n\n\n"
    "def lemmatize(form):\n"
    "    for s in SUFFIXES:\n"
    "        if form.endswith(s) and len(form) > len(s) + 2 and RAW_COUNTS.get(form[:-len(s)], 0) > 0:\n"
    "            return form[:-len(s)]\n"
    "    return form\n"
)
CLOSED_CODE = "CLOSED = {'ku': 'bu', 'gi': 'bi', 'yi': 'bi', 'si': 'bi', 'ñi': 'bi', 'yu': 'bu', 'wu': 'bu', 'mi': 'bi'}\n"

SOLO = [
    reply("edit_scripts", {"k": 10}),
    reply("attested", {"text": "bëggoon"}),
    reply("stem_candidates", {"text": "bëggoon"}),
    reply("validate_rules", {"code": OPEN_CODE_1}),
    "not json at all",
    reply("show_rules"),
    reply("note", {"text": "suffix oon is a past marker; check attested stem"}),
    reply("finish"),
]

TWO = [
    reply("pairs", {"pattern": "^(ku|gi|yi)$", "k": 10}),
    reply("validate_rules", {"code": CLOSED_CODE}),
    reply("finish"),
    reply("edit_scripts", {"k": 10}),
    reply("validate_rules", {"code": OPEN_CODE_1}),
    reply("finish"),
]

MULTI = [
    reply("edit_scripts", {"k": 10}),
    reply("note", {"text": "oon, ul, u, i are suffixes; strip when stem is attested"}),
    reply("finish"),
    reply("validate_rules", {"code": OPEN_CODE_1}),
    reply("finish"),
    reply("show_rules"),
    reply("note", {"text": "closed class forms like ku, gi need a table"}),
    reply("finish"),
    reply("attested", {"text": "ku"}),
    reply("finish"),
    reply("validate_rules", {"code": OPEN_CODE_1.replace("'i']", "'i', 'am']")}),
    reply("finish"),
    reply("finish"),
]

REPLIES = {"react": SOLO, "react2": TWO, "multi": MULTI}
