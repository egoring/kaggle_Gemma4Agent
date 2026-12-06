"""audit_compare.py : Kaggle CPU 감사 커널 결과 vs 로컬 V3 판정 비교 (kanban t_621917c8).

판정 규칙(결과를 보기 전에 고정, 태스크 본문):
  과제별 Kaggle 판정 = (empty, gold) x 2회차. 한 조건의 두 회차 resolved 가 다르면 그 조건은 '불안정'.
  로컬 V3 판정 = V3b 환경 기준: on_startup 과제(configs/valset_v3b_starlette.json)는 controls_v3b_old_r1/r2, 나머지는 controls_v3_r1/r2.
                 로컬 조건 판정도 두 회차가 같아야 PASS/FAIL, 다르면 '불안정'(분류에서 제외, 따로 센다).
  FP(가짜 통과) = Kaggle empty PASS(두 회차 일치) & 로컬 empty FAIL
  FN(가짜 실패) = Kaggle gold FAIL(두 회차 일치) & 로컬 gold PASS
  D = |FP 과제 ∪ FN 과제| (과제 단위, 중복 제외).  D>=5 / D<5 의 해석은 reviewer·사용자가 한다. 이 스크립트는 숫자만 낸다.
  Kaggle 유효 = empty FAIL & gold PASS, 두 회차 모두 일치.
사용: .venv/bin/python analysis/audit_compare.py [--kaggle-dir results/audit_sandbox/audit] [--json out.json]
"""
import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONDS = ("empty", "gold")
ROUNDS = ("r1", "r2")
PASS, FAIL, UNSTABLE, MISSING = "PASS", "FAIL", "UNSTABLE", "MISSING"
FOCUS = "fastapi_14851"


def load_jsonl(path):
    """줄 단위 JSON. 없는 파일 -> {}. 끊겨서 마지막 줄이 깨졌으면 그 줄은 버린다(부분 결과 처리). 같은 ID 가 반복되면 마지막 행."""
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
        out[r["instance_id"]] = r
    return out


def load_rounds(base, names=ROUNDS):
    """{round: {cond: {id: row}}} 를 base/<round>/<cond>.jsonl 에서."""
    return {r: {c: load_jsonl(Path(base) / r / f"{c}.jsonl") for c in CONDS} for r in names}


def load_local(root=ROOT):
    """로컬 V3 판정 원자료. 반환 {id: {round: {cond: row}}}. on_startup 과제는 v3b_old, 나머지는 v3."""
    root = Path(root)
    meta = json.loads((root / "configs/valset_v3b_starlette.json").read_text())
    names3 = ("controls_v3_r1", "controls_v3_r2")
    names3b = ("controls_v3b_old_r1", "controls_v3b_old_r2")
    v3 = load_rounds(root / "results", names3)
    v3b = load_rounds(root / "results", names3b)
    out = {}
    ids = set(v3[names3[0]]["empty"]) | set(v3[names3[0]]["gold"])
    for i in ids:
        src, names = (v3b, names3b) if i in meta else (v3, names3)
        out[i] = {f"r{k + 1}": {c: src[n][c].get(i) for c in CONDS} for k, n in enumerate(names)}
    return out


def cond_verdict(row_r1, row_r2):
    """두 회차 행 -> PASS / FAIL / UNSTABLE / MISSING. 한 회차라도 없으면 MISSING(부분 결과)."""
    if row_r1 is None or row_r2 is None:
        return MISSING
    a, b = bool(row_r1["resolved"]), bool(row_r2["resolved"])
    if a != b:
        return UNSTABLE
    return PASS if a else FAIL


def verdicts(per_round):
    """per_round = {round: {cond: row|None}} -> {cond: verdict}"""
    return {c: cond_verdict(per_round["r1"][c], per_round["r2"][c]) for c in CONDS}


def kaggle_by_id(rounds):
    """{round: {cond: {id: row}}} -> {id: {round: {cond: row|None}}} (어느 회차·조건에든 한 번이라도 나온 id)."""
    ids = set()
    for r in ROUNDS:
        for c in CONDS:
            ids |= set(rounds[r][c])
    return {i: {r: {c: rounds[r][c].get(i) for c in CONDS} for r in ROUNDS} for i in ids}


def classify(kv, lv):
    """kv, lv = {cond: verdict}. 반환 dict: fp, fn, kaggle_valid, unstable(Kaggle), local_unstable, missing (모두 bool)."""
    return {
        "fp": kv["empty"] == PASS and lv["empty"] == FAIL,
        "fn": kv["gold"] == FAIL and lv["gold"] == PASS,
        "kaggle_valid": kv["empty"] == FAIL and kv["gold"] == PASS,
        "unstable": UNSTABLE in kv.values(),
        "local_unstable": UNSTABLE in lv.values(),
        "missing": MISSING in kv.values(),
    }


def one_line(s, n=160):
    return " ".join(str(s or "").split())[:n]


