# 외부 궤적·과제 데이터 조사 대조 (카드 A, t_ebaa65b0)

작성: coder-bot, 2026-10-06. GPU 0, 학습 없음, 데이터 파일 전체 다운로드 없음.
사용한 자료: HF Hub API, datasets-server(`/splits` `/size` `/statistics` `/rows`), 데이터셋 카드 README, 모델·약관 원문, 그리고 parquet 한두 열만 HTTP Range 요청으로 읽은 것(아래 §0).
`/filter`, `/search`는 20분 넘게 "index is loading"이라 쓰지 못했다(응답 코드는 `results/external_survey/` 안 JSON에 있다).
법률 판단은 하지 않았다. 약관은 원문 인용과 "제한 / 조건부 / 제한 없음" 표기까지만 했다.

## 0. 사고 기록과 읽기 방식 (필독)

- **4.1 GiB 사고(1차 시도).** `src/survey_columns.py`가 HfFileSystem으로 parquet 몇 열만 읽었는데 fsspec 블록 캐시·선읽기 때문에 네트워크로 약 4.1 GiB를 당겼다. 디스크 저장은 0이고 `~/.cache/huggingface`는 그대로이며, 알아챈 즉시 종료했다. 원인은 원격 파일 객체의 선읽기였다. 조치는 아래 Range 리더로 바꾼 것이다(reviewer-bot 승인, 2026-10-06).
- **Range 리더.** `src/survey/range_reader.py`는 `requests`로 HTTP `Range`만 쓴다. 꼬리 64 KiB를 받고, footer가 더 크면 모자란 앞부분만 받고, footer에서 열의 column chunk 오프셋을 계산해 그 범위만 받는다. pyarrow는 메모리에 있는 바이트를 해독하는 데만 쓴다. 받지 않은 구간을 읽으려 하면 예외가 난다.
- **상한을 코드로 강제.** 파일당 50 MB를 넘기게 계산되면 요청하지 않고 "미확인"으로 기록한다. 카드 누적 500 MB를 넘으면 중단한다. 응답이 206이 아니면 즉시 중단한다.
- **자체 검사.** `src/survey/selfcheck_range.py`로 `nebius/SWE-rebench` filtered parquet(33.9 MB 파일)를 읽었다. 계산한 바이트 248,887 = 실제 받은 바이트 248,887(16요청, 전부 206)로 **일치**했다. 처음 버전은 footer를 중복으로 받아 314,423이었다. 그 불일치를 고치고 다시 쟀다.
- **전체 읽기 결과.** 요청 4,275개, 응답 body 합계 **42,769,958 B(약 40.8 MiB)**, 206이 아닌 응답 0개. 한 번에 받은 가장 큰 응답은 4,523,790 B(rebench-V2 footer 앞부분)다. 파일 하나에 쓴 가장 큰 누적은 10.87 MB(rebench-V2 parquet 428.8 MB 중), 카드 하나의 가장 큰 누적은 16.4 MB(CoderForge 224개 파일)였다. 50 MB 초과로 "미확인" 처리된 파일은 0개다. 요청별 로그는 `results/external_survey/range_bytes.jsonl.gz`(원본 jsonl을 gzip, 1 MB 이하 규칙 때문)다. 중단됐던 첫 시도는 `range_bytes_run1_interrupted.jsonl`(424요청, 5.47 MB)이다.
- **대회 저장소 판정(reviewer-bot 추가 지시 반영).** 처음엔 정확 일치 4개 이름만 썼다. 지금은 "저장소 이름 끝부분(`/fastapi`, `/rich`, `/requests`, `/httpx`)을 소문자로 비교하거나, instance_id가 `<소유자>__<이름>-<번호>` 끝 형태(Lego Synthetic은 `<소유자>__<이름>.<8자리 해시>.…`)와 맞으면" 걸린다. 걸린 저장소 이름은 전부 `range_counts.json`의 `matched_repo_names`에 있고 §3에 옮겼다.
  - 오탐 주의: instance_id 안에 `__requests-`가 들어있기만 해도 걸리게 한 첫 규칙은 `requests-hawk`, `rich-click`, `fastapi-mail` 같은 이름까지 잡았다. 이름 끝 일치와 번호/해시 위치 고정으로 바로 고쳤다. 이미 센 5개 분할(Lego Real resolved/unresolved, Lego Synthetic, rebench test/filtered)도 새 규칙으로 다시 세어 `range_counts.json`을 덮어썼다. 옛 정확일치 결과(`repo_license_counts.json`)는 삭제했다.
  - 오래된 소유자명(`tiangolo/fastapi`, `willmcgugan/rich`, `kennethreitz/requests`)은 어느 데이터셋에서도 잡히지 않았다. 이름 끝 일치라 잡히는 구조인데 0건이었다.

