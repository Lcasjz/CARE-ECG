"""CARE-ECG with variable diagnostic heads and the retained structural controls.

State-dict names and initialization order match the research implementation.
Gate order in code: beat, rhythm, voltage, zero-correction.
Normalization buffers must use training-derived lead statistics for real inference.
"""
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from .backbones.inception1d import inception1d

class ClassPool(nn.Module):
 def __init__(self,width):
  super().__init__();self.query=nn.Parameter(torch.randn(5,width)*.02)
  self.project=nn.Linear(width,width,bias=False)
 def forward(self,tokens,valid=None):
  scores=torch.einsum('kd,bnd->bkn',self.query,self.project(tokens))/math.sqrt(tokens.shape[-1])
  if valid is not None:scores=scores.masked_fill(~valid[:,None,:],-1e4)
  weights=scores.softmax(-1)
  if valid is not None:
   weights=weights*valid[:,None,:]
   weights=weights/weights.sum(-1,keepdim=True).clamp_min(1e-6)
  return torch.einsum('bkn,bnd->bkd',weights,tokens),weights



class _EvidenceBase(nn.Module):
 def __init__(self,mode='evidence_class',mean=None,std=None):
  super().__init__()
  self.mode=mode
  original=inception1d(input_channels=12,num_classes=5,lin_ftrs_head=[128],ps_head=.5)
  self.backbone=original.layers[0];self.base_head=original.layers[1]
  if mode=='inception_control':return
  norm={'mean':np.zeros(12,dtype=np.float32) if mean is None else mean,
        'std':np.ones(12,dtype=np.float32) if std is None else std}
  self.register_buffer('mean',torch.tensor(norm['mean'],dtype=torch.float32).view(1,12,1))
  self.register_buffer('std',torch.tensor(norm['std'],dtype=torch.float32).view(1,12,1))
  self.beat_encoder=nn.Sequential(nn.Conv1d(12,32,7,padding=3,bias=False),nn.BatchNorm1d(32),nn.GELU(),
      nn.Conv1d(32,64,5,stride=2,padding=2,bias=False),nn.BatchNorm1d(64),nn.GELU(),
      nn.Conv1d(64,64,3,stride=2,padding=1,bias=False),nn.BatchNorm1d(64),nn.GELU())
  self.beat_projection=nn.Sequential(nn.Linear(128+24,128),nn.GELU(),nn.Dropout(.2))
  self.rhythm_encoder=nn.GRU(128,64,batch_first=True,bidirectional=True)
  self.voltage_encoder=nn.Sequential(nn.Linear(48,128),nn.GELU(),nn.Dropout(.2),nn.Linear(128,128),nn.GELU())
  self.beat_pool=ClassPool(128);self.rhythm_pool=ClassPool(128)
  self.voltage_class=nn.Parameter(torch.randn(5,128)*.02)
  self.expert_weights=nn.Parameter(torch.randn(3,5,128)/math.sqrt(128))
  self.expert_bias=nn.Parameter(torch.zeros(3,5))
  self.class_embedding=nn.Parameter(torch.randn(5,24)*.02)
  self.router=nn.Sequential(nn.Linear(128*3+24+2,96),nn.GELU(),nn.Dropout(.2),nn.Linear(96,4))
  self.residual_scale=nn.Parameter(torch.full((5,),.1))


class _IntervalCARE(_EvidenceBase):
 def __init__(self,mode='care_interval',mean=None,std=None):
  super().__init__('inception_control' if mode=='inception_control' else 'evidence_class',mean,std)
  self.variant=mode
  if mode in ['care_v1','inception_control']:return
  # Local preceding/following RR intervals, their masks, and relative time.
  self.interval_projection=nn.Sequential(nn.Linear(5,64),nn.GELU(),nn.Linear(64,128))
  self.expert_norms=nn.ModuleList([nn.LayerNorm(128) for _ in range(3)])
  # Context contains normalized evidence and detached base prediction strength.
  self.router=nn.Sequential(nn.Linear(128*3+24+2+5,96),nn.GELU(),nn.Dropout(.2),nn.Linear(96,4))


VARIANTS = ['full', 'backbone', 'no_beat', 'no_rhythm', 'no_explicit_voltage',
            'no_interval', 'shared_gate', 'generic_capacity']


