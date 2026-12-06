# 검증 세트 V2 (휠 보충 후 대조군 재채점)

> 숫자는 `.venv/bin/python analysis/valset_v2_summary.py` 출력과 일치한다(`results/controls_v2/{empty,gold}.jsonl`, `data/valset/valset_v1.txt`, `results/controls_v2_stab/gold.jsonl`만 읽음). 목록 고정 파일: `data/valset/valset_v2.txt` (47줄, 정렬). V1(`valset_v1.txt`, `results/controls_v1/`)은 수정하지 않았다.

## 결과 한 줄 요약
- **V2 = 47/129** (fastapi 9/67, rich 38/48, requests 0/13, httpx 0/1). V1 = 39 → V2 = 47: V1 유지 39개 전부 유지(빠진 것 0), 새로 살아난 것 8개 전부 fastapi.
- fastapi는 1 → 9로 늘었지만 **여전히 58개가 제외**다. 나머지 원인은 휠 보충으로 해결되지 않는 것(아래 §3). requests는 pytest-httpbin을 넣어도 0이다. V2도 **rich 편중(38/47 = 81%)**이 남아 있다(공개 LB 과제는 약 52%가 fastapi로 추정 — 일반화 보장 없음).
- 휠 보충이 만든 부작용 1건을 발견해 되돌렸다(§4: `inline_snapshot` 추가 시 rich 38개 중 32개의 빈 패치가 PASS로 뒤집혔고, 나머지 6개는 gold도 FAIL).

## 0. 참고 조사 (판정에 쓰지 않음; 보충 후보 탐색용)
조사한 것은 Kaggle CLI로 본 설명·파일 목록과 일부 파일(요구사항 목록 txt, dependency_repairs.csv, README)뿐이다. 그들의 task별 gold 통과 여부(csv)는 V2 판정에 쓰지 않았고 휠 후보를 찾는 데만 썼다. 노트북 전체나 대용량 파일은 읽지 않았다.

| 데이터셋 | 라이선스 | 내용 | 휠 후보에 쓴 것 |
|---|---|---|---|
| `nitish5236goel/gemma-4-developer-agent-audit-code` | Apache-2.0 | CPU 감사 코드·표. `scripts/completed_env_requirements.txt`, `completed2_env_requirements.txt`가 "gold가 실패한 패키지만, 근거와 함께" 나열: typing-inspection, pytest-httpbin, inline-snapshot, dirty-equals, attrs, python-multipart, ujson, orjson. 이미지에 PyPI 패키지를 **추가 설치**하는 방식(우리처럼 `/wheels` 폴더 보충이 아님) | 패키지 후보 8개 (버전은 우리가 직접 고름: 그들 `environment_completed2_pinned.txt`는 최신 버전 계열이라 안 씀) |
| `dmitriigluzdov/gemma-4-task-soundness-and-local-results` | CC BY 4.0 | 129개 중 114 sound(빈 FAIL & gold PASS & 오류 없음). 의존성 수리 9건: rich 7개 Pygments 핀(스냅샷 poetry.lock), fastapi 2개 ujson/orjson. Linux/Python 3.12 subprocess 채점기(우리와 환경 다름) | ujson/orjson 후보. Pygments 핀은 **우리 환경에서는 쓰지 않음**(아래 §3 참고, 우리는 rich가 이미 38 유지) |
| `busyaprime/gemma-4-developer-agent-grader-audit` | CC-BY-SA-4.0 | 119/129 sound. 요약 문구: 감사의 39개 빌드 환경 중 "공개 휠만으로 빌드되는 것 0". 표 csv(`audit_legacy` 등)에 task별 판정이 있으나 읽지 않음 | 후보 없음(우리 조사와 같은 방향의 근거) |

참고: 이 두 감사는 환경이 달라(Python 3.12 subprocess, 패키지 추가 설치) **우리 V2와 직접 비교하지 않는다.** 그들의 sound 수(114, 119)는 우리 47과 정의·환경이 달라 비교 불가.

