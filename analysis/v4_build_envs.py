"""V4 per-task environment builder (rules fixed BEFORE any V4 control run; see docs/valset_v4.md).

Rule (no result is consulted; inputs = task snapshot's own dependency files + task created_at + release dates):
  pool        : fastapi -> data/raw/wheels_v3_fastapi ; others -> data/raw/wheels_v2 ; (+ Pygments wheels for rich, see P3)
  P1 pyproject: every requirement string found in the snapshot's pyproject.toml / setup.py / setup.cfg / requirements*.txt
                (markers evaluated for CPython 3.13 linux, extras ignored) constrains a package that exists in the pool.
                Pick the highest pool version (harness-compatible wheels only) satisfying all constraints.
  P2 closure  : Requires-Dist of the picked wheels (unconditional on extras) are added as constraints; repeat to a fixed point
                (e.g. pydantic -> pydantic_core==X). If a constraint set is unsatisfiable it is relaxed (recorded).
  P3 time pin : Pygments (rich tasks only): the latest PyPI release with upload time <= task created_at that satisfies P1.
                werkzeug, flask (requests tasks only): the newest POOL version released <= created_at (fallback: oldest satisfying).
  P4 own pkg  : requests and httpx tasks: the repo's own wheel is removed from the folder (it would shadow /workspace sources);
                requests tasks also get pytest_httpbin copied under the name zz_pytest_httpbin-... (harness skips the name
                'pytest_httpbin' when injecting wheels; the file contents are byte-identical).
  P5 plugin deps (requests tasks; added 2026-10-28 after r1 showed `No module named 'blinker'`: the plugin chain needs wheels that
                are absent from the pool): follow Requires-Dist of pytest_httpbin through the folder's wheels; each dependency missing
                from the folder is added as the newest PyPI release satisfying the requirement (cp313 linux wheel), no time pin.
                This is an environment-completeness fix; no version rule of P1-P4 changed and no other repo's folder changed.
Output: data/raw/wheels_v4/env_<key>/ (hardlinks) + configs/valset_v4_envs.json + configs/valset_v4_pypi_dates.json.
"""
import hashlib, json, os, re, subprocess, sys, tarfile, urllib.request, zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from control_grade import wheels_key
from swegemma.harness.container_setup import _is_wheel_compatible_py313

POOLS = {'fastapi/fastapi': 'data/raw/wheels_v3_fastapi'}
DEFAULT_POOL = 'data/raw/wheels_v2'
OWN = {'fastapi/fastapi': 'fastapi', 'Textualize/rich': 'rich', 'psf/requests': 'requests', 'encode/httpx': 'httpx'}
REMOVE_OWN = {'psf/requests', 'encode/httpx'}
V4 = ROOT / 'data/raw/wheels_v4'
DL = V4 / '_downloads'
DATES_JSON = ROOT / 'configs/valset_v4_pypi_dates.json'
MARKER_ENV = {'python_version': '3.13', 'python_full_version': '3.13.0', 'sys_platform': 'linux', 'platform_system': 'Linux',
              'os_name': 'posix', 'implementation_name': 'cpython', 'platform_python_implementation': 'CPython',
              'platform_machine': 'x86_64', 'extra': ''}
# container_setup._inspect_wheels_dir skip_base_pkgs: never injected, so version constraints on them are meaningless here
HARNESS_SKIP = {'pytest', 'pytest_timeout', 'pytest_asyncio', 'pytest_httpbin', 'pytest_xdist', 'pluggy', 'pip', 'setuptools', 'wheel'}
norm = lambda n: re.sub(r'[-_.]+', '_', n).lower()


