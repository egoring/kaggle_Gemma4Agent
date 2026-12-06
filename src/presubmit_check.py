#!/usr/bin/env python3
"""presubmit_check.py <bundle name>  e.g. v16_navskill

제출 전 점검 9항목(PASS/FAIL/WARN). 제출·GPU·번들 수정 없음(CPU만, Kaggle 조회/커널 출력 다운로드만).
FAIL이 하나라도 있으면 exit 1. 결과 JSON: results/presubmit/<번들>_<UTC시각>.json (results/ 는 git 제외).
실행: python3 -B src/presubmit_check.py v16_navskill
환경변수(테스트용): PRESUBMIT_ROOT=<저장소 루트 대체>, PRESUBMIT_SKIP_KAGGLE=1 (6~8 생략=WARN)
"""
import builtins
import datetime as dt
import difflib
import hashlib
import json
import keyword
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SRC = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PRESUBMIT_ROOT") or SRC.parent).resolve()
PY_VENV = SRC.parent / ".venv_h0211/bin/python"
KAGGLE = "/opt/anaconda3/bin/kaggle"
COMP = "gemma-4-developer-agent"
V10_MAX_TIME, V10_MAX_TOOLS = 8, 28
VAL_FILES = ["valset_v2.txt", "valset_v3b.txt", "valset_v4.txt"]

results = []  # {"n", "name", "status", "lines": [...]}


def sha256(b): return hashlib.sha256(b).hexdigest()


def emit(n, name, status, lines):
    results.append({"n": n, "name": name, "status": status, "lines": lines})
    print(f"[{n}] {status:4s} {name}: {lines[0] if lines else ''}")
    for l in lines[1:]:
        print(f"       {l}")
    sys.stdout.flush()


def run(cmd, timeout=300, cwd=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)


def allowed_exts():
    r = run([str(PY_VENV), "-c",
             "import json;from swegemma.config import ALLOWED_SUBMISSION_EXTENSIONS as A;print(json.dumps(sorted(A)))"])
    if r.returncode != 0:
        raise RuntimeError("ALLOWED_SUBMISSION_EXTENSIONS 읽기 실패: " + r.stderr[-300:])
    return {e.lower() for e in json.loads(r.stdout.strip().splitlines()[-1])}


def check_bundle(path):
    r = run([str(PY_VENV), "-B", str(SRC / "check_bundle_h0211.py"), str(path)], timeout=600)
    ok = r.returncode == 0 and "RESULT: PASS" in r.stdout
    last = [l for l in r.stdout.splitlines() if l.startswith("(a)") or "RESULT" in l]
    if not ok:
        last += r.stdout.splitlines()[-6:] + r.stderr.splitlines()[-4:]
    return ok, last


def build_zip(d, out):
    r = run([sys.executable, "-B", str(SRC / "build_zip.py"), str(d), str(out)])
    if r.returncode != 0:
        raise RuntimeError("build_zip 실패: " + r.stderr[-300:])
    return sha256(Path(out).read_bytes())


def forbidden(names, exts):
    """names: 번들 루트 기준 상대경로 목록"""
    bad = []
    for n in names:
        p = Path(n)
        parts = p.parts
        why = []
        if "__pycache__" in parts: why.append("__pycache__")
        if p.suffix.lower() == ".pyc": why.append("*.pyc")
        if p.name == ".DS_Store": why.append(".DS_Store")
        if p.name == "AGENTS.md": why.append("AGENTS.md")
        if ".git" in parts: why.append(".git")
        if p.suffix.lower() not in exts: why.append(f"ext {p.suffix or '(none)'}")
        if why:
            bad.append(f"{n}  [{', '.join(why)}]")
    return bad


# ---------- 4. 오염 검사 ----------
STD = set(getattr(sys, "stdlib_module_names", ())) | set(dir(builtins)) | set(keyword.kwlist) | {"__future__"}
ID_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
PATH_RE = re.compile(r"[A-Za-z0-9_\-.]+(?:/[A-Za-z0-9_\-.]+)+(?::\d+(?:-\d+)?)?")
CAMEL_RE = re.compile(r"[a-z0-9][A-Z]|[A-Z][a-z]+[A-Z]")


