"""재생 지점 15곳 구성 + 메시지 복원 + 복원 검증 (t_a935a524). .venv_h0211/bin/python analysis/argtrace/build_sites.py

입력: data/argtrace/cases.jsonl, data/replay/{system,tools}_<bundle>.{txt,json}(dump_tools.py), 각 trace(ATIF)
출력(gitignore, 대회 데이터 포함): data/replay/sites.jsonl, data/replay/sites_report.json

- 깨진 10곳: replay_plan.select_sites(cases.jsonl, 10) 그대로.
- 정상 5곳: 같은 10개 trace 에서 edit_file/run_skill_script/write_file 호출이 1개뿐인 step 중
    · cases.jsonl(깨진 호출) 에 없고 인수 키가 식별자이며 문자열 값 끝에 꼬리 모양이 없는 것 (= 정상 파싱)
    · 그 step 의 프롬프트 토큰이 컨텍스트 압축(compaction) 이전인 것 (trace 에 압축 요약이 없어 이후 프롬프트는 복원할 수 없다)
  을 후보로 하고, 후보를 (trace, step) 정렬한 뒤 random.Random(0) 으로 섞어 앞에서부터 고르되 trace 당 최대 2곳.
- 메시지 복원: replay_plan.restore_messages. 시스템 메시지는 trace 것 대신 dump_tools.py 가 잡은 실제 요청의 system(스킬 안내 포함)으로 바꾼다.
- 조건 B: 시스템 프롬프트에서 백틱 문자만 지운다 (지운 개수·바이트 기록).
- 검증: Kaggle 모델 토크나이저의 chat_template 으로 렌더한 길이 vs trace 그 step 의 metrics.prompt_tokens, ±2% 이내여야 valid.
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay_plan as rp  # noqa: E402
import replay_lib as RL  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "data", "replay")
BUNDLE_KEY = {"v16": "v16_navskill", "v17": "v17_navskill2", "v9_budgetfit": "v9_budgetfit", "v10_temp10": "v10_temp10"}
TOK_DIR = os.path.join(ROOT, "data", "lora_p1", "tok", "serve_w4a16_ct")
TOOLS = ("edit_file", "run_skill_script", "write_file")
TOL = 0.02


def first_compaction_step(steps):
    """프롬프트 토큰이 직전보다 10% 넘게 줄어든 첫 step (ADK 이벤트 압축 흔적). 없으면 큰 수."""
    prev, first = 0, 10 ** 9
    for i, st in enumerate(steps):
        pt = (st.get("metrics") or {}).get("prompt_tokens")
        if pt:
            if prev and pt < prev * 0.9 and first == 10 ** 9:
                first = i
            prev = pt
    return first


def select_normal(broken_sites, cases, k=5, seed=0):
    broken_keys = {(c["trace"], c["step"]) for c in cases}
    traces = []
    for s in broken_sites:
        if s["trace"] not in traces:
            traces.append(s["trace"])
    site_of = {s["trace"]: s for s in broken_sites}
    pool = []
    for t in sorted(traces):
        steps = json.load(open(t, encoding="utf-8"))["steps"]
        fc = first_compaction_step(steps)
        for i, st in enumerate(steps):
            tcs = st.get("tool_calls") or []
            if len(tcs) != 1 or tcs[0]["function_name"] not in TOOLS or (t, i) in broken_keys or i >= fc:
                continue
            a = tcs[0].get("arguments") or {}
            if any(not RL.KEY_OK.match(str(x)) for x in a) or any(isinstance(v, str) and RL.TAIL.search(v) for v in a.values()):
                continue
            b = site_of[t]
            pool.append(dict(bundle=b["bundle"], task=b["task"], step=i, tool=tcs[0]["function_name"], kind="normal", dataset=b["dataset"], trace=t))
    rng = random.Random(seed)
    order = list(pool)
    rng.shuffle(order)
    picked, per = [], {}
    for p in order:
        if len(picked) >= k:
            break
        if per.get(p["trace"], 0) >= 2:
            continue
        per[p["trace"]] = per.get(p["trace"], 0) + 1
        picked.append(p)
    return picked, len(pool)


def to_local(msgs):
    out = []
    for m in msgs:
        m = json.loads(json.dumps(m))
        for tc in m.get("tool_calls") or []:
            tc["function"]["arguments"] = json.loads(tc["function"]["arguments"])
        out.append(m)
    return out


def main():
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(TOK_DIR)
    tpl = open(os.path.join(TOK_DIR, "chat_template.jinja"), encoding="utf-8").read()
    cases = [json.loads(l) for l in open(os.path.join(ROOT, "data/argtrace/cases.jsonl"), encoding="utf-8")]
    broken = rp.select_sites(os.path.join(ROOT, "data/argtrace/cases.jsonl"), 10)
    normal, pool_n = select_normal(broken, cases)
    rows, report = [], []
    for grp, lst in (("broken", broken), ("normal", normal)):
        for n, s in enumerate(lst, 1):
            key = BUNDLE_KEY[s["bundle"]]
            sysA = open(os.path.join(OUT, f"system_{key}.txt"), encoding="utf-8").read()
            sysB, nbt = RL.strip_backticks(sysA)
            msgs = rp.restore_messages(s["trace"], s["step"])
            assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user", [m["role"] for m in msgs[:3]]
            body = msgs[1:]
            tools = json.load(open(os.path.join(OUT, f"tools_{key}.json"), encoding="utf-8"))
            steps = json.load(open(s["trace"], encoding="utf-8"))["steps"]
            ptoks = (steps[s["step"]].get("metrics") or {}).get("prompt_tokens")
            lens = {}
            for cond, sysx in (("A", sysA), ("B", sysB)):
                txt = tok.apply_chat_template(to_local([{"role": "system", "content": sysx}] + body), tools=tools, tokenize=False,
                                              add_generation_prompt=True, chat_template=tpl, enable_thinking=True)
                lens[cond] = len(tok(txt, add_special_tokens=False)["input_ids"])
            ratio = None if not ptoks else lens["A"] / ptoks - 1
            valid = ratio is not None and abs(ratio) <= TOL
            sid = f"{'b' if grp == 'broken' else 'n'}{n:02d}_{s['bundle']}_{s['task']}_s{s['step']}"
            row = dict(site_id=sid, group=grp, bundle=s["bundle"], bundle_dir=key, dataset=s["dataset"], task=s["task"], step=s["step"], tool=s["tool"],
                       kind=s["kind"], trace=os.path.relpath(s["trace"], ROOT) if s["trace"].startswith(ROOT) else s["trace"],
                       system_A=sysA, system_B=sysB, messages=body, tools_file=f"tools_{key}.json",
                       n_backticks_removed=nbt, bytes_removed=len(sysA.encode()) - len(sysB.encode()),
                       trace_prompt_tokens=ptoks, render_tokens_A=lens["A"], render_tokens_B=lens["B"], render_vs_trace=ratio, valid=valid,
                       bundle_temperature=0.2 if s["bundle"] == "v9_budgetfit" else 1.0)
            rows.append(row)
            report.append({k: v for k, v in row.items() if k not in ("system_A", "system_B", "messages", "trace")})
    with open(os.path.join(OUT, "sites.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(dict(normal_pool_size=pool_n, sites=report), open(os.path.join(OUT, "sites_report.json"), "w"), ensure_ascii=False, indent=1)
    print(f"normal pool {pool_n} -> picked {len(normal)}")
    for r in report:
        print(f"{r['site_id']:42s} {r['tool']:17s} {r['kind']:10s} bt_removed={r['n_backticks_removed']:3d} bytes={r['bytes_removed']:3d} "
              f"trace_prompt={r['trace_prompt_tokens']} render_A={r['render_tokens_A']} ({r['render_vs_trace']:+.2%}) valid={r['valid']}")
    print("valid:", sum(r["valid"] for r in report), "/", len(report))


if __name__ == "__main__":
    main()
