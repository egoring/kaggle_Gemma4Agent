"""깨진 도구 호출 사례 수집 (t_741d8903). 출력 data/argtrace/cases.jsonl (gitignore 대상 — 대회 코드 조각 포함).

기준(analysis/malformed_args.py와 동일): 인수 키 중 식별자가 아닌 것이 있거나(bad_key),
관찰이 INVALID_ARGUMENTS / mandatory / missing required 거부(rejected, 한 step에 호출 1개일 때).
abv2는 표시용으로 edit/write의 'mandatory input parameters' 거부(missing_param)를 따로 표시한다.
"""
import glob, json, os, re, sys

KEY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
REJ = re.compile(r"invalid_arguments|mandatory|missing (?:required|mandatory)|required (?:argument|parameter)", re.I)
MISSING_PARAM = re.compile(r"mandatory input parameters", re.I)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCES = {
    "v16": [os.path.join(ROOT, "data/smoke_v16_gpu/smoke/v16_navskill/traces")],
    "v17": [os.path.join(ROOT, "data/smoke_v17_gpu/smoke/v17_navskill2/traces")],
    "abv2": sorted(glob.glob(os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/*/traces"))),
}


def collect():
    rows = []
    for ds, dirs in SOURCES.items():
        for d in dirs:
            bundle = d.split("/")[-2] if ds == "abv2" else ds
            for p in sorted(glob.glob(os.path.join(d, "trace_*.json"))):
                task = re.sub(r"^trace_|\.json$", "", os.path.basename(p))
                steps = json.load(open(p, encoding="utf-8")).get("steps", [])
                for i, s in enumerate(steps):
                    tcs = s.get("tool_calls") or []
                    obs = (s.get("observation") or {}).get("content")
                    o = obs if isinstance(obs, str) else json.dumps(obs, default=str)
                    for j, tc in enumerate(tcs):
                        a = tc.get("arguments")
                        why = []
                        if isinstance(a, dict) and any(not KEY_OK.match(str(k)) for k in a):
                            why.append("bad_key")
                        if len(tcs) == 1 and REJ.search(o or ""):
                            why.append("rejected")
                        if not why:
                            continue
                        rows.append(dict(
                            dataset=ds, bundle=bundle, task=task, repo=task.split("_")[0], step=i,
                            step_id=s.get("step_id"), call_idx=j, n_calls_in_step=len(tcs),
                            tool=tc.get("function_name"), args=a, why=why,
                            missing_param=bool(MISSING_PARAM.search(o or "")),
                            message=(o or "")[:600],
                            trace=p, thinking_msg_len=len(s.get("message") or ""),
                        ))
    return rows


if __name__ == "__main__":
    rows = collect()
    out = os.path.join(ROOT, "data/argtrace/cases.jsonl")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    from collections import Counter
    for ds in SOURCES:
        sub = [r for r in rows if r["dataset"] == ds]
        print(ds, len(sub), dict(Counter(r["tool"] for r in sub)), "missing_param:", sum(r["missing_param"] for r in sub))
    print("total", len(rows), "->", out)
