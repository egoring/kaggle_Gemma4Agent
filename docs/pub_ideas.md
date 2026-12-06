# 공개 아이디어 조사 + 우리 실패 유형 재분석 (t_aa4e9714, 2026-10-28)

> 사실 수집과 정리만 한다. 무엇을 시도할지의 추천·순위는 없다("새로운 것 없음"도 가능한 결론). CPU 작업만 했다: GPU·제출·push·Docker·노트북 추론 셀 실행 없음.
> 조사 시점은 2026-10-28 KST(노트북 페이지·토론 목록 기준). 점수는 페이지에 보이는 값을 옮긴 것이고 1과제 ≈ 0.017(공개 LB 58과제, dariushafshar)이므로 ±0.03~0.05는 같은 파일에서도 나온다(아래 §5-N).

## 0. 완료 기준 수치

| 항목 | 값 |
|---|---|
| 받은 노트북 / 시도한 수 | 44 / 44 (요청 14개 + 득표 상위 40개의 합집합 43개 + 토론·노트북에서 인용돼 추가한 1개[dariushafshar/gemma-4-most-run-public-config-averages-10-58]). 요청 14개는 전부 받음. 목록: `analysis/pub_ideas/inventory.csv` |
| 번들(agent.yaml 포함) 추출 성공 | 37 / 44. 방법: ① `kaggle kernels output`으로 작성자가 이미 실행해 둔 `submission.zip` 등을 받아 압축 해제 34개 ② 출력이 없는 노트북은 코드 셀의 `FILES` dict 리터럴만 `ast.literal_eval`로 읽음(셀 실행 없음) 3개(denpugovkin, leoprovorov×2). 실패 7개는 번들을 만들지 않는 분석 노트북 6개 + 번들을 f-string 등으로 만들어 정적 추출이 안 되는 1개(avikdas567 ast-graph). |
| 아이디어 범주 | §3 표(16개 규칙 범주 + 예산·sampling·도구·다중에이전트·LoRA·스킬) |
| 로컬 측정 근거(n, 해결 수)가 있는 아이디어 | 12 (§4: 사고 on/off, temperature, 도구 호출 상한, 서브에이전트, 그래프 도구, budget-aware vs budget-fit 프롬프트, 시간 상한, LoRA SFT, 모델 크기, 더 강한 모델(교사), contract-first, 첫 편집 위치[연관만]). 나머지(편집 폴백·heredoc, 검색 묶기, 문맥 절약 문단, /tmp 규칙 등)는 "LB만" 또는 "근거 없음". |
| 토론에서 고른 주장 | 31 (비 staff 21 + staff 답변 10; §5). 확인 범위: 득표 상위 30개 + 최근 약 2주 글(총 101건 목록)을 훑고, 요청 제한 때문에 본문은 51건을 읽음. |
| abv2 68건 | 문맥 초과(32k) **0** / 도구 상한(28) 도달 **21** / 시간 상한(8분) 도달 **8** / `edit_file` 실패 **129회**(17과제) — 그중 인수 누락 거부 113회(9과제), no-match 11, multiple-match 4, 동일 문자열 1; 상한 소진 뒤 호출 9회는 별도. 빈 패치 **11**. §6 |
| `git status` / 커밋 | 커밋 단계에서 기록(요약 보고 참조) |

## 1. 방법과 한계

- 노트북 수집: `kaggle kernels list --competition gemma-4-developer-agent --sort-by voteCount --page-size 40 --csv`(10/28 시점 40개) + 과제에 적힌 14개 → `kaggle kernels pull -m` → `analysis/pub_ideas/<owner>__<slug>/`. 번들은 `.../output/_x/<zip이름>/`(압축 해제) 또는 `.../output/_x/static_extract/`. 스크립트: `analysis/pub_ideas_pull_outputs.py`, `pub_ideas_extract.py`, `pub_ideas_static_extract.py`, `pub_ideas_inventory.py`, `pub_ideas_categories.py`, `pub_ideas_build_doc.py`(이 문서의 표 생성).
- **"번들"은 작성자가 마지막으로 실행해 둔 출력(또는 코드의 FILES)이다.** 노트북 최신 버전 점수와 출력된 zip이 같은 버전이라는 보장이 없다(한 노트북에 변형 zip이 여러 개인 경우 대표는 `submission.zip`, 표의 `bundle_dir` 열 참조). 점수는 노트북 페이지의 Public/Best Score다.
- 라이선스: 44개 노트북 페이지 모두 "Apache 2.0 open source license"로 표기(`kernel-metadata.json`에는 license 필드 없음). 토론 글 본문의 별도 라이선스는 확인하지 않았다.
- 규칙 범주 개수(§3)는 **프롬프트 문장에 대한 정규식 탐지**다. 전수 수동 검증은 하지 않았고, 이름을 적은 것(shorooghahmadi, honghanhhh, evgendvorkin 등)만 파일 diff로 직접 확인했다. 탐지 안 됨 ≠ 없음.
- 토론은 로그인 없이 페이지에서 읽었다. Kaggle이 요청 제한("Too many requests")을 걸어 일부(약 50건)만 본문을 읽었고, 읽지 않은 글은 제목·추천 수만 확인했다.

## 2. 노트북 비교표 (44개)

- `현재/최고(버전수)`: 페이지 표기. `-`는 그 버전에 점수가 없음. 요청 표(14개)와 대조해 불일치 없음(shorooghahmadi는 요청 표에서 `-`였으나 페이지에 현재 0.17 / 최고 0.17 V2).
- T = temperature, k = top_k(`-`는 미지정), thinking의 `+`는 include_thoughts: true. eval은 timeout_seconds/max_tool_calls/max_time_minutes/max_turns.
- 우리 v9_budgetfit·v10_temp10·v13_pub022: 단일 `swe_agent`, 도구 9개(그래프 3 포함) 선언, T0.2(v10만 1.0)/top_p0.95/k 미지정, thinking 4096+, 출력 8192, eval 240/28/8/80, 서브에이전트·스킬·어댑터 없음. v9 프롬프트 = verracodeguacas(4,677자), v13 프롬프트 = flexonafft V10(6,323자).

