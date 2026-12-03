"""Synthetic contract tests; no pretrained weights or ECG records required."""
import io, json, sys, tempfile, unittest
from pathlib import Path
import numpy as np
import pandas as pd
import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'CAREagent'))
from care_ecg.model import StudyCARE, VARIANTS, objective
from care_ecg.data import make_targets, patient_subsets
from care_ecg.metrics import metrics,thresholds
from care_ecg.io import dump,load_model,sha256
from care_ecg.peaks import detect
from engine import decode_upload,LEADS,Engine
from report_model import validate_chat,validate_outline
from questionnaires import schema,save_answers

torch.set_num_threads(2)

class ModelTests(unittest.TestCase):
    def test_head_widths_and_masked_gate(self):
        for classes in (5,23,44):
            model=StudyCARE('full',classes).eval()
            with torch.inference_mode():z,aux=model(torch.randn(2,12,1000),return_aux=True)
            self.assertEqual(z.shape,(2,classes));self.assertTrue(torch.isfinite(z).all())
            self.assertTrue((aux['gates'][:,:,0]==0).all())
            torch.testing.assert_close(aux['gates'].sum(-1),torch.ones(2,classes))

    def test_all_controls_backward(self):
        for variant in VARIANTS:
            model=StudyCARE(variant,5)
            peaks=torch.tensor([[100,300,500]+[0]*21]*2);valid=peaks>0
            z,aux=model(torch.randn(2,12,1000),peaks,valid,True)
            loss=objective(z,torch.randint(0,2,(2,5)).float(),aux,variant);loss.backward()
            self.assertTrue(torch.isfinite(loss))
            self.assertTrue(all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None))

    def test_padding_is_invariant(self):
        model=StudyCARE().eval();x=torch.randn(2,12,1000)
        valid=torch.zeros(2,24,dtype=torch.bool);valid[:,:3]=True
        a=torch.zeros(2,24,dtype=torch.long);a[:,:3]=torch.tensor([100,300,500])
        b=a.clone();b[:,3:]=999
        with torch.inference_mode():za=model(x,a,valid);zb=model(x,b,valid)
        torch.testing.assert_close(za,zb,rtol=0,atol=0)

    def test_checkpoint_roundtrip_and_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);model=StudyCARE('full',5);torch.save(model.state_dict(),root/'best.pt')
            meta=dict(checkpoint='best.pt',checkpoint_sha256=sha256(root/'best.pt'),variant='full',classes=['a','b','c','d','e'],thresholds=[.5]*5,normalization=dict(mean=[0.]*12,std=[1.]*12))
            dump(root/'model.json',meta);loaded,_=load_model(root)
            for k,v in model.state_dict().items():torch.testing.assert_close(v,loaded.state_dict()[k],rtol=0,atol=0)
            meta['checkpoint_sha256']='0'*64;dump(root/'model.json',meta)
            with self.assertRaisesRegex(ValueError,'SHA256'):load_model(root)

class DataTests(unittest.TestCase):
    def test_zero_confidence_and_multilabel(self):
        scp=pd.DataFrame(dict(diagnostic=[1,1,0],diagnostic_class=['NORM','CD',None],diagnostic_subclass=['NORM','CRBBB',None]),index=['NORM','CRBBB','NOISE'])
        db=pd.DataFrame(dict(scp_codes=["{'NORM':0,'CRBBB':100}","{'NOISE':100}"]))
        classes,y=make_targets(db,scp)
        np.testing.assert_array_equal(y['super'][0],[1,0,0,1,0])
        self.assertEqual(y['diag'][0].sum(),2);self.assertEqual(y['super'][1].sum(),0)
        self.assertEqual(classes['diag'],['CRBBB','NORM'])

    def test_patient_subsets_are_nested(self):
        patients=np.repeat(np.arange(1000),2);last=set()
        a=list(patient_subsets(patients,42));b=list(patient_subsets(patients,42))
        for (fraction,chosen,idx),(_,chosen2,idx2) in zip(a,b):
            self.assertTrue(last.issubset(set(chosen)));last=set(chosen)
            np.testing.assert_array_equal(chosen,chosen2);np.testing.assert_array_equal(idx,idx2)
            self.assertEqual(set(patients[idx]),set(chosen));self.assertEqual(len(idx),2*len(chosen))

    def test_metrics_missing_labels(self):
        y=np.array([[0,0],[1,0],[0,0],[1,0]],float);p=np.array([[.1,.4],[.8,.3],[.2,.7],[.9,.5]])
        t=thresholds(y,p);m=metrics(y,p,['a','absent'],t)
        self.assertEqual(t[1],.95);self.assertEqual(m['auroc_eligible_labels'],1)
        self.assertEqual(m['macro_auroc'],1.);self.assertIsNone(m['per_class']['absent']['auroc'])

    def test_flat_detector_preserves_failure(self):
        peaks,valid=detect(np.zeros((12,1000)))
        self.assertEqual(valid.sum(),0);self.assertTrue((peaks==0).all())

class ProductTests(unittest.TestCase):
    def test_npz_units_lead_reorder_and_no_labels(self):
        signal=np.tile(np.arange(12)[:,None],(1,1000)).astype(float)
        buffer=io.BytesIO()
        np.savez_compressed(buffer,signal=signal[::-1]*1000,fs=np.asarray(100),leads=np.asarray(LEADS[::-1]),units=np.asarray('uV'),diagnosis=np.asarray('IGNORE'))
        raw,fs,origin=decode_upload({'ecg.npz':buffer.getvalue()})
        np.testing.assert_array_equal(raw,signal);self.assertEqual(fs,100)
        self.assertTrue(origin['diagnostic_labels_ignored'])

    def test_missing_units_rejected(self):
        b=io.BytesIO();np.savez(b,signal=np.zeros((12,1000)),fs=np.asarray(100),leads=np.asarray(LEADS))
        with self.assertRaises(ValueError):decode_upload({'x.npz':b.getvalue()})

    def test_unknown_llm_evidence_rejected(self):
        with self.assertRaises(ValueError):validate_outline({'sections':[{'heading':'model','evidence_ids':['invented']}]},[])
        with self.assertRaises(ValueError):validate_chat({'answer':'A finding','evidence_ids':['invented']},[])

    def test_llm_numeric_claim_replaced(self):
        catalog=[dict(id='interval-V1',fact='V1 QRS 190.0 ms.')]
        reply=validate_chat(dict(answer='QRS 999 ms',evidence_ids=['interval-V1']),catalog)
        self.assertNotIn('999',reply['answer']);self.assertIn('190.0',reply['answer'])

    def test_questionnaire_language_and_prediction_immutability(self):
        predictions=[dict(code='CRBBB',triggered=True,score=.9,threshold=.5)]
        result=dict(predictions=predictions);before=json.dumps(predictions,sort_keys=True)
        zh=schema(result,'zh');en=schema(result,'en')
        self.assertGreater(zh['total'],0);self.assertEqual(zh['total'],en['total'])
        key=zh['groups'][0]['questions'][0]['id']
        saved=save_answers(result,{key:'yes'},'submitted')
        self.assertEqual(saved['answers'][key],'yes')
        self.assertEqual(json.dumps(predictions,sort_keys=True),before)

if __name__=='__main__':unittest.main()
