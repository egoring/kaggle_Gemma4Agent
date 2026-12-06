"""analysis/v75sib_extra.py : compare_v75sib 사후 보조표(판정 아님, v75sib_verdict.py 사전 등록 판정은 바꾸지 않는다). t_d520dce4.

C(조작 확인)가 0.467(7/15)로 기준 0.5 바로 아래라서, 실행마다 '첫 소스 편집 뒤 grep 명령'과 그 검색어·에이전트 패치 식별자 겹침을 풀어 적는다.
정답 패치·이슈 본문은 읽지도 출력하지도 않는다(에이전트 명령과 에이전트 패치의 식별자만).
사용: python analysis/v75sib_extra.py --new-raw results/compare_v75sib/raw/compare
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v75sib_verdict as V  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-raw", required=True)
    a = ap.parse_args()
    bdir = os.path.join(a.new_raw, "v75_nog_sibling", "runs")
    tot = {"gitgrep_after": 0, "grep_after": 0, "hit": 0, "n": 0, "gitgrep_any": 0}
    for rn in sorted(os.listdir(bdir)):
        idx, iid = rn.split("_", 1)
        if iid not in V.CORE_TASKS:
            continue
        rd = os.path.join(bdir, rn)
        tp = os.path.join(rd, "traces", f"trace_{iid}.json")
        pd = os.path.join(rd, "patches")
        patch = "".join(V._read(os.path.join(pd, f)) for f in sorted(os.listdir(pd))) if os.path.isdir(pd) else ""
        trace = json.load(open(tp, encoding="utf-8"))
        steps = trace.get("steps", [])
        k = V.first_src_edit_index(steps)
        ids = V.agent_ids_of_patch(patch)
        info = V.grep_after_edit(trace, patch)
        cmds = []   # (step idx, 편집 뒤 여부, 명령)
        for i, s in enumerate(steps):
            for tc in s.get("tool_calls") or []:
                if tc.get("function_name") != "run_command":
                    continue
                cmd = (tc.get("arguments") or {}).get("command")
                if isinstance(cmd, str) and V.GREP_RE.search(cmd):
                    cmds.append((i, k is not None and i > k, cmd))
        tot["n"] += 1
        tot["grep_after"] += int(info["grep_after"])
        tot["hit"] += int(info["hit"])
        gg_after = any(after and "git grep" in c for _, after, c in cmds)
        tot["gitgrep_after"] += int(gg_after)
        tot["gitgrep_any"] += int(any("git grep" in c for _, _, c in cmds))
        print(f"run {idx} {iid}: 첫 편집 step={k}, 전체 step={len(steps)}, 패치 식별자 {len(ids)}개, 편집 뒤 grep={info['grep_after']}, 겹침(hit)={info['hit']}, 편집 뒤 `git grep`={gg_after}")
        for i, after, c in cmds:
            pats = V.grep_patterns(c)
            ov = sorted(V.ids_of(pats) & ids)
            print(f"   step {i:>2} {'편집뒤' if after else '편집전'} cmd={c[:160]!r} 검색어={pats} 겹침={ov}")
        if not cmds:
            print("   (grep 명령 없음)")
    print(f"합계(CORE {tot['n']}실행): 편집 뒤 grep {tot['grep_after']} / 편집 뒤 `git grep` {tot['gitgrep_after']} / 어느 때든 `git grep` {tot['gitgrep_any']} / hit(C 분자) {tot['hit']}")


if __name__ == "__main__":
    main()
