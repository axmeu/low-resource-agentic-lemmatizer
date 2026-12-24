#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export REPLAY=1
unset EXTERNAL_RAW

bash run_task1.sh

agent() {
  python3 -m task3_agent.run_experiment --language wolof --steps 30 "$@"
}

for mode in react react2; do
  echo "== agent $mode, dev =="
  agent --mode "$mode" --provider openai --model gpt-5.1 --reasoning-effort none
  agent --mode "$mode" --provider ollama --model qwen3:8b
done

echo "== agent react2, test =="
agent --mode react2 --provider openai --model gpt-5.1 --reasoning-effort none --split test
agent --mode react2 --provider ollama --model qwen3:8b --split test

echo "== reasoning and multi-agent, dev =="
agent --mode react2 --provider openai --model gpt-5.1 --reasoning-effort medium --label react2_gpt-5.1_medium_h30
agent --mode multi --provider openai --model gpt-5.1 --reasoning-effort medium --label multi_gpt-5.1_medium_h30
agent --mode multi --provider openai --model gpt-5.1 --reasoning-effort none
