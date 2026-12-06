"""make_lorabench_kernel.py : G-1 어댑터 속도 재생 + 부착 확인 커널 생성 (kanban t_3042a301 — 파일만 만든다. Kaggle push·GPU 금지).

설계: t_ab5c0cfd §측정 설계(사전 등록). 템플릿 src/lorabench/lorabench_template.py, 판정 analysis/lorabench_summary.py(내장), 순수 로직 src/lorabench/lorabench_lib.py(내장),
가짜 어댑터 생성기 src/lora_dummy/make_dummy_adapter.py(내장 — 어댑터 파일 자체는 내장하지 않고 커널 안에서 다시 만든다: 구조 digest 를 대조).
재생 세트: abv2 v10_temp10 트레이스 34개 중 lorabench_lib.select_traces 규칙(에이전트 시간 200~330초, 압축 이전 유효 스텝 >= 12, fastapi/rich 각 1개 이상, 구간 중앙 265초에 가까운 순)으로 4개.
  유효 스텝 = 압축 이전 agent step 중 서버 렌더 토큰 수(Kaggle 모델 토크나이저의 chat_template 로 로컬 렌더)가 트레이스 prompt_tokens 와 ±2% 이내인 것.
입력(data/ 는 gitignore): ~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/{records.jsonl, v10_temp10/traces/*.json}, data/replay/{system,tools}_v10_temp10.*,
  data/lora_p1/tok/serve_w4a16_ct (토크나이저+chat_template), submissions/v21_loradummy (측정 전용 번들).
출력: data/lorabench/{sites.jsonl, selection.json} (gitignore), kernels/lorabench/{lorabench.py, kernel-metadata.json} (대회 데이터가 내장되므로 .gitignore, is_private=true).
이 데이터(트레이스에서 복원한 대화)는 속도 측정 전용이다 — 학습에 쓰지 않는다(AGENTS §1-5 와 무관).
결정적: 같은 입력이면 출력 바이트가 같다.
사용법: .venv_h0211/bin/python src/make_lorabench_kernel.py [out_dir]
"""
import base64
import glob
import gzip
import hashlib
import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "lorabench"))
sys.path.insert(0, str(ROOT / "src" / "lora_dummy"))
sys.path.insert(0, str(ROOT / "analysis" / "argtrace"))
import lorabench_lib as LB  # noqa: E402

