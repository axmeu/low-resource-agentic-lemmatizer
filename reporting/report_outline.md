# Rapport de groupe (~10 pages), à remplir tâche après tâche

## Après la tâche 1
- Cadre : tâche, données (UD Wolof-WTB, 100 paires gold, 300 phrases brutes, dev 200 paires, test caché de 470 phrases), métriques et leurs limites.
- Résultats : tableau 1 de `results/task1/weaknesses.md` (identity, lookup, règles, supervisé en borne haute, GPT-5 x3 conditions, Qwen x3 conditions).
- Faiblesses : sections 3 à 5 (taxonomie d'erreurs, UPOS, erreurs fréquentes, cohérence inter-contextes).
- Décision : section 6 (quelles sous-tâches justifient une décomposition ou une persistance), chaque ligne étayée par un chiffre.

## Après la tâche 2
- Conception des outils : liste, apport de chacun, API HTTP / MCP.
- Utilité mesurée sans LLM : `results/task2/tool_utility.json` (rappel@k, effet du texte brut). n≈30 par graine : le dire.
- Ressources : texte brut utilisé, vocabulaire.

## Après la tâche 3
- Architecture : ReAct, 2 étages, multi-agent ; boucle, critères d'arrêt, compaction du contexte.
- Itérations : `results/tables.md` (journal chronologique, trajectoires de dev par version). Une ligne par décision de conception : changement, motif, effet sur le dev.
- Ablations : texte brut 0 vs all, feedback score vs errors, 1 vs 2 étages, solo vs multi, Qwen 4B vs 8B.
- Analyse qualitative : lire `artefacts/rules.py`, `closed_table.json`, `notes.md` et quelques `trace.jsonl` ; citer des règles apprises et des erreurs restantes.
- Coût et temps : `usage.json`.

## Fin
- Limites : test vu à chaque évaluation, pas de tâche aval réelle, n faible pour le dev, une seule langue.