## 1. 데이터셋 표 (9개 + 제외 3개)

공통 사실: 모든 "행 수·크기"는 datasets-server `/size`(원문 `results/external_survey/<id>.size.json`)다. 모든 라이선스는 HF Hub API `cardData.license`(`<id>.hub.json`)와 카드 README다. 카드 README는 `results/external_survey/readme/`에 있다. 원문 URL은 `https://huggingface.co/datasets/<id>`(README: `.../raw/main/README.md`), `https://datasets-server.huggingface.co/size?dataset=<id>`.

### 1-A. 후보 4개

| 항목 | SWE-Lego (Real / Synthetic) | SWE-Hero | Nebius openhands | CoderForge-Preview |
|---|---|---|---|---|
| HF id | `Lego-X/SWE-Lego-Real-Data`, `Lego-X/SWE-Lego-Synthetic-Data` | `nvidia/SWE-Hero-openhands-trajectories` | `nebius/SWE-rebench-openhands-trajectories` | `togethercomputer/CoderForge-Preview` |
| 데이터셋 라이선스 | Real·Synthetic 모두 `apache-2.0` | `cc-by-4.0` | `cc-by-4.0` | **Hub `cardData.license` 없음**(tags에 license 없음). README에 라이선스 문구 없음 → 미확인 |
| 궤적 만든 모델 | Qwen3-Coder-480B-A35B-Instruct | 같음 | 같음 | 같음(블로그 근거) |
| 그 모델 라이선스 | Apache-2.0 (§5) | 같음 | 같음 | 같음 |
| 원본 저장소 라이선스 분포 | Real: `license_name` 필드 있음, 값 38~49종(MIT·Apache·BSD 계열 위주, None 있음). Synthetic: 필드 없음 | `license` 필드: BSD-3-Clause 13,047, MIT 11,208, Apache-2.0 8,914, BSD-2-Clause 1,094, MIT-0 6 (전체 34,269행, Range로 집계) | 필드 없음(README: 저장소 라이선스는 SWE-rebench에서 가져옴) | `license` 필드: 전체 155,144행 집계. MIT 74,772, BSD-3-Clause 35,795, Apache-2.0 21,996, BSD-2-Clause 13,213, HPND 3,552, BSD 3,174, 기타(BSD-3-Clause AND MIT 909, MIT-CMU 565, ISC 383, MIT AND Apache-2.0 343, PSF-2.0 301, CC0-1.0 62, BSD-4-Clause 47, PostgreSQL 16, MIT-0 16) |
| 행 수 | Real 18,036(resolved 5,009 + unresolved 13,027), Synthetic 11,471(resolved 9,127 + unresolved 2,344) | 34,269 | 67,074 | 826,556 전체. `trajectories/filtered_reward1` 155,144, `SWE_Rebench` 77,169, `SWE_Smith` 148,001, `R2E_Gym` 32,964 (tokenized 설정은 별개) |
| 성공(resolved) 분할 | 있음: `resolved`/`unresolved` 분할 | 분할·필드 없음(카드는 성공 궤적만 쓴다고 하지 않음 → 성공 여부 **미확인**) | `resolved` 열: 1 = 32,161, 0 = 34,913 (Range로 전체 집계). 카드 표 "Successful Count 32,161"과 일치 | `reward` 열. `filtered_reward1` 분할은 reward=1.0만(155,144) |
| 크기(parquet MB) | Real 1,422.6(resolved 330.4 / unresolved 1,092.2), Synthetic 622.3(resolved 482.3 / unresolved 140.0) | 2,402.0 | 2,079.5 | 72,774.7 전체. filtered_reward1 8,174.6, SWE_Rebench 4,795.8 |

