# SPELLL, lemmatisation agentique du wolof : un dossier par livrable

Sujet 1, sous-thème 3 (morphologie / lemmatisation). Langue : wolof (UD Wolof-WTB, test caché).

```
common/          données, métriques, clients LLM (GPT-5, Ollama), cache, sandbox, suivi d'expériences
task1_baseline/  Livrable 1 : baseline GPT-5 (payé une fois) + Qwen/Ollama + analyse des faiblesses
task2_tools/     Livrable 2 : outils, validateur, magasin d'artefacts, API HTTP, serveur MCP, évaluation des outils
task3_agent/     Livrable 3 : agent ReAct (1 ou 2 étages), multi-agent, interface web
reporting/       Livrables 4 et 5 : tables générées, plans du rapport et de l'article
setup/           installation d'Ollama sans droits root
tests/           faux serveurs OpenAI/Ollama, test des transports, test des 3 modes
```

Aucune dépendance externe : bibliothèque standard Python 3.10+. Lancer toutes les commandes depuis la racine du projet.

## 0. Données (une fois)

```
bash common/download_data.sh
```

Le jeu de test est écrit dans `.hidden/wolof/` à la racine du projet (ou dans `$HIDDEN_DIR` si défini ; l'ancien emplacement `~/.spelll_hidden` est encore lu s'il existe). Aucun modèle ni agent ne le lit : il sert uniquement à l'évaluation finale. Ne le copiez pas dans `data/`.

## 1. Livrable 1 : évaluation / baseline (`bash run_task1.sh`)

Un seul script enchaîne tout : `bash run_task1.sh` (gratuit : données, baselines sans LLM sur 5 graines, résumé). Les étapes payantes ou GPU sont activées par variables : `RUN_GPT=1` (clé `OPENAI_API_KEY` dans le terminal) et `RUN_OLLAMA=1` (Ollama démarré). Exemple complet : `RUN_GPT=1 RUN_OLLAMA=1 bash run_task1.sh`. Le détail des étapes suit.

1. Baselines sans LLM : `python3 -m task1_baseline.run_nonllm_baselines --language wolof`
2. GPT-5, **une seule fois**. Toujours d'abord à blanc :
   ```
   export OPENAI_API_KEY=...        (dans le terminal uniquement)
   python3 -m task1_baseline.run_llm_baseline --language wolof --provider openai --model gpt-5.1 --reasoning-effort none --dry-run
   python3 -m task1_baseline.run_llm_baseline --language wolof --provider openai --model gpt-5.1 --reasoning-effort none --price-in 1.25 --price-out 10 --yes
   ```
   Toutes les réponses sont écrites dans `results/task1/cache_gpt-5.1.jsonl`, indexées par un hash du modèle, des paramètres et des messages. Relancer, même après un crash, ne repaie rien. `--offline` interdit tout appel. **Gardez ce fichier et partagez-le avec votre binôme.**
