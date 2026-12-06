"""v77_vs_verify_arm.py : v77_lora_v6 번들 vs GPU 점검 커널(kernels/lora_v6_verify)의 어댑터 팔 대조 (카드 t_5b944d9c). 읽기만 한다. 차이는 고치지 않고 표로만 낸다.

실행: .venv_h0211/bin/python -B analysis/claude_1115/v77_vs_verify_arm.py [검증 커널 py 경로]
점검 커널의 어댑터 팔은 kernels/lora_v6_verify/lora_v6_verify.py(src/lora_v6/verify_template.py 337행 근처)가 만든다:
  v10_temp10 텍스트 파일(BUNDLE_FILES) + agent.yaml 의 `model:` 줄 아래 `adapter: <ADAPTER_NAME>` + adapters/<ADAPTER_NAME>/{adapter_model.safetensors, adapter_config.json}(= kernel_sources 의 <ADAPTER_SUBDIR>/).
여기서는 커널 소스를 ast 로 읽어(실행 안 함) 같은 방식으로 어댑터 팔 폴더를 임시로 만들고, v77 번들과 바이트 단위로 대조한다.
"""
import ast
import hashlib
import shutil
import sys
from pathlib import Path

import yaml


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: loader.construct_scalar(node))  # `!include path` 는 경로 문자열로 읽는다


def yload(b):
    return yaml.load(b, Loader=_Loader)

ROOT = Path(__file__).resolve().parent.parent.parent
KERNEL = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kernels" / "lora_v6_verify" / "lora_v6_verify.py"
V77 = ROOT / "submissions" / "v77_lora_v6"
V10 = ROOT / "submissions" / "v10_temp10"
CKPTS = ROOT / "outputs" / "lora_v6"
SCRATCH = Path("~/.hermes/profiles/coder-bot/cache/scratch/v77/verify_arm")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# 1) 점검 커널에서 상수만 읽는다 (최상위 대입, literal_eval 가능한 것만)
tree = ast.parse(KERNEL.read_text(encoding="utf-8"))
K = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        try:
            K[node.targets[0].id] = ast.literal_eval(node.value)
        except Exception:
            pass
for need in ("BUNDLE_FILES", "BUNDLE_SHA", "ADAPTER_NAME", "ADAPTER_SUBDIR", "TPU_KERNEL_SLUG", "EXPECTED_ADAPTER_SHA", "V10_REQUEST", "LIMITS_MIN", "TASK_IDS"):
    assert need in K, f"kernel constant {need} not found"
kernel_sha = sha(KERNEL.read_bytes())
cfg_pins = sorted({m for m in __import__("re").findall(r"9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837", KERNEL.read_text(encoding="utf-8"))})

# 2) 어댑터 팔 폴더를 커널과 같은 방식으로 만든다 (adapter_model 은 kernel_sources 의 ADAPTER_SUBDIR, 로컬 사본 outputs/lora_v6/<SUBDIR> 로 대신한다)
ARM = SCRATCH / "arm"
if ARM.exists():
    shutil.rmtree(ARM)
for name, text in K["BUNDLE_FILES"].items():
    p = ARM / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
ay = (ARM / "agent.yaml").read_text(encoding="utf-8")
line = "model: gemma-4-31b-it-qat-w4a16-ct\n"
assert line in ay
(ARM / "agent.yaml").write_text(ay.replace(line, line + f"adapter: {K['ADAPTER_NAME']}\n", 1), encoding="utf-8")
(ARM / "adapters" / K["ADAPTER_NAME"]).mkdir(parents=True, exist_ok=True)
for f in ("adapter_model.safetensors", "adapter_config.json"):
    shutil.copy2(CKPTS / K["ADAPTER_SUBDIR"] / f, ARM / "adapters" / K["ADAPTER_NAME"] / f)

# 3) 대조
rows = []  # (항목, 점검 어댑터 팔, v77, 같음?)


def row(item, a, b, same=None):
    same = (a == b) if same is None else same
    rows.append((item, a, b, "같음" if same else "**다름**"))


def rd(root, rel):
    return (root / rel).read_bytes()


row("커널 py sha256", kernel_sha[:16] + "…", "(해당 없음)", True)
v10zip = hashlib.sha256((ROOT / "submissions" / "v10_temp10.zip").read_bytes()).hexdigest()
row("커널이 쓰는 기준 번들 zip sha(BUNDLE_SHA) vs v77 기준 v10_temp10.zip", K["BUNDLE_SHA"][:16] + "…", v10zip[:16] + "…", K["BUNDLE_SHA"] == v10zip)
for rel in ("prompts/system.md", "configs/sampling.yaml", "eval_config.yaml"):
    a, b = rd(ARM, rel), rd(V77, rel)
    row(f"{rel} (바이트)", sha(a)[:12] + f" {len(a)}B", sha(b)[:12] + f" {len(b)}B", a == b)
