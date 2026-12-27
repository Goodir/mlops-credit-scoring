import argparse
from pathlib import Path

import pandas as pd
import torch
from onnxruntime.quantization import quantize_dynamic, QuantType
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from model import Scoring, features, rs, split_data, target

parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, default=Path('models'))
parser.add_argument('--add-current', action='store_true')
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)

train, _, _, current = split_data(use_batch=args.add_current)
if args.add_current:
    train = pd.concat([train, current])

x_train = torch.tensor(train[features].values, dtype=torch.float32)
y_train = torch.tensor(train[target].values, dtype=torch.float32)
loader = DataLoader(TensorDataset(x_train, y_train), batch_size=256, shuffle=True)

torch.set_num_threads(1)
torch.manual_seed(rs)
loss_fn = nn.BCELoss()
mean = x_train.mean(0)
std = x_train.std(0)

for version in ['A', 'B']:
    print('Обучаю модель', version, 'на', len(train), 'строках')
    model = Scoring(version)
    model.mean = mean
    model.std = std
    optimizer = torch.optim.Adam(model.parameters(), lr=0.003)

    for epoch in range(20):
        for x, y in loader:
            optimizer.zero_grad()
            loss = loss_fn(model(x), y)
            loss.backward()
            optimizer.step()

    model.eval()
    torch.save(model.state_dict(), args.output / f'{version}.pt')
    torch.onnx.export(
        model, x_train[:1], args.output / f'{version}.onnx', dynamo=False, opset_version=17,
        input_names=['features'], output_names=['probability'],
        dynamic_axes={'features': {0: 'batch'}, 'probability': {0: 'batch'}}
    )

quantize_dynamic(args.output / 'B.onnx', args.output / 'B_int8.onnx', weight_type=QuantType.QInt8)
