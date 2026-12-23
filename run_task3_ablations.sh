#!/usr/bin/env bash
set -euo pipefail
LANGUAGE="${LANGUAGE:-wolof}"
MODEL="${MODEL:-qwen3:8b}"
SEEDS="${SEEDS:-0 1 2}"
for seed in $SEEDS; do
  for raw in 0 all; do
    for feedback in score errors; do
      python3 -m task3_agent.run_experiment --language "$LANGUAGE" --provider ollama --model "$MODEL" --mode react --raw "$raw" --feedback "$feedback" --seed "$seed"
    done
  done
  python3 -m task3_agent.run_experiment --language "$LANGUAGE" --provider ollama --model "$MODEL" --mode react2 --raw all --feedback errors --seed "$seed"
  python3 -m task3_agent.run_experiment --language "$LANGUAGE" --provider ollama --model "$MODEL" --mode multi --raw all --feedback errors --seed "$seed"
done
python3 -m reporting.make_tables
