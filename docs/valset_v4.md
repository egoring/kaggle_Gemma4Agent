# 검증 세트 V4 (과제별 버전 고정) + 에이전트 패치 채점기 V4 옵션

> t_4c0a5201, 2026-10-28. CPU·로컬 Docker만(GPU·제출·push 없음). 하네스 코드와 V1~V3b 파일·결과는 수정하지 않았다. 숫자는 `.venv/bin/python analysis/valset_v4_summary.py`, `analysis/v4_abv2_compare.py` 출력과 일치한다.
> 환경 규칙(`configs/valset_v4_envs.json`)은 **대조군 실행 전에 커밋**했고(`61c7dc2`), 결과를 보고 P1~P4의 버전 규칙을 바꾸지 않았다. 규칙 P5(아래 §1)는 requests r1이 import 오류로 전부 실패한 뒤 추가한 **환경 완성 수정**이다(§3에 경위).

## 결과 한 줄 요약
- **V4 n = 108/129** (fastapi 60/67, rich 45/48, requests 2/13, httpx 1/1). 목표 n≥115에 **미달**(−7). `data/valset/valset_v4.txt`.
- **V3b 98과제 중 V4 유지 97/98.** 빠진 것은 `fastapi_14851` 하나(원인: pyproject가 허용하는 starlette 0.50.0에서는 **빈 패치도 통과** → empty PASS로 제외; §4). V2 47개 중 46개 유지(같은 14851).
- V3b에 없다가 새로 들어온 과제 11개: fastapi_14873, httpx_3672, requests_6644, requests_7205, rich_3064, rich_3296, rich_3468, rich_3469, rich_3782, rich_4070, rich_4079 (rich 7 + fastapi 1 + httpx 1 + requests 2).
- 두 회차 일치: 판정(resolved) **258/258 = 100%**, exit code 258/258 일치, harness error 0. **회차가 갈린 과제 0개**(목록 비어 있음).
- 새로 받은 휠: **Pygments 5개 + requests 플러그인 체인 9개 = 14개**, 전부 `NOTICE.md`에 기록(이름·버전·라이선스·sha256·이유·과제).
- abv2 68건 V4 대 V3 판정 차이 **2건**, 둘 다 `fastapi_14851`(빈 패치, §5).
- 정답 패치 통과(gold PASS): 110/129 (fastapi 62, rich 45, requests 2, httpx 1). 공개 노트북은 127/129(§6).

## 1. 환경 규칙 (`analysis/v4_build_envs.py` → `configs/valset_v4_envs.json`)
입력은 **과제 스냅샷의 pyproject/setup/requirements, `tasks.jsonl`의 created_at, PyPI 릴리스 날짜**뿐이다. 정답 패치 결과·로그는 쓰지 않았다. 휠 폴더는 과제 유형별로 하드링크로 만들고(`data/raw/wheels_v4/env_<해시>/`, 19개, git 제외) 하네스의 `--wheels-dir`로 그대로 넘긴다(하네스는 폴더 안에서 패키지별 최고 버전을 쓰므로 폴더에 한 버전만 두면 고정된다).
- **풀**: fastapi → `wheels_v3_fastapi`(wheels_v2 + inline_snapshot 등 3종), 나머지 → `wheels_v2`(대회 `wheels` + V2 보충). 대회 휠을 먼저 쓴다.
- **P1 pyproject 제약**: 스냅샷 루트의 pyproject.toml/setup.py/setup.cfg/requirements*.txt의 모든 요구사항 문자열(마커는 CPython 3.13 linux로 평가, extras 무시) 중 풀에 있는 패키지는 제약을 만족하는 **최고 버전**을 쓴다(하네스가 실제로 고르는 휠만 후보: cp313/abi3/any). 하네스가 주입하지 않는 이름(pytest, pytest_timeout, pluggy 등)은 제외.
- **P2 폐포**: 고른 휠의 Requires-Dist를 제약으로 더해 고정점까지 반복(예: pydantic → pydantic_core==X, typer → click). 만족 불가면 제약을 풀고 기록(1건: requests_6592의 httpbin==0.10.0).
- **P3 시점 고정**: rich는 Pygments = "created_at 이전의 마지막 PyPI 릴리스"(pyproject `>=2.13,<3` 만족). requests는 werkzeug·flask = "created_at 이전 릴리스인 풀 휠 중 최신"(없으면 가장 오래된 것).
- **P4 자기 패키지**: requests·httpx 과제는 폴더에서 자기 패키지 휠(requests/httpx)을 뺀다(번들 휠이 `/workspace` 소스를 가리는 문제, discussion/744370·747248). 하네스 소스는 그대로. requests는 또 `pytest_httpbin` 휠을 같은 내용으로 `zz_pytest_httpbin-…` 이름으로 복사한다(하네스는 정확한 이름 `pytest_httpbin`을 주입에서 제외한다 → 그 때문에 V3의 requests 8개가 fixture 재귀로 실패했다).
- **P5 플러그인 체인 의존(requests만)**: pytest_httpbin → httpbin → flask/flasgger → … 에서 폴더에 없는(또는 요구를 못 채우는) 휠을 PyPI 최신으로 채운다(시간 고정 없음; 9개).
- 적용 결과(fastapi 67): starlette 0.47.3 1 / 0.48.0 6 / 0.49.3 5 / 0.50.0 38 / 0.52.1 7 / 제약 없음(1.6.0) 10. 일부는 sqlmodel·typer·click도 pyproject 제약으로 내려간다. rich 48: Pygments 2.15.1 6 / 2.16.1 3 / 2.18.0 17 / 2.19.1 3 / 2.19.2 14 / 2.20.0 5. requests 13: flask 2.3.3·werkzeug 2.3.8이 6개, 나머지 7개(7309·7315·7328·7427·7433·7502·7505)는 시점 규칙으로 werkzeug 3.1.8.
- **공개 노트북에서 가져오지 않은 것**: 그 노트북의 CALIBRATION 표(과제별 Pygments·werkzeug·Python 3.12 선택), 비동기 shim(`-p no:anyio` 우회), 인증서 시간 shim. 이것들은 "정답 패치가 실패한 로그를 보고 찾은 값"이라 규칙 금지(결과를 보고 고르기)에 걸린다.

