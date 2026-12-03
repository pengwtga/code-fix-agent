#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
mkdir -p work logs
for t in flask-5917 werkzeug-2718 werkzeug-2753 werkzeug-2763 werkzeug-2860 werkzeug-2882 werkzeug-2986 werkzeug-3215; do
  echo "=== $(date +%H:%M:%S) $t" | tee -a logs/batch.log
  python3 -u tools/prepare_env.py "data/tasks/$t.json" --work "work/$t" >> "logs/$t.log" 2>&1
  if [ $? -ne 0 ]; then echo "PREP_FAIL $t" | tee -a logs/batch.log; continue; fi
  python3 -u tools/run_agent.py "data/tasks/$t.json" --max-steps 18 --work "work/$t" >> "logs/$t.log" 2>&1
  tail -3 "logs/$t.log" | tee -a logs/batch.log
done
echo "=== ALL DONE $(date +%H:%M:%S)" | tee -a logs/batch.log
