import json
import os
from hashlib import sha256
from time import perf_counter

import numpy as np
import onnxruntime as ort
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from scripts.quality import quality_metrics

app = FastAPI(title='Кредитный скоринг')
salt = os.getenv('AB_SALT', 'local')
b_percent = int(os.getenv('B_PERCENT', '20'))

options = ort.SessionOptions()
options.intra_op_num_threads = 1
models = {}
for version in ['A', 'B']:
    models[version] = ort.InferenceSession(f'models/{version}.onnx', options, providers=['CPUExecutionProvider'])

predictions = Counter('scoring_predictions_total', 'Количество прогнозов', ['version', 'decision'])
latency = Histogram('scoring_request_seconds', 'Время расчета прогноза', ['version'],
                    buckets=[0.00005, 0.0001, 0.0005, 0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1])


class Client(BaseModel):
    client_id: int
    limit_bal: int = Field(gt=0)
    status: list[int] = Field(min_length=6, max_length=6)
    payments: list[int] = Field(min_length=6, max_length=6)


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.get('/metrics')
def metrics():
    return Response(generate_latest() + quality_metrics(), media_type=CONTENT_TYPE_LATEST)


@app.post('/predict')
def predict(client: Client):
    start = perf_counter()
    key = f'{salt}:{client.client_id}'.encode()
    group = int(sha256(key).hexdigest(), 16) % 100
    version = 'B' if group < b_percent else 'A'

    x = np.array([[client.limit_bal, *client.status, *client.payments]], dtype='float32')
    prob = models[version].run(None, {'features': x})[0].item()
    decision = int(prob >= 0.5)

    seconds = perf_counter() - start
    predictions.labels(version, str(decision)).inc()
    latency.labels(version).observe(seconds)
    print(json.dumps({'version': version, 'decision': decision, 'latency_ms': round(seconds * 1000, 4)}), flush=True)
    return {'version': version, 'probability': prob, 'decision': decision}
