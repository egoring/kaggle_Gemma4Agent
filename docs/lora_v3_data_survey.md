# LoRA v3 0단계: 학습용 공개 데이터 조사 (카드 t_cd9e7817)

작성: coder-bot, 2026-11-05. CPU·조사만. GPU 0, 학습 없음, 제출 없음, git push 없음. **사실과 숫자만 적는다. 쓸지 말지의 판단은 하지 않았다.**
- 범위: (A) 에이전트 궤적, (B) 사람이 쓴 이슈–정답 패치 쌍(reviewer 추가 범위, 2026-11-05). 표를 둘로 나눴다.
- 이전 조사 `docs/external_data_survey.md`(2026-10-06, t_ebaa65b0)의 수치를 다시 쓴 칸은 "(10/06)"로 표시했다. 나머지는 오늘 다시 쟀다.
- 스크립트·통계 JSON: `analysis/lora_v3_survey/` (원본 데이터는 저장하지 않았다. 아래 "재현" 참고).
- 큰 파일은 받지 않았다. 컬럼만 HTTP Range로 읽었고(상한 50 MB/파일, `rr2.py` = `src/survey/range_reader.py` 복사본 + 중첩 열 이름 처리), 표본은 데이터셋당 최대 200행(10개 균등 오프셋 × 20행, datasets-server `/rows`)이다. Kaggle 쪽은 목록·작은 메타 파일만 받았다.

## 0. 먼저: `lora_native_resolved.jsonl` / `lora_build_notes.md` 존재 여부 (완료 기준 4)

**있다. 대회 Data 탭이나 공식 데이터셋이 아니라, 제3자 Kaggle 데이터셋이다.**
- 위치: `https://www.kaggle.com/datasets/dmitriigluzdov/gemma-4-serving-and-lora-verification-kit` (갱신 2026-10-20, 다운로드 약 5,195회, 투표 13).
- `lora_native_resolved.jsonl` 207,568,178 B (sha256 `2a477164…c3ca`, `lora_manifest.json`), `lora_build_notes.md` 14,516 B (둘 다 `kaggle datasets files`로 확인). 내려받은 것: `lora_build_notes.md`, README, `lora_index.csv`(1,726행), `lora_manifest.json`, `lora_summary.csv`, `lora_sources*.json`, 외부 A 파일 1개(18.6 MB, 14 에피소드의 구조 확인용). **native 207 MB와 외부 B/B2(각 약 1.6~1.8 GB)는 받지 않았다.**
- 라이선스 원문(`LICENSE.txt`): "Original measurements and documentation: CC BY 4.0. … Python utilities: Apache License 2.0." Kaggle 메타: "Attribution 4.0 International (CC BY 4.0)".
- 대회 Data 탭(`kaggle competitions files gemma-4-developer-agent`, 524개 파일)에는 `lora_native_resolved.jsonl`, `lora_build_notes.md`가 **없다**(`analysis/lora_v3_survey/native_check.json`). 대신 `sample_submission/adapters/main_lora/`, `sample_submission/adapters/tool_lora/`(`adapter_config.json` + `adapter_model.safetensors`)가 있다. Kaggle datasets·kernels 검색(`lora_native_resolved`, `lora_build_notes`)은 결과 없음.
- 토론: build notes가 인용하는 icfoer 보고서 `https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750713`("rank 16/alpha 32 zero-scoring run, 낮은 scale에서 개선"). **이 토론 본문은 열어 보지 않았다**(CLI로 토론 본문을 못 읽음; 키트 build notes의 요약만 확인).
- 키트 내용(`lora_summary.csv`, `lora_index.csv`로 내가 다시 센 값은 §3):

| 계층 | 궤적 | 서로 다른 과제 | step | target tokens | 생성 모델 | 비고 |
|---|---|---|---|---|---|---|
| native (resolved) | 103 | 55 | 1,766 | 519,013 | `gemma-4-31b-it-qat-w4a16-ct` (키트 index `generating_model`) | 키트 저자가 공식 서빙 스택에서 직접 돌린 Gemma 실행, 로컬 채점 resolved |
| native_unresolved | 56 | 30 | 1,228 | 447,143 | 같음 | 실패 시도. 키트는 양성 SFT 금지로 표시 |
| external_A | 14 | 14 | 382 | 75,358 | Qwen3-Coder-480B-A35B | Nebius openhands 궤적을 Gemma 직렬화로 변환 |
| external_B | 729 | 729 | 25,165 | 4,302,299 | 같음 | 변환·40 call 이하만 채택 |
| external_B2 | 824 | 473 | 29,389 | 4,904,470 | 같음 | B와 같은 과제의 추가 시도(최대 3개) |