| # | 노트북 | 현재/최고(버전수) | 계열 | T / thinking / 출력 | eval(timeout/도구/분/턴) | 도구 | 서브에이전트·스킬·어댑터 | 프롬프트 글자수 · 우리와 동일 |
|---|---|---|---|---|---|---|---|---|
| 1 | avikdas567/dual-space-spectral-graph-swe-agent-for-gemma-4 | - / - (6) | F6 공식/초기 분석기 구조 | T0.2 k- / 4096+ / 16384 | 300/50/30/500 | 10 (그래프 3)+agent_tool | 서브:code_analyzer · 스킬:repo_navigation · 어댑터:main_lora;tool_lora | 1789 · 유사도 v9 0.1/v13 0.02 |
| 2 | avikdas567/gemma-4-ast-graph-augmented-swe-multi-agent-system | - / - (3) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 3 | boristown/gemma-4-swe-agent-github-issue | - / - (14) | F5 기타 단일/소형 | T- k- / - / - | 300/50/-/20 | 4 | - · - · - | 83 · 유사도 v9 0.01/v13 0.01 |
| 4 | dariushafshar/gemma-4-lb-58-tasks-bronze-is-a-124-team-tie | - / - (3) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 5 | dariushafshar/gemma-4-most-run-public-config-averages-10-58 | - / - (?) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 6 | davis0178/gemma-4-agent-baseline | 0.17 / 0.17 V5 (5) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 300/28/8/80 | 6 | - · - · - | 3993 · 유사도 v9 0.07/v13 0.04 |
| 7 | denpugovkin/can-gemma-4-fix-an-unseen-repo-31b-qlora-study | - / - (8) | F5 기타 단일/소형 | T0.15 k- / 3072 / 8192 | 없음(기본값) | 9 (그래프 3) | - · - · - | 2944 · 유사도 v9 0.03/v13 0.03 |
| 8 | dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence | 0.15 / 0.18 V1 (8) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 9 | dmitriigluzdov/gemma-4-task-soundness-serving-and-evaluation | - / 0.18 V12 (21) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 10 | evgendvorkin/can-gemma-4-become-a-software-engineer | - / 0.18 V16 (29) | F3 budget-aware(v13 계열) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 7759 · 유사도 v9 0.02/v13 0.69 |
| 11 | flexonafft/gemma-4-budget-aware-coding-agent-v2 | 0.22 / 0.22 V10 (10) | F3 budget-aware(v13 계열) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 6323 · v13 |
| 12 | haideptry/gemma-develop-first-try | - / 0.00 V2 (15) | F6 공식/초기 분석기 구조 | T0.2 k40 / 4096 / 8192 | 60/15/5/25 | 7+agent_tool | 서브:code_analyzer · - · 어댑터:main_lora;tool_lora | 6078 · 유사도 v9 0.05/v13 0.04 |
| 13 | hitarthjain0/gemma-4-agent-what-took-lb-0-12-0-24 | - / - (5) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 1006 · 유사도 v9 0.04/v13 0.04 |
| 14 | hitarthjain0/gemma-4-patch-berserker-evaluate-then-submit | - / - (7) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 3240 · 유사도 v9 0.06/v13 0.04 |
| 15 | honghanhhh/gemma-4-baseline-lb-0-24 | 0.13 / 0.18 V3 (8) | F3 budget-aware(v13 계열) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 6985 · 유사도 v9 0.05/v13 0.9 |
| 16 | hsiaosuan/gemma-developer-agent-0-13-submission | 0.10 / 0.10 V2 (2) | F6 공식/초기 분석기 구조 | T0.2 k- / 2048 / 8192 | 60/60/5/100 | - | 서브:coder;explore · 스킬:swe-workflow;verify-before-submit · - | 3413 · 유사도 v9 0.01/v13 0.01 |
| 17 | juna1013/gemma4-agent-submission | 0.17 / 0.17 V4 (4) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 3892 · 유사도 v9 0.07/v13 0.05 |
| 18 | jvnhonglei/gemma-4-superagent-reproduction | 0.20 / 0.20 V1 (1) | F2 SuperAgent(이슈=명세) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4913 · 유사도 v9 0.07/v13 0.77 |
| 19 | leoprovorov/gemma-4-agent-working-baseline | - / 0.06 V1 (14) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 20 | leoprovorov/gemma-4-the-complete-guide-expanded | - / - (35) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 21 | leoprovorov/gemma-4-the-complete-guide-expanded-full | 0.15 / 0.15 V3 (3) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 300/28/8/80 | 6 | - · - · - | 4252 · 유사도 v9 0.06/v13 0.04 |
| 22 | leoprovorov/single-agent-anytime-patch | - / 0.17 V4 (8) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 6145 · 유사도 v9 0.7/v13 0.03 |
| 23 | lucifer19/agentic-counterexample-lab | 0.13 / 0.13 V2 (2) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 24 | lucifer19/black-cat-swe-agent-pack-instinct | - / 0.12 V10 (13) | F6 공식/초기 분석기 구조 | T0.2 k40 / 4096 / 8192 | 300/100/5/250 | 7+agent_tool | 서브:code_analyzer · 스킬:repo-scout · - | 4282 · 유사도 v9 0.05/v13 0.04 |
| 25 | lynnsakurai/gemma-4-budget-fit-agent-w-bounded-rescue | 0.15 / 0.18 V2 (4) | F3 budget-aware(v13 계열) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 5016 · 유사도 v9 0.07/v13 0.75 |
| 26 | manuelgagofernandez/google-the-gemma-4-developer-agent-competition | - / - (4) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 27 | matterhorn3838/gemma-4-superagent | 0.13 / 0.17 V5 (8) | F2 SuperAgent(이슈=명세) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4913 · 유사도 v9 0.07/v13 0.77 |
| 28 | matterhorn3838/gemma-gemini-the-ultimate-duo | - / 0.15 V3 (4) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 29 | mizeroluckygall/pathfinder-gemma-4-agent-eda-baseline | 0.12 / 0.12 V1 (1) | F6 공식/초기 분석기 구조 | T0.2 k40 / 4096 / 8192 | 없음(기본값) | 7+agent_tool | 서브:analyzer.md;code_analyzer · - · - | 3249 · 유사도 v9 0.04/v13 0.04 |
| 30 | nihilisticneuralnet/0-10-gemma-4-developer-agent-submission | 0.08 / 0.10 V2 (8) | F5 기타 단일/소형 | T0.15 k- / 3072 / 8192 | 60/40/4.5/100 | 9 (그래프 3) | - · - · - | 2201 · 유사도 v9 0.02/v13 0.03 |
| 31 | nihilisticneuralnet/gemma-4-developer-agent-direct-code-verifier | - / 0.17 V22 (26) | F5 기타 단일/소형 | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 6585 · 유사도 v9 0.02/v13 0.03 |
| 32 | nursrijan/gemma-4-swe-agent-complete-eda-adk-starter-kit | - / - (2) | F6 공식/초기 분석기 구조 | T0.2 k40 / 4096 / 16384 | 없음(기본값) | 7+agent_tool | 서브:code_analyzer · - · - | 1495 · 유사도 v9 0.07/v13 0.06 |
| 33 | osama133/gemma-4-dev-agent-task-anatomy-survival-kit | - / - (3) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 34 | proamari/anatomy-of-a-fix | - / - (6) | F6 공식/초기 분석기 구조 | T0.2 k40 / 4096 / 8192 | 없음(기본값) | 7+agent_tool | 서브:code_analyzer · - · - | 6172 · 유사도 v9 0.04/v13 0.05 |
| 35 | prvsiyan/gemma-and-the-shape-of-doubt | - / 0.20 V32 (47) | F3 budget-aware(v13 계열) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 6323 · v13 |
| 36 | robinamirbahar/gemma-4-loop-breaker-adk-agent | - / - (20) | F4 contract-first 6도구 | T1.0 k64 / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 3756 · 유사도 v9 0.06/v13 0.04 |
| 37 | romanrozen/gemma-eda-baseline-for-a-start-lb-top-1 | - / 0.12 V1 (2) | F6 공식/초기 분석기 구조 | T0.2 k40 / 4096 / 8192 | 없음(기본값) | 7+agent_tool | 서브:code_analyzer · - · - | 3624 · 유사도 v9 0.05/v13 0.04 |
| 38 | ryanholbrook/gemma-4-developer-agent-small-model-leaderboard | - / - (12) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 39 | ryanholbrook/getting-started-gemma-4-developer-agent | - / - (3) | F6 공식/초기 분석기 구조 | T0.2 k- / 4096+ / 16384 | 60/10/1/50 | 10 (그래프 3)+agent_tool | 서브:code_analyzer · - · - | 4409 · 유사도 v9 0.88/v13 0.04 |
| 40 | samvalladares/gemma-4-agent-budget-fit-single-agent | - / 0.18 V1 (4) | F4 contract-first 6도구 | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 6 | - · - · - | 4149 · 유사도 v9 0.09/v13 0.07 |
| 41 | shorooghahmadi/budget-aware-v10-heredoc-edits | 0.17 / 0.17 V2 (2) | F3 budget-aware(v13 계열) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 6448 · 유사도 v9 0.05/v13 0.9 |
| 42 | verracodeguacas/gemma-4-agent-budget-fit-single-agent | 0.18 / 0.18 V5 (5) | F1 Budget-Fit(v9 동일) | T0.2 k- / 4096+ / 8192 | 240/28/8/80 | 9 (그래프 3) | - · - · - | 4677 · v9 |
| 43 | zbigniewkirchner/gemma-4-agent-do-gold-patches-pass-locally | - / - (14) | 분석/비번들 | 번들 없음 | - | - | - | - |
| 44 | zhukovoleksiy/gemma-4-walkthrough-findings-submission | 0.15 / 0.15 V8 (8) | F5 기타 단일/소형 | T1.0 k64 / 4096+ / 8192 | 240/28/7/80 | 9 (그래프 3) | - · - · - | 2404 · 유사도 v9 0.04/v13 0.05 |

### 2-1. 집계

- 번들 추출 성공 37/44; 계열: F1 Budget-Fit(v9 동일) 7, F2 SuperAgent(이슈=명세) 2, F3 budget-aware(v13 계열) 6, F4 contract-first 6도구 8, F5 기타 단일/소형 5, F6 공식/초기 분석기 구조 9, 분석/비번들 7
- temperature: 0.2=32, 0.15=2, 1.0=2, 없음=1; top_p: 0.95=36, 없음=1; top_k 지정 8
- thinking_budget/include_thoughts: 4096/true=27, 4096/false=6, 3072/false=2, 없음/-=1, 2048/false=1; max_output_tokens: 8192=33, 16384=3, 없음=1
- eval_config(timeout/도구/분/턴) 상위: 240/28/8/80=22; -/-/-/-=5; 300/28/8/80=2; 300/50/30/500=1; 300/50/-/20=1; 60/15/5/25=1
- 선언 도구 수: 0개=1, 4개=1, 6개=10, 7개=6, 9개=17, 10개=2; 그래프 도구 3개 선언 19, 미선언 17
- 서브에이전트 9, 스킬 3, 어댑터 2
- 프롬프트가 v9와 바이트 동일 7, v13과 동일 2; agent.yaml이 v9와 동일 14

- 한 노트북에 변형 zip이 여럿인 경우(예: dmitriigluzdov 3개, matterhorn3838 gemma-gemini 5개, nihilisticneuralnet 5개, lucifer19 black-cat 4개)는 표에 대표 1개만 올렸다. 변형은 eval 시간(4~6분), 도구 호출(20~100), thinking 2048 등만 다른 것이 많다(`analysis/pub_ideas/_raw_bundles.json`에 변형별 sampling·eval 전부).

## 3. 우리 번들과 무엇이 다른가 (범주별)

### 3-1. 프롬프트 규칙 (정규식 탐지; v9/v13 열은 우리 번들에도 같은 정규식을 돌린 결과)

