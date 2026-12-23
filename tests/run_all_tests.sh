#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m py_compile common/*.py task1_baseline/*.py task2_tools/*.py task3_agent/*.py reporting/*.py
python3 -m tests.test_tools_transport
for mode in react react2 multi; do
  python3 -m task3_agent.run_experiment --language wolof --provider mock --mode "$mode" --n-boot 50 --label test_mock_$mode | tail -3
done
