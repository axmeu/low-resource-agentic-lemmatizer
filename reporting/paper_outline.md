# Article (6 à 10 pages)

1. Introduction : lemmatisation de langues peu dotées ; question de recherche : un agent qui écrit et valide du code de règles rivalise-t-il avec un LLM appelé token par token, à coût d'inférence nul une fois les règles produites ?
2. État de l'art et problème : lemmatisation par LLM few-shot (LoResLM), approches hybrides lexique + règles (EvaCun 2025, BabyLemmatizer), stemming. Ne citer que des travaux relus.
3. Agent : outils, validateur, artefacts persistants, modes ReAct / 2 étages / multi-agent.
4. Évaluation : protocole (graines, dev, test caché), métriques, baselines (tableau de la tâche 1), résultats agentiques avec IC, ablations.
5. Discussion : où l'agent aide (classe fermée, règles de suffixes), où il échoue, coût, convention de lemme, limites.
6. Travaux futurs : tâche aval, autres langues, Wiktionnaire, graphes de connaissances linguistiques.
