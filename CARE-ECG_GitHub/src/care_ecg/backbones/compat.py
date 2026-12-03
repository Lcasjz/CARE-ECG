"""Minimal PyTorch equivalents of the fastai-v1 helpers used by the backbone."""
from typing import Collection, List, Optional, Union
from torch import nn
Floats = Union[float, List[float]]
def listify(x):
    return list(x) if isinstance(x, (list, tuple)) else ([] if x is None else [x])
class Flatten(nn.Module):
    def forward(self, x):
        return x.reshape(x.size(0), -1)


class Lambda(nn.Module):
    def __init__(self, func):
        super().__init__()
        self.func = func

    def forward(self, x):
        return self.func(x)


def bn_drop_lin(n_in, n_out, bn=True, p=0., actn=None):
    layers = [nn.BatchNorm1d(n_in)] if bn else []
    if p:
        layers.append(nn.Dropout(p))
    layers.append(nn.Linear(n_in, n_out, bias=not bn))
    if actn is not None:
        layers.append(actn)
    return layers