## 1. 채점 조건 (V1과 같고 휠 폴더만 다름)
- 이미지·호스트·EvalConfig는 V1과 동일(`docs/valset_v1.md` §1): `swebench-sandbox:latest`(linux/amd64, id `sha256:03ab9389…`), swegemma 0.2.7, `verify_task` 그대로, 동시 4, 컨테이너 네트워크 none 4GB 2CPU. **바뀐 것은 `wheels_dir=data/raw/wheels_v2`와 결과 폴더 `results/controls_v2/` 두 가지뿐.** `src/control_grade.py`에는 `--wheels-dir`(기본값 `data/raw/wheels` = V1과 같음)만 추가했다.
- 최종 전체 실행: 2026-10-02 16:27:11 ~ 16:59:01 KST, 258회(129×{empty, gold}), 각 (id, 조건) 1회, 평균 28.1초, 최대 326.5초(rich_4006 empty, exit 124 — V1에서도 같은 과제가 326.1초/exit 124이고 V1·V2 모두 유지 대상), 합계 7260초, 벽시계 약 32분. harness error 0.
- **TMPDIR 조건(재현용)**: 하네스가 휠 압축해제 캐시를 `$TMPDIR/swegemma_sp_cache_v8/sp_base.tar` 고정 이름으로 휠 폴더와 무관하게 재사용하므로, 위 V2 실행들은 회차마다 TMPDIR을 따로 지정해 분리했다(최종 실행·안정성 `/private/var/folders/hw/5m_8gvr96ll58cnrsctxrzb40000gn/tmp_final2`, 3차 inline_snapshot 포함 실행 `.../tmp_final`). 이 조건은 당시 이 문서에 적혀 있지 않았다. 이후 `src/control_grade.py`는 `wheels_key`(휠 파일명+sha256 정렬 연결의 sha256 앞 12자)별로 `.cache/swegemma_tmp/<wheels_key>/`를 tempdir로 자동 분리한다(t_76899f08; wheels 폴더 → V1 124개 `241ab06d8e24`, V2 138개 `51724b99f11f`).
- 하네스는 휠을 중복 제거(패키지당 최고 버전만)하여 `site-packages`에 주입하고 `pytest`·`pytest_httpbin`은 주입에서 제외한다(container_setup.py `skip_base_pkgs`). 이 때문에 아래 §3 두 항목이 휠 추가로 풀리지 않는다.

## 2. 보충 휠과 회차별 기록
`data/raw/wheels_extra/`(14개, `NOTICE.md`에 패키지·버전·근거·라이선스), `data/raw/wheels_v2/`(= 원본 124 + extra 14 = 138개, 하드링크). 원본 `data/raw/wheels`의 124개 sha256은 작업 전후 동일(작업 중 일회성 스크립트로 전후 sha256 목록 비교, True). 다운로드: `pip download --only-binary=:all: --platform manylinux2014_x86_64 --platform any --python-version 3.13 --implementation cp --no-deps <pkg>==<ver>`(ujson만 manylinux_2_28 플랫폼 추가).

### 최종 보충 휠 표 (14개)
| 패키지 | 버전 | 근거 | 라이선스 |
|---|---|---|---|
| typing_inspection | 0.4.2 | fastapi uv.lock 24/24 고정 | MIT |
| dirty_equals | 0.9.0 | fastapi requirements-tests `==0.9.0` | MIT |
| attrs | 21.4.0 | rich poetry.lock 48/48 | MIT |
| pytest_httpbin | 2.1.0 | requests requirements-dev `==2.1.0` | MIT |
| httpbin | 0.10.1 | requests `~=0.10.0` 중 base 날짜 이전 최신 | MIT or ISC |
| decorator / six / brotlicffi / cffi / pycparser / greenlet | 5.1.1 / 1.16.0 / 1.1.0.0 / 1.17.0 / 2.21 / 3.1.0 | httpbin 의존성(날짜 이전 최신, cffi·greenlet은 그때 cp313 휠이 없어 첫 cp313 휠) | BSD/MIT |
| python_multipart | 0.0.20 | fastapi pyproject `>=0.0.18` 중 이전 최신 | Apache-2.0 |
| ujson | 5.11.0 | fastapi `>=5.8.0` 중 이전 최신 | BSD-3-Clause |
| orjson | 3.11.3 | fastapi `>=3.9.3` 중 이전 최신 | Apache-2.0 OR MIT |