def parse_dt(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(timezone.utc)


def pypi_dates(pkg):
    """version -> earliest upload time (iso) of any file, from PyPI JSON; cached in configs/valset_v4_pypi_dates.json."""
    cache = json.loads(DATES_JSON.read_text()) if DATES_JSON.exists() else {}
    if pkg not in cache:
        with urllib.request.urlopen(f'https://pypi.org/pypi/{pkg}/json', timeout=60) as r:
            d = json.load(r)
        out = {}
        for v, files in d['releases'].items():
            files = [f for f in files if not f.get('yanked')]
            if files:
                out[v] = {'upload': min(f['upload_time_iso_8601'] for f in files),
                          'py3_wheel': next(({'filename': f['filename'], 'url': f['url'], 'sha256': f['digests']['sha256']}
                                             for f in files if f['filename'].endswith('-py3-none-any.whl')), None)}
        cache[pkg] = {'license': d['info'].get('license_expression') or d['info'].get('license'), 'releases': out}
        DATES_JSON.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return cache[pkg]


def read_dep_files(iid):
    texts = []
    with tarfile.open(ROOT / f'data/raw/snapshots/{iid}.tgz') as t:
        for m in t.getmembers():
            n = m.name[2:] if m.name.startswith('./') else m.name
            if m.isfile() and '/' not in n and (n in ('pyproject.toml', 'setup.py', 'setup.cfg') or re.fullmatch(r'requirements[^/]*\.txt', n)):
                texts.append(t.extractfile(m).read().decode('utf-8', 'replace'))
    return texts


def extract_reqs(texts):
    reqs = []
    for txt in texts:
        for m in re.finditer(r'''["']\s*([A-Za-z0-9][A-Za-z0-9_.\-]*\s*(?:\[[^\]]*\])?\s*(?:[<>=!~][^"';]*)?(?:;[^"']*)?)["']|^\s*([A-Za-z0-9][A-Za-z0-9_.\-]*\s*(?:\[[^\]]*\])?\s*[<>=!~][^#\n;]*(?:;[^#\n]*)?)''', txt, re.M):
            s = (m.group(1) or m.group(2) or '').strip()
            try:
                r = Requirement(s)
            except Exception:
                continue
            if r.marker is not None:
                try:
                    if not r.marker.evaluate(MARKER_ENV):
                        continue
                except Exception:
                    continue
            reqs.append(r)
    return reqs


def pool_index(pool_dir):
    idx = defaultdict(dict)  # pkg -> Version -> [paths]
    for w in sorted((ROOT / pool_dir).glob('*.whl')):
        if not _is_wheel_compatible_py313(w.name):
            continue
        parts = w.name[:-4].split('-')
        idx[norm(parts[0])].setdefault(Version(parts[1]), []).append(w)
    return idx


_req_cache = {}


def wheel_requires(w):
    if w not in _req_cache:
        out = []
        with zipfile.ZipFile(w) as z:
            meta = next((n for n in z.namelist() if n.endswith('.dist-info/METADATA')), None)
            for l in z.read(meta).decode('utf-8', 'replace').splitlines():
                if l.startswith('Requires-Dist:'):
                    try:
                        r = Requirement(l.split(':', 1)[1].strip())
                    except Exception:
                        continue
                    if r.marker is not None:
                        try:
                            if not r.marker.evaluate(MARKER_ENV):
                                continue
                        except Exception:
                            continue
                    out.append(r)
        _req_cache[w] = out
    return _req_cache[w]


def resolve(task, idx, texts):
    repo, created = task['repo'], parse_dt(task['created_at'])
    own = OWN[repo]
    p1 = defaultdict(SpecifierSet)
    for r in extract_reqs(texts):
        k = norm(r.name)
        if k in idx and k != own:
            p1[k] = p1[k] & r.specifier
    notes, relaxed = [], []
    time_pkgs = {'rich': {'pygments'}, 'requests': {'werkzeug', 'flask'}}.get(own, set())
    # Pygments (rich): candidates = PyPI releases, not just the pool
    pyg_dates = pypi_dates('pygments')['releases'] if 'pygments' in time_pkgs else None
    sel = {}
    closure = defaultdict(SpecifierSet)
    for _ in range(6):
        new = {}
        for pkg, vers in idx.items():
            if pkg == own:
                continue
            if pkg in HARNESS_SKIP:  # the harness never injects these from the folder (image's own pytest etc. is used)
                new[pkg] = max(vers)
                continue
            spec = p1.get(pkg, SpecifierSet()) & closure.get(pkg, SpecifierSet())
            if pkg == 'pygments' and pyg_dates is not None:
                cands = sorted((Version(v) for v, i in pyg_dates.items() if i['py3_wheel'] and parse_dt(i['upload']) <= created
                                and not Version(v).is_prerelease and Version(v) in spec))
                if not cands:
                    cands = sorted(v for v in vers if v in spec)
                    relaxed.append(f'pygments: no release <= created_at within {spec}, used pool')
                new[pkg] = max(cands) if cands else max(vers)
                continue
            cands = sorted(v for v in vers if v in spec)
            if not cands:
                spec2 = closure.get(pkg, SpecifierSet())
                cands = sorted(v for v in vers if v in spec2)
                if p1.get(pkg):
                    relaxed.append(f'{pkg}: pyproject {p1[pkg]} unsatisfiable in pool, relaxed')
                if not cands:
                    cands = sorted(vers)
            if pkg in time_pkgs:
                d = pypi_dates(pkg.replace('_', '-'))['releases']
                ok = [v for v in cands if str(v) in d and parse_dt(d[str(v)]['upload']) <= created]
                new[pkg] = max(ok) if ok else min(cands)
                if not ok:
                    notes.append(f'{pkg}: no pool release <= created_at, oldest allowed {min(cands)}')
            else:
                new[pkg] = max(cands)
        # closure constraints from the picked wheels
        cl = defaultdict(SpecifierSet)
        for pkg, v in new.items():
            for w in idx[pkg].get(v, []) if pkg in idx and v in idx[pkg] else []:
                for r in wheel_requires(w):
                    k = norm(r.name)
                    if k in idx and k != own:
                        cl[k] = cl[k] & r.specifier
                break
        if new == sel and dict(cl) == dict(closure):
            break
        sel, closure = new, cl
    return sel, notes, relaxed, p1


def pypi_release_wheel(pkg, spec):
    """newest PyPI release of pkg whose version satisfies spec and that has a CPython-3.13/linux-x86_64 compatible wheel
    (py3-none-any preferred). Returns (version, file dict incl. requires_dist, license) or None."""
    with urllib.request.urlopen(f'https://pypi.org/pypi/{pkg}/json', timeout=60) as r:
        d = json.load(r)
    for v in sorted((Version(x) for x in d['releases']), reverse=True):
        if v.is_prerelease or v not in spec:
            continue
        fs = [f for f in d['releases'][str(v)] if f['filename'].endswith('.whl') and not f.get('yanked')]
        any_ = [f for f in fs if f['filename'].endswith('-py3-none-any.whl')]
        lin = [f for f in fs if _is_wheel_compatible_py313(f['filename']) and 'manylinux' in f['filename'] and 'x86_64' in f['filename']]
        pick = (any_ or lin or [None])[0]
        if pick:
            return v, pick, d['info'].get('license_expression') or d['info'].get('license')
        sd = [f for f in d['releases'][str(v)] if f['filename'].endswith('.tar.gz') and not f.get('yanked')]
        if sd and not fs:  # sdist-only release (e.g. flasgger): built into a local pure-python wheel by plugin_closure
            return v, sd[0], d['info'].get('license_expression') or d['info'].get('license')
    return None


def plugin_closure(files, record):
    """P5 (requests tasks): the injected pytest_httpbin plugin imports httpbin -> flask/flasgger -> ... Walk its Requires-Dist
    closure (markers evaluated for 3.13/linux, extras ignored, harness-skip names ignored). A dependency already in the folder is
    followed; a missing one is added as the NEWEST PyPI release satisfying the requirement (py3-none-any or cp313 manylinux x86_64
    wheel; no time pin: these are test-server plumbing). Returns the added wheel paths; metadata goes into `record`."""
    by = {norm(w.name.split('-')[0]): w for w in files}
    added, seen, queue = [], set(), [norm('pytest_httpbin')]
    removed = []
    DL.mkdir(parents=True, exist_ok=True)
    while queue:
        name = queue.pop(0)
        if name in seen:
            continue
        seen.add(name)
        for r in wheel_requires(by[name]):
            k = norm(r.name)
            if k in HARNESS_SKIP or k in OWN.values():
                continue
            have_ok = k in by and Version(by[k].name.split('-')[1]) in r.specifier
            if not have_ok:
                got = pypi_release_wheel(r.name, r.specifier)
                assert got, f'no wheel for {r}'
                v, f, lic = got
                sdist_sha = None
                if f['filename'].endswith('.tar.gz'):  # build once, pin the result (kept in _downloads)
                    sd_dst = DL / f['filename']
                    if not sd_dst.exists():
                        urllib.request.urlretrieve(f['url'], sd_dst)
                    sdist_sha = hashlib.sha256(sd_dst.read_bytes()).hexdigest()
                    assert sdist_sha == f['digests']['sha256'], (sd_dst, sdist_sha)
                    stem = f['filename'][:-7]
                    cands = list(DL.glob(stem.split('-')[0].replace('-', '_') + '-' + str(v) + '-*.whl')) or list(DL.glob(stem.split('-')[0].lower() + '-' + str(v) + '-*.whl'))
                    if not cands:
                        subprocess.run([sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation' if False else '--no-cache-dir',
                                        '-w', str(DL), str(sd_dst)], check=True, capture_output=True)
                        cands = list(DL.glob(stem.split('-')[0].replace('-', '_') + '-' + str(v) + '-*.whl')) or list(DL.glob(stem.split('-')[0].lower() + '-' + str(v) + '-*.whl'))
                    assert cands and cands[0].name.endswith('-none-any.whl'), (stem, cands)
                    dst = cands[0]
                    f = {'filename': dst.name, 'url': None, 'digests': {'sha256': hashlib.sha256(dst.read_bytes()).hexdigest()},
                         'upload_time_iso_8601': None}
                else:
                    dst = DL / f['filename']
                    if not dst.exists():
                        urllib.request.urlretrieve(f['url'], dst)
                h = hashlib.sha256(dst.read_bytes()).hexdigest()
                assert h == f['digests']['sha256'], (dst, h)
                repl = by[k].name if k in by else None
                if k in by:  # folder wheel does not satisfy the plugin chain's requirement: replace it
                    removed.append(by[k])
                by[k] = dst
                added.append(dst)
                record[f['filename']] = {'package': r.name, 'version': str(v), 'license': lic, 'sha256': h,
                                         'upload': f['upload_time_iso_8601'], 'required_by': name,
                                         'requirement': str(r), 'replaces': repl, 'built_from_sdist_sha256': sdist_sha}
            queue.append(k)
    return added, removed


def main():
    tasks = {json.loads(l)['instance_id']: json.loads(l) for l in open(ROOT / 'data/raw/tasks.jsonl')}
    idxs = {}
    plans = {}
    for iid, t in sorted(tasks.items()):
        pool = POOLS.get(t['repo'], DEFAULT_POOL)
        idx = idxs.setdefault(pool, pool_index(pool))
        sel, notes, relaxed, p1 = resolve(t, idx, read_dep_files(iid))
        plans[iid] = {'pool': pool, 'sel': sel, 'notes': notes, 'relaxed': relaxed, 'p1': {k: str(v) for k, v in p1.items() if str(v)}}
    # Pygments versions that are not in the pool must be downloaded (exact release, sha256 checked against PyPI)
    need = sorted({(Version(str(p['sel']['pygments']))) for iid, p in plans.items() if tasks[iid]['repo'] == 'Textualize/rich'})
    pyg = pypi_dates('pygments')
    DL.mkdir(parents=True, exist_ok=True)
    downloads = {}
    for v in need:
        pooled = [w for w in idxs[DEFAULT_POOL]['pygments'].get(v, [])]
        if pooled:
            continue
        info = pyg['releases'][str(v)]['py3_wheel']
        dst = DL / info['filename']
        if not dst.exists():
            urllib.request.urlretrieve(info['url'], dst)
        h = hashlib.sha256(dst.read_bytes()).hexdigest()
        assert h == info['sha256'], (dst, h, info['sha256'])
        downloads[str(v)] = {'filename': info['filename'], 'sha256': h, 'upload': pyg['releases'][str(v)]['upload']}
    # Build folders (hardlinks), one per distinct content
    out, folders = {}, {}
    p5_downloads = {}
    import shutil
    for old in V4.glob('env_*'):  # regenerated folders only (hardlink copies); _downloads is kept (pinned once downloaded)
        shutil.rmtree(old)
    for iid, p in plans.items():
        t = tasks[iid]
        idx = idxs[p['pool']]
        files = []
        for pkg, v in sorted(p['sel'].items()):
            if pkg == 'pygments' and str(v) in downloads:
                files.append(DL / downloads[str(v)]['filename'])
            else:
                files += idx[pkg][v]
        added = []
        p5 = []
        if t['repo'] == 'psf/requests':
            hb = next(w for w in sorted(files) if norm(w.name.split('-')[0]) == 'pytest_httpbin')
            added.append(('zz_' + hb.name, hb))
            p5, p5_removed = plugin_closure(files, p5_downloads)  # P5
            files = [w for w in files if w not in p5_removed] + p5
        key_files = sorted([(w.name, w) for w in files] + added)
        sig = hashlib.sha256('|'.join(f'{n}:{hashlib.sha256(w.read_bytes()).hexdigest()[:16]}' for n, w in key_files).encode()).hexdigest()[:12]
        if sig not in folders:
            d = V4 / f'env_{sig}'
            d.mkdir(parents=True, exist_ok=True)
            for n, w in key_files:
                if not (d / n).exists():
                    os.link(w, d / n)
            k, n_whl = wheels_key(d)
            folders[sig] = {'dir': str(d.relative_to(ROOT)), 'wheels_key': k, 'n_wheels': n_whl}
        f = folders[sig]
        pins = {pkg: str(v) for pkg, v in p['sel'].items()}
        poolmax = {pkg: str(max(idx[pkg])) for pkg in p['sel']}
        pinned = {pkg: pins[pkg] for pkg in pins if pins[pkg] != poolmax[pkg] or (pkg == 'pygments' and t['repo'] == 'Textualize/rich')}
        why = []
        if pinned:
            why.append('pinned (differs from newest pool wheel): ' + ', '.join(f'{k}=={v}' for k, v in sorted(pinned.items())))
        if t['repo'] in REMOVE_OWN:
            why.append(f"own package wheel '{OWN[t['repo']]}' not in folder (would shadow /workspace)")
        if added:
            why.append('pytest_httpbin copied as zz_pytest_httpbin-* (harness skips the exact name)')
        if p5:
            why.append('P5 plugin closure added (not in pool): ' + ', '.join(sorted(w.name for w in p5)))
        why += p['notes'] + [f'RELAXED: {x}' for x in p['relaxed']]
        out[iid] = {'repo': t['repo'], 'created_at': t['created_at'], 'wheels_dir': f['dir'], 'wheels_key': f['wheels_key'],
                    'pinned_versions': pinned, 'dep_constraints_from_snapshot': p['p1'], 'rationale': '; '.join(why) or 'all newest pool wheels (no constraint excludes them)'}
    meta = {'rule': __doc__, 'pools': {'fastapi/fastapi': POOLS['fastapi/fastapi'], 'default': DEFAULT_POOL},
            'folders': folders, 'downloaded_wheels': downloads, 'downloaded_wheels_p5': p5_downloads}
    (ROOT / 'configs/valset_v4_envs.json').write_text(json.dumps({'_meta': meta, 'tasks': out}, indent=1, sort_keys=True, ensure_ascii=False))
    print('tasks', len(out), 'folders', len(folders), 'downloads', len(downloads))
    for v, d in downloads.items():
        print('download', v, d['filename'], d['upload'])
    n_relaxed = sum(1 for p in plans.values() if p['relaxed'])
    print('tasks with relaxed constraints:', n_relaxed)


if __name__ == '__main__':
    main()
