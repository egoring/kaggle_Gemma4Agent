# 검증 세트 V1 (대조군 채점 결과)

> 숫자는 `python analysis/valset_v1_summary.py` 출력과 일치한다(jsonl 두 개만 읽음). 목록 고정 파일: `data/valset/valset_v1.txt` (39줄, 정렬).

## 1. 채점 플랫폼
- 이미지: `swebench-sandbox:latest`, `docker buildx build --platform linux/amd64 --load -f data/raw/docker/Dockerfile.public`(컨텍스트 `data/build_ctx/` = imp.py, telnetlib.py, wheels/ 124개). Architecture = **amd64**.
- 이미지 digest(id): `sha256:03ab9389751731e76977571968bd989d2ada68a00cf0bae852706fb6920673f3`
- 호스트: Apple M5(aarch64), Docker Desktop 29.7.2(서버 aarch64, 메모리 22.94 GiB). amd64 컨테이너 `/proc/cpuinfo`의 vendor_id = `VirtualApple`(Rosetta 계열 에뮬레이션 특징), `/Library/Apple/usr/share/rosetta` 존재. **그러나 Docker Desktop `settings-store.json`에는 Rosetta 관련 키가 없어 설정값으로는 확인 못 함 → "Rosetta 사용 여부 미확정(VirtualApple 근거로 추정)"**. 설정은 바꾸지 않음.
- swegemma 0.2.7. 채점 호출: `swegemma.harness.verification.verify_task` 그대로(src/control_grade.py). EvalConfig = 하네스 기본값 + sandbox='docker', image 위와 동일, wheels_dir=data/raw/wheels, snapshots_dir=data/raw/snapshots, tasks_path=data/raw/tasks.jsonl, concurrency=4, display_mode='quiet'(바꾼 필드는 이게 전부). 컨테이너 기본: 네트워크 none, 4 GB, 2 CPU.
- 실행 일시: 2026-10-02 14:42:16 ~ 15:14:22 KST (본 채점). 하네스 코드·정답 patch·test_patch 수정 없음. 재실행 없음(각 (id, 조건) 1회). 단 시험 채점(게이트 5개×2)은 별도 폴더 `results/controls_v1_gate/`에 있고, 본 채점과 resolved·exit code가 10/10 동일.

## 2. 저장소별 유지/제외 (n=39/129)

| 저장소 | 전체 | 유지 | 제외 | 유지+제외==전체 |
|---|---|---|---|---|
| fastapi/fastapi | 67 | 1 | 66 | OK |
| Textualize/rich | 48 | 38 | 10 | OK |
| psf/requests | 13 | 0 | 13 | OK |
| encode/httpx | 1 | 0 | 1 | OK |
| 합계 | 129 | 39 | 90 | 39+90 == 129 OK |

유지 조건: empty.resolved==False 그리고 gold.resolved==True 그리고 두 조건 모두 harness error 없음.

## 3. 제외 사유 분류 (90개, 분류는 gold 로그 문자열 근거; 우선순위 e→b→c→a→f→d)

| 분류 | 과제 수 | 대표 id / 로그 근거 |
|---|---|---|
| (a) gold FAIL — 테스트 실패 | 9 (rich 7, requests 2) | requests_6644: `1 failed in 0.03s` (`assert '/v:h' == '//v:h'`); requests_7205: `4 failed, 202 passed, 13 skipped` |
| (b) gold FAIL — 설치/임포트/픽스처 오류 | 76 (fastapi 66, requests 8, rich 1, httpx 1) | fastapi_11194: `ModuleNotFoundError: No module named 'typing_inspection'`; requests_7328: `recursive dependency involving fixture 'httpbin' detected` (+ `194 errors`) |
| (c) gold FAIL — JUnit 검증 실패(exit 0인데 탈락) | 1 (rich) | rich_3486: exit 0, `20 passed, 1 skipped`, error=`Required test node did not pass: test_traceback_finely_grained_missing` |
| (d) empty PASS | 4 (requests 3, rich 1)* | requests_7309, requests_7315 (빈 패치도 exit 0 + JUnit 통과). rich_3468도 empty PASS |
| (e) harness error/timeout | 0 | — |
| (f) 기타 | 0 | — |

*(d) 4개 id: requests_7309, requests_7315, requests_7427, rich_3468 — 모두 gold도 PASS인데 빈 패치도 exit 0 + JUnit 통과(= 테스트가 변경 없이 통과). empty PASS 전체 목록(summary 출력 'empty PASS ids')과 동일.

