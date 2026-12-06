"""make_compare2_kernel.py : compare2 계열 비교 커널 생성 (파일만 만든다. Kaggle push·GPU 금지).

설정(CONFIGS) 세 개:
  v20 (기본, kanban t_8f588c0f): v10_temp10 vs v20_complete6 -> kernels/compare_v20/  (기본값으로 실행하면 이전과 바이트 동일한 결과)
  v22 (kanban t_216ff420)      : v10_temp10 vs v22_ctx       -> kernels/compare_v22/
  v23 (kanban t_c74ccba7)      : v10_temp10 vs v23_sibling   -> kernels/compare_v23/
  v24 (kanban t_5aee81b4)      : v10_temp10 vs v24_2bfit     -> kernels/compare_v24/  (과제·순서·가드는 v23 과 같고, 커널 안 요약의 v20 시절 판정 라벨만 "참고(구 규칙)"로 표시)
  v28 (kanban t_e4478a4c)      : v10_temp10 vs v28_reviewtool -> kernels/compare_v28/ (과제·순서·가드·라벨은 v24 와 같음; 판정은 analysis/reviewtool_summary.py)
  budget (kanban t_1c231bd1)   : v10_temp10 / v25_think2048 / v26_tools34 x 과제 8개(24실행) -> kernels/compare_budget/  (과제 선택은 src/budget_pick.py, 판정은 analysis/budget_summary.py 내장;
                                 템플릿의 문자열 치환 patch_template 만 다르고 다른 설정은 템플릿 그대로라 v20·v22·v23·v24 재생성은 바이트 동일)
  v4full (kanban t_4236d96f)   : v10_temp10 단일 번들 x V4 108과제 -> kernels/v4full_v10/ (순서는 src/v4full_pick.py, 상한 12h·11h30m 가드, 판정은 analysis/v4full_summary.py)
  v71late (kanban t_3edebc7a)  : v71_nog_time12 단일 번들 x 21실행(대조 1 + 5과제 x 4바퀴) -> kernels/compare_v71late/ (실행별 산출물 runs/<NN>_<iid>/ 보존, 판정은 analysis/v71late_verdict.py)
  actbatch (kanban t_0f1f0767) : v10_temp10 / v31_act / v32_batch x 과제 11개(CORE 8 + 대조 3, 33실행) -> kernels/compare_actbatch/ (과제 선택은 src/actbatch_pick.py, 가드는 budget 과 같음, 판정은 analysis/actbatch_summary.py 내장)
사용: python3 src/make_compare2_kernel.py [v20|v22|v23|v24|v28|budget|v4full|actbatch] [출력 폴더]    (설정 이름 생략 = v20, 첫 인자가 설정 이름이 아니면 출력 폴더로 읽는다)

번들 2개의 zip 을 바이트 그대로 읽어 노트북에 내장한다(수정 없음). 노트북은 실행 시 같은 결정적 zip 을 다시 만들어 sha256 을
대조하고, 하나라도 다르면 서버 기동 전에 ABORT B 한다. 템플릿은 src/compare/compare2_template.py(= compare_template.py 에서 번들 2개·과제 11개·판정 ①~④로 파생).
과제 11개(고정 순서): CORE 8 + 대조 3. 모두 data/valset/valset_v4.txt 안.
v22 는 노트북에 내장되는 analysis/compare2_summary.py 의 BASE/CAND/CORE/CONTROL 상수만 v22 용으로 바꾼다(커널 안 요약이 끝에서 깨지지 않게).
기존 src/make_compare_kernel.py·src/compare/compare_template.py·kernels/compare_editpath/ 는 건드리지 않는다.
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V10 = ("v10_temp10", "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08")
CONFIGS = {
    "v20": {   # 과제 k 가 짝수면 bundles 순서, 홀수면 뒤집는다(템플릿).
        "bundles": [V10, ("v20_complete6", "5ac08a6ff12f982af0c39941fd067e2bfab8e810a6d8413cee8a2299fe4fed4d")],
        "task_order": ["rich_3052", "rich_3905", "rich_3535", "rich_3675", "rich_3006", "rich_4077", "rich_4006", "rich_3718", "rich_3942", "fastapi_14986", "fastapi_15661"],
        "controls": {"rich_3905", "rich_3006", "rich_3718"},
        "out_dir": ROOT / "kernels" / "compare_v20", "notebook": "compare_v20", "kernel_id": "weense/gemma4-compare-v20",
        "patch_summary": None,
    },
    "v22": {
        "bundles": [V10, ("v22_ctx", "14914199aa0ecacc82c2a9eaa40e9a11759a27e1c7da7145d3b033552a6cc463")],
        # CORE 8(정렬)을 compare_v20 과 같은 자리(0,2,3,5,6,8,9,10)에, 대조 3을 자리 1,4,7 에 둔다.
        "task_order": ["rich_3105", "rich_3905", "rich_3454", "rich_3480", "rich_3006", "rich_3777", "rich_3882", "rich_3718", "rich_3934", "rich_3944", "rich_4077"],
        "controls": {"rich_3905", "rich_3006", "rich_3718"},
        "out_dir": ROOT / "kernels" / "compare_v22", "notebook": "compare_v22", "kernel_id": "weense/gemma4-compare-v22",
        "patch_summary": {
            'BASE, CAND = "v10_temp10", "v20_complete6"': 'BASE, CAND = "v10_temp10", "v22_ctx"',
            'CORE_TASKS = ["rich_3052", "rich_3535", "rich_3675", "rich_4077", "rich_4006", "rich_3942", "fastapi_14986", "fastapi_15661"]':
                'CORE_TASKS = ["rich_3105", "rich_3454", "rich_3480", "rich_3777", "rich_3882", "rich_3934", "rich_3944", "rich_4077"]',
        },
    },
    "v23": {   # kanban t_c74ccba7 (설계 t_acbbc4c1): CORE 8 = 같은 파일 미스(in-sample) 4 + 다중 hunk(out-of-sample) 4, 대조 3은 v20·v22와 같다.
        "bundles": [V10, ("v23_sibling", "8bbc0bbe9c566076e0976fcc60ee9b00b6b7f8b5a3ca32dea4343d64ef33d5f4")],
        # CORE 8(정렬)을 compare_v20·v22 와 같은 자리(0,2,3,5,6,8,9,10)에, 대조 3을 자리 1,4,7 에 둔다.
        "task_order": ["fastapi_14463", "rich_3905", "fastapi_14616", "fastapi_14986", "rich_3006", "rich_3052", "rich_3468", "rich_3718", "rich_3675", "rich_3772", "rich_3935"],
        "controls": {"rich_3905", "rich_3006", "rich_3718"},
        "out_dir": ROOT / "kernels" / "compare_v23", "notebook": "compare_v23", "kernel_id": "weense/gemma4-compare-v23",
        "patch_summary": {
            'BASE, CAND = "v10_temp10", "v20_complete6"': 'BASE, CAND = "v10_temp10", "v23_sibling"',
            'CORE_TASKS = ["rich_3052", "rich_3535", "rich_3675", "rich_4077", "rich_4006", "rich_3942", "fastapi_14986", "fastapi_15661"]':
                'CORE_TASKS = ["fastapi_14463", "fastapi_14616", "fastapi_14986", "rich_3052", "rich_3468", "rich_3675", "rich_3772", "rich_3935"]',
        },
    },
    "v24": {   # kanban t_5aee81b4 (설계 t_3b17398b): 과제·순서·대조·가드는 v23 과 같다. 번들만 v10_temp10 vs v24_2bfit.
        "bundles": [V10, ("v24_2bfit", "41f3c281aceea78f590f6fdd5726acbd30a577c7f92e4f3c5edf2406ddafde73")],
        "task_order": None,   # 아래에서 v23 것을 그대로 채운다
        "controls": {"rich_3905", "rich_3006", "rich_3718"},
        "out_dir": ROOT / "kernels" / "compare_v24", "notebook": "compare_v24", "kernel_id": "weense/gemma4-compare-v24",
        "patch_summary": {
            'BASE, CAND = "v10_temp10", "v20_complete6"': 'BASE, CAND = "v10_temp10", "v24_2bfit"',
            'CORE_TASKS = ["rich_3052", "rich_3535", "rich_3675", "rich_4077", "rich_4006", "rich_3942", "fastapi_14986", "fastapi_15661"]':
                'CORE_TASKS = ["fastapi_14463", "fastapi_14616", "fastapi_14986", "rich_3052", "rich_3468", "rich_3675", "rich_3772", "rich_3935"]',
            # 표시만: 커널 안 요약은 v20 시절 판정 문구(1.15x, "v20")를 쓴다. 이 비교의 실제 판정은 analysis/sibling_summary.py 이므로 "참고(구 규칙)"로 표시한다.
            '    print("\\n[사전 등록 판정]")\n': '    print("\\n[참고(구 규칙) — v20 시절 판정 문구(1.15x, v20)이며 이 비교의 판정이 아니다. 실제 판정: analysis/sibling_summary.py]")\n',
            "        print(f\"  {'①②③④'[c['id'] - 1]} {c['name']}: {c['status']}  ({c['detail']})\")\n":
                "        print(f\"  참고(구 규칙) {'①②③④'[c['id'] - 1]} {c['name']}: {c['status']}  ({c['detail']})\")\n",
            "    print(f\"  => 최종: {res['judgment']['final']}\")\n": "    print(f\"  => 참고(구 규칙) 최종: {res['judgment']['final']}\")\n",
        },
    },
}
CONFIGS["v24"]["task_order"] = list(CONFIGS["v23"]["task_order"])   # 과제·순서는 compare_v23 과 같다(자리 1·4·7 대조)

# ---- v28 (kanban t_e4478a4c, 설계 t_9982abfd): v10_temp10 vs v28_reviewtool. 과제·순서·대조·가드는 v24 와 같다. 판정은 analysis/reviewtool_summary.py(커널 밖). ----
_V28_SHA = "f492cd747ed8dd786b35560a30690262444d87e1dda965971467cd95d7229800"
CONFIGS["v28"] = {
    "bundles": [V10, ("v28_reviewtool", _V28_SHA)],
    "task_order": list(CONFIGS["v23"]["task_order"]),
    "controls": {"rich_3905", "rich_3006", "rich_3718"},
    "out_dir": ROOT / "kernels" / "compare_v28", "notebook": "compare_v28", "kernel_id": "weense/gemma4-compare-v28",
    "patch_summary": {k.replace("v24_2bfit", "v28_reviewtool"): v.replace("v24_2bfit", "v28_reviewtool") for k, v in CONFIGS["v24"]["patch_summary"].items()},
}
# ---- v58 (kanban t_72644548): v36_nograph vs v58_coldedit(editor agent_tool, T 0.4). 과제·순서·대조·가드·라벨은 v28 과 같다(컴파일 11과제). 판정은 커널 밖(사전 등록 초안은 작업 기록). 파일만 만든다. push·GPU 금지. ----
_V36 = ("v36_nograph", "2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7")
_V58 = ("v58_coldedit", "0bbc0733083272c2af8f44886c1c59e49670747cce133b1b00dc5dae25abe8a9")
CONFIGS["v58"] = {
    "bundles": [_V36, _V58],
    "task_order": list(CONFIGS["v23"]["task_order"]),
    "controls": {"rich_3905", "rich_3006", "rich_3718"},
    "out_dir": ROOT / "kernels" / "compare_v58", "notebook": "compare_v58", "kernel_id": "weense/gemma4-compare-v58",
    "patch_summary": {k: v.replace("v10_temp10", "v36_nograph").replace("v24_2bfit", "v58_coldedit") for k, v in CONFIGS["v24"]["patch_summary"].items()},
}
# ---- v67 (kanban t_849d84ca): v36_nograph vs v67_nog_cochange. 과제 9개(고정 순서), 대조 4개. 시간·가드·서빙은 v58 과 같다. 판정은 커널 밖(analysis/claude_1115/cochange_verdict.py). 파일만 만든다. push·GPU 금지. ----
_V67 = ("v67_nog_cochange", "c573b95ade5c89e8027c2eeb71dd705be35a6976c7cf80f458914241ea666dc3")
_V67_CORE = ["rich_3535", "rich_3777", "rich_3935", "fastapi_14986", "rich_3675"]
_V67_CTRL = ["fastapi_14463", "rich_3006", "rich_3718", "rich_3905"]
CONFIGS["v67"] = {
    "bundles": [_V36, _V67],
    "task_order": _V67_CORE + _V67_CTRL,
    "controls": set(_V67_CTRL),
    "control_slots": [5, 6, 7, 8],
    "n_tasks": 9,
    "out_dir": ROOT / "kernels" / "compare_v67", "notebook": "compare_v67", "kernel_id": "weense/gemma4-compare-v67",
    "patch_summary": {
        **{k: v.replace("v10_temp10", "v36_nograph").replace("v24_2bfit", "v67_nog_cochange") for k, v in CONFIGS["v24"]["patch_summary"].items() if not k.startswith("CORE_TASKS")},
        'CORE_TASKS = ["rich_3052", "rich_3535", "rich_3675", "rich_4077", "rich_4006", "rich_3942", "fastapi_14986", "fastapi_15661"]': "CORE_TASKS = " + json.dumps(_V67_CORE),
        'CONTROL_TASKS = ["rich_3905", "rich_3006", "rich_3718"]': "CONTROL_TASKS = " + json.dumps(_V67_CTRL),
    },
}
# v28 커널 안 요약의 v20 시절 판정 문구는 v24 처럼 "참고(구 규칙)" 표시. 실제 판정: analysis/reviewtool_summary.py

# ---- budget (kanban t_1c231bd1, 설계 t_d52951f4): 3번들(v10 / v25_think2048 / v26_tools34) x 8과제 = 24실행 ----
# 기존 템플릿은 번들 N개를 이미 돌린다(과제 k 마다 k%N 만큼 왼쪽 회전). 바뀌는 곳은 patch_template 의 문자열 치환뿐이고,
# 다른 설정(v20·v22·v23·v24)은 patch_template 이 없어 템플릿이 그대로(바이트 동일)다.
_BUDGET_TPL_PATCH = {
    "# __NOTEBOOK__ : v20_complete6 비교 — v10_temp10 / v20_complete6 x V4 과제 11개 (L4x4, 번들 2개 순차) (kanban t_8f588c0f)\n":
        "# __NOTEBOOK__ : 시간·예산 복권 비교 — v10_temp10 / v25_think2048 / v26_tools34 x V4 과제 8개 (L4x4, 번들 3개 순차, 24실행) (kanban t_1c231bd1, 설계 t_d52951f4)\n"
        "# (아래 주석 중 \"번들 2개\"·\"v20\" 표현은 compare_v20 시절 문구다. 이 노트북은 번들 3개이며 순서는 k%3 회전: [v10,v25,v26] / [v25,v26,v10] / [v26,v10,v25].\n"
        "#  번들마다 eval_config 가 다를 수 있다(v26 만 max_tool_calls 34). 이 노트북은 sampling·eval_config 를 번들 값 그대로 쓰고 기록에 번들별 max_tool_calls 를 남긴다.\n"
        "#  판정은 analysis/budget_summary.py(내장)가 낸다. 해결 수는 V4 채점기가 따로 내므로 커널 안 판정의 해결 항목은 \"보류\"다.)\n",
    # 사전 등록 보완 4항(t_75164a91): 번들 3개 짝이라 새 과제 시작 가드를 27분(=3x9분)으로. 이 설정에서만 바뀐다.
    "NEXT_TASK_MIN_S = 18 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 2개 짝)를 시작하지 않는다":
        "NEXT_TASK_MIN_S = 27 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 3개 짝)를 시작하지 않는다",
    # 번들 간 eval_config 가 모두 같아야 한다는 중단 조건을 max_tool_calls 만 허용하도록 바꾼다(나머지 키는 같아야 함).
    "if len({json.dumps(v, sort_keys=True) for v in EVAL_USED_OF.values()}) != 1:\n":
        "if len({json.dumps({k: x for k, x in v.items() if k != \"max_tool_calls\"}, sort_keys=True) for v in EVAL_USED_OF.values()}) != 1:\n",
    "    ev = EVAL_USED\n": "    ev = EVAL_USED_OF[bname]\n",
    "max_tool_calls=int(EVAL_USED[\"max_tool_calls\"])": "max_tool_calls=int(EVAL_USED_OF[bname][\"max_tool_calls\"])",
    "eval_used=EVAL_USED, sampling=SAMPLING_OF": "eval_used=EVAL_USED_OF, sampling=SAMPLING_OF",
    "\"note\": \"v20 비교(t_8f588c0f): 번들 2개 x V4 과제 11개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"":
        "\"note\": \"시간·예산 비교(t_1c231bd1): 번들 3개 x V4 과제 8개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"",
}
CONFIGS["budget"] = {
    "bundles": [V10,
                ("v25_think2048", "5e06babca7c6f8701ef362ad11de6b8e15040f4c1103d2f843a78b6fe87483ac"),
                ("v26_tools34", "c9a4726273c468511839b19b67db29bf2b7601262a41edbc99aaee30d4fb68a8")],
    "task_order": None,   # src/budget_pick.py 의 규칙(seed 1104)으로 pick_tasks 에서 채운다
    "controls": {"rich_3905", "rich_3006"},
    "out_dir": ROOT / "kernels" / "compare_budget", "notebook": "compare_budget", "kernel_id": "weense/gemma4-compare-budget",
    "patch_summary": None, "patch_template": _BUDGET_TPL_PATCH, "summary_src": "analysis/budget_summary.py", "n_tasks": 8, "control_slots": [1, 4],
}
# ---- v4full (kanban t_4236d96f): v10_temp10 단일 번들 x V4 108과제 = 기준선 1회 실행. 번들 1개라 회전·짝 로직은 그대로 두고(k%1=0) 아래 치환만 한다. ----
# 시간: 세션 12h 상한. 시작 후 11h30m(=남은 시간 30분 미만)이 지나면 새 과제를 시작하지 않고 남은 과제를 status=skipped_time_guard 행으로 records 에 남긴다.
_V4FULL_TPL_PATCH = {
    "# __NOTEBOOK__ : v20_complete6 비교 — v10_temp10 / v20_complete6 x V4 과제 11개 (L4x4, 번들 2개 순차) (kanban t_8f588c0f)\n":
        "# __NOTEBOOK__ : V4 108과제 기준선 — v10_temp10 단일 번들 x V4 과제 108개 (L4x4, 순차, 1회) (kanban t_4236d96f)\n"
        "# (아래 주석 중 \"번들 2개\"·\"v20\"·\"170분\"·\"18분\" 표현은 compare_v20 시절 문구다. 이 노트북은 번들 1개, 과제 108개이며 상한 12h, 11h30m 이후 새 과제 시작 안 함.\n"
        "#  과제 순서는 src/v4full_pick.py(seed 20261104, 저장소 번갈아 배치). 시간 가드로 못 돈 과제는 records.jsonl 에 status=skipped_time_guard 로 남는다.\n"
        "#  해결 수는 커널 안에서 판정하지 않는다: 로컬 V4 채점기(analysis/v4full_summary.py). 커널 안 요약은 analysis/v4full_kernel_summary.py.)\n",
    "TOTAL_LIMIT = 170 * 60 ": "TOTAL_LIMIT = 12 * 3600 ",
    "NEXT_TASK_MIN_S = 18 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 2개 짝)를 시작하지 않는다":
        "NEXT_TASK_MIN_S = 30 * 60    # 남은 시간이 이보다 적으면(=시작 후 11h30m 경과) 새 과제를 시작하지 않는다",
    "            SKIPPED = TASK_IDS[k:]\n":
        "            SKIPPED = TASK_IDS[k:]\n"
        "            for _sk in SKIPPED:   # 못 돈 과제를 기록에 남긴다(AGENTS §4 분류 밖: 미실행)\n"
        "                on_record({\"instance_id\": _sk, \"repo\": all_tasks[_sk].repo, \"bundle\": BUNDLE_NAMES[0], \"status\": \"skipped_time_guard\", \"resolved\": False,\n"
        "                           \"budget_hit\": \"none\", \"start_elapsed_s\": round(elapsed(), 1), \"start_utc\": now_iso()})\n",
    "\"note\": \"v20 비교(t_8f588c0f): 번들 2개 x V4 과제 11개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"":
        "\"note\": \"V4 기준선(t_4236d96f): v10_temp10 x V4 과제 108개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"",
}
CONFIGS["v4full"] = {
    "bundles": [V10],
    "task_order": None,   # src/v4full_pick.py 의 규칙(seed 20261104)으로 pick_tasks 에서 채운다
    "controls": set(),
    "out_dir": ROOT / "kernels" / "v4full_v10", "notebook": "v4full_v10", "kernel_id": "weense/gemma4-v4full-v10",
    "patch_summary": None, "patch_template": _V4FULL_TPL_PATCH, "summary_src": "analysis/v4full_kernel_summary.py", "n_tasks": 108,
}
# ---- actbatch (kanban t_0f1f0767, 설계 t_15c48e1d): 3번들(v10 / v31_act / v32_batch) x 11과제(CORE 8 + 대조 3) = 33실행 ----
# 번들 3개 회전·새 과제 시작 가드 27분(=3x9분)은 budget 설정과 같다. 세 번들의 eval_config 가 같아서(시스템 프롬프트 절 삽입만 다름) eval_config 검사는 템플릿 그대로.
# 과제 선택은 src/actbatch_pick.py(결과 전 고정 규칙), 판정은 analysis/actbatch_summary.py 를 커널에 내장(해결 수는 M5 입력 전이라 "보류").
_ACTBATCH_TPL_PATCH = {
    "# __NOTEBOOK__ : v20_complete6 비교 — v10_temp10 / v20_complete6 x V4 과제 11개 (L4x4, 번들 2개 순차) (kanban t_8f588c0f)\n":
        "# __NOTEBOOK__ : 비교 1 — v10_temp10 / v31_act / v32_batch x V4 과제 11개 (CORE 8 + 대조 3) (L4x4, 번들 3개 순차, 33실행) (kanban t_0f1f0767, 설계 t_15c48e1d)\n"
        "# (아래 주석 중 \"번들 2개\"·\"v20\" 표현은 compare_v20 시절 문구다. 이 노트북은 번들 3개이며 순서는 k%3 회전: [v10,v31,v32] / [v31,v32,v10] / [v32,v10,v31].\n"
        "#  판정은 analysis/actbatch_summary.py(내장)가 낸다. 해결 수는 V4 채점기가 따로 내므로 커널 안 판정의 대조 해결 항목은 \"보류\"다.)\n",
    "NEXT_TASK_MIN_S = 18 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 2개 짝)를 시작하지 않는다":
        "NEXT_TASK_MIN_S = 27 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 3개 짝)를 시작하지 않는다",
    "\"note\": \"v20 비교(t_8f588c0f): 번들 2개 x V4 과제 11개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"":
        "\"note\": \"비교 1(t_0f1f0767): 번들 3개 x V4 과제 11개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"",
    # 개정 1(t_edb49838): 상한 170분 -> 240분. 실행당 ~320초면 170분으로는 9/11과제만 시작해 CORE 2개(rich_3935·3942)가 빠진다. 다른 상수(NEXT_TASK_MIN_S 27분 등)는 그대로.
    "TOTAL_LIMIT 170분(vLLM": "TOTAL_LIMIT 240분(vLLM",
    "TOTAL_LIMIT = 170 * 60       # 노트북 시작 기준 벽시계 상한(초). vLLM 기동 30분 포함":
        "TOTAL_LIMIT = 240 * 60       # 노트북 시작 기준 벽시계 상한(초). vLLM 기동 30분 포함 (개정 1: 240분)",
    "번들 2개를 k%2 순서로, 170분 상한, 18분 가드)": "번들 2개를 k%2 순서로, 240분 상한(개정 1), 27분 가드)",
    "# 170분 상한: 남은 시간이": "# 240분 상한(개정 1): 남은 시간이",
}
CONFIGS["actbatch"] = {
    "bundles": [V10,
                ("v31_act", "de12ef278253c217ecf20102b4f280a0042827a9b17d2d308e69c4c7ea4d36d9"),
                ("v32_batch", "95673e0099315ce75c2213744e1a5ccb3a1f41db4f038c789cbd4b5dbb5d3f67")],
    "task_order": None,   # src/actbatch_pick.py 의 규칙으로 pick_tasks 에서 채운다
    "controls": {"rich_3905", "rich_3006", "rich_3718"},
    "out_dir": ROOT / "kernels" / "compare_actbatch", "notebook": "compare_actbatch", "kernel_id": "weense/gemma4-compare-actbatch",
    "patch_summary": None, "patch_template": _ACTBATCH_TPL_PATCH, "summary_src": "analysis/actbatch_summary.py", "n_tasks": 11,
}
# ---- v71late (kanban t_3edebc7a): v71_nog_time12 단일 번들 x 21실행 = 대조 rich_3718 1회 + [rich_3063, rich_3480, rich_3521, rich_3772, rich_3777] 4바퀴. 제출 없음. ----
# 질문: 과제당 상한을 8분->12분으로 늘리면 480초 뒤에 실제로 해결이 나오는가. 기준선(v36, 8분)은 정의상 480초 뒤 해결 0건이라 v71 한쪽만 돈다.
# 같은 과제를 4번 돌리면 patches/test_outputs/logs/traces 가 instance_id 키라 덮어쓰이므로(reviewer-bot 승인), 각 실행 직전에 그 과제의 옛 산출물을 지우고
# 직후에 runs/<RUN_INDEX 2자리>_<iid>/{patches,test_outputs,logs,traces}/ 로 복사한다. records 행에는 run_index 가 들어가고 trace_path·log_path 는 그 복사본을 가리킨다.
# 템플릿 파일은 수정하지 않는다(문자열 치환 patch_template 만). 시간: 전체 5.5h, 시작 후 5h(=남은 30분 미만)가 지나면 새 실행을 시작하지 않는다. 실행당 상한은 템플릿 기본 15분(>12분).
_V71 = ("v71_nog_time12", "4b0b5460e7a2a65d5f7ade99b6410532e56fe19fb6668c8c40f82fb40751ab1d")
_V71LATE_CORE = ["rich_3063", "rich_3480", "rich_3521", "rich_3772", "rich_3777"]
_V71LATE_ORDER = ["rich_3718"] + _V71LATE_CORE * 4
_V71LATE_HELPERS = (
    "def _run_files(RESULTS, iid):\n"
    "    \"\"\"그 과제(iid)의 산출물 파일 목록: [(하위폴더, 경로)]. 이름이 iid 또는 iid.* (trace 는 trace_iid.*) 인 것만.\"\"\"\n"
    "    out = []\n"
    "    for sub, stem in ((\"patches\", iid), (\"test_outputs\", iid), (\"logs\", iid), (\"traces\", \"trace_\" + iid)):\n"
    "        d = RESULTS / sub\n"
    "        if d.is_dir():\n"
    "            out += [(sub, q) for q in sorted(d.iterdir()) if q.is_file() and (q.name == stem or q.name.startswith(stem + \".\"))]\n"
    "    ex = RESULTS / f\"{iid}.exception.txt\"\n"
    "    if ex.is_file():\n"
    "        out.append((\"\", ex))\n"
    "    return out\n\n\n"
    "def _runs_clean(RESULTS, iid):\n"
    "    \"\"\"실행 직전: 앞 실행이 남긴 같은 과제 산출물을 지운다(복사본은 runs/ 에 이미 있다).\"\"\"\n"
    "    for _sub, q in _run_files(RESULTS, iid):\n"
    "        try:\n"
    "            q.unlink()\n"
    "        except OSError:\n"
    "            pass\n\n\n"
    "def _runs_keep(RESULTS, iid, run_index):\n"
    "    \"\"\"실행 직후: 산출물을 runs/<NN>_<iid>/ 로 복사하고 trace·log 의 복사본 경로를 돌려준다(없으면 빈 문자열).\"\"\"\n"
    "    d = RESULTS / \"runs\" / f\"{run_index:02d}_{iid}\"\n"
    "    d.mkdir(parents=True, exist_ok=True)\n"
    "    for sub, q in _run_files(RESULTS, iid):\n"
    "        (d / sub).mkdir(parents=True, exist_ok=True)\n"
    "        shutil.copy2(q, d / sub / q.name)\n"
    "    tp, lp = d / \"traces\" / f\"trace_{iid}.json\", d / \"logs\" / f\"{iid}.log\"\n"
    "    return {\"trace\": str(tp) if tp.exists() else \"\", \"log\": str(lp) if lp.exists() else \"\", \"dir\": str(d)}\n\n\n"
)
_V71LATE_TPL_PATCH = {
    "# __NOTEBOOK__ : v20_complete6 비교 — v10_temp10 / v20_complete6 x V4 과제 11개 (L4x4, 번들 2개 순차) (kanban t_8f588c0f)\n":
        "# __NOTEBOOK__ : 12분 상한 효과 확인 — v71_nog_time12 단일 번들 x 21실행(대조 rich_3718 1회 + 5과제 x 4바퀴) (L4x4, 순차, 제출 없음) (kanban t_3edebc7a)\n"
        "# (아래 주석 중 \"번들 2개\"·\"v20\"·\"170분\"·\"18분\" 표현은 compare_v20 시절 문구다. 이 노트북은 번들 1개, 같은 과제를 여러 번 돈다. 상한 5.5h, 시작 후 5h 이후 새 실행 시작 안 함.\n"
        "#  산출물은 실행마다 runs/<NN>_<iid>/ 에 보존된다. 해결 수는 커널 안에서 판정하지 않는다: 로컬 V4 채점기 + analysis/v71late_verdict.py.)\n",
    "TOTAL_LIMIT = 170 * 60 ": "TOTAL_LIMIT = 330 * 60 ",
    "NEXT_TASK_MIN_S = 18 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 2개 짝)를 시작하지 않는다":
        "NEXT_TASK_MIN_S = 30 * 60    # 남은 시간이 이보다 적으면(=시작 후 5h 경과) 새 실행을 시작하지 않는다",
    "\"note\": \"v20 비교(t_8f588c0f): 번들 2개 x V4 과제 11개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"":
        "\"note\": \"12분 상한 확인(t_3edebc7a): v71_nog_time12 x V4 과제 6개(21실행). V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.\"",
    "def run_task(iid, bname, task_k, order_index, cap_s):\n": _V71LATE_HELPERS + "def run_task(iid, bname, task_k, order_index, cap_s):\n",
    "    t0, start_elapsed, res, status = time.time(), elapsed(), None, \"done\"\n":
        "    _runs_clean(RESULTS, iid)   # v71late: 앞 실행의 같은 과제 산출물 제거(runs/ 에 복사본 있음)\n"
        "    t0, start_elapsed, res, status = time.time(), elapsed(), None, \"done\"\n",
    "    log_txt = logp.read_text(errors=\"replace\") if logp.exists() else \"\"\n":
        "    log_txt = logp.read_text(errors=\"replace\") if logp.exists() else \"\"\n"
        "    _kp = _runs_keep(RESULTS, iid, order_index)   # v71late: 실행별 보존\n",
    "order_index=order_index, pair_index=task_k,": "order_index=order_index, run_index=order_index, pair_index=task_k,",
    "trace_path=str(getattr(res, \"trace_path\", None) or \"\"), log_path=str(logp) if log_txt else \"\")":
        "trace_path=_kp[\"trace\"], log_path=_kp[\"log\"], run_dir=_kp[\"dir\"])",
}
CONFIGS["v71late"] = {
    "bundles": [_V71],
    "task_order": _V71LATE_ORDER,
    "controls": {"rich_3718"},
    "n_tasks": 21,
    "out_dir": ROOT / "kernels" / "compare_v71late", "notebook": "compare_v71late", "kernel_id": "weense/gemma4-compare-v71late",
    "patch_summary": None, "patch_template": _V71LATE_TPL_PATCH, "summary_src": "analysis/v4full_kernel_summary.py",
}
# ---- v68late (kanban t_dfb92c2a): v68_nog_tools34 단일 번들 x 21실행(v71late 와 같은 과제·순서·상한·보존 방식). 제출 없음. ----
# 질문: 도구 상한을 28->34 로 늘리면 29번째 이후 호출에서 실제로 해결이 나오는가. 기준선(28회)은 정의상 0이라 v68 한쪽만 돈다. eval_config 는 번들 것(8분/34회) 그대로.
_V68 = ("v68_nog_tools34", "f839d7288415b9619e63d5bb7170971a452fb567a88f171feef94cef7982e613")
_V68LATE_TPL_PATCH = {
    k: (v.replace("12분 상한 효과 확인 — v71_nog_time12", "도구 34회 효과 확인 — v68_nog_tools34").replace("t_3edebc7a", "t_dfb92c2a")
         .replace("v71late_verdict", "v68late_verdict").replace("12분 상한 확인", "도구 34회 확인").replace("v71_nog_time12", "v68_nog_tools34"))
    for k, v in _V71LATE_TPL_PATCH.items()
}
CONFIGS["v68late"] = {
    "bundles": [_V68],
    "task_order": list(_V71LATE_ORDER),
    "controls": {"rich_3718"},
    "n_tasks": 21,
    "out_dir": ROOT / "kernels" / "compare_v68late", "notebook": "compare_v68late", "kernel_id": "weense/gemma4-compare-v68late",
    "patch_summary": None, "patch_template": _V68LATE_TPL_PATCH, "summary_src": "analysis/v4full_kernel_summary.py",
}
# ---- v72never (kanban t_ce94029d): v72_nog_tools40 단일 번들 x 26실행 = 대조 rich_3718 1회 + [fastapi_14616, fastapi_15280, rich_3105, rich_3935, rich_3944] 5바퀴. 제출 없음. ----
# 질문: 못 푸는 과제에 도구 상한을 28->40 으로 풀면 29번째 이후 호출에서 해결이 나오는가. v68late 와 같은 서버·상한(5.5h, 시작 후 5h 이후 새 실행 없음)·보존 방식. eval_config 는 번들 것(8분/40회) 그대로.
# fastapi_14851 은 V4 판정 세트 제외 과제라 뺀다(docs/valset_v4.md).
_V72 = ("v72_nog_tools40", "d3973ebeead8adda2ab223c4f7d2ef898bfe65af5deed6d522a7d8dbb8008536")
_V72NEVER_CORE = ["fastapi_14616", "fastapi_15280", "rich_3105", "rich_3935", "rich_3944"]
_V72NEVER_TPL_PATCH = {
    k: (v.replace("도구 34회 효과 확인 — v68_nog_tools34", "도구 40회 효과 확인(못 푸는 과제) — v72_nog_tools40").replace("t_dfb92c2a", "t_ce94029d")
         .replace("v68late_verdict", "v72never_verdict").replace("도구 34회 확인", "도구 40회 확인").replace("v68_nog_tools34", "v72_nog_tools40")
         .replace("대조 rich_3718 1회 + 5과제 x 4바퀴", "대조 rich_3718 1회 + 5과제 x 5바퀴, 26실행").replace("x V4 과제 6개(21실행)", "x V4 과제 6개(26실행)"))
    for k, v in _V68LATE_TPL_PATCH.items()
}
CONFIGS["v72never"] = {
    "bundles": [_V72],
    "task_order": ["rich_3718"] + _V72NEVER_CORE * 5,
    "controls": {"rich_3718"},
    "n_tasks": 26,
    "out_dir": ROOT / "kernels" / "compare_v72never", "notebook": "compare_v72never", "kernel_id": "weense/gemma4-compare-v72never",
    "patch_summary": None, "patch_template": _V72NEVER_TPL_PATCH, "summary_src": "analysis/v4full_kernel_summary.py",
}
# ---- v73fx (kanban t_e4cd2af5): v73_nog_tools40_fx 단일 번들 x 16실행 = 대조 rich_3718 1회 + v72never 와 같은 5과제 x 3바퀴. 제출 없음. ----
# 질문: 프롬프트 2줄(Done 한 단어로 끝내기 / 예산 소진 뒤 submit_patch 1회)이 종료 꼬리 시간을 줄이는가. v72never(v72, 같은 과제)와 나란히 비교한다. 서버·보존 방식은 v72never 와 같고
# 시간만 다르다: 전체 4.5h, 시작 후 4h(=남은 30분 미만) 이후 새 실행 없음. 판정은 analysis/v73fx_verdict.py(사전 등록).
_V73 = ("v73_nog_tools40_fx", "ad1439dbb09509dc79d28cae661eb530f1d5025d58c31bcc5620a4a81636387b")
_V73FX_TPL_PATCH = {
    k: (v.replace("도구 40회 효과 확인(못 푸는 과제) — v72_nog_tools40", "fast exit 확인 — v73_nog_tools40_fx").replace("t_ce94029d", "t_e4cd2af5")
         .replace("v72never_verdict", "v73fx_verdict").replace("도구 40회 확인", "fast exit 확인").replace("v72_nog_tools40", "v73_nog_tools40_fx")
         .replace("5과제 x 5바퀴, 26실행", "5과제 x 3바퀴, 16실행").replace("x V4 과제 6개(26실행)", "x V4 과제 6개(16실행)")
         .replace("330 * 60 ", "270 * 60 ").replace("상한 5.5h, 시작 후 5h", "상한 4.5h, 시작 후 4h").replace("전체 5.5h, 시작 후 5h", "전체 4.5h, 시작 후 4h").replace("시작 후 5h 경과", "시작 후 4h 경과"))
    for k, v in _V72NEVER_TPL_PATCH.items()
}
CONFIGS["v73fx"] = {
    "bundles": [_V73],
    "task_order": ["rich_3718"] + _V72NEVER_CORE * 3,
    "controls": {"rich_3718"},
    "n_tasks": 16,
    "out_dir": ROOT / "kernels" / "compare_v73fx", "notebook": "compare_v73fx", "kernel_id": "weense/gemma4-compare-v73fx",
    "patch_summary": None, "patch_template": _V73FX_TPL_PATCH, "summary_src": "analysis/v4full_kernel_summary.py",
}
# ---- v75sib (kanban t_d520dce4): v75_nog_sibling 단일 번들 x 16실행 = 대조 rich_3718 1회 + 5과제(analysis/v75sib_pick.py 규칙으로 고정) x 3바퀴. 제출 없음. ----
# 질문: 프롬프트 1줄(수정 뒤 같은 패키지에서 git grep 1회, 형제 위치도 같게 고치기)이 정답 소스 파일 안 형제 위치 cov 를 올리는가. 서버·보존 방식·시간 상한(전체 4.5h, 시작 후 4h)은 v73fx 와 같다.
# 판정은 analysis/v75sib_verdict.py(사전 등록). eval_config 는 번들 것(8분/28회) 그대로.
_V75 = ("v75_nog_sibling", "ae92f404f1800719579019bb4bf346311cb17eef461236f588f039bb3817eb6e")
_V75SIB_CORE = ["rich_3052", "rich_3675", "fastapi_14986", "rich_3535", "rich_3480"]
_V75SIB_TPL_PATCH = {
    k: (v.replace("fast exit 확인 — v73_nog_tools40_fx", "형제 위치 grep 확인 — v75_nog_sibling").replace("t_e4cd2af5", "t_d520dce4")
         .replace("v73fx_verdict", "v75sib_verdict").replace("fast exit 확인", "형제 위치 grep 확인").replace("v73_nog_tools40_fx", "v75_nog_sibling"))
    for k, v in _V73FX_TPL_PATCH.items()
}
CONFIGS["v75sib"] = {
    "bundles": [_V75],
    "task_order": ["rich_3718"] + _V75SIB_CORE * 3,
    "controls": {"rich_3718"},
    "n_tasks": 16,
    "core": _V75SIB_CORE,
    "out_dir": ROOT / "kernels" / "compare_v75sib", "notebook": "compare_v75sib", "kernel_id": "weense/gemma4-compare-v75sib",
    "patch_summary": None, "patch_template": _V75SIB_TPL_PATCH, "summary_src": "analysis/v4full_kernel_summary.py",
}
# 이전 버전과의 호환용 모듈 상수(v20 기본값)
BUNDLES, TASK_ORDER, CONTROLS = CONFIGS["v20"]["bundles"], CONFIGS["v20"]["task_order"], CONFIGS["v20"]["controls"]
CORE_TASKS = [t for t in TASK_ORDER if t not in CONTROLS]
TOTAL_LIMIT_S, NEXT_TASK_MIN_S = 170 * 60, 18 * 60   # 템플릿 상수와 같아야 한다(build 에서 assert)
OUT_DIR = CONFIGS["v20"]["out_dir"]
NOTEBOOK = CONFIGS["v20"]["notebook"]
KERNEL_ID = CONFIGS["v20"]["kernel_id"]


def pick_tasks(cfg=None):
    cfg = cfg or CONFIGS["v20"]
    if cfg.get("n_tasks") == 8:   # budget 설정: 선택 규칙은 src/budget_pick.py (seed 1104)
        sys.path.insert(0, str(ROOT / "src"))
        import budget_pick
        order = cfg["task_order"] = budget_pick.order()
        controls = cfg["controls"]
        assert len(order) == 8 and len(set(order)) == 8 and len(controls) == 2 and controls == set(budget_pick.CONTROLS)
        assert [i for i, t in enumerate(order) if t in controls] == cfg["control_slots"]
    elif cfg.get("n_tasks") == 108:   # v4full 설정: V4 108과제 전부, 순서 규칙은 src/v4full_pick.py (seed 20261104)
        sys.path.insert(0, str(ROOT / "src"))
        import v4full_pick
        order = cfg["task_order"] = v4full_pick.order()
        controls = cfg["controls"]
        assert len(order) == 108 and len(set(order)) == 108 and not controls
    elif cfg.get("n_tasks") == 11 and cfg.get("task_order") is None:   # actbatch 설정: CORE 8 은 src/actbatch_pick.py 의 규칙(heavy 스텝)으로 정한다
        sys.path.insert(0, str(ROOT / "src"))
        import actbatch_pick
        order, controls = cfg["task_order"], cfg["controls"] = actbatch_pick.order(), set(actbatch_pick.CONTROLS)
    else:
        order, controls = cfg["task_order"], cfg["controls"]
    v4 = set((ROOT / "data" / "valset" / "valset_v4.txt").read_text().split())
    if cfg.get("n_tasks") == 9:   # v67 설정: 과제 9개(순서 고정), 대조 4개(자리 5~8). 다른 설정의 검사는 그대로.
        assert len(order) == 9 and len(set(order)) == 9 and len(controls) == 4 and controls <= set(order)
        assert [i for i, t in enumerate(order) if t in controls] == cfg["control_slots"]
    elif cfg.get("n_tasks") == 21:   # v71late 설정: 같은 과제를 반복한다(대조 1 + 5과제 x 4바퀴). 다른 설정의 검사는 그대로.
        assert len(order) == 21 and order[0] == "rich_3718" and controls == {"rich_3718"} and order[1:] == _V71LATE_CORE * 4 and len(set(order)) == 6
    elif cfg.get("n_tasks") == 26:   # v72never 설정: 대조 1 + 5과제 x 5바퀴
        assert len(order) == 26 and order[0] == "rich_3718" and controls == {"rich_3718"} and order[1:] == _V72NEVER_CORE * 5 and len(set(order)) == 6
    elif cfg.get("n_tasks") == 16:   # v73fx 설정: 대조 1 + 5과제 x 3바퀴
        assert len(order) == 16 and order[0] == "rich_3718" and controls == {"rich_3718"} and order[1:] == cfg.get("core", _V72NEVER_CORE) * 3 and len(set(order)) == 6
    elif cfg.get("n_tasks") not in (8, 108):
        assert len(order) == 11 and len(set(order)) == 11
        assert len([t for t in order if t not in controls]) == 8 and len(controls) == 3 and controls <= set(order) and controls == {"rich_3905", "rich_3006", "rich_3718"}
        assert [i for i, t in enumerate(order) if t in controls] == [1, 4, 7]   # 대조 자리(두 설정 공통)
    assert all(t in v4 for t in order), [t for t in order if t not in v4]
    envs = json.loads((ROOT / "configs" / "valset_v4_envs.json").read_text())["tasks"]
    assert all(t in envs for t in order), [t for t in order if t not in envs]   # v20·v22·v23 공통: 11과제 모두 V4 환경이 있어야 한다
    return list(order)


def bundle_files(bundles=None):
    out = {}
    for name, sha in (bundles or BUNDLES):
        zp = ROOT / "submissions" / f"{name}.zip"
        got = hashlib.sha256(zp.read_bytes()).hexdigest()
        assert got == sha, f"{name} zip sha256 불일치: {got}"
        with zipfile.ZipFile(zp) as z:
            out[name] = {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}
    return out


def build(cfg=None):
    cfg = cfg or CONFIGS["v20"]
    tasks = pick_tasks(cfg)
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")
    tpl = rd("src/compare/compare2_template.py")
    assert f"TOTAL_LIMIT = {TOTAL_LIMIT_S // 60} * 60" in tpl and f"NEXT_TASK_MIN_S = {NEXT_TASK_MIN_S // 60} * 60" in tpl
    assert (TOTAL_LIMIT_S, NEXT_TASK_MIN_S) == (10200, 1080)
    for old, new in (cfg.get("patch_template") or {}).items():   # budget 설정만 있음. 다른 설정은 템플릿 그대로
        assert tpl.count(old) == 1, old
        tpl = tpl.replace(old, new)
    c2 = rd(cfg.get("summary_src", "analysis/compare2_summary.py"))
    for old, new in (cfg["patch_summary"] or {}).items():
        assert c2.count(old) == 1, old
        c2 = c2.replace(old, new)
    src = (tpl.replace("__NOTEBOOK__", json.dumps(cfg["notebook"])).replace("__BUNDLES__", repr(cfg["bundles"]))
           .replace("__TASKS__", repr(tasks)).replace("__FILES__", repr(bundle_files(cfg["bundles"])))
           .replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))).replace("__SRC_LIB__", repr(rd("src/abv2/abv2_lib.py")))
           .replace("__SRC_SUMMARY__", repr(rd("analysis/smoke_summary.py"))).replace("__SRC_MALFORMED__", repr(rd("analysis/malformed_args.py")))
           .replace("__SRC_COMPARE__", repr(rd("analysis/compare_summary.py"))).replace("__SRC_COMPARE2__", repr(c2)))
    assert "__SRC_" not in src and "__BUNDLES__" not in src and "__TASKS__" not in src and "__FILES__" not in src
    # 서빙·이미지·데이터셋·모델 소스는 지난 비교 커널(compare_editpath)과 같다.
    meta = {
        "id": cfg["kernel_id"], "title": cfg["kernel_id"].split("/")[1], "code_file": cfg["notebook"] + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"], "kernel_sources": [],
        "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, tasks


def main(out_dir=None, cfg_name="v20"):
    cfg = CONFIGS[cfg_name]
    src, meta, tasks = build(cfg)
    out_dir = Path(out_dir) if out_dir else cfg["out_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / (cfg["notebook"] + ".py")).write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("config:", cfg_name, "tasks:", tasks)
    print("wrote", out_dir, len(src), "chars", len(src.encode()), "bytes", "py sha256", hashlib.sha256(src.encode()).hexdigest())


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    name = args.pop(0) if args and args[0] in CONFIGS else "v20"
    main(Path(args[0]) if args else None, name)
