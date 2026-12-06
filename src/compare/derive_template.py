"""derive_template.py : src/smoke/smoke_template.py -> src/compare/compare_template.py 파생 (kanban t_c2e16052).

smoke_template.py 는 v16·v17 스모크 커널 생성에 쓰이므로 바이트를 바꾸지 않는다(재생성 sha 대조). 비교 커널용 템플릿은 이 스크립트가
smoke_template 에 문자열 치환(각 치환은 정확히 1회 일치해야 한다)을 적용해 만든다. 사용: python3 src/compare/derive_template.py
치환 내용 = 번들 3개 내장·번들별 sha 대조·과제 순서 회전·시간 가드 150분/27분·번들별 출력 폴더. 서빙·평가 경로는 그대로다.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
t = (ROOT / "src/smoke/smoke_template.py").read_text(encoding="utf-8")


def rep(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:90])
    t = t.replace(old, new)


# ---------- 머리 주석 ----------
t = '''# __NOTEBOOK__ : 편집 경로 비교 — v10_temp10 / v14_editfallback / v18_cmdedit x V4 과제 8개 (L4x4, 번들 3개 순차) (kanban t_c2e16052)
#
# 사용자 결정(override) 2026-10-30: "B로 해봐". v18 재생(t_35a9712c) FAIL(③ 없는 도구 호출 0.183)은 재생 방식(과거 기록 모방)의 한계일 가능성이 높으므로
#   처음부터 v18 로 도는 실제 과제 비교로 다시 확인한다. 이 노트북의 GPU push 는 별도 카드에서 한다(이 카드는 준비만).
# 번들 3개를 내장하고, 서버·GPU 단계 전에 번들별 sha256 을 대조한다. 하나라도 다르면 ABORT B.
# 과제 k(0부터)마다 세 번들을 연달아 돌린다. 번들 순서는 [v10, v14, v18] 을 k%3 만큼 왼쪽으로 회전한다.
# 시간 가드: 노트북 시작 기준 TOTAL_LIMIT 150분(vLLM 기동 30분 포함). 남은 시간이 27분(=3x9분) 미만이면 새 과제를 시작하지 않는다(시작한 과제는 3번들 모두 돈다).
# 번들별 출력 폴더: OUT/<bundle>/{logs,patches,test_outputs,traces,task_results.jsonl}, 공통 OUT/records.jsonl. 해결 수(M5)는 V4 채점기로 따로 낸다.
# 서빙·평가 경로는 smoke_template.py(= abv2_template.py = 공식 스타터)와 같다. V4 과제이므로 학습·few-shot·스킬 리소스로 쓰지 않는다. 인터넷: 사용 안 함.
''' + t[t.index("import asyncio"):]

# ---------- 상수 ----------
rep('''BUNDLE = __BUNDLE__
EXPECTED_SHA = __EXPECTED__
TASK_IDS = __TASKS__
FILES = __FILES__
EMBED_INPUTS = __SRC_INPUTS__
EMBED_LIB = __SRC_LIB__
EMBED_SUMMARY = __SRC_SUMMARY__
''', '''BUNDLES = __BUNDLES__          # [(이름, 기대 zip sha256)] 정규 순서 v10, v14, v18
BUNDLE_NAMES = [b[0] for b in BUNDLES]
TASK_IDS = __TASKS__           # V4 과제 8개 (편집 거부 많은 5 + 대조 3)
FILES_ALL = __FILES__          # 번들 이름 -> {번들 상대경로: 텍스트}
EMBED_INPUTS = __SRC_INPUTS__
EMBED_LIB = __SRC_LIB__
EMBED_SUMMARY = __SRC_SUMMARY__
EMBED_MALFORMED = __SRC_MALFORMED__
EMBED_COMPARE = __SRC_COMPARE__
''')
rep('''TOTAL_LIMIT = 95 * 60        # 노트북 시작 기준 벽시계 상한(초)
NEXT_TASK_MIN_S = 9 * 60     # 남은 시간이 이보다 적으면 다음 과제를 시작하지 않는다
''', '''TOTAL_LIMIT = 150 * 60       # 노트북 시작 기준 벽시계 상한(초). vLLM 기동 30분 포함
NEXT_TASK_MIN_S = 27 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 3개 짝)를 시작하지 않는다
if SKIP_INFRA and os.environ.get("COMPARE_TOTAL_LIMIT_S"):   # DRYRUN/LOCAL 시험 전용: 상한 단축. 실제 실행에서는 읽지 않는다
    TOTAL_LIMIT = float(os.environ["COMPARE_TOTAL_LIMIT_S"])
FAKE_ADVANCE_S = float(os.environ.get("COMPARE_FAKE_ADVANCE_S", "0")) if DRYRUN else 0.0   # DRYRUN 전용: 가짜 실행 1건마다 가상 시계를 앞당겨 시간 가드를 시험
CLOCK_SKEW = [0.0]
''')
rep('(SRC_DIR / "smoke_summary.py").write_text(EMBED_SUMMARY, encoding="utf-8")\n',
    '(SRC_DIR / "smoke_summary.py").write_text(EMBED_SUMMARY, encoding="utf-8")\n'
    '(SRC_DIR / "malformed_args.py").write_text(EMBED_MALFORMED, encoding="utf-8")\n'
    '(SRC_DIR / "compare_summary.py").write_text(EMBED_COMPARE, encoding="utf-8")\n')
rep('import smoke_summary as SS  # noqa: E402  (과제별 표·smoke_summary.json)\n',
    'import smoke_summary as SS  # noqa: E402  (과제별 표·smoke_summary.json)\nimport compare_summary as CS  # noqa: E402  (M1~M4·T·판정 표·compare_summary.json)\n')
rep('''OUT = WORKING / "smoke"                      # OUT/<bundle>/{logs,patches,test_outputs,traces,task_results.jsonl}, OUT/records.jsonl
RESULTS = OUT / BUNDLE
RECORDS = OUT / "records.jsonl"''', '''OUT = WORKING / "compare"                    # OUT/<bundle>/{logs,patches,test_outputs,traces,task_results.jsonl}, OUT/records.jsonl
RESULTS_OF = {b: OUT / b for b in BUNDLE_NAMES}   # 번들별 출력 폴더
RECORDS = OUT / "records.jsonl"''')
rep('BUNDLE_DIR = WORKING / "bundles" / BUNDLE\n', '''BUNDLE_DIR_OF = {b: WORKING / "bundles" / b for b in BUNDLE_NAMES}


def rotated(k):
    """과제 k(0부터)의 번들 실행 순서: [v10, v14, v18] 을 k%3 만큼 왼쪽 회전."""
    r = k % len(BUNDLE_NAMES)
    return BUNDLE_NAMES[r:] + BUNDLE_NAMES[:r]


ORDER_PLAN = {iid: rotated(k) for k, iid in enumerate(TASK_IDS)}
''')
rep('''    "bundle": BUNDLE, "expected_sha256": EXPECTED_SHA, "task_ids": TASK_IDS,
    "note": "스모크: 점수는 판정에 쓰지 않는다. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지."''',
    '''    "bundles": dict(BUNDLES), "task_ids": TASK_IDS, "order_plan": ORDER_PLAN,
    "note": "편집 경로 비교(t_c2e16052): 번들 3개 x V4 과제 8개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지."''')
rep('''def elapsed():
    return time.time() - T0''', '''def elapsed():
    return time.time() - T0 + CLOCK_SKEW[0]''')

# ---------- (B) 번들 sha 대조: 3개 ----------
a, b = t.index("# =====================  (B) 번들 sha256 대조"), t.index("# =====================  S0 진단")
t = t[:a] + '''# =====================  (B) 번들 sha256 대조 — 서버·GPU·설치 단계 전  =====================
# 입력 트리 진단보다 먼저 한다: 번들 3개 중 하나라도 sha 가 다르면 아무것도 띄우지 않고 중단한다.
stage("B_bundle_sha")
SHA_GOT, SHA_BAD = {}, {}
for BNAME, EXPECTED_SHA in BUNDLES:
    zpath = WORKING / f"{BNAME}_rebuilt.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for name, text in sorted(FILES_ALL[BNAME].items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    SHA_GOT[BNAME] = hashlib.sha256(zpath.read_bytes()).hexdigest()
    if SHA_GOT[BNAME] != EXPECTED_SHA:
        SHA_BAD[BNAME] = {"expected": EXPECTED_SHA, "got": SHA_GOT[BNAME]}
    else:
        if BUNDLE_DIR_OF[BNAME].exists():
            shutil.rmtree(BUNDLE_DIR_OF[BNAME])
        with zipfile.ZipFile(zpath) as z:
            z.extractall(BUNDLE_DIR_OF[BNAME])
    zpath.unlink()   # 산출물에 zip 을 남기지 않는다(제출물 아님)
SHA_OK = not SHA_BAD
stage_end("B_bundle_sha", SHA_OK, expected=dict(BUNDLES), got=SHA_GOT, mismatched=SHA_BAD)
if not SHA_OK:
    finish(f"ABORT B: 번들 sha256 불일치 {json.dumps(SHA_BAD)} (서버·GPU 단계 전 중단)")

''' + t[b:]

# ---------- (C) 설정: 번들별 ----------
a, b = t.index("DEFAULTS = {"), t.index("def build_eval_config(models):")
t = t[:a] + '''DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
DECLARED_OF, ADAPTERS_OF, EVAL_USED_OF, SAMPLING_OF = {}, {}, {}, {}
for BNAME in BUNDLE_NAMES:
    _declared = sorted(discover_declared_models(BUNDLE_DIR_OF[BNAME]))   # swegemma 0.2.11 / adk_submission 0.2.13 API
    if len(_declared) != 1:
        finish(f"ABORT C: {BNAME} 선언 모델이 정확히 1개가 아님: {_declared} (서버 기동 전 중단)")
    DECLARED_OF[BNAME] = _declared[0]
    ADAPTERS_OF[BNAME] = discover_adapters(str(BUNDLE_DIR_OF[BNAME]), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    if ADAPTERS_OF[BNAME].adapters:
        finish(f"ABORT C: {BNAME} 에 어댑터가 있음 (이 비교는 어댑터 없음)")
    _raw = yaml.safe_load((BUNDLE_DIR_OF[BNAME] / "eval_config.yaml").read_text(encoding="utf-8")) or {}
    _sec = _raw.get("evaluation", _raw)
    EVAL_USED_OF[BNAME] = {k: (_sec[k] if k in _sec and _sec[k] is not None else d) for k, d in DEFAULTS.items()}   # 번들 값 그대로
    EVAL_USED_OF[BNAME]["max_time_minutes"] = float(EVAL_USED_OF[BNAME]["max_time_minutes"])
    SAMPLING_OF[BNAME] = (BUNDLE_DIR_OF[BNAME] / "configs" / "sampling.yaml").read_text(encoding="utf-8").strip()
if len(set(DECLARED_OF.values())) != 1:
    finish(f"ABORT C: 번들 간 선언 모델이 다름: {DECLARED_OF} (서버 기동 전 중단)")
if len({json.dumps(v, sort_keys=True) for v in EVAL_USED_OF.values()}) != 1:
    finish(f"ABORT C: 번들 간 eval_config 예산이 다름: {EVAL_USED_OF} (비교 조건 불일치, 서버 기동 전 중단)")
DECLARED = DECLARED_OF[BUNDLE_NAMES[0]]
EVAL_USED = EVAL_USED_OF[BUNDLE_NAMES[0]]
server = VllmServer(make_vllm_cfg(30 * 60), adapter_manifest=ADAPTERS_OF[BUNDLE_NAMES[0]])   # startup 30분
server_cmd = server.build_cmd()
lora_counts = {f: server_cmd.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")}
stage("C_plan", declared_model=DECLARED, eval_used=EVAL_USED, sampling=SAMPLING_OF, sampling_identical=len(set(SAMPLING_OF.values())) == 1, vllm_cmd=server_cmd, lora_flag_counts=lora_counts)


''' + t[b:]
rep("def build_eval_config(models):", "def build_eval_config(models, bname):")
rep("results_dir=RESULTS, submission_dir=BUNDLE_DIR,", "results_dir=RESULTS_OF[bname], submission_dir=BUNDLE_DIR_OF[bname],")
rep("        adapter_manifest=ADAPTERS,\n", "        adapter_manifest=ADAPTERS_OF[bname],\n")

# ---------- 서버/평가기: 번들별 Evaluator ----------
rep("EVALUATOR, CFG = None, None\n", "EVALUATORS, CFGS = {}, {}\n")
rep('''    CFG = build_eval_config(models)
    EVALUATOR = Evaluator(CFG)           # 구성 검증(생성까지). 실제 실행은 아래 FakeEvaluator
    META["applied_settings"] = applied_settings(CFG)
    stage("C_dryrun_eval", evaluator=type(EVALUATOR).__name__, applied=META["applied_settings"])''',
    '''    for BNAME in BUNDLE_NAMES:
        CFGS[BNAME] = build_eval_config(models, BNAME)
        EVALUATORS[BNAME] = Evaluator(CFGS[BNAME])   # 구성 검증(생성까지). DRYRUN 의 실제 실행은 아래 FakeEvaluator
    META["applied_settings"] = {b: applied_settings(c) for b, c in CFGS.items()}
    stage("C_dryrun_eval", evaluator=type(EVALUATORS[BUNDLE_NAMES[0]]).__name__, applied=META["applied_settings"])''')
rep('''    CFG = build_eval_config(models)
    EVALUATOR = Evaluator(CFG)
    META["applied_settings"] = applied_settings(CFG)
    base_log''', '''    for BNAME in BUNDLE_NAMES:
        CFGS[BNAME] = build_eval_config(models, BNAME)
        EVALUATORS[BNAME] = Evaluator(CFGS[BNAME])
    META["applied_settings"] = {b: applied_settings(c) for b, c in CFGS.items()}
    base_log''')
rep('''stage("C_ready", applied=META["applied_settings"], kv_cache_tokens''', '''stage("C_ready", applied=META["applied_settings"], kv_cache_tokens''')

# ---------- FakeEvaluator / run_task ----------
rep('''        h = int(hashlib.sha256((task.instance_id + BUNDLE).encode()).hexdigest(), 16)''',
    '''        h = int(hashlib.sha256((task.instance_id + self.bname).encode()).hexdigest(), 16)
        CLOCK_SKEW[0] += FAKE_ADVANCE_S''')
rep('''    docker = None

    async def evaluate_task''', '''    docker = None

    def __init__(self, bname):
        self.bname = bname

    async def evaluate_task''')
rep('''def run_task(iid, order_index, cap_s):
    """한 과제 실행 -> 기록 dict. 어떤 실패도 예외로 올리지 않는다."""
    task = all_tasks[iid]
    cfg = CFG
    evaluator = FakeEvaluator() if DRYRUN else EVALUATOR
    ctx = TimedContext(docker_manager=getattr(EVALUATOR, "docker", None),''', '''def run_task(iid, bname, task_k, order_index, cap_s):
    """한 과제 x 한 번들 실행 -> 기록 dict. 어떤 실패도 예외로 올리지 않는다."""
    task = all_tasks[iid]
    cfg = CFGS[bname]
    RESULTS = RESULTS_OF[bname]
    evaluator = FakeEvaluator(bname) if DRYRUN else EVALUATORS[bname]
    ctx = TimedContext(docker_manager=getattr(EVALUATORS[bname], "docker", None),''')
rep("task_index=order_index + 1, total_tasks=len(TASK_IDS), context=ctx)", "task_index=order_index + 1, total_tasks=len(TASK_IDS) * len(BUNDLE_NAMES), context=ctx)")
rep("instance_id=iid, repo=task.repo, bundle=BUNDLE, order_index=order_index, pair_index=order_index, status=status,",
    "instance_id=iid, repo=task.repo, bundle=bname, order_index=order_index, pair_index=task_k, status=status,")
rep('''start_utc=now_iso(), trace_path=''', '''start_utc=now_iso(), rot_pos=ORDER_PLAN[iid].index(bname), trace_path=''')
rep('''    META["tasks"].append({k: rec.get(k) for k in ("instance_id", "status",''', '''    META["tasks"].append({k: rec.get(k) for k in ("instance_id", "bundle", "status",''')
rep('''print(f"[{elapsed():7.1f}s] rec {rec.get('instance_id')} status''', '''print(f"[{elapsed():7.1f}s] rec {rec.get('instance_id')} {rec.get('bundle')} status''')

# ---------- 과제 루프 ----------
a, b = t.index("# =====================  과제 루프"), t.index("# =====================  (G) 마무리")
t = t[:a] + '''# =====================  과제 루프 (순차: 과제 k 마다 번들 3개를 회전 순서로, 150분 상한, 27분 가드)  =====================
STARTED, SKIPPED, RUN_INDEX = [], [], 0
try:
    stage("E_loop", n_tasks=len(TASK_IDS), n_runs=len(TASK_IDS) * len(BUNDLE_NAMES), total_limit_s=TOTAL_LIMIT, next_task_min_s=NEXT_TASK_MIN_S)
    for k, iid in enumerate(TASK_IDS):
        remaining = TOTAL_LIMIT - elapsed()
        if remaining < NEXT_TASK_MIN_S:   # 150분 상한: 남은 시간이 27분(=3x9분) 미만이면 새 과제를 시작하지 않는다
            SKIPPED = TASK_IDS[k:]
            print(f"[{elapsed():7.1f}s] time guard: remaining {remaining:.0f}s < {NEXT_TASK_MIN_S}s -> skip {SKIPPED}", flush=True)
            break
        STARTED.append(iid)
        for bname in ORDER_PLAN[iid]:
            remaining = TOTAL_LIMIT - elapsed()
            cap = min(TASK_WALL_CAP, remaining - SAVE_RESERVE)   # 과제 단위 시간 가드: 실행 1건 상한 15분 또는 남은 시간-1분
            on_record(run_task(iid, bname, k, RUN_INDEX, cap))
            RUN_INDEX += 1
    stage("E_done", started=STARTED, skipped_time_guard=SKIPPED, n_runs=RUN_INDEX)
finally:
    try:
        if not SKIP_INFRA:
            VLLM_LOG_OUT.write_text(head_tail(server._read_captured_output()), encoding="utf-8")
            server.stop()
    except Exception:  # noqa: BLE001
        pass
    for _ev in EVALUATORS.values():
        try:
            _ev.docker.cleanup_all()
        except Exception:  # noqa: BLE001
            pass
    flush_meta()

''' + t[b:]

# ---------- 마무리 ----------
a, b = t.index("# =====================  (G) 마무리"), t.index('META["final"] = "completed"')
t = t[:a] + '''# =====================  (G) 마무리: 번들별 smoke_summary + compare_summary.json  =====================
try:
    per_bundle = {}
    for BNAME in BUNDLE_NAMES:
        summ = SS.summarize(RESULTS_OF[BNAME])
        summ["summary"]["bundle_sha256"] = SHA_GOT[BNAME]
        per_bundle[BNAME] = summ
        (WORKING / f"smoke_summary_{BNAME}.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    comp = CS.compare({b: str(RESULTS_OF[b]) for b in BUNDLE_NAMES}, control_tasks=CS.CONTROL_TASKS)
    comp["skipped_time_guard"], comp["total_elapsed_s"], comp["bundle_sha256"] = SKIPPED, round(elapsed(), 1), SHA_GOT
    (WORKING / "compare_summary.json").write_text(json.dumps(comp, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    CS.print_report(comp)
except Exception as e:  # noqa: BLE001
    META["summary_error"] = traceback.format_exc()[-3000:]
    print("compare_summary error", repr(e), flush=True)
''' + t[b:]
rep('''META["final"] = "completed" if not SKIPPED else f"completed(time_guard skipped {len(SKIPPED)})"''',
    '''META["final"] = "completed" if not SKIPPED else f"completed(time_guard skipped {len(SKIPPED)})"''')
rep('''"src_smoke" not in str(p) and "bundles" not in str(p)''', '''"src_smoke" not in str(p) and "bundles" not in str(p)''')

out = ROOT / "src/compare/compare_template.py"
out.write_text(t, encoding="utf-8")
print("wrote", out, len(t))
