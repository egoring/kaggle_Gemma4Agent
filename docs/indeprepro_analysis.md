# 독립 재현 테스트 사전 분석: 틀린 수정이 모델 검증을 통과한 이유 (t_adc8dcf6, 2026-11-04, CPU·로컬 Docker만, GPU 0·push 없음·제출 없음)

정의와 수치만 적는다. 해석·GO/NO-GO 판단은 reviewer-bot이 한다. 스크립트 `analysis/indeprepro.py`(build / probe / aggregate), 테스트 `tests/indeprepro/test_indeprepro.py`, 원자료 `results/indeprepro/`(gitignore; `summary.json`·`summary_runs.json`·`tables.md`만 `git add -f`). 정답 패치·정답 테스트·에이전트 패치·산출물 본문은 이 문서와 git에 넣지 않았다(`results/indeprepro/runs.json`·`probes/`에만 있고 gitignore).

## 1. 정의

**대상 (출처별).** R = 에이전트 최종 패치가 정답 패치의 소스 `.py`(tests/·docs/·docs_src/·`test_*` 제외, `wrongfix_features.is_src`와 같은 규칙)를 하나 이상 수정했는데 미해결인 실행. S = 같은 출처에서 해결된 실행. U = 미해결이면서 정답 소스 파일을 안 건드린 실행(표에만 수 표기).
- `abv2`: v9_budgetfit 34 + v10_temp10 34. 해결 판정은 `results/v3_abv2/*.jsonl`(wrongfix와 동일). R = 22(`analysis/wrongfix_types.csv`의 landed_in_patch=1 22행과 같은 수).
- `cmp_v10`: `data/compare_*_gpu/`의 **v10_temp10** 재실행. 비교 디렉터리 7개(budget·editpath·v20·v22·v23·v24·v28)에서 v10 쪽만. 해결 판정은 `results/compare_*/v4_grade_v10_temp10.jsonl`(V4 로컬 채점). abv2와 같은 번들(v10_temp10), 같은 GPU 조건(L4×4, vLLM, 31B QAT).
- `cmp_variant`: 같은 비교 디렉터리의 **v10이 아닌 번들**(v14·v18·v20·v22·v23·v24·v25·v26·v28). 프롬프트·도구·예산이 달라 "같은 조건"이 아니므로 headline 집계에서 제외하고 따로 낸다.
- headline = abv2 + cmp_v10. 같은 과제를 여러 번들·재실행이 푼 경우 각각 별도 실행으로 센다(과제 단위 독립이 아님).

**검증 산출물 추출 (trace 복원).** 호출 순번 = 도구 호출을 trace 전체에서 1부터 센 번호.
- write_file(경로 새 파일) → 파일 산출물, 이후 같은 경로의 write_file·edit_file(성공)을 적용해 **마지막 내용**을 복원한다. edit_file의 old_string이 없으면 `edit_miss`로 센다.
- 셸: `cat > f <<EOF`·`cat <<EOF > f`·`tee f <<EOF`·`echo '…' > f` → 파일 산출물, `python - <<EOF`·`python -c "…"` → 인라인 산출물, `pytest …`·`python -m pytest|unittest …` → pytest_cmd 산출물(모델이 새로 쓴 파일을 가리키면 그 파일 산출물의 실행으로 센다). `timeout N`·`ENV=…` 접두는 벗긴다.
- 실행 기록: 호출 순번, 종료 코드, 실패 여부. **실패 = 종료 코드 ≠ 0, 또는 출력에 `Traceback (most recent call last)`·`AssertionError`·`FAILED`·`N failed`**(카드 정의 + pytest 줄 추가). 한 명령에 실행이 여러 개면 같은 종료 코드·출력을 각각에 붙인다(근사).
- **첫 소스 편집**: 산출물이 아닌 경로에 대한 성공한 edit_file/write_file, `sed -i`·`perl -i`·`patch`·`git apply`, 기존 소스 경로를 언급하며 파일 쓰기를 하는 heredoc·`python -c`·스크립트 실행(이런 스크립트는 산출물이 아니라 소스 편집으로 센다. `mutator_scripts`). 실패한 편집(status≠ok)은 세지 않는다.
- 산출물마다 `written_before_first_edit`(생성 호출 < 첫 소스 편집), `pre_edit_exec`(첫 소스 편집 전에 실행했는가), `pre_edit_fail`(그때 실패했는가)를 기록한다(`results/indeprepro/summary_runs.json`에 실행별 목록).

**바뀐 API와 관련성.** 정답 소스 패치에서 "바뀐 API 이름" G = (a) 바뀐 줄에 나오는 `def`·`class` 이름 (b) 기준 소스(`data/raw/snapshots/<iid>.tgz`를 스트리밍으로 읽음)를 `ast`로 파싱해 바뀐 줄(삭제 줄·삽입 위치)을 감싸는 **가장 안쪽** 함수·클래스 이름. dunder·길이 3 미만은 제외. G가 빈 과제는 3개(rich_3105·rich_3278·rich_3718). 산출물이 관련 있음(relevant) = 내용(파일·인라인) 또는 명령(pytest)에 G의 이름이 단어로 나오거나, pytest_cmd가 정답 test_patch가 건드린 테스트 파일 이름을 대상으로 함. `relevant_ids`를 실행별로 남겼다.

**T 라벨 (실행당 하나, T2 > T1 > T0).** 관련 있는 산출물만 센다.
- T0 = 관련 있는 산출물이 없음.
- T1 = 관련 있는 산출물이 있지만 첫 소스 편집 전에 실패로 재현한 적이 없음.
- T2 = 관련 있는 산출물 중 하나가 첫 소스 편집 전에 실행되어 실패함.
- 민감도 `T_any`: 관련성을 무시하고 산출물이 하나라도 있으면 T1 이상으로 센 같은 규칙(표의 "(민감도)" 행).