3. Qwen via Ollama (gratuit) : `python3 -m task1_baseline.run_llm_baseline --language wolof --provider ollama --model qwen3:8b`
4. Résumé court : `python3 -m task1_baseline.summary_task1 --language wolof` écrit `results/task1/summary.md` (score avec IC, écart apparié à l'identité, coût).
5. Variabilité du tirage des 100 paires : `--seed N --tag sN` (baselines sans LLM et LLM) écrit des résultats séparés. `--think --tag think` relance qwen3 avec raisonnement.
6. Analyse : `python3 -m task1_baseline.analyze_weaknesses --language wolof` écrit `results/task1/weaknesses.md` (résultats avec IC, taxonomie d'erreurs, structure de la tâche, table de décision « quelles sous-tâches ont besoin de décomposition agentique / persistance »). Les runs d'agents de la tâche 3 y apparaissent aussi.

Trois conditions LLM : `forms0` (formes isolées, sans exemple), `forms100` (formes isolées + 100 paires gold), `sent100` (phrases entières + 100 paires gold). forms vs sent isole l'effet du contexte ; forms0 vs forms100 isole l'effet des exemples (convention de lemme).

Coût gpt-5.1 : tarif de 1,25 $ (entrée) et 10 $ (sortie) par million de tokens. Le coût de chaque run est calculé à partir des tokens comptés par l'API et affiché à la fin (`--price-in`, `--price-out`). Plafond dur : 72 appels x 8000 tokens de sortie, environ 6 dollars.

## 2. Livrable 2 : outils et ressources

- `morphtools.py` : `ToolBox` (concordance, pairs, attested, stem_candidates, edit_scripts, run_python, validate_rules, show_rules, note, list_artefacts).
- `validator.py` : validateur de règles (score sur paires gold et dev caché, trois pistes : `rules`, `closed`, `open`).
- `artefacts.py` : magasin d'artefacts versionné (`*_vN.py`, `best_*.py`, `history.json`, `notes.md`, `closed_table.json`).
- API HTTP : `python3 -m task2_tools.tool_server --language wolof --port 8765` (GET `/tools`, POST `/call`).
- Serveur MCP (stdio, JSON-RPC) : `python3 -m task2_tools.mcp_server --language wolof`.
- Évaluation des outils sans LLM : `python3 -m task2_tools.eval_tools --language wolof` (couverture et rappel@k des candidats de lemme, avec et sans texte brut).

## 3. Livrable 3 : agent

```
python3 -m task3_agent.run_experiment --language wolof --provider ollama --model qwen3:8b --mode react
--mode react2   étage 1 : table CLOSED des mots-outils, étage 2 : règles des classes ouvertes
--mode multi    Explorateur / Codeur / Critique, artefacts partagés
--transport local|http|mcp   mêmes outils, trois façons de les appeler
```
Interface web : `python3 -m task3_agent.app` puis http://127.0.0.1:8000. Ablations : `bash run_task3_ablations.sh`.
Chaque exécution écrit `trace.jsonl` (étapes, pensée, action, observation), `diagnostics.json` (réponses illisibles), `artefacts/`, `usage.json`, `run.log`.
Pour utiliser GPT-5 comme agent (non recommandé, coûteux) : `--provider openai`.

## 4. Livrables 4 et 5

`python3 -m reporting.make_tables` produit `results/tables.md` : journal chronologique des expériences (test), trajectoires de dev par version, utilité des outils. `reporting/report_outline.md` et `reporting/paper_outline.md` indiquent quel tableau alimente quelle section.

## Docker

```
docker build -t spelll .
docker run --name spelll-t1 -e REPLAY=1 spelll bash run_task1.sh
docker cp spelll-t1:/app/results ./results_docker
docker run --rm -p 127.0.0.1:8000:8000 spelll
```

`REPLAY=1` rejoue les réponses GPT et Qwen depuis `results/task1/cache_*.jsonl`, sans clé ni GPU. Ces deux fichiers doivent être présents au moment du `docker build`. Sans `REPLAY=1`, seules les baselines sans LLM tournent. L'interface est sur http://127.0.0.1:8000 (provider `mock` sans Ollama). Pour utiliser un Ollama de la machine hôte sous Linux, ajoutez `--add-host=host.docker.internal:host-gateway` ; Ollama doit alors écouter sur une adresse accessible au conteneur.

## Évaluation

- Métrique principale : exact match du lemme contre le gold UD (minuscules), par token. Découpes : tous, lemme≠forme, formes absentes des 100 paires, classes ouverte / fermée, par UPOS.
- Intervalles de confiance : bootstrap par phrases ; différences appariées dans `analyze_weaknesses.py`.
- Métrique indépendante des conventions : F1 de conflation par paires de formes (proche des évaluations de stemmers). C'est un proxy, pas une tâche aval réelle (recherche d'information, étiquetage, analyse) : aucune n'est implémentée.
- Limite à écrire dans le rapport : le test est vu à chaque évaluation. Les décisions de conception se prennent sur le dev (trajectoires par version) ; les chiffres de test à citer sont ceux des configurations figées. Rapporter le test de toutes les variantes essayées gonfle les résultats (comparaisons multiples).

## Ce qui n'a PAS été testé

- Aucun appel réel à GPT-5, Ollama ou Qwen : tous les tests passent par de faux serveurs et un client scripté (plomberie, formats, cache, repli sur réponses invalides). Les chiffres obtenus pendant ces tests (« 94 % », « 74,7 % ») ne valent rien.
- Paramètres de l'API GPT-5 (`max_completion_tokens`, `reasoning_effort`, `response_format` json_schema, pas de `temperature`) écrits de mémoire : sur HTTP 400 à cause de `response_format`, le code se replie sur du JSON libre ; pour les autres paramètres, vérifiez la doc et corrigez `OpenAIClient` dans `common/llm.py`.
- `setup/setup_ollama.sh` : nom de l'archive Linux non vérifié (le script essaie `.tar.zst` puis `.tgz`), non exécuté. Si Datalab propose déjà Ollama ou un endpoint compatible, utilisez-le avec `OLLAMA_HOST=...`.
- Serveur MCP : protocole écrit à la main (initialize, tools/list, tools/call), testé avec le client maison, pas avec un client MCP tiers.
- Image Docker : construite et testée par `.github/workflows/docker.yml` à chaque push (vérifiez que le run est vert avant de transmettre).
- Qwen3-8B sur CPU est lent. Sans GPU, prenez `qwen3:4b` ou `qwen3:1.7b`, gardez `think` désactivé (défaut) et fixez `--num-ctx`. Ollama tronque en silence au-delà de `num_ctx`.
- Cache des runs d'agents : relancer la même configuration rejoue les réponses. Pour un nouvel échantillon, changez `--seed` ou ajoutez `--no-cache`.
## Sources des données

- UD Wolof-WTB (Cheikh Bamba Dione), licence CC BY-SA 4.0 : https://universaldependencies.org/treebanks/wo_wtb
- Wikipédia en wolof, dump du 1er novembre 2026, licence CC BY-SA : https://wo.wikipedia.org
