"""LoRA v6 GPU 점검(t_c660c85f) 보고용 보조 집계 (판정에는 안 씀, 관문 아님).
입력: results/lora_v6_verify/raw (run_meta.json, harness/<arm>/traces/trace_<id>.json)
출력: ① 단계별 소요 시간 ② 두 팔의 첫 도구 호출 분포·submit_patch 호출 수·도구 합계
      ③ 빈 패치 3과제(두 팔)의 도구 호출 순서 ④ lora 팔 submit_patch 결과(patch_size)
읽은 것을 세기만 하고 원인은 판단하지 않는다.
"""
import collections
import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "results", "lora_v6_verify", "raw")
H = os.path.join(RAW, "harness")


def load(arm, t):
    return json.load(open(os.path.join(H, arm, "traces", f"trace_{t}.json")))


def names_of(d):
    out = []
    for st in d["steps"]:
        for tc in st.get("tool_calls") or []:
            out.append(tc.get("function_name") or tc.get("name"))
    return out


def brief(tc):
    fn = tc.get("function_name") or tc.get("name")
    a = tc.get("arguments") or {}
    x = ""
    if fn == "run_command":
        x = (a.get("command") or "")[:50].replace("\n", " ")
    elif fn in ("read_file", "write_file", "edit_file"):
        x = str(a.get("path") or a.get("file_path") or "")[-40:]
    return f"{fn}({x})"


def main():
    # ① 단계별 시간
    m = json.load(open(os.path.join(RAW, "run_meta.json")))
    stages = m.get("stages") or m.get("stage_times") or {}
    print("== stages (run_meta.json) ==")
    if isinstance(stages, dict):
        for k, v in stages.items():
            print(" ", k, json.dumps(v)[:200])
    elif isinstance(stages, list):
        for v in stages:
            print(" ", json.dumps(v)[:200])
    else:
        print("  (no stages key; keys:", list(m.keys())[:30], ")")

    tasks = sorted(os.path.basename(p)[6:-5] for p in glob.glob(os.path.join(H, "lora", "traces", "trace_*.json")))
    print("\n== first tool call / submit_patch per task / totals ==")
    for arm in ("base", "lora"):
        first = collections.Counter()
        sub = {}
        tot = collections.Counter()
        for t in tasks:
            names = names_of(load(arm, t))
            if names:
                first[names[0]] += 1
            sub[t] = names.count("submit_patch")
            tot.update(names)
        print(arm, "n_traces", len(tasks), "first tool:", dict(first))
        print("  submit_patch per task:", sub, "sum", sum(sub.values()))
        print("  totals:", dict(tot))

    print("\n== tool sequences, tasks with empty lora patch (rich_3063, rich_3480, rich_3772) ==")
    for t in ("rich_3063", "rich_3480", "rich_3772"):
        for arm in ("base", "lora"):
            d = load(arm, t)
            seq = []
            for st in d["steps"]:
                for tc in st.get("tool_calls") or []:
                    seq.append(brief(tc))
            print(f"{t} {arm} n={len(seq)}")
            print("   ", " | ".join(seq)[:1400])

    print("\n== lora submit_patch results (patch_size / files_changed in the following system step) ==")
    for t in tasks:
        d = load("lora", t)
        res = []
        steps = d["steps"]
        for i, st in enumerate(steps):
            for tc in st.get("tool_calls") or []:
                if (tc.get("function_name") or tc.get("name")) == "submit_patch":
                    # result is in a later system step whose observation extra.tool_name == submit_patch
                    for nx in steps[i + 1:i + 4]:
                        ob = nx.get("observation") or {}
                        if (ob.get("extra") or {}).get("tool_name") == "submit_patch":
                            try:
                                j = json.loads(ob.get("content") or "{}")
                                res.append(j.get("patch_size"))
                            except Exception:
                                res.append("?")
                            break
        if res:
            print(f"  {t}: submit_patch results patch_size {res}")


if __name__ == "__main__":
    main()
