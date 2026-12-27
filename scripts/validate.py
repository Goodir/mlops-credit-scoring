import argparse
import sys
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import pandas as pd
import torch
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score

from model import features, load_model, split_data, target

parser = argparse.ArgumentParser()
parser.add_argument('--models', type=Path, default=Path('models'))
folder = parser.parse_args().models

_, test, _, _ = split_data()
x = test[features].to_numpy(dtype='float32')
y = test[target]
rows = []

for version in ['A', 'B']:
    model = load_model(version, folder)
    with torch.inference_mode():
        original = model(torch.from_numpy(x)).numpy()

    predictions = {f'{version}.pt': original}
    for path in sorted(folder.glob(f'{version}*.onnx')):
        onnx.checker.check_model(path)
        session = ort.InferenceSession(str(path), providers=['CPUExecutionProvider'])
        # Для динамической квантизации результат зависит от размера батча
        predictions[path.name] = np.array([session.run(None, {'features': row[None, :]})[0][0] for row in x])

    for name, prob in predictions.items():
        decision = prob >= 0.5
        tn, fp, fn, tp = confusion_matrix(y, decision, labels=[0, 1]).ravel()
        rows.append({
            'model': name, 'bytes': (folder / name).stat().st_size,
            'roc_auc': roc_auc_score(y, prob), 'f1': f1_score(y, decision),
            'precision': precision_score(y, decision, zero_division=0), 'recall': recall_score(y, decision),
            'tn': tn, 'fp': fp, 'fn': fn, 'tp': tp,
            'max_diff': np.abs(prob - original).max(),
            'changed': (decision != (original >= 0.5)).sum()
        })

result = pd.DataFrame(rows).set_index('model')
print(result)
# Для INT8 отдельно смотрю, насколько изменились вероятности и классы
diff = result.loc[['A.onnx', 'B.onnx'], 'max_diff']
if not (diff <= 0.00001).all():
    sys.exit(1)

result.to_csv(folder / 'quality.csv')
