# 검증 세트 V3 (저장소별 채점 환경) + 에이전트 패치 채점기

> t_f205c658, 2026-10-23. CPU·로컬 Docker만(GPU·제출·push 없음). 하네스 코드·V1·V2 파일/결과는 수정하지 않았다. 숫자는 `.venv/bin/python analysis/valset_v3_summary.py`, `analysis/valset_v3b_summary.py`, `analysis/v3_abv2_compare.py compare` 출력과 일치한다.
> 멤버 기준은 실행 전에 고정했고(두 회차 모두 empty FAIL & gold PASS, 하네스 오류 없음) 결과를 보고 바꾸지 않았다.

## 결과 한 줄 요약
- **V3a(선택 단계 없음) n = 53/129** (fastapi 15, rich 38, requests 0, httpx 0). 목표 n≥60에 **미달**(V2 47 → +6, 모두 fastapi).
- **V3b(E_fastapi_old 포함) n = 98/129** (fastapi 60, rich 38, requests 0, httpx 0). V2 대비 +51.
- V2 rich 38개는 V3에서 **38/38 유지**, V2 47개 전체도 **47/47 유지**(빠진 것 0).
- 대조군 두 회차 판정 일치 **258/258 = 100%**(resolved), exit code 불일치도 0. V3b용 E_fastapi_old 두 회차도 96/96 일치.
- abv2 패치 채점기 검증: Kaggle `resolved`와 **67/68 = 98.5%**(≥95% 충족). 불일치 1건.
- V3b의 핵심 발견: on_startup 오류의 원인은 **starlette 1.x**(Router.on_startup 제거)다. 과제 pyproject 범위(`starlette>=0.40.0,<0.4x/0.51`) 안의 starlette 단일 버전만 넣으면 48개 중 45개가 대조군을 통과한다. (V2 문서의 "원인 추정"이 확인됨.)

## 1. 환경 (`configs/valset_v3_envs.yaml`)
| 환경 | 저장소 | 휠 폴더 | 휠 수 | wheels_key |
|---|---|---|---|---|
| E_rich | Textualize/rich | `data/raw/wheels_v2` (V2와 같음) | 138 | `51724b99f11f` |
| E_fastapi | fastapi/fastapi | `data/raw/wheels_v3_fastapi` = wheels_v2 + inline_snapshot 0.29.0 + asttokens 3.0.0 + executing 2.2.1 | 141 | `8bfb2712e8ba` |
| E_requests | psf/requests | `data/raw/wheels_v2` | 138 | `51724b99f11f` |
| E_httpx | encode/httpx | `data/raw/wheels_v2` | 138 | `51724b99f11f` |
| E_fastapi_old (V3b, 과제별) | on_startup fastapi 48개 | E_fastapi에서 starlette 휠을 전부 빼고 과제 범위의 최고 버전 하나만 남긴 폴더 `data/raw/wheels_v3_fastapi_old/starlette_<ver>` | 86 | 0.50.0 `e10cba48f028`(36과제), 0.48.0 `b92e4e6f052c`(6), 0.49.3 `ebc56eff11b6`(5), 0.47.3 `8d562d0b7bae`(1) |

- E_rich의 wheels_key가 V2와 같아 V2 tmp 캐시와 같은 키다(rich 38/38 유지의 기대와 일치). 하네스는 `src/control_grade.py`의 `--wheels-dir`와 wheels_key별 tmp 캐시 분리를 그대로 썼다.
- **주의(외부 휠)**: inline_snapshot·asttokens·executing 휠 파일이 디스크에 남아 있지 않아(V2 3차 실행 후 제거) **같은 버전을 PyPI에서 다시 받았다**(`pip download --only-binary=:all: --platform manylinux2014_x86_64 --platform any --python-version 3.13 --implementation cp --no-deps`, V2와 동일 방식). 이 3개 외에 외부 휠은 받지 않았다. sha256: inline_snapshot `aaea0448…84cd`, asttokens `e3078351…32e2`, executing `760643d3…b2017`. 카드의 "외부 새 휠 금지"는 starlette 선택 단계를 겨냥한 문장으로 읽었고, 1번 항목이 이 3종을 명시해 재다운로드했다. 금지로 보면 알려 달라(E_fastapi를 쓰는 15개만 재확인 필요). 이 휠은 `data/raw/wheels_fastapi_extra/`에 있다. 라이선스: inline_snapshot MIT, asttokens Apache-2.0, executing MIT(NOTICE.md에 기록).
- starlette 휠은 전부 대회 `data/raw/wheels`의 것(외부 다운로드 없음).
- E_fastapi_old 선택 규칙: 대상 = r1 gold 로그에 `unexpected keyword argument 'on_startup'`가 있는 fastapi 48개(V3a r1 결과로 고른 대상 집합이며 판정 기준은 아님). 각 과제 스냅샷의 `pyproject.toml`에서 starlette 제약을 읽고 `data/raw/wheels`의 starlette 중 만족하는 최고 버전을 고름(`analysis/v3b_prep.py`, 결과 `configs/valset_v3b_starlette.json`). 제약은 전부 `>=0.40.0` + 상한(<0.48/<0.49/<0.50/<0.51)이었다.

