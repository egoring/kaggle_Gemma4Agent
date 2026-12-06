# LoRA v3 1단계 준비 (CPU) — 작업 기록 (카드 t_101c783c, 2026-11-06)

**상태: 범위 변경 4·5로 (B) single_v10 합성 데이터 경로가 "보관"으로 바뀌어 여기서 중단했다.** GPU·Kaggle push·제출 0. 아래는 중단 시점까지의 사실이다.

## 만든 것 (보관 대상, 모두 커밋)
- `src/sft/gold_traj.py` 변형 `single_v10`(기존 변형 동작 불변, `tests/sft` 41 passed). 시스템 = 하네스 `compile_submission(v10_temp10)`, 첫 user = 0.2.11 `build_agent_prompt`(v10 예산 8.0분/28/80, 명령 timeout 240, Code Intelligence 절은 하네스와 같은 방식으로 켬), 도구 9개, 순서 grep→read→edit→확인 1회(`python -c "import m"`, 실패하면 `py_compile` 1회)→submit→요약, 호출 ≤9.
- `src/sft/fix_pairs_select.py`: `select-v3/fetch-v3/build-v3` 추가(시드 20261106, C1 평가 81개 저장소를 학습에서 제외, 순위가 있는 후보 목록). 기존 `select/fetch/build` 동작 불변. 필터 단계 수는 C1과 같다(4,792 → 3,799).
- `src/sft/build_lora_train.py --thinking on`: 서빙 템플릿(enable_thinking=True) 렌더, 모든 assistant 메시지에 자리표시 사고 한 문장(reviewer 정정 2), 손실 1 = 도구 호출 블록(+`<|tool_response>` 정지 토큰), 사고·도구 응답·요약 = 0. 기존 thinking off 경로 불변. 평가 프롬프트: 평가 쌍 initial/preedit + v10 GPU 트레이스 중간 상태 30개.
- `src/lora_v3/`(train, run_train[sched-fit = N 축소, 1 epoch 완주], offline_eval[G1~G5], inputs, make_dataset_stage, gen_parallel, aggregate_gen), `src/make_lora_v3_kernel.py` → `kernels/lora_v3_s1/`(GPU 학습 커널; 범위 변경 4 (1)에 따라 **쓰지 않는다**), `tests/lora_v3/`(18 passed, 1 skipped[데이터 미빌드]).
- `analysis/lora_v3/compare_first_two.py`(+결과 json), `analysis/lora_v3/contamination_check.py`(미실행: 최종 데이터 없음).

## 측정 사실
1. **첫 두 메시지 바이트 비교**: v10 GPU 트레이스가 있는 26과제(공개 과제, 형식 비교에만 사용) system 26/26, user 26/26 동일(`analysis/lora_v3/compare_first_two.json`). 차이 2개를 고쳤다: ① 트레이스의 system은 strip 된 것 ② 트리 정렬은 Kaggle 샌드박스의 en_US형 collation(구두점 무시·대소문자 무시)이고 로컬 Docker는 C 로케일이다 → `collate_key`로 재현(26개 트리 전부 일치, 테스트로 고정).
2. 렌더 정확성: 서빙 템플릿+도구 9개+thinking 렌더의 토큰 수가 v10 트레이스에 기록된 `prompt_tokens`와 ±3% 이내(예 10773 vs 10786). 중간 상태 30개 모두 이 조건으로 골랐다(33개 시도, 3개 불일치).
3. 생성(single_v10, 로컬 Docker, 과제당 약 22초): 평가 후보 112 중 resolved 105(실패 7 = 호출 >9). 학습 후보 214 중 resolved 197(too_many_tool_calls 15, no_identifier 2). 재실행 검증은 gold_traj의 새 샌드박스 2회 일치(전부 통과).
4. 길이(max_len 6144, 평가 105개): 중앙값 5,494 / p95 7,985, ≤6144 69개(66%). 왕복 실패 0/105, 마스크·접두 검사 실패 0.
5. 기존 회귀: `tests/sft` 41 passed, `tests/lora_p1` 57 passed + 1 failed(원래 실패하던 `test_kernel_generator_is_deterministic`, `make_lora_p1_kernel.py`의 UnicodeDecodeError, 이번 변경과 무관) + 1 skipped. `src/lora_p1`, `src/make_lora_p1_kernel.py`, `kernels/lora_p1` 바이트 불변(git diff 0).
6. 커널 상한 합(GPU 학습 커널): 20+45+330+10+30+90 = 525분 ≤ 540분(9h).

## 하지 않은 것 (범위 변경 4·5 때문)
- 학습 360/평가 60 확정 빌드, 오염 검사 실행, 데이터셋 스테이징, 커널 DRYRUN 완주(시험 실행이 DRYRUN 도중 중단됨, 완주 확인 없음).
- 새 범위(키트 native+external B, TPU 렌더, `lora_v3_verify` 커널)는 이 코드 위에서 새 카드로 진행해야 한다.