def extract_tokens(txt):
    toks = set()
    for t in PATH_RE.findall(txt):
        t = t.strip(".")
        if len(t) >= 5:
            toks.add(t)
    for t in ID_RE.findall(txt):
        t = t.strip(".")
        if len(t) < 5:
            continue
        if re.search(r"[_.0-9]", t) or CAMEL_RE.search(t):
            toks.add(t)
    # 점(.)·슬래시(/) 성분도 후보로 넣는다: self.extend_tabs 처럼 앞부분이 바뀐 유출을 잡기 위함.
    # 성분에는 점 없이 `_`·숫자·CamelCase 조건(길이 5 이상)을 적용. 파일명 성분(repr.py)은 허용.
    for t in list(toks):
        if "." not in t and "/" not in t:
            continue
        for piece in t.split(":")[0].split("/"):
            for c in {piece} | set(piece.split(".")):
                if len(c) >= 5 and (re.search(r"[_0-9]", c) or CAMEL_RE.search(c) or re.fullmatch(r"\w+\.py", c)):
                    toks.add(c)
    return toks


METHODS = set()
for _t in (str, list, dict, set, tuple, bytes, int, float, frozenset):
    METHODS |= set(dir(_t))
_TOOL_PROBE = (
    "import inspect,json\nfrom types import SimpleNamespace\nfrom swegemma.tools import create_tools\n"
    "t=create_tools(SimpleNamespace());n=set()\n"
    "for k,v in (t.items() if isinstance(t,dict) else enumerate(t)):\n"
    "    f=getattr(v,'func',v)\n"
    "    n.add(k if isinstance(k,str) else getattr(f,'__name__',''))\n"
    "    n|=set(inspect.signature(f).parameters)\n"
    "print(json.dumps(sorted(x for x in n if x)))\n")


def harness_names():
    """하네스 도구 이름·인자 이름(read_file, start_line 등)은 과제 본문과 무관한 공개 API라 제외한다."""
    r = run([str(PY_VENV), "-c", _TOOL_PROBE])
    if r.returncode != 0:
        raise RuntimeError("하네스 도구 목록 읽기 실패: " + r.stderr[-300:])
    return set(json.loads(r.stdout.strip().splitlines()[-1]))


def is_std(tok, extra=frozenset()):
    # 전체 토큰 또는 성분 하나가 stdlib·내장·키워드·하네스 이름이면 True. 점 포함 전체 토큰은
    # 첫 성분이 stdlib이거나 마지막 성분이 내장 메서드일 때 제외하되, 성분은 별도 후보로 검사된다.
    base = tok.split(":")[0]
    comps = [c for c in re.split(r"[./]", base) if c]
    if not comps:
        return False
    if base in STD or base in extra:
        return True
    if "." not in base and "/" not in base:
        return base in METHODS
    if base.endswith(".py") and "/" not in base:
        return False  # 파일명(repr.py, logging.py)에는 stdlib 모듈명 제외를 적용하지 않는다
    if comps[0] in STD:
        return True
    return "/" not in base and comps[-1] in METHODS


# 명시 허용 목록(토큰 -> 사유). 기준 번들 상속 예외는 두지 않는다. 추가하려면 사유가 일반어/하네스·공식 문서명/테스트 관용어여야 한다.
ALLOW_TOKENS = {
    "python3": "인터프리터 이름(일반 단어)",
    "test_data": "일반 테스트 관용어",
    "_test": "pytest 파일명 패턴 `*_test.py`의 조각(일반 테스트 관용어)",
    "test_file": "pytest 예시 명령의 자리표시 파일명(일반 테스트 관용어)",
    "test_name": "pytest -k 예시의 자리표시 테스트 이름(일반 테스트 관용어)",
}