- 키트 build notes 원문 인용: "Native resolved — captured Gemma format. `lora_native_resolved.jsonl` contains our 103 complete locally resolved episodes." / "Recorded local grader success does not establish hidden-test performance." / "None of these numerical steps was run for this package." / "No tier mixture, scale, adapter or score improvement has been established." / "No data was replayed or regraded for this package."
- 도구 이름(외부 A 파일 14에피소드 중 첫 에피소드의 `tools`): `edit_file, get_code_neighbors, get_code_subgraph, get_status, read_file, run_command, search_similar_code, submit_patch, write_file` 9개 선언, 호출된 이름은 `run_command, read_file, write_file, edit_file, submit_patch, get_status` + 그래프 3개. **우리 6개 도구와 같은 이름이다**(이 키트만 해당).
- 이 키트의 라이선스 구조: 데이터 = CC BY 4.0 + 원천 Nebius CC-BY-4.0(`lora_manifest.json`의 `external_sources`), 생성 모델 Qwen3-Coder-480B(Apache-2.0), native 계층 생성 모델 = Gemma(약관은 이 카드에서 확인하지 않았다).

## 1. (A) 에이전트 궤적 표

공통: 길이 = 메시지 텍스트 + 도구 인자의 **문자 수 ÷ 4** (Gemma 토크나이저 아님; 도구 스키마·chat template 오버헤드 제외 → 실제 토큰은 이보다 크다). "≤32k" = 표본 중 문자수/4 ≤ 32,768인 비율. 표본 n은 행마다 다르다(일부 오프셋은 응답이 비었다). "대회 저장소"는 `encode/httpx`, `Textualize/rich`, `tiangolo|fastapi/fastapi`, `psf|kennethreitz/requests` 이름 끝 일치 + instance_id 형식 일치(과잉 제외 쪽: `requests-hawk`, `rich-click` 등은 걸리지 않게 `__이름-숫자$` / `__이름.해시8.`로 고정).