근거 인용(원문):
- Lego Real README: "The column named `messages` is collected using [Qwen/Qwen3-Coder-480B-A35B-Instruct] with OpenHands (v0.53.0) agent scaffolding" (`readme/Lego-X__SWE-Lego-Real-Data.README.md:16`). Synthetic도 같은 문장(`:20`).
- Hero README: "were synthesized using [Qwen3-Coder-480B-A35B-Instruct]" (`:58`), "We use MIT, Apache-2.0, BSD-2-Claude, and BSD-3-Clause licenses only." (`:65`, 원문의 "BSD-2-Claude" 오타 그대로).
- Hero 라이선스 문구: "This dataset is governed by the Creative Commons Attribution 4.0 International License (CC BY 4.0). Additional Information: MIT License, Apache 2.0 License, BSD 2 Clause License, and BSD 3 Clause License." (`:98-99`)
- Nebius openhands README: "collected using [Qwen/Qwen3-Coder-480B-A35B-Instruct] with OpenHands (v0.54.0) agent scaffolding." (`:14-15`)
- CoderForge 블로그(`https://www.together.ai/blog/coderforge-preview`, 전문은 `tos/coderforge_blog.md`): "We generate agent trajectories from three different task sources using Qwen3-Coder-480B and apply rejection sampling" 그리고 "We retain only trajectories from repositories under permissive open-source licenses". 즉 CoderForge는 **카드에 라이선스 표기가 없다**. 블로그 안 다른 문구로 데이터 사용 조건을 확인하지는 못했다(전문을 훑어 `licen` 포함 문장만 확인).

### 1-B. 제외 대상 3개

| 항목 | Nebius 구 (SWE-agent-trajectories) | SWE-Gym 궤적 | SWE-smith 궤적 |
|---|---|---|---|
| HF id | `nebius/SWE-agent-trajectories` | `SWE-Gym/OpenHands-SFT-Trajectories` | `SWE-bench/SWE-smith-trajectories` |
| 데이터셋 라이선스 | `cc-by-4.0` | `mit` | `mit` |
| 궤적 만든 모델 | `model_name` 열: swe-agent-llama-70b 74,792, llama-8b 4,053, llama-405b 1,191 (Range로 80,036행 전체 집계) | gpt-4o-2024-08-06, claude-3-5-sonnet-20241022 (논문 원문: "sampled from gpt-4o-2024-08-06 and claude-3-5-sonnet-20241022", arXiv 2412.21139) | `model` 열(tool 분할 24,100행 전체): claude-3-7-sonnet-20250219 17,715, claude-3-5-sonnet-20241022 5,751, gpt-4o-2024-08-06 634 |
| 모델 라이선스 | Llama(§5). 카드: "if you intend to use the outputs of these models, you must comply with the [Llama 3.1 License]" (`:94`) | OpenAI·Anthropic 약관(§5) | OpenAI·Anthropic 약관(§5) |
| 저장소 라이선스 분포 | 필드 없음(README: 라이선스는 `nebius/SWE-bench-extra`에 있음) | 필드 없음 | 필드 없음 |
| 행 수 | 80,036 | 491 | 76,002 전체(tool 24,100 / xml 26,076 / ticks 25,826) |
| 성공 분할 | `target` 열: True 13,389 / False 66,647 | 성공 궤적만(`train.success.oss`) | `resolved` 열(tool): True 9,427 / False 14,673 |
| 크기(MB) | 1,114.4 | 10.4 | 3,171.1 (tool 1,077.3) |

SWE-smith 카드: "Trajectories were generated by running SWE-agent + Claude 3.7 Sonnet on task instances from the SWE-smith dataset" (`readme/SWE-bench__SWE-smith-trajectories.README.md:68`). 같은 카드의 `model` 열에는 claude-3-5-sonnet과 gpt-4o도 있으므로 카드 문장과 열 값이 다르다(열 값이 더 넓다).
Nebius openhands 카드의 비교 표는 `nebius/SWE-agent-trajectories`의 "Bootstrapping Model"을 "Qwen2.5-72B-Instruct, Llama3-70B-Instruct"로 적고, 그 데이터셋 자체 카드는 "Llama 3.1 License"를 적는다. 어느 Llama 버전인지 문서끼리 어긋난다(§5).

### 1-C. SWE-rebench (V1 / V2)

| 항목 | SWE-rebench V1 | SWE-rebench V2 |
|---|---|---|
| HF id | `nebius/SWE-rebench` | `nebius/SWE-rebench-V2` |
| 데이터셋 라이선스 | `cc-by-4.0` (Hub API) | `cc-by-4.0` (Hub API, `LICENSE` 파일도 CC-BY-4.0 본문) |
| 행 수 | test 21,336 + filtered 6,542 = 27,878 | train 32,079 |
| 크기 | test 211.3 MB, filtered 33.9 MB | 428.8 MB |
| 분할 | test, filtered (resolved 개념 없음, 과제 데이터셋) | train 하나 |
| 저장소 라이선스 필드 | `license_name`(자유 문자열, test는 57종) | `license`(SPDX, 16종 + None) |

