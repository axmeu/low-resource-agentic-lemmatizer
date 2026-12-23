#!/usr/bin/env bash
set -euo pipefail
LANGUAGE="${LANGUAGE:-wolof}"
GPT_MODEL="${GPT_MODEL:-gpt-5.1}"
SMALL_MODEL="${SMALL_MODEL:-qwen3:8b}"
RUN_GPT="${RUN_GPT:-0}"
RUN_OLLAMA="${RUN_OLLAMA:-0}"
REPLAY="${REPLAY:-0}"

[ -f "data/$LANGUAGE/pool.json" ] || bash common/download_data.sh

python3 -m task1_baseline.run_nonllm_baselines --language "$LANGUAGE"
for seed in 1 2 3 4; do
  python3 -m task1_baseline.run_nonllm_baselines --language "$LANGUAGE" --seed "$seed" --tag "s$seed" > /dev/null
done

if [ "$REPLAY" = "1" ]; then
  python3 -m task1_baseline.run_llm_baseline --language "$LANGUAGE" --provider openai --model "$GPT_MODEL" --reasoning-effort none --price-in 1.25 --price-out 10 --offline
  python3 -m task1_baseline.run_llm_baseline --language "$LANGUAGE" --provider ollama --model "$SMALL_MODEL" --offline
  RUN_GPT=0
  RUN_OLLAMA=0
fi

if [ "$RUN_GPT" = "1" ]; then
  : "${OPENAI_API_KEY:?set OPENAI_API_KEY in the terminal first}"
  export OPENAI_BASE_URL="${OPENAI_BASE_URL:-https://api.openai.com/v1}"
  python3 -m task1_baseline.run_llm_baseline --language "$LANGUAGE" --provider openai --model "$GPT_MODEL" --reasoning-effort none --dry-run
  python3 -m task1_baseline.run_llm_baseline --language "$LANGUAGE" --provider openai --model "$GPT_MODEL" --reasoning-effort none --price-in 1.25 --price-out 10 --yes
elif [ "$REPLAY" != "1" ]; then
  echo "GPT step skipped (paid). Run with RUN_GPT=1 and OPENAI_API_KEY set."
fi

if [ "$RUN_OLLAMA" = "1" ]; then
  python3 -m task1_baseline.run_llm_baseline --language "$LANGUAGE" --provider ollama --model "$SMALL_MODEL"
elif [ "$REPLAY" != "1" ]; then
  echo "Ollama step skipped. Start Ollama (bash setup/setup_ollama.sh $SMALL_MODEL) and run with RUN_OLLAMA=1."
fi

python3 -m task1_baseline.summary_task1 --language "$LANGUAGE"
python3 -m task1_baseline.analyze_weaknesses --language "$LANGUAGE" > /dev/null
echo "Written: results/task1/summary.md and results/task1/weaknesses.md"
