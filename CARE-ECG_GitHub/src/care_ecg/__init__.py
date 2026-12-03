"""CARE-ECG research implementation."""
import os
os.environ.setdefault('MKL_THREADING_LAYER', 'SEQUENTIAL')
__version__ = '0.1.0'
from .model import CAREECG, StudyCARE
__all__ = ['CAREECG', 'StudyCARE']
