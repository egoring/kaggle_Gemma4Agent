"""audit_cause_compare.py : audit_cause 커널 결과(A/B) + 로컬 0.2.11 Docker + 감사/controls 비교 (kanban t_9ad31838).

결과 보기 전에 고정한 규칙 (태스크 본문):
  과제 판정 = (empty resolved, gold resolved) 쌍. 'valid' = empty FAIL & gold PASS.
  H1 분모 = Kaggle 감사 r1 에서 valid 이고 controls_v1 에서는 valid 가 아닌 fastapi 과제(= configs/audit_cause_S.json 의 kaggle_only_fastapi).
  H1 성립(과제 단위) = A gold PASS & A 샌드박스에서 typing_inspection 이 호스트 경로(샌드박스 venv 밖)로 import 됨 & B gold FAIL. 기준: 분모의 >= 90%.
  대조 유지 = configs/audit_cause_S.json 의 controls 에서 A 판정 쌍 == 감사 r1 판정 쌍 인 과제 수 / 대조 수 (전부 일치해야 실행 유효).
결과를 본 뒤에 추가한 보조 분석 (위 기준은 바꾸지 않았다. 결과 문서에 '사후'로 표시):
  B 교락 확인: B 샌드박스 venv 에 pip·pytest 가 없어 B 의 gold FAIL 이 typing_inspection 부재 때문인지 가릴 수 없다 -> B 테스트 꼬리에서 pytest 부재 수를 센다.
  H1b(교락 없는 출처 증거) = A gold PASS & 로컬 0.2.11 Docker gold FAIL & Docker 로그의 'No module named X' 의 X 가 호스트 pip list 에 있고 A 프로브에서 호스트 경로.
  칸 단위 설명(과제당 empty/gold 2칸, A 와 로컬 0.2.11 이 다른 칸): A 칸 PASS & 로컬 칸 FAIL & 그 로그에 'No module named X', X 가 호스트에 있음 -> 'host:X' 로 설명.
  그 밖의 다른 칸 = 미설명. 과제 분류: same_as_docker(A==로컬) / host_env(차이 칸의 Docker 첫 실패 모듈이 호스트에 있음. 원인 확정이 아니라 '첫 실패 모듈'일 뿐) / unexplained.
  주의: typing_inspection 은 충분조건이 아니다(controls_v3_r1 에서 H1 분모 gold PASS 8/28).
사용: .venv/bin/python analysis/audit_cause_compare.py [--kaggle-dir results/audit_cause/audit] [--local-dir results/audit_cause/local_h0211] [--json out.json]
"""
import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "audit"))
import cause_lib as CL  # noqa: E402
import select_s as SS  # noqa: E402

CONDS = ("empty", "gold")
UNEXPLAINED_FOCUS = ["requests_7309", "requests_7315", "requests_7427", "requests_6644", "rich_3468", "rich_4079", "fastapi_14077"]
MOD_DIST = {"attr": "attrs", "typing_inspection": "typing-inspection", "pydantic_core": "pydantic-core"}


def pair_str(p):
    return "-" if p is None else f"{'P' if p[0] else 'F'}/{'P' if p[1] else 'F'}"   # empty/gold


def load_probes(path):
    """probes.jsonl -> {(tag, iid): record} (gold 행 우선, 없으면 empty)."""
    out = {}
    p = Path(path)
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            continue
        k = (r.get("tag"), r.get("instance_id"))
        if k not in out or r.get("cond") == "gold":
            out[k] = r
    return out


def host_names(dump):
    """dump_env.json -> 호스트 pip list 의 정규화 이름 집합."""
    pl = ((dump or {}).get("host") or {}).get("pip_list")
    if not isinstance(pl, list):
        return set()
    return {str(p["name"]).lower().replace("_", "-") for p in pl}


def host_has(mod, names):
    return MOD_DIST.get(mod, mod).lower().replace("_", "-") in names


def local_missing_modules(base, root=ROOT):
    """로컬 controls 행의 log_path 로그에서 {(id, cond): 'No module named X' 의 X}."""
    out = {}
    for cond in CONDS:
        for i, r in SS.load_rows(Path(base) / f"{cond}.jsonl").items():
            lp = r.get("log_path")
            if lp and (Path(root) / lp).exists():
                out[(i, cond)] = CL.parse_missing_module((Path(root) / lp).read_text(encoding="utf-8", errors="replace"))
    return out


