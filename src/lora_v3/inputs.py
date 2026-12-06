"""lora_p1 커널의 /kaggle/input 진단·경로 탐색·pip 가드 (kanban t_af434184).

커널(make_lora_v3_kernel.py)이 이 파일을 그대로 내장해 src_v3/inputs.py 로 풀어 쓴다. 로컬 테스트는 root 인자에 가짜 /kaggle/input 을 넣는다.
  - diag_tree : S0_diag 용 디렉터리 트리(깊이 4, 디렉터리당 이름 10개, 전체 2,000줄 이하)
  - find_input: 5종 입력 경로(wheelhouse, v3_data, train_model, serve_model, data_dir)를 primary -> alt -> glob 순으로 찾는다
  - wheel_guard / build_pip_cmd : whl 이 30개 미만이면 pip 호출 전에 중단, 인자 없는 `pip install` 은 만들 수 없다
"""
import os
import time
from pathlib import Path

KINDS = ("wheelhouse", "v3_data", "train_model", "serve_model", "data_dir")
MIN_WHEELS = 30
COMP_SLUG = "gemma-4-developer-agent"
TRAIN_SLUG = "gemma-4-31b-it-qat-q4_0-unquantized"
SERVE_SLUG = "gemma-4-31b-it-qat-w4a16-ct"
PEFT_WHL = "peft-0.21.2-py3-none-any.whl"
# kind -> (primary 후보(root 기준 상대경로, 목록), alt 후보)
_PRIMARY = {
    "wheelhouse": ["datasets/metric/gemma-4-developer-agent-wheelhouse"],
    "v3_data": ["datasets/weense/gemma4-lora-v3-s1-data", "gemma4-lora-v3-s1-data"],
    "train_model": ["models/google/gemma-4/transformers/" + TRAIN_SLUG + "/2"],
    "serve_model": ["models/google/gemma-4/other/" + SERVE_SLUG + "/2"],
    "data_dir": ["competitions/gemma-4-developer-agent"],
}
_ALT = {
    "wheelhouse": ["gemma-4-developer-agent-wheelhouse"],
    "v3_data": [],
    "train_model": [],
    "serve_model": [],
    "data_dir": ["gemma-4-developer-agent"],
}


def _count_whl(d):
    try:
        return sum(1 for p in Path(d).iterdir() if p.name.endswith(".whl") and p.is_file())
    except OSError:
        return 0


def _walk(root, max_depth=10, deadline=None):
    """(dirpath, dirnames, filenames) 를 root 아래 max_depth 까지. 심볼릭 링크 따라가되 realpath 중복은 건너뛴다."""
    root = str(root)
    if not os.path.isdir(root):
        return
    seen = set()
    base_depth = root.rstrip("/").count("/")
    for dp, dns, fns in os.walk(root, followlinks=True):
        if deadline is not None and time.time() > deadline:
            return
        rp = os.path.realpath(dp)
        if rp in seen:
            dns[:] = []
            continue
        seen.add(rp)
        if dp.rstrip("/").count("/") - base_depth >= max_depth:
            dns[:] = []
        dns.sort()
        yield dp, dns, sorted(fns)


def _glob_files(root, predicate, deadline=None):
    """predicate(parts_lower:list[str], filename:str) 가 참인 파일 경로들."""
    root = str(root)
    hits = []
    for dp, _dns, fns in _walk(root, deadline=deadline):
        rel = os.path.relpath(dp, root)
        parts = [] if rel == "." else [x.lower() for x in rel.split(os.sep)]
        for fn in fns:
            if predicate(parts, fn):
                hits.append(os.path.join(dp, fn))
    return hits


def diag_tree(root="/kaggle/input", max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0):
    """깊이 max_depth 까지 트리를 줄 단위 문자열로. 디렉터리 줄에 항목 수를 적고, 이름은 디렉터리당 max_names 개(디렉터리 우선)까지.
    반환: (lines, info). 예외는 던지지 않고 줄·info 에 남긴다."""
    lines, info = [], {"root": str(root), "exists": os.path.isdir(str(root)), "truncated_lines": False, "walk_timeout": False, "errors": []}
    deadline = time.time() + deadline_s
    if not info["exists"]:
        return [f"{root} : (없음)"], info
    seen = set()

    def emit(s):
        if len(lines) >= max_lines:
            info["truncated_lines"] = True
            return False
        lines.append(s)
        return True

    def rec(path, depth, indent):
        if time.time() > deadline:
            info["walk_timeout"] = True
            return
        try:
            with os.scandir(path) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as e:
            info["errors"].append(f"{path}: {e!r}")
            emit(f"{indent}(읽기 실패: {e!r})")
            return
        dirs, files = [], []
        for e in entries:
            try:
                (dirs if e.is_dir() else files).append(e)
            except OSError:
                files.append(e)
        shown = (dirs + files)[:max_names]
        for e in shown:
            if e.is_dir():
                try:
                    n = sum(1 for _ in os.scandir(e.path))
                except OSError:
                    n = -1
                if not emit(f"{indent}{e.name}/ [{n} entries]"):
                    return
                rp = os.path.realpath(e.path)
                if depth < max_depth and rp not in seen:   # depth = 이 줄의 깊이(root 자식=1). 자식 이름은 max_depth 까지 출력
                    seen.add(rp)
                    rec(e.path, depth + 1, indent + "  ")
            else:
                if not emit(f"{indent}{e.name}"):
                    return
        if len(entries) > len(shown):
            emit(f"{indent}... +{len(entries) - len(shown)} more")

    emit(f"{root}/ [{len(os.listdir(str(root)))} entries]")
    seen.add(os.path.realpath(str(root)))
    rec(str(root), 1, "  ")
    return lines, info


