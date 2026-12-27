import os
from pathlib import Path

import pandas as pd
import torch
from sklearn.model_selection import train_test_split
from torch import nn

rs = 42
features = ['LIMIT_BAL'] + [f'PAY_{i}' for i in [0, 2, 3, 4, 5, 6]] + [f'PAY_AMT{i}' for i in range(1, 7)]
target = 'default.payment.next.month'


def split_data(use_batch=False):
    df = pd.read_csv('data/credit.csv')
    train, test = train_test_split(df, test_size=0.2, random_state=rs, stratify=df[target])
    train, monitoring = train_test_split(train, test_size=0.25, random_state=rs, stratify=train[target])
    reference, current = train_test_split(monitoring, test_size=0.5, random_state=rs)

    batch = os.getenv('SCORING_BATCH')
    if use_batch and batch:
        current = pd.read_csv(batch)
    return train, test, reference, current


class Scoring(nn.Module):
    def __init__(self, version):
        super().__init__()
        self.register_buffer('mean', torch.zeros(len(features)))
        self.register_buffer('std', torch.ones(len(features)))

        if version == 'A':
            self.net = nn.Sequential(nn.Linear(13, 32), nn.ReLU(), nn.Linear(32, 1))
        else:
            self.net = nn.Sequential(nn.Linear(13, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, x):
        x = (x - self.mean) / self.std
        return self.net(x).flatten().sigmoid()


def load_model(version, folder='models'):
    model = Scoring(version)
    model.load_state_dict(torch.load(Path(folder) / f'{version}.pt', weights_only=True))
    return model.eval()