def analyze(S, pairs, rows, probes, local_mod=None, hnames=frozenset()):
    """S: configs/audit_cause_S.json. pairs: {A,B,audit,local,v1,v3: {id: (e, g)}}. rows: {'A'|'B': {cond: {id: row}}}.
    probes: load_probes. local_mod: {(id, cond): 모듈|None}. hnames: 호스트 pip 이름 집합. 순수 계산."""
    local_mod = local_mod or {}
    ids = S["S"]
    T = {}
    for i in ids:
        a, b, au, lo, v1, v3 = (pairs[k].get(i) for k in ("A", "B", "audit", "local", "v1", "v3"))
        oa = (probes.get(("A", i)) or {}).get("origins") or {}
        ob = (probes.get(("B", i)) or {}).get("origins") or {}
        b_tail = (rows["B"]["gold"].get(i) or {}).get("test_tail") or ""
        cells = {}
        if a is not None and lo is not None:
            for k, c in enumerate(CONDS):
                if a[k] == lo[k]:
                    continue
                x = local_mod.get((i, c))
                ok = c == "gold" and bool(a[k]) and not lo[k] and bool(x) and host_has(x, hnames) and (x not in oa or oa[x] == "host")   # 모듈 부재는 gold 칸의 Docker 실패만 설명한다(Kaggle empty PASS 는 설명하지 못함)
                cells[c] = f"host:{x}" if ok else "unexplained"
        if a is not None and lo is not None and a == lo:
            cls = "same_as_docker"
        elif not cells:
            cls = "incomplete"
        else:
            cls = "unexplained" if "unexplained" in cells.values() else "host_env"
        gx = local_mod.get((i, "gold"))
        T[i] = {"audit": au, "A": a, "B": b, "local": lo, "v1": v1, "v3": v3, "site": CL.classify_ab(a, b),
                "A_repro_audit": a is not None and a == au,
                "ti_origin_A": oa.get("typing_inspection"), "ti_origin_B": ob.get("typing_inspection"),
                "h1_member": i in S["kaggle_only_fastapi"],
                "h1": bool(a and b and a[1] and oa.get("typing_inspection") == "host" and not b[1]),
                "h1b": bool(a and lo and a[1] and not lo[1] and gx and host_has(gx, hnames) and oa.get(gx, "host") == "host"),
                "B_no_pytest": "No module named pytest" in b_tail or "No module named 'pytest'" in b_tail,
                "docker_missing_gold": gx, "cells": cells, "cause": sorted({v.split(":", 1)[1] for v in cells.values() if v.startswith("host:")}),
                "class": cls}
    ctrl = S["controls"]
    mem = [i for i in ids if T[i]["h1_member"]]
    summ = {
        "n_S": len(ids), "n_jobs_expected": len(ids) * 4,
        "n_jobs_done": sum(len(rows[t][c]) for t in ("A", "B") for c in CONDS),
        "controls": ctrl, "controls_match": sum(T[i]["A_repro_audit"] for i in ctrl if i in T), "controls_n": len(ctrl),
        "h1_denominator": len(mem), "h1_ok": sum(T[i]["h1"] for i in mem),
        "h1_ti_host_A": sum(T[i]["ti_origin_A"] == "host" for i in mem), "h1_B_gold_fail": sum(bool(T[i]["B"]) and not T[i]["B"][1] for i in mem),
        "h1_A_gold_pass": sum(bool(T[i]["A"]) and T[i]["A"][1] for i in mem),
        "h1b_ok": sum(T[i]["h1b"] for i in mem),
        "h1_v3_gold_pass": sum(bool(T[i]["v3"]) and bool(T[i]["v3"][1]) for i in mem),
        "B_rows_no_pytest": sum(T[i]["B_no_pytest"] for i in ids), "B_gold_pass": sum(bool(T[i]["B"]) and T[i]["B"][1] for i in ids),
        "B_matches_docker": sum(T[i]["B"] is not None and T[i]["B"] == T[i]["local"] for i in ids),
        "A_matches_docker": sum(T[i]["A"] is not None and T[i]["A"] == T[i]["local"] for i in ids),
        "A_repro_audit": sum(T[i]["A_repro_audit"] for i in ids),
        "version_diff_pairs": sum(1 for i in ids if T[i]["local"] is not None and T[i]["v1"] is not None and T[i]["local"] != T[i]["v1"]),
        "version_diff_cells": sum((x != y) for i in ids if T[i]["local"] is not None and T[i]["v1"] is not None for x, y in zip(T[i]["local"], T[i]["v1"])),
        "class": dict(collections.Counter(T[i]["class"] for i in ids)),
        "unexplained": [i for i in ids if T[i]["class"] == "unexplained"],
        "docker_missing_gold": dict(collections.Counter(str(T[i]["docker_missing_gold"]) for i in ids)),
    }
    summ["h1_ratio"] = (summ["h1_ok"] / summ["h1_denominator"]) if summ["h1_denominator"] else None
    summ["h1b_ratio"] = (summ["h1b_ok"] / summ["h1_denominator"]) if summ["h1_denominator"] else None
    summ["h1_pass"] = summ["h1_ratio"] is not None and summ["h1_ratio"] >= 0.9
    summ["controls_valid"] = summ["controls_match"] == summ["controls_n"]
    return {"tasks": T, "summary": summ}