### 회차 (판정에는 최종 전체 실행만 사용, 아래는 진행 기록)
| 회차 | 대상 | 추가한 패키지 | 결과 |
|---|---|---|---|
| 1차 | V1 (b) 76개 × {empty, gold}(`results/controls_v2_r1/`) | typing_inspection, dirty_equals, inline_snapshot(+asttokens, executing), attrs, pytest_httpbin(+httpbin, 의존성 6개) | gold PASS 12/76, empty PASS 1 → "유지 후보" 11. 남은 실패: `Router.__init__() got an unexpected keyword argument 'on_startup'` 48, httpbin fixture 재귀 8, python-multipart 1, ujson 1, orjson 1, httpx Stream 1, rich 1(attrs 넣은 뒤 assertion 실패), 기타 3 |
| 2차 | 위에서 패키지 누락으로 다시 실패한 fastapi_14953, 14962, 14964 (`results/controls_v2_r2/`) | python_multipart, ujson, orjson | 3개 모두 gold PASS·empty FAIL(3→3). |
| 3차(예정 외 확인) | 129개 전체 × {empty, gold}, 보충 휠 17개(inline_snapshot 포함) (`results/controls_v2_attempt1_inline_snapshot/`) | — | gold PASS 51, **empty PASS 36(rich 32 포함)**, 유지 15. V1 유지 rich 38개 중 32개가 empty PASS로 뒤집힘 → **부작용 발견, 이 실행은 V2 판정에 쓰지 않음**(§4) |
| 최종 | 129개 전체, inline_snapshot·asttokens·executing 제외 휠 14개 (`results/controls_v2/`) | — | **V2 = 47** (이 표의 나머지 숫자 모두 이 실행) |

회차 지시(최대 2회 보충)는 1차·2차로 소진했다. 3차는 보충이 아니라 전체 실행에서 부작용이 드러난 것이고, 그 뒤 inline_snapshot을 빼고 전체를 다시 채점했다(같은 (id, 조건)을 다시 돌려 "좋은 쪽 고르기"를 한 것이 아니라, **설정이 달라진 별개의 두 번째 전체 실행**이며 판정은 최종 실행만 쓴다는 규칙을 사전에 적용했다).

## 3. 저장소별 유지/제외 (V2, n=47/129)

| 저장소 | 전체 | V1 유지 | V2 유지 | 제외 | 유지+제외==전체 | V1 대비 살아남/빠짐 |
|---|---|---|---|---|---|---|
| fastapi/fastapi | 67 | 1 | 9 | 58 | OK | +8 / −0 |
| Textualize/rich | 48 | 38 | 38 | 10 | OK | +0 / −0 |
| psf/requests | 13 | 0 | 0 | 13 | OK | +0 / −0 |
| encode/httpx | 1 | 0 | 0 | 1 | OK | +0 / −0 |
| 합계 | 129 | 39 | 47 | 82 | 47+82 == 129 OK | +8 / −0 |

유지 조건은 V1과 같다: empty.resolved==False 그리고 gold.resolved==True 그리고 두 조건 모두 harness error 없음. 그 위에 안정성 확인(§5)을 적용했고 불안정 0개.
살아난 8개: fastapi_14258, 14372, 14851, 14986, 15280, 15588, 15589, 15800.
V1 유지 39개 전부가 V2 전체 실행에서도 유지됐다(빠진 id 0).

### 제외 사유 분류 (82개, V1과 같은 분류기 `valset_v1_summary.classify` 사용, 우선순위 e→b→c→a→f→d)
| 분류 | 과제 수 | 저장소별 | 대표 id / 로그 근거 |
|---|---|---|---|
| (a) gold FAIL — 테스트 실패 | 17 | fastapi 7, rich 8, requests 2 | fastapi_13920 `1 failed in 0.62s`, fastapi_14479 `4 failed`(둘 다 on_startup 오류 문자열 포함); rich 8개: rich_3064, 3130, 3296, 3469, 3472, 3782, 4070, 4079(assertion 실패, 원인 미분석) |
| (b) gold FAIL — 설치/임포트/픽스처 오류 | 58 | fastapi 49, requests 8, httpx 1 | 아래 세부 |
| (c) gold FAIL — JUnit 검증 실패(exit 0) | 1 | rich_3486 | `Required test node did not pass: test_traceback_finely_grained_missing` |
| (d) empty PASS | 5 | requests 3, fastapi 1, rich 1 | fastapi_14873, requests_7309, 7315, 7427, rich_3468 |
| (e) harness error/timeout | 0 | — | — |
| (f) 기타 | 1 | fastapi_14419 | gold exit 1 |
| (g) 불안정(재채점에서 결과가 달라짐) | 0 | — | §5 |