README 인용: V2 "The dataset is licensed under the Creative Commons Attribution 4.0 license. However, please respect the license of each specific repository on which a particular instance is based. To facilitate this, the license of each repository at the time of the commit is provided for every instance." (`readme/nebius__SWE-rebench-V2.README.md:207-208`)

## 2. 도구 호출 수 분포

도구 호출 수 정의: assistant 메시지 수와 같게 셌다. 표본 100행(10개 균등 오프셋 × 10행, `/rows`)에서 `메시지 수 = 2 × 도구 호출 수 + 1`이 Lego Real/Synthetic, Hero, Nebius openhands, CoderForge, Nebius 구에서 **100/100행 성립**했다(`toolcall_sample.json`). SWE-Gym은 10/100, SWE-smith는 98/100만 성립했다(§2-C).
따라서 `/statistics`가 주는 메시지 수 최소·중앙값·최대로 호출 수를 `(메시지−1)/2`로 환산했다(성립하는 데이터셋만). 표의 "전체"는 이 환산이다. p10·p90은 통계 API의 10칸 히스토그램을 선형 보간한 **근사**다(오차 큼). 환산 파일은 `toolcall_full_from_statistics.json`.

### 2-A. 환산 결과

| 데이터셋(분할) | 근거 | n | 최소 | p10 | 중앙값 | p90 | 최대 | ≤15회 | ≤25회 |
|---|---|---|---|---|---|---|---|---|---|
| SWE-Lego Real resolved | 전체(`/statistics`, partial=False) | 5,009 | 24 | ≈40 (근사) | 56 | ≈85 (근사) | 100 | 0 (최소 24) | 상한 57 이하(메시지 49·51개 구간 [49,65) 총 57행) |
| SWE-Lego Real unresolved | 전체 | 13,027 | 14 | ≈45 | 65 | ≈97 | 100 | 상한 4 이하(구간 [29,47) 4행) | 상한 4 이하 (구간 [29,47)에 메시지 51개 이하 모두 포함) → ≤25는 최대 4 |
| SWE-Lego Synthetic resolved | 전체 | 9,127 | 24 | ≈37 | 51 | ≈76 | 100 | 0 | 상한 159 이하(구간 [49,65) 159행) |
| SWE-Hero | **앞 22,500행만**(`/statistics` partial=True; 34,269행 중) | 22,500 | 24 | ≈42 | 59 | ≈85 | 100 | 0 | 상한 66 이하 |
| Nebius openhands | statistics API 500 오류(`resolved` 열 히스토그램 계산 실패) → **표본 100행** | 100 | 28 | 44 | 67.5 (평균 67.8) | 93 | 100 | 0/100 | 0/100 |
| CoderForge filtered_reward1 | statistics는 partial(앞 22,176행)·messages가 문자열이라 호출 수 못 구함 → **표본 100행** | 100 | 26 | 34 | 49 (평균 52.7) | 78 | 100 | 0/100 | 0/100 |

"≤25회 상한"은 정확한 개수가 아니다. 히스토그램 구간이 넓어서 그 구간 안 행 수까지만 말할 수 있다.

### 2-B. fable 수치와 대조

- fable: "SWE-Lego(전체 5,009)와 SWE-Hero(앞 22,500)의 도구 호출 수는 최소 약 24회, 중앙값 약 56~59회."
- 확인: Lego Real resolved 전체 5,009행 최소 **24**, 중앙값 **56**. Hero 앞 22,500행 최소 **24**, 중앙값 **59**. **일치.** (메시지 49·113·119개에서 환산.)
- Hero는 34,269행 중 22,500행(66%)만 통계 API가 계산했다. 나머지 11,769행은 미확인. Range 리더로 `trajectory` 열을 읽으면 파일당 50 MB를 넘어 "미확인"이 돼 하지 않았다.
- fable: "Nebius 궤적은 카드에 적힌 평균 64.3턴만 확인했다." 확인: 카드 표 "Turns Average Count 64.3, Max Count 100"(`readme/nebius__SWE-rebench-openhands-trajectories.README.md:30-31`). 표본 100행 평균 **67.8**, 중앙값 **67.5**, 최대 **100**. 평균 차이는 표본 오차(n=100) 안이라 판단 보류, 최대 100은 카드와 일치. 전체 분포는 구하지 못했다. 표본이 카드의 "Turns"와 같은 단위인지(assistant 메시지 수)도 카드에 정의가 없어 미확인.
- 불일치: 없음. 단 Lego **unresolved**는 최소 14로, fable이 말한 "최소 24"는 resolved 분할에만 맞는다.