def render(res, dump=None):
    T, s = res["tasks"], res["summary"]
    out = [f"|S|={s['n_S']}  완료 {s['n_jobs_done']}/{s['n_jobs_expected']}  (A,B 채점 행 합)", ""]
    out.append("과제 | 감사r1 | A | B | 로컬0.2.11 | controls_v1 | 분류 | 칸별 | 기본 휠 Docker 첫 실패 모듈(원인 아님)")
    out.append("---|---|---|---|---|---|---|---|---")
    for i, t in T.items():
        out.append(f"{i} | {pair_str(t['audit'])} | {pair_str(t['A'])} | {pair_str(t['B'])} | {pair_str(t['local'])} | {pair_str(t['v1'])} | "
                   f"{t['class']} | {','.join(f'{c}={v}' for c, v in t['cells'].items()) or '-'} | {','.join(t['cause']) or '-'}")
    out.append("(쌍 표기: empty/gold, P=resolved)")
    out.append("")
    out.append(f"대조 {s['controls_n']}개 {s['controls']}: A==감사r1 {s['controls_match']}/{s['controls_n']} -> {'유효' if s['controls_valid'] else '실행 무효'}")
    out.append(f"A == 감사 r1 (S 전체): {s['A_repro_audit']}/{s['n_S']}")
    ratio = f"{s['h1_ratio']:.3f}" if s["h1_ratio"] is not None else "n/a"
    out.append(f"H1(규칙대로): {s['h1_ok']}/{s['h1_denominator']} = {ratio} (기준 >= 0.90 -> {'충족' if s['h1_pass'] else '미달'}); "
               f"A gold PASS {s['h1_A_gold_pass']}, A 에서 typing_inspection 호스트 경로 {s['h1_ti_host_A']}, B gold FAIL {s['h1_B_gold_fail']}")
    hb = f"{s['h1b_ratio']:.3f}" if s["h1b_ratio"] is not None else "n/a"
    out.append(f"[사후 보조] B 교락: B 행 중 pytest 부재 {s['B_rows_no_pytest']}/{s['n_S']}, B gold PASS {s['B_gold_pass']}/{s['n_S']}, B==로컬 Docker 쌍 {s['B_matches_docker']}/{s['n_S']}, A==로컬 Docker 쌍 {s['A_matches_docker']}/{s['n_S']}")
    out.append(f"[사후 보조] H1b(Docker 로그 모듈 부재 + 호스트 보유): {s['h1b_ok']}/{s['h1_denominator']} = {hb}; Docker gold 로그 모듈 부재 분포 {s['docker_missing_gold']}")
    out.append(f"[사후 보조] controls_v3_r1(typing_inspection 휠 있음)에서 H1 분모 gold PASS {s['h1_v3_gold_pass']}/{s['h1_denominator']}, 비모듈 실패 {s['h1_denominator'] - s['h1_v3_gold_pass']}/{s['h1_denominator']} -> typing_inspection은 충분조건이 아니다")
    out.append(f"로컬 0.2.7(controls_v1) vs 0.2.11 판정 쌍이 다른 과제 {s['version_diff_pairs']} / {s['n_S']} (칸 단위 {s['version_diff_cells']} / {2 * s['n_S']})")
    out.append(f"A/로컬 분류: {s['class']}")
    out.append(f"미설명 {len(s['unexplained'])}: {s['unexplained']}")
    if dump:
        a = dump.get("A", {})
        mods = (a.get("probe") or {}).get("mods", {})
        cfg = str(a.get("pyvenv_cfg"))
        out.append("덤프(A 샌드박스 1개): include-system-site-packages = " + next((ln.split('=')[1].strip() for ln in cfg.splitlines() if ln.startswith('include-system-site-packages')), '?'))
        for m in ("typing_inspection", "attr"):
            out.append(f"  호스트 {m}: {mods.get(m)}")
    return "\n".join(out)


def load_all(kaggle_dir, local_dir, root=ROOT):
    root = Path(root)
    S = json.loads((root / "configs/audit_cause_S.json").read_text())
    kd = Path(kaggle_dir)
    rows = {t: {c: SS.load_rows(kd / t / f"{c}.jsonl") for c in CONDS} for t in ("A", "B")}
    pairs = {}
    for t in ("A", "B"):
        e, g = rows[t]["empty"], rows[t]["gold"]
        pairs[t] = {i: (bool(e[i]["resolved"]), bool(g[i]["resolved"])) for i in e if i in g}
    pairs["audit"] = SS.pair_map(root / "results/audit_sandbox/audit/r1")
    pairs["local"] = SS.pair_map(local_dir)
    pairs["v1"] = SS.pair_map(root / "results/controls_v1")
    pairs["v3"] = SS.pair_map(root / "results/controls_v3_r1")
    local_mod = local_missing_modules(local_dir, root)
    probes = load_probes(kd / "probes.jsonl")
    dump_p = kd / "dump_env.json"
    dump = json.loads(dump_p.read_text()) if dump_p.exists() else None
    return S, pairs, rows, probes, local_mod, dump


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaggle-dir", default=str(ROOT / "results/audit_cause/audit"))
    ap.add_argument("--local-dir", default=str(ROOT / "results/audit_cause/local_h0211"))
    ap.add_argument("--json")
    args = ap.parse_args()
    S, pairs, rows, probes, local_mod, dump = load_all(args.kaggle_dir, args.local_dir)
    res = analyze(S, pairs, rows, probes, local_mod, host_names(dump))
    print(render(res, dump))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
