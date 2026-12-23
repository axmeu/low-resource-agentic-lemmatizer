#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

[ -f data/wolof/pool.json ] || bash common/download_data.sh
[ -f data/wolof/external.json ] || python3 -m common.download_wiki

echo "== UD only =="
EXTERNAL_RAW=0 python3 -m task2_tools.eval_tools --language wolof
cp results/task2/tool_utility.json results/task2/tool_utility_ud.json

echo "== UD + Wikipedia =="
EXTERNAL_RAW=1 python3 -m task2_tools.eval_tools --language wolof
cp results/task2/tool_utility.json results/task2/tool_utility_wiki.json