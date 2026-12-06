"""analysis/v71late_grade.py : compare_v71late 실행 단위 V4 로컬 채점 (kanban t_3edebc7a).

runs/<NN>_<iid>/patches 를 실행마다 따로 src/grade_patches_v3.py(V4 환경)로 채점하고, 행에 run_index 를 붙여 하나의 jsonl 로 합친다.
사용: .venv/bin/python analysis/v71late_grade.py --bundle-dir <pull한 compare/v71_nog_time12> --out results/compare_v71late/v4_grade_v71_nog_time12.jsonl
패치 파일이 없는 실행(빈 패치)은 채점 행이 없다(판정에서 미해결로 센다).
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--python", default=sys.executable)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for rd in sorted((Path(a.bundle_dir) / "runs").iterdir()):
        idx_s, iid = rd.name.split("_", 1)
        pd = rd / "patches"
        if not pd.is_dir() or not any(pd.iterdir()):
            print("skip(no patch)", rd.name, flush=True)
            continue
        part = out.parent / f"_grade_run_{rd.name}.jsonl"
        cmd = [a.python, str(ROOT / "src" / "grade_patches_v3.py"), "--patches-dir", str(pd), "--out", str(part), "--v4-envs", str(ROOT / "configs" / "valset_v4_envs.json")]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        (out.parent / f"_grade_run_{rd.name}.log").write_text((r.stdout or "") + (r.stderr or ""))
        got = [json.loads(x) for x in part.read_text().splitlines() if x.strip()] if part.exists() else []
        if r.returncode != 0 or not got:
            got = [{"instance_id": iid, "resolved": False, "harness_error": True, "error": f"grader rc={r.returncode}"}]
        for g in got:
            g["run_index"] = int(idx_s)
            g["run_dir"] = rd.name
            rows.append(g)
        print(rd.name, [(g["instance_id"], g.get("resolved"), g.get("harness_error")) for g in got], flush=True)
    out.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in rows))
    print("wrote", out, len(rows), "rows; resolved", sum(bool(g.get("resolved")) for g in rows))


if __name__ == "__main__":
    main()
