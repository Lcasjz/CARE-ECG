"""Small localhost-only Qwen3 adapter for CAREagent evidence ordering."""
import json,os,secrets,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
os.environ.setdefault('OMP_NUM_THREADS','4')
os.environ.setdefault('MKL_NUM_THREADS','4')
os.environ['HF_HUB_OFFLINE']='1'
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM

MODEL_PATH=Path(os.environ.get('CAREAGENT_QWEN_PATH','models/Qwen3-8B'))
MODEL_NAME='Qwen3-8B';PORT=8766;MODEL=None;TOKENIZER=None;BUSY=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def reply(self,value,status=200):
        data=json.dumps(value,ensure_ascii=False).encode('utf8');self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def local(self):return self.headers.get('Host') in [f'127.0.0.1:{PORT}',f'localhost:{PORT}']
    def do_GET(self):
        if not self.local():return self.reply(dict(error='Invalid host'),403)
        if self.path=='/health':return self.reply(dict(state='ready',model=MODEL_NAME,local_only=True,thinking=False))
        if self.path=='/v1/models':return self.reply(dict(object='list',data=[dict(id=MODEL_NAME,object='model',owned_by='local')]))
        self.reply(dict(error='Not found'),404)
    def do_POST(self):
        if not self.local() or self.headers.get('Origin'):return self.reply(dict(error='Local backend requests only'),403)
        if self.path!='/v1/chat/completions':return self.reply(dict(error='Not found'),404)
        if not BUSY.acquire(blocking=False):return self.reply(dict(error='Model busy, retry later'),429)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<131072:raise ValueError('Request size invalid')
            body=json.loads(self.rfile.read(length));messages=body['messages']
            if body.get('model')!=MODEL_NAME:raise ValueError('Unknown model')
            if not isinstance(messages,list) or not 1<=len(messages)<=12:raise ValueError('Invalid messages')
            if any(set(m)-{'role','content'} or m.get('role') not in ['system','user','assistant'] or not isinstance(m.get('content'),str) for m in messages):raise ValueError('Invalid message fields')
            text=TOKENIZER.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
            inputs=TOKENIZER([text],return_tensors='pt').to('cuda')
            if inputs.input_ids.shape[1]>8192:raise ValueError('Input exceeds prototype context limit')
            started=time.perf_counter()
            with torch.inference_mode():output=MODEL.generate(**inputs,max_new_tokens=min(max(int(body.get('max_tokens',1600)),1),1800),do_sample=False,pad_token_id=TOKENIZER.eos_token_id)
            ids=output[0,inputs.input_ids.shape[1]:];content=TOKENIZER.decode(ids,skip_special_tokens=True)
            self.reply(dict(id='local-'+secrets.token_hex(8),object='chat.completion',model=MODEL_NAME,choices=[dict(index=0,message=dict(role='assistant',content=content),finish_reason='stop' if ids[-1].item()==TOKENIZER.eos_token_id else 'length')],usage=dict(prompt_tokens=inputs.input_ids.shape[1],completion_tokens=len(ids),total_tokens=output.shape[1]),elapsed_seconds=round(time.perf_counter()-started,3)))
        except Exception as exc:self.reply(dict(error=str(exc)[:200]),400)
        finally:BUSY.release()
    def log_message(self,*args):pass  # Never log evidence, prompts, responses or keys.

if __name__=='__main__':
    print('Loading local Qwen3-8B from disk; no network download.',flush=True)
    TOKENIZER=AutoTokenizer.from_pretrained(MODEL_PATH,local_files_only=True)
    MODEL=AutoModelForCausalLM.from_pretrained(MODEL_PATH,local_files_only=True,torch_dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval()
    print(f'Qwen3-8B ready: http://127.0.0.1:{PORT}/v1',flush=True)
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
