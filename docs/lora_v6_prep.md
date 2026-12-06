# LoRA v6 데이터 빌드 D1′ (카드 t_48660de7, CPU만·업로드 0·TPU/GPU push 0·제출 0·git push 없음)

설계: `~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v6/design.md`(사용자 승인 11/23 밤 "일단 해보자", 11/24 "시간제약은 나중에 생각하고 점수올리는 방법에 집중").
**선택 규칙은 두 번 바뀌었다.** 이 문서는 마지막 규칙(규칙 "나")의 구현과 실측 숫자를 적는다.

## 경위 (선택 규칙)
| 순서 | 규칙 | 결과 | 상태 |
|---|---|---|---|
| ① 설계 원안 | 학습 = 최종 `model_patch`가 바꾼 파일의 edit_file·write_file + submit_patch | 학습 단계 1,881(edit 780·write 602·submit 499), 교사 창 1,482, train sha `01e0b266…65a4` | **폐기(선택 규칙 정정 전)**. `model_patch`는 작업 폴더 전체의 git diff라 교사의 임시·검증 스크립트가 들어 있다(patch 파일 1,734개 중 새 파일 1,090). 학습 단계 중 667(35%)이 고치는 단계가 아니었다(리뷰어 재분석) |
| ② 리뷰어 정정 1′ (`design_r2_selection.md`) | ①에 테스트 경로 제외·"새 최상위 파일" 제외, submit 유지 | **빌드하지 않음** | 사용자 결정으로 ③에 대체됨 |
| ③ **규칙 "나"** (사용자 결정 2026-11-24 00:06 "추천대로 진행해줘") | **edit_file만**, 대상이 최종 patch에서 상태 `modified`이고 `path_kind == other_nested`(테스트 경로·최상위 파일 제외). **write_file·submit_patch는 학습 안 함**(학습되던 submit 499 중 457(91.6%)이 28번째 호출 뒤라서 예산 28과 어긋남 — 리뷰어 측정, 이 카드에서 다시 세지 않음). 최상위 modified 파일 edit 42개도 넣지 않음 | 학습 단계 **672**, 교사 창 **598**, train sha `482d608d…938a` | **현행** |

기록(AGENTS §3.5, 설계 §기록): **LoRA 학습 데이터 한 종류 안에서 손실 선택과 예산 문구 두 가지를 바꿨고, 일정 때문에 ablation은 하지 않는다.** 이 데이터로 점수가 달라져도 둘 중 무엇 때문인지는 이 카드로 알 수 없다.

## 만든 것
| 파일 | 역할 |
|---|---|
| `src/lora_v6/kit_build.py` | `src/lora_v5/kit_build.py` 복사 + 아래 세 가지만 변경. v3·v4·v5 코드는 그대로. `restore_thoughts.py`는 복사하지 않고 `src/lora_v5/`의 것을 불러 쓴다. |
| `src/lora_v6/make_tpu_dataset.sh` | v5 것 복사, 데이터셋 id `weense/gemma4-lora-v6-data`, 출력 `data/lora_v6_ds/`(git 제외). 설명 문구는 규칙 "나"로 고침. **업로드하지 않는다.** |
| `src/lora_v6/check_dataset.py` | v5 것 복사, 기본 폴더만 v6. manifest 재계산 `ok: true` |
| `src/lora_v6/d1_summary.py` | 출하 파일(`data/lora_v6_ds/think8k_*.jsonl`)을 빌드 장부 없이 다시 세어 D1′를 출력 → `analysis/lora_v6/d1_report.txt`. 학습된 호출의 대상 파일을 호출 글에서 읽고 **따로 짠 patch 읽기**로 상태·경로 종류를 매기고, 폐기한 첫 빌드와 호출 단위로 비교한다 |
| `src/lora_v6/build_twice_check.sh` | 두 번 빌드(A=실제 폴더, B=임시 폴더)해 파일 8개 sha 비교 → `analysis/lora_v6/twice_build_sha.txt` |
| `tests/lora_v6/{test_kit_build.py,mutants.py,mutants_parallel.sh,run_tests.sh}` | 테스트 24개(+ v5 정렬 12개 그대로 = 36개), 변이 32개(병렬 실행 스크립트) |
| `analysis/lora_v6/` | `build_report.json`, `instances_train.txt`, `d1_report.txt`, `twice_build_sha.txt`, `tests_out.txt`, `mutants_out.txt`, `unmatched_patch_files{.py,_out.txt}` |

