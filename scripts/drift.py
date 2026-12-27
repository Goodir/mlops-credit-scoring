import json
import os
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score

from model import features, split_data, target


def demo_batch(df, day):
    rng = np.random.default_rng(day.toordinal())
    batch = df.sample(n=rng.integers(1400, 2401), random_state=rng)

    # Раз в две недели на несколько дней меняю платежи и долю дефолтов
    phase = day.toordinal() % 14
    level = max(0, 4 - min(phase, 14 - phase))
    payments = [f'PAY_AMT{i}' for i in range(1, 7)]
    batch.loc[rng.random(len(batch)) < level * 0.1, payments] += 10000
    batch.loc[rng.random(len(batch)) < level * 0.03, target] = 1
    return batch


def metrics(model, df):
    x = df[features].to_numpy(dtype='float32')
    prob = model.run(None, {'features': x})[0]
    y = df[target]
    decision = prob >= 0.5
    scores = {
        'roc_auc': roc_auc_score(y, prob),
        'f1': round(f1_score(y, decision), 4),
        'precision': round(precision_score(y, decision, zero_division=0), 4),
        'recall': round(recall_score(y, decision), 4)
    }
    groups = pd.cut(prob, [0, 0.1, 0.2, 0.3, 0.5, 1], include_lowest=True)
    errors = (y - prob).groupby(groups, observed=True).agg(['mean', 'size'])
    return scores, errors


def check_batch(current, save_html=False):
    report = Report([DataDriftPreset(drift_share=0.3)]).run(current[features], reference[features])
    if save_html:
        report.save_html(str(reports / 'evidently.html'))
    share = report.dict()['metrics'][0]['value']['share']
    result = {'rows': len(current), 'drift_share': share, 'data_drift': share >= 0.3}

    for version, model in models.items():
        baseline, ref = reference_metrics[version]
        scores, new = metrics(model, current)
        weights = np.minimum(ref['size'], new['size'])
        change = (new['mean'] - ref['mean']).abs()
        gap = (change * weights).sum() / weights.sum()

        result[version] = {
            'auc_reference': round(baseline['roc_auc'], 4), 'auc_current': round(scores['roc_auc'], 4),
            'performance_decay': bool(baseline['roc_auc'] - scores['roc_auc'] >= 0.03),
            'calibration_change': round(gap, 4), 'possible_concept_drift': bool(gap >= 0.05),
            'f1': scores['f1'], 'precision': scores['precision'], 'recall': scores['recall']
        }
    return result


_, _, reference, current = split_data(use_batch=True)
options = ort.SessionOptions()
options.intra_op_num_threads = 1
models = {v: ort.InferenceSession(f'models/{v}.onnx', options, providers=['CPUExecutionProvider']) for v in ['A', 'B']}
reference_metrics = {v: metrics(model, reference) for v, model in models.items()}
reports = Path('reports')
reports.mkdir(exist_ok=True)

day = date.fromisoformat(os.getenv('SCORING_DAY', date.today().isoformat()))
source = 'csv' if os.getenv('SCORING_BATCH') else 'demo'
previous = Path('candidates/drift.json')
history = {}
if previous.exists():
    last = json.loads(previous.read_text())
    if last.get('source') == source:
        history = last['history']

# Восстанавливаю пропущенные дни только для имитации
daily = {}
for offset in range(13, 0, -1):
    past = day - timedelta(days=offset)
    key = past.isoformat()
    if key in history:
        daily[key] = history[key]
    elif source == 'demo':
        daily[key] = check_batch(demo_batch(current, past))

if source == 'demo':
    current = demo_batch(current, day)

result = check_batch(current, save_html=True)
daily[day.isoformat()] = result
batch = current[features + [target]].to_csv(index=False)
(reports / 'current.csv').write_text(batch)
summary = {'batch': sha256(batch.encode()).hexdigest()[:16], 'source': source, **result}
print(json.dumps(summary, indent=2))
summary['history'] = daily
(reports / 'drift.json').write_text(json.dumps(summary, indent=2) + '\n')