| # | 데이터셋 | 데이터 라이선스 (카드 원문) | 생성 모델 (출처 문구) | 전체 / resolved / Python | 대회 저장소 행 (제외 후 resolved Python) | 형식·도구 | 길이 중앙/p90 (≤32k) | 확인 방법 |
|---|---|---|---|---|---|---|---|---|
| A1 | `Lego-X/SWE-Lego-Real-Data` | Hub `license: apache-2.0` | Qwen3-Coder-480B-A35B-Instruct. 카드: "The column named `messages` is collected using [Qwen/Qwen3-Coder-480B-A35B-Instruct] with OpenHands (v0.53.0) agent scaffolding". 오픈 가중치, Apache-2.0 (10/06: `tos/qwen3coder.LICENSE`) | 18,036 / 5,009 / "18k real github issues (Python language)" | resolved 17(encode/httpx), unresolved 34 → **resolved 4,992** | 다중 턴. assistant가 `<function=…>` 텍스트로 호출, 관찰은 user 턴. 도구: execute_bash, str_replace_editor, think, finish | 54,970 / 78,628 (**4.5%**) n=200 | Range로 전체 instance_id·repo 열(10/06) + 표본 200행 |
| A2 | `Lego-X/SWE-Lego-Synthetic-Data` | `apache-2.0` | 같음 (카드 같은 문장) | 11,471 / 9,127 / "11.5k synthetic github issues (Python language)" | resolved 10(합성, `…encode__httpx.37df46a8`) → **resolved 9,117** | 같음 | 44,475 / 69,215 (**17.5%**) n=200 | 같음 |
| A3 | `nebius/SWE-rebench-openhands-trajectories` | `cc-by-4.0` | Qwen3-Coder-480B-A35B-Instruct, "OpenHands (v0.54.0)". 같은 모델 | 67,074 / 32,161 (서로 다른 이슈 3,792) / SWE-rebench V1 = "over 21,000 interactive Python-based SWE tasks"(arXiv 2505.20411 초록) | httpx 315행(resolved 122, 서로 다른 이슈 25) → **resolved 32,039** | 네이티브 `tool_calls` + `tool` 역할(관찰). 도구: execute_bash, str_replace_editor, think, finish, task_tracker | 57,895 / 82,158 (**2.5%**) n=200 | 전체 열을 Range로 읽음 + 표본 200행. 카드 표 "Successful Count 32,161"과 일치 |
| A4 | `nvidia/SWE-Hero-openhands-trajectories` | `cc-by-4.0`. "governed by … CC BY 4.0 … Additional Information: MIT License, Apache 2.0 License, BSD 2 Clause License, and BSD 3 Clause License." | Qwen3-Coder-480B-A35B-Instruct ("were synthesized using …") | 34,269 / **성공 필드·문구 없음(미확인)** / 원천: R2E-Gym-Subset 10,221, SWE-Gym 1,869, SWE-Gym-Raw 3,990, SWE-rebench 18,189 (모두 Python 원천) | httpx 73행 → 34,196 (resolved 여부 미확인) | A3와 같은 네이티브 호출 | 46,626 / 72,877 (**10.6%**) n=180 | 열 전체 Range(10/06) + 표본 |
| A5 | `nvidia/SWE-Zero-openhands-trajectories` | `cc-by-4.0`. "We use MIT, Apache-2.0, BSD-2-Claude, and BSD-3-Clause licenses only." | Qwen3-Coder-480B-A35B-Instruct. 제목이 "Execution-free Fine-tuning", 이슈문은 모델이 생성("generate issue statements") | 318,115 궤적 / 이슈 118,092 / **resolved 라벨 없음** / 원천: SWE-Fixer-Train-110K 128,628, SWE-Gym-Raw 128,176, SWE-rebench 51,808, R2E-Gym-Subset 9,503 | 740행: tiangolo/fastapi 59, encode/httpx 539, Textualize/rich 142 → 317,375 | 네이티브 호출 | 22,485 / 38,601 (**83.8%**) n=160 | 열 전체 Range(오늘, 64파일) + 표본 |
| A6 | `nvidia/Nemotron-SWE-v1` | `cc-by-4.0` ("except for certain subsets … BSD-3-Clause") | Qwen3-Coder-480B-A35B-Instruct | 카드 본문 "59k", 표 "51,029", datasets-server 24,875 — **세 숫자가 어긋남** / resolved 라벨 없음 | **확인 못 함**(jsonl 11 GB라 Range 불가, `/filter` 미사용) | 네이티브 호출. execute_bash, str_replace_editor, think, finish | 42,794 / 66,800 (**15.5%**) n=200 | 카드 + 표본 200 |
| A7 | `nvidia/Nemotron-SFT-SWE-v2` | 다중: cc-by-4.0, apache-2.0, mit, bsd-3/2 | 에이전트 부분 ~46k = Qwen3-Coder-480B-A35B-Instruct; agentless 부분 = DeepSeek-R1-0528 | 확인 못 함 | 확인 못 함 | — | 확인 못 함 | datasets-server가 "The dataset generation failed". 카드만 읽음 |
| A8 | `togethercomputer/CoderForge-Preview` | **Hub license 없음, 카드 문구 없음** (10/06) | Qwen3-Coder-480B (블로그, 10/06) | `filtered_reward1` 155,144 전부 reward=1.0 / Python 라벨 없음 | 236행 → 154,908 | 네이티브 호출 | 42,163 / 67,239 (**19.5%**) n=200 | 열 전체 Range(10/06) + 표본 |
| A9 | `Kwai-Klear/SWE-smith-mini_swe_agent_plus-trajectories-66k` | `mit` | **불명**. Nebius 비교표가 "*unknown*" 표기, 카드·Klear-AgentForge 논문에 교사 이름 없음("we distill new trajectories … mini-swe-agent-plus") | 65,994 / Nebius 표 "Successful Count 65,994" / SWE-smith 합성 이슈 10,894개 (Python 라이브러리) | 0 | **단일 도구(bash 코드블록)**, 함수 호출 없음 | 14,893 / 25,166 (**99.3%**) n=140 | instance_id Range(오늘) + 표본 |
| A10 | `SWE-Factory/DeepSWE-Agent-Kimi-K2-Trajectories-2.8K` | `mit`(카드는 front-matter 한 줄뿐) | **이름으로만 추정**(Kimi-K2). 카드에 모델·절차 설명 없음. Kimi K2 가중치 라이선스: "Modified MIT License … if the Software (or any derivative works thereof) is used for any of your commercial products or services that have more than 100 million monthly active users, or more than 20 million US dollars … monthly revenue, you shall prominently display "Kimi K2"" | 2,809 / resolved 라벨 없음 / 프롬프트 "python code repository" | instance_id 열 없음 → 확인 못 함 | 텍스트 호출. execute_bash, file_editor, search, finish | 19,753 / 26,616 (**98.5%**) n=200 | 카드 + 표본 |
| A11 | `R2E-Gym/R2EGym-SFT-Trajectories` | Hub 라이선스 없음 | Claude-Sonnet-3.5-v2 (Nebius 카드 비교표) → **API 모델** | 3,231 / 전부 성공(Nebius 표) / Python | instance_id 열 없음 → 확인 못 함 | 텍스트 호출. file_editor, execute_bash, search, finish | 11,580 / 21,244 (**99.4%**) n=160 | 카드 + 표본 |
| A12 | `zai-org/SWE-Dev-train` | Hub 라이선스 없음 | DeepSeek-V3 (논문 4.1: "We utilize the DeepSeek-V3 … for trajectory generation"). 오픈 가중치. DeepSeek 모델 라이선스 원문: "'Derivatives of the Model' means … any other model which is created or initialized by transfer of patterns of the weights, parameters, activations or output of the Model … including … distillation methods … or methods based on the generation of synthetic data by the Model for training the other model." (Hub `license: other`) | sft 17,871 + rft 2,276. 논문: 정답 2.3k / 미평가 17k(`reward` 열은 표본 첫 행에서 -1) | 확인 못 함(instance_id가 표본에서 빈 문자열) | 텍스트 호출. str_replace_editor, execute_bash, finish | sft 12,355 / 19,888 (100%), rft 10,962 / 17,930 (100%) | 카드 + 논문 + 표본 |
| A13 | `SWE-Gym/OpenHands-Sampled-Trajectories` | Hub 라이선스 없음 | gpt-4o-2024-08-06 등 (`run_id` 값) → **API 모델** | 6,055 / 표본 200 중 resolved 10 | 표본 0 | 네이티브 호출 + 관찰 | 10,888 / 35,129 (87.5%) | 표본 |
| A14 | `SWE-Gym/OpenHands-SFT-Trajectories` | `mit` | API 모델 (논문 gpt-4o, claude-3-5-sonnet, 10/06) | 491 (성공만) | 확인 못 함(repo 열 없음) | 텍스트 호출 | 14,519 / 24,837 (94.3%) | 표본 |
| A15 | `SWE-bench/SWE-smith-trajectories` | `mit` | API 모델 (claude-3-7 17,715, claude-3-5 5,751, gpt-4o 634; 10/06) | tool 분할 24,100 / resolved 9,427 | 0 | 네이티브 호출. str_replace_editor, bash, submit | 19,746 / 52,773 (75.0%) | 열 전체 Range(10/06) + 표본 |
| A16 | `nebius/SWE-agent-trajectories` | `cc-by-4.0` | Llama 계열 `swe-agent-llama-70b/8b/405b` (`model_name`). 카드: "if you intend to use the outputs of these models, you must comply with the [Llama 3.1 License]". Llama 3.1 원문(10/06 `tos/llama3_1.LICENSE`): "If you use the Llama Materials or any outputs or results of the Llama Materials to create, train, fine tune, or otherwise improve an AI model, which is distributed or made available, you shall also include “Llama” at the beginning of any such AI model name." (버전 불일치: 같은 데이터를 Nebius 비교표는 Qwen2.5-72B/Llama3-70B로 적음. Llama 3 원문: "You will not use the Llama Materials or any output or results of the Llama Materials to improve any other large language model …") | 80,036 / `target=True` 13,389 / SWE-bench-extra 기반(Python) | 0 | SWE-agent 텍스트 형식(roles system/user/ai) | 10,838 / 27,800 (99.4%) | 열 전체 Range(10/06) + 표본 |
| A17 | 키트 `dmitriigluzdov/…lora-verification-kit` (§0, §3) | CC BY 4.0 | native = Gemma, 외부 = Qwen3-Coder (A3 변환) | native 103 resolved, 외부 A 14 + B 729 + B2 824 | httpx 외부 B 5·B2 6 (§3) | **우리 도구 이름 그대로** | 외부 B 최대 컨텍스트 중앙 27,153 (§3) | 인덱스 전체 + 파일 1개 구조 |