| 범주(정규식 탐지) | 공개 번들 노트북 수 /37 | v9 | v13 | 노트북 |
|---|---|---|---|---|
| edit_deadline | 26 | 1 | 1 | davis0178, dmitriigluzdov, evgendvorkin, flexonafft, hitarthjain0, honghanhhh, juna1013, jvnhonglei, leoprovorov, lucifer19, lynnsakurai, matterhorn3838, nihilisticneuralnet, proamari, prvsiyan, robinamirbahar, samvalladares, shor |
| edit_fail_recovery | 9 | 0 | 1 | denpugovkin, evgendvorkin, flexonafft, honghanhhh, lynnsakurai, nihilisticneuralnet, prvsiyan, samvalladares, shorooghahmadi |
| heredoc_edit | 7 | 0 | 1 | evgendvorkin, flexonafft, honghanhhh, nihilisticneuralnet, prvsiyan, shorooghahmadi, zhukovoleksiy |
| search_batching | 6 | 0 | 1 | evgendvorkin, flexonafft, honghanhhh, nihilisticneuralnet, prvsiyan, shorooghahmadi |
| contract_first | 7 | 0 | 0 | davis0178, hitarthjain0, leoprovorov, robinamirbahar, samvalladares |
| forbid_graph_tools | 16 | 1 | 1 | dmitriigluzdov, evgendvorkin, flexonafft, honghanhhh, juna1013, jvnhonglei, leoprovorov, lucifer19, matterhorn3838, prvsiyan, shorooghahmadi, verracodeguacas |
| context_saving | 31 | 1 | 1 | davis0178, denpugovkin, dmitriigluzdov, evgendvorkin, flexonafft, haideptry, hitarthjain0, honghanhhh, juna1013, jvnhonglei, leoprovorov, lucifer19, lynnsakurai, matterhorn3838, mizeroluckygall, nihilisticneuralnet, proamari, prvs |
| one_check_only | 26 | 1 | 1 | davis0178, dmitriigluzdov, evgendvorkin, flexonafft, hitarthjain0, honghanhhh, juna1013, jvnhonglei, leoprovorov, lucifer19, lynnsakurai, matterhorn3838, nihilisticneuralnet, prvsiyan, robinamirbahar, ryanholbrook, samvalladares,  |
| submit_when_edit_exists | 21 | 1 | 1 | davis0178, dmitriigluzdov, evgendvorkin, flexonafft, hitarthjain0, honghanhhh, jvnhonglei, leoprovorov, lucifer19, lynnsakurai, matterhorn3838, prvsiyan, robinamirbahar, samvalladares, shorooghahmadi, verracodeguacas |
| mentions_tmp | 20 | 0 | 0 | avikdas567, davis0178, denpugovkin, haideptry, hitarthjain0, honghanhhh, juna1013, leoprovorov, lucifer19, mizeroluckygall, nihilisticneuralnet, nursrijan, proamari, robinamirbahar, romanrozen, samvalladares, zhukovoleksiy |
| no_test_edit | 34 | 1 | 1 | avikdas567, davis0178, dmitriigluzdov, evgendvorkin, flexonafft, haideptry, hitarthjain0, honghanhhh, juna1013, jvnhonglei, leoprovorov, lucifer19, lynnsakurai, matterhorn3838, mizeroluckygall, nihilisticneuralnet, nursrijan, proa |
| no_repro_files | 9 | 0 | 1 | avikdas567, evgendvorkin, flexonafft, honghanhhh, jvnhonglei, lynnsakurai, matterhorn3838, prvsiyan, shorooghahmadi |
| think_brief | 2 | 0 | 0 | leoprovorov, nihilisticneuralnet |
| time_budget_aware | 14 | 0 | 0 | davis0178, denpugovkin, haideptry, hitarthjain0, juna1013, leoprovorov, lucifer19, mizeroluckygall, nihilisticneuralnet, proamari, robinamirbahar, romanrozen, samvalladares |
| parallel_impl_hint | 2 | 0 | 0 | honghanhhh, robinamirbahar |

주의: `mentions_tmp`는 "/tmp"를 한 번이라도 언급한 문서 수다. "스크래치는 /tmp에만"을 **명시**한 것은 직접 확인한 honghanhhh("Scratch files go in /tmp only. Any file left under /workspace becomes part of the graded patch."), zhukovoleksiy, leoprovorov single-agent-anytime-patch 3개이고, nihilisticneuralnet은 /tmp 재현 스크립트를 오히려 허용한다. `edit_deadline`은 v9에도 이미 있다("By your 12th tool call you must have edited a source file"). 

범주별로 확인한 사실(파일 diff 기준):

| 범주 | 공개 노트북에서 확인한 내용 | 우리 v9 / v10 / v13 | 근거 |
|---|---|---|---|
| 편집 실패 복구 | v13 계열(flexonafft V10 → prvsiyan·evgendvorkin·honghanhhh)은 "edit_file이 no match/multiple match면 같은 호출 반복 금지, 두 번 실패하면 인라인 Python heredoc으로 치환". **shorooghahmadi(현재 0.17, V2/2)는 v13에서 이 문단만 바꿔 heredoc을 기본 편집 수단으로 올림**: "ONE run_command … python3 - <<'PY' … assert old text occurs exactly once … This avoids tool-call argument errors. edit_file은 한 줄 짧은 치환에만. 인수 누락/형식 오류가 보이면 같은 호출 재전송 금지, heredoc으로 전환". lynnsakurai·nihilisticneuralnet·samvalladares도 "실패하면 다시 읽고 더 짧은 고유 문자열" 문구. | v9·v10: 복구 문구 없음("Copy the old_string exactly" 정도). v13: flexonafft와 같음(heredoc은 2회 실패 후). | shorooghahmadi 본문이 스스로 "unmeasured hypothesis, not a proven gain"이라고 씀 → **LB만(근거 없음)**. 동기 근거는 §5-1 C(토론 747168: vLLM gemma4 tool parser가 `"""` 포함 old_string을 망가뜨려 "mandatory input parameters" 거부 발생, 같은 호출을 최대 27회 반복). 우리 abv2에서는 같은 거부가 113회(§6). |
| 검색 묶기 | v13 계열(flexonafft, honghanhhh, evgendvorkin, shorooghahmadi, prvsiyan, nihilisticneuralnet)은 "독립 검색은 한 run_command에 묶기, git grep -F, 결과 20줄, 읽기는 sed 구간 3개 이하". SuperAgent(jvnhonglei 0.20 V1/1, matterhorn)는 묶기 없이 "이슈의 경로·심볼 직접 사용, 없으면 git grep 1회". contract-first 계열(7개)은 "git grep 1회 + 120줄 이하 읽기". | v9: 없음. v13: 있음(flexonafft와 동일). | 로컬 측정 없음 → LB만. dmitrii 31과제 화면(§4)은 v9 프롬프트와 v13 프롬프트를 비교(9 vs 9). |
| 문맥 절약 | evgendvorkin(최고 0.18 V16/29)은 "CONTEXT SAFETY" 문단 추가(출력 최소화, pytest -x -q --tb=short, 컴팩션 후 필수 정보만 재구성). 다수가 `| head`, 120줄 읽기 상한, 출력 제한. samvalladares: "이전 도구 출력은 컨텍스트에서 떨어지므로 중요한 발견마다 한 줄 메모". | v9/v13에도 일부(출력 제한) 있음(정규식 1). | LB만. 로컬: icfoer 236과제에서 문맥 초과 30.5%(flexonafft V10 노트북 댓글 icfoer, §5-3), 우리 abv2는 0건(§6) — 설정이 달라 비교 불가. |
| 첫 편집 마감 | 26/37이 "N번째 호출까지 편집" 계열 문구(N=8~12 또는 "within 12"; zhukov 10번째, 16번째 이후 탐색 금지). | v9도 "12번째 호출까지 편집". | 토론 749198에 호출 위치별 해결률(연관만, §5-1 E). |
| 이슈 = 명세 / 계약 먼저 | SuperAgent·v13: "hidden tests가 이슈 문장에서 작성되므로 이슈의 이름·메시지·타입이 명세". contract-first 7개(davis0178, hitarthjain0 2, robinamirbahar, samvalladares, leoprovorov 2): 첫 도구 호출 전에 필요한 정확한 심볼·오류 문자열·상태코드 목록을 적게 함. | v9: 없음. v13: "issue_as_spec" 있음. | hitarth patch-berserker: 10과제 1/10 해결(§4-L, 노이즈). LB만. |
| 제출 시점 | 21/37이 "편집이 있으면 제출/한 번만 확인; 빨간 로컬 테스트는 채점기가 아님". anytime-patch: "submit once your edit exists". | v9/v13에 "edit made in time counts even if you never reach submit_patch" 있음. | LB만(anytime-patch 현재 -, 최고 0.17 V4/8). |
| 스크래치·테스트 파일 | honghanhhh(최고 0.18 V3/8, 현재 0.13)는 v13에 "pytest.ini/conftest.py 수정 금지, 스크래치는 /tmp만, `git status --short && git diff` 한 번에" + "sync/async 등 병렬 구현은 모두 수정" 추가. zhukov v4·anytime-patch도 /tmp 규칙. | v9·v13 없음("never create … test files"만). | LB만. 참고(§3-7): wheelhouse 29~31부터 하네스가 테스트·테스트 설정 편집을 패치에서 제거(zhukov 노트북이 인용한 변경 내역). |
| 그래프 도구 금지 | 16/37 프롬프트가 `search_similar_code`/`get_code_neighbors`/`get_code_subgraph` 사용 금지(declare는 하되 쓰지 말라). evgendvorkin은 get_code_neighbors를 최대 1회 허용. | v9·v13: 금지. | 로컬 측정: 토론 746250(그래프 도구 21/129과제만 사용, semantic 검색 21회 모두 빈 결과). |
| 사고 길이 지시 | leoprovorov anytime-patch·nihilisticneuralnet: "탐색·읽기 중 생각은 한두 문장". | 없음 | dmitrii 로컬 8설정 692회 중 사고 on(v4) 호출 1회 약 14초 vs off 3~6초(leoprovorov 인용, §4-K). |

