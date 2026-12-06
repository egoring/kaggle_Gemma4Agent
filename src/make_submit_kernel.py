"""make_submit_kernel.py : kernels/submit_v1_public_top/ 의 script + metadata 생성 (Phase 0b)."""
import hashlib, json, sys
from pathlib import Path

# 인자: [bundle_name expected_sha256]. 생략하면 v1_public_top (기존 생성 결과와 동일).
V1_SHA = "f3534769cd8c7761b8ae83722b0f2fd381c0349587a10e84bd63e0554a4a7aa4"
BUNDLE, EXPECTED_SHA = (sys.argv[1], sys.argv[2]) if len(sys.argv) == 3 else ("v1_public_top", V1_SHA)
root = Path(__file__).resolve().parent.parent
d = root / "submissions" / BUNDLE
# __pycache__/.pyc 는 번들 내용이 아니다(git 추적 밖, zip 에도 없음). 로컬 실행 흔적 때문에 생성이 깨지지 않게 제외한다.
_all = [p for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
# v8 확장: adapters/ 아래 파일은 문자열로 내장하지 않는다(90 MB). 커널이 kernel_sources 입력에서 복사하고 sha256 을 검증한다.
# adapters/ 가 없는 번들(v1~v7b)은 ADAPTERS 가 비어 생성 결과가 이전과 바이트 동일하다.
ADAPTERS = {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in _all if p.relative_to(d).parts[0] == "adapters"}
files = {str(p.relative_to(d)): p.read_bytes().decode("utf-8") for p in _all if str(p.relative_to(d)) not in ADAPTERS}
body = "{\n" + "".join(f"    {k!r}: {v!r},\n" for k, v in files.items()) + "}"
src = '''# Gemma4 Agent submit: __BUNDLE__ (__DESC__)
#
# Sources (bundle contents copied from public notebooks; license not stated there):
# - https://www.kaggle.com/code/romanrozen/gemma-eda-baseline-for-a-start-lb-top-1
# - https://www.kaggle.com/code/lucifer19/black-cat-swe-agent-pack-instinct
#
# Writes only /kaggle/working/submission.zip (deterministic zip) and checks its sha256.
import hashlib, zipfile, os

EXPECTED = "__SHA__"
FILES = %s

out = "/kaggle/working/submission.zip"
os.makedirs("/kaggle/working", exist_ok=True)
with zipfile.ZipFile(out, "w") as z:
    for name, text in sorted(FILES.items()):
        i = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        i.compress_type = zipfile.ZIP_DEFLATED
        i.create_system = 3
        i.external_attr = 0o644 << 16
        z.writestr(i, text.encode("utf-8"))
b = open(out, "rb").read()
sha = hashlib.sha256(b).hexdigest()
print("submission.zip", len(b), "bytes sha256", sha)
if sha != EXPECTED:
    raise RuntimeError(f"sha256 mismatch: {sha} != {EXPECTED}")
print("sha256 OK; /kaggle/working:", os.listdir("/kaggle/working"))
''' % body
if ADAPTERS:
    # v8 형식: 어댑터는 kernel_sources 로 마운트된 weense/gemma4-lora-p1 출력에서 읽는다. 복사 전에 sha256 검증, 다르면 실패(zip 을 쓰지 않는다).
    src = src.replace("import hashlib, zipfile, os\n", "import glob, hashlib, zipfile, os\n").replace(
        "out = \"/kaggle/working/submission.zip\"\n",
        'ADAPTERS = %r  # 번들 상대경로 -> 기대 sha256 (파일은 kernel_sources 입력에서 읽는다)\n' % ADAPTERS + '''

def find_adapter(rel):
    # lora_p1 에서 쓴 탐색 방식: primary(알려진 경로) -> /kaggle/input/**/coder_lora/<파일> glob. 후보가 여러 개면 sha 가 기대값과 같은 것만 인정.
    name = rel.split("/")[-1]
    prim = [p for p in ("/kaggle/input/gemma4-lora-p1/v8_bundle/" + rel, "/kaggle/input/gemma4-lora-p1/adapters/coder_lora/" + name) if os.path.isfile(p)]
    globbed = sorted(glob.glob("/kaggle/input/**/coder_lora/" + name, recursive=True))
    for p in prim + globbed:
        if hashlib.sha256(open(p, "rb").read()).hexdigest() == ADAPTERS[rel]:
            return p
    raise RuntimeError(f"adapter {rel}: no candidate with expected sha256 {ADAPTERS[rel]} (primary={prim}, glob={globbed})")


BIN = {}
for rel in sorted(ADAPTERS):
    p = find_adapter(rel)
    BIN[rel] = open(p, "rb").read()
    print("adapter", rel, "<-", p, len(BIN[rel]), "bytes sha256 OK")

out = "/kaggle/working/submission.zip"
''').replace(
        "    for name, text in sorted(FILES.items()):\n",
        "    for name, text in sorted({**FILES, **BIN}.items()):\n",
    ).replace(
        "        z.writestr(i, text.encode(\"utf-8\"))\n",
        "        z.writestr(i, text if isinstance(text, bytes) else text.encode(\"utf-8\"))\n",
    )
IS_V1 = BUNDLE == "v1_public_top"
src = (src.replace("__SHA__", EXPECTED_SHA).replace("__BUNDLE__", BUNDLE)
       .replace("__DESC__", "public 0.12 bundle, byte-for-byte" if IS_V1 else "v1_public_top + eval_config.yaml (max_time_minutes only)"))
if BUNDLE in ("v9_budgetfit", "v10_temp10", "v11_tool40", "v12_noscratch", "v13_pub022", "v14_editfallback", "v15_time10", "v16_navskill", "v17_navskill2", "v18_cmdedit", "v22_ctx", "v23_sibling", "v24_2bfit", "v25_think2048", "v26_tools34", "v27_topp10", "v28_reviewtool", "v31_act", "v32_batch", "v35_hygiene", "v36_nograph", "v37_penalty", "v38_contract", "v39_donestop", "v40_edit9", "v41_gitstatus", "v42_testsel", "v43_altcause", "v45_ruleslim", "v46_argguard", "v47_notes", "v48_idris24", "v49_topk64", "v50_topp090", "v51_topk32", "v52_nog_topp090", "v53_nog_topk32", "v54_nog_argguard", "v55_issue_pin", "v59_fewshot_demo", "v60_nog_hygiene", "v61_nog_contract", "v62_nog_donestop", "v63_nog_gitstatus", "v64_nog_testsel", "v65_nog_altcause", "v66_nog_ruleslim", "v67_nog_cochange", "v68_nog_tools34", "v69_nog_time10", "v70_nog_time10_tools34", "v71_nog_time12", "v72_nog_tools40", "v73_nog_tools40_fx", "v74_nog_time10_tools34_fx", "v75_nog_sibling", "v76_nog_time12_fx"):
    # v9: 출처가 다른 공개 번들. 헤더 주석만 바꾼다(zip 내용·다른 번들 생성 결과는 불변).
    src = src.replace("public 0.12 bundle, byte-for-byte", "x").replace(
        "v1_public_top + eval_config.yaml (max_time_minutes only)",
        "public Budget-Fit single agent bundle, 4 files byte-for-byte")
    src = src.replace(
        "# - https://www.kaggle.com/code/romanrozen/gemma-eda-baseline-for-a-start-lb-top-1\n"
        "# - https://www.kaggle.com/code/lucifer19/black-cat-swe-agent-pack-instinct\n",
        "# - https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent (Apache-2.0)\n"
    ).replace("license not stated there", "see NOTICE.md")
    if BUNDLE == "v10_temp10":  # v10: v9 + sampling.yaml temperature 1.0 한 줄
        src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                          "v9_budgetfit (public Budget-Fit) + configs/sampling.yaml temperature 1.0 only")
    if BUNDLE == "v11_tool40":  # v11: v9 + eval_config max_tool_calls 40 + system.md 예산 문구 2곳
        src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                          "v9_budgetfit (public Budget-Fit) + max_tool_calls 28->40 (eval_config.yaml + system.md budget lines only)")
    if BUNDLE == "v12_noscratch":  # v12: v10 + system.md 임시 스크립트 금지 1줄
        src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                          "v10_temp10 + one prompt line (no scratch files) in prompts/system.md only")
