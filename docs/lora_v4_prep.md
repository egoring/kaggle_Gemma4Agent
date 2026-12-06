# LoRA v4 데이터 준비 (카드 t_cce6e649, CPU만, push·업로드 없음)

설계: `~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v4/design_prep.md` (t_7457299a). 이 문서는 구현과 실측 숫자만 적는다.

## 만든 것
| 파일 | 역할 |
|---|---|
| `src/lora_v4/build_native_rft.py` | 키트 native 103 → 턴 단위 창. 입력 sha·오염·분할·창·마스크·보고서 |
| `src/lora_v4/make_tpu_dataset.sh`, `check_dataset.py` | vendor `prep_data.py` 그대로(variant `think8k`, `weense/gemma4-lora-v4-data`, 비공개, **업로드 없음**), manifest 재계산 검사 |
| `src/lora_v4/mid_prompts.py` | mid 30 수정(트레이스 `thinking` message → `reasoning_content`/`reasoning`) |
| `src/lora_v4/make_tpu_kernel.sh`, `check_tpu_kernel.py` → `kernels/lora_v4_tpu_train/` | vendor `build_kernel.py` 산출 + 런처 가드 한 줄(8.5→3.0h) |
| `src/lora_v4/{verify_summary,offline_eval,verify_template}.py`, `src/make_lora_v4_verify_kernel.py` → `kernels/lora_v4_verify/` | 점검 커널(`--unpinned`)과 판정 함수(G1·G2·G5·G6·시간·행동) |
| `src/lora_v4/replay_v3.py` | v3 원자료를 v4 판정 함수에 넣어 FAIL 재현 |
| `tests/lora_v4/` | 32개 테스트, DRYRUN 포함 |
| `src/lora_v4/verify_windows.py` | 벤더 `tokenize_windows`로 R10/R11 창·마스크 재검사(702f83d 대비 비교 옵션) |
| `src/sft/build_lora_train.py` | `build_mid_prompts(..., restore_fn=None)` 선택 인자만 추가(기본 동작 불변) |

실행: `.venv_h0211/bin/python src/lora_v4/build_native_rft.py && bash src/lora_v4/make_tpu_dataset.sh && bash src/lora_v4/make_tpu_kernel.sh && .venv_h0211/bin/python src/lora_v4/mid_prompts.py && .venv_h0211/bin/python src/make_lora_v4_verify_kernel.py --unpinned`

## 명세와 실제 데이터가 달랐던 점 (보고, 카드 코멘트 263)
main 1,721턴 중 **300턴(41개 에피소드)은 ADK 압축 이후 턴**이다. 첫 user가 과제문이 아니라 요약(`For context:[model] said: …`)이고 이력에는 최근 단위만 남는다. 그래서 각 턴의 `request.messages`를 그대로 렌더해 prefix와 맞추고(1721/1721, 압축 이후 300/300), 단위 경계·j 범위는 그 요청의 이력 단위 수 기준으로 잡았다. 학습 모드 머리는 원래 과제 턴 = single_v10, 압축 이후 턴 = 키트가 서빙한 머리(system+요약 user). 이 결정은 리뷰에서 판단한다. `--post-compaction exclude`로 뺄 수 있다(그러면 train 창 1,124개라 C10의 1,300에 못 미친다).

원래 과제 턴 vs 압축 이후 턴(창 수 / 손실 1 토큰, r2 기준): 전체 1,326 / 354,845 vs 274 / 65,109. train 1,124 / 293,227 vs 244 / 59,150. valid 202 / 61,618 vs 30 / 5,959. (r1: 1,340 / 365,384 vs 274 / 64,287 — 아래 R10·R11로 바뀜.) 압축 이후 턴 포함은 reviewer 승인(r1 리뷰).

## 리뷰 r1 정정 R10·R11 (설계자 정정, 구현 반영)
- **R10**: k>0 창의 생성 머리 `<|channel>thought\n`(H, 3토큰)을 문맥에서 빼 손실 1 세그먼트로 만든다. 창 = `[[머리,0],[꼬리−H,0],[H,1],[completion,1]]`. 서빙 템플릿은 tool_response 뒤에 머리를 붙이지 않아 v10에서는 모델이 H를 직접 낸다. 토큰은 702f83d와 같고(1600/1600) 손실 위치만 k>0 창마다 정확히 3곳(1501창) 달라진다. k=0 창(99)은 그대로다.
- **R11**: k>0에서 j ∈ 0..m−1. 이력 단위가 1개도 남지 않는 창 14개(train 13 / valid 1)는 건너뛴다(건너뜀 7→21).
- 확인: `src/lora_v4/verify_windows.py --r1-dir <702f83d 렌더>` → ALL OK (벤더 `tokenize_windows`로 토큰·마스크 재계산). 테스트 `test_r10_*`, `test_r11_*`, `test_verify_windows_*`. 한 줄 되돌린 mutant(R10: H를 다시 문맥에 붙임 / R11: j 범위를 0..m으로)와 r1 렌더(702f83d)에서 각각 4·4·5개 테스트가 실패한다.
- k>0 창의 이력 단위 수 분포(최소 1, 0단위 0개): 1:137 2:163 3:185 4:182 5:169 6:153 7:129 8:109 9:86 10:62 11:44 12:33 13:22 14:12 15:5 16:6 17:3 18:1 (중앙 5, 최대 18).