## 바꾼 세 가지 (설계 §파일별 계획) — 그 밖은 v5 그대로
1. **교사 학습 단계 선택 = 규칙 "나"**: `edit_file`이고, 호출 경로(정규화 뒤)가 그 궤적의 최종 `model_patch` 파일 목록에 있고, 그 파일의 patch 상태가 `modified`(new·renamed·deleted 제외)이고, `path_kind(q) == "other_nested"`(테스트 경로 — `tests`/`test` 폴더, `test_*`·`*_test.py`·`conftest.py` — 와 저장소 최상위 파일 제외)인 단계만. `write_file`·`submit_patch`·`run_command`·`read_file`과 나머지는 손실 0으로 이력에 둔다(글은 v5처럼 정리된 글 그대로 보임). v5의 조건은 그 위에 그대로(정리 뒤 글이 남아야 함, 오류 관찰 호출은 학습 안 함, 한중일·빈 글·글 없음 제외). 코드: `step_selected` / `path_kind`. `in_final_patch`는 보고용(첫 규칙이 고른 단계 수 세기)이다.
2. **예산 문구**: 교사 창 첫 user의 `Tool calls allowance`를 28로 둔다(`TEACHER_CALLS = 28`; v5는 40). system의 `## Budget: 28 tool calls`는 원래 28.
3. **손실 토큰 0인 교사 창 제외**: 창을 만드는 `windows2`에는 v5부터 `if trained:` 가드가 있어 손실 없는 창은 원래 쓰지 않는다. v6에서 새로 한 일은 ① 학습 단계가 하나도 없는 궤적을 오류가 아니라 "창 0개"로 받는 것(규칙 "나"에서는 36개 궤적), ② 출하 파일에서 손실 토큰 0인 창이 0개임을 토큰 수준으로 다시 세는 검사(`windows_without_loss_tokens`), ③ 이 가드를 끈 변이(`v6:zero_loss_windows_kept`)를 테스트가 잡는 것이다.

## patch 파일 일치 판정 (카드 1번; 선택 규칙과 무관한 입력 사실이라 첫 빌드와 같다)
- **파일 목록**: 원본 parquet `data/lora_v5_src/trajectories.parquet`(sha256 `14048dd1…efa1` 확인)의 `model_patch` 열, 키트 `id` == `trajectory_id`인 행. `diff --git a/X b/Y` 머리줄만 읽는다. `a/P b/P`는 두 쪽이 같아지는 한 곳에서 자르고(공백·` b/` 든 경로도 맞게 읽음), 이름이 바뀐 경우(a≠b)는 두 경로를 다 넣는다(상태 renamed). git 따옴표 이름은 읽지 않고 `unparsed`로 센다. 상태는 머리줄 바로 뒤의 `new file mode`·`deleted file mode`로 정한다(없으면 modified).
- **경로 맞춤**: 호출의 `filepath`와 patch 경로 둘 다 같은 규칙(`norm_path`)을 거친다: 원본 작업 폴더 → `/workspace`, `/workspace/` 앞부분 떼기, 앞의 `./` 떼기. **정확한 문자열 일치**로 판정한다(파일 이름만 같은 것은 일치로 안 친다).
- **결과(593궤적 전부)**: patch 머리줄 1,734개 중 읽지 못한 것 **0**, 빈 `model_patch` 궤적 **0**. patch 파일 1,734개(modified 644 · new 1,090).

| 호출 | 전체 | patch 파일 안(일치) | 안 맞음 | 그중 파일 이름만 같음 |
|---|---|---|---|---|
| edit_file | 997 | 867 (modified 830 + new 37) | **130** | 2 |
| write_file | 2,057 | 620 (전부 new) | **1,437** | 1 |

- 절대 경로(작업 폴더 밖) 호출 **0**. 이름만 같은 3건: brightway2-analyzer-19의 `tests/contribution.py` edit 2건(patch는 `bw2analyzer/contribution.py`, 다른 파일이라 맞는 불일치), pygeoapi-671의 write_file `geopython__pyapi__0.10/test_all_edge_cases.py`(에이전트가 잘못된 작업 폴더 이름을 쓴 경로; 일치로 안 쳐서 학습 안 됨).
- **patch 쪽에서 본 불일치**: patch 파일 1,734개 중 edit/write 호출이 한 번이라도 닿은 것 1,263, **닿지 않은 것 471개**(287궤적; 새 파일 470 + 기존 파일 수정 1, `unmatched_patch_files_out.txt`). 규칙 "나"의 대상(modified)은 644개이고 그중 edit 호출이 닿지 않은 것은 1개다.
- **독립 확인**: `d1_summary.py`의 따로 짠 patch 읽기(정규식, 머리줄 블록 단위)와 `kit_build.patch_files`가 593개 patch 전부에서 같은 파일·같은 상태를 읽는다(다름 0).
- 규칙 "나"의 선택 흐름(단계 수): 경로 규칙을 통과한 edit_file **740** → 글 없음 58, 오류 관찰 9, 한중일 1 → **672 학습**(창에 안 들어간 것 0). 첫 규칙이 고르던 단계는 2,080이었다.