class StudyCARE(_IntervalCARE):
    def __init__(self, variant='full', classes=5, mean=None, std=None):
        assert variant in VARIANTS
        super().__init__('inception_control' if variant == 'backbone' else 'care_interval',mean,std)
        self.ablation = variant
        self.nclasses = classes
        if classes != 5:
            old_linear = self.base_head[-1]
            assert isinstance(old_linear, nn.Linear)
            self.base_head[-1] = nn.Linear(old_linear.in_features, classes)
            if variant != 'backbone':
                self.beat_pool.query = nn.Parameter(torch.randn(classes, 128)*.02)
                self.rhythm_pool.query = nn.Parameter(torch.randn(classes, 128)*.02)
                self.voltage_class = nn.Parameter(torch.randn(classes, 128)*.02)
                self.expert_weights = nn.Parameter(torch.randn(3, classes, 128)/math.sqrt(128))
                self.expert_bias = nn.Parameter(torch.zeros(3, classes))
                self.class_embedding = nn.Parameter(torch.randn(classes, 24)*.02)
                self.residual_scale = nn.Parameter(torch.full((classes,), .1))
                self.router[0] = nn.Linear(128*3+24+2+classes, 96)
        if variant == 'backbone':
            return
        if mean is not None:
            self.mean.copy_(torch.as_tensor(mean).view(1, 12, 1))
            self.std.copy_(torch.as_tensor(std).view(1, 12, 1))
        remove = {
            'no_beat': ['beat_encoder', 'beat_projection', 'beat_pool', 'interval_projection'],
            'no_rhythm': ['rhythm_encoder', 'rhythm_pool'],
            'no_explicit_voltage': ['voltage_encoder'],
            'no_interval': ['interval_projection'],
            'generic_capacity': ['beat_encoder', 'beat_projection', 'beat_pool', 'interval_projection',
                                 'rhythm_encoder', 'rhythm_pool', 'voltage_encoder'],
        }.get(variant, [])
        removed_params = sum(sum(p.numel() for p in getattr(self, name).parameters()) for name in remove)
        for name in remove:
            delattr(self, name)
        if variant == 'generic_capacity':
            # (256+1)*h + (h+1)*384, closest integer width without dummy parameters.
            width = max(1, round((removed_params-384)/641))
            self.generic = nn.Sequential(nn.Linear(256, width), nn.GELU(), nn.Dropout(.2),
                                         nn.Linear(width, 384), nn.GELU())

    def forward(self, x, peaks=None, beat_valid=None, return_aux=False):
        features = self.backbone(x)
        base = self.base_head(features)
        if self.ablation == 'backbone':
            return (base, {'base_logits': base}) if return_aux else base
        b, k = len(x), self.nclasses
        if peaks is None:
            peaks = torch.zeros(b, 24, device=x.device, dtype=torch.long)
            beat_valid = torch.zeros_like(peaks, dtype=torch.bool)
        peaks = peaks.masked_fill(~beat_valid, 0)
        beat_h = features.new_zeros(b, k, 128)
        rhythm_h = torch.zeros_like(beat_h)
        voltage_h = torch.zeros_like(beat_h)
        has_beats = beat_valid.sum(1) >= 2
        active = torch.ones(b, 3, device=x.device, dtype=torch.bool)
        active[:, 0] = has_beats
        if self.ablation == 'generic_capacity':
            pooled = torch.cat((features.mean(-1), features.amax(-1)), -1)
            general = self.generic(pooled).reshape(b, 3, 128)
            beat_h, rhythm_h, voltage_h = [general[:, i, None, :].expand(-1, k, -1) for i in range(3)]
            active[:, 0] = True
        else:
            if self.ablation != 'no_beat':
                pair = beat_valid[:, 1:] & beat_valid[:, :-1]
                gap = ((peaks[:, 1:]-peaks[:, :-1]).float()/100).clamp(0, 3)*pair
                interval = torch.stack((F.pad(gap, (1, 0)), F.pad(gap, (0, 1)),
                                        F.pad(pair, (1, 0)).float(), F.pad(pair, (0, 1)).float(),
                                        peaks.float()/1000), -1)*beat_valid[:, :, None]
                locations = (peaks[:, :, None]+torch.arange(-30, 50, device=x.device)).clamp(0, 999)
                flat = x.gather(2, locations.reshape(b, 1, -1).expand(-1, 12, -1)).reshape(b, 12, 24, 80).permute(0, 2, 1, 3).reshape(b*24, 12, 80)
                observed = beat_valid.reshape(-1).nonzero(as_tuple=False).squeeze(1)
                embedding = features.new_zeros(b*24, 128)
                if len(observed):
                    wave = self.beat_encoder(flat.index_select(0, observed))
                    pooled = torch.cat((wave.mean(-1), wave.amax(-1)), -1)
                    raw = flat.index_select(0, observed).float()*self.std+self.mean
                    voltage = torch.cat((torch.log1p(raw.std(-1, unbiased=False)),
                                         torch.log1p(raw.amax(-1)-raw.amin(-1))), -1)
                    if self.ablation == 'no_explicit_voltage':
                        voltage = torch.zeros_like(voltage)
                    encoded = self.beat_projection(torch.cat((pooled, voltage), -1))
                    if self.ablation != 'no_interval':
                        encoded = encoded+self.interval_projection(interval.reshape(-1, 5).index_select(0, observed))
                    embedding = embedding.index_copy(0, observed, encoded.to(embedding.dtype))
                beat_h, _ = self.beat_pool(embedding.reshape(b, 24, 128), beat_valid)
            else:
                active[:, 0] = False
            if self.ablation != 'no_rhythm':
                temporal = F.avg_pool1d(features, 10, 10).transpose(1, 2)
                seq, _ = self.rhythm_encoder(temporal.float())
                rhythm_h, _ = self.rhythm_pool(seq)
            else:
                active[:, 1] = False
            if self.ablation != 'no_explicit_voltage':
                raw = x.float()*self.std+self.mean
                stats = torch.cat((raw.mean(-1), torch.log1p(raw.std(-1, unbiased=False)),
                                   raw.amax(-1), raw.amin(-1)), -1)
                voltage_h = self.voltage_encoder(stats)[:, None, :]+self.voltage_class[None, :, :]
            else:
                active[:, 2] = False
        stacked = torch.stack([norm(h) for norm, h in zip(self.expert_norms, [beat_h, rhythm_h, voltage_h])], 2)
        expert = torch.einsum('bked,ekd->bke', stacked, self.expert_weights)+self.expert_bias.T
        meta = torch.stack((beat_valid.sum(1).float()/24, has_beats.float()), -1)
        if self.ablation in ['no_beat', 'generic_capacity']:
            meta = torch.zeros_like(meta)
        inputs = torch.cat((stacked.flatten(2), self.class_embedding[None].expand(b, -1, -1),
                            meta[:, None, :].expand(-1, k, -1),
                            base.detach().tanh()[:, None, :].expand(-1, k, -1)), -1)
        available = torch.cat((active, torch.ones(b, 1, device=x.device, dtype=torch.bool)), -1)
        route = self.router(inputs.mean(1, keepdim=True)).expand(-1, k, -1) if self.ablation == 'shared_gate' else self.router(inputs)
        gates = route.masked_fill(~available[:, None, :], -1e4).softmax(-1)
        correction = torch.cat((expert, torch.zeros_like(expert[:, :, :1])), -1)
        logits = base+self.residual_scale*(gates*correction).sum(-1)
        aux = dict(base_logits=base, expert_logits=expert, gates=gates, active=active, has_beats=has_beats)
        return (logits, aux) if return_aux else logits


def objective(logits, labels, aux, variant):
    main = F.binary_cross_entropy_with_logits(logits, labels)
    if variant == 'backbone':
        return main
    base = F.binary_cross_entropy_with_logits(aux['base_logits'], labels)
    branches = F.binary_cross_entropy_with_logits(aux['expert_logits'], labels[:, :, None].expand(-1, -1, 3), reduction='none')
    mask = aux['active'][:, None, :].expand_as(branches)
    return main+.1*base+.05*(branches*mask).sum()/mask.sum().clamp_min(1)


CAREECG = StudyCARE