# agent.yaml: 어댑터 이름 줄만 달라야 한다
a_ay, b_ay = rd(ARM, "agent.yaml").decode(), rd(V77, "agent.yaml").decode()
row("agent.yaml (바이트)", sha(a_ay.encode())[:12], sha(b_ay.encode())[:12], a_ay == b_ay)
norm = lambda s, n: s.replace(f"adapter: {n}\n", "adapter: <NAME>\n")  # noqa: E731
row("agent.yaml (어댑터 이름 줄 제외)", "동일 여부", "동일 여부", norm(a_ay, K["ADAPTER_NAME"]) == norm(b_ay, "main_lora"))
row("어댑터 이름 (agent.yaml `adapter:` / adapters/<이름>/)", K["ADAPTER_NAME"], "main_lora")
# 도구, 샘플링, 평가 설정
tools_a, tools_b = yload(a_ay)["tools"], yload(b_ay)["tools"]
row("도구 목록(agent.yaml)", ",".join(tools_a), ",".join(tools_b))
req_tools = [t["function"]["name"] for t in __import__("json").loads(K["V10_REQUEST"])["tools"]]
row("도구 목록(점검 커널 오프라인용 V10_REQUEST, v77 agent.yaml 과)", ",".join(req_tools), ",".join(tools_b))
sa, sb = yload(rd(ARM, "configs/sampling.yaml")), yload(rd(V77, "configs/sampling.yaml"))
row("sampling.yaml 파싱값", str(sa), str(sb))
DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
def eval_used(root):
    raw = yload(rd(root, "eval_config.yaml")) or {}
    sec = raw.get("evaluation", raw)
    return {k: (sec[k] if k in sec and sec[k] is not None else d) for k, d in DEFAULTS.items()}
ea, eb = eval_used(ARM), eval_used(V77)
row("eval_config (timeout_seconds / max_tool_calls / max_time_minutes / max_turns)", f"{ea['timeout_seconds']} / {ea['max_tool_calls']} / {ea['max_time_minutes']} / {ea['max_turns']}",
    f"{eb['timeout_seconds']} / {eb['max_tool_calls']} / {eb['max_time_minutes']} / {eb['max_turns']}")
# V10_REQUEST 의 샘플링(오프라인 G1/G2 전용)과 sampling.yaml 의 관계(v77 쪽)
vr = __import__("json").loads(K["V10_REQUEST"])["sampling"]
row("오프라인 요청 샘플링(temperature/top_p/thinking_token_budget) vs sampling.yaml(temperature/top_p/thinking_budget)",
    f"{vr.get('temperature')}/{vr.get('top_p')}/{vr.get('thinking_token_budget')}", f"{sb.get('temperature')}/{sb.get('top_p')}/{sb.get('thinking_config', {}).get('thinking_budget')}")
# 어댑터 파일
for f in ("adapter_model.safetensors", "adapter_config.json"):
    a, b = rd(ARM / "adapters" / K["ADAPTER_NAME"], f), rd(V77 / "adapters" / "main_lora", f)
    row(f"어댑터 {f} sha256", sha(a)[:16] + "… " + f"{len(a):,}B", sha(b)[:16] + "… " + f"{len(b):,}B", a == b)
def _consts(p):
    out = {}
    for node in ast.parse(p.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except Exception:
                pass
    return out


NB = _consts(ROOT / "kernels" / "submit_v77_lora_v6" / "submit_v77_lora_v6.py")
row("어댑터 출처 (kernel_sources 슬러그 / 하위 폴더)", f"{K['TPU_KERNEL_SLUG']} / {K['ADAPTER_SUBDIR']}", f"{NB['SLUG']} / {NB['SUBDIR']}", (K["TPU_KERNEL_SLUG"], K["ADAPTER_SUBDIR"]) == (NB["SLUG"], NB["SUBDIR"]))
nb_sha = {k.rsplit("/", 1)[1]: v for k, v in NB["ADAPTERS"].items()}
row("어댑터 sha 고정: 점검 커널 EXPECTED_ADAPTER_SHA vs v77 노트북 ADAPTERS[adapter_model]", K["EXPECTED_ADAPTER_SHA"][:16] + "…", nb_sha["adapter_model.safetensors"][:16] + "…", K["EXPECTED_ADAPTER_SHA"] == nb_sha["adapter_model.safetensors"])
row("어댑터 config sha 고정(커널 안 문자열 대조)", "커널에 config sha 문자열 %d건 → 고정 없음(같은 폴더에서 복사만)" % len(cfg_pins) if not cfg_pins else "고정", "고정(ADAPTERS[adapter_config.json] = " + nb_sha["adapter_config.json"][:16] + "…)", bool(cfg_pins))
cfg = __import__("json").loads(rd(V77, "adapters/main_lora/adapter_config.json"))
cfg_a = __import__("json").loads(rd(ARM / "adapters" / K["ADAPTER_NAME"], "adapter_config.json"))
for k in ("r", "lora_alpha", "target_modules", "layers_to_transform", "lora_dropout", "use_rslora", "use_dora", "peft_type", "base_model_name_or_path"):
    row(f"adapter_config.{k}", str(cfg_a.get(k)) if k != "layers_to_transform" else f"{min(cfg_a[k])}~{max(cfg_a[k])} ({len(cfg_a[k])}층)",
        str(cfg.get(k)) if k != "layers_to_transform" else f"{min(cfg[k])}~{max(cfg[k])} ({len(cfg[k])}층)")
# 폴더 전체: 이름 매핑 후 파일 목록·바이트
def tree_map(root, name):
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root)).replace(f"adapters/{name}/", "adapters/<NAME>/")] = sha(p.read_bytes())
    return out