### (b)의 세부 (모듈 누락 근거, 로그 문자열 집계)
- `typing_inspection` 누락만: 56, `typing_inspection`+`dirty_equals`: 6, `dirty_equals`만: 3, `inline_snapshot`+`typing_inspection`: 1 (fastapi 66개).
- fixture 재귀(`recursive dependency involving fixture 'httpbin'`): 8 (requests).
- `ModuleNotFoundError: attr`: 1 (rich_3472), httpx_3672: `AttributeError: module 'httpx' has no attribute 'Stream'` (collection error; 아래 교차확인 불일치 과제).

### 원인에 대한 관찰 (조사했고, 해결하려고 고치지 않았음)
- fastapi 66/67 제외의 직접 원인: 컨테이너에 pydantic 2.13.4 휠은 설치되나 그 의존 패키지 `typing_inspection`이 `data/raw/wheels`(124개)에 **없음**(`ls data/raw/wheels | grep -i typing_insp` 결과 없음). `dirty_equals`·`inline_snapshot`·`attrs`도 없음. 네트워크 none + `--no-index` 설치라 채울 방법이 없다. 이것은 공식 공개 데이터의 휠 구성 때문에 하네스 경로(verify_task)에서 재현되는 현상이며, discussion/744611(FastAPI 정답 패치가 로컬에서 통과 못함)과 일치한다. **Kaggle 실제 채점 환경에서 같은 문제가 있는지는 로컬에선 확인 불가**(미확인).
- 이 때문에 V1은 rich 38 + fastapi 1 = 39개로 rich 편중이다(요구된 "유지 수가 적어도 정상 결론"에 해당).
- requests: httpbin 픽스처 재귀(`tests/conftest.py`의 `def httpbin(httpbin)`가 pytest-httpbin 플러그인 없이 자기 자신을 참조) → 모든 requests 과제 제외.

## 4. sample_verification 교차 확인 (12개 과제, seed 0)
`analysis/sample_verification_crosscheck.py` → `results/controls_v1/sample_verification.jsonl`. 기준: base exit != 0 and patch exit == 0 (JUnit 검증 없음, 하네스 기본 경로: 이 하네스 함수는 자체 EvalConfig/휠 해석을 쓰며 `setup.py not found` 경고가 매번 출력됨 — 같은 이미지·스냅샷 사용).

| 항목 | 값 |
|---|---|
| 비교 과제 수 | 12 (fastapi 4, rich 4, requests 3, httpx 1) |
| verify_task 기준(empty FAIL & gold PASS)과 판정 일치 | 11/12 |
| 불일치 | httpx_3672: sample_verification base 1 / patch 0 → 통과, verify_task는 empty·gold 모두 exit 2(`httpx has no attribute 'Stream'`) → 제외 |
| 참고 | requests 3개는 sample_verification의 exit code 4(base/patch 동일, 두 경로 모두 FAIL이라 판정은 일치) |

불일치 1개는 verify_task가 test_patch 적용 후 의존성/설정을 다시 세팅(`install_test_dependencies`, `setup_workspace_test_config(overwrite=True)`)하는 단계가 sample_verification 쪽에 없어서 생긴 차이로 **추정**(코드 읽기 수준, 미검증). 판정은 규정대로 verify_task.

## 5. 시험 채점(게이트)과 시간
- 시험: `data/valset/gate_ids.txt` = random.Random(0) 선택 — fastapi_14964, fastapi_15030, rich_3006, rich_3469, requests_7328 × {empty, gold}, 동시 4. 10회 평균 25.2초(empty 25.0 / gold 25.3), 최대 35.0초, 전체 소요 1분 6.8초(snapshots 등 준비 포함). **gold PASS = 1/5 (rich_3006만)** → 0개가 아니므로 규정상 block 조건 아님. 그래도 fastapi 2개 모두 `typing_inspection` 누락으로 실패하는 것을 확인(위 3 참조). 예상 시간 = 25.2 × 258 ÷ 4 = 1626초 ≈ 0.45시간 (6시간 기준 이내) → 본 채점 진행.
- 본 채점 실측: 258회, 평균 27.9초/회, 최대 326.1초(rich_4006 empty; 두 번째 257.1초 rich_3772 empty), 합계 7201초. 동시 4 + 호스트 부하로 벽시계 **32분 6초**(14:42:16→15:14:22; 예상 27분 대비 약 +18%). 동시 실행 4 선택 이유: 게이트가 2 CPU×4=8 ≤ 10코어, 4GB×4=16GB ≤ 24GB(Docker VM 메모리 22.9GiB)로 여유 있고, 예상 시간이 이미 6시간보다 훨씬 짧아 5로 올릴 이득이 작음.
- 스냅샷 129개 `data/raw/snapshots/*.tgz` 다운로드: 총 21G(`du -sh`), `.tgz` 그대로 둠, 실패 0.
