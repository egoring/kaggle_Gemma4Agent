"""도구별 '인수 경계가 깨진 호출' 집계 (kanban t_426ccd75, 참고용 — 판정 A/B/C에 쓰지 않음).

깨진 호출 = (a) 인수 키 중 식별자가 아닌 것(코드 조각·공백·따옴표 등)이 있거나,
            (b) 관찰이 INVALID_ARGUMENTS / mandatory / missing required 거부.
사용: python3 analysis/malformed_args.py <traces 폴더 또는 번들 결과 폴더> [-v]
"""
import glob, json, os, re, sys

KEY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
REJ = re.compile(r"invalid_arguments|mandatory|missing (?:required|mandatory)|required (?:argument|parameter)", re.I)


def count(folder, verbose=False):
    tdir = os.path.join(folder, "traces") if os.path.isdir(os.path.join(folder, "traces")) else folder
    per, per_task, rows = {}, {}, []
    for p in sorted(glob.glob(os.path.join(tdir, "trace_*.json"))):
        tid = re.sub(r"^trace_|\.json$", "", os.path.basename(p))
        for i, s in enumerate(json.load(open(p, encoding="utf-8")).get("steps", [])):
            tcs = s.get("tool_calls") or []
            obs = (s.get("observation") or {}).get("content")
            o = obs if isinstance(obs, str) else json.dumps(obs, default=str)
            for tc in tcs:
                a = tc.get("arguments")
                why = []
                if isinstance(a, dict) and any(not KEY_OK.match(str(k)) for k in a):
                    why.append("bad_key")
                if len(tcs) == 1 and REJ.search(o or ""):
                    why.append("rejected")
                if why:
                    n = tc.get("function_name")
                    per[n] = per.get(n, 0) + 1
                    per_task.setdefault(tid, {}); per_task[tid][n] = per_task[tid].get(n, 0) + 1
                    rows.append((tid, i, n, "+".join(why), json.dumps(a, ensure_ascii=False)[:90], (o or "")[:90].replace("\n", " ")))
    if verbose:
        for r in rows:
            print(*r, sep=" | ")
    return {"total": sum(per.values()), "by_tool": per, "by_task": per_task}


if __name__ == "__main__":
    print(json.dumps(count(sys.argv[1], "-v" in sys.argv), ensure_ascii=False, indent=1))
