"""Run a full-grid or lower-chain job with the release settings."""
import sys, runpy
from settings import LINE_MODEL, ENGINE
step = sys.argv[1]
if step == 'register':
    sys.argv = sys.argv[:1]
    module = LINE_MODEL / 'register.py'
else:
    module = ENGINE / 'h3.py'
runpy.run_path(str(module), run_name='__main__')