## D1′ 수치 (전부 충족 → PASS) — `analysis/lora_v6/d1_report.txt`
문턱: 사용자 결정(2026-11-24 00:06)이 1,000 문턱을 D1′-n·D1′-s로 바꿨고, 나머지는 카드 그대로. 숫자를 본 뒤 바꾼 문턱 없음.

| 기준 | 값 | 판정 |
|---|---|---|
| D1′-n 학습 교사 단계 665~679 (672 ±1%) | **672** (리뷰어 scratch 빌드와 같은 값) | PASS |
| D1′-s 교사 손실 토큰 몫 ≥ 30% | 교사 498,662 / (교사 498,662 + native×2 704,754) = **41.44%** | PASS |
| 학습 단계 중 run_command·read_file 0 | **0 · 0** (출하 파일의 손실 1 구간을 호출 도구별로 따로 세어 확인: `{"edit_file": 672}`) | PASS |
| 추가: 학습된 write_file 0 · submit_patch 0 | **0 · 0** | PASS |
| 추가: 학습된 edit 중 테스트 경로 0 · 최상위 0 · patch 상태가 modified 아닌 것 0 | **0 · 0 · 0** (출하 파일의 호출 글에서 대상 파일을 읽고 따로 짠 patch 읽기로 분류; `edit_file|modified|other_nested` 672) | PASS |
| 교사 창 문구 28 비율 100% | **598/598** (`- Tool calls allowance: 28 calls` 정확히 1번) | PASS |
| 오염 0 (v5와 같은 검사) | **0**(valset id V4∪V2∪V3b 109개·PR 번호, 교사 593 인스턴스·430 저장소, native 55 인스턴스, 평가 50 저장소, 출하 train+valid 3,566창 전체 텍스트) | PASS |
| `__public_sft` 0 | **0**(출하 train+valid 전체 텍스트) | PASS |
| 두 번 빌드 sha 같음 | **8/8 SAME**: train `482d608d6774356ff4e43a8f807ee2ec5a73d1ad9c50f1cf5abb077a0381938a`, valid `043f1632…06a37`(v4 파일 그대로), manifest `355136c1aa8614c010fd655d50da280aca63476b0261d0337e4eec721fa8384c`, build_report·instances·dataset-metadata 포함(빌드 총 3회 train sha 동일) | PASS |
| 테스트 통과, 변이 검출 수 | **36 passed**(v6 24 + v5 정렬 12), **변이 32/32 검출**(v5에서 가져온 14 + v6 18). 사용자가 지정한 셋(submit 학습·write_file 학습·최상위 포함)과 테스트 경로·새 파일·이름 바뀐/지운 파일·patch에 없는 파일 edit·write_file을 patch 파일에 켠 경우·read_file 선택·탐색 손실 다시 켬·문구 40·손실 0 창 유지 등 | PASS |
| TPU 추정 ≤ 6.5h | **3.34h** = 3,334스텝(에폭당 3,334창 ÷ 스텝당 2창 = 1,667 × 2에폭) × 2.80초 + 오버헤드 0.75h(보수). 설계 0.5h면 3.09h, v4 실측 오버헤드 0.306h면 2.90h. **교차 확인**: v5 실행 5.83h/6,994스텝 = 3.00초/스텝(전부 포함) × 3,334 = 2.78h. 모든 창이 8,192 버킷이라 스텝 비용은 글 길이와 무관(v4·v5 실측). 대기열은 이 추정에 안 들어간다 | PASS |

