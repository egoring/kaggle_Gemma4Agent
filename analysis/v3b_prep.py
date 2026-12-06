"""Build E_fastapi_old: for each on_startup fastapi task, pick the highest starlette wheel in data/raw/wheels
that satisfies the starlette constraint in the task's own pyproject.toml (read from data/raw/snapshots/<id>.tgz);
make a wheel folder = data/raw/wheels_v3_fastapi minus all starlette wheels plus that single version (hardlinks).
Folders are shared per starlette version. No external downloads.
Usage: .venv/bin/python analysis/v3b_prep.py   (target ids = fastapi tasks whose results/controls_v3_r1 gold log has the on_startup TypeError)
Writes configs/valset_v3b_starlette.json {instance_id: {spec, starlette, wheels_dir, wheels_key}} and .cache/ids_old_<ver>.txt
"""
import json, os, re, sys, tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from packaging.requirements import Requirement
from packaging.version import Version
from control_grade import wheels_key

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / 'data/raw/wheels_v3_fastapi'
ALL = ROOT / 'data/raw/wheels'
avail = {}
for w in ALL.glob('starlette-*.whl'):
    avail[Version(w.name.split('-')[1])] = w
targets = sorted(p.stem for p in (ROOT / 'results/controls_v3_r1/logs/gold').glob('fastapi_*.log')
                 if "unexpected keyword argument 'on_startup'" in p.read_text(errors='replace'))
print('targets', len(targets))


def starlette_spec(iid):
    txt = None
    with tarfile.open(ROOT / f'data/raw/snapshots/{iid}.tgz') as t:
        for name in ('./pyproject.toml', 'pyproject.toml'):
            try:
                txt = t.extractfile(name).read().decode()
                break
            except KeyError:
                pass
    assert txt, iid
    for m in re.finditer(r'''["']\s*(starlette[^"']*)["']''', txt):
        s = m.group(1).strip()
        try:
            r = Requirement(s)
            if r.name.lower() == 'starlette':
                return r.specifier
        except Exception:
            continue
    return None


out, by_ver = {}, {}
for iid in targets:
    spec = starlette_spec(iid)
    cands = [v for v in avail if spec is None or v in spec]
    ver = max(cands) if cands else None
    out[iid] = {'spec': str(spec), 'starlette': str(ver) if ver else None}
    by_ver.setdefault(str(ver), []).append(iid)
    print(iid, spec, '->', ver)
for ver, ids in by_ver.items():
    if ver == 'None':
        continue
    d = ROOT / f'data/raw/wheels_v3_fastapi_old/starlette_{ver}'
    d.mkdir(parents=True, exist_ok=True)
    for w in ENV.glob('*.whl'):
        if not w.name.startswith('starlette-') and not (d / w.name).exists():
            os.link(w, d / w.name)
    src = avail[Version(ver)]
    if not (d / src.name).exists():
        os.link(src, d / src.name)
    k, n = wheels_key(d)
    for i in ids:
        out[i].update(wheels_dir=str(d.relative_to(ROOT)), wheels_key=k)
    (ROOT / f'.cache/ids_old_{ver}.txt').write_text('\n'.join(sorted(ids)) + '\n')
    print('folder', d.name, 'wheels', n, 'key', k, 'tasks', len(ids))
(ROOT / 'configs/valset_v3b_starlette.json').write_text(json.dumps(out, indent=1, sort_keys=True))
print('unresolved:', by_ver.get('None'))