def analyze(kaggle_rounds, local, v3b_ids, v2_ids, repo_of=lambda i: i.rsplit("_", 1)[0]):
    """순수 계산. kaggle_rounds: load_rounds 결과, local: load_local 결과, v3b_ids/v2_ids: 멤버 집합."""
    kag = kaggle_by_id(kaggle_rounds)
    ids = sorted(set(local) | set(kag))
    res = {"ids": ids, "tasks": {}}
    n_cells = n_agree = 0
    for i in ids:
        kv = verdicts(kag[i]) if i in kag else {c: MISSING for c in CONDS}
        lv = verdicts(local[i]) if i in local else {c: MISSING for c in CONDS}
        res["tasks"][i] = {"kaggle": kv, "local": lv, **classify(kv, lv)}
        for c in CONDS:
            if kv[c] != MISSING:
                n_cells += 1
                n_agree += kv[c] != UNSTABLE
    res["rows_done"] = sum(len(kaggle_rounds[r][c]) for r in ROUNDS for c in CONDS)
    res["agreement"] = (n_agree, n_cells)
    T = res["tasks"]
    res["FP"] = [i for i in ids if T[i]["fp"]]
    res["FN"] = [i for i in ids if T[i]["fn"]]
    res["D_ids"] = sorted(set(res["FP"]) | set(res["FN"]))
    res["D"] = len(res["D_ids"])
    res["unstable"] = [i for i in ids if T[i]["unstable"]]
    res["local_unstable"] = [i for i in ids if T[i]["local_unstable"]]
    res["missing"] = [i for i in ids if T[i]["missing"]]
    kvalid = {i for i in ids if T[i]["kaggle_valid"]}
    by_repo = collections.OrderedDict()
    for i in ids:
        dd = by_repo.setdefault(repo_of(i), {"total": 0, "kaggle_valid": 0, "local_v3b_valid": 0, "overlap": 0})
        dd["total"] += 1
        dd["kaggle_valid"] += i in kvalid
        dd["local_v3b_valid"] += i in v3b_ids
        dd["overlap"] += (i in kvalid) and (i in v3b_ids)
    res["by_repo"] = by_repo
    res["focus"] = {"id": FOCUS, "fp": FOCUS in res["FP"], "kaggle": T.get(FOCUS, {}).get("kaggle"), "local": T.get(FOCUS, {}).get("local")}
    dset = set(res["D_ids"])
    res["members_wrong"] = {"V2": sorted(dset & set(v2_ids)), "V3b": sorted(dset & set(v3b_ids))}
    return res


def _exit_str(rows):
    return "/".join(str(r["test_exit_code"]) if r else "-" for r in rows)


def render(res, kaggle_rounds, local, expected=516):
    out = []
    a, n = res["agreement"]
    out.append(f"완료된 (과제x조건x회차) {res['rows_done']} / {expected}")
    out.append(f"Kaggle 회차 간 일치율 (과제x조건, 두 회차 resolved 동일) {a}/{n}" + (f" = {a / n:.4f}" if n else ""))
    out.append(f"**D = FP + FN 과제 수 = {res['D']}**  (FP {len(res['FP'])}, FN {len(res['FN'])}, 불안정 {len(res['unstable'])}, 로컬 불안정 {len(res['local_unstable'])}, 결과 없음 {len(res['missing'])})")
    out.append("")
    out.append("저장소별 | 과제 | Kaggle 유효 | 로컬 V3b 유효 | 겹침")
    out.append("---|---|---|---|---")
    tot = collections.Counter()
    for r, dd in res["by_repo"].items():
        out.append(f"{r} | {dd['total']} | {dd['kaggle_valid']} | {dd['local_v3b_valid']} | {dd['overlap']}")
        tot.update(dd)
    out.append(f"합계 | {tot['total']} | {tot['kaggle_valid']} | {tot['local_v3b_valid']} | {tot['overlap']}")

    def listing(title, ids, kind):
        out.append("")
        out.append(f"{title}: {len(ids)}")
        for i in ids:
            kr = [kaggle_rounds[r][kind].get(i) for r in ROUNDS]
            lr = [local.get(i, {}).get(r, {}).get(kind) for r in ROUNDS]
            err = one_line(next((r.get("error") for r in kr if r and r.get("error")), ""))
            he = any(r and r.get("harness_error") for r in kr)
            out.append(f"- {i} [{kind}] Kaggle exit(r1/r2)={_exit_str(kr)} 로컬 exit(r1/r2)={_exit_str(lr)} harness_error={he} 오류: {err or '-'}")
    listing("FP (Kaggle empty PASS & 로컬 empty FAIL)", res["FP"], "empty")
    listing("FN (Kaggle gold FAIL & 로컬 gold PASS)", res["FN"], "gold")
    out.append("")
    out.append(f"Kaggle 불안정 ({len(res['unstable'])}):")
    for i in res["unstable"]:
        out.append(f"- {i} Kaggle={res['tasks'][i]['kaggle']}")
    out.append("")
    f = res["focus"]
    out.append(f"{f['id']} FP 재현: {'예' if f['fp'] else '아니오'}  Kaggle={f['kaggle']} 로컬={f['local']}")
    m = res["members_wrong"]
    out.append(f"공식 환경으로 쟀다면 틀렸을 판정 수(FP/FN 과제): V2 멤버 {len(m['V2'])} {m['V2']}, V3b 멤버 {len(m['V3b'])} {m['V3b']}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaggle-dir", default=str(ROOT / "results/audit_sandbox/audit"))
    ap.add_argument("--json")
    args = ap.parse_args()
    kr = load_rounds(args.kaggle_dir)
    local = load_local()
    v3b = set((ROOT / "data/valset/valset_v3b.txt").read_text().split())
    v2 = set((ROOT / "data/valset/valset_v2.txt").read_text().split())
    res = analyze(kr, local, v3b, v2)
    print(render(res, kr, local))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=list), encoding="utf-8")


if __name__ == "__main__":
    main()
