"""분류 함수 자체 검증 (t_a935a524 할 일 6) — python3 analysis/argtrace/test_classify.py

1) data/argtrace/cases.jsonl 162건 각각에 대해 reproduce.py 가 역구성한 원문(= 파서에 넣으면 관찰된 인수가 정확히 나오는 원문)을
   replay_lib.classify_sample 에 넣는다. 기대: 162/162 깨짐 (닫는 문자가 reproduce 의 기록과 같은지도 확인).
2) 그중 흡수 모양(control_fixed=True) 건은 틀린 닫는 문자를 <|"|> 로 고친 대조 원문을 만든다. 기대: 0/147 깨짐.
3) 지어낸 단위 예시(정상 / 백틱 / 큰따옴표 / 작은따옴표 / 키 따옴표 / 필수 키 누락 / 채널 안 호출 / 호출 없음).
대회 본문은 출력하지 않는다(건수만).
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reproduce as R  # noqa: E402
import replay_lib as RL  # noqa: E402

ROOT = R.ROOT
BUNDLE_TOOLS = {"v16": "v16_navskill", "v17": "v17_navskill2", "v9_budgetfit": "v9_budgetfit", "v10_temp10": "v10_temp10"}


def load_required():
    out = {}
    for k, b in BUNDLE_TOOLS.items():
        out[k] = RL.required_keys(json.load(open(os.path.join(ROOT, "data/replay", f"tools_{b}.json"))))
    return out


def winning_body(case):
    """reproduce.try_repro 와 같은 탐색으로 정확 일치한 원문 body 와 (흡수 모양이면) 같은 변형의 대조 body."""
    args, tool = case["args"] or {}, case["tool"]
    if R.classify(args) == "a":
        cands = R.invert_absorb(args)
        ctrl = R.invert_absorb(args, closer_override=R.D)
        for i, (_, body) in enumerate(cands):
            if R.parse(tool, body) == args:
                return body, ctrl[i][1]
    else:
        for _, body in R.invert_plain(args):
            if R.parse(tool, body) == args:
                return body, None
    return None, None


def main():
    req = load_required()
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "data/argtrace/cases.jsonl"), encoding="utf-8")]
    n_broken = n_total = 0
    miss, closer_mismatch = [], []
    ctrl_total = ctrl_broken = ctrl2_total = ctrl2_broken = 0
    ctrl2_why = []
    by_closer = collections.Counter()
    by_ds = collections.defaultdict(lambda: [0, 0])
    for c in rows:
        body, ctrl = winning_body(c)
        assert body is not None, ("역구성 실패", c["task"], c["step"])
        key = c["dataset"] if c["dataset"] != "abv2" else c["bundle"]
        r = RL.classify_sample("<|channel>thought\nx<channel|>" + R.wrap(c["tool"], body), req[key])
        n_total += 1
        by_ds[c["dataset"]][1] += 1
        if r["broken"]:
            n_broken += 1
            by_ds[c["dataset"]][0] += 1
            by_closer[r["closer"]] += 1
        else:
            miss.append((c["task"], c["step"], c["tool"], r["status"]))
        if R.classify(c["args"] or {}) == "a" and r["closer"] != R.CLOSER_NAME[R.closer_of(c["args"])]:
            closer_mismatch.append((c["task"], c["step"], r["closer"]))
        if ctrl is not None:
            # 대조 1 (카드 정의, reproduce.py 의 control_fixed 와 같은 구성): 틀린 닫는 문자를 <|"|> 로 고친 최소 원문 `키:<|"|>값<|"|>,다음키:<|"|>v<|"|>`
            ok_k, ok_v = [(kk, vv) for kk, vv in (c["args"] or {}).items() if isinstance(vv, str) and R.TAIL.search(vv)][0]
            m = R.TAIL.search(ok_v)
            mini = f"{ok_k}:{R.D}{ok_v[: m.start()]}{R.D},{m.group(2)}:{R.D}v{R.D}"
            ctrl_total += 1
            rc = RL.classify_sample("<|channel>thought\nx<channel|>" + R.wrap(c["tool"], mini), {})
            ctrl_broken += rc["broken"]
            # 대조 2 (엄격, 참고): 정확 일치한 전체 원문에서 닫는 문자만 <|"|> 로 바꾼 것. 관찰 인수에 닫는 문자 오류와 무관한 비식별자 키(앞선 오류의 찌꺼기)가 이미 섞인 사례는 그 키가 남는다.
            rc2 = RL.classify_sample("<|channel>thought\nx<channel|>" + R.wrap(c["tool"], ctrl), req[key])
            ctrl2_total += 1
            ctrl2_broken += rc2["broken"]
            if rc2["broken"]:
                ctrl2_why.append((c["task"], c["step"], rc2["shape"]))
    print(f"깨진 원문 {n_broken}/{n_total} 깨짐 판정  (기대 162/162)  by_dataset(깨짐,전체)={dict(by_ds)}")
    print(f"  닫는 문자 분포 {dict(by_closer)}  닫는 문자 불일치 {len(closer_mismatch)}  놓친 {len(miss)} {miss[:5]}")
    print(f"대조 1 (카드 정의: 최소 원문, 닫는 문자만 <|\"|>로 고침) {ctrl_broken}/{ctrl_total} 깨짐 판정  (기대 0/147)")
    print(f"대조 2 (엄격·참고: 전체 원문에서 닫는 문자만 <|\"|>로 고침) {ctrl2_broken}/{ctrl2_total} 깨짐  {ctrl2_why[:8]}")

    D = R.D
    W = lambda body, t="edit_file": "<|channel>thought\nx<channel|>" + R.wrap(t, body)  # noqa: E731
    reqx = {"edit_file": {"filepath", "new_string", "old_string"}, "run_skill_script": {"file_path", "skill_name"}, "read_file": {"filepath"}}
    unit = {
        "정상 3키": (W(f"filepath:{D}a.py{D},new_string:{D}x = 1{D},old_string:{D}x = 0{D}"), "clean", "delim"),
        "정상 코드에 쉼표·콜론": (W(f"filepath:{D}a.py{D},new_string:{D}def f(a: int, b: str): pass{D},old_string:{D}pass{D}"), "clean", "delim"),
        "깨짐 백틱(중간 키)": (W(f"filepath:{D}a.py{D},new_string:{D}x = 1`,old_string:{D}x = 0{D}"), "broken", "backtick"),
        "깨짐 큰따옴표": (W(f'filepath:{D}a.py{D},new_string:{D}x = 1",old_string:{D}x = 0{D}'), "broken", "dquote"),
        "깨짐 작은따옴표": (W(f"filepath:{D}a.py{D},new_string:{D}x = 1',old_string:{D}x = 0{D}"), "broken", "squote"),
        "깨짐 skill 접합부": (W(f"args:[{D}v.py:1-5{D}],file_path:{D}scripts/v.py`,skill_name:{D}nav{D}", "run_skill_script"), "broken", "backtick"),
        "깨짐 키 따옴표": (W(f'filepath:{D}a.py{D},start_line":10,end_line":20', "read_file"), "broken", "key_quote"),
        "깨짐 필수 키 누락만": (W(f"filepath:{D}a.py{D},new_string:{D}x{D}"), "broken", "none"),
        "채널 안 호출(소실)": ("<|channel>thought\nplan<|tool_call>call:edit_file{filepath:" + D + "a" + D + "}<tool_call|>", "mre_dropped", "none"),
        "호출 없음": ("<|channel>thought\nplan<channel|>그냥 텍스트", "no_call", "none"),
        # --- round 1 리뷰 probe (닫는 문자 오판 구멍) ---
        "P1 흡수+숫자 값(백틱)": (W(f"filepath:{D}a.py`,start_line:5,end_line:10", "read_file"), "broken", "backtick"),
        "P11 흡수+숫자 값(큰따옴표)": (W(f'filepath:{D}a.py",start_line:5,end_line:10', "read_file"), "broken", "dquote"),
        "P2 마지막 키 백틱": (W(f"filepath:{D}a.py{D},new_string:{D}x{D},old_string:{D}y`"), "broken", "backtick"),
        "P3 단일 키 백틱": (W(f"filepath:{D}a.py`", "read_file"), "broken", "backtick"),
        "P4 쉼표 앞 공백": (W(f"filepath:{D}a.py{D},new_string:{D}x` ,old_string:{D}y{D}"), "broken", "backtick"),
        "P6 앞 코드에 따옴표+쉼표": (W(f'filepath:{D}a.py{D},old_string:{D}a = "x", b: int{D},new_string:{D}z`,old_string:{D}y{D}'), "broken", "backtick"),
        "P10 마지막 filepath 백틱": (W(f"start_line:5,filepath:{D}a.py`", "read_file"), "broken", "backtick"),
        "P12 쉼표 앞 공백 정상 코드": (W(f"filepath:{D}a.py{D},new_string:{D}f(a , b: int){D},old_string:{D}pass{D}"), "clean", "delim"),
    }
    # tool_call 있으나 파싱 0개 (잘림) -> unparsed_call, R0 분모 제외
    unit["P9 잘린 호출"] = ("<|channel>thought\nx<channel|><|tool_call>call:edit_file{filepath:" + D + "a.p", "unparsed_call", "none")
    ok = True
    for name, (raw, st, cl) in unit.items():
        r = RL.classify_sample(raw, reqx)
        good = r["status"] == st and r["closer"] == cl
        ok &= good
        print(f"  단위 {'OK ' if good else 'NG '} {name}: status={r['status']} closer={r['closer']} (기대 {st}/{cl})")
    final = n_broken == 162 and n_total == 162 and ctrl_total == 147 and ctrl_broken == 0 and not closer_mismatch and ok
    print("RESULT", "PASS" if final else "FAIL")
    return 0 if final else 1


if __name__ == "__main__":
    sys.exit(main())