분류 합 17+58+1+5+1+0 = 82. 제외 82 = 129 − 47.

### (b) 58개의 세부 — 휠 보충으로 안 풀리는 것들 (로그 문자열 근거)
집계(요약 스크립트 `(b) breakdown`과 로그 문자열 grep): fastapi 49 = `No module named 'inline_snapshot'` 30 + `Router.__init__() got an unexpected keyword argument 'on_startup'` 19. 요약 스크립트의 'other import/collection error' 20 = on_startup 19 + httpx_3672 1.
- **fastapi 19개 (b) + (a)/(f)로 분류된 6개: `TypeError: Router.__init__() got an unexpected keyword argument 'on_startup'`**(fastapi_13920, 14419, 14479, 14794, 5077, 9425는 같은 문자열이지만 (a)/(f)로 분류됨; 합 fastapi on_startup 25). 이 오류는 1차 실행에서 이미 보였다. **원인은 추정**: 하네스는 휠을 패키지당 최고 버전만 주입(코드 `_deduplicate_wheels`)하고 `data/raw/wheels`에는 `starlette-1.6.0`까지 있다. 오래된 fastapi가 새 starlette와 안 맞는 것으로 보이나, 같은 `<0.51` 제약 과제 중 일부는 통과(fastapi_14372, 14851)해서 **버전 제약만으로는 설명이 안 된다 — 정확한 원인 미확인**. 어쨌든 휠 폴더에 구 starlette를 더해도 최고 버전만 주입되므로 보충으로는 해결되지 않는다(코드 읽기 근거, 실험 안 함).
- **fastapi 30개: `No module named 'inline_snapshot'`**: 테스트 모듈이 임포트하는 패키지이고 넣으면 해결되지만 **rich 38개 중 32개의 빈 패치가 PASS로 뒤집힌다**(§4; 3차 실행에서 gold PASS 51·유지 15) → V2에서 제외한 대가로 이 30개는 계속 (b). 3차 실행 기준 inline_snapshot을 넣은 fastapi 유지는 15개(V2 fastapi 9보다 많음)지만 rich가 무너져 V2로 채택하지 않았다.
- **requests 8개: `recursive dependency involving fixture 'httpbin'`** — pytest_httpbin 휠을 넣었지만 하네스가 `pytest_httpbin`을 `skip_base_pkgs`로 **주입에서 제외**하므로 플러그인이 컨테이너에 들어가지 않는다(Dockerfile.public도 설치하지 않음). 휠 보충으로 해결 불가.
- httpx_3672: `AttributeError: module 'httpx' has no attribute 'Stream'`(코드 문제, 휠 문제 아님).

## 4. 휠 보충의 부작용 발견: inline_snapshot → rich empty PASS
- 현상: 3차 실행(inline_snapshot·asttokens·executing 포함)에서 V1 유지 rich 38개 중 32개가 **빈 패치 PASS**로 바뀌었다(예: rich_3006은 V1에서 `1 failed, 7 passed`(empty), 3차에서 `8 passed`).
- 분리 ablation (rich_3006·rich_3180 × empty, 휠 폴더만 변경, 나머지 동일):

| 휠 폴더 | rich_3006 empty | rich_3180 empty |
|---|---|---|
| 원본 124 (V1 조건) | FAIL (exit 1) | FAIL (exit 1) |
| 124 + 보충(inline_snapshot 포함) | PASS (exit 0) | PASS (exit 0) |
| 124 + 보충(inline_snapshot만 제외) | FAIL (exit 1) | FAIL (exit 1) |
| (같은 TMPDIR 캐시 재사용 대조) 원본 124 | FAIL | FAIL |

- 해석: inline_snapshot은 pytest 플러그인(`pytest11` 엔트리)을 가진 패키지이고, 하네스는 기본 휠을 모든 컨테이너 `site-packages`에 주입하므로 모든 과제의 pytest 동작이 바뀐다. **효과는 ablation으로 확인했지만 정확한 메커니즘은 확인하지 못했다**(미확인).
- 결정: V1과 같은 (b)=환경 오류 판정 기준을 지키기 위해 inline_snapshot(과 그 의존성)을 V2 휠에서 제외하고 129개 전체를 다시 채점했다. 그 결과 fastapi `inline_snapshot` 누락 30개는 (b)로 남는다. 어느 쪽이 "진짜 환경"인지(비공개 채점 휠에 inline_snapshot이 있는지)는 로컬에서 확인 불가 — 사용자 판단 사항.
- 다른 보충 휠 14개도 같은 종류의 부작용이 있을 수 있어 최종 전체 실행에서 **V1 유지 39개가 모두 유지**됨을 확인했다(V1 유지 id 중 빠진 것 0).