### 3-2. 예산·eval_config

- 우리와 같은 240/28/8/80이 37개 중 22개. 나머지: 300/28/8/80 2개(leoprovorov), 240/28/7/80(zhukov), 60/15/5/25(haideptry), 60/60/5/100(hsiaosuan), 300/100/5/250(black-cat anchor 계열), 60/40/4.5/100(nihilistic 0-10), 60/10/1/50(공식 starter), 300/50/30/500(avikdas dual-space), 300/50/-/20(boristown), eval_config 없음 5개.
- 토론 기준 로컬 근거: 시간 상한 6/10/15/20/60분 = 37/46/54/49/51 해결(129과제, 단일 실행, §5-A), 도구 호출 50→25는 50→36(−14).
- 8분 상한 × 120과제 = 16시간이므로 12시간 안에 끝나려면 평균이 짧아야 한다: dmitrii A100 측정 평균 projection 11.63h(budget-fit)·11.99h(budget-aware)(§5-B). 우리 abv2 평균은 §6.

### 3-3. sampling

- 37개 중 T0.2 = 32개, T1.0 = 2개(robinamirbahar loop-breaker, zhukovoleksiy v4), T0.15 = 2개(nihilisticneuralnet 0-10, denpugovkin), 미지정 1개. top_p 0.95가 전부, top_k는 8개만 지정(haideptry 40 등). thinking_budget 4096 + include_thoughts true가 27개(우리 동일), include_thoughts false 9개(3072/false 2, 2048/false 1 포함; romanrozen 계열·nihilistic 0-10 등 — 토론 747914에 따르면 wheelhouse 29부터 `include_thoughts: false`만으로는 thinking이 꺼지지 않음).
- temperature 로컬 근거: 746250(0.0/0.2/0.4/1.0 = 47/48/51/51 of 129, 단일 실행, 같은 설정 재실행이 55→48로 흔들림), dmitrii 31과제(t0 = 9, t0.4 = 7, 기준 9 — 동일 파일 반복 범위 안). v10_temp10은 이 근거를 인용해 만들었다(우리 CHANGES).

### 3-4. 도구 구성

- 선언 도구 수(37개 번들): 9개 = 17(우리와 같은 구성), 10개 = 2(9개 + agent_tool: 공식 starter, avikdas567 dual-space), 7개 = 6(분석기 구조: 그래프 도구 없이 agent_tool), 6개 = 10, 4개 = 1(boristown), 탐지 불가 1(hsiaosuan: agent.yaml에 도구 목록 없음). 그래프 3도구 선언 19, 미선언 17. 6도구 번들은 `run_command, read_file, edit_file, write_file, get_status, submit_patch`: davis0178, hitarthjain0 ×2, juna1013, lynnsakurai, robinamirbahar, samvalladares, nihilisticneuralnet(direct-code-verifier), leoprovorov(expanded-full, anytime-patch).
- 이유로 든 근거: robinamirbahar 본문 "그래프 도구를 선언하면 하네스가 'Code Intelligence Tools' 광고 문단을 프롬프트에 주입" — 직접 검증하지 않음. dmitrii 31과제: 도구 구성 변형(edit fallback + file shortlist 추가) 8 vs 9, 파일 후보 도구는 8과제에서 로드됐고 8번 모두 잘못된 루트를 먼저 전달해 실패 후 재시도, edit fallback은 한 번도 호출 안 됨.

### 3-5. 다중 에이전트·스킬

- 서브에이전트(`code_analyzer` 등) 9/37: romanrozen, ryanholbrook starter, black-cat, haideptry, mizeroluckygall, nursrijan, proamari, avikdas dual-space, hsiaosuan(coder+explore). 이들의 점수는 페이지 기준 0.06~0.13대(본문 인용: romanrozen 0.12). 단일 에이전트가 우세한 로컬 근거: dmitrii 개발 70과제에서 단일 coder 27 vs 참조(coder+analyzer) 16 (승 14 / 패 3, 부호검정 p=0.013), Rich 44과제는 12 vs 12(5/5); 746250 analyzer 추가 50→51(+1, 노이즈).
- 스킬 3개(hsiaosuan swe-workflow·verify-before-submit, lucifer19 repo-scout, avikdas567 repo_navigation). 토론 750887/750350: 스킬을 넣은 제출이 오류 없이 0.00이 나왔다는 보고(원인 미확인, 이 카드에서 본문은 읽지 않음).

### 3-6. LoRA·어댑터

- 번들에 어댑터를 넣은 것은 2개(haideptry, avikdas567)이며 둘 다 공식 starter의 `main_lora/tool_lora`(zhukov 노트북은 "모든 lora_B가 0이라 no-op"이라고 주장 — 직접 검증하지 않음). 학습한 어댑터가 든 공개 번들은 이번에 받은 44개에 없다. denpugovkin은 Unsloth QLoRA(T4×2, rank 8, 1 epoch) 학습 연구 노트북이고 지표는 다음 토큰 손실뿐이며 "exp004 GPU 결과·리더보드 점수는 주장하지 않는다"고 명시.
- 로컬에서 LoRA SFT가 이득이 없었다는 보고: 토론 751596, 750961, 750713, zhukov 인용(§4-H).

### 3-7. 기타

- 하네스 버전: 토론 744354, 744272(staff 확인: wheelhouse에서 수정), 747914, zhukov 인용 "wheelhouse 29~31: 오류가 패치를 버리지 않음, 알 수 없는 도구 이름은 도구 오류로 반환, 테스트·테스트 설정 편집은 패치에서 제거, scoring pytest에 verification_timeout_seconds". 즉 같은 번들의 점수가 날짜에 따라 달라질 수 있다.
- 로컬 평가기: dmitrii "Task Soundness" 노트북은 129개 중 114개만 로컬에서 유효(gold 통과·빈 패치 실패)하다고 보고(fastapi 62/67, rich 44/48, requests 7/13, httpx 1/1). zbigniewkirchner는 plain 노트북 52/129 vs 하네스 문서의 Docker 재현 127/129.

## 4. 같은 아이디어 묶음과 로컬 측정 근거

n = 과제 수, 해결 수 = 로컬 채점 통과. 출처의 조건을 그대로 적는다. 서로 다른 평가기·GPU·세트이므로 숫자끼리 비교하지 않는다.

