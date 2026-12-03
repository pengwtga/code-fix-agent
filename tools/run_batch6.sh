#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
WZ="$PWD/work/werkzeug-2718/.venv/bin/python"
FL="$PWD/work/env-flask/bin/python"
for t in flask-6096 werkzeug-2559 werkzeug-2338; do
  if [ "$t" = "flask-6096" ]; then PY="$FL"; else PY="$WZ"; fi
  echo "=== $(date +%H:%M:%S) $t" | tee -a logs/batch6.log
  python3 -u tools/run_agent.py "data/tasks/$t.json" --max-steps 28 --work "work/$t" --python "$PY" >> "logs/$t.log" 2>&1
  grep -E "resolved=" "logs/$t.log" | tail -1 | tee -a logs/batch6.log
done
echo "=== DONE $(date +%H:%M:%S)" | tee -a logs/batch6.log
