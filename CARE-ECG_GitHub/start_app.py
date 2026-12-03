"""Run the existing CAREagent workspace on http://127.0.0.1:8765."""
from pathlib import Path
import os, runpy, sys
if __name__=='__main__':
    app=Path(__file__).resolve().parent/'CAREagent'
    sys.path.insert(0,str(app));os.chdir(app)
    runpy.run_path(str(app/'server.py'),run_name='__main__')