| 기호 | 아이디어 | 이 아이디어가 보이는 노트북 | 로컬 측정 근거(조건) |
|---|---|---|---|
| A | 사고(thinking) 켜기 / 요약(include_thoughts) 켜기 | 우리 포함 27/37이 4096+true | 토론 746250: 129과제 단일 실행, 사고 끔 23 vs 켬 48~51; 요약 끔 35 vs 51(E18 vs E12) ; thinking_budget 2048/4096/6144 = 50/48/48. 같은 결론을 hitarthjain0, zhukov, robinamirbahar 노트북이 인용. **반대 방향 근거**: yiyu0716(747696) v19 계열, 129과제 각 1회, 호출 상한 100: 15분에서 사고 끔 44·49 vs 양쪽 에이전트 사고 4096 켬 47(v19th); 8분에서 v20(사고 끔) 37 vs v20t(루트 4096 켬) 37 — 차이 없음(세션 타임아웃은 32→75로 증가). |
| B | temperature | 32개 T0.2, 2개 T1.0 | 746250: 0.0/0.2/0.4/1.0 = 47/48/51/51 (129, 1회). dmitrii: t0 → 9, t0.4 → 7 (31과제, 기준 9). yiyu0716(토론 747696) 31과제 부분집합: v23(Budget-Fit, T0.2) 18/31(129과제 실행의 부분집합) vs v24(T1.0 + top_k 64, 8분) 15/31(별도 31과제 실행, 세션 타임아웃 7) — 조건이 달라 직접 비교 불가. |
| C | 도구 호출 상한 (50→28→25) | 우리·공개 22개가 28 | 746250: 50→25 = 50→36 (−14, 129, 1회). yiyu0716: 100호출·15분 v19 = 44/129, 49/129 vs 28호출·8분 Budget-Fit(v23) = 47/129. |
| D | 서브에이전트(analyzer) | 9개 | 746250: 50 → 51 (+1, 129). dmitrii: 개발 70과제 단일 27 vs 2-에이전트 16 (14승 3패, p=0.013), Rich 44: 12 vs 12. **반대 방향 근거**: yiyu0716 8분·호출 100·사고 끔 129과제 1회: 분석기 있는 v19 44 vs 분석기 제거(루트가 탐색 담당) v20 37(−7); 타임아웃 28→32, 빈 패치 20→34. |
| E | 그래프 도구 | 19/37이 선언, 16/37이 금지 문구 | 746250: E32 50/129 vs 기록 대조 E30 55(재실행 E34는 48). 그래프 도구 사용 21/129과제, semantic 검색 21회 전부 빈 결과, neighbors 10회 중 7회 비어있지 않음, subgraph 0회. dmitrii: 도구 추가 구성 8 vs 9(31과제). |
| F | budget-aware(v13) 프롬프트 vs budget-fit(v9) 프롬프트 | F3 6개, F1 7개 | dmitrii 31과제(pyairtable 7, django-axes 7, polyfactory 13, bandit 4; A100, seed 1, 1회): budget-fit 9, budget-aware 9, 각각 도구 추가 시 8; 승패 2:2 (p=1.0). LB 반복 추첨: dariushafshar(§5-3) budget-fit V5 파일 10회 평균 10.0/58, budget-aware v2 파일 7회 평균 8.7/58. |
| G | 편집 폴백·heredoc | v13 계열 7개 + shorooghahmadi | 로컬 측정 없음("LB만"; shorooghahmadi 본인이 unmeasured hypothesis). dmitrii의 edit fallback 도구는 호출 0회. |
| H | LoRA SFT | denpugovkin(연구), 토론 4건 | 751596(31B, rank16, 98과제 held-out, 기준 v11 38 해결): A1 31(2승 9패), A2 37(5승 6패), A3 31(3승 4패), 어댑터 켜면 호출당 +15~20% 시간. 750961(E4B): 기준 2/4·1/8 vs SFT 1/4·1/8. zhukov 인용(dmitrii 'Measure Before You Tune'): 자기 해결 궤적 LoRA 2/32 vs 기준 4/32. 750713(31B, 697예): LoRA 스케일 오류로 Kaggle 0.0. |
| I | 시간 상한 | 8분 22개, 4~7분 일부 | 746250: 6/10/15/20/60분 = 37/46/54/49/51 (129); 지연(4~7 로컬 분) 평탄 — zhukov 인용 747857: 4/4.5/7 로컬 분에서 차이 검출 안 됨. dmitrii 6분 계획: Rich 7/44 vs 참조 12 (1승 6패). |
| J | 모델 크기 | (제출 가능 모델: 31B, 12B, E4B, E2B) | 750974: 31B 9·11/31 vs 12B 4/31(두 설정) vs E4B 0/31 (A100). Zhukov 댓글(Kaggle 4×L4, 24과제): 31B 15~21/48 vs 12B 8/48. 12B는 8분 상한 제출이 12시간 안에 끝나지 않아 무점수(dmitrii). |
| K | 더 강한 교사 모델 / 증류 | 토론 3건 | 747168(124과제 중 gold 통과·빈 패치 실패인 세트): Gemma 54/124·53/123, DeepSeek V4 Pro 58, Qwen3.6-27B 59; 두 실행 사이 19/123 과제가 뒤집힘; 4회 합집합 73/123. yiyu0716: DeepSeek API 66/129 vs Gemma 44·49(15분). |
| L | contract-first 단일 에이전트 | 7개 | hitarthjain0 patch-berserker 노트북 V5: 10과제 1/10 해결, 8/10 패치 생성, 평균 도구 호출 18.1 vs 구 analyzer+coder 1~3/10, 호출 36~66(노이즈로 구분 불가라고 본문이 명시). LB: davis0178 0.17, juna1013 0.17, hitarthjain0, robinamirbahar. |
| M | 첫 편집 위치 | 26/37 | 749198: 호출 12번째까지 첫 소스 편집 시 해결 31/47(N1), 13~20번째 11/33, 이후 4/17, 편집 없음 1/15 (Budget-Fit 112과제, 연관만). 751596: 올바른 파일은 호출 2에 나타나고 첫 편집은 12~13 부근, 실패 41건 중 11건은 파일을 찾고 편집하지 않음. |

로컬 측정 근거가 있는 아이디어 = A, B, C, D, E, F, H, I, J, K, L, M = **12개**(M은 연관만). G(편집 폴백·heredoc 규칙 자체)는 측정 없음("LB만"; dmitrii의 edit-fallback 도구는 호출 0회 관찰뿐). 같은 효과를 다른 근거가 반대로 시사하는 경우(A·D)는 표에 둘 다 적었다.

## 5. 토론에서 고른 주장 (31건: 비 staff 21 + staff 10)

출처 id = `https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/<id>`. 숫자는 글 작성자 보고이며 직접 재현하지 않았다. 확인 범위는 §1.

### 5-1. 비 staff

| # | id | 작성자(게시 시점, 10/28 기준) | 주장 | 조건 |
|---|---|---|---|---|
| A | 746250 | Ayush Thakur(22일 전) | 사고·요약 끄면 손실 큼(§4-A), 온도 0.4/1.0 동률 51, 시간 15분 54, 그래프 이득 없음, 분석기 +1, 도구 50→25 −14 | 129과제, 32×B40, 단일 실행, 같은 설정 재실행 55→48 |
| B | 747857 | Ayush Thakur(19일 전) | 서빙 부하가 결론을 바꿈: Kaggle 4×L4 순차 900.8 s/백만 토큰, 로컬 4.5분 ≈ Kaggle 5.5분; 빈 시스템 프롬프트는 토큰 적게 쓰나 테스트-패치 충돌 증가 | 12과제 패널, 129과제 6실험 각 1회 |
| C | 747168 | Ruijie Zhu(20일 전) | 더 강한 모델도 +4~5과제(§4-K); 천장은 설정(32k+컴팩션, 호출 상한, 짧은 과제문) 쪽. 하네스 gotcha: `"""` 포함 old_string은 vLLM gemma4 tool-call parser가 인수 키를 망가뜨려 ADK가 "mandatory input parameters" 거부, 모델이 같은 호출 최대 27회 반복, 거부된 호출은 호출 상한에는 안 걸리나 시간 소모 | 124과제(gold 통과·빈 패치 실패로 재구성), 25분/50호출 |
| D | 750974 | Dmitrii Gluzdov(8일 전) | 31B > 12B > E4B (§4-J); 12B는 호출당 빠르나 출력이 3배라 과제당 더 오래 걸림 | 31과제, A100, 1~2회 |
| E | 749198 | kimdonggyu1255(14일 전) | 기본 프롬프트에서 71과제 중 27(38%)이 소스 파일을 한 번도 안 고침(해결 0); Budget-Fit은 112과제 중 13(11.6%). 첫 편집 호출 위치별 해결률(§4-M). 편집을 강제하면 "오답 편집"이 늘 뿐(편집 없음 25→7, 해결 26→30). 하네스 예산 경고는 남은 호출 10일 때 시작(28 상한이면 18번째), 시간 경고는 없음 | 두 실행(기본 프롬프트 4분/40호출 71과제 vs Budget-Fit 8분/28호출 112과제), 변수 9개가 달라 "효과" 아닌 "자취" 비교 |
| F | 751596 | Munal Singh(6일 전) | LoRA 3종이 prompt-only 기준(v11, 98과제 중 38)을 못 넘김(§4-H); 실패 41건 분해: 올바른 파일 찾음 + 편집 안 함 11, 잘못된 위치 등; 로컬 localization은 "거의 해결" | 98과제(공개 73 + held-out 25), 공식 평가기 쌍 비교 |
| G | 750961 | TTX(8일 전) | E4B LoRA SFT 후 기준보다 안 좋음 (2/4,1/8 vs 1/4,1/8); 반복 검색·편집 실패·오류 복구 부족 관찰 | 소표본 |
| H | 750713 | icfoer(9일 전) | 31B QLoRA(697예)가 Kaggle 0.0: 첫 도구 호출까지 4분, 같은 git log 반복; 원인은 LoRA scaling | 1,500 궤적 중 shortest-resolved 필터 |
| I | 747696 | yiyu0716(19일 전) | 버전별 31과제 해결 표(§4), v19 0.17(7.5분 제출), v23 = Budget-Fit 129과제 47 해결, DeepSeek API 66/129 | 4×PPU, 동시성·카드 수가 버전마다 다름 |
| J | 751973 | Carson Rodrigues(5일 전) | 로컬 74과제 화면이 숨은 점수 순위를 못 맞춤: 28/74 동률 두 설정이 0.17 vs 0.10; 로컬 9-0 승 변경이 숨은 점수는 더 낮음 | 74과제, Kaggle 4×L4 포함 |
| K | 744319, 743140 | ISAKA Tsuyoshi 외(약 1개월 전) | CV와 LB 불일치: CV 0.18/0.19/0.23/0.24 ↔ LB 0.05/0.06/0.12/0.10; Rich-only 38과제 CV 0.211/0.237/0.316/0.289 ↔ LB 0.10/0.08/0.03/0.05; starter 그대로 제출 0.01 | 소표본 |
| L | 748051, 750521 | Sahil Das, Byron Galbraith 댓글, ELhamdaoui(10~18일 전) | 같은 패키지 0.17, 0.15, 0.13, 0.15; 리더보드 변동은 이항분포 두 개로 설명 가능(Byron); 같은 zip이 0.22 vs 0.15 사례 질문 | 수치는 작성자 서술 |
| M | 744692 | Avery Wright(약 1개월 전) | 컴팩션 token_threshold 32,768은 vLLM이 prompt+max_output > 32,768 요청을 거부해 절대 발동하지 못함 → ContextWindowExceededError, 당시엔 오류가 패치를 폐기. getting-started의 14,336은 발동 | 공식 wheels 로컬 |
| N | 748584 | htn(16일 전) | 같은 컴팩션 값 불일치 질문(README 32,768 vs starter 14,336) | 질문, 답변은 사용자 댓글(14,336)뿐 |
| O | 753225 | Alan Chen(15시간 전) | 컴팩션 요약 호출은 제출의 temperature/top_p/top_k를 무시(Gemma 기본 1.0/0.95/64 사용): 463 로컬 평가의 요약 호출 4,248건 중 sampling 필드 0건 | 해결 수 영향은 측정 안 함 |
| P | 750490 | Murugesan Narayanaswamy(10일 전) | 도구 호출 80% 소진 시에만 예산 경고, 시간 경고 없음; get_status 지시는 모델이 대부분 무시 | 제안 글 |
| Q | 744354 | KE WU(약 1개월 전) | 사고 모드에서 도구 호출 사이 이전 생각이 프롬프트에 전달되지 않음(vLLM이 `reasoning_content` 무시): 636 공개 실행에서 3,640 연속 스텝의 다음 프롬프트 증가가 중앙값 0.35×(유지 시 ≥1×) | 로컬 재현 코드 포함. 운영진 답변은 §5-2 |
| R | 744272 | Whisper Last(약 1개월 전) | 도구 결과가 이중 JSON 인코딩되어 모델이 이스케이프를 old_string에 복사: 로컬 299 edit_file 중 62개 old_string not found, 그중 39개(18과제)는 이스케이프가 원인 | 운영진 답변은 §5-2 |
| S | 751707 | Hersh Mittelman(6일 전) | 채점 관례(pytest.ini 덮어쓰기, `-p no:anyio` 등)가 외부 1,143건 중 277건(24%)의 정답 패치를 통과 불가로 만듦 | 외부 38 라이브러리 세트 |
| T | 751487 | Zbigniew Kirchner(최근 댓글 17시간 전) | 일반 Kaggle 노트북 로컬 평가는 gold 통과 52/129, 문서의 Docker 재현은 127/129 | |
| U | 743506 | Geremie Yeo(약 1개월 전) | 공개 LB는 정확히 58과제(1과제 ≈ 0.017) | 점수 표기 역산 |