## 2. 대조군 채점 (129×{empty, gold}×2회)
- 조건: V3와 같음(`swebench-sandbox:latest` linux/amd64, swegemma 0.2.7 `verify_task`, 네트워크 none), 동시 4, 환경 폴더별로 `src/control_grade.py --wheels-dir`(무수정)를 순차 호출(`analysis/v4_run_controls.py`).
- r1 약 27분(16:44~17:11 KST), r2 약 26분(17:11~17:38), requests 재실행(r1·r2) 약 8분. 이 값은 로그의 시각에서 읽은 대략치다. 각 회차 합계 약 4,500~4,600초(재실행 포함), 최대 311초. 결과 `results/controls_v4_r1/`, `controls_v4_r2/`(empty.jsonl, gold.jsonl, logs/), 요약 `results/valset_v4_summary.json`.
- 멤버 = 두 회차 모두 empty FAIL & gold PASS & harness error 없음. 일치율 258/258, 갈림 0.

## 3. requests 경위 (결과를 보고 규칙을 바꾼 부분의 투명 기록)
1. 처음(P1~P4)의 r1·r2 전체 실행에서 requests 13개가 gold까지 전부 실패했다. 로그: `ModuleNotFoundError: No module named 'blinker'`(pytest_httpbin 플러그인을 켰더니 flask가 blinker를 요구; 풀에 없음). 이 시도의 requests 행은 `results/controls_v4_requests_attempt1_r1/`, `_r2/`에 보존했다.
2. 이것은 버전 선택이 아니라 **빠진 의존 휠**이라 P5를 추가했다(`3141781`로 커밋 후 requests만 r1·r2 재실행). P1~P4의 규칙·다른 저장소 폴더(wheels_key 동일 확인, 변경 13과제 전부 requests)는 불변. 재실행한 결과가 위 표다. 처음 시도 결과로 고른 버전은 없다.
3. 그래도 requests는 2/13만 멤버다(§4). 원인은 아래 표에 있다. **이를 보고 규칙을 더 바꾸지 않았다.**

## 4. 저장소별 유지·제외 (V4 n=108)
| 저장소 | 전체 | V3b 유지 | V4 유지 | 제외 | 합 |
|---|---|---|---|---|---|
| fastapi/fastapi | 67 | 60 | 60 | 7 | 60+7=67 |
| Textualize/rich | 48 | 38 | 45 | 3 | 45+3=48 |
| psf/requests | 13 | 0 | 2 | 11 | 2+11=13 |
| encode/httpx | 1 | 0 | 1 | 0 | OK |
| 합계 | 129 | 98 | **108** | 21 | 108+21=129 |

V3b 대비: 유지 97/98(빠진 것 fastapi_14851), 새로 +11 → 97+11=108.