## 2. 대조군 채점 (129×{empty, gold}×2회)
- 조건: V2와 같음(`swebench-sandbox:latest` linux/amd64, swegemma 0.2.7, `verify_task` 그대로, 컨테이너 네트워크 none 4GB 2CPU), **동시 4**(Mac 10코어, 실행 중 load average 약 4~6). 저장소별로 `--wheels-dir`를 바꿔 두 번 호출(`analysis/v3_run_controls.sh`: 비-fastapi 62개 → wheels_v2, fastapi 67개 → wheels_v3_fastapi).
- r1: 11:06:39~11:40:10 KST, **1회(258건) 33.5분**, 합계 7399초, 평균 28.7초, 최대 327.2초(rich_4006 empty, exit 124). r2: 11:40:10~12:12:27, 32.3분, 합계 7100초. harness error 0.
- 결과 폴더: `results/controls_v3_r1/`, `results/controls_v3_r2/` (empty.jsonl, gold.jsonl, logs/).
- **회차 간 판정 불일치: 0건**(resolved 258/258 일치 = 100%, 같은 resolved에서 exit code 달라진 것도 0). → 불일치 제외 목록은 비어 있음.

## 3. V3a (선택 단계 없음) n = 53
| 저장소 | 전체 | V2 유지 | V3a 유지 | 제외 | 합 확인 |
|---|---|---|---|---|---|
| fastapi/fastapi | 67 | 9 | 15 | 52 | 15+52=67 |
| Textualize/rich | 48 | 38 | 38 | 10 | OK |
| psf/requests | 13 | 0 | 0 | 13 | OK |
| encode/httpx | 1 | 0 | 0 | 1 | OK |
| 합계 | 129 | 47 | **53** | 76 | 53+76=129 |

- V2 47개 전부 유지(빠진 id 0), rich 38/38. 새로 들어온 6개(전부 fastapi): fastapi_14953, 14962, 14964, 14978, 15023, 15030. 목록 `data/valset/valset_v3.txt`.
- 제외 76 사유(V1·V2와 같은 분류기): (a) gold 테스트 실패 22 (fastapi 12, rich 8, requests 2) / (b) 설치·임포트·픽스처 오류 41 (fastapi 32, requests 8 fixture recursion, httpx 1) / (c) JUnit 검증 실패 1 (rich_3486) / (d) empty PASS 5 (fastapi_14873, requests_7309·7315·7427, rich_3468) / (e) harness 오류 0 / (f) 기타 7 (fastapi) / (g) 회차 불일치 0. 합 22+41+1+5+7=76.
- fastapi (b) 32는 수집 오류(`Interrupted: N errors during collection`)로 분류된 것이고, r1 gold 로그에서 `unexpected keyword argument 'on_startup'`가 나온 fastapi 과제는 총 **48개**다(V2 문서의 25개보다 많다: V2에서는 inline_snapshot 누락이 먼저 터져 가려져 있던 과제가 inline_snapshot 추가로 이 단계까지 오게 된 것). fastapi 제외 52 = on_startup 48 + 그 외 4(fastapi_14873 empty PASS, fastapi_15745·15763·15785 `3 failed`).

## 4. V3b (E_fastapi_old 포함) n = 98
- 대상: on_startup 48개를 E_fastapi_old에서 {empty, gold}×2회(`results/controls_v3b_old_r1/`, `_r2/`; `analysis/v3b_run_controls.sh`, 동시 4). 1회 13.2분(12:12:54~12:26:08), 2회 13.0분, 96건×2, 합계 5942초, harness error 0. **회차 일치 96/96**.
- **45개가 대조군 통과**(V3b에 추가), 3개는 계속 제외: fastapi_14077 (empty PASS, starlette 0.47.3), fastapi_14186 (gold가 JUnit 필수 노드 `test_model_description_escaped_with_formfeed`를 통과 못함, 0.48.0), fastapi_14356 (`12 failed, 29 passed, 12 errors`, 0.50.0; 원인 미분석).
- 버전별(과제 수 / 추가): 0.50.0 36/35, 0.48.0 6/5, 0.49.3 5/5, 0.47.3 1/0.
- V3b = V3a 53 + 45 = **98** (fastapi 60, rich 38, requests 0, httpx 0). 목록 `data/valset/valset_v3b.txt`. 제외 31 = rich 10 + requests 13 + httpx 1 + fastapi 7 (위 3개 + fastapi_14873 empty PASS + fastapi_15745·15763·15785 `3 failed`, 원인 미분석).
- **한계**: (1) V3b의 fastapi는 과제마다 환경이 다르다(15개는 starlette 1.6.0, 45개는 단일 구버전). 이것이 대회 채점과 같은지는 알 수 없다(숨은 테스트는 비공개 저장소). (2) V3b는 rich 38/98 = 39%, fastapi 60/98 = 61%로 V2보다 균형이 낫지만 공개 4개 저장소 안의 일반화일 뿐이다. 숨은 테스트 점수와의 상관은 미확인. (3) 안정성 확인은 두 회차 일치(둘 다 같은 날 같은 머신)뿐이다. (4) 한 과제 안에서 pydantic 등 다른 패키지 버전 불일치는 보지 않았다.
- fastapi 사실 관계: V2 문서의 "같은 `<0.51` 제약인데 14372·14851은 통과" 현상은 이 두 과제가 on_startup을 쓰지 않는 코드 경로라서 starlette 1.6.0에서도 통과했기 때문으로 보인다(실험으로 확인한 것은 on_startup 48개가 구 starlette로 45개 살아난 것까지).

