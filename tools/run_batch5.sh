#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
PY="$PWD/work/werkzeug-2718/.venv/bin/python"
for t in werkzeug-3218 werkzeug-3148 werkzeug-3136 werkzeug-3110; do
  echo "=== $(date +%H:%M:%S) $t" | tee -a logs/batch5.log
  python3 -u tools/run_agent.py "data/tasks/$t.json" --max-steps 28 --work "work/$t" --python "$PY" >> "logs/$t.log" 2>&1
  grep -E "resolved=" "logs/$t.log" | tail -1 | tee -a logs/batch5.log
done
echo "=== DONE $(date +%H:%M:%S)" | tee -a logs/batch5.log