def load_tasks():
    vs = set()
    for f in VAL_FILES:
        vs |= {l.strip() for l in open(SRC.parent / "data/valset" / f) if l.strip()}
    T = {}
    for l in open(SRC.parent / "data/raw/tasks.jsonl"):
        r = json.loads(l)
        if r["instance_id"] in vs:
            T[r["instance_id"]] = (r["problem_statement"] or "") + (r.get("patch") or "") + (r.get("test_patch") or "")
    return vs, T


TEXT_EXTS = {".json", ".md", ".py", ".txt", ".yaml", ".yml"}


def bundle_tokens(bdir):
    """텍스트 확장자는 UTF-8 실패해도 errors=replace로 토큰을 뽑는다(fail-open 방지).
    반환: (토큰 dict, UTF-8 아닌 파일 목록, 건너뛴 바이너리 목록)"""
    out, nonutf, binskip = {}, [], []
    for p in sorted(x for x in bdir.rglob("*") if x.is_file()):
        rel = str(p.relative_to(bdir))
        raw = p.read_bytes()
        if p.suffix.lower() in TEXT_EXTS:
            try:
                txt = raw.decode("utf-8")
            except UnicodeDecodeError:
                txt = raw.decode("utf-8", errors="replace")
                nonutf.append(rel)
            out[rel] = extract_tokens(txt)
        else:
            try:
                out[rel] = extract_tokens(raw.decode("utf-8"))
            except UnicodeDecodeError:
                binskip.append(rel)
    return out, nonutf, binskip


def contamination(bdir):
    """반환: (V 수, 본문 수, hits, allowed). allowed = ALLOW_TOKENS로 통과한 토큰(사유와 함께 출력)."""
    vs, T = load_tasks()
    extra = harness_names()
    hits, allowed = {}, {}  # (file, tok) -> ids
    tk, nonutf, binskip = bundle_tokens(bdir)
    for f, toks in tk.items():
        for t in toks:
            if is_std(t, extra):
                continue
            ids = [i for i, body in T.items() if t in body]
            if 1 <= len(ids) <= 5:
                (allowed if t in ALLOW_TOKENS else hits)[(f, t)] = sorted(ids)
    return len(vs), len(T), hits, allowed, nonutf, binskip


# ---------- 5. 기준 대비 ----------
def read_cfg(d):
    p = d / "eval_config.yaml"
    if not p.exists():
        return None, None
    txt = p.read_text()
    m1 = re.search(r"^\s*max_time_minutes:\s*(\d+)", txt, re.M)
    m2 = re.search(r"^\s*max_tool_calls:\s*(\d+)", txt, re.M)
    return (int(m1.group(1)) if m1 else None), (int(m2.group(1)) if m2 else None)


