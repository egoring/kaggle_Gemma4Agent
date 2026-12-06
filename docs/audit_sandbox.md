# 공식 샌드박스 감사: Kaggle CPU 커널 129과제 빈/정답 채점 vs 로컬 V3 (t_621917c8)

CPU 전용, GPU 쿼터 0, 대회 제출 없음. 숫자만 낸다. "논문 중심 / 리소스 소개 위주" 결정은 reviewer와 사용자가 한다.

## 방법
- 커널 `weense/gemma4-audit-sandbox`(private). 생성기 `src/make_audit_kernel.py` → `kernels/audit_sandbox/`(`audit_sandbox.py`, `kernel-metadata.json`), 로직 `src/audit/audit_lib.py`, 템플릿 `src/audit/audit_template.py`.
- metadata는 abv2 커널과 같다(docker_image 고정값, wheelhouse dataset, competition_sources, enable_internet=false). 다른 점은 `enable_gpu:false`, `machine_shape`·`model_sources` 없음뿐(테스트 `test_metadata_matches_abv2_except_gpu`).
- 경로 탐색·S0 진단 트리·wheel_guard·wheelhouse 설치는 abv2와 같은 코드(`src/lora_p1/inputs.py` 내장 + 같은 설치 블록). vLLM·에이전트 없음.
- 채점: `EvalConfig(sandbox="subprocess", wheels_dir=DATA_DIR/"wheels"(대회 기본 휠, 추가 휠 없음), tasks·snapshots=대회 입력)`, 공식 `verify_task`(호출은 `src/control_grade.py grade_one`과 같다). 129과제 × {empty, gold} × 2회, 동시 `min(4, cpu_count)`. `timeout_seconds`는 swegemma 기본(명령 타임아웃 300초; abv2는 번들 값 240을 썼으나 이 감사는 번들이 없어 기본값을 썼다).
- 출력은 과제 ID, resolved, exit code, duration, harness_error, 오류 앞 500자뿐(테스트 출력·패치 없음). 과제마다 즉시 flush, 10.5h 가드(새 검증은 10h10m 이후 시작 안 함, 1건 상한 20분).

## 판정 규칙(결과 보기 전에 고정, 변경 없음)
- 로컬 V3 = V3b 환경: on_startup 48과제는 `controls_v3b_old_r1/r2`, 나머지 81과제는 `controls_v3_r1/r2`. 로컬 조건 판정은 두 회차가 같아야 PASS/FAIL.
- FP = Kaggle empty PASS(두 회차) & 로컬 empty FAIL. FN = Kaggle gold FAIL(두 회차) & 로컬 gold PASS. D = FP∪FN 과제 수. Kaggle 유효 = empty FAIL & gold PASS(두 회차 일치).
- 구현·테스트: `analysis/audit_compare.py`, `tests/audit/test_audit.py`.

## 실행
- 사전: 생성기 2회 sha 동일(push한 최종 버전 audit_sandbox.py sha256 `b0e2edae…61f5`, 3회 생성 동일), 테스트 14 passed, DRYRUN(과제 2×{empty,gold}×2회) 완주, 로컬에서 swegemma 0.2.11 하네스를 PYTHONPATH로 얹어 실제 `verify_task` 경로 스모크.
- **push 1 (v1) ERROR**: 설치 후 `from swegemma.models.registry import setup_gemma_model_registry` → ModuleNotFoundError. 커널의 하네스는 swegemma **0.2.11**·adk-submission 0.2.13인데(로컬 V3는 0.2.7로 채점) 0.2.11에는 그 함수가 없다. 환경 오류라 한 번 고쳐 재push: `adk_submission.ModelRegistry()`를 쓴다(채점은 모델을 쓰지 않는다). 첫 실패 로그: `results/audit_sandbox_push1_fail/`.
- **push 2 (v2) COMPLETE**. 커널 total_elapsed 2,746.5초(45.8분; 설치 87.8초, r1 22.1분, r2 21.5분). 완료 **516/516**(`harness_error` 행·시간 상한 초과·예외 0). cpu_count 4, 동시 4. 하네스 swegemma 0.2.11, adk-submission 0.2.13, google-adk 1.36.1, python 3.12.13. wheels 폴더 key `241ab06d8e24`(124개; 로컬 `data/raw/wheels`와 같은 key). 원 결과 `results/audit_sandbox/`(git 제외), 비교 출력 `results/audit_sandbox/compare.txt`·`compare.json`.

