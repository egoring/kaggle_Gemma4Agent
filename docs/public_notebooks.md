# 공개 노트북·번들 조사 (Phase 0, 2026-10-02)

방법: `kaggle kernels list --competition gemma-4-developer-agent --sort-by voteCount --page-size 40 --csv` (analysis/kernels_list.csv, 40개) 상위 16개 + 필수 4개(상위 16에 모두 포함) = **17개**를 `kaggle kernels pull <ref> -p external_notebooks/<owner>__<slug> -m`으로 받아(`src/pull_kernels.py`) 코드/본문에서 직접 확인했다. 노트북→텍스트 덤프는 `analysis/dump_notebooks.py`, 항목 스캔은 `analysis/scan_notebooks.py`(출력 `analysis/notebook_scan.txt`). 아래 "라이선스"는 모든 노트북의 `kernel-metadata.json`에 license 필드가 없어 "메타 미표기"다(본문 표기는 별도 기재). 대회 Rules 6.b는 공유 코드를 OSI 오픈소스 라이선스로 본다고 규정(대회 규정, 노트북 개별 표기 아님).

LB 점수 표기: 출처는 (본문)=노트북 본문/제목 텍스트, (출력)=셀 출력. 점수가 없으면 "미확인".

## 필수 4개 상세

### 1. ryanholbrook/getting-started-gemma-4-developer-agent (공식 스타터, 543표)
- LB 점수: 미확인 (노트북에 점수 없음).
- 번들 구조: official `sample_submission` 그대로(코더 `swe_baseline_agent` + 서브에이전트 `code_analyzer_agent`, tools 9개 + agent_tool, adapters main_lora/tool_lora, eval_config.yaml). 노트북이 `configs/sampling.yaml`만 덮어씀(코드 셀 L81-90).
- sampling(덮어쓴 값): temperature 0.2, top_p 0.95, max_output_tokens 16384, thinking_budget 4096, include_thoughts true.
- eval_config: 샘플 파일 값 timeout_seconds 60 / max_tool_calls 10 / max_time_minutes 1 / max_turns 50 (data/raw/sample_submission/eval_config.yaml). 노트북 코드는 없을 때 기본값 timeout 300, tool_calls 100, time 60분(L238-240).
- 어댑터: sample의 main_lora/tool_lora 사용. (rank/가중치는 다른 노트북 zhukov가 "every lora_B weight is zero → no-op"이라 주장 — 본 카드에서 직접 검증하지 않음, 미확인)
- 도구: run_command, read_file, edit_file, write_file, get_status, submit_patch, get_code_neighbors, search_similar_code, get_code_subgraph + agent_tool. 라이선스: 메타 미표기.

### 2. romanrozen/gemma-eda-baseline-for-a-start-lb-top-1 (186표)
- LB 점수: 제목에 "LB TOP 1"만 있고 숫자 없음 → 숫자는 **다른 노트북이 인용**: zhukov 노트북 표 "GEMMA: EDA, Baseline for a start by romanrozen | 0.12"(본문), matterhorn3838 "public 0.12 / copy 0.15"(본문). 해당 노트북 자체에는 숫자 미확인.
- 번들 구조: 코더(`swe_coder`) + 읽기전용 `code_analyzer` 서브에이전트(analyzer+coder, 기본 CFG). skills 없음, adapters 없음. `eval_config.yaml` 없음(번들이 5개 파일).
- sampling: temperature 0.2, top_p 0.95, top_k 40, max_output_tokens 8192, thinking_budget 4096, include_thoughts false (CFG 코드 L47-55 + SAMPLING_YAML L1431-).
- eval_config: 없음(스코어러 기본값).
- 도구: 코더 run_command, read_file, edit_file, write_file, get_status, submit_patch + agent_tool(code_analyzer). 분석기 run_command, read_file, search_similar_code, get_code_neighbors, get_code_subgraph (코드 L1480- 로직; AVAILABLE_TOOLS는 9개 전부가 기본).
- 라이선스: 메타·본문 표기 없음 → 미표기.

