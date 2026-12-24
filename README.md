# Agentic lemmatization for a low-resource language: Wolof

AI Agents course project from M2 Computational Linguistics, Université Paris Cité (https://github.com/Dinarque/AI_Agents_Paris_Cite): topic 1, theme 3 (morphology, inflection, lemmatization). Data: UD Wolof-WTB.

```
common/          data, metrics, LLM clients (OpenAI, Ollama), cache, sandbox, experiment tracking
task1_baseline/  Deliverable 1: non-LLM and LLM baselines, error analysis
task2_tools/     Deliverable 2: tools, validator, artefact store, HTTP API, MCP server, tool evaluation
task3_agent/     Deliverable 3: ReAct agent (1 or 2 stages), multi-agent, web interface
reporting/       Deliverables 4 and 5: generated tables, report and paper outlines
setup/           Ollama installation without root access
tests/           fake OpenAI and Ollama servers, transport tests, tests of the 3 agent modes
```

Python 3.10+ standard library only. `setup/setup_ollama.sh` may install `zstandard` to unpack Ollama. Run every command from the project root.

## 0. Data

```
bash common/download_data.sh
```

The test set is written to `.hidden/wolof/` (or `$HIDDEN_DIR`). It is used for evaluation only: no annotated test lemma is shown to a model or an agent. Do not copy it into `data/`.

## 1. Deliverable 1: baselines

```
bash run_task1.sh
```

This runs the data download, the non-LLM baselines on 5 seeds and the summary, at no cost. LLM steps are enabled with variables:

| Variable | Effect |
|---|---|
| `REPLAY=1` | replays GPT and Qwen answers from `results/task1/cache_*.jsonl`, with no key and no GPU |
| `RUN_GPT=1` | calls GPT-5.1 (paid, needs `OPENAI_API_KEY`) |
| `RUN_OLLAMA=1` | calls Qwen3 8B (Ollama must be running) |

To run the models:

```
export OPENAI_BASE_URL=https://api.openai.com/v1
read -rs OPENAI_API_KEY && export OPENAI_API_KEY
bash setup/setup_ollama.sh qwen3:8b
RUN_GPT=1 RUN_OLLAMA=1 bash run_task1.sh
```

`OPENAI_BASE_URL` matters on platforms that preset it to their own gateway, such as SSP Cloud Onyxia.

Three LLM conditions:

- `forms0`: isolated forms, no example
- `forms100`: isolated forms and 100 gold (form, lemma) pairs
- `sent100`: whole sentences and the 100 pairs

Outputs are `results/task1/summary.md` (scores with confidence intervals, paired difference with identity, cost) and `results/task1/weaknesses.md`.

Error analysis on the development set, used to design the agent:

```
python3 -m task1_baseline.dev_eval --provider openai --model gpt-5.1
python3 -m task1_baseline.dev_eval --provider ollama --model qwen3:8b
```

It writes `results/task1_dev/analysis_<model>.md`. Add `--offline` to replay from the cache.

Every LLM answer is cached under a hash of the model, parameters and messages, so a rerun costs nothing.

## 2. Deliverable 2: resources and tools

```
bash run_task2.sh
```

This downloads the Wolof Wikipedia dump of 2026-11-01 if `data/wolof/external.json` is missing, then evaluates the lemma candidate tool with and without it. Set `WIKI_DUMP_URL` to use another dump. Wikimedia eventually removes old dumps.

- `morphtools.py`: `ToolBox` with 10 tools (concordance, pairs, attested, stem_candidates, edit_scripts, run_python, validate_rules, show_rules, note, list_artefacts)
- `validator.py`: scores rules on the visible gold pairs and on the held-out ones (70/30 split of the 100 pairs, no development label), with three tracks (`rules`, `closed`, `open`)
- `artefacts.py`: versioned artefact store (`*_vN.py`, `best_*.py`, `history.json`, `notes.md`, `closed_table.json`)
- HTTP API: `python3 -m task2_tools.tool_server --language wolof --port 8765` (GET `/tools`, POST `/call`)
- MCP server (stdio, JSON-RPC): `python3 -m task2_tools.mcp_server --language wolof`

Set `EXTERNAL_RAW=1` to add the Wikipedia sentences to the raw text seen by the tools.

## 3. Deliverable 3: agent

```
python3 -m task3_agent.run_experiment --language wolof --provider ollama --model qwen3:8b --mode react
```

| Option | Meaning |
|---|---|
| `--mode react` | single ReAct loop |
| `--mode react2` | stage 1 builds a closed-class table, stage 2 writes open-class rules |
| `--mode multi` | Explorer, Coder and Critic with shared artefacts |
| `--transport local\|http\|mcp` | three ways to call the same tools |
| `--provider openai` | GPT as the agent model (paid) |
| `--reasoning-effort none\|medium` | reasoning effort of the OpenAI model |
| `--think` | enables reasoning for Qwen3 (disabled by default, not used in the reported runs) |
| `--steps 30` | step budget (default 15, the reported runs use 30) |
| `--holdout 30` | pairs hidden from the agent and used to select the best version |
| `--split dev\|test` | evaluation split (default `dev`) |
| `--label NAME` | name of the run |

Each run writes `trace.jsonl` (step, thought, action, observation), `diagnostics.json` (unreadable answers), `artefacts/`, `usage.json` and `run.log`. Agent runs are cached too: change `--seed` or add `--no-cache` for a new sample.

Web interface: `python3 -m task3_agent.app`, then http://127.0.0.1:8000. Ablations: `bash run_task3_ablations.sh`.

## 4. Deliverables 4 and 5

`python3 -m reporting.make_tables` writes `results/tables.md`. `reporting/report_outline.md` and `reporting/paper_outline.md` map each table to a section.

## Docker

```
docker build -t spelll .
docker run --name spelll-t1 -e REPLAY=1 spelll bash run_task1.sh
docker cp spelll-t1:/app/results ./results_docker
docker run --rm -p 127.0.0.1:8000:8000 spelll
```

Both cache files must be in `results/task1/` at build time for `REPLAY=1`. Without it, only the non-LLM baselines run. The web interface works with the `mock` provider when no Ollama is available. To reach an Ollama running on a Linux host, add `--add-host=host.docker.internal:host-gateway`; Ollama must listen on an address the container can reach.

## Evaluation

- Main metric: per-token exact match of the lowercased lemma against UD gold. Breakdowns: all, lemma different from form, forms unseen in the 100 pairs, open and closed classes, UPOS.
- Confidence intervals: sentence bootstrap. Paired differences are in `analyze_weaknesses.py`.
- Convention-independent metric: F1 on conflation of form pairs. It is a proxy: no downstream task is implemented.
- Test outputs were inspected in a first analysis. Design decisions are made on the development set only, and reported test figures should come from frozen configurations.
- The agent only uses the same 100 pairs as the baselines: 70 visible and 30 held out for version selection. Development labels are only used for the final evaluation of a run.
- The code written by the model runs in a subprocess with a timeout and a minimal environment. This is not a real isolation: it can still access files and the network.

## Status

Run on SSP Cloud Onyxia (NVIDIA A2 GPU) with real services:

- GPT-5.1 and Qwen3 8B baselines, on test and development
- `setup/setup_ollama.sh`
- Wikipedia download and tool evaluation
- HTTP tool server startup and `/tools`
- agent runs (`react`, `react2`, `multi`) and web interface
- MCP server with the official inspector client (`docs/mcp_check.txt`)
- Docker image build and reproduction (`.github/workflows/docker.yml`)

## Data sources

- UD Wolof-WTB (Cheikh Bamba Dione), CC BY-SA 4.0: https://universaldependencies.org/treebanks/wo_wtb
- Wolof Wikipedia, dump of 2026-11-01, CC BY-SA: https://wo.wikipedia.org

## Reproduce the reported results

No API key, GPU or Ollama is needed: LLM replies are replayed from the committed caches. Network access is needed at build time to download UD Wolof-WTB.

    docker build -t spelll .
    docker run --name spelll-run spelll bash reproduce.sh
    docker cp spelll-run:/app/results ./results_docker

## AI Usage 
Anthropic Sonnet 5.6 was used to help with the code