**그 밖에 Hub 검색에서 찾았지만 표에 안 넣은 것**(`hub_search.json`, 메타데이터만): `ByteDance-Seed/Multi-SWE-bench_trajs`(cc0, 다언어 리더보드 로그 321파일 4.7 GB), `nvidia/Nemotron-Cascade-SFT-SWE`(cc-by-4.0, 162,262행이지만 **궤적이 아니라 agentless 단일 응답**, 생성 모델 DeepSeek-R1-0528), `JetBrains-Research/SWE-TaskFlow-SWE-Bench-Pro-Trajectories`(other), `SWE-Factory/DeepSWE-Agent-Kimi-K2-Trajectories-Rejection-Sampling`(mit, 카드 빈 문구), `OpenHandsCommunity/SWE-bench-devin-*`(mit, Devin 출력 약 0.3 MB), `NovaSky-AI/SkyRL-v0-293-data`(**궤적 없음**: 과제 293개 `prompt`+`instance`, SkyRL 쪽 SWE 궤적 셋은 못 찾음). SkyRL-SWE는 별도 궤적 데이터를 Hub에서 찾지 못했다.

### 1-1. 완료 기준 2: 생성 모델이 오픈 가중치이고 데이터 라이선스가 OSI 또는 CC-BY, 대회 저장소를 뺀 Python resolved 궤적 수 (A)

"resolved"는 카드가 명시한 성공 라벨(분할·열·카드 문구)이 있는 것만 센다. 행 수이며 서로 다른 이슈 수가 아니다.

