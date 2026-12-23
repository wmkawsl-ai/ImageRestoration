"""Paint13 over a new or existing Restore job. No case-specific coordinates or input assets."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'Paint10/general'))
from evidence import prepare, require, save, validate_output


def prepare_review(job, folder):
    data, binding = prepare(job, folder, stroke_template=False)
    plan = dict(binding=binding, windows={}, edits=[], protect={})
    for name in data['boxes']:
        entry = dict(note='pending')
        if name.startswith('tile'):
            entry.update(pick=None, left=0.5, top=0.5)
        plan['windows'][name] = entry
    save(folder/'review.json', plan)
    print('Inspect the source, base and evidence, then complete', folder/'review.json')


def main(action, directory, *args):
    out = Path(directory).resolve()
    op = action.lower()
    if op == 'validatenew':
        validate_output(out)
        validate_output(Path(args[0]).resolve())
    elif op == 'preparepaint13':
        prepare_review(Path(args[0]).resolve(), out)
    elif op in ('restorecpu','checkcpu'):
        from composition import export_base
        export_base(out, checking=op=='checkcpu')
    else:
        require(op in ('trialpaint13','publishpaint13','checkpaint13'), 'Unknown Paint13 operation')
        from composition import execute
        execute(op, out, *args)


if __name__ == '__main__':
    main(*sys.argv[1:])