### 5-2. 운영진(staff) 답변 10건 (Kaggle Staff / Competition Host 표기)

| # | id | 답변자 | 내용 |
|---|---|---|---|
| s1 | 743063 | Ryan Holbrook | 채점은 순차 실행; `eval_config.yaml`에서 읽는 필드는 4개뿐(timeout_seconds, max_tool_calls, max_time_minutes, max_turns), 기본값은 제한 없음; 12시간 초과는 오류, 미완료 과제를 0점 처리하는 수정 계획 |
| s2 | 749597 | Ryan Holbrook | 미완료 과제를 0점 처리하면 공개/비공개 리더보드가 불일치할 수 있어 단순 적용은 안 함, 12시간 활용 방법은 검토 |
| s3 | 747248 | Ryan Holbrook | 테스트 세트 전 과제가 gold 패치 제출로 100% 검증됨; 훈련 과제 저장소는 테스트 세트에 없음 |
| s4 | 744354 | Ryan Holbrook | 생각 전달 문제는 ADK-vLLM 비호환 버그(명백한 버그), 현재 wheelhouse에 수정, 기존 제출은 연산 제약으로 재채점 안 함 |
| s5 | 744272 | Ryan Holbrook | 이중 인코딩 보고 접수 → "latest wheelhouse에서 수정" |
| s6 | 747914 | Ryan Holbrook | wheelhouse v29/v30: `include_thoughts: false`가 더 이상 사고를 끄지 않음(thinking_budget: 0이 끔) — 의도된 변경(Gemini API와 일관, 칩 템플릿이 호출 간 유지하는 것을 관리) |
| s7 | 744692 | Ryan Holbrook | 컴팩션 임계값 보고에 "확인해 보겠다"(답 없음) |
| s8 | 748287 | Ryan Holbrook | 12B·E4B·E2B 허용(`gemma-4-12b-it-qat-w4a16-ct` 등), 12B는 vLLM `--hf-overrides` 필요, ADK v2 이전은 위험해 안 함 |
| s9 | 742807 | Ashley Oldacre | 외부 LLM 증류: 해당 모델 라이선스 조건과 대회 규칙의 라이선스 요건에 어긋나지 않으면 허용(AGENTS.md §2의 "제공사 이용약관 확인 후" 규칙과 별개의 운영진 원문) |
| s10 | 751104 | Elan Markowitz(Competition Host) | 보너스 상금 $10,000: E2B/E4B 기반 최상위 제출(최종 2개 중 하나여야 함, LoRA 허용) |

(그 밖의 staff 글 — 대기열 지연 747519, 재실행 743683, 오류 복구 744807·751339 — 은 에이전트 성능 주장이 아니라 제외.)

### 5-3. 노트북 댓글·LB 반복 요약 (위 31건에 세지 않음)

- flexonafft V10 노트북 댓글(icfoer, V10 게시 12일 전): "이 파일 그대로 제출하니 LB 0.15". 같은 사람의 로컬 236과제(공개 + 같은 저장소 추가 과제, 2×DGX Spark, 투기 디코딩 6) `run_02`: 해결 65(27.5%), 테스트 실패 75(31.8%), 문맥 초과 72(30.5%), 편집 없음 10(4.2%), 세션 타임아웃 1, 기타 하네스 오류 13(5.5%); 도구 상한(≥28) 51(21.6%), 시간 상한(≥8분) 3, 호출 중앙값 23, 과제 시간 p50 3.1분 / p90 4.7분, 합계 12.65h. 서빙·컴팩션 설정 미기재 → 우리 abv2(Kaggle L4×4)와 직접 비교 불가.
- 동일 파일 LB 반복(노이즈):

- dmitrii(ideas-and-evidence): 같은 파일이 공개 58과제 중 coder-analyzer 4·6·7, 대안 프롬프트 8·12, budget-aware 7·7·9·11·13 해결. dariushafshar(most-run): Budget-Fit V5 10회 평균 10.00/58, flexonafft V10 파일 첫 13 이후 7·7·8·9·10·10·10, 1회 표준편차 1.56과제(95% ±3.2). zhukov 인용: 동일 아카이브 0.12·0.10·0.06. Munal: 동일 파일 7~13/58.

## 6. 우리 abv2 실패 유형 재분석 (v9·v10 각 34과제 = 68건)

- 입력: `~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/`(records.jsonl, traces, logs, patches). 판정: `results/v3_abv2/<bundle>.jsonl`(V3 로컬 채점 harness_error 0). Kaggle `resolved`와 V3 판정은 67/68 일치(불일치 fastapi_14851: v9 빈 패치인데 Kaggle PASS). 해결 수 V3 기준 v9 13/34, v10 12/34 (Kaggle 14, 12). rich 56건 중 23, fastapi 12건 중 2 해결.
- 생성 환경: Kaggle 커널 weense/gemma4-abv2-v9v10, L4×4, gemma-4-31b-it-qat-w4a16-ct, abv2 템플릿(교차 순서 `order.json`), eval 240/28/8/80, 1회 실행. 번들 이름·zip md5는 `submissions/v9_budgetfit.CHANGES.md`, `v10_temp10.CHANGES.md`. 과제별 결과: `analysis/abv2_failure_v2.csv`(68행, 컬럼 설명은 스크립트 `analysis/abv2_failure_v2.py` 상단), 실행: `python3 analysis/abv2_failure_v2.py`.
- 집계 정의(스크립트가 트레이스에서 직접 셈):
  - 문맥 초과 = 한 스텝의 prompt_tokens ≥ 32,000 또는 로그에 ContextWindowExceeded·context length 등장. 도구 상한 = records `budget_hit == tool`(하네스 집계; 인수 누락으로 거부된 호출은 하네스 상한에 안 세므로 트레이스 호출 수 ≥28은 쓰지 않음). 시간 상한 = `budget_hit == time`(세션 8.0분 초과).
  - edit 실패 = `edit_file` 관측 중 status ok가 아닌 것(인수 누락 거부 / old_string not found / "occurs N times" / 동일 문자열 / 상한 소진 뒤 호출은 별도).
  - 임시 스크립트 호출 = 저장소 루트 등에 만든 새 파일을 쓰는 write_file + 그 파일을 실행·삭제하는 run_command. 첫 파일 쓰기 = 처음 `edit_file`/`write_file` 호출 번호(임시 스크립트 작성 포함, 성공 여부 무관). **첫 소스 편집** = 처음 `edit_file`/`write_file` 호출 중 대상 경로에 `/`가 있고 테스트·tmp·repro·scratch·debug 경로가 아닌 것(거부된 호출도 경로가 있으면 셈). **첫 성공 소스 편집** = 위 중 관측 status가 ok인 것. 한계: `run_command`로 소스를 고친 경우(`sed -i`, `python - <<` 등)는 잡지 않는다.
  - 분류(상호배타, 이 순서): 해결 / 빈 패치 / 시간 상한 / 도구 상한 / 테스트 실패(상한 없이 비어있지 않은 패치가 채점 실패).

### 6-1. 결과 (스크립트 출력 원문)

<pre>
rows 68 -> ~/kaggle/gemma4-agent/analysis/abv2_failure_v2.csv