def diff_dirs(a, b):
    fa = {str(p.relative_to(a)): p for p in a.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    fb = {str(p.relative_to(b)): p for p in b.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    added = sorted(set(fb) - set(fa))
    removed = sorted(set(fa) - set(fb))
    changed, nlines = [], {}
    for n in sorted(set(fa) & set(fb)):
        ba, bb = fa[n].read_bytes(), fb[n].read_bytes()
        if ba != bb:
            changed.append(n)
            try:
                d = difflib.unified_diff(ba.decode().splitlines(), bb.decode().splitlines(), lineterm="", n=0)
                nlines[n] = sum(1 for l in d if l[:1] in "+-" and l[:3] not in ("+++", "---"))
            except UnicodeDecodeError:
                nlines[n] = -1
    for n in added:
        try: nlines[n] = len(fb[n].read_text().splitlines())
        except Exception: nlines[n] = -1
    for n in removed:
        try: nlines[n] = len(fa[n].read_text().splitlines())
        except Exception: nlines[n] = -1
    return added, removed, changed, nlines


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: presubmit_check.py <bundle name>")
    bundle = sys.argv[1]
    t0 = dt.datetime.now(dt.timezone.utc)
    bdir = ROOT / "submissions" / bundle
    zpath = ROOT / "submissions" / f"{bundle}.zip"
    changes = ROOT / "submissions" / f"{bundle}.CHANGES.md"
    print(f"== presubmit_check {bundle}  start {t0:%Y-%m-%d %H:%M:%S}Z  root={ROOT}")
    if not bdir.is_dir() or not zpath.is_file():
        print(f"번들 폴더 또는 zip 없음: {bdir} / {zpath}")
        print("RESULT: FAIL")
        return 1
    tmp = Path(tempfile.mkdtemp(prefix="presubmit_"))
    zbytes = zpath.read_bytes()
    zsha = sha256(zbytes)
    meta = {"bundle": bundle, "zip_sha256": zsha, "zip_md5": hashlib.md5(zbytes).hexdigest(), "zip_size": len(zbytes)}
    try:
        exts = allowed_exts()
        ex = tmp / "unzipped"
        zip_err = None
        with zipfile.ZipFile(zpath) as z:
            znames = [i.filename for i in z.infolist() if not i.is_dir()]
            try:
                z.extractall(ex)
            except Exception as e:  # CRC 오류 등: 1·3은 FAIL로 계속 진행
                zip_err = f"zip 해제 실패 {type(e).__name__}: {e}"
        ex.mkdir(exist_ok=True)

        # 1
        ok1, l1 = check_bundle(bdir)
        ok1z, l1z = check_bundle(ex) if not zip_err else (False, [zip_err])
        lines = [f"작업 폴더 {'PASS' if ok1 else 'FAIL'}, zip 푼 폴더 {'PASS' if ok1z else 'FAIL'}"]
        if not (ok1 and ok1z):
            lines += (["작업 폴더:"] + l1 if not ok1 else []) + (["zip 푼 폴더:"] + l1z if not ok1z else [])
        emit(1, "번들 검사(check_bundle_h0211)", "PASS" if ok1 and ok1z else "FAIL", lines)

        # 2
        s1 = build_zip(bdir, tmp / "a.zip")
        s2 = build_zip(bdir, tmp / "b.zip")
        ok2 = s1 == s2 == zsha
        emit(2, "zip 결정성", "PASS" if ok2 else "FAIL",
             [f"빌드1 {s1[:16]} 빌드2 {s2[:16]} 커밋된 zip {zsha[:16]}" + ("" if ok2 else " — 불일치")])

        # 3
        wnames = [str(p.relative_to(bdir)) for p in sorted(bdir.rglob("*"))
                  if p.is_file() or p.name in ("__pycache__", ".git")]
        bad_w = forbidden(wnames, exts)
        bad_z = forbidden(znames, exts)
        lines = [f"작업 폴더 {len(bad_w)}건, zip {len(bad_z)}건 (파일 {len(wnames)} / {len(znames)}개 검사)"]
        if zip_err:
            lines.append("zip: " + zip_err)
        lines += ["작업 폴더: " + b for b in bad_w] + ["zip: " + b for b in bad_z]
        emit(3, "금지 파일", "FAIL" if bad_w or bad_z or zip_err else "PASS", lines)

        # 4
        nvs, nt, hits, alw, nonutf, binskip = contamination(bdir)
        missing = nt < nvs
        lines = [f"V2∪V3b∪V4 {nvs}과제(본문 {nt}) 대조, 과제 특이 토큰 {len(hits)}개, 허용 {len(alw)}건"]
        if missing:
            lines.append(f"과제 본문 누락 {nvs - nt}개 — 대조 불가이므로 FAIL")
        for f in nonutf:
            lines.append(f"UTF-8 아님: {f} — 토큰은 errors=replace로 추출했으나 FAIL")
        for f in binskip:
            lines.append(f"(바이너리 건너뜀) {f}")
        for (f, t), ids in sorted(hits.items()):
            lines.append(f"{f} {t!r} tasks({len(ids)}): {', '.join(ids)}")
        for (f, t), ids in sorted(alw.items()):
            lines.append(f"(허용) {f} {t!r} tasks({len(ids)}): {', '.join(ids)} — {ALLOW_TOKENS[t]}")
        lines.append("ALLOW_TOKENS: " + "; ".join(f"{k}={v}" for k, v in ALLOW_TOKENS.items()))
        emit(4, "오염 검사", "FAIL" if hits or missing or nonutf else "PASS", lines)

        # 5
        base = None
        st5, lines = "PASS", []
        if changes.exists():
            m = re.search(r"기준:\s*(v\d+_\w+)", changes.read_text())
            base = m.group(1) if m else None
        base_dir = (ROOT / "submissions" / base) if base else Path("/nonexistent")
        changed_n = None
        if not base or not base_dir.is_dir():
            st5 = "FAIL"
            lines = [f"기준 번들을 읽을 수 없음(CHANGES.md={'있음' if changes.exists() else '없음'}, base={base})"]
        else:
            added, removed, changed, nl = diff_dirs(base_dir, bdir)
            changed_n = len(added) + len(removed) + len(changed)
            lines = [f"기준 {base}: 추가 {len(added)}, 삭제 {len(removed)}, 변경 {len(changed)}"]
            for tag, lst in (("추가", added), ("삭제", removed), ("변경", changed)):
                for n in lst:
                    lines.append(f"  {tag} {n} ({nl.get(n, '?')}줄)")
            mt, tc = read_cfg(bdir)
            if mt is None:
                st5 = "FAIL"
                lines.append("eval_config.yaml에 max_time_minutes 없음(§1-6)")
            else:
                lines.append(f"eval_config: max_time_minutes={mt}, max_tool_calls={tc} (v10: {V10_MAX_TIME}분, {V10_MAX_TOOLS}회)")
                if mt > V10_MAX_TIME or (tc is not None and tc > V10_MAX_TOOLS):
                    st5 = "WARN"
                    lines.append("12h 위험 — 사용자 override 필요")
        emit(5, "기준 번들 대비 변경", st5, lines)
        meta["base"], meta["changed_files"] = base, changed_n

        # 6~8 (Kaggle)
        slug = None
        kmeta = ROOT / "kernels" / f"submit_{bundle}" / "kernel-metadata.json"
        if kmeta.exists():
            slug = json.loads(kmeta.read_text()).get("id")
        meta["slug"] = slug
        if os.environ.get("PRESUBMIT_SKIP_KAGGLE"):
            for n, nm in ((6, "제출 노트북"), (7, "제출 가능 여부"), (8, "이전 제출과 같은 파일")):
                emit(n, nm, "WARN", ["PRESUBMIT_SKIP_KAGGLE 로 생략"])
        else:
            # 6
            if not slug:
                emit(6, "제출 노트북", "FAIL", [f"{kmeta} 없음 또는 id 없음"])
            else:
                try:
                    r = run([KAGGLE, "kernels", "status", slug], timeout=120)
                    out = (r.stdout + r.stderr).strip()
                    m = re.search(r'has status "?([\w.]+)"?', out)
                    status = m.group(1).split(".")[-1] if m else "UNKNOWN"
                    lines = [f"{slug} status={status}"]
                    ok6 = status == "COMPLETE"
                    if ok6:
                        od = tmp / "kout"
                        od.mkdir()
                        r = run([KAGGLE, "kernels", "output", slug, "-p", str(od)], timeout=300)
                        sz = od / "submission.zip"
                        if sz.exists():
                            ks = sha256(sz.read_bytes())
                            lines.append(f"커널 출력 submission.zip sha {ks[:16]} vs 로컬 {zsha[:16]}")
                            ok6 = ks == zsha
                        else:
                            ok6 = False
                            lines.append("커널 출력에 submission.zip 없음: " + (r.stdout + r.stderr).strip()[-200:])
                    emit(6, "제출 노트북", "PASS" if ok6 else "FAIL", lines)
                except Exception as e:
                    emit(6, "제출 노트북", "FAIL", [f"{type(e).__name__}: {e}"])
            # 7, 8
            subs = None
            try:
                r = run([KAGGLE, "competitions", "submissions", COMP, "-v", "--page-size", "200"], timeout=120)
                import csv, io
                txt = r.stdout[r.stdout.find("ref,"):] if "ref," in r.stdout else ""
                subs = list(csv.DictReader(io.StringIO(txt)))
                if not subs:
                    raise RuntimeError("제출 목록 파싱 실패: " + (r.stdout + r.stderr)[-200:])
                if len(subs) >= 200:
                    raise RuntimeError(f"제출 {len(subs)}건 >= page-size 200: 다음 페이지 미조회(페이지네이션 필요)")
            except Exception as e:
                emit(7, "제출 가능 여부", "FAIL", [f"{type(e).__name__}: {e}"])
                emit(8, "이전 제출과 같은 파일", "FAIL", ["제출 목록 조회 실패"])
            if subs:
                today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
                active = [s for s in subs if re.search(r"PENDING|RUNNING", s.get("status", ""))]
                todays = [s for s in subs if s.get("date", "").startswith(today)]
                lines, st7 = [f"조회 {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S}Z, 제출 {len(subs)}건, 오늘(UTC {today}) {len(todays)}건"], "PASS"
                for s in active:
                    st7 = "FAIL"
                    lines.append(f"이전 제출 채점 중: {s['ref']} {s['status'].split('.')[-1]} ({s['date'][:19]}) {s.get('description', '')[:110]}")
                for s in todays:
                    st7 = "FAIL"
                    lines.append(f"오늘 제출 소진: {s['ref']} {s['date'][:19]} {s['status'].split('.')[-1]}")
                emit(7, "제출 가능 여부", st7, lines)
                same = []
                for s in subs:
                    m = re.search(r"sha\s+([0-9a-f]{8,64})", s.get("description", ""))
                    if m and zsha.startswith(m.group(1)):
                        same.append(s)
                if same:
                    emit(8, "이전 제출과 같은 파일", "WARN",
                         [f"같은 파일 {len(same)}회 제출됨(반복 측정 의도인지 확인)"] +
                         [f"  {s['ref']} {s['date'][:10]} {s['status'].split('.')[-1]} 점수={s.get('publicScore') or '-'}" for s in same])
                else:
                    emit(8, "이전 제출과 같은 파일", "PASS", ["같은 sha의 이전 제출 없음"])
    except Exception as e:
        import traceback
        results.append({"n": 0, "name": "내부 오류", "status": "FAIL", "lines": [traceback.format_exc()[-800:]]})
        print("내부 오류:\n" + traceback.format_exc())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 9
    summary = (f"SUMMARY: bundle={bundle} sha256={meta['zip_sha256'][:16]} md5={meta['zip_md5']} size={meta['zip_size']}B "
               f"base={meta.get('base')} changed_files={meta.get('changed_files')} notebook={meta.get('slug')}")
    results.append({"n": 9, "name": "요약", "status": "INFO", "lines": [summary]})
    print(f"[9] INFO 요약\n{summary}")
    fail = any(r["status"] == "FAIL" for r in results)
    secs = (dt.datetime.now(dt.timezone.utc) - t0).total_seconds()
    print(f"elapsed {secs:.1f}s")
    test_only = bool(os.environ.get("PRESUBMIT_SKIP_KAGGLE") or os.environ.get("PRESUBMIT_ROOT"))
    print("RESULT: TEST-ONLY (not a submit gate)" if test_only else f"RESULT: {'FAIL' if fail else 'PASS'}")
    out = SRC.parent / "results/presubmit"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{bundle}_{t0:%Y%m%dT%H%M%SZ}.json").write_text(json.dumps(
        {"bundle": bundle, "utc": t0.isoformat(), "elapsed_s": secs, "meta": meta,
         "result": "FAIL" if fail else "PASS", "items": results}, ensure_ascii=False, indent=1))
    if test_only:
        return 2
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