if BUNDLE == "v14_editfallback":  # v14: v10 + system.md edit/write 거부 시 우회 안내 1줄 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + one prompt line (edit_file/write_file rejection fallback) in prompts/system.md only")
if BUNDLE == "v15_time10":  # v15: v10 + max_time_minutes 8->10 (eval_config.yaml + system.md budget lines)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + max_time_minutes 8->10 (eval_config.yaml + system.md budget lines only)")
if BUNDLE == "v16_navskill":  # v16: v10 + skills/nav (find.py, view.py) + agent.yaml skills + system.md 2줄 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + skills/nav (find.py, view.py) + agent.yaml skills entry + 2 prompt lines in prompts/system.md")
if BUNDLE == "v17_navskill2":  # v17: v16 + 스킬 호출 안내 문구(system.md 13~15행, SKILL.md 6~7행) (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v16_navskill with reworded run_skill_script guidance (prompts/system.md 3 lines, skills/nav/SKILL.md 2 lines)")
if BUNDLE == "v18_cmdedit":  # v18: v10 + agent.yaml 에서 edit_file·write_file 제거 + system.md 15행을 run_command heredoc 편집 블록으로 교체 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 without edit_file/write_file tools (agent.yaml) + run_command heredoc edit guidance (prompts/system.md line 15)")
if BUNDLE == "v22_ctx":  # v22: v10 + system.md 읽기 규칙(범위·NOTE) + ## Context 절 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + read-range/NOTE rule and ## Context section in prompts/system.md only")
if BUNDLE == "v23_sibling":  # v23: v10 + system.md ### 2b 절 (첫 편집 뒤 같은 파일 범위 읽기) (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + section 2b (ranged reads of the edited file after first edit) in prompts/system.md only")
if BUNDLE == "v24_2bfit":  # v24: v23 의 ### 2b + Core/Budget 3줄 정합 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + section 2b with Core Objective/Budget lines aligned (prompts/system.md only)")
if BUNDLE == "v25_think2048":  # v25: v10 + sampling.yaml thinking_budget 4096->2048 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + configs/sampling.yaml thinking_budget 4096->2048 only")
if BUNDLE == "v26_tools34":  # v26: v25 + eval_config.yaml max_tool_calls 28->34 (프롬프트 문구는 28 그대로)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v25_think2048 + eval_config.yaml max_tool_calls 28->34 only (prompt text unchanged)")
if BUNDLE == "v27_topp10":  # v27: v10 + sampling.yaml top_p 0.95->1.0
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + configs/sampling.yaml top_p 0.95->1.0 only")
if BUNDLE == "v28_reviewtool":  # v28: v10 + reviewer agent_tool (agent.yaml tools, reviewer.yaml, prompts/reviewer.md, system.md 3 lines)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + reviewer agent_tool (submit_patch only inside reviewer; agent.yaml tools, reviewer.yaml, prompts/reviewer.md, 3 lines of prompts/system.md)")
if BUNDLE == "v31_act":  # v31: v10 + system.md "Run It, Don't Simulate It" 절
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + section 'Run It, Don't Simulate It' in prompts/system.md only")
if BUNDLE == "v32_batch":  # v32: v10 + system.md "Batch Independent Tool Calls" 절
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + section 'Batch Independent Tool Calls' in prompts/system.md only")
if BUNDLE == "v35_hygiene":  # v35: v10 + system.md v12 줄(임시 파일 금지) + v14 줄(편집 거부 우회) 2줄
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + two prompt lines (v12 no-scratch-files, v14 edit/write rejection fallback) in prompts/system.md only")
if BUNDLE == "v36_nograph":  # v36: v10 + agent.yaml 에서 그래프 도구 3개 선언 제거 (헤더 문구만, 다른 번들 결과 불변)
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 without the 3 graph tool declarations (get_code_neighbors, search_similar_code, get_code_subgraph) in agent.yaml only")
if BUNDLE == "v37_penalty":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + configs/sampling.yaml presence_penalty 0.3 only")
if BUNDLE == "v38_contract":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + one prompt line (exact names contract) in prompts/system.md only")
if BUNDLE == "v39_donestop":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + prompts/system.md line 30 replaced (Done. and stop after submit_patch) only")
if BUNDLE == "v40_edit9":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + prompts/system.md lines 34-35 replaced (7 reads / edit by 9th call) only")
if BUNDLE == "v41_gitstatus":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + prompts/system.md line 28 replaced (git status/diff before submit_patch) only")
if BUNDLE == "v42_testsel":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + one prompt line (targeted test selection via git grep) in prompts/system.md only")
if BUNDLE == "v43_altcause":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + one prompt line (name a different cause after a failing test) in prompts/system.md only")
if BUNDLE == "v45_ruleslim":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + prompts/system.md line 4 replaced and lines 40, 41, 43 deleted (duplicate/conflicting rules) only")
if BUNDLE == "v46_argguard":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + two prompt lines (separate tool arguments, retry after mandatory-parameter error) in prompts/system.md only")
if BUNDLE == "v47_notes":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + one prompt line (state needed tool results in plain text before summarization) in prompts/system.md only")
if BUNDLE == "v48_idris24":  # 헤더 문구·출처 주석만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "public Idris v24 bundle (muhammedidris28/gemma4-agent-runs, agents/v24), 4 files byte-for-byte")
    src = src.replace(
        "# - https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent (Apache-2.0)\n",
        "# - https://www.kaggle.com/datasets/muhammedidris28/gemma4-agent-runs (agents/v24, Apache-2.0, MUHAMMED IDRIS BIN YACOOB)\n")