== ALL 68: n=68 v3_resolved=25 kaggle_resolved=26
 class {'resolved': 25, 'tool_cap': 9, 'empty_patch': 11, 'test_fail': 18, 'time_cap': 5}
  ctx_over_32k: tasks=0  (unresolved tasks=0)
  tool_cap_28: tasks=21  (unresolved tasks=17)
  time_cap_8min: tasks=8  (unresolved tasks=8)
  empty_patch: tasks=11  (unresolved tasks=11)
  submitted: tasks=60  (unresolved tasks=35)
  test_file_edit: tasks=11  (unresolved tasks=6)
  tmp_write_file: tasks=45  (unresolved tasks=23)
  tmp_shell_write: tasks=11  (unresolved tasks=8)
  budget_warning_seen: tasks=42  (unresolved tasks=29)
  edit_calls: sum=243 tasks_with>=1=61
  edit_fail_total: sum=129 tasks_with>=1=17
  edit_fail_nomatch: sum=11 tasks_with>=1=8
  edit_fail_multi: sum=4 tasks_with>=1=2
  edit_fail_missing_param: sum=113 tasks_with>=1=9
  edit_fail_identical: sum=1 tasks_with>=1=1
  edit_fail_other: sum=0 tasks_with>=1=0
  edit_after_budget_exhausted: sum=9 tasks_with>=1=8
  tmp_script_calls: sum=270 tasks_with>=1=45
  write_calls: sum=125 tasks_with>=1=49
  write_fail_missing_param: sum=13 tasks_with>=1=4
  patch_test_files: sum=0 tasks_with>=1=0
  patch_scratch_files: sum=23 tasks_with>=1=16
  first_write_call median 9 none 4
  first_src_edit_call median 14 none 6
  first_src_edit_ok_call median 12 none 17
  max_prompt_tokens 18875
  Textualize/rich: n=56 resolved=23
  fastapi/fastapi: n=12 resolved=2

== v9_budgetfit: n=34 v3_resolved=13 kaggle_resolved=14
 class {'resolved': 13, 'tool_cap': 3, 'empty_patch': 5, 'test_fail': 9, 'time_cap': 4}
  ctx_over_32k: tasks=0  (unresolved tasks=0)
  tool_cap_28: tasks=8  (unresolved tasks=7)
  time_cap_8min: tasks=5  (unresolved tasks=5)
  empty_patch: tasks=5  (unresolved tasks=5)
  submitted: tasks=30  (unresolved tasks=17)
  test_file_edit: tasks=6  (unresolved tasks=3)
  tmp_write_file: tasks=22  (unresolved tasks=11)
  tmp_shell_write: tasks=6  (unresolved tasks=5)
  budget_warning_seen: tasks=21  (unresolved tasks=14)
  edit_calls: sum=145 tasks_with>=1=31
  edit_fail_total: sum=85 tasks_with>=1=8
  edit_fail_nomatch: sum=5 tasks_with>=1=2
  edit_fail_multi: sum=1 tasks_with>=1=1
  edit_fail_missing_param: sum=78 tasks_with>=1=5
  edit_fail_identical: sum=1 tasks_with>=1=1
  edit_fail_other: sum=0 tasks_with>=1=0
  edit_after_budget_exhausted: sum=3 tasks_with>=1=3
  tmp_script_calls: sum=128 tasks_with>=1=22
  write_calls: sum=57 tasks_with>=1=24
  write_fail_missing_param: sum=5 tasks_with>=1=1
  patch_test_files: sum=0 tasks_with>=1=0
  patch_scratch_files: sum=9 tasks_with>=1=7
  first_write_call median 9 none 2
  first_src_edit_call median 14 none 3
  first_src_edit_ok_call median 13 none 8
  max_prompt_tokens 18875
  Textualize/rich: n=28 resolved=12
  fastapi/fastapi: n=6 resolved=1

== v10_temp10: n=34 v3_resolved=12 kaggle_resolved=12
 class {'resolved': 12, 'empty_patch': 6, 'test_fail': 9, 'tool_cap': 6, 'time_cap': 1}
  ctx_over_32k: tasks=0  (unresolved tasks=0)
  tool_cap_28: tasks=13  (unresolved tasks=10)
  time_cap_8min: tasks=3  (unresolved tasks=3)
  empty_patch: tasks=6  (unresolved tasks=6)
  submitted: tasks=30  (unresolved tasks=18)
  test_file_edit: tasks=5  (unresolved tasks=3)
  tmp_write_file: tasks=23  (unresolved tasks=12)
  tmp_shell_write: tasks=5  (unresolved tasks=3)
  budget_warning_seen: tasks=21  (unresolved tasks=15)
  edit_calls: sum=98 tasks_with>=1=30
  edit_fail_total: sum=44 tasks_with>=1=9
  edit_fail_nomatch: sum=6 tasks_with>=1=6
  edit_fail_multi: sum=3 tasks_with>=1=1
  edit_fail_missing_param: sum=35 tasks_with>=1=4
  edit_fail_identical: sum=0 tasks_with>=1=0
  edit_fail_other: sum=0 tasks_with>=1=0
  edit_after_budget_exhausted: sum=6 tasks_with>=1=5
  tmp_script_calls: sum=142 tasks_with>=1=23
  write_calls: sum=68 tasks_with>=1=25
  write_fail_missing_param: sum=8 tasks_with>=1=3
  patch_test_files: sum=0 tasks_with>=1=0
  patch_scratch_files: sum=14 tasks_with>=1=9
  first_write_call median 10 none 2
  first_src_edit_call median 14 none 3
  first_src_edit_ok_call median 12 none 9
  max_prompt_tokens 18117
  Textualize/rich: n=28 resolved=11
  fastapi/fastapi: n=6 resolved=1

== cross-tabs (pooled 68) ==
unresolved 43 resolved 25
unresolved: tool_cap&time 0 tool_cap only 17 time only 8 neither 18
unresolved with patch_chars>0 and submitted=0 4
empty patch: of which tool_cap 8 time_cap 3 neither 0
first_write_call <=12: n=41 resolved=20
first_write_call 13-20: n=13 resolved=4
first_write_call >20: n=10 resolved=1
first_write_call none: n=4 resolved=0
first_src_edit_call <=12: n=28 resolved=16
first_src_edit_call 13-20: n=18 resolved=8
first_src_edit_call >20: n=16 resolved=1
first_src_edit_call none: n=6 resolved=0
first_src_edit_ok_call <=12: n=26 resolved=14
first_src_edit_ok_call 13-20: n=16 resolved=8
first_src_edit_ok_call >20: n=9 resolved=2
first_src_edit_ok_call none: n=17 resolved=1
rejected-call arg shapes (calls / tasks):
   edit_file|missing=filepath,old_string,content|extra_keys 1 1
   edit_file|missing=old_string,content|extra_keys 31 7
   edit_file|missing=old_string,content|no_extra_keys 81 3
   write_file|missing=filepath,old_string,new_string|no_extra_keys 13 4
chars in extra (non-standard) key names, count of keys containing: {'backslash': 18, 'comma': 9, 'equals': 2, 'extra_key_total': 51, 'newline': 1, 'paren': 31, 'quote': 17}
tasks with >=1 edit missing-param error: 9 resolved 3 ; with >=5: 6 resolved 2
tasks with no-match/multi-match edit failure: 8 resolved 2
tasks with any edit failure (excl. budget): 17 resolved 5
tmp_script_calls>=1: n=45 resolved=22 mean_tool_calls=22.8
tmp_script_calls>=6: n=17 resolved=7 mean_tool_calls=29.4
tmp_script_calls==0: n=23 resolved=3 mean_tool_calls=25.2
patch contains test file: 0 resolved 0 ; contains root/scratch new file: 16 resolved 4
paired v9/v10 per task: both solved 10 only v9 3 only v10 2 neither 19
</pre>

### 6-2. 요약 표

| 지표 | 68건 합계 | v9 (34) | v10 (34) |
|---|---|---|---|
| 해결(V3) | 25 | 13 | 12 |
| 문맥 초과(32k) | **0** (스텝 최대 prompt_tokens 18,875; vLLM 입력 한도는 prompt+출력 8,192 ≤ 32,768 이므로 약 24.5k가 실질 한계) | 0 | 0 |
| 도구 상한(28) 도달(records `budget_hit == tool`, 하네스 집계) | **21**(미해결 17) | 8 | 13 |
| 시간 상한(8분) 도달 | **8**(전부 미해결) | 5 | 3 |
| 빈 패치 | **11**(전부 미해결: 도구 상한 8 + 시간 상한 3) | 5 | 6 |
| edit_file 실패 합계(상한 소진 뒤 제외) | **129회 / 17과제** | 85 / 8과제 | 44 / 9과제 |
| ∟ 인수 누락 거부("mandatory input parameters", old_string 키 없음) | 113회 / 9과제(해결 3) | 78 / 5 | 35 / 4 |
| ∟ no match | 11회 / 8과제 | 5 / 2 | 6 / 6 |
| ∟ multiple match | 4회 / 2과제 | 1 / 1 | 3 / 1 |
| ∟ 동일 문자열 | 1회 | 1 | 0 |
| write_file 인수 누락 거부 | 13회 / 4과제 | 5 | 8 |
| 상한 소진 뒤 edit 시도 | 9회 / 8과제 | | |
| 테스트 파일 수정 시도(경로가 tests/·test_*.py 등) | 11과제(미해결 6) — 대부분 저장소 루트의 `test_*.py` 임시 파일. **최종 패치에 테스트 파일 포함 0건** | 6 | 5 |
| 임시 스크립트(repro 등) | 45과제 / 270호출 | 22과제 / 128 | 23과제 / 142 |
| 최종 패치에 루트·임시 새 파일 포함 | 16과제 / 23파일(해결 4) | 7 | 9 |
| 첫 파일 쓰기 호출 번호 중앙값(임시 스크립트 포함) | 9 (없음 4과제) | 9 | 10 |
| **첫 소스 편집** 호출 번호 중앙값 | **14** (없음 6과제) | 14 | 14 |
| 첫 **성공** 소스 편집 호출 번호 중앙값 | **12** (없음 17과제) | 13 (없음 8) | 12 (없음 9) |