**변별력 검사 D 라벨.** 산출물 마지막 내용을 Docker 컨테이너(`swebench-sandbox:latest`, 과제별 V4 휠 폴더 `configs/valset_v4_envs.json`; abv2 과제 34개도 모두 V4 환경에 있다)의 `/workspace`에서 **세 상태**로 실행한다: empty(원래 코드), agent(에이전트 최종 패치), gold(`data/raw/tasks.jsonl`의 patch). 설정 순서는 `verify_task`와 같다(휠·스냅샷·editable 설치·테스트 의존성·pytest 설정·baseline commit). 정답 test_patch는 적용하지 않는다(에이전트도 못 봤다). 상태 사이는 `git reset --hard; git clean -fd`로 되돌리고, 같은 상태의 산출물 사이에서는 쓴 파일만 지운다.
- 실행 명령: 파일 산출물은 trace에서 실행한 마지막 명령(`python3 repro.py` 등), 인라인은 `/tmp`에 쓴 뒤 `PYTHONPATH=/workspace python3 <파일>`, pytest_cmd는 trace의 명령 그대로(`pytest`→`python3 -m pytest`, `rm`·`git checkout|reset|apply|clean`·`sed -i`·`pip` 등이 있으면 unsafe_cmd로 D-unrun). 제한 시간 150초.
- D-good = agent에서 실패. D-weak = agent·gold 모두 통과. D-wrong = agent 통과·gold 실패. D-none = 산출물 없음. D-unrun = 필요한 상태(agent·gold)를 실행하지 못함(이유 기록: timeout·no_tests_collected·unsafe_cmd·empty_agent_patch·patch_apply_failed·setup 오류).
- D-good 중 gold에서도 실패한 경우는 `gold_also_fails` 플래그로 따로 센다(라벨은 카드 정의대로 D-good).
- 주 라벨 = **마지막 산출물**(실행된 산출물 중 마지막 실행 호출이 가장 늦은 것, 실행된 것이 없으면 마지막 생성). 산출물이 여러 개면 최대 8개(마지막 8개, 주 라벨 산출물 포함)를 모두 돌려 "산출물 전체 단위 D 분포"를 따로 낸다.
- empty 상태의 결과는 기록만 하고 라벨에 쓰지 않았다.

**정답 동작 겹침.** 정답 test_patch에서 새·바뀐 `test*` 함수에 속한 **추가 줄**을 모아(hunk 헤더·`def` 줄로 함수를 추적) 정규식으로 (i) 식별자 = 호출되는 이름·속성 이름·키워드 인자 이름·import 이름(키워드·내장·`self`·`test_*` 정의 이름 제외), (ii) 문자열 리터럴(길이 ≥2), (iii) 숫자 리터럴(0·1 제외)을 뽑는다. 모델 산출물 코드에서 같은 추출을 한다. 식별자 Jaccard, 리터럴 공통 수(문자열+숫자)를 낸다. "마지막" = 마지막 산출물 한 개, "합집합" = 코드가 있는 모든 산출물을 이어붙인 것. pytest_cmd만 있는 실행은 코드가 없어 겹침이 비어 있고 중앙값에서 빠진다.