def _ok_primary(kind, d):
    d = Path(d)
    if kind == "wheelhouse":
        return d.is_dir() and _count_whl(d) > 0
    if kind == "v3_data":
        return (d / "train.jsonl").exists()
    if kind in ("train_model", "serve_model"):
        return (d / "config.json").exists()
    if kind == "data_dir":
        return (d / "tasks.jsonl").exists()
    raise ValueError(kind)


def _glob_candidates(kind, root, deadline):
    """glob 단계 후보 디렉터리(우선순위 순)."""
    if kind == "wheelhouse":
        hits = _glob_files(root, lambda parts, fn: fn.startswith("vllm-0.19.1") and fn.endswith(".whl"), deadline)
        return sorted({os.path.dirname(h) for h in hits})
    if kind == "v3_data":
        hits = _glob_files(root, lambda parts, fn: fn == "train.jsonl", deadline)
        return sorted(os.path.dirname(h) for h in hits if os.path.exists(os.path.join(os.path.dirname(h), PEFT_WHL)))
    if kind in ("train_model", "serve_model"):
        slug = TRAIN_SLUG if kind == "train_model" else SERVE_SLUG
        # 대소문자 무시: 조상 디렉터리 중 slug 가 있고 파일명이 config.json. 얕은 것 우선, 같으면 이름순 마지막(높은 버전)
        hits = _glob_files(root, lambda parts, fn: fn == "config.json" and slug in parts, deadline)
        dirs = sorted({os.path.dirname(h) for h in hits})
        dirs.sort(key=lambda p: (len(Path(p).parts),))
        if dirs:
            top = len(Path(dirs[0]).parts)
            same = sorted(p for p in dirs if len(Path(p).parts) == top)
            return [same[-1]] + [p for p in dirs if p != same[-1]]
        return []
    if kind == "data_dir":
        hits = _glob_files(root, lambda parts, fn: fn == "tasks.jsonl", deadline)
        dirs = sorted({os.path.dirname(h) for h in hits})
        return sorted(dirs, key=lambda p: (COMP_SLUG not in p.lower(), len(Path(p).parts), p))
    raise ValueError(kind)


def find_input(kind, root="/kaggle/input", deadline_s=20.0):
    """반환 {"kind","path"(str|None),"method"("primary"|"alt"|"glob"|None),"tried":[...]}. 못 찾으면 path=None."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind: {kind}")
    root = str(root)
    tried = []
    for method, rels in (("primary", _PRIMARY[kind]), ("alt", _ALT[kind])):
        for rel in rels:
            p = os.path.join(root, rel)
            ok = _ok_primary(kind, p)
            tried.append({"method": method, "path": p, "ok": ok})
            if ok:
                return {"kind": kind, "path": p, "method": method, "tried": tried}
    deadline = time.time() + deadline_s
    cands = _glob_candidates(kind, root, deadline)
    tried.append({"method": "glob", "candidates": cands[:5], "n": len(cands), "timeout": time.time() > deadline})
    if cands:
        return {"kind": kind, "path": cands[0], "method": "glob", "tried": tried}
    return {"kind": kind, "path": None, "method": None, "tried": tried}


def not_found_reason(kind):
    return f"not found: {kind}; see S0_diag tree"


def wheel_guard(wheelhouse, minimum=MIN_WHEELS):
    """(n_whl, problem|None). n_whl < minimum 이면 problem 문자열 — 호출자는 pip 호출 전에 ABORT 한다."""
    n = _count_whl(wheelhouse) if wheelhouse else 0
    if n < minimum:
        return n, f"wheelhouse .whl {n}개 < {minimum}개 (경로 {wheelhouse}): pip 호출 전 중단; see S0_diag tree"
    return n, None


def resolve_all(root="/kaggle/input"):
    """5종을 모두 찾는다. 반환 (resolved{kind: find_input 결과}, problems[str]).
    못 찾은 kind 마다 'not found: <kind>; see S0_diag tree', 그 뒤 wheelhouse .whl 개수 가드(30 미만이면 problem). problems 가 비어야 진행한다."""
    resolved = {k: find_input(k, root) for k in KINDS}
    problems = [not_found_reason(k) for k in KINDS if resolved[k]["path"] is None]
    if resolved["wheelhouse"]["path"] is not None:
        n, prob = wheel_guard(resolved["wheelhouse"]["path"])
        resolved["wheelhouse"]["n_whl"] = n
        if prob:
            problems.append(prob)
    return resolved, problems


def build_pip_cmd(args, python):
    """pip 명령 배열. `install` 인데 설치 대상(.whl 경로)이 하나도 없으면 예외 — 인자 없는 pip install 이 생기지 않게 하는 마지막 가드."""
    args = list(args)
    if args and args[0] == "install" and not any(str(a).endswith(".whl") for a in args):
        raise RuntimeError("pip install 에 설치할 .whl 인자가 없음 (인자 없는 pip 호출 금지)")
    return [python, "-m", "pip", *args]
