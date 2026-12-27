import csv
import json
from pathlib import Path

from prometheus_client import CollectorRegistry, Gauge, generate_latest


def quality_metrics():
    registry = CollectorRegistry()
    scores = Gauge('scoring_model_quality', 'Метрики на тестовой выборке',
                   ['stage', 'version', 'metric'], registry=registry)
    matrix = Gauge('scoring_confusion', 'Число клиентов по факту и прогнозу',
                   ['version', 'actual', 'predicted'], registry=registry)

    files = {'active': Path('models/quality.csv')}
    candidate = Path('candidates/latest.csv')
    if candidate.exists():
        files['candidate'] = candidate
        Gauge('scoring_candidate_checked_seconds', 'Когда проверили кандидатов',
              registry=registry).set(candidate.stat().st_mtime)

    for stage, path in files.items():
        with path.open() as file:
            rows = {row['model']: row for row in csv.DictReader(file)}
        for version in ['A', 'B']:
            row = rows[f'{version}.onnx']
            for metric in ['roc_auc', 'f1', 'precision', 'recall']:
                scores.labels(stage, version, metric).set(row[metric])
            if stage == 'active':
                matrix.labels(version, 0, 0).set(row['tn'])
                matrix.labels(version, 0, 1).set(row['fp'])
                matrix.labels(version, 1, 0).set(row['fn'])
                matrix.labels(version, 1, 1).set(row['tp'])

    drift = Path('candidates/drift.json')
    if drift.exists():
        report = json.loads(drift.read_text())
        Gauge('scoring_drift_share', 'Доля признаков со сдвигом', registry=registry).set(report['drift_share'])
        Gauge('scoring_drift_checked_seconds', 'Когда проверили дрифт', registry=registry).set(drift.stat().st_mtime)
        auc = Gauge('scoring_drift_auc', 'ROC-AUC на двух выборках', ['version', 'sample'], registry=registry)
        gap = Gauge('scoring_calibration_change', 'Изменение калибровки', ['version'], registry=registry)
        for version in ['A', 'B']:
            auc.labels(version, 'reference').set(report[version]['auc_reference'])
            auc.labels(version, 'current').set(report[version]['auc_current'])
            gap.labels(version).set(report[version]['calibration_change'])

        daily = Gauge('scoring_daily', 'Метрики по дням', ['day', 'version', 'metric', 'source'], registry=registry)
        for day, batch in report.get('history', {}).items():
            source = report['source']
            daily.labels(day, 'Все', 'rows', source).set(batch['rows'])
            daily.labels(day, 'Все', 'drift_share', source).set(batch['drift_share'])
            for version in ['A', 'B']:
                row = batch[version]
                for metric in ['auc_current', 'f1', 'precision', 'recall', 'calibration_change']:
                    daily.labels(day, version, metric, source).set(row[metric])
                daily.labels(day, version, 'auc_change', source).set(row['auc_current'] - row['auc_reference'])

    return generate_latest(registry)