| 후보 | 조건 판정 | 수 |
|---|---|---|
| A1 Lego Real resolved | Qwen3-Coder(Apache-2.0) + apache-2.0 | 5,009 − 17 = **4,992** |
| A2 Lego Synthetic resolved | 같음 | 9,127 − 10 = **9,117** |
| A3 Nebius openhands `resolved=1` | Qwen3-Coder + cc-by-4.0 | 32,161 − 122 = **32,039** (서로 다른 이슈 3,792, 이 중 httpx는 이슈 수를 따로 세지 않았다) |
| **소계 (Qwen3-Coder 계열 셋)** | | **46,148** |
| A16 Nebius SWE-agent `target=True` | Llama(오픈 가중치, 커스텀 라이선스) + cc-by-4.0. 대회 저장소 0 | 13,389 |
| **합계 (Llama 포함)** | | **59,537** |

기준을 통과하지 못하거나 조건을 판정할 수 없어 합에서 뺀 것(숫자만 병기):
- resolved 라벨 없음: A4 Hero 34,196 / A5 Zero 317,375 / A6·A7 확인 못 함 / A10 Kimi 2,809 (대회 저장소 판정 불가).
- 라이선스 없음: A8 CoderForge reward=1 154,908 / A12 SWE-Dev(DeepSeek-V3) rft 2,276·sft 17,871 / A11 (Claude, API).
- 생성 모델 불명: A9 Kwai 65,994(Nebius 표상 "Successful").
- API 모델: A11, A13, A14, A15 (약관 해석 안 함).

중복 제거는 하지 않았다. A1~A3은 원천 이슈가 겹칠 수 있다(Lego Real도 SWE-Gym·SWE-rebench 계열). 겹침 수는 재지 않았다.

### 1-2. 길이·형식 요약 (사실만)
- 표본으로 본 Qwen3-Coder OpenHands 궤적(A1~A5, A8)의 문자수/4 중앙값은 22k~58k 토큰이고 32k 안에 드는 비율은 2.5~83.8%다(위 표). 가장 짧은 것은 A5 Zero(83.8%), 가장 긴 것은 A3(2.5%).
- 32k 안에 99% 이상 드는 것은 A9 Kwai(bash 한 가지 도구), A10 Kimi, A11 R2E-SFT, A12 SWE-Dev, A16이다. 이 중 A10·A11·A12는 라이선스 또는 모델 조건에서 §1-1 합에 못 들어갔다.
- 키트 외부 B/B2는 같은 Nebius 궤적에서 관찰 일부를 줄이고 40 call 이하만 골라 **전체 에피소드가 32,768 토큰 안**이다(인덱스 `max_context_tokens` 최대 32,733). 그 중앙값은 27,153/26,483, 16k 이하 비율은 2.9%/2.2%다(§3).

## 2. (A) 오염 grep (§1-5)

방법: ① 전체 열 읽기(가능한 셋)로 대회 저장소 행 수와 V4∪V2∪V3b id(`data/valset/valset_{v4,v2,v3b}.txt`, `<이름>_<번호>`) 일치, ② 표본 행의 텍스트에서 `(fastapi|textualize|psf|encode)__…-<번호>` 형식 일치와 valset id 문자열(`fastapi_11194` 형태) 검색, ③ 표본 텍스트의 대회 저장소 이름 언급 수. 같은 PR 번호는 ①②의 `<저장소>-<번호>`가 같은 것으로 센다(PR 번호와 이슈 번호가 다른 경우는 못 잡는다).

| 후보 | 대회 저장소 행 (전체 읽기) | valset id 일치 (전체) | 표본 valset 일치 / id 문자열 / 저장소 이름 언급 | 비고 |
|---|---|---|---|---|
| A1 Lego Real | httpx 51 (res 17+unres 34) | 0 | 0 / 0 / 6행 | 표본 1행이 httpx |
| A2 Lego Synth | httpx 10 | 0 | 0 / 0 / 1행 | |
| A3 Nebius OH | httpx 315 | 0 | 0 / 0 / 5행 | |
| A4 Hero | httpx 73 | 0 | 0 / 0 / 3행 | |
| A5 Zero | fastapi 59, httpx 539, rich 142 | **12행 / 4개 과제**: `Textualize__rich-3006, -3067, -3105, -3180` (rich는 valset V2 38개 중) | 0 / 0 / 0행 | 표본(160행)에는 안 걸렸으나 전체에는 있음 |
| A6 Nemotron-SWE-v1 | 확인 못 함 | 확인 못 함 | 0 / 0 / 1행 | |
| A8 CoderForge | httpx 236 | 0 | 0 / 0 / 0행 | |
| A9 Kwai | 0 | 0 | 0 / 0 / 0행 | |
| A10 Kimi | 확인 못 함 | 확인 못 함 | 0 / 0 / 0행 | |
| A11 R2E-SFT | 확인 못 함 | 확인 못 함 | 0 / 0 / 0행 | |
| A12 SWE-Dev | 확인 못 함 | 확인 못 함 | 0 / 0 / 1행(rft, rich) | |
| A13~A16 | 0 (A16·A15 전체), A13·A14 확인 못 함 | 0 | 0 / 0 / 0행 | |
| 키트 A/B/B2/native | 외부 B httpx 5, B2 httpx 6, 나머지 0 | 0 | — | 키트 노트는 "External A and B exclude public competition instance identities"라고 적었지만 B/B2에 httpx 행이 있다(공개 httpx 과제 id와는 안 겹침: valset에 httpx 과제 없음) |