## 추가로 발견한 점 (설계 위험, 결정은 reviewer)
1. (R10으로 해결) 키트 prefix는 k>0에서 `<|channel>thought\n`으로 끝나지만 v10 하네스의 실제 프롬프트에는 그 머리가 없다(기록된 prompt_tokens가 머리 없는 렌더와 중앙값 Δ 0으로 일치, 머리를 붙이면 +3). r1은 이 머리를 문맥(손실 0)에 뒀지만 r2부터 손실 1 세그먼트라 사고를 열지 말지의 결정도 학습한다. G6이 효과를 잰다.
2. 시스템 프롬프트는 4,731 *글자*(UTF-8 4,737바이트).

## 실측 (C1~C14)
- C1 sha 일치, 에피소드 103, 과제 55, main 1,721, 압축 호출 45.
- C2 오염: 대회 저장소·포크 0, id·PR 텍스트 적중 0, train∩valid 인스턴스 0, 학습·검증 인스턴스 ∩ valset id 0, 평가 initial 50 저장소 ∩ 학습 저장소 0.
- C3 system 103/103, tools 103/103(모든 main 요청), 첫 user 알려진 2곳 차이 103/103.
- C4 prefix 텍스트 1721/1721, encode(prefix)=prompt ids 1721/1721, encode(completion)=completion ids 1695/1721(불일치 26 = served_ids_unchanged True 14 / False 12).
- C5 검증 모드 창 토큰 일치 100%(`prompt_ids[:h]+prompt_ids[b_j:]+[H]+encode(completion)`), full·왕복 835/835는 `prompt_ids+completion_ids`와 같음. 검증 모드 창 1,703개 토큰 일치 1,703/1,703. C5′: 702f83d 창과 토큰 1600/1600 동일, 마스크 차이 정확히 3위치 × 1501창, k=0 99창 마스크 동일.
- C6 오류·가림 100(= 97 + 4 − 겹침 1), 대상 1,621, 창 1,600(full 777, truncated 823), 건너뜀 21(= 7 + 이력 0단위 14), 최대 8192. k>0 창은 손실 1 세그먼트가 정확히 2개([H, completion], 끝에 연속), k=0 창은 1개.
- C7(벤더 `tokenize_windows`로 재계산) 손실 1 토큰 = completion 합 415,451 + 3×1501 = 419,954. 첫 손실 직전 토큰이 `<tool_response|>`(k>0) 1501/1501, `<|turn>model\n`(k=0) 99/99. 마지막 토큰 `<|tool_response>` 1,497 + `<turn|>` 103 = 1,600/1,600. C8 자리표시·`__public_sft_output`·CJK·`[REDACTED_` 0, 사고 토큰 비율 0.7053(H 포함).
- C9 tool_error 63, mandatory 34, 겹침 0, 합 97, 가림 4.
- C10 검증 저장소 6(asfhyp3/hyp3-sdk, astanin/python-tabulate, codesankalp/dsalgo, pre-commit/pre-commit-hooks, tern-tools/tern, ucfopen/canvasapi), 겹침 0. train 1,368창 / 손실 1 352,377 토큰, valid 232창 / 67,577.
- C11 manifest 재계산 일치, 2회 빌드 sha 동일(train `3b14da9e…`, valid `043f1632…`, manifest `4671e2b7…`).
- C12 kernel.py sha256 `2ec8c95a…feae1`(r1과 같음, kernel은 데이터 내용과 무관), 시간 추정 1,368×2÷2×2.80s + 0.75h = 1.814h ≤ 3.0h.
- C13 mid 30: 채널 30/30. Δ(새 형식) 최소 0 중앙 0 최대 12, 옛 형식(같은 스텝) −57/−12/−5, 옛 v3 파일 mid는 채널 0개.
- C14 DRYRUN 완주(PASS는 가짜 데이터), v3 원자료 FAIL(G2-initial 1.387, G5-initial 1.290, 시간 중앙값 1.464, G6 23/150 vs 3/133).

G6 계산 규칙: 첫 호출 이후, 사고(`thinking`)가 없는 에이전트 단계(메시지 없는 호출, 직전에 사고 단계가 없는 final)를 센다. `text` 파편은 뒤 단계와 한 호출이라 따로 세지 않는다. 분모 = `total_llm_calls − 과제 수`.