**제외 21과제와 사유** (로그 `results/controls_v4_r1/logs/{empty,gold}/<id>.log`, requests는 같은 경로의 재실행분):
| 과제 | 사유 분류 | 상세 |
|---|---|---|
| fastapi_14077 | empty PASS | starlette 0.47.3(pyproject 상한 `<0.48`)에서 빈 패치도 통과(V3b에서도 제외) |
| fastapi_14851 | empty PASS | starlette 0.50.0(`<0.51`)에서 빈 패치 통과. **V3b 멤버였던 유일한 이탈** |
| fastapi_14186 | gold 필수 노드 미통과 | `test_model_description_escaped_with_formfeed`(pydantic v1용 테스트가 v2에서 skip; 공개 노트북도 "어떤 환경에서도 불가"로 분류) |
| fastapi_14356 | gold 테스트 실패 | `12 failed, 29 passed, 12 errors`(원인 미분석, V3b에서도 제외) |
| fastapi_15745·15763·15785 | gold 테스트 실패 | 각 `3 failed`(첫 실패는 응답 `detail` 불일치; 원인 미분석). 공개 노트북은 이 3개를 async shim 대상으로 분류했다(하네스가 `-p no:anyio`를 넣음). 우리는 결과기반이라 shim 미적용 |
| rich_3130 | gold 테스트 실패 | `1 failed, 5 passed`(색 출력 비교; 우리 규칙은 Pygments 2.16.1. 공개 노트북은 2.15.1을 쓴다 — 사후 정보, 미적용) |
| rich_3472 | gold 테스트 실패 | `1 failed`: Python 3.13의 AttributeError 메시지 차이(공개 노트북은 Python 3.12 사용; 우리 이미지는 3.13 고정) |
| rich_3486 | gold 필수 노드 미통과 | `test_traceback_finely_grained`와 `_missing`의 skip 조건이 정반대(공개 노트북도 불가 판정) |
| requests_6589·6592·6629·6757 | gold 테스트 실패 | 각 4~6 failed: `test_total_timeout_connect` 등. 컨테이너 네트워크 none이라 연결이 timeout 대신 `Network is unreachable`(ENETUNREACH)로 끝남. 구조적 한계로 보이나 호스트 채점기와 같은지는 미확인 |
| requests_7309·7315·7328·7427·7433·7502·7505 | gold 실패 | 시점 규칙이 werkzeug 3.1.8을 골랐는데 풀의 httpbin 0.10.1이 `from werkzeug.http import parse_authorization_header`(3.1에서 제거)를 써서 `ImportError`로 pytest 시작 불가 |

- **진단 실험(V4 아님, 규칙 불변)**: 위 마지막 7개를 werkzeug 2.3.8 + flask 2.3.3으로 한 번만 돌려 봤다(`analysis/v4_diag_requests_werk23.py`, `results/diag_v4_requests_werk23/`). 7309·7315·7427은 empty FAIL & gold PASS가 됐고, 7328·7433·7502·7505는 위와 같은 timeout 테스트 4개 실패. 즉 "httpbin과 호환되는 werkzeug" 규칙을 추가하면 V4가 최대 +3 = **111**이 되고 115에는 못 미친다. 이 규칙은 결과를 본 뒤의 제안이라 V4에 넣지 않았다(적용하려면 V4b로 새 번호, 사용자 결정).
- **n≥115 미달 원인 정리**: requests 11(timeout 4 = 컨테이너 네트워크 구조 한계, 7 = werkzeug/httpbin 호환), fastapi 7(empty PASS 2, 필수 노드 1, 응답 불일치 3, 미분석 1), rich 3(Python 버전 1, Pygments 시점 1, 필수 노드 1).

## 5. 에이전트 패치 채점기 `--v4-envs` 와 abv2 68건 재채점
- `src/grade_patches_v3.py`에 옵션 `--v4-envs configs/valset_v4_envs.json` 추가(없으면 기존 V3/V3b 경로 그대로). 옵션이 켜지면 과제별 V4 휠 폴더를 쓰고 `wheels_key`가 설정과 다르면 중단한다. 회귀 확인: 옵션 없이 abv2 4패치(fastapi_14258, rich_3105·3777·4006)를 다시 채점해 `results/v3_abv2/v9_budgetfit.jsonl`의 행과 비교 → duration 외 전 필드 동일 4/4.
- abv2 68건(v9_budgetfit·v10_temp10 각 34)을 V4로 재채점(`results/v4_abv2/`, harness error 0, `analysis/v4_abv2_compare.py`):

| 번들 | n | Kaggle 해결 | V3 해결 | V4 해결 | Kaggle과 일치 V3 | 일치 V4 |
|---|---|---|---|---|---|---|
| v9_budgetfit | 34 | 14 | 13 | 14 | 33/34 | 34/34 |
| v10_temp10 | 34 | 12 | 12 | 13 | 34/34 | 33/34 |
| 합계 | 68 | 26 | 25 | 27 | 67/68 | 67/68 |