### 2-C. 제외 대상(참고, 표본·환산)

| 데이터셋 | 근거 | n | 최소 | 중앙값 | p90 | 최대 | ≤15 | ≤25 |
|---|---|---|---|---|---|---|---|---|
| Nebius 구(SWE-agent) | 전체 메시지 수에서 환산(80,036) | 80,036 | 0.5(=1메시지, 의미 없음) | 17 | ≈62 | 408 | 표본 37/100 | 표본 58/100 |
| SWE-Gym SFT | 표본 100, 환산 안 맞음(메시지−2×호출 값이 1·3·5·7·9·19로 섞임) → 표본의 호출 수 직접 | 100 | 6 | 15 | 32 | 50 | 54/100 | 81/100 |
| SWE-smith(tool) | 표본 100(messages가 문자열이라 통계로는 못 구함) | 100 | 7 | 24 | 45 | 76 | 17/100 | 61/100 |

## 3. 대회 4개 저장소 포함 여부와 V2 겹침

판정 규칙은 §0. V2 47개는 `data/valset/valset_v2.txt`(fastapi 9, rich 38). 번호 겹침은 `data/valset/valset_v2.txt`의 `<이름>_<번호>`와, 데이터셋 instance_id 끝 `-<번호>`(저장소 이름 일치)를 비교했다. 전체 행을 Range로 읽은 것이다(표본 아님). 데이터 행 자체는 저장하지 않았고 개수만 `range_counts.json`에 남겼다.

| 데이터셋(분할) | 읽은 행 | fastapi | rich | requests | httpx | V2 겹침(47개 중) | 걸린 저장소 이름 |
|---|---|---|---|---|---|---|---|
| Lego Real resolved | 5,009 | 0 | 0 | 0 | 17 | 0 | `encode/httpx` |
| Lego Real unresolved | 13,027 | 0 | 0 | 0 | 34 | 0 | `encode/httpx` |
| Lego Synthetic resolved | 9,127 | 0 | 0 | 0 | 10 | 0(번호 없음, 합성) | `autocode07/encode__httpx.37df46a8`(합성 버그; 실제 이슈·PR 아님) |
| SWE-Hero | 34,269(전체) | 0 | 0 | 0 | 73 | 0 | `encode/httpx` |
| Nebius openhands | 67,074(전체) | 0 | 0 | 0 | 315 | 0 | `encode/httpx` |
| CoderForge filtered_reward1 | 155,144(전체, 7,146개 고유 instance) | 0 | 0 | 0 | 236 | 0 | `encode/httpx`(trajectory_id에서 소유자·이름 추출, `image` 열 교차확인도 236으로 일치) |
| SWE-rebench V1 test | 21,336 | 0 | 0 | 0 | 62 | 0 | `encode/httpx` |
| SWE-rebench V1 filtered | 6,542 | 0 | 0 | 0 | 25 | 0 | `encode/httpx` |
| SWE-rebench V2 train | 32,079 | 0 | **28** | 0 | 7 | **rich 7개** | `Textualize/rich` 28, `encode/httpx` 5, `projectdiscovery/httpx` 2(다른 프로젝트, 대회 httpx 아님) |
| Nebius 구 (제외 대상) | 80,036 | 0 | 0 | 0 | 0 | 0 | 없음 |
| SWE-smith tool (제외 대상) | 24,100 | 0 | 0 | 0 | 0 | 0 | 없음 |
| SWE-Gym SFT (제외 대상) | 491 | 미확인 | 미확인 | 미확인 | 미확인 | 미확인 | instance_id·repo 열 없음(`messages` 한 열). 논문은 "11 repos"라고만 적었고 목록은 확인 못 함 |

