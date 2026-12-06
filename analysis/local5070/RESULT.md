# 5070 Ti 로컬 선별 1·2단계 결과 (카드 t_15c8405d) — **비교 불가(§1-2), 선별용. 판정·LB·개선 주장에 쓰지 않는다.**

## 구성
- 모델: unsloth/gemma-4-31B-it-GGUF `gemma-4-31B-it-UD-IQ3_XXS.gguf`, 11,837,782,976 B, sha256 beb8b6e6…39b8(HF LFS oid와 일치), Apache-2.0. knee-gpu `~/local5070/models/`.
- 서버: llama.cpp b12441 CUDA 12.8 프리빌드, `start_server.sh --temp 1.0 --top-p 0.95 --top-k 64 --min-p 0 --reasoning-budget 4096 -cram 1024` (+ 스크립트 기본 `-ngl 99 -c 24576 -np 1 --jinja --chat-template-kwargs {"enable_thinking":true}`), KV f16. 포트 8080(localhost), Mac은 `ssh -N -L 18080:localhost:8080 knee-gpu`. 하네스는 `analysis/local5070/logproxy.py`(11520→18080)를 거친다.
- /props 기본 생성 설정: `out/props_final.json` (temperature 1.0, top_k 64, top_p 0.95, min_p 0, penalty 없음, n_ctx 24576).
- 하네스 요청에는 temperature·top_p·max_completion_tokens·chat_template_kwargs·thinking_token_budget이 실린다(프록시 기록). 요약(압축) 요청에는 샘플링 값이 없다.
- 번들 v36_nograph(zip 2143ef59…a0f7), eval_config 그대로(28회·8분), 실행 회차 과제당 아래 표 참조. GPU 메모리 최대 14,881 MiB / 16,303 MiB(모델+KV 24,576). 호스트 RAM: llama-server RSS 최대 약 15.3 GB / 16 GB.

## 서버 옵션 시행착오 (기록)
1. 기본: 요청 간 prefix 재사용에서도 ~50토큰 증분에 6~9초 prefill(SWA 재계산 추정). `--swa-full -ctk/-ctv q8_0`은 VRAM 15.9 GB로 스필(1 tok/s) → 폐기. `-cms 256 -ctxcp 64`는 효과 없고 호스트 RAM 폭증 → llama-server OOM kill(stage2a에서 3과제 0호출). `-cram 1024`로 재기동.
2. 사고 상한: `--reasoning-budget 4096`·`thinking_token_budget` 은 **시험되지 않았다**(사고가 4096토큰을 넘은 턴 0개; 8192 length 턴은 도구 인수 안 폭주, 아래 2단계 참조).

## 1단계 (rich_3905, rich_3454; 공개 과제, V4∪V2∪V3b 안이지만 reviewer 지정)
`results/stage1c`(최종 서버 옵션 근처), `results/stage1`(초기 옵션) 각 2과제. 
- (a) 파싱 오류 0/0 (두 실행 모두).
- 참고: `runs/stage1b`는 2요청 뒤 중단한 시도(swa-full 시험 중 중단, 시행착오 1 참조)이며 집계에 넣지 않았다.
- (b) 사고 있는 응답 100%(27/27, stage1), 도구 호출 턴 중 사고 없음 0.
- (c) 4과제 실행 모두 8분 안에 submit_patch까지 종료(wall 113~209 s). 압축(요약) 요청 관측: stage1 1건(rich_3454, 프롬프트 14.6k).
- (d) 생성 속도 중앙값 ≈ 43 tok/s(서버 timings), 요청당 지연 중앙값 ≈ 10 s, 에이전트 시간당 토큰(하네스 지표) 14~26 tok/s, GPU 최대 14,877 MiB.
- 1단계 판정: 연결 확인 통과(첫 옵션에서 통과, 추가 시도 없음).

## 2단계 (사전 등록: 7과제, v36_nograph, 채점 `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`)
| 과제 | Kaggle 평균 에이전트 s / 호출 | 1회차(A) | 2회차(B=stage2c) |
|---|---|---|---|
| rich_3006 | 148 / 18.5 | 해결 (203 s, 14도구) | 해결 (286 s, 19) |
| rich_3905 | 119 / 16.1 | 해결 (133 s, 11) | 해결 (196 s, 19) |
| rich_3718 | 196 / 18.1 | 해결 (188 s, 12) | 해결 (227 s, 13) |
| rich_4077 | 226 / 17.0 | 해결 (269 s, 16) [stage2b] | 해결 (266 s, 20) |
| fastapi_14463 | 172 / 18.2 | **미해결**: 도구 루프·형식 오류 (JSONDecodeError 종료, 253 s, 4호출, 8192토큰 length 턴 1) [2b] | 해결 (169 s, 14) |
| rich_3454 | 277 / 17.0 | 해결 (138 s, 12) [2b] | 해결 (160 s, 12) |
| rich_3882 | 243 / 17.5 | **미해결**: 도구 루프·형식 오류 (JSONDecodeError 종료, 빈 패치, 219 s, 4호출, 8192토큰 length 턴 1) [2b] | **미해결**: (시간·예산 초과) |
| 합계 | | **5/7** | **6/7** |