ABV2 = Path(os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2"))
TOK_DIR = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct"
OUT_DIR = ROOT / "kernels" / "lorabench"
DATA_OUT = ROOT / "data" / "lorabench"
NOTEBOOK = "lorabench"
KERNEL_ID = "weense/gemma4-lorabench"
BUNDLE = "v21_loradummy"
ATTACH_TASKS = ["fastapi_14258", "rich_3905"]       # V4 과제 2개(짧은 것: v10 에이전트 63 s / 83 s). 모두 data/valset/valset_v4.txt 안
TOTAL_LIMIT_MIN = 170


def det_gzip(b: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as g:
        g.write(b)
    return buf.getvalue()


def to_local(msgs):
    out = []
    for m in msgs:
        m = json.loads(json.dumps(m))
        for tc in m.get("tool_calls") or []:
            tc["function"]["arguments"] = json.loads(tc["function"]["arguments"])
        out.append(m)
    return out


def load_traces():
    recs = {}
    for ln in (ABV2 / "records.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(ln)
        if r["bundle"] == "v10_temp10":
            recs[r["instance_id"]] = r
    traces = {}
    for p in sorted(glob.glob(str(ABV2 / "v10_temp10" / "traces" / "trace_*.json"))):
        iid = os.path.basename(p)[len("trace_"):-len(".json")]
        traces[iid] = (p, json.load(open(p, encoding="utf-8"))["steps"], recs[iid])
    return traces


def render_valid_steps(tok, tpl, system_txt, tools, path, steps, cand_steps):
    """후보 step 마다 로컬 렌더 토큰 수 vs 트레이스 prompt_tokens (±2%). 반환 {step: (render_tokens, ok)}"""
    import replay_plan as rp
    out = {}
    for i in cand_steps:
        msgs = rp.restore_messages(path, i)
        assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user", [m["role"] for m in msgs[:3]]
        full = [{"role": "system", "content": system_txt}] + msgs[1:]
        txt = tok.apply_chat_template(to_local(full), tools=tools, tokenize=False, add_generation_prompt=True, chat_template=tpl, enable_thinking=True)
        n = len(tok(txt, add_special_tokens=False)["input_ids"])
        ptoks = steps[i]["metrics"]["prompt_tokens"]
        out[i] = (n, abs(n / ptoks - 1) <= LB.TOL)
    return out


def prepare(render_check=True):
    """(sites_jsonl_bytes, tools(list), selection_report dict)"""
    import replay_plan as rp
    traces = load_traces()
    system_txt = (ROOT / "data/replay/system_v10_temp10.txt").read_text(encoding="utf-8")
    tools = json.loads((ROOT / "data/replay/tools_v10_temp10.json").read_text(encoding="utf-8"))
    tok = tpl = None
    if render_check:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(TOK_DIR))
        tpl = (TOK_DIR / "chat_template.jinja").read_text(encoding="utf-8")
    cands, valid, renders = [], {}, {}
    lo, hi = LB.AGENT_S_RANGE
    for iid, (path, steps, rec) in sorted(traces.items()):
        vs = LB.valid_steps(steps)
        in_range = lo <= rec["agent_wall_s"] <= hi
        if render_check and in_range and len(vs) >= LB.MIN_VALID_STEPS - 0:      # 범위 밖·스텝 부족 후보는 렌더 검사를 건너뛴다(어차피 탈락)
            rr = render_valid_steps(tok, tpl, system_txt, tools, path, steps, vs)
            renders[iid] = rr
            vs = [i for i in vs if rr[i][1]]
        valid[iid] = vs
        cands.append(dict(task=iid, repo_group="fastapi" if iid.startswith("fastapi") else "rich", agent_wall_s=rec["agent_wall_s"], n_valid=len(vs)))
    selected = LB.select_traces(cands)
    rows, report = [], []
    for iid in selected:
        path, steps, rec = traces[iid]
        vs = valid[iid]
        last = vs[-1]
        full = rp.restore_messages(path, last)
        full = [{"role": "system", "content": system_txt}] + full[1:]
        n_msgs = {}
        for i in vs:
            m = rp.restore_messages(path, i)
            assert len(m) <= len(full) and json.dumps(m[1:], sort_keys=True) == json.dumps(full[1:len(m)], sort_keys=True), f"{iid} step {i}: 접두 성질 위반"
            n_msgs[i] = len(m)
        reqs = [dict(step=i, n_msgs=n_msgs[i], completion_tokens=steps[i]["metrics"]["completion_tokens"], trace_prompt_tokens=steps[i]["metrics"]["prompt_tokens"],
                     render_tokens=(renders.get(iid, {}).get(i) or (None,))[0]) for i in vs]
        rows.append(dict(trace=iid, repo=traces[iid][2]["repo"], agent_wall_s=rec["agent_wall_s"], messages=full, requests=reqs))
        pt = [r["trace_prompt_tokens"] for r in reqs]
        report.append(dict(task=iid, agent_wall_s=rec["agent_wall_s"], n_requests=len(reqs), steps=[r["step"] for r in reqs], prompt_tokens_min=min(pt), prompt_tokens_max=max(pt),
                           completion_tokens_sum=sum(r["completion_tokens"] for r in reqs), completion_tokens_max=max(r["completion_tokens"] for r in reqs),
                           capped_requests=sum(r["completion_tokens"] > LB.MAX_TOKENS_CAP for r in reqs),
                           render_vs_trace_max_abs=None if not renders.get(iid) else round(max(abs(renders[iid][i][0] / steps[i]["metrics"]["prompt_tokens"] - 1) for i in vs), 4)))
    sites = ("\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows) + "\n").encode("utf-8")
    sel = dict(selected=selected, rule="lorabench_lib.select_traces: 에이전트 시간 200~330 s, 압축 이전 유효 스텝(렌더 ±2%) >= 12, 중앙 265 s 에 가까운 순, fastapi·rich 각 1개 이상",
               candidates=cands, per_trace=report, n_requests_per_arm=sum(r["n_requests"] for r in report))
    return sites, tools, sel


def bundle_files():
    root = ROOT / "submissions" / BUNDLE
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and "adapters" not in p.relative_to(root).parts:
            out[str(p.relative_to(root))] = p.read_text(encoding="utf-8")
    return out


def build(render_check=True):
    import make_dummy_adapter as MA
    sites, tools, sel = prepare(render_check)
    sites_sha = hashlib.sha256(sites).hexdigest()
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    tpl = rd("src/lorabench/lorabench_template.py")
    assert f"TOTAL_LIMIT_DEFAULT = {TOTAL_LIMIT_MIN} * 60" in tpl
    files = bundle_files()
    # v21 이 v10_temp10 과 (agent.yaml 의 adapter 한 줄을 빼고) 바이트 같은지 확인
    v10 = {str(p.relative_to(ROOT / "submissions/v10_temp10")): p.read_text(encoding="utf-8") for p in sorted((ROOT / "submissions/v10_temp10").rglob("*")) if p.is_file()}
    for k, v in v10.items():
        if k == "agent.yaml":
            assert files[k] == v.replace("model: gemma-4-31b-it-qat-w4a16-ct\n", "model: gemma-4-31b-it-qat-w4a16-ct\nadapter: attnmlp\n"), "agent.yaml 이 v10 + adapter 한 줄이 아님"
        else:
            assert files[k] == v, f"{k} 가 v10_temp10 과 다름"
    assert set(files) == set(v10)
    file_shas = {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in files.items()}
    digests = {v: MA.structure_digest(v) for v in MA.VARIANTS}
    src = (tpl.replace("__NOTEBOOK__", json.dumps(NOTEBOOK)).replace("__SITES_GZ_B64__", repr(base64.b64encode(det_gzip(sites)).decode()))
           .replace("__SITES_SHA__", repr(sites_sha)).replace("__TOOLS__", repr(json.dumps(tools, ensure_ascii=False)))
           .replace("__SELECTION__", repr(sel)).replace("__BUNDLE_FILES__", repr(files)).replace("__BUNDLE_SHAS__", repr(file_shas))
           .replace("__ADAPTER_DIGESTS__", repr(digests)).replace("__ATTACH_TASKS__", repr(ATTACH_TASKS))
           .replace("__SRC_LIB__", repr(rd("src/lorabench/lorabench_lib.py"))).replace("__SRC_ADAPTER__", repr(rd("src/lora_dummy/make_dummy_adapter.py")))
           .replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))).replace("__SRC_ABV2__", repr(rd("src/abv2/abv2_lib.py")))
           .replace("__SRC_SUMMARY__", repr(rd("analysis/lorabench_summary.py"))))
    assert "__SRC_" not in src and "__SITES" not in src and "__BUNDLE_" not in src and "__TOOLS__" not in src and "__SELECTION__" not in src and "__ATTACH" not in src and "__ADAPTER_" not in src
    meta = {
        "id": KERNEL_ID, "title": "gemma4-lorabench", "code_file": NOTEBOOK + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"], "kernel_sources": [],
        "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, sites, sel, sites_sha


def main(out_dir=OUT_DIR):
    src, meta, sites, sel, sites_sha = build()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    DATA_OUT.mkdir(parents=True, exist_ok=True)
    (DATA_OUT / "sites.jsonl").write_bytes(sites)
    (DATA_OUT / "selection.json").write_text(json.dumps(sel, indent=1, ensure_ascii=False), encoding="utf-8")
    (out_dir / (NOTEBOOK + ".py")).write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("selected:", sel["selected"])
    for t in sel["per_trace"]:
        print(f"  {t['task']}: agent {t['agent_wall_s']} s, 요청 {t['n_requests']}개, steps {t['steps']}, prompt {t['prompt_tokens_min']}~{t['prompt_tokens_max']}, completion 합 {t['completion_tokens_sum']}(max {t['completion_tokens_max']}, 상한 초과 {t['capped_requests']}), 렌더 편차 최대 {t['render_vs_trace_max_abs']}")
    print("요청 수/arm:", sel["n_requests_per_arm"], "; sites sha256", sites_sha)
    print("wrote", out_dir, len(src), "chars", len(src.encode()), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest())


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT_DIR)
