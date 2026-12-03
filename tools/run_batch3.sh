#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
mkdir -p work logs
PY="$PWD/work/werkzeug-2718/.venv/bin/python"
for t in werkzeug-3129 werkzeug-2986 werkzeug-2718 werkzeug-2753 werkzeug-2763 werkzeug-2860 werkzeug-2882 werkzeug-3215; do
  echo "=== $(date +%H:%M:%S) $t" | tee -a logs/batch3.log
  python3 -u tools/run_agent.py "data/tasks/$t.json" --max-steps 25 --work "work/$t" --python "$PY" >> "logs/$t-v2.log" 2>&1
  grep -E "^-- eval|^== summary|resolved=" "logs/$t-v2.log" | tail -2 | tee -a logs/batch3.log
done
echo "=== DONE $(date +%H:%M:%S)" | tee -a logs/batch3.log