**보고만**
- (도구 | patch 상태 | 경로 종류)별 학습 수: `edit_file | modified | other_nested` **672** (그 밖의 조합 0).
- 학습 단계 생각 길이: 토큰 중앙값 **409.5**·평균 **416.2**(글자 중앙값 1,604·평균 1,615.3, p10 81·p90 3,114). 첫 단계(k=0)는 학습 대상 0개. 이전 빌드 90 / 251.7, v5 22 / 99.9.
- 창 수: 교사 **598**(이전 빌드 1,482, v5 4,257) · native 1,368×2 = 2,736 → 에폭당 **3,334**(이전 4,218, v5 6,993), 검증 232(v4 파일).
- 궤적별 학습 단계(593궤적 모두 세고 0도 센다): 최소 **0**(36궤적), 중앙 **1**, 최대 **6**; 1개 이상 있는 궤적 **557/593**. 손실 1 토큰: 교사 498,662 · native 352,377×2.
- 학습 비율 672/672 = 100%.
- **이전 빌드(train sha `01e0b266…`, 폐기) 대비 빠진 단계**(호출 단위로 비교, 새로 생긴 단계 0 · 이전 빌드 안에 있던 672개는 그대로 있음): **1,209** = write_file 602(new 새 파일: 테스트 경로 311 · 최상위 290 · 중첩 1) + submit_patch 499 + edit_file 108(modified 테스트 경로 34 · modified 최상위 42 · new 테스트 경로 14 · new 최상위 18). 이전 빌드의 학습 대상은 1,882(1개는 창에 안 들어감)이고 빌드 장부로는 1,210이 빠졌다(차이 1 = 그 단계).
- 학습된 edit_file 672 중 **추가한 줄이 최종 patch에 하나도 남지 않은 것**(보고만; 정의: `new_string`에서 `old_string`에 없는 비어 있지 않은 줄 = 추가한 줄, 같은 줄이 그 파일의 patch `+` 줄에 있으면 남은 것): 전부 남음 632 · 일부 남음 24 · **하나도 안 남음 9** · 추가한 줄 없음(삭제만) 7. 리뷰어가 이전 714(modified 중첩 672 + 최상위 42)에서 센 12/12(660/30/12/12)와 같은 정의로 센 값은 아니다. 같은 714에 내 정의를 쓰면 669/27/9/9로 다르다(줄 비교를 rstrip 뒤 정확 일치로 했고 리뷰어 스크립트는 못 봤다). 하나도 안 남은 것은 나중에 고친 초안으로 보이나 하나씩 확인하지는 않았다.

## 읽을 때 조심할 것
1. **학습 단계가 이전 빌드의 36%(672/1,881)로 줄었다.** 궤적당 중앙값 1개이고 36개 궤적(`asottile__dead-21`·`yesqa-41` 같은 저장소 최상위 단일 모듈 저장소가 다수 — 최상위 파일을 안 넣은 결과로 보임 [추정])은 학습 단계가 0이라 교사 창이 없다.
2. **submit_patch가 학습에서 빠졌으므로 교사 쪽의 "끝내는 단계"는 손실 0**이다. submit 호출 자체의 학습은 native 창(v4 창 그대로, 두 번)에만 있다. 이 변경이 호출 수·종료 시점에 주는 영향은 이 카드로 알 수 없다.
3. 이력에 남은 교사 탐색 글은 v5와 같이 정리된 글 그대로 보인다(손실만 0). "이력에서도 지운다"는 설계에 없어서 하지 않았다.
4. v6은 "LoRA 학습 데이터 한 종류 안에서 손실 선택과 예산 문구 두 가지를 바꿨고, 일정 때문에 ablation은 하지 않는다". 이 데이터로 점수가 오른다 해도 둘 중 무엇 때문인지는 이 카드로는 알 수 없다.
5. TIME 관문(1.10배)과 일정은 사용자 결정에 따라 보고만 한다. 어댑터 자체 비용 약 1.17배는 데이터로 없앨 수 없다는 설계의 사전 위험 기록은 그대로다.
6. 미확인: 이 데이터로 학습한 어댑터의 행동·점수(TPU·GPU 단계는 별도 카드·사용자 승인).

## 재현
```
.venv_h0211/bin/python src/lora_v6/kit_build.py all           # data/lora_v6_build/, analysis/lora_v6/ (50초)
bash src/lora_v6/make_tpu_dataset.sh                          # data/lora_v6_ds/ (업로드 0)
.venv_h0211/bin/python src/lora_v6/check_dataset.py           # manifest 재계산
.venv_h0211/bin/python src/lora_v6/d1_summary.py > analysis/lora_v6/d1_report.txt   # 폐기한 첫 빌드 파일(--old-train)이 있으면 호출 단위 비교도 출력
bash src/lora_v6/build_twice_check.sh | tee analysis/lora_v6/twice_build_sha.txt
tests/lora_v6/run_tests.sh -q                                 # 36 passed
bash tests/lora_v6/mutants_parallel.sh | tee analysis/lora_v6/mutants_out.txt    # 32/32 caught (5개 병렬, 순차는 .venv_h0211/bin/python tests/lora_v6/mutants.py)
```
`kit_build.py` sha256 `223a8119c1ad2f30c3b29e05861a36541d918f2a56593708e23f81e33fed9cb9`(build_report 입력란과 일치).
