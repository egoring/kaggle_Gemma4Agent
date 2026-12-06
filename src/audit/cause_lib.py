"""audit_cause 순수 로직 (kanban t_9ad31838): 샌드박스 프로브, 테스트 출력 꼬리, 모듈 위치 분류.

커널(make_audit_kernel.py --mode cause)이 이 파일을 그대로 내장해 src_audit/cause_lib.py 로 풀어 쓴다. 표준 라이브러리만 사용.
"""
import json
import re

MODULES = ("typing_inspection", "attr", "pydantic", "pydantic_core", "starlette", "urllib3", "pygments")
DISTS = {"attr": "attrs", "typing_inspection": "typing-inspection", "pydantic_core": "pydantic-core"}
TAIL_LINES = 40
TAIL_WIDTH = 400
PROBE_MARK = "PROBE_JSON="

# 샌드박스 venv 의 python 으로 실행되는 프로브: sys.version/sys.path/prefix 와 모듈별 __file__·버전. 외부 입력 없음.
PROBE_SRC = '''
import importlib, importlib.metadata as md, json, sys
MODS = %(mods)r
DISTS = %(dists)r
out = {"prefix": sys.prefix, "executable": sys.executable, "version": sys.version, "path": list(sys.path), "mods": {}}
for m in MODS:
    try:
        mod = importlib.import_module(m)
        try:
            v = md.version(DISTS.get(m, m))
        except Exception:
            v = getattr(mod, "__version__", None)
        out["mods"][m] = {"file": getattr(mod, "__file__", None), "version": v}
    except BaseException as e:
        out["mods"][m] = {"error": type(e).__name__ + ": " + str(e)[:200]}
print(%(mark)r + json.dumps(out))
''' % {"mods": MODULES, "dists": DISTS, "mark": PROBE_MARK}


def tail_lines(text, n=TAIL_LINES, width=TAIL_WIDTH):
    """테스트 출력의 마지막 n줄(줄당 width자). 없으면 빈 문자열."""
    if not text:
        return ""
    lines = str(text).splitlines()[-n:]
    return "\n".join(ln[:width] for ln in lines)


def parse_probe(stdout):
    """프로브 stdout -> dict (마지막 PROBE_JSON 줄). 없거나 깨졌으면 {'error': ...}."""
    for ln in reversed(str(stdout or "").splitlines()):
        if ln.startswith(PROBE_MARK):
            try:
                return json.loads(ln[len(PROBE_MARK):])
            except json.JSONDecodeError as e:
                return {"error": f"bad probe json: {e}"}
    return {"error": "no probe line"}


def origin(mod_info, prefix):
    """모듈 한 개의 위치 분류: 'sandbox'(샌드박스 venv 안) / 'host'(밖) / 'missing'(import 실패) / 'builtin'(__file__ 없음)."""
    if not mod_info or "error" in mod_info:
        return "missing"
    f = mod_info.get("file")
    if not f:
        return "builtin"
    return "sandbox" if prefix and str(f).startswith(str(prefix)) else "host"


def probe_origins(probe):
    """프로브 dict -> {module: origin}. 프로브 실패면 {}."""
    if not probe or "mods" not in probe:
        return {}
    return {m: origin(i, probe.get("prefix")) for m, i in probe["mods"].items()}


def parse_missing_module(text):
    """테스트 출력에서 마지막 \"No module named 'X'\" 의 X (최상위 이름). 없으면 None."""
    ms = re.findall(r"No module named ['\"]([\w.]+)['\"]", str(text or ""))
    return ms[-1].split(".")[0] if ms else None


def cond_pair(rows_empty, rows_gold):
    """(empty resolved, gold resolved) 쌍. 한쪽이라도 없으면 None."""
    if rows_empty is None or rows_gold is None:
        return None
    return (bool(rows_empty["resolved"]), bool(rows_gold["resolved"]))


def classify_ab(a_pair, b_pair, audit_pair=None, local_pair=None):
    """A/B 판정 쌍 분류. 반환 문자열:
      'site_effect'   : A != B  (system_site_packages 가 판정을 바꿈)
      'no_site_effect': A == B
      'incomplete'    : A 또는 B 가 없음
    """
    if a_pair is None or b_pair is None:
        return "incomplete"
    return "site_effect" if a_pair != b_pair else "no_site_effect"