if BUNDLE == "v49_topk64":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + configs/sampling.yaml top_k 64 only")
if BUNDLE == "v50_topp090":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + configs/sampling.yaml top_p 0.95->0.90 only")
if BUNDLE == "v51_topk32":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v10_temp10 + configs/sampling.yaml top_k 32 only")
if BUNDLE == "v52_nog_topp090":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + configs/sampling.yaml top_p 0.95->0.90 only")
if BUNDLE == "v53_nog_topk32":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + configs/sampling.yaml top_k 32 only")
if BUNDLE == "v54_nog_argguard":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + two prompt lines (separate tool arguments, retry after mandatory-parameter error) in prompts/system.md only")
if BUNDLE == "v55_issue_pin":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + issue-text block ({problem_description}) appended to prompts/system.md only")
if BUNDLE == "v59_fewshot_demo":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + one worked-example block (from CC BY 4.0 kit trajectory, see NOTICE.md) appended to prompts/system.md only")
if BUNDLE == "v60_nog_hygiene":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + two prompt lines (v12 no-scratch-files, v14 edit/write rejection fallback) in prompts/system.md only")
if BUNDLE == "v61_nog_contract":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + one prompt line (exact names contract) in prompts/system.md only")
if BUNDLE == "v62_nog_donestop":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + prompts/system.md line 30 replaced (Done. and stop after submit_patch) in prompts/system.md only")
if BUNDLE == "v63_nog_gitstatus":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + prompts/system.md line 28 replaced (git status/diff before submit_patch) in prompts/system.md only")
if BUNDLE == "v64_nog_testsel":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + one prompt line (targeted test selection via git grep) in prompts/system.md only")
if BUNDLE == "v65_nog_altcause":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + one prompt line (name a different cause after a failing test) in prompts/system.md only")
if BUNDLE == "v66_nog_ruleslim":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + prompts/system.md line 4 replaced and lines 40, 41, 43 deleted (duplicate/conflicting rules) in prompts/system.md only")
if BUNDLE == "v67_nog_cochange":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + three prompt lines (changed-together git log check after first edit) added and budget line 36 replaced in prompts/system.md only")
if BUNDLE == "v68_nog_tools34":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + eval_config.yaml max_tool_calls 28 -> 34 only (system.md keeps 28)")
if BUNDLE == "v69_nog_time10":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + eval_config.yaml max_time_minutes 8 -> 10 only (system.md keeps 8 minutes)")
if BUNDLE == "v70_nog_time10_tools34":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + eval_config.yaml max_tool_calls 28 -> 34 and max_time_minutes 8 -> 10 only (system.md keeps 28 tool calls, 8 minutes)")
if BUNDLE == "v71_nog_time12":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + eval_config.yaml max_time_minutes 8 -> 12 only (system.md keeps 8 minutes)")
if BUNDLE == "v72_nog_tools40":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + eval_config.yaml max_tool_calls 28 -> 40 only (system.md keeps 28 tool calls)")
if BUNDLE == "v73_nog_tools40_fx":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v72_nog_tools40 (v36_nograph + max_tool_calls 40) + two prompt lines in prompts/system.md only (end the session with the single word Done; after a budget-exhausted reply submit_patch once, then Done)")
if BUNDLE == "v75_nog_sibling":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v36_nograph + one prompt line in prompts/system.md only (after the fixing edit, one git grep for the changed pattern in the same package; fix siblings the same way)")
if BUNDLE == "v76_nog_time12_fx":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v71_nog_time12 (v36_nograph + max_time_minutes 12) + two prompt lines in prompts/system.md only (end the session with the single word Done; after a budget-exhausted reply submit_patch once, then Done)")
if BUNDLE == "v74_nog_time10_tools34_fx":  # 헤더 문구만, 다른 번들 결과 불변
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v70_nog_time10_tools34 (v36_nograph + max_tool_calls 34, max_time_minutes 10) + two prompt lines in prompts/system.md only (end the session with the single word Done; after a budget-exhausted reply submit_patch once, then Done)")
if BUNDLE == "v13_pub022":  # v13: v9 + 공개 flexonafft budget-aware v2 (V10) system.md 교체. 다른 번들 생성 결과는 불변.
    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",
                      "v9_budgetfit + prompts/system.md from public budget-aware v2 notebook (V10)")
    src = src.replace(
        "# - https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent (Apache-2.0)\n",
        "# - https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent (Apache-2.0)\n"
        "# - https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2 (Version 10, Apache-2.0)\n"
        "# - https://www.kaggle.com/code/matterhorn3838/gemma-4-superagent (Apache-2.0, original source)\n")
kname = "submit_" + BUNDLE
kid = "gemma4-agent-submit-" + BUNDLE.replace("_", "-")
k = root / "kernels" / kname
k.mkdir(parents=True, exist_ok=True)
(k / f"{kname}.py").write_text(src)
json.dump({
    "id": "weense/" + kid,
    "title": kid,
    "code_file": f"{kname}.py",
    "language": "python",
    "kernel_type": "script",
    "is_private": True,
    "enable_gpu": False,
    "enable_tpu": False,
    "enable_internet": False,
    "dataset_sources": [],
    "competition_sources": ["gemma-4-developer-agent"],
    "kernel_sources": ["weense/gemma4-lora-p1"] if ADAPTERS else [],
    "model_sources": [],
}, open(k / "kernel-metadata.json", "w"), indent=2)