- **V2와 번호가 겹친 rich 7개**(모두 `Textualize/rich` 28행 중): rich-2943, 3006, 3067, 3105, 3180, 3518, 3718. V2 rich 38개 중 7개(18%), V2 47개 중 7개(15%)다. 이 데이터는 과제 데이터이지 궤적이 아니므로, V2 rich가 학습 과제에 들어 있다는 뜻이다. AGENTS.md §1-5(V2와 겹침 0)에 따라 rebench-V2를 과제·학습 소스로 쓸 때는 instance 단위로 이 7개를 제외해야 한다. 같은 PR·이슈 단위 겹침(번호만으로는 못 잡는 중복)은 확인하지 못했다.
- Lego/Hero/Nebius/CoderForge에 `encode/httpx` 행이 있다. 대회 httpx는 공개 129과제 중 1개(V2는 0개)라, V2 겹침 0은 구조적이다. 하지만 AGENTS.md §2("사용자 판단 필요")는 대회 저장소의 실제 이슈·PR이 들어 있으면 쓰기 전에 사용자에게 묻도록 한다. 이 httpx 행이 숨은 테스트(비공개 저장소 출처로 알려짐, §1-7)와 겹치는지는 알 수 없다.
- **놓침 가능성.** (1) instance_id가 `<소유자>__<이름>-<번호>`나 해시 형태가 아닌 데이터셋이 있다면 못 잡는다. Hero·Nebius·CoderForge·Lego는 그 형태를 확인했다. (2) 포크나 이름이 바뀐 저장소는 이름 끝이 다르면 못 잡는다. (3) CoderForge는 repo 열이 없어 trajectory_id 파싱에 의존한다.

## 4. SWE-rebench 세부

### 4-1. 저장소 라이선스별 과제 수

라이선스 값이 자유 문자열이라(V1: test 57종) 가장 흔한 세 가지만 이름 그대로 묶었다. 변형 표기("BSD-3-Clause", "BSD 3-Clause", "New BSD License" 등)는 "기타"에 들어간다.

| | MIT | Apache-2.0 | BSD-3 (정확히 `BSD 3-Clause "New" or "Revised" License`) | 기타·None | 합계 |
|---|---|---|---|---|---|
| V1 test 전체 | 8,874 | 4,970 | 3,815 | 3,677 | 21,336 |
| V1 test, 대회 4개 저장소 제외 | 8,874 | 4,970 | 3,753 | 3,677 | 21,274 (httpx 62 제외) |
| V2 전체(모든 언어) 라이선스 | MIT 13,117, Apache-2.0 10,407, custom-check-github 5,038, BSD-3-Clause 2,175, BSD-2-Clause 357, None 348, MIT-0 206, ISC 206, CC0-1.0 100, AGPL-3.0 54, Unlicense 42, NCSA 8, BSL-1.0 7, GPL-3.0 5, AFL-3.0 5, PostgreSQL 3, ECL-2.0 1 | | | | 32,079 |
| V2 Python만(7,243) | 1,940 | 1,854 | 1,366 (SPDX `BSD-3-Clause`) | 2,083 | 7,243 |
| V2 Python, 대회 저장소 제외 | 1,912 | 1,854 | 1,361 | 2,083 | 7,210 (rich 28, httpx 5 제외) |

(V1 test: `MIT License`와 `MIT`를 둘 다 MIT로 묶으면 8,874다. 라이선스 이름 변형을 더 묶으면 BSD-3와 "기타"가 바뀐다. 값 변형은 `rebench_v1_license.json`의 `license_all` 전체 목록에 있다. 다른 Python 외 언어는 V2에 19개 있다: go 6,144, ts 4,204, js 4,138, rust 3,123 등.)

**fable 수치 "MIT·Apache-2.0·BSD-3 저장소 과제 17,552개"와 대조.**
- V1 test에서 위 세 가지를 이름 그대로 더하면 8,874 + 4,970 + 3,815 = **17,659**다(대회 4개 저장소 제외 시 8,874 + 4,970 + 3,753 = **17,597**). fable의 17,552와 **정확히 일치하는 조합은 찾지 못했다.** 차이는 17,659 − 17,552 = **107**(대회 저장소 제외 기준 17,597 − 17,552 = **45**)이다.
- 17,552가 V1 test의 어느 묶음에서 나왔는지, 다른 분할(filtered 6,542 등)·다른 라이선스 표기를 포함한 것인지 **미확인**이다. 같은 계산을 V1 filtered에 하면 MIT 3,179 + Apache 1,484 + BSD-3 1,094 = 5,757이다.
- 대회 4개 저장소를 뺀 수: V1 test에서 62행(전부 `encode/httpx`, BSD-3), V2 Python에서 33행(rich 28 + httpx 5). 17,552와 이 숫자들의 차이를 "대회 저장소를 빼면 줄어든다"로 설명할 수는 없다. 빠지는 수가 62 이하라서다.
- 결론: 17,552는 **재현하지 못했다.** 이 숫자를 쓰려면 fable에게 어느 분할·어떤 라이선스 문자열 묶음인지 물어야 한다.