- 트레이스에서 센 도구 호출 총수는 v9 816, v10 791이고 records의 `tool_calls`(하네스가 센 값)는 v9 677, v10 696이다. 차이(v9 139, v10 95)는 인수 누락 거부(v9 83 = edit 78 + write 5, v10 43 = edit 35 + write 8)와 상한 소진 뒤 호출 등이며, "거부된 호출은 호출 상한에 안 걸린다"는 토론 747168의 주장과 방향이 같다(호출별 대조는 하지 않음).
- 과제당 에이전트 시간 평균(records `agent_wall_s`): v9 257.3초, v10 266.8초. ×120 = 8.6h / 8.9h(에이전트 시간만, 설정·채점 제외; V2 중 abv2 34과제는 rich 28 + fastapi 6이라 숨은 세트 평균과 같다는 보장 없음).

### 6-3. 교차 집계 (연관일 뿐 인과가 아님; 과제 난이도가 섞임)

- 미해결 43건: 도구·시간 둘 다 0, 도구 상한만 17, 시간 상한만 8, 어느 상한도 안 걸림 18. 상한 소진 25/43. 빈 패치 11건은 전부 상한 소진(도구 8·시간 3). 비어있지 않은 패치인데 submit_patch를 안 부른 미해결 4. 컨텍스트 컴팩션 발동은 로그 기준 0건.
- 호출 번호별 해결(68건 풀링; 연관일 뿐):

| 기준 | ≤12번째 | 13~20번째 | 21번째 이후 | 없음 |
|---|---|---|---|---|
| 첫 파일 쓰기(임시 스크립트 포함) | 41과제 중 20 | 13 중 4 | 10 중 1 | 4 중 0 |
| **첫 소스 편집** | 28과제 중 16 | 18 중 8 | 16 중 1 | 6 중 0 |
| 첫 **성공** 소스 편집 | 26과제 중 14 | 16 중 8 | 9 중 2 | 17 중 1 |

  임시 스크립트 작성이 첫 호출로 잡히면 "12번째 호출까지 편집" 규칙이 지켜진 것처럼 보이지만(41과제), 소스 파일 기준으로는 28과제뿐이다. 토론 749198(§4-M)은 첫 *소스* 편집 기준이므로 비교는 이 표의 두 번째 줄과 한다.
- 인수 누락 거부가 1회 이상인 9과제는 3과제 해결(≥5회인 6과제는 2 해결); 한 과제(rich_3063, v9)에서 45회. 해당 과제는 백슬래시를 다루는 치환이다(모델 사고에 `\\` 이야기가 반복). 토론 747168의 `"""` 원인과 같은 원인인지는 **미확인**이나, 트레이스에는 거부된 호출의 arguments가 남아 있어 모양을 셀 수 있다(아래 표; 코드 조각은 기록하지 않고 키 모양과 문자 종류만 셈). 거부 뒤 모델의 반응은 "old_string을 빼먹었다"를 되풀이하는 형태(로그 문구).

| 거부된 호출의 인수 모양 | 호출 | 과제 |
|---|---|---|
| edit_file: `filepath`, `new_string`만 있고 `old_string` 키 없음, 다른 키 없음 | 81 | 3 |
| edit_file: `old_string` 키 없음 + **old_string 내용 조각이 키 이름으로 들어 있음**(비표준 키 1개 이상) | 31 | 7 |
| edit_file: `filepath`도 없음 + 비표준 키 | 1 | 1 |
| write_file: `content`만 있고 `filepath` 없음 | 13 | 4 |

  - edit_file 거부 113회 중 비표준 키가 있는 호출은 32회(28%), 비표준 키는 합 51개. 그 키 이름에 든 문자 종류(키 개수; 중복 포함): 괄호 `()` 31, 백슬래시 18, 따옴표 17, 쉼표 9, `=` 2, 개행 1, `"""` 0, `:` 0, 중괄호 0. 즉 old_string 값이 인수 파서에서 쪼개져 일부가 키가 되는 형태가 32회, 값 전체가 사라진 형태가 81회. 이는 파서가 `old_string` 값을 망가뜨린다는 747168의 증상과 방향이 같다. 다만 `"""`는 키에서 0건이라 같은 원인이라고 단정하지 않는다.
  - write_file 거부 13회는 전부 `filepath` 누락(`content`만 전달).
  - 과제 분포: 거부 113회(edit)가 9과제에 있고 한 과제(rich_3063, v9)에서 45회.
- no-match/multiple-match가 있는 8과제 중 2 해결. 편집 실패가 한 번이라도 있는 17과제 중 5 해결.
- 임시 스크립트를 쓴 과제 45개 중 22 해결(평균 도구 호출 22.8), 쓰지 않은 23과제 중 3 해결(평균 25.2), 임시 스크립트 호출 ≥6인 17과제 중 7 해결(평균 29.4). **임시 스크립트를 쓴 쪽의 해결률이 더 높다**(과제 난이도·저장소 혼재, rich 56/fastapi 12). 기존 reviewer 분석(작업총정리 §492: v10 임시 스크립트 호출 107/791 = 14%, 20/34과제, 28호출 모두 소진 13과제)과 정의가 달라 숫자가 다르다(이 문서는 v10 142/791 = 18%, 23과제 — 작성 + 실행·삭제 호출을 같이 셈; 도구 상한 13과제는 일치).
- v9·v10 짝지은 34과제: 둘 다 해결 10, v9만 3, v10만 2, 둘 다 실패 19.

### 6-4. 기존 분류와의 차이

- 과제가 인용한 "시간·예산 11, 테스트 실패 9"의 출처 문서·집계 단위를 저장소에서 찾지 못했다(`docs/`와 `analysis/`에 없음). 이번 정의로는 v10 테스트 실패 9가 같은 값이고(우연일 수 있음), 시간·예산 11에 대응하는 값은 없다: v10은 빈 패치 6 + 도구 상한 6 + 시간 상한 1 = 13, v9는 5 + 3 + 4 = 12, 합 25(가능한 매핑 가운데 어느 것도 11이 아니다).
- 이번 재분석이 추가로 보여준 것: ① 32k 문맥 초과는 우리 68건에서 0건이다(최대 18,875 토큰) — 공개 노트북 댓글의 "문맥 초과 30.5%"(icfoer 236과제, 2×DGX Spark 로컬; 설정 차이로 비교 불가)와 대조된다. ② 미해결 43건의 58%(25건)가 도구·시간 상한 소진이고, 이 가운데 빈 패치가 11건. ③ edit 실패는 "no match/multiple match"(15회, 8과제)보다 **인수 누락 거부(113회, 9과제)**가 대부분이며 소수 과제에 몰려 있다. ④ 최종 패치에 테스트 파일은 0건이지만 루트 임시 파일이 들어간 패치가 16과제.

## 7. 정리 (사실만)

- 공개 번들은 대부분(22/37) 우리와 같은 eval_config, 같은 sampling(T0.2·thinking 4096)을 쓰고, 차이는 프롬프트 문단·도구 선언·서브에이전트 유무에 있다. 우리 v9 프롬프트는 공개 7개와 바이트 동일, v13 프롬프트는 2개와 동일.
- 요청 표의 최고 점수(0.17~0.22) 노트북은 거의 전부 v13/SuperAgent/Budget-Fit 계열(단일 에이전트, 28호출/8분)이다. 이 계열 안의 차이(heredoc 편집, 문맥 절약 문단, /tmp 규칙 등)는 **LB 1회 값만** 근거이며, 같은 파일 반복 LB 분산(1회 SD 1.56과제, 95% ±3.2과제)이 그 차이보다 크다.
- 로컬 측정(n, 해결 수)이 있는 효과는 크기가 큰 것(사고 끔 −25~28과제/129, 시간 상한 6분 −17, 도구 50→25 −14, 12B/E4B가 31B의 절반 이하)과 작은 것(온도·분석기·그래프·프롬프트 변형 ±1~4과제)으로 갈린다. 작은 것들은 모두 단일 실행이며 같은 설정 재실행 편차(55→48, 19/123 과제 뒤집힘)와 같은 크기다.
- "새로운 것 없음"에 가까운 항목: 공개 상위 점수 번들 중 우리 v13과 다른 것은 문단 단위 변형(shorooghahmadi, honghanhhh, evgendvorkin, lynnsakurai)뿐이고, 어느 것도 로컬 A/B 측정이 없다.
- 이 카드에서 확인하지 못한 것: 읽지 못한 토론 본문(요청 제한), 변형 zip별 LB 점수, 토론 글 속 모든 링크 노트북(예: woochangho 'Where Do Budgeted Local Coding Agents Lose?', dmitrii 'Measure Before You Tune', kimdonggyu1255 instruments kit)은 받지 않았다.