원문 파일: `analysis/lora_v3_survey/sample_stats*.json`(후보별 `grep_*` 키), `joint_counts.json`, `lora_kit_index_stats.json`. `sample_stats.json`에는 hero·zero·nemo·smith 항목이 HTTP 오류 문자열로 남아 있다(재시도 결과는 `sample_stats_d.json`, `sample_stats_e.json`). 같은 키는 d·e 파일이 맞는 값이다.

## 3. 키트(`lora_index.csv`) 층별 측정 (내가 계산)

| 층 | 행 | 서로 다른 과제 | 서로 다른 저장소 | 대회 저장소 행 | valset id 일치 | tool_calls 중앙/p90/최대 | 최대 컨텍스트(키트 측정) 중앙/p90/최대 | ≤32,768 | ≤16,384 |
|---|---|---|---|---|---|---|---|---|---|
| native (resolved) | 103 | 55 | 52 | 0 | 0 | 15 / 25 / 31 | 13,490 / 15,539 / 19,827 | 100% | 97.1% |
| native_unresolved | 56 | 30 | 22 | 0 | 0 | 19 / 30 / 44 | 14,974 / 17,656 / 19,386 | 100% | 75.0% |
| external_A | 14 | 14 | 14 | 0 | 0 | 26 / 28 / 28 | 17,790 / 21,356 / 22,368 | 100% | 21.4% |
| external_B | 729 | 729 | 487 | 5 (encode/httpx) | 0 | 34 / 39 / 40 | 27,153 / 31,631 / 32,733 | 100%* | 2.9% |
| external_B2 | 824 | 473 | 352 | 6 (encode/httpx) | 0 | 35 / 39 / 40 | 26,483 / 31,573 / 32,725 | 100%* | 2.2% |

\* 키트 manifest와 일치(모두 32,768 이하라고 적음). 이 수치는 키트가 그들 템플릿으로 센 토큰이고 내가 다시 토큰화한 것이 아니다. 대회 저장소를 뺀 행: 외부 B 724, B2 818 (서로 다른 과제 724/469), native 103, 외부 A 14. 생성 모델 열은 native 전부 `gemma-4-31b-it-qat-w4a16-ct`, 외부 전부 `Qwen/Qwen3-Coder-480B-A35B-Instruct`.
키트 native 기록은 키트 저자가 대회 규칙의 Gemma 모델로 직접 만든 것이고, 이 카드는 그 데이터의 품질이나 약관을 평가하지 않았다. (참고) 우리 AGENTS.md §2의 "외부 데이터에 대회 저장소의 실제 이슈·PR이 들어 있으면 쓰기 전에 사용자에게 묻는다"는 B/B2의 httpx 11행에 해당할 수 있다.

## 4. (B) 사람이 쓴 이슈–정답 패치 쌍 (에이전트 궤적 아님)

측정: 행 수·대회 저장소·Python·F2P(FAIL_TO_PASS) 비어 있지 않은 비율·C1 겹침·valset 일치는 **전체 행**을 Range로 읽었다(패치 열이 50 MB 상한을 넘는 셋은 제외). 단일 파일 패치 비율은 `patch` 열을 읽은 셋(SWE-Gym, SWE-bench-extra)은 전체, 나머지는 표본 200행(`pairs_sample.json`)이다. 단일 파일 = 패치 안 `diff --git` 개수 1.
C1 = `analysis/c1_fix_pairs/selected_{train,eval}.txt`(학습 793 + 평가 207 = 1,000, 최종 검증 통과 학습 790 + 평가 206; 790·206의 개별 id 목록 파일은 못 찾아 선택 목록 1,000을 썼다). 겹침 = instance_id 일치.

