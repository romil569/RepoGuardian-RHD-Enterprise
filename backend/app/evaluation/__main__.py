import json

from app.evaluation.runner import run_evaluation

print(json.dumps(run_evaluation(), indent=2, default=str))