ta, tb = tree_map(ARM, K["ADAPTER_NAME"]), tree_map(V77, "main_lora")
tb_norm = dict(tb)
ta_norm = {k: (v if k != "agent.yaml" else sha(norm(a_ay, K["ADAPTER_NAME"]).encode())) for k, v in ta.items()}
tb_norm["agent.yaml"] = sha(norm(b_ay, "main_lora").encode())
row("폴더 전체(어댑터 이름 정규화 뒤 파일 목록·sha)", f"{len(ta)}파일", f"{len(tb)}파일", ta_norm == tb_norm)
unp = lambda root: sum(p.stat().st_size for p in root.rglob("*") if p.is_file())  # noqa: E731
row("압축 해제 크기 (이름 길이 `lora_v6` 7자 vs `main_lora` 9자 → agent.yaml 이 2 B 다름)", f"{unp(ARM):,} B", f"{unp(V77):,} B", unp(ARM) == unp(V77))

# 4) 공식 어댑터 발견(manifest) — 두 팔 모두
extra = []
try:
    from adk_submission import discover_adapters
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, build_submission_limits
    ma = discover_adapters(str(ARM), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    mb = discover_adapters(str(V77), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    fa = {n: (a.rank) for n, a in ma.adapters.items()}
    fb = {n: (a.rank) for n, a in mb.adapters.items()}
    row("discover_adapters 결과 (이름: rank)", str(fa), str(fb), list(fa.values()) == list(fb.values()))
    lim, _ = build_submission_limits()
    extra.append("공식 제한 중 어댑터 관련: " + str({k: v for k, v in vars(lim).items() if "adapter" in k.lower() or "lora" in k.lower()} if hasattr(lim, "__dict__") else lim))
    try:
        from adk_submission import VllmConfig, VllmServer
        mk = lambda man: VllmServer(VllmConfig(model="/MODEL", port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4", default_chat_template_kwargs={"enable_thinking": True},
                                           max_model_len=32768, dtype="bfloat16", gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
                                           tensor_parallel_size=4, startup_timeout=60, extra_args=[]), adapter_manifest=man).build_cmd()
        ca, cb = mk(ma), mk(mb)
        strip = None
        lora_flags = lambda c: [x for x in c if x.startswith("--") and ("lora" in x)]  # noqa: E731
        row("vLLM 명령의 LoRA 플래그(점검 커널과 같은 VllmConfig 로 만든 것)", str(lora_flags(ca)), str(lora_flags(cb)))
        row("vLLM --lora-modules 항목 수·모양(이름·경로를 <NAME>=<PATH> 로 정규화)", str(["<NAME>=<PATH>" for x in ca if x.startswith(K['ADAPTER_NAME'] + '=')]),
            str(["<NAME>=<PATH>" for x in cb if x.startswith('main_lora=')]))
        row("vLLM --lora-modules 이름", str([x.split('=')[0] for x in ca if x.startswith(K['ADAPTER_NAME'] + '=')]), str([x.split('=')[0] for x in cb if x.startswith('main_lora=')]))
        extra.append("vLLM 서버 플래그(--enable-lora/--max-loras/--max-lora-rank 등)는 스코어러가 정한다. 위 값은 점검 커널의 근사 설정으로 만든 명령이다.")
    except Exception as e:  # noqa: BLE001
        extra.append(f"vLLM build_cmd 대조 생략: {type(e).__name__}: {e}")
except Exception as e:  # noqa: BLE001
    extra.append(f"discover_adapters 대조 생략: {type(e).__name__}: {e}")

print(f"점검 커널: {KERNEL.relative_to(ROOT)} (sha256 {kernel_sha}); 어댑터 팔 폴더(임시): {ARM}")
print(f"v77: {V77.relative_to(ROOT)}")
print()
print("| 항목 | 점검 어댑터 팔 (lora_v6_verify) | v77_lora_v6 | 판정 |")
print("|---|---|---|---|")
for item, a, b, s in rows:
    print(f"| {item} | {a} | {b} | {s} |")
print()
diffs = [r for r in rows if r[3] != "같음"]
print(f"다른 항목 {len(diffs)}개:")
for r in diffs:
    print(f"- {r[0]}: 점검 {r[1]} / v77 {r[2]}")
for e in extra:
    print("참고:", e)