### 3. lucifer19/black-cat-swe-agent-pack-instinct (97표)
- LB 점수(본문 표, Cell 0): v2 0.06 / v5 0.08 / v6 0.10(두 번) / Lab-Tuned·v8 0.06·0.05 / **v10 "The public top bundle, file for file" 0.12** / v11 pending.
- 번들(셀 5): `ANCHOR`(=v10, 0.12), `CHALLENGER`(=v11: ANCHOR + repo-scout skill + eval_config.yaml 10분/250턴/100호출/300초), `FALLBACK`(v6, 0.10 두 번). ANCHOR는 5파일: agent.yaml, configs/sampling.yaml, prompts/analyzer.md, prompts/system.md, sub_agents/code_analyzer.yaml. eval_config 없음, skills 없음, adapters 없음. sampling = ANCHOR는 romanrozen과 동일(아래 비교표).
- 셀 7 `package()` = 결정적 zip(정렬, 1980-01-01, DEFLATED, create_system=3, 0o644). 셀 5 `ANCHOR_SHA256 = f3534769cd8c7761b8ae83722b0f2fd381c0349587a10e84bd63e0554a4a7aa4`.
- 위험 서술(Cell 8): "Public-leaderboard noise is about ±0.03 for an identical bundle." 승급 규칙: "keep v11 only if it beats 0.12".
- 라이선스: 표기 없음 → 미표기.

### 4. dariushafshar/gemma-4-lb-58-tasks-bronze-is-a-124-team-tie (5표)
- 번들 없음(리더보드 통계 분석 노트북). LB 점수: 해당 없음. 본문: 공개 과제 수를 58로 추정, "One submission's binomial standard deviation at the bronze cut is 2.32"(L19) 등 → 1~2과제 차이는 잡음. Rules 2.2a 인용("You may submit a maximum of one (1) Submission per day.", L134).
- 라이선스: 표기 없음.

## 나머지 13개 (요약표; 확인한 것만)

| ref | 표 | LB 점수(출처) | 구조/설정(스캔 확인분) | 비고 |
|---|---|---|---|---|
| zhukovoleksiy/gemma-4-walkthrough-first-submission | 65 | v2 0.10, 스타터 무수정 error, 스타터+3수정 0.00, v3 12시간 초과 error (본문 L24-28, 표 L255) | 자체 번들 코더+분석기(sub-agent), sampling temp 0.2/top_p 0.95/max_out 8192/thinking 4096, eval_config: max_time 4분, max_turns 80, timeout 120 | 1일 1회·tasks 순차 실행·LoRA 가중치 0 주장 등 유용한 사실 다수 |
| nursrijan/gemma-4-swe-agent-complete-eda-adk-starter-kit | 44 | 미확인 | sampling temp 0.2/max_out 16384/thinking 4096 | EDA+스타터 |
| mizeroluckygall/pathfinder-gemma-4-agent-eda-baseline | 35 | 미확인(본문에서 베이스라인 0.12를 인용만) | romanrozen 프롬프트 + 규칙 추가 | |
| manuelgagofernandez/google-the-gemma-4-developer-agent-competition | 31 | 미확인 | .py 노트북, 상세 미확인 | |
| prvsiyan/gemma-and-the-shape-of-doubt | 24 | 0.08 (본문 L10, 제출 56528080 COMPLETE) | sampling temp 1.0/max_out 2048/thinking 2048, eval 5분/45호출/80턴/60초, skills/repo-lens 포함 | 본문 Apache-2.0 표기(L1121, 본인 코드) |
| haideptry/gemma-develop-first-try | 23 | "0.12 LB Anchor" 문구(본문 L9) — 자기 점수인지 미확인 | romanrozen 번들 + adapters(main_lora/tool_lora) + eval_config 5분/15호출/60초, skills 금지 assert | |
| leoprovorov/gemma-4-the-complete-guide-expanded | 21 | 미확인 | 73줄, 설정 미확인 | |
| nihilisticneuralnet/0-10-gemma-4-developer-agent-submission | 20 | 0.10 (제목 "[0.10]", `previous_user_reported_score`: 0.10 L542) | sampling temp 0.15/max_out 8192, eval 4.5분/40호출/100턴/60초 | |
| avikdas567/dual-space-spectral-graph-swe-agent-for-gemma-4 | 19 | 미확인 | sampling 16384/4096, eval 30분/50호출/500턴/300초, skills/repo_navigation, 어댑터 lora_B를 zeros로 생성(L1762) | |
| matterhorn3838/gemma-4-superagent | 16 | romanrozen 번들 "0.12", 사본 0.15, Black Cat 0.10×2 인용(본문 L17,47,58) | top_bundle 기본, eval 5분/40호출/100턴/120초 | "same top bundle scored 0.12 and 0.15" → 잡음 ~0.03 |
| avikdas567/gemma-4-ast-graph-augmented-swe-multi-agent-system | 16 | 미확인(0.17은 zip MiB 크기) | eval 20분/50호출/100턴/300초 | |
| osama133/gemma-4-dev-agent-task-anatomy-survival-kit | 15 | 미확인 | 설정 미확인 | |
| proamari/anatomy-of-a-fix | 15 | 미확인 | sampling 0.2/8192/4096 | |

