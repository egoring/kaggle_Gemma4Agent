"""v18 조건 재생 GPU 결과 독립 재계산 (t_35a9712c) — python3 analysis/argtrace/recompute_v18_gpu.py [replay_raw.jsonl]

replay_raw.jsonl 의 원문 240개에 replay_v18_lib.sample_metrics(= classify_sample + C 지표)를 다시 적용한다.
커널이 저장한 판정 필드는 읽지 않고, 커널 요약(replay_summary.json)과 셀 단위로 비교한다.
대회 본문은 출력하지 않는다(예시는 값을 <code>로 가림).
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import replay_lib as RL  # noqa: E402
import replay_v18_lib as RL18  # noqa: E402

RAW = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data/replay_v18_gpu/replay_raw.jsonl")
SUMMARY = os.path.join(os.path.dirname(RAW), "replay_summary.json")
BUNDLE_TOOLS = {"v16": "v16_navskill", "v17": "v17_navskill2", "v9_budgetfit": "v9_budgetfit", "v10_temp10": "v10_temp10"}
INVALID = {"b05_v17_rich_3772_s29"}
SHELL_KW = ("python3", "python", "import", "from", "with", "assert", "open", "PY", "EOF", "sed", "grep", "cat", "cd", "pytest", "if", "print", "p", "s")


def load_json(rel):
    return json.load(open(os.path.join(ROOT, rel)))


def mask_value(v):
    out = []
    for ln in v.split("\n"):
        w = ln.strip().split(" ")[0] if ln.strip() else ""
        out.append(ln if (w in SHELL_KW and len(ln) < 60 and "=" not in ln and "(" not in ln) or ln.strip() in ("PY", "EOF") else ("    <code>" if ln.strip() else ""))
    return "\n".join(out)


def mask(text):
    """구조(도구 이름·키·구분자)만 남기고 값은 <code>. run_command 는 셸 골격(heredoc 표지)만 남긴다."""
    def sub(m):
        return '<|"|>' + mask_value(m.group(1)) + '<|"|>' if "\n" in m.group(1) or "<<" in m.group(1) else '<|"|><code><|"|>'
    return re.sub(r'<\|"\|>(.*?)<\|"\|>', sub, text, flags=re.S)


def pct(a, b):
    return "-" if not b else f"{a}/{b} = {a / b:.3f}"


def main():
    req = {k: RL.required_keys(load_json(f"data/replay/tools_{b}.json")) for k, b in BUNDLE_TOOLS.items()}
    req_c = RL.required_keys(load_json("data/replay/tools_v18_cmdedit.json"))
    rows = [json.loads(l) for l in open(RAW)]
    recs = []
    for r in rows:
        v = RL18.sample_metrics(r["text"], req_c if r["cond"] == "C" else req[r["bundle"]])
        v.update(site_id=r["site_id"], group=r["group"], cond=r["cond"], finish_reason=r["finish_reason"], sample=r["sample"], text=r["text"])
        recs.append(v)
    print(f"samples={len(recs)} cond={dict(collections.Counter(r['cond'] for r in recs))}")
    meta = {r["site_id"]: dict(group=r["group"], valid=r["site_id"] not in INVALID) for r in recs}
    S = RL18.summarize_v18([{k: v for k, v in r.items() if k != "text"} for r in recs], meta)
    K = json.load(open(SUMMARY))

    # 1) 커널 요약과 셀 단위 비교 (판정 관련 필드)
    keys = ("n_samples", "n_call", "n_broken", "n_no_call", "n_unparsed_call", "broken_closers", "tools", "shapes", "n_missing_tool", "missing_tools",
            "n_edit_attempt", "edit_kinds", "n_nonpython_edit", "n_syntax_checked", "n_syntax_valid", "n_count_assert_checked", "n_count_assert", "n_length")
    diffs = [(c, k, S["cells"][c].get(k), K["cells"][c].get(k)) for c in S["cells"] for k in keys if S["cells"][c].get(k) != K["cells"][c].get(k)]
    print(f"\n== 커널 요약과 셀 비교: 불일치 {len(diffs)}건 (셀 {len(S['cells'])}개 x 필드 {len(keys)}) ==")
    for d in diffs[:10]:
        print("  DIFF", d)
    print(f"  판정 재계산={S['verdict']} / 커널={K['verdict']} / 일치={S['PASS'] == K['PASS'] and S['FAIL'] == K['FAIL'] and S['parts'] == K['parts']}")

    # 2) 지점 그룹 x 조건 깨짐 비율
    print("\n== 지점 그룹 x 조건 깨짐 비율 (호출 있는 샘플 중 깨진 호출이 있는 샘플) ==")
    for g in ("broken", "normal"):
        for c in ("A2", "C"):
            x = S["cells"][f"{c}_{g}"]
            print(f"  {g:6s} {c:2s}: {pct(x['n_broken'], x['n_call'])}  closers={x['broken_closers']} shapes={x['shapes']} no_call={x['n_no_call']} unparsed={x['n_unparsed_call']} length={x['n_length']}")
    sv = S["sensitivity_valid_sites_only"]
    print(f"  (유효 14곳 민감도: R0'={sv['R0p']:.3f} PASS={sv['PASS']} parts={sv['parts']})")

    # 3) C 지표
    C = S["cells"]["C_all"]
    print("\n== C 지표 (전체 30 지점x조건 중 C 15곳, 샘플 120) ==")
    print(f"  호출 있는 샘플 {C['n_call']}/{C['n_samples']}, 도구 분포(샘플 수): {C['tools']}")
    print(f"  없는 도구(edit_file·write_file) 호출 샘플 {pct(C['n_missing_tool'], C['n_call'])}  {C['missing_tools']}")
    print(f"  run_command 호출 샘플 {C['n_run_command_sample']}, 편집 시도 {C['n_edit_attempt']} {C['edit_kinds']}, 비 python 편집 {C['n_nonpython_edit']}")
    print(f"  문법 유효 {pct(C['n_syntax_valid'], C['n_syntax_checked'])} (판정 분모 {C['n_syntax_checked']} < {RL18.EDIT_MIN_N} 이면 표본 부족)")
    print(f"  템플릿 assert(count==1) {pct(C['n_count_assert'], C['n_count_assert_checked'])}")
    for g in ("broken", "normal"):
        x = S["cells"][f"C_{g}"]
        print(f"  [{g}] tools={x['tools']} missing={x['missing_tools']} edit_attempt={x['n_edit_attempt']} syntax={x['n_syntax_valid']}/{x['n_syntax_checked']} assert={x['n_count_assert']}/{x['n_count_assert_checked']}")
    # 없는 도구 호출이 어느 지점(번들)에서 나오는가
    by = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        if r["cond"] == "C" and r["has_call"]:
            b = next(rr["bundle"] for rr in rows if rr["site_id"] == r["site_id"])
            by[b][1] += 1
            by[b][0] += bool(r["missing_tool_call"])
    print("  없는 도구 호출 샘플: 번들별(대화 기록의 과거 도구 영향 확인용)", {b: f"{a}/{n}" for b, (a, n) in sorted(by.items())})
    mt = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        if r["cond"] == "C" and r["has_call"]:
            mt[r["site_id"]][1] += 1
            mt[r["site_id"]][0] += bool(r["missing_tool_call"])
    print("  지점별:", {s: f"{a}/{n}" for s, (a, n) in sorted(mt.items()) if a})
    # run_skill_script 호출 (v16/v17 지점에서 스킬 안내 없이 부르는지)
    print("  C 에서 run_skill_script 호출 샘플:", sum("run_skill_script" in (RL._calls_via_server_path(r["text"])[0] and [n for n, _ in RL._calls_via_server_path(r["text"])[0]]) for r in recs if r["cond"] == "C" and r["has_call"]))

    # 4) PASS/FAIL 항목
    print("\n== 사전 등록 판정 ==")
    Ab, An, Cb, Cn = (S["cells"][k] for k in ("A2_broken", "A2_normal", "C_broken", "C_normal"))
    print(f"  R0' = A2 깨진 10곳 {pct(Ab['n_broken'], Ab['n_call'])} (>= 0.15 이면 판정 가능) -> {S['parts'] is not None}")
    print(f"  (1) C 깨진 10곳 {Cb['broken_frac']:.3f} <= 0.5 x {Ab['broken_frac']:.3f} = {0.5 * Ab['broken_frac']:.3f} -> {S['parts']['C_broken_le_half_A2_broken']}")
    print(f"  (2) C 정상 5곳 {Cn['broken_frac']:.3f} <= A2 정상 {An['broken_frac']:.3f} + 0.10 = {An['broken_frac'] + 0.10:.3f} -> {S['parts']['C_normal_le_A2_normal_plus_010']}")
    print(f"  (3) C 없는 도구 호출 {C['missing_tool_frac']:.3f} <= 0.10 -> {S['parts']['missing_tool_le_010']}")
    print(f"  (4) {S['parts']['syntax_valid_ge_080']}")
    print(f"  => {S['verdict']}")
    print("\n== A2 대 이전 A(재생 간 변동, 판정 외) ==")
    print(" ", json.dumps(S["between_replay_variation"], ensure_ascii=False))

    # 5) C 원문 예시 (값 가림): 편집 시도 1개 + 없는 도구 호출 1개
    print("\n== C 원문 예시 (값 <code>) ==")
    ex_edit = next((r for r in recs if r["cond"] == "C" and r["edit_attempt"]), None)
    ex_miss = next((r for r in recs if r["cond"] == "C" and r["missing_tool_call"]), None)
    for tag, r in (("편집 시도(run_command heredoc)", ex_edit), ("없는 도구 호출", ex_miss)):
        if r:
            print(f"-- {tag}: {r['site_id']} C sample {r['sample']} edit_kinds={r['edit_kinds']} syntax_valid={r['syntax_valid']} count_assert={r['count_assert']} missing={r['missing_tools']}")
            print(mask(r["text"])[:1500])


if __name__ == "__main__":
    main()