## 5. 에이전트 패치 채점기 `src/grade_patches_v3.py`
- 사용: `.venv/bin/python src/grade_patches_v3.py --patches-dir <dir> --out <jsonl> [--concurrency 4] [--no-v3b]`. `<instance_id>.patch` 한 파일당 그 과제의 환경(저장소 기본 환경, on_startup 과제는 `configs/valset_v3b_starlette.json`의 E_fastapi_old; `--no-v3b`면 V3a 환경만)으로 `verify_task`를 실행하고 `resolved, test_exit_code, duration_seconds, harness_error, error, patch_chars, env, wheels_key`를 jsonl에 쓴다. 로그는 `<out>.logs/`. 환경별 묶음으로 순차 실행(tempdir이 프로세스 전역이라), 묶음 안 동시성 4. 빈 파일 = 빈 패치. 이미 채점한 id는 건너뛴다(재개 가능). `wheels_key`가 yaml과 다르면 중단.
- **검증(abv2)**: `~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/{v9_budgetfit,v10_temp10}/patches/`를 채점(patches 폴더에 없는 과제는 에이전트가 빈 패치를 제출한 경우라 빈 파일로 채움: v9 5개, v10 6개; `analysis/v3_abv2_compare.py prep`, 파일 크기가 records의 `agent_patch_chars`와 모두 일치). 결과 `results/v3_abv2/{bundle}.jsonl`. 비교 대상 `records.jsonl` 68건(번들당 34).

| 번들 | 일치/전체 | Kaggle 해결 | 로컬 해결 |
|---|---|---|---|
| v9_budgetfit | 33/34 | 14 | 13 |
| v10_temp10 | 34/34 | 12 | 12 |
| 합계 | **67/68 = 98.5%** | 26 | 25 |

- 이 68건은 전부 V2 및 V3a 멤버다(V2 겹침 68/68). 기준 95% 충족.
- **불일치 목록 전체(1건)**: v9_budgetfit **fastapi_14851** — Kaggle `resolved=True`(exit 0), 로컬 `resolved=False`(exit 1). 에이전트가 낸 패치는 **0자**(`agent_patch_chars=0`, trace에서 `submit_patch` → `patch_size 0, files_changed 0`)인데 Kaggle은 9 passed였고, 로컬은 빈 패치에서 9 FAIL이며 이는 대조군(empty FAIL)과 같다. 원인: Kaggle 쪽 채점 환경의 starlette 버전 차이. 이 과제는 "Starlette가 on_startup/add_event_handler를 제거한 다음 버전과 호환되게 FastAPI에서 재구현"이고 스냅샷 pyproject는 starlette>=0.40.0,<0.51.0이라, 1.x 이전 starlette에서는 빈 패치로도 9 passed가 된다(로컬 E_fastapi는 starlette 1.6.0이라 9 FAIL). 작업 트리 반영 가설은 trace로 반박됨: 179.6s의 edit_file은 BudgetExceeded 오류였고 그 전에도 편집이 없었다. Kaggle 환경에 구 starlette가 들어간 경로는 미확인(리뷰 t_f205c658 코멘트). v10의 같은 과제는 도구 예산 오류로 exit −1이라 비교 대상이 달랐지만 로컬 FAIL로 일치했다.
- 즉 Kaggle 환경에서 "빈 패치 통과"가 가능한 과제가 최소 1개 있다는 신호다. 로컬 판정(대조군으로 빈 패치 FAIL 확인)이 더 엄격하므로 로컬 채점기는 이런 과제의 Kaggle `resolved`를 과대평가하지 않는다.

## 6. 파일
- 환경/목록: `configs/valset_v3_envs.yaml`, `configs/valset_v3b_starlette.json`, `data/valset/valset_v3.txt`, `valset_v3b.txt` (data/는 .gitignore, 목록 두 개만 `git add -f`)
- 코드: `src/grade_patches_v3.py`, `analysis/{valset_v3_summary,valset_v3b_summary,v3b_prep,v3_abv2_compare,v3_make_ids,v3_wheels_key}.py`, `analysis/v3_run_controls.sh`, `analysis/v3b_run_controls.sh`
- 결과(git 제외): `results/controls_v3_r1/`, `controls_v3_r2/`, `controls_v3b_old_r1/`, `controls_v3b_old_r2/`, `v3_abv2/`
- 재현: `v3_make_ids.py` → `v3_run_controls.sh` → `valset_v3_summary.py --write-valset` → `v3b_prep.py` → `v3b_run_controls.sh` → `valset_v3b_summary.py --write-valset`