(표의 "미확인"은 해당 항목을 스캔에서 찾지 못했다는 뜻이며 "없다"는 뜻이 아니다.)

## 공개 최고 번들 식별 (romanrozen vs Black Cat ANCHOR)

- Black Cat 노트북 본문: v10 "The public top bundle, file for file → 0.12", 그리고 "Thank you to **romanrozen** for the bundle v10 and v11 build on".
- 점수의 근거는 **Black Cat 본문**(0.12)이며, romanrozen 노트북 자체에는 점수 숫자가 없다(제3자 노트북 인용만 있음).
- 비교 방법: `src/extract_anchor.py`가 Black Cat 셀 5의 `ANCHOR`를 `external_notebooks/bundles/blackcat_anchor_v10/`에 저장. `src/rebuild_rozen.py`가 romanrozen 노트북의 CFG 셀(기본값)과 프롬프트 빌더 셀을 실행하고 번들 작성 로직(L1480-1520)을 그대로 따라 `external_notebooks/bundles/romanrozen_top/`을 재생성(기본: analyzer+coder, 9개 도구 전부, !include 스타일, 모델 alias는 sample의 `gemma-4-31b-it-qat-w4a16-ct`). 주의: romanrozen의 실제 Kaggle 실행 출력물이 아니라 그 노트북 코드로 재생성한 것이다.

| 파일 | 크기(B) | romanrozen 재생성 sha256 | Black Cat ANCHOR sha256 | 결과 |
|---|---|---|---|---|
| agent.yaml | 444 | c8f4305df8091c67… | c8f4305df8091c67… | 같음 |
| configs/sampling.yaml | 130 | ac857a0e8f76e01b… | ac857a0e8f76e01b… | 같음 |
| prompts/analyzer.md | 1111 | 771480aba97ca671… | 771480aba97ca671… | 같음 |
| prompts/system.md | 2517 | 22b6a11eeed24a5f… | 22b6a11eeed24a5f… | 같음 |
| sub_agents/code_analyzer.yaml | 375 | 07530d7f65c9654c… | 07530d7f65c9654c… | 같음 |

(전체 64자 해시: `analysis/rozen_vs_anchor_sha256.json`.) 5개 모두 같음. 즉 ANCHOR(0.12 근거)는 romanrozen 노트북이 만드는 번들과 파일 단위로 일치한다. 단 zip 수준 sha256은 romanrozen 쪽 실제 zip을 확보하지 못해 비교하지 않았다.

## 공통 레시피 (추측 포함 표시)
1. 코더 + 읽기전용 code_analyzer(agent_tool, skip_summarization) 2-에이전트, 짧고 일반적인 프롬프트(0.12 번들 시스템 프롬프트 2.5 KB). 상위권 다수가 이 구조.
2. sampling: temperature 0.2, top_p 0.95, max_output_tokens 8192, thinking_budget 4096. (스타터는 16384; 입력+출력이 32768을 넘으면 태스크 패치가 버려진다는 zhukov 주장 — 미검증)
3. 0.12 번들은 `eval_config.yaml`·skills·adapters가 없다(하네스 기본 예산). 반면 Black Cat v8처럼 규칙을 길게 추가한 프롬프트는 0.05~0.06으로 하락했다고 본인이 보고(본문 표).
4. 같은 번들이 0.12와 0.15로 나왔다는 보고(matterhorn L58) → 점수 잡음 약 ±0.03, 공개 LB로 1~2과제 차이 판정 불가(추측 아님, 인용).
5. 어댑터는 있으면 vLLM이 LoRA 8슬롯(rank 128)을 켜 KV 캐시가 줄어든다(zhukov 본문 L9, 미검증).