## 결과 (규칙대로)
| 항목 | 값 |
|---|---|
| Kaggle 회차 간 일치율 | 258/258 = 1.0000 (불안정 0) |
| FP (가짜 통과) | 2: fastapi_14851, requests_6644 (둘 다 Kaggle exit 0/0, 로컬 1/1) |
| FN (가짜 실패) | 34: fastapi 31, requests 3 (Kaggle exit 2/2(fastapi)·1/1(requests), 로컬 0/0) |
| **D = FP+FN 과제 수** | **36** (25/36은 비교군이 구 starlette를 쓴 on_startup 과제) |
| 로컬 불안정 / 결과 없음 | 0 / 0 |
| fastapi_14851 FP 재현 | **예** (Kaggle empty PASS 두 회차, gold PASS; 로컬 empty FAIL) |
| V2 멤버 중 FP/FN | 1 (fastapi_14851) |
| V3b 멤버 중 FP/FN | 32 (FN 31개 fastapi + 14851) |

저장소별 | 과제 | Kaggle 유효 | 로컬 V3b 유효 | 겹침
---|---|---|---|---
fastapi | 67 | 29 | 60 | 28
httpx | 1 | 0 | 0 | 0
requests | 13 | 0 | 0 | 0
rich | 48 | 41 | 38 | 38
합계 | 129 | 70 | 98 | 66

## 해석 시 주의 (숫자의 구성; 규칙은 바꾸지 않았다)
1. **FN 34 중 25는 on_startup 과제**다(D=36의 25/36은 비교군이 구 starlette를 쓴 on_startup 과제다). 이 과제들의 로컬 V3b 판정은 starlette 구버전 휠 폴더(`wheels_v3_fastapi_old`, 대회 기본 휠이 아님)에서 얻었고, Kaggle 쪽 채점 환경은 대회 기본 휠 설치본이 아니라 Kaggle 이미지 전체다(subprocess 모드는 휠·repo 설치를 건너뜀. `docs/audit_cause.md` "원인"). 즉 "로컬 환경을 일부러 바꿨기 때문에 생긴 차이"가 D에 들어 있다. 나머지 FN 9: fastapi_14953·14962·14964·14978·15023·15030, requests_7309·7315·7427.
2. 보조(사후, D에 쓰지 않음, `analysis/audit_compare_supp.py`): Kaggle r1을 대회 기본 휠 계열 Docker 대조군과 비교하면 FP는 3개로 같고(fastapi_14077, 14851, requests_6644; 14077은 V3b 로컬이 구버전 starlette에서 empty PASS라 규칙 FP에서 빠진다) FN은 3(vs controls_v1)~9(vs controls_v3_r1/r2). 반대로 "Kaggle gold PASS & 로컬 Docker gold FAIL"이 fastapi 중심으로 33(vs v1)/24(vs v3) 있다. **원인은 `docs/audit_cause.md`(t_9ad31838)에서 하네스 소스와 Kaggle 실행으로 확인했다**: swegemma `harness/container_setup.py` L512(`install_editable_package`)·L529(`install_test_dependencies`)는 `SubprocessManager`이면 곧바로 return하고, `setup_container_wheels`는 휠을 `/wheels`에 복사만 한다(`sandbox/subprocess.py` L488 env는 `PYTHONPATH=<workspace>`뿐). 즉 subprocess 모드는 휠·repo 설치를 건너뛰고 채점 환경 = Kaggle 이미지 전체(969개 패키지)다. 근거: 프로브 658/658 호스트 경로, venv 로컬 패키지 0개. pip 부재는 원인이 아니다. Docker gold 로그의 `No module named 'typing_inspection'`은 "기본 휠 Docker에서 첫 번째로 실패한 모듈"일 뿐 충분조건이 아니다(typing_inspection이 있는 controls_v3_r1에서도 H1 분모 28개 중 gold PASS 8개).
3. **하네스 버전 교락은 종결**: 로컬 V3는 swegemma 0.2.7, Kaggle 커널은 0.2.11이라 두 하네스는 같지 않았다(이 문서 앞쪽의 "같은 코드"는 커널 설치·호출 코드가 abv2와 같다는 뜻이지 하네스 버전이 같다는 뜻이 아니다). 이번에 `.venv_h0211`(0.2.11)로 S 47과제 × {empty, gold}를 로컬 Docker에서 대회 기본 휠로 채점한 결과 controls_v1(0.2.7)과 판정 쌍이 다른 과제는 **0/47**(칸 단위 0/94)이다. `swegemma/sandbox/subprocess.py`도 0.2.7과 0.2.11에서 diff 0줄이다. 즉 판정 차이는 하네스 버전이 아니라 샌드박스(호스트 패키지 상속)에서 나온다.
4. Kaggle 오류 한 줄은 전부 비어 있다(오류 문자열 없이 exit code만 다름: 실패한 gold는 fastapi exit 2, requests exit 1).

## 재현
```
.venv/bin/python src/make_audit_kernel.py            # kernels/audit_sandbox 재생성(결정적)
tests/run_tests.sh tests/audit -q                     # 14 passed
.venv/bin/python analysis/audit_compare.py            # results/audit_sandbox/audit 읽음
.venv/bin/python analysis/audit_compare_supp.py       # 보조(사후)
```