- **V4 대 V3 판정 차이 2건(전체 목록)**: v9_budgetfit·v10_temp10 둘 다 `fastapi_14851`(에이전트 패치 0자): V3=False → V4=True. V4에서는 starlette가 pyproject 범위의 0.50.0이라 빈 패치도 통과한다(§4 제외 사유와 같은 현상). v9에서는 Kaggle=True와 일치하게 됐고(이전 V3 불일치 1건 해소), v10에서는 Kaggle=False인데 V4=True라 새 불일치가 1건 생겼다(Kaggle의 v10 행은 도구 예산 오류 exit −1). 이 과제는 V4 멤버가 아니라(empty PASS) 판정에는 쓰지 않는다. 나머지 66건은 V3와 V4가 같다.
- 의미: Kaggle 쪽 채점이 14851을 "빈 패치 통과"로 본 사례가 V4 환경(pyproject 허용 starlette)과 맞는다. 다만 Kaggle이 실제로 어떤 starlette를 쓰는지는 여전히 미확인.

## 6. 공개 결과와의 비교
| | rich | fastapi | requests | httpx | 합계 |
|---|---|---|---|---|---|
| 공개 노트북(zbigniewkirchner) gold PASS | 47/48 | 66/67 | 13/13 | 1/1 | **127/129** |
| 우리 V4 gold PASS(r1=r2) | 45/48 | 62/67 | 2/13 | 1/1 | **110/129** |
| 우리 V4 멤버(empty FAIL & gold PASS) | 45 | 60 | 2 | 1 | **108** |

- 차이 17(127−110)의 큰 몫은 방법의 차이다. 공개 노트북은 (a) 과제별 CALIBRATION(정답 패치 실패 로그로 찾은 Pygments·werkzeug·Python 3.12 선택), (b) 비동기 shim, (c) 인증서 시간 shim, (d) 샌드박스를 Kaggle 서브프로세스에서 새로 지음(네트워크 timeout이 우리 Docker `--network none`과 다르게 동작)을 쓴다. 우리는 (a)~(c)를 결과기반이라 쓰지 않았고 Docker 샌드박스를 유지했다.
- 겹치는 점: 두 쪽 모두 fastapi_14186·rich_3486은 불가로 본다. 방법이 같은 부분(과제별 starlette, rich Pygments 시점 고정, requests 자기 패키지 제외)은 V3b 대비 +10(98→108)을 만들었다.
- 이 숫자들은 로컬 채점 환경의 건전성(gold가 통과하는가)이며, 숨은 테스트(비공개 저장소)에서 같은 환경이 쓰이는지는 알 수 없다.

## 7. 한계
1. 두 회차는 같은 날 같은 머신에서 돌렸다(안정성은 일치 258/258까지만).
2. V4는 rich 45/108=42%, fastapi 60/108=56%, requests 2·httpx 1로 requests 대표성은 여전히 약하다. 공개 4개 저장소 안의 일반화일 뿐이다.
3. fastapi 과제마다 환경이 다르다(starlette 6개 버전 + 최신).
4. 새로 들어온 fastapi_14873은 V3a에서 empty PASS였는데 V4(starlette 0.52.1)에서는 empty FAIL이 되어 멤버가 됐다. 반대로 14851은 빠졌다. 즉 "빈 패치 통과 여부"는 starlette 버전에 민감하고 어느 버전이 호스트 채점기와 같은지 모른다.
5. requests의 플러그인·의존 휠(P5)은 하네스 기본 환경과 다르다.

## 8. 파일
- 환경/목록: `configs/valset_v4_envs.json`(과제별 휠 폴더·wheels_key·고정 버전·근거·`_meta`), `configs/valset_v4_pypi_dates.json`, `data/valset/valset_v4.txt`(data/는 .gitignore라 `git add -f`)
- 코드: `analysis/v4_build_envs.py`, `v4_run_controls.py`, `valset_v4_summary.py`, `v4_abv2_compare.py`, `v4_requests_attempt1_move.py`, `v4_diag_requests_werk23.py`, `src/grade_patches_v3.py`(`--v4-envs`), `analysis/pub_valset/`(공개 노트북 3종, 모두 Apache-2.0, `NOTICE.md`)
- 결과(git 제외): `results/controls_v4_r1/`, `controls_v4_r2/`, `controls_v4_requests_attempt1_r1|r2/`, `v4_abv2/`, `diag_v4_requests_werk23/`, `valset_v4_summary.json`
- 재현: `v4_build_envs.py` → `v4_run_controls.py r1 r2` → `valset_v4_summary.py --write-valset`