## 5. 안정성 확인 (gold만 한 번 더, 고정 seed 0)
- `random.Random(0).sample(<불안정 확인 전 유지 47개>, 10)` → rich_3067, 3278, 3471, 3506, 3518, 3521, 3718, 3772, 3777, fastapi_14851. `results/controls_v2_stab/gold.jsonl`.
- 결과: 10개 모두 1회차와 resolved·exit code 동일(전부 gold PASS exit 0). **불안정 0개**, V2에서 제외한 것 없음. 표본 10개(유지 47의 21%)이므로 나머지 37개의 안정성은 미확인.

## 6. V1 부작용 확인
- V1 게이트 5과제(`data/valset/gate_ids.txt`) × {empty, gold}를 `src/control_grade.py` **기본 인자**(휠 = `data/raw/wheels`, 폴더만 `results/controls_v1_gate_rerun_check/`)로 다시 돌려 `results/controls_v1_gate/`와 비교: resolved·exit code **10/10 동일**.

## 7. 실행 시간
- 최종 전체 실행(§1) 벽시계 약 32분(16:27~16:59). V1 본 채점 32분 6초와 같은 수준. 1차(76과제×2) 약 15분, 2차(3과제×2) 약 1분, 3차 전체 약 27분(15:54~16:21), 최종 전체 약 32분, 안정성 약 1분 채점 시간 합 약 1시간 15분(보충 휠 선정·ablation 시간은 별도, 작업 전체는 15:19 시작~17:10경).
- 평균 28.1초/회, 합계 7260초.

## 8. 대표성 한계 (최종점검 t_e1bbe7e1, 2026-10-03)
- 이전 해석 정정: reviewer-bot은 "fastapi on_startup·requests 탈락은 로컬 휠 부족 때문이고 실제 채점 환경에서는 통과할 수 있다"고 봤다. 최종점검이 하네스 코드로 확인한 결과는 반대 방향이다. `_deduplicate_wheels`가 패키지당 최고 버전만 주입하고(starlette 1.6.0), `skip_base_pkgs`가 `pytest_httpbin`을 주입에서 뺀다. 이 둘은 휠 폴더와 무관한 하네스 로직이라 실제 채점에서도 같은 과제가 실패할 가능성이 크다. 비공개 채점 휠 구성은 확인할 수 없다(미확인).
- inline_snapshot 메커니즘은 코드로 확인됐다: `[pytest11]` 플러그인이 conftest·수집 전에 로드되고, 그 플러그인이 `rich.console`을 import하면서 site-packages의 rich-15.0.0이 먼저 잡힌다. 비공개 채점 휠에 inline_snapshot이 있으면 실제 채점의 rich 과제는 에이전트 패치와 무관하게 채점될 수 있다(미확인).
- 안정성: 유지 47개 중 gold 재채점 17개(stab 10 + tmpkey 8, 1개 겹침), empty 재채점 8개, 둘 다 안 한 것 30개. 재채점한 것은 모두 일치. 유지 rich 3개(rich_3480, rich_3772: exit 137 / rich_4006: exit 124)는 빈 패치가 테스트 실패가 아니라 시간 초과·강제 종료로 FAIL이다(V1에서도 재현).
- 결론: V2는 로컬 측정용 기준이다. 숨은 테스트로 일반화되는지는 미확인이므로 V2 결과는 항상 fastapi/rich를 나눠 보고한다.
- 정정(2026-10-03): 숨은 테스트는 비공개 저장소에서 나온다(Data 페이지 "The test set was curated from a set of private repositories"). staff는 숨은 과제가 정답 패치로 100% 통과한다고 확인했다(discussion/744370). 그러므로 위 첫 항목의 "실제 채점에서도 같은 과제가 실패할 가능성이 크다"는 공개 과제에만 해당하고, 숨은 테스트 점수와는 무관하다.