### 4-2. 과제 하나에 들어 있는 필드

- **V1** (`/statistics` test 열 목록): `FAIL_TO_FAIL, FAIL_TO_PASS, PASS_TO_FAIL, PASS_TO_PASS, base_commit, created_at, docker_image, environment, environment_setup_commit, hints_text, image_name, instance_id, license_name, patch, problem_statement, repo, requirements, test_patch, version` (19개). 환경 이미지 이름 `image_name`·`docker_image`가 있다.
- **V2** (카드 features와 `/statistics`): `FAIL_TO_PASS, PASS_TO_PASS, base_commit, created_at, image_name, install_config(struct, docker_specs 등 중첩), instance_id, interface, language, license, patch, pr_description, problem_statement, repo, test_patch` (카드 `dataset_info`에 16열). 다언어이고 `interface`, `pr_description`이 V1에 없는 필드다.
- 두 버전 모두 `problem_statement`, `patch`, `test_patch`, 환경 이미지 이름이 있다.

### 4-3. Python 과제 수
- V1: 별도 `language` 필드가 없다. 카드 README(`readme/nebius__SWE-rebench.README.md`)는 `python`이라는 이름이 코드 예제와 yaml에만 나오며, Python 한정이라고 적은 문장은 확인하지 못했다. 다른 언어 저장소가 섞였는지도 필드로는 못 본다.
- V2: `language == python` **7,243**행(전체 32,079의 22.6%).

## 5. 교사 모델 약관 원문 대조

원문 사본은 `results/external_survey/tos/`에 있다. 판정은 문언만 본 것이다. 그 약관이 우리의 사용(Gemma LoRA 학습)에 실제로 적용되는지는 판단하지 않았다.

### Qwen3-Coder-480B-A35B-Instruct
- 원문: HF API `https://huggingface.co/api/models/Qwen/Qwen3-Coder-480B-A35B-Instruct` → `"license":"apache-2.0"`. `LICENSE` 파일(`https://huggingface.co/Qwen/Qwen3-Coder-480B-A35B-Instruct/raw/main/LICENSE`) 첫 줄이 "Apache License". 사본: `tos/qwen3coder.model_api.json`, `tos/qwen3coder.LICENSE`.
- 판정: **제한 없음**(Apache-2.0 본문 기준). 출력물 활용 제한 문구를 별도로 찾지 못했다.

### Llama 계열
Nebius 구 카드가 지목한 버전은 "Llama 3.1 License"(`readme/nebius__SWE-agent-trajectories.README.md:94`)다. 다른 카드의 비교표는 같은 데이터셋의 교사를 "Qwen2.5-72B-Instruct, Llama3-70B-Instruct"라고 적는다. 데이터의 `model_name`은 `swe-agent-llama-8b/70b/405b`로만 나온다. 어느 버전인지는 **미확인**이라 두 버전을 모두 인용한다.

- Llama 3.1 (`https://raw.githubusercontent.com/meta-llama/llama-models/main/models/llama3_1/LICENSE`, `tos/llama3_1.LICENSE`):
  > "If you use the Llama Materials or any outputs or results of the Llama Materials to create, train, fine tune, or otherwise improve an AI model, which is distributed or made available, you shall also include “Llama” at the beginning of any such AI model name."
  > "prominently display “Built with Llama” on a related website, user interface, blogpost, about page, or product documentation."
  > 700M MAU 초과 시 Meta 별도 허가(§2).
  - 판정: **조건부**(결과 모델 이름 앞에 "Llama", "Built with Llama" 표기, 라이선스 사본·고지 포함, 허용사용정책 준수). 타 LLM 개선 금지 문구는 이 버전 본문에서 확인하지 못했다(`grep` 결과 없음).
- Llama 3 (`.../models/llama3/LICENSE`, `tos/llama3.LICENSE`):
  > "You will not use the Llama Materials or any output or results of the Llama Materials to improve any other large language model (excluding Meta Llama 3 or derivative works thereof)."
  - 판정: **제한**.
- 기술한 어긋남: Nebius 구 카드(3.1) vs 교사 표기(Llama3). 데이터셋 카드가 지목한 버전은 3.1(조건부)이다. 교사가 실제로 Llama 3였다면 제한이다.