| # | 데이터셋 | 라이선스 (원문) | 전체 행 | 대회 저장소 행 | **대회 저장소 뺀 Python 쌍** | 단일 파일 패치 | F2P 있음 | C1과 겹침 (1,000 / 학습 793) | valset id 일치 | 비고 |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 | `nebius/SWE-rebench` test | Hub `cc-by-4.0`. 카드(10/06): V2 카드와 같은 문구 "licensed under the Creative Commons Attribution 4.0 license. However, please respect the license of each specific repository…" | 21,336 | 62 (encode/httpx) | **21,274** | 54/200 = 27.0% (표본) | 21,274/21,274 | **1,000 / 793** (C1의 출처 그 자체) | 0 | 저장소 라이선스 열 `license_name`: MIT 8,864, Apache 4,970, BSD-3 3,656, BSD 806, None 532, … 상위 10개는 `pairs_stats.json`. Python 한정은 논문 초록 |
| B2 | `nebius/SWE-rebench-V2` | `cc-by-4.0` (+ 저장소별 라이선스 존중 문구, 10/06) | 32,079 (19개 언어) | 35 (rich 28, httpx 5, projectdiscovery/httpx 2는 다른 프로젝트) | **7,210** (Python 7,243 − 33) | 표본 46/200(전 언어 혼합, Python 45행만의 비율은 따로 못 구함) | 표본 200/200 | 0 / 0 | **8개: rich 2943, 3006, 3067, 3105, 3180, 3296, 3518, 3718** (rich 대회 저장소 행이라 이미 제외 대상) | 저장소 라이선스: MIT 1,912, Apache 1,854, `custom-check-github` 1,706, BSD-3 1,361 … |
| B3 | `SWE-Gym/SWE-Gym` | `mit` | 2,438 | 0 | **2,438** | 1,000/2,438 = 41.0% | 2,438/2,438 | 8 / 3 | 0 | |
| B4 | `SWE-Gym/SWE-Gym-Raw` | **Hub 라이선스 없음** | 64,689 | 215 (tiangolo/fastapi 포함) | 64,474 (instance_id 중복 2,648) | 111/200 = 55.5% (표본) | **표본 0/200** (테스트 정보 없는 원자료) | 102 / 71 | **4: rich 3006, 3067, 3105, 3180** | |
| B5 | `nebius/SWE-bench-extra` | `cc-by-4.0` | 6,376 | 16 (encode/httpx) | **6,360** | 2,212/6,360 = 34.8% | 6,360/6,360 | 329 / 268 | 0 | 저장소 라이선스: mit 3,234, apache-2.0 1,571, bsd-3-clause 1,189, … |
| B6 | `princeton-nlp/SWE-bench` train | **Hub 라이선스 없음** | 19,008 | 28 (tiangolo/fastapi) | 18,980 | 98/200 = 49.0% (표본) | **0/18,980** (train 분할의 FAIL_TO_PASS가 비어 있음) | 9 / 6 | 0 | |
| B7 | `SWE-bench/SWE-smith` | `mit` | 59,136 | 0 | 59,136 | 146/200 = 73.0% (표본) | 59,136/59,136 | 0 / 0 | 0 | **합성 버그**(`patch` = 버그 주입을 되돌리는 패치)이고 사람이 쓴 이슈–PR 쌍이 아님. 이슈문은 LLM이 생성 |
| B8 | `internlm/SWE-Fixer-Train-110K` | `mit` | 115,406 (datasets-server) | **확인 못 함**(jsonl 1.4 GB, Range 불가) | 확인 못 함 | 150/200 = 75.0% (표본) | 테스트 정보 없음 | 확인 못 함 | 확인 못 함 | 표본 200행만 봄. Zero 카드가 이 셋을 이슈 원천으로 쓰며 Zero 안에는 128,628행이 있음 |
| B9 | `R2E-Gym/R2E-Gym-Subset` | `apache-2.0` | (표본 안 봄) | 확인 못 함 | 확인 못 함 | — | — | — | — | 커밋에서 합성한 환경이고 `patch` 열이 없음(`parsed_commit_content`). 이 조사에서는 행 수·겹침을 안 쟀다 |

### 4-1. 완료 기준 2 (B)의 합계 — 사람이 쓴 쌍, 데이터 라이선스 OSI 또는 CC-BY, 대회 저장소 제외 Python, F2P가 있는 것

| 후보 | 수 |
|---|---|
| B1 SWE-rebench test | 21,274 |
| B2 SWE-rebench-V2 (Python) | 7,210 |
| B3 SWE-Gym | 2,438 |
| B5 SWE-bench-extra | 6,360 |
| **합계 (중복 제거 안 함)** | **37,282** |