**이슈 구체성.** `problem_statement`에 정규식: code_block = 펜스(```) 또는 `>>> `줄 또는 들여쓴 코드 2줄 이상, expect_phrase = expected·expect·should·instead of·rather than·supposed to·ought to·would expect·want(ed) to, output_example = `>>> `·`Output:`·`output … :`·prints·returns+값·Traceback·got·`=>`, specific_any = 셋 중 하나라도.

**집계 단위.** 라벨별 비율은 실행 수 기준. `D-wrong / (n − D-unrun)` = 카드의 reviewer 규칙 분모(D-unrun 제외 R). `D-none`은 분모에 남는다.

## 2. 결과
### 출처별 run 수 (R=정답 소스 파일을 건드렸는데 미해결, S=해결, U=미해결·정답 소스 파일 안 건드림)

| 출처(디렉터리/번들) | group | n | R | S | U | R 중 산출물 없음 | S 중 산출물 없음 |
|---|---|---|---|---|---|---|---|
| abv2/v10_temp10 | abv2 | 34 | 12 | 12 | 10 | 2 | 0 |
| abv2/v9_budgetfit | abv2 | 34 | 10 | 13 | 11 | 0 | 0 |
| compare_budget/v10_temp10 | cmp_v10 | 8 | 4 | 3 | 1 | 0 | 0 |
| compare_editpath/v10_temp10 | cmp_v10 | 8 | 1 | 6 | 1 | 0 | 0 |
| compare_v20/v10_temp10 | cmp_v10 | 11 | 6 | 4 | 1 | 2 | 0 |
| compare_v22/v10_temp10 | cmp_v10 | 11 | 0 | 7 | 4 | 0 | 0 |
| compare_v23/v10_temp10 | cmp_v10 | 11 | 5 | 4 | 2 | 1 | 0 |
| compare_v24/v10_temp10 | cmp_v10 | 11 | 5 | 4 | 2 | 1 | 0 |
| compare_v28/v10_temp10 | cmp_v10 | 11 | 5 | 4 | 2 | 0 | 0 |
| compare_budget/v25_think2048 | cmp_variant | 8 | 2 | 4 | 2 | 0 | 0 |
| compare_budget/v26_tools34 | cmp_variant | 8 | 2 | 5 | 1 | 0 | 0 |
| compare_editpath/v14_editfallback | cmp_variant | 7 | 1 | 5 | 1 | 0 | 0 |
| compare_editpath/v18_cmdedit | cmp_variant | 6 | 1 | 5 | 0 | 1 | 0 |
| compare_v20/v20_complete6 | cmp_variant | 11 | 6 | 4 | 1 | 2 | 0 |
| compare_v22/v22_ctx | cmp_variant | 11 | 2 | 6 | 3 | 1 | 0 |
| compare_v23/v23_sibling | cmp_variant | 11 | 5 | 4 | 2 | 0 | 0 |
| compare_v24/v24_2bfit | cmp_variant | 11 | 6 | 4 | 1 | 2 | 0 |
| compare_v28/v28_reviewtool | cmp_variant | 11 | 5 | 4 | 2 | 1 | 0 |

### 집계: abv2 (n_runs=68, classes={'U': 21, 'S': 25, 'R': 22})

| 지표 | R | S |
|---|---|---|
| n | 22 | 25 |
| T0 | 7 (0.318) | 11 (0.440) |
| T1 | 10 (0.455) | 10 (0.400) |
| T2 | 5 (0.227) | 4 (0.160) |
| (민감도) T0_any(관련성 무시, 산출물이 하나라도) | 2 | 0 |
| (민감도) T1_any(관련성 무시, 산출물이 하나라도) | 15 | 19 |
| (민감도) T2_any(관련성 무시, 산출물이 하나라도) | 5 | 6 |
| D-good | 3 | 0 |
| D-weak | 10 | 24 |
| D-wrong | 7 | 1 |
| D-none | 2 | 0 |
| D-unrun | 0 | 0 |
| (T0+T1)/n | 0.773 | 0.840 |
| D-wrong / (n−D-unrun) | 0.318 (분모 22) | 0.040 (분모 25) |
| D-unrun / n | 0.000 | 0.000 |
| D-unrun 이유 | {} | {} |
| 정답 겹침 식별자 Jaccard 중앙값(마지막 산출물) | 0.154 | 0.222 |
| 정답 겹침 리터럴 공통 수 중앙값(마지막) | 0 | 0 |
| 정답 겹침 식별자 Jaccard 중앙값(전체 합집합) | 0.138 | 0.269 |
| 정답 겹침 리터럴 공통 수 중앙값(전체 합집합) | 0.000 | 0.000 |
| 이슈 code_block 비율 | 0.091 | 0.080 |
| 이슈 expect_phrase 비율 | 0.091 | 0.240 |
| 이슈 output_example 비율 | 0.000 | 0.080 |
| 이슈 specific_any 비율 | 0.182 | 0.400 |

라벨별 해결률 (그룹 내 전 run, R+S+U) / (R+S만):

| T | n(전체) | 해결 | 해결률 | n(R+S) | 해결(S) | 해결률(R+S) |
|---|---|---|---|---|---|---|
| T0 | 34 | 11 | 0.324 | 18 | 11 | 0.611 |
| T1 | 24 | 10 | 0.417 | 20 | 10 | 0.500 |
| T2 | 10 | 4 | 0.400 | 9 | 4 | 0.444 |

T 라벨별 겹침·이슈 구체성 (R+S 합산):

| T | n | id Jaccard 중앙값(마지막) | 리터럴 공통 중앙값 | 이슈 code_block | expect_phrase | output_example | specific_any |
|---|---|---|---|---|---|---|---|
| T0 | 18 | 0.154 | 0 | 0.111 | 0.056 | 0.111 | 0.278 |
| T1 | 20 | 0.222 | 0 | 0.100 | 0.350 | 0.000 | 0.450 |
| T2 | 9 | 0.182 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

### 집계: cmp_v10 (n_runs=71, classes={'S': 32, 'R': 26, 'U': 13})

| 지표 | R | S |
|---|---|---|
| n | 26 | 32 |
| T0 | 13 (0.500) | 13 (0.406) |
| T1 | 11 (0.423) | 14 (0.438) |
| T2 | 2 (0.077) | 5 (0.156) |
| (민감도) T0_any(관련성 무시, 산출물이 하나라도) | 4 | 0 |
| (민감도) T1_any(관련성 무시, 산출물이 하나라도) | 20 | 23 |
| (민감도) T2_any(관련성 무시, 산출물이 하나라도) | 2 | 9 |
| D-good | 2 | 0 |
| D-weak | 11 | 30 |
| D-wrong | 8 | 1 |
| D-none | 4 | 0 |
| D-unrun | 1 | 1 |
| (T0+T1)/n | 0.923 | 0.844 |
| D-wrong / (n−D-unrun) | 0.320 (분모 25) | 0.032 (분모 31) |
| D-unrun / n | 0.038 | 0.031 |
| D-unrun 이유 | {'agent: timeout': 1} | {'agent: timeout': 1} |
| 정답 겹침 식별자 Jaccard 중앙값(마지막 산출물) | 0.125 | 0.133 |
| 정답 겹침 리터럴 공통 수 중앙값(마지막) | 0.000 | 0.000 |
| 정답 겹침 식별자 Jaccard 중앙값(전체 합집합) | 0.118 | 0.217 |
| 정답 겹침 리터럴 공통 수 중앙값(전체 합집합) | 0.000 | 0 |
| 이슈 code_block 비율 | 0.154 | 0.094 |
| 이슈 expect_phrase 비율 | 0.000 | 0.375 |
| 이슈 output_example 비율 | 0.000 | 0.094 |
| 이슈 specific_any 비율 | 0.154 | 0.375 |

라벨별 해결률 (그룹 내 전 run, R+S+U) / (R+S만):

| T | n(전체) | 해결 | 해결률 | n(R+S) | 해결(S) | 해결률(R+S) |
|---|---|---|---|---|---|---|
| T0 | 35 | 13 | 0.371 | 26 | 13 | 0.500 |
| T1 | 27 | 14 | 0.519 | 25 | 14 | 0.560 |
| T2 | 9 | 5 | 0.556 | 7 | 5 | 0.714 |

T 라벨별 겹침·이슈 구체성 (R+S 합산):

| T | n | id Jaccard 중앙값(마지막) | 리터럴 공통 중앙값 | 이슈 code_block | expect_phrase | output_example | specific_any |
|---|---|---|---|---|---|---|---|
| T0 | 26 | 0.026 | 0.000 | 0.115 | 0.154 | 0.115 | 0.154 |
| T1 | 25 | 0.236 | 0.000 | 0.160 | 0.280 | 0.000 | 0.440 |
| T2 | 7 | 0.000 | 0.000 | 0.000 | 0.143 | 0.000 | 0.143 |

### 집계: headline(abv2+cmp_v10) (n_runs=139, classes={'U': 34, 'S': 57, 'R': 48})

| 지표 | R | S |
|---|---|---|
| n | 48 | 57 |
| T0 | 20 (0.417) | 24 (0.421) |
| T1 | 21 (0.438) | 24 (0.421) |
| T2 | 7 (0.146) | 9 (0.158) |
| (민감도) T0_any(관련성 무시, 산출물이 하나라도) | 6 | 0 |
| (민감도) T1_any(관련성 무시, 산출물이 하나라도) | 35 | 42 |
| (민감도) T2_any(관련성 무시, 산출물이 하나라도) | 7 | 15 |
| D-good | 5 | 0 |
| D-weak | 21 | 54 |
| D-wrong | 15 | 2 |
| D-none | 6 | 0 |
| D-unrun | 1 | 1 |
| (T0+T1)/n | 0.854 | 0.842 |
| D-wrong / (n−D-unrun) | 0.319 (분모 47) | 0.036 (분모 56) |
| D-unrun / n | 0.021 | 0.018 |
| D-unrun 이유 | {'agent: timeout': 1} | {'agent: timeout': 1} |
| 정답 겹침 식별자 Jaccard 중앙값(마지막 산출물) | 0.125 | 0.182 |
| 정답 겹침 리터럴 공통 수 중앙값(마지막) | 0 | 0 |
| 정답 겹침 식별자 Jaccard 중앙값(전체 합집합) | 0.118 | 0.227 |
| 정답 겹침 리터럴 공통 수 중앙값(전체 합집합) | 0.000 | 0 |
| 이슈 code_block 비율 | 0.125 | 0.088 |
| 이슈 expect_phrase 비율 | 0.042 | 0.316 |
| 이슈 output_example 비율 | 0.000 | 0.088 |
| 이슈 specific_any 비율 | 0.167 | 0.386 |

라벨별 해결률 (그룹 내 전 run, R+S+U) / (R+S만):

| T | n(전체) | 해결 | 해결률 | n(R+S) | 해결(S) | 해결률(R+S) |
|---|---|---|---|---|---|---|
| T0 | 69 | 24 | 0.348 | 44 | 24 | 0.545 |
| T1 | 51 | 24 | 0.471 | 45 | 24 | 0.533 |
| T2 | 19 | 9 | 0.474 | 16 | 9 | 0.562 |

T 라벨별 겹침·이슈 구체성 (R+S 합산):

| T | n | id Jaccard 중앙값(마지막) | 리터럴 공통 중앙값 | 이슈 code_block | expect_phrase | output_example | specific_any |
|---|---|---|---|---|---|---|---|
| T0 | 44 | 0.133 | 0 | 0.114 | 0.114 | 0.114 | 0.204 |
| T1 | 45 | 0.222 | 0 | 0.133 | 0.311 | 0.000 | 0.444 |
| T2 | 16 | 0.050 | 0.000 | 0.000 | 0.062 | 0.000 | 0.062 |

### 집계: cmp_variant (n_runs=84, classes={'U': 13, 'S': 41, 'R': 30})

| 지표 | R | S |
|---|---|---|
| n | 30 | 41 |
| T0 | 16 (0.533) | 14 (0.341) |
| T1 | 10 (0.333) | 24 (0.585) |
| T2 | 4 (0.133) | 3 (0.073) |
| (민감도) T0_any(관련성 무시, 산출물이 하나라도) | 7 | 0 |
| (민감도) T1_any(관련성 무시, 산출물이 하나라도) | 18 | 33 |
| (민감도) T2_any(관련성 무시, 산출물이 하나라도) | 5 | 8 |
| D-good | 3 | 2 |
| D-weak | 17 | 39 |
| D-wrong | 2 | 0 |
| D-none | 7 | 0 |
| D-unrun | 1 | 0 |
| (T0+T1)/n | 0.867 | 0.927 |
| D-wrong / (n−D-unrun) | 0.069 (분모 29) | 0.000 (분모 41) |
| D-unrun / n | 0.033 | 0.000 |
| D-unrun 이유 | {'agent: timeout': 1} | {} |
| 정답 겹침 식별자 Jaccard 중앙값(마지막 산출물) | 0.125 | 0.130 |
| 정답 겹침 리터럴 공통 수 중앙값(마지막) | 0 | 0.000 |
| 정답 겹침 식별자 Jaccard 중앙값(전체 합집합) | 0.106 | 0.231 |
| 정답 겹침 리터럴 공통 수 중앙값(전체 합집합) | 0.000 | 0 |
| 이슈 code_block 비율 | 0.167 | 0.073 |
| 이슈 expect_phrase 비율 | 0.033 | 0.366 |
| 이슈 output_example 비율 | 0.033 | 0.073 |
| 이슈 specific_any 비율 | 0.167 | 0.366 |

라벨별 해결률 (그룹 내 전 run, R+S+U) / (R+S만):

| T | n(전체) | 해결 | 해결률 | n(R+S) | 해결(S) | 해결률(R+S) |
|---|---|---|---|---|---|---|
| T0 | 39 | 14 | 0.359 | 30 | 14 | 0.467 |
| T1 | 36 | 24 | 0.667 | 34 | 24 | 0.706 |
| T2 | 9 | 3 | 0.333 | 7 | 3 | 0.429 |

T 라벨별 겹침·이슈 구체성 (R+S 합산):

| T | n | id Jaccard 중앙값(마지막) | 리터럴 공통 중앙값 | 이슈 code_block | expect_phrase | output_example | specific_any |
|---|---|---|---|---|---|---|---|
| T0 | 30 | 0.000 | 0 | 0.133 | 0.100 | 0.100 | 0.133 |
| T1 | 34 | 0.200 | 0 | 0.088 | 0.324 | 0.000 | 0.412 |
| T2 | 7 | 0.250 | 0 | 0.143 | 0.286 | 0.143 | 0.286 |

### 출처별 R·S의 T/D 분포

| 출처 | cls | n | T0 | T1 | T2 | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|---|---|---|---|
| abv2/v10_temp10 | R | 12 | 5 | 6 | 1 | 2 | 5 | 3 | 2 | 0 |
| abv2/v10_temp10 | S | 12 | 6 | 5 | 1 | 0 | 11 | 1 | 0 | 0 |
| abv2/v9_budgetfit | R | 10 | 2 | 4 | 4 | 1 | 5 | 4 | 0 | 0 |
| abv2/v9_budgetfit | S | 13 | 5 | 5 | 3 | 0 | 13 | 0 | 0 | 0 |
| compare_budget/v10_temp10 | R | 4 | 1 | 2 | 1 | 0 | 2 | 2 | 0 | 0 |
| compare_budget/v10_temp10 | S | 3 | 1 | 1 | 1 | 0 | 3 | 0 | 0 | 0 |
| compare_editpath/v10_temp10 | R | 1 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| compare_editpath/v10_temp10 | S | 6 | 2 | 4 | 0 | 0 | 6 | 0 | 0 | 0 |
| compare_v20/v10_temp10 | R | 6 | 4 | 2 | 0 | 0 | 3 | 1 | 2 | 0 |
| compare_v20/v10_temp10 | S | 4 | 1 | 3 | 0 | 0 | 4 | 0 | 0 | 0 |
| compare_v22/v10_temp10 | S | 7 | 1 | 3 | 3 | 0 | 5 | 1 | 0 | 1 |
| compare_v23/v10_temp10 | R | 5 | 3 | 2 | 0 | 1 | 2 | 1 | 1 | 0 |
| compare_v23/v10_temp10 | S | 4 | 3 | 0 | 1 | 0 | 4 | 0 | 0 | 0 |
| compare_v24/v10_temp10 | R | 5 | 3 | 2 | 0 | 1 | 0 | 2 | 1 | 1 |
| compare_v24/v10_temp10 | S | 4 | 2 | 2 | 0 | 0 | 4 | 0 | 0 | 0 |
| compare_v28/v10_temp10 | R | 5 | 1 | 3 | 1 | 0 | 3 | 2 | 0 | 0 |
| compare_v28/v10_temp10 | S | 4 | 3 | 1 | 0 | 0 | 4 | 0 | 0 | 0 |
| compare_budget/v25_think2048 | R | 2 | 1 | 0 | 1 | 0 | 1 | 1 | 0 | 0 |
| compare_budget/v25_think2048 | S | 4 | 1 | 2 | 1 | 0 | 4 | 0 | 0 | 0 |
| compare_budget/v26_tools34 | R | 2 | 1 | 1 | 0 | 0 | 2 | 0 | 0 | 0 |
| compare_budget/v26_tools34 | S | 5 | 0 | 3 | 2 | 0 | 5 | 0 | 0 | 0 |
| compare_editpath/v14_editfallback | R | 1 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| compare_editpath/v14_editfallback | S | 5 | 1 | 4 | 0 | 0 | 5 | 0 | 0 | 0 |
| compare_editpath/v18_cmdedit | R | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| compare_editpath/v18_cmdedit | S | 5 | 1 | 4 | 0 | 0 | 5 | 0 | 0 | 0 |
| compare_v20/v20_complete6 | R | 6 | 3 | 2 | 1 | 0 | 2 | 1 | 2 | 1 |
| compare_v20/v20_complete6 | S | 4 | 1 | 3 | 0 | 0 | 4 | 0 | 0 | 0 |
| compare_v22/v22_ctx | R | 2 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 |
| compare_v22/v22_ctx | S | 6 | 2 | 4 | 0 | 1 | 5 | 0 | 0 | 0 |
| compare_v23/v23_sibling | R | 5 | 3 | 2 | 0 | 1 | 4 | 0 | 0 | 0 |
| compare_v23/v23_sibling | S | 4 | 3 | 1 | 0 | 1 | 3 | 0 | 0 | 0 |
| compare_v24/v24_2bfit | R | 6 | 3 | 2 | 1 | 2 | 2 | 0 | 2 | 0 |
| compare_v24/v24_2bfit | S | 4 | 3 | 1 | 0 | 0 | 4 | 0 | 0 | 0 |
| compare_v28/v28_reviewtool | R | 5 | 3 | 2 | 0 | 0 | 4 | 0 | 1 | 0 |
| compare_v28/v28_reviewtool | S | 4 | 2 | 2 | 0 | 0 | 4 | 0 | 0 | 0 |

### 교차표 headline(abv2+cmp_v10) R: T × D(마지막 산출물), 마지막 산출물 종류 × D

| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|
| T0 | 20 | 4 | 8 | 1 | 6 | 1 |
| T1 | 21 | 1 | 9 | 11 | 0 | 0 |
| T2 | 7 | 0 | 4 | 3 | 0 | 0 |
| 마지막 산출물=file | 35 | 4 | 16 | 14 | 0 | 1 |
| 마지막 산출물=inline | 2 | 0 | 1 | 1 | 0 | 0 |
| 마지막 산출물=pytest_cmd | 5 | 1 | 4 | 0 | 0 | 0 |

### 교차표 headline(abv2+cmp_v10) S: T × D(마지막 산출물), 마지막 산출물 종류 × D

| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|
| T0 | 24 | 0 | 22 | 1 | 0 | 1 |
| T1 | 24 | 0 | 24 | 0 | 0 | 0 |
| T2 | 9 | 0 | 8 | 1 | 0 | 0 |
| 마지막 산출물=file | 40 | 0 | 37 | 2 | 0 | 1 |
| 마지막 산출물=inline | 7 | 0 | 7 | 0 | 0 | 0 |
| 마지막 산출물=pytest_cmd | 10 | 0 | 10 | 0 | 0 | 0 |

### 교차표 abv2 R: T × D(마지막 산출물), 마지막 산출물 종류 × D

| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|
| T0 | 7 | 2 | 3 | 0 | 2 | 0 |
| T1 | 10 | 1 | 5 | 4 | 0 | 0 |
| T2 | 5 | 0 | 2 | 3 | 0 | 0 |
| 마지막 산출물=file | 13 | 2 | 5 | 6 | 0 | 0 |
| 마지막 산출물=inline | 2 | 0 | 1 | 1 | 0 | 0 |
| 마지막 산출물=pytest_cmd | 5 | 1 | 4 | 0 | 0 | 0 |

### 교차표 abv2 S: T × D(마지막 산출물), 마지막 산출물 종류 × D

| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|
| T0 | 11 | 0 | 10 | 1 | 0 | 0 |
| T1 | 10 | 0 | 10 | 0 | 0 | 0 |
| T2 | 4 | 0 | 4 | 0 | 0 | 0 |
| 마지막 산출물=file | 19 | 0 | 18 | 1 | 0 | 0 |
| 마지막 산출물=inline | 2 | 0 | 2 | 0 | 0 | 0 |
| 마지막 산출물=pytest_cmd | 4 | 0 | 4 | 0 | 0 | 0 |

### 교차표 cmp_v10 R: T × D(마지막 산출물), 마지막 산출물 종류 × D

| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|
| T0 | 13 | 2 | 5 | 1 | 4 | 1 |
| T1 | 11 | 0 | 4 | 7 | 0 | 0 |
| T2 | 2 | 0 | 2 | 0 | 0 | 0 |
| 마지막 산출물=file | 22 | 2 | 11 | 8 | 0 | 1 |
| 마지막 산출물=inline | 0 | 0 | 0 | 0 | 0 | 0 |
| 마지막 산출물=pytest_cmd | 0 | 0 | 0 | 0 | 0 | 0 |

### 교차표 cmp_v10 S: T × D(마지막 산출물), 마지막 산출물 종류 × D

| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |
|---|---|---|---|---|---|---|
| T0 | 13 | 0 | 12 | 0 | 0 | 1 |
| T1 | 14 | 0 | 14 | 0 | 0 | 0 |
| T2 | 5 | 0 | 4 | 1 | 0 | 0 |
| 마지막 산출물=file | 21 | 0 | 19 | 1 | 0 | 1 |
| 마지막 산출물=inline | 5 | 0 | 5 | 0 | 0 | 0 |
| 마지막 산출물=pytest_cmd | 6 | 0 | 6 | 0 | 0 | 0 |

### 산출물 전체 단위 D 분포 (산출물마다 라벨, 마지막 산출물 한정 아님)

{'R:D-good': 12, 'R:D-unrun': 4, 'R:D-weak': 86, 'R:D-wrong': 19, 'S:D-good': 7, 'S:D-unrun': 1, 'S:D-weak': 207, 'S:D-wrong': 3}

D-good 중 정답 패치에서도 실패한 것(gold_also_fails): 9


### R 실행 목록 (headline 그룹: abv2 + cmp_v10)

| 출처 | 과제 | T | T_any | 산출물 | 첫 소스 편집 호출 | D(마지막) | D 이유 | D-good이면 gold도 실패 |
|---|---|---|---|---|---|---|---|---|
| abv2/v9_budgetfit | fastapi_14986 | T0 | T1 | pytest_cmd | 16 | D-weak |  |  |
| abv2/v9_budgetfit | fastapi_14258 | T2 | T2 | file* | 25 | D-wrong |  |  |
| abv2/v9_budgetfit | rich_3052 | T1 | T1 | inline* | 8 | D-wrong |  |  |
| abv2/v9_budgetfit | rich_3180 | T2 | T2 | file*,inline*,inline*,inline*,inline*,inline*,inline,inline | 11 | D-weak |  |  |
| abv2/v9_budgetfit | rich_3535 | T1 | T1 | file,pytest_cmd* | 7 | D-weak |  |  |
| abv2/v9_budgetfit | rich_3675 | T2 | T2 | file* | 11 | D-wrong |  |  |
| abv2/v9_budgetfit | rich_3930 | T1 | T1 | file* | 9 | D-wrong |  |  |
| abv2/v9_budgetfit | rich_3938 | T1 | T1 | file*,file*,file* | 25 | D-weak |  |  |
| abv2/v9_budgetfit | rich_4006 | T2 | T2 | file*,pytest_cmd* | 9 | D-weak |  |  |
| abv2/v9_budgetfit | rich_3772 | T0 | T1 | file | 16 | D-good |  | True |
| abv2/v10_temp10 | fastapi_14986 | T0 | T0 | - | 17 | D-none |  |  |
| abv2/v10_temp10 | fastapi_14258 | T2 | T2 | file* | 11 | D-wrong |  |  |
| abv2/v10_temp10 | fastapi_15661 | T0 | T0 | - | 17 | D-none |  |  |
| abv2/v10_temp10 | rich_3052 | T1 | T1 | file* | 4 | D-weak |  |  |
| abv2/v10_temp10 | rich_3535 | T0 | T1 | file,file,file,file | 16 | D-weak |  |  |
| abv2/v10_temp10 | rich_3675 | T1 | T1 | file* | 11 | D-wrong |  |  |
| abv2/v10_temp10 | rich_3930 | T1 | T1 | inline,file* | 10 | D-wrong |  |  |
| abv2/v10_temp10 | rich_3934 | T0 | T1 | file,file,file,file | 20 | D-weak |  |  |
| abv2/v10_temp10 | rich_3942 | T1 | T1 | pytest_cmd* | 28 | D-good |  | True |
| abv2/v10_temp10 | rich_4006 | T1 | T1 | file* | 5 | D-weak |  |  |
| abv2/v10_temp10 | rich_4077 | T1 | T1 | inline*,pytest_cmd* | 33 | D-weak |  |  |
| abv2/v10_temp10 | rich_3772 | T0 | T1 | file | 6 | D-good |  | True |
| compare_budget/v10_temp10 | rich_3521 | T1 | T1 | file*,file* | 15 | D-weak |  |  |
| compare_budget/v10_temp10 | rich_3471 | T1 | T1 | file* | 19 | D-wrong |  |  |
| compare_budget/v10_temp10 | rich_3480 | T2 | T2 | file*,file* | 19 | D-weak |  |  |
| compare_budget/v10_temp10 | rich_3934 | T0 | T1 | file,file,file | 15 | D-wrong |  |  |
| compare_editpath/v10_temp10 | rich_3934 | T0 | T1 | file,file,file | 14 | D-weak |  |  |
| compare_v20/v10_temp10 | fastapi_14986 | T0 | T0 | - | 21 | D-none |  |  |
| compare_v20/v10_temp10 | fastapi_15661 | T0 | T1 | file | 19 | D-weak |  |  |
| compare_v20/v10_temp10 | rich_3052 | T1 | T1 | file* | 3 | D-wrong |  |  |
| compare_v20/v10_temp10 | rich_3535 | T0 | T1 | file | 13 | D-weak |  |  |
| compare_v20/v10_temp10 | rich_3675 | T1 | T1 | file*,file* | 13 | D-weak |  |  |
| compare_v20/v10_temp10 | rich_3942 | T0 | T0 | - | 24 | D-none |  |  |
| compare_v23/v10_temp10 | fastapi_14986 | T0 | T0 | - | 20 | D-none |  |  |
| compare_v23/v10_temp10 | rich_3052 | T1 | T1 | file* | 5 | D-wrong |  |  |
| compare_v23/v10_temp10 | rich_3468 | T0 | T1 | file | 23 | D-weak |  |  |
| compare_v23/v10_temp10 | rich_3675 | T1 | T1 | file* | 9 | D-weak |  |  |
| compare_v23/v10_temp10 | rich_3772 | T0 | T1 | file | 6 | D-good |  | True |
| compare_v24/v10_temp10 | fastapi_14986 | T0 | T0 | - | 9 | D-none |  |  |
| compare_v24/v10_temp10 | rich_3052 | T1 | T1 | file*,file* | 3 | D-wrong |  |  |
| compare_v24/v10_temp10 | rich_3468 | T0 | T1 | file | 18 | D-unrun | agent: timeout |  |
| compare_v24/v10_temp10 | rich_3675 | T1 | T1 | file* | 8 | D-wrong |  |  |
| compare_v24/v10_temp10 | rich_3772 | T0 | T1 | file | 5 | D-good |  | True |
| compare_v28/v10_temp10 | fastapi_14986 | T1 | T1 | file* | 14 | D-wrong |  |  |
| compare_v28/v10_temp10 | rich_3052 | T1 | T1 | file* | 3 | D-weak |  |  |
| compare_v28/v10_temp10 | rich_3468 | T2 | T2 | file* | 19 | D-weak |  |  |
| compare_v28/v10_temp10 | rich_3675 | T1 | T1 | file* | 13 | D-wrong |  |  |
| compare_v28/v10_temp10 | rich_3772 | T0 | T1 | file | 7 | D-weak |  |  |

## 3. 측정 주의 (사실)

- headline 105 실행(R 48 + S 57)에서 산출물 186개: 파일 130(R 54, S 76)·인라인 39(R 10, S 29)·pytest_cmd 17(R 5, S 12). 첫 소스 편집 **전에** 만든 산출물 R 32·S 74, **후**에 만든 산출물 R 37·S 43. 첫 소스 편집 전에 실행된 산출물 R 29·S 72, 그중 그때 실패한 산출물 R 7·S 17.
- 산출물이 하나도 없는 R·S 실행: headline 6(모두 R), cmp_variant 7. 정의상 D-none, T0.
- G(바뀐 API 이름)가 빈 과제 3개(rich_3105·rich_3278·rich_3718): 이 과제의 실행은 headline 10, cmp_variant 6이고 relevant가 항상 false라 T0가 된다. 민감도 행 `T_any`가 이 영향을 뺀 값이다.
- 소스를 직접 고치는 스크립트(`mutator_scripts`)로 판정되어 산출물에서 뺀 것: headline 1 실행, cmp_variant 0. edit_file의 old_string이 산출물 내용에 없어 `edit_miss`가 난 산출물: headline 1.
- D 라벨은 에이전트가 쓴 검증 **스크립트**를 정답 소스 패치에 돌린 결과이고 숨은 테스트 결과가 아니다. pytest_cmd(기존 저장소 테스트 실행)는 정답 test_patch 없이 돌려서 세 상태 모두 통과하는 경우가 많다(마지막 산출물이 pytest_cmd인 headline R 5: D-weak 4, D-good 1).
- 출력에 `Traceback`·`AssertionError` 문자열이 나오면 종료 코드 0이어도 실패로 센다(카드 정의). 일부 재현 스크립트는 예외를 일부러 일으키고 잡아서 출력한다(rich_3772 계열). headline R의 D-good 5개(abv2/v9 rich_3772, abv2/v10 rich_3942·rich_3772, compare_v23 rich_3772, compare_v24 rich_3772)는 **전부 정답 패치에서도 실패**한다(`gold_also_fails`=5/5; empty 상태에서도 실패 4, rich_3942만 empty 통과). 표의 "D-good이면 gold도 실패" 열이 실행별 값이다.
- 같은 과제를 여러 번들·재실행이 푼 경우가 많아 headline의 105 실행은 독립 표본이 아니다. 과제 수: R 48 실행 = 18 과제(abv2 22 실행 = 14 과제, cmp_v10 26 실행 = 12 과제), S 57 실행 = 16 과제(abv2 25 = 15, cmp_v10 32 = 8).
- 관련성(T)은 이름 일치 규칙이다. 스크립트가 바뀐 함수를 간접으로만 호출하면(예: `Console.print`로 내부 함수를 거침) relevant가 false가 된다(예: abv2/v10 rich_3535의 repro 4개는 `split_cells`를 직접 부르지 않아 T0, T_any는 T1).
- 겹침 지표에서 리터럴 공통 수 중앙값이 0인 것은 모델 산출물의 문자열·숫자 리터럴이 정답 test_patch의 새·바뀐 테스트 함수 리터럴과 거의 일치하지 않았다는 뜻이다(R·S 모두 중앙값 0).
- D 라벨의 gold 상태는 정답 **소스** 패치(tasks.jsonl `patch`)만 적용했다. 정답 test_patch의 새 테스트 파일·데이터는 적용하지 않았다.

## 4. 작업 기록 (t_adc8dcf6, 2026-11-04, CPU·로컬 Docker만·GPU 0·push 없음·제출 없음)

- 구현: `analysis/indeprepro.py`. 단위 테스트 `tests/indeprepro/test_indeprepro.py` 9개 통과(산출물 복원 3: write_file+edit_file 마지막 내용·heredoc/`python -c`/`python -`/pytest·echo 리다이렉트/timeout 접두 | 편집 전후 판정 3: 편집 전 실패=T2·편집 후만=T1·실패한 편집은 편집 아님·소스 재작성 스크립트 | D 라벨 규칙 1 | 리터럴·식별자 추출과 test 함수 추출 1 | 감싸는 함수 이름·이슈 구체성 1).
  실행: `/opt/anaconda3/bin/python -m pytest tests/indeprepro -q`.
- 파이프라인: `build`(trace → `results/indeprepro/runs.json`, 223 실행), `probe`(Docker; headline+variant R·S 163 과제 실행, 개별 JSON `results/indeprepro/probes/`), `aggregate`(`summary.json`·`summary_runs.json`·`tables.md`).
- 수정 이력(결과에 영향이 있던 것만):
  1. 바뀐 API 이름을 처음에는 hunk 헤더로 뽑았는데 헤더가 docstring 예제의 `read_users`처럼 엉뚱한 이름을 줘서(fastapi_14258) 기준 소스를 ast로 파싱해 바뀐 줄을 감싸는 함수 이름으로 바꿨다. 감싸는 클래스까지 넣으면 `Console` 같은 이름이 모든 스크립트에 걸려서 가장 안쪽 함수·클래스만 쓴다.
  2. 첫 probe에서 산출물 사이에 `git clean -fd`를 돌려 정답·에이전트 패치가 만든 새 파일이 지워지는 버그가 있었다(rich_3930 v10에서 `rich._unicode_data` ModuleNotFoundError로 발견). 쓴 파일만 지우도록 고치고, 산출물을 2개 이상 돌린 80 실행을 다시 돌렸다(`probes/*.old_gitclean`은 버린 첫 결과). 첫 산출물만 돌린 83 실행은 영향이 없어 재사용했다. 재실행 뒤 headline 라벨 분포는 변하지 않았다(D-wrong 15 그대로; rich_3930 v10의 gold 실패 원인이 ModuleNotFoundError에서 AssertionError로 바뀜).
  3. `details.exit_code`가 있는 오류 관찰의 종료 코드를 읽도록 했고, `timeout 10s python3 f.py`·`echo '…' > f.py`로 만든 스크립트를 인식하도록 했다.
- Docker: `swebench-sandbox:latest`, `swegemma 0.2.7`의 `verify_task`와 같은 설정 함수를 호출. 동시 3. 소요 약 1시간 40분(첫 실행 약 50분 + 재실행 약 40분).
- 오염 금지(§1-5): 이 분석은 학습·few-shot·스킬 리소스를 만들지 않는다. 정답 패치·테스트는 로컬 측정에만 쓰고 git에 넣지 않았다.