### OpenAI Services Agreement §3.3
- 원문: `https://openai.com/policies/services-agreement/`(Updated December 1, 2025), 사본 `tos/openai_services_agreement.md` 34행:
  > "3.3. Restrictions. Customer will not, and will not permit End Users to: … (e) except for a Permitted Exception, use Output to develop artificial intelligence models that compete with OpenAI’s products and services; …"
  - "Permitted Exception" 정의(같은 사본 210행): "(a) develop artificial intelligence models primarily intended to categorize, classify, or organize data (e.g., embeddings or classifiers), if these models are not distributed or made commercially available to third parties; and (b) fine tune or customize models provided as part of OpenAI’s fine-tuning or other Services …"
  - 판정: **제한**(예외 두 가지 있음). 해당 데이터: SWE-Gym SFT(gpt-4o 일부), SWE-smith(`model`열 gpt-4o 634행).

### Anthropic Commercial Terms D.4
- 원문: `https://www.anthropic.com/legal/commercial-terms`(Effective June 17, 2025), 사본 `tos/anthropic_commercial_terms.md` 35행:
  > "D.4. **Use Restrictions.** Customer may not and must not attempt to (a) access the Services to build a competing product or service, including to train competing AI models or resell the Services except as expressly approved by Anthropic; (b) reverse engineer or duplicate the Services; or (c) support any third party’s attempt at any of the conduct restricted in this sentence."
  - 판정: **제한**. 해당 데이터: SWE-smith(`model`열 claude-3-7 17,715 + claude-3-5 5,751), SWE-Gym SFT(claude-3.5 일부).
  - 주의: 이 약관은 "Customer"(서비스 계약 당사자)에게 적용된다. 데이터셋 제3자 이용자에게 어떻게 미치는지는 판단하지 않았다.

## 6. 기준 점검 (카드 완료 기준)

1. **표 8행 + 제외 3**: 채움(§1). 칸마다 출처 URL 또는 파일 경로·줄 번호가 있고, 못 구한 칸은 "미확인 + 이유"다. 미확인: CoderForge 데이터셋 라이선스, Hero 성공 여부, SWE-Gym SFT 저장소 정보, Llama 교사 버전, V1의 Python 한정 여부.
2. **도구 호출 분포 4개 이상**: 6개 후보 분할(Lego Real resolved/unresolved, Lego Synthetic, Hero, Nebius openhands 표본, CoderForge 표본)과 제외 3개. 전체·표본·n 표기(§2). fable 수치(최소 24, 중앙값 56~59)는 **일치**, Nebius 64.3은 표본 평균 67.8로 근접(전체 미확인), 불일치 없음.
3. **대회 4개 저장소 행 수 + V2 겹침**: 데이터셋마다(§3). V2 겹침이 있는 곳은 **SWE-rebench V2의 rich 7개** 하나다.
4. **SWE-rebench 라이선스별 수**: §4-1. fable의 17,552는 **재현 못 함**(V1 test 대회 저장소 제외 시 17,597, 차 45).
5. `git status --short` 빈 출력 + 해시: 커밋 후 보고에 적는다(이 문서에는 해시를 넣을 수 없다).

## 7. 4.1 GiB 사고 한 줄 요약

원인: HfFileSystem 원격 파일 객체의 블록 캐시·선읽기. 조치: 원격 파일 객체 금지, `requests`의 Range만 써서 계산 바이트 = 실제 바이트임을 검증하고 파일당 50 MB·카드당 500 MB 상한을 코드로 강제. 디스크 영향 없음(`~/.cache/huggingface` 불변). 전체 재조사 후 총 받은 양 약 40.8 MiB.

## 8. 파일 목록

- 스크립트(커밋): `src/survey/range_reader.py`, `run_card.py`, `rebench_v1_license.py`, `rebench_license_groups.py`, `selfcheck_range.py`, `run_all.sh`, `run_extra.sh`, `src/survey/api/*`(API 호출용 일회성 스크립트 모음. `survey_repo_counts_DEPRECATED.py`는 정확일치·/filter 의존이라 쓰지 말 것).
- 결과(`results/external_survey/`, `.gitignore`가 `results/`를 막아 커밋에는 포함되지 않음): API 응답 JSON, `range_counts.json`, `range_bytes.jsonl.gz`, `toolcall_sample.json`, `toolcall_full_from_statistics.json`, `rebench_*.json`, `tos/`, `readme/`.
- 삭제·이동: `src/survey_columns.py`(HfFileSystem 판), `src/_tmp_inspect_schema.py`는 작업 폴더 밖 scratch로 옮겼다(C3).