- 서로 겹친다: B1·B5·B3·C1 사이 id 겹침이 위에 있다(예: B5와 C1 329). B1과 B2 사이, B1과 B5 사이 전체 겹침은 계산하지 않았다.
- 합에 넣지 않은 것: B7 59,136(합성), B4 64,474(Hub 라이선스 없음·F2P 없음), B6 18,980(Hub 라이선스 없음·F2P 비어 있음), B8 115,406(대회 저장소·겹침을 못 쟀고 F2P 없음), B9(미확인). B8을 포함한 "라이선스만 보면" 합은 37,282 + 115,406 = 152,688이나 B8의 대회 저장소 제외가 안 된 숫자다.
- 사람이 쓴 PR 패치라 해도 원천 저장소 라이선스는 제각각이다(B1: MIT/Apache/BSD가 대부분이나 `None` 532행, `Zope Public License 2.1` 176행, B2 `custom-check-github` 1,706행). 카드는 라이선스 판단을 하지 않았고 위 열만 보고한다.

### 4-2. (B) 오염 grep (§1-5)
- 전체 행의 instance_id를 `<저장소>-<번호>`로 valset(V4∪V2∪V3b, 대회 4개 저장소 이름)과 비교: B1 0, B3 0, B5 0, B6 0, B7 0, **B2 8(rich), B4 4(rich 3006, 3067, 3105, 3180)**. 모두 이미 "대회 저장소 행"으로 제외된 행이다.
- 같은 PR 번호: 위 비교가 곧 같은 저장소의 같은 번호 비교다. 이슈 번호와 PR 번호가 다른 경우, 이름이 바뀐 포크, 포크 저장소는 못 잡는다.
- 표본 텍스트 grep(저장소 이름·valset id 문자열)은 (B)에서는 하지 않았다(필드가 instance_id로 충분해서). 확인 못 함.

## 5. 확인하지 못한 항목
- A6 Nemotron-SWE-v1 / A7 Nemotron-SFT-SWE-v2: 대회 저장소 행 수, resolved, 전체 길이 분포(표본 A6만). datasets-server가 A7 생성 실패, 두 파일 모두 jsonl 10 GB 이상이라 Range 불가.
- A4/A5/A6/A8의 "성공 여부": Hero·Zero·Nemotron은 카드·열에 resolved 라벨이 없다. CoderForge는 reward=1만 있다고 카드가 설명하지만 라이선스 문구가 없다.
- A9 Kwai 교사 모델, A10 Kimi 교사 모델: 카드에 없다(A10은 repo 이름 추정).
- A10·A11·A12·A14 대회 저장소: instance_id 열이 없거나 비어 있다.
- 토큰 수: Gemma 토크나이저로 재지 않았다(문자 ÷ 4). 도구 스키마·chat template 오버헤드 제외. Gemma 토큰은 보통 더 크다고 가정할 근거는 없고, 이 카드는 측정하지 않았다.
- 서로 다른 이슈 수(A1, A2, A4, A5 등): A3(3,792)만 쟀다. Zero 118,092는 `instance_id` 고유값.
- 데이터셋 간 중복(이슈 id 교집합): 안 쟀다(B1 vs C1은 100%라는 정의상의 값).
- 토론 750713 본문, 대회 Code·Discussion의 다른 LoRA 데이터 언급: CLI로 못 읽음.
- 모델 약관 해석: 하지 않았다. 인용: Qwen3-Coder = Apache-2.0(10/06), Llama 3 / 3.1 / DeepSeek 모델 라이선스 / Kimi K2 modified MIT 원문 위 표와 `analysis/lora_v3_survey/tos/`.
- Gemma 모델 이용약관(키트 native 계층 데이터): 확인하지 않았다.

## 6. 재현
```
cd analysis/lora_v3_survey
python3 search_hub.py        # Hub 검색 → hub_search.json
python3 fetch_cards.py       # (A) 카드 메타·README → cards_meta.json, readme/
python3 pairs_meta.py        # (B) 카드 메타
python3 sample_stats.py <키…>  # (A) 표본 200행 통계 (SS_OUT=파일명 으로 출력 분리) → sample_stats*.json
python3 joint_counts.py openhands|kwai|zero   # (A) 전체 열 Range 집계 → joint_counts.json
python3 pairs_stats.py <키>    # (B) 전체 열 Range 집계 → pairs_stats.json  (PS_COLS=열,… 로 읽을 열 지정)
python3 pairs_sample.py <키…>  # (B) 표본 → pairs_sample.json
python3 native_check.py; python3 native_check2.py   # 대회 Data 탭·Kaggle 검색 → native_check*.json
python3 kit_index_stats.py   # 키트 lora_index.csv → lora_kit_index_stats.json
```
`kaggle_meta/dm/`에는 키트의 작은 메타 파일(`lora_index.csv` 420 KB 포함, CC BY 4.0)을, `readme/`에는 HF 카드 README 사본을, `tos/`에는 DeepSeek-V3·Kimi K2 모델 라이선스 사본을 뒀다. 받은 총 바이트는 `range_bytes_v3.jsonl`(gitignored `results/external_survey/range_bytes.jsonl`에도 일부)과 로그에 있다.
