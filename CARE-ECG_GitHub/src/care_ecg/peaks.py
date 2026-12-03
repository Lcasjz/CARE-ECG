"""Label-free lead-II QRS candidates; not clinical R-peak ground truth."""
import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, sosfiltfilt, find_peaks

FILTER=butter(3,[5,20],btype='bandpass',fs=100,output='sos')

def detect(ecg):
 lead=np.asarray(ecg[1],dtype=np.float64)
 signal=sosfiltfilt(FILTER,lead)
 energy=uniform_filter1d(np.diff(signal,prepend=signal[0])**2,size=9)
 threshold=np.median(energy)+.6*np.std(energy)
 candidates,_=find_peaks(energy,height=max(threshold,1e-9),distance=25,prominence=max(np.std(energy)*.2,1e-10))
 refined=[]
 for p in candidates:
  start=max(0,p-8);end=min(1000,p+9)
  q=start+int(np.argmax(np.abs(signal[start:end])))
  if 30<=q<950 and (not refined or q-refined[-1]>=20):refined.append(q)
 if len(refined)>24:
  refined=[refined[i] for i in np.linspace(0,len(refined)-1,24).round().astype(int)]
 peaks=np.zeros(24,dtype=np.int64);valid=np.zeros(24,dtype=bool)
 peaks[:len(refined)]=refined;valid[:len(refined)]=True
 return peaks,valid
