import json
import os
from datetime import datetime, timezone
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param, task

root = Path(os.getenv('SCORING_DIR', Path(__file__).resolve().parents[1]))
python = os.getenv('SCORING_PYTHON', '.venv/bin/python')
day = '{{ dag_run.run_after | ds }}'
folder = f'candidates/{day}'

with DAG('scoring_retrain', schedule='0 3 * * *', start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
         catchup=False, max_active_runs=1,
         params={'train_now': Param(False, type='boolean', title='Переобучить модели сразу')}) as dag:

    drift = BashOperator(
        task_id='drift', cwd=str(root),
        bash_command=f'SCORING_DAY={day} "{python}" scripts/drift.py && mkdir -p candidates && '
                     'cp reports/drift.json candidates/drift.tmp && mv candidates/drift.tmp candidates/drift.json'
    )

    @task.short_circuit
    def need_training(date, params=None):
        if params['train_now'] or date.endswith('-01'):
            return True

        report = json.loads((root / 'reports/drift.json').read_text())
        decay = any(report[v]['performance_decay'] or report[v]['possible_concept_drift'] for v in ['A', 'B'])
        trigger = report['rows'] >= 5000 or report['data_drift'] or decay

        previous = (root / 'candidates').glob('*/drift.json')
        return trigger and not any(json.loads(path.read_text())['batch'] == report['batch'] for path in previous)

    train = BashOperator(
        task_id='train', cwd=str(root),
        bash_command=f'SCORING_BATCH=reports/current.csv "{python}" scripts/train.py --add-current --output {folder}'
    )

    validate = BashOperator(
        task_id='validate', cwd=str(root),
        bash_command=f'"{python}" scripts/validate.py --models {folder} && cp reports/drift.json {folder}/ && '
                     f'cp {folder}/quality.csv candidates/latest.tmp && mv candidates/latest.tmp candidates/latest.csv'
    )

    drift >> need_training(day) >> train >> validate
