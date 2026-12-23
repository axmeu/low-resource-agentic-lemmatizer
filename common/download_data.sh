#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
UD_REF="${UD_REF:-462aec544eb8fda8af3fc33e861fd2f812968d1c}"
mkdir -p raw/wolof
for split in train dev test; do
  python3 -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' \
    "https://raw.githubusercontent.com/UniversalDependencies/UD_Wolof-WTB/$UD_REF/wo_wtb-ud-${split}.conllu" \
    "raw/wolof/wo_wtb-ud-${split}.conllu"
done
python3 -m common.prepare_data --language wolof --description "Wolof word forms (Niger-Congo, Senegal)" \
  --train raw/wolof/wo_wtb-ud-train.conllu --dev raw/wolof/wo_wtb-ud-dev.conllu --test raw/wolof/wo_wtb-ud-test.conllu
