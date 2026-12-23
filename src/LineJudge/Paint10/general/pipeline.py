"""Paint10 CLI over cached H3 windows."""
import sys
from pathlib import Path
from evidence import prepare, validate_output

if __name__=='__main__':
    action,folder,*args=sys.argv[1:]
    out=Path(folder).resolve()
    if action=='ValidateNew':
        validate_output(out)
        validate_output(Path(args[0]).resolve())
    elif action=='PreparePaint10':
        prepare(Path(args[0]).resolve(),out)
    else:
        from execution import run
        run(action,out,*args)