- 1회차는 stage2a(서버 OOM으로 rich_4077 후반·fastapi_14463·rich_3454·rich_3882가 무효)와 stage2b(그 4과제 재실행)를 합쳤다. rich_3006·3905·3718은 stage2a 값. 무효 처리 근거: stage2a 해당 4과제의 프록시 요청 0건(서버 사망), 사전 등록 "과제별 1회"에서 인프라 실패는 재실행으로 본다. 원자료는 모두 `results/`에 둔다.
- 5/7이므로 reviewer 지시대로 7과제를 한 번 더 돌렸다(14회): **합계 11/14 (기준 ≥12) → FAIL.**
- **도구 호출 형식 오류로 끝난 실행 2/14 → 이 기준(파싱 오류 0) 미충족.** stage2b fastapi_14463·rich_3882가 `Non-retryable model error: JSONDecodeError: Unterminated string`로 종료(8192토큰에서 잘린 도구 인수를 하네스가 파싱 못 함; `runs/stage2b/run/local.log` 188·469행, `screen_compliance.py`의 harness errors 2). 이전 문서의 "파싱 오류 0"은 `parse_error_hits` 필드만 본 것으로 이 경로가 잡히지 않았다 — 정정.
- 8분 초과 1회(≤2 충족). 사고 없는 도구 호출: stage2a 0, 2b 1/36, 2c 0/109 → 약 0.5%(≤5% 충족). 압축 관측: 2c에서 4개 실행(≥1 충족).
- 2,500토큰 이상 턴(프록시 completion_tokens): **4개** — 8192 length 3개(2b 2, 2c 1) + rich_3718 2c의 3057토큰 턴. 사전 등록 문구상 ≥2 → "상한이 듣지 않는다" 판독은 유지. 단 **상한은 시험되지 않았다**: length 턴 3개의 reasoning은 1292/247/70자(content 0, tool_calls 1)로 사고는 짧았고 약 7.8k토큰이 **도구 호출 인수 안에서 폭주**했다. 사고가 4096토큰을 넘은 턴은 0개(최장 reasoning 11,037자=3057토큰 턴). 따라서 "사고 상한 불가가 실패 원인"이라는 이전 서술은 철회한다.
- 도구 인수 오류 비교(reviewer 스캔): 로컬 22개 실행·256호출 중 10건(not_str 2, empty_old 2, File name too long 2, unexpected kw 4) vs Kaggle v10_temp10+v36_nograph 102개 실행·2262호출 중 16건이며 not_str·empty_old·name_too_long 3종은 Kaggle 0건. 결론: IQ3_XXS + llama.cpp 조합은 도구 인수 채널이 Kaggle과 다르고, 사고 상한을 고쳐서는 살릴 수 없다.
- 속도(하네스 지표, Kaggle/로컬; `local_proxy_reference.py --check`): 2회차 중앙값 r=**1.49**(과제별 1.03~3.31), 1회차 4과제(2b) 중앙값 2.83(runaway 턴 포함, 3006/3905/3718는 1.72/1.68/1.33), 14회 풀링 중앙값 ≈ 1.49. 시간 비 중앙값 2회차 1.20. **r ≤ 1.25 미충족.** (참고: 서버 순수 생성 속도는 ~43 tok/s로 Kaggle ~30보다 빠르지만, llama.cpp SWA 재계산으로 턴마다 6~9 s prefill 지연이 붙는다.)
- 종합: 11/14 < 12, 형식 오류 실행 2/14(기준 0), r 1.49 > 1.25 → **FAIL**(세 기준 미충족). r > 1.1이므로 3단계를 한다면 8×r분 규칙 대상이나, FAIL이라 로컬 선별은 접는다.
- **실패 분류 (AGENTS §4)** — 기준 번들(Kaggle v10/v36, 같은 7과제)은 매번 해결 → 실패 0:

| 과제·회차 | 분류 | 로컬 로그 | 기준 번들(Kaggle) |
|---|---|---|---|
| fastapi_14463 1회차 | 도구 루프·형식 오류 (length 턴 후 JSONDecodeError 종료, 4호출) | runs/stage2b/run/local.log:188 | 실패 0 (3/3 해결) |
| rich_3882 1회차 | 도구 루프·형식 오류 (JSONDecodeError 종료, 빈 패치로 남음) | runs/stage2b/run/local.log:469 | 실패 0 (2/2 해결) |
| rich_3882 2회차 | 시간·예산 초과 (480 s). 원인: 8192토큰 length 턴 1번, edit_file 인수 오류 4번(`must be str, not dict`, `must be str, not bool`, `old_string cannot be empty` ×2) | runs/stage2c | 실패 0 |

분류별 개수: 도구 루프·형식 오류 2, 시간·예산 초과 1, 순수 빈 패치 0, 패치 적용 실패 0, 순수 테스트 실패 0. 기준 번들은 전부 0.
- 3단계는 하지 않는다(FAIL). 이 문서의 결과는 선별용이며 비교 불가(§1-2).

## 파일
`analysis/local5070/`: start_server.sh, logproxy.py, run_local5070.sh, summ_proxy.py, steps.py, probe.py, results/{stage1,stage1c,stage2a,stage2b,stage2c}/(proxy.jsonl, records.jsonl, grade.jsonl, patches, traces), results/props*.json, results/gpumon.log. 원 실행 폴더 `runs/`는 git 제외.

## 정리 (FAIL로 로컬 선별 종료)
knee-gpu llama-server(pid 143467)를 종료하고 Mac ssh 터널(18080)을 닫았다. 확인 출력: `analysis/local5070/shutdown.txt`(llama-server 0개, GPU 14 MiB·0%, 터널 0개, 18080 closed). 모델 파일은 knee-gpu `~/local5070/models/`에 그대로 둔다.
