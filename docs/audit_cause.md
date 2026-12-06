# 샌드박스 차이 원인 확인: Kaggle 재채점 + 환경 덤프 + site-packages A/B (t_9ad31838)

CPU 전용, GPU 쿼터 0, 대회 제출 없음, 하네스 소스 수정 없음. 숫자만 낸다. 이어받은 것: 감사 t_621917c8(`docs/audit_sandbox.md`), 최종점검 t_9f1f6836.
테스트 출력은 `results/audit_cause/`(git 제외)와 private 커널 출력에만 있다. 이 문서에는 과제 ID, exit code, 모듈명, 오류 종류 한 줄만 옮겼다.

## 방법
- 대상 집합 S = (Kaggle 감사 r1 판정과 controls_v1이 다른 과제) ∪ (r1과 controls_v3_r1이 다른 과제) + 일치 대조. 과제 판정은 (empty, gold) 쌍으로 비교했다(valid 여부만이 아니라 한 칸만 달라도 포함). 생성: `src/audit/select_s.py` → `configs/audit_cause_S.json/.txt`(결과 보기 전에 고정). **|S| = 47** (fastapi 37, requests 4, rich 6), 채점 188행 = 47 × {empty, gold} × {A, B}.
- **대조 4개 (본문 6개와 다름)**: 대조 조건은 "r1·controls_v1·controls_v3_r1 판정이 모두 같고 valid"인데, fastapi는 이 조건의 과제가 1개(fastapi_15661)뿐이다(rich 38). 규칙을 바꾸지 않고 있는 만큼만 뽑아(fastapi 1 + rich 3, 시드 0) 대조 4개로 했다. 대조 판정 기준은 6/6이 아니라 4/4다.
- 커널 `weense/gemma4-audit-cause`(private, CPU, enable_gpu=false, metadata는 audit_sandbox와 같다). 생성기 `src/make_audit_kernel.py --mode cause`, 템플릿 `src/audit/cause_template.py`, 로직 `src/audit/cause_lib.py`. py sha256 `9b4a9aa834fdedbb3f335b00a631e6e7ac55f4b4697a88ab7e512a57d9d8f42e`(2회 생성 동일). audit_sandbox 모드의 출력 바이트는 그대로(`b0e2edae…61f5`).
- **A** = 감사와 같은 기본 설정(Evaluator 기본 `SubprocessManager`, `system_site_packages=True`). **B** = `SubprocessManager(timeout_seconds=300, system_site_packages=False)`를 같은 Evaluator 흐름에 주입(타임아웃은 Evaluator가 쓰는 식과 같은 값 300). 하네스 파일은 수정하지 않았다(생성자 인자만 다르다. 정리 직전 프로브를 위해 인스턴스의 `stop`만 감쌌다).
- 덤프: 조건마다 샌드박스 1개(`venv/pyvenv.cfg`, `_host_env.pth`, python 버전·`sys.path`, `pip list`)와 호스트 `pip list`, 그리고 **채점 과제마다** 샌드박스 정리 직전 모듈 7종(`typing_inspection`·`attr`·`pydantic`·`pydantic_core`·`starlette`·`urllib3`·`pygments`)의 `__file__`·버전 프로브(`probes.jsonl` 188행).
- 로컬: `.venv_h0211`(swegemma 0.2.11)로 S × {empty, gold}를 Docker(`swebench-sandbox:latest`, linux/amd64)에서 대회 기본 휠(`data/raw/wheels`)로 1회 채점(`results/audit_cause/local_h0211/`, 94행). `src/control_grade.py`는 0.2.11에 없는 `setup_gemma_model_registry`를 빈 `ModelRegistry`로 대체하는 import 폴백만 추가했다(0.2.7 동작 그대로).
- 사전 검사: 테스트 29 passed(`bash tests/run_tests.sh tests/audit -q`: 기존 14 + 신규 15), 생성기 sha 2회 동일, 가짜 입력 DRYRUN 완주(덤프·프로브 훅 포함).
- 실행: push **1회**(v1) COMPLETE. 재push 없음.

## 실행 결과
| 항목 | 값 |
|---|---|
| 커널 | COMPLETE, total_elapsed 563.5초(9.4분; 휠 설치 84.1초) |
| 완료 | **188/188** (A 94, B 94; 시간 상한·예외·harness_error 0) |
| 하네스 | swegemma 0.2.11, adk-submission 0.2.13, google-adk 1.36.1, adk-eval-core 0.1.0, python 3.12.13, wheels key `241ab06d8e24`(124개, 로컬과 같음) |
| 동시 | cpu 4, 동시 4 |
| **대조 유지** | **4/4** (fastapi_15661, rich_3006, rich_3518, rich_3905: A 판정 = 감사 r1 판정). A = 감사 r1이 S 47과제 전체에서 **47/47** → 실행 유효 |
| **H1 (규칙대로)** | **28/28 = 100%** (기준 ≥ 90% 충족). 분모 = 감사 r1 valid & controls_v1 비valid인 fastapi 28. 28개 모두 A gold PASS, A 샌드박스에서 `typing_inspection`이 호스트 경로로 import, B gold FAIL |
| 로컬 0.2.7 ↔ 0.2.11 | 판정 쌍이 다른 과제 **0/47** (칸 단위 0/94) |

호스트(Kaggle 노트북, `/usr/bin/python3` 3.12.13, 969개 패키지):
- `typing_inspection` 0.4.2 → `/usr/local/lib/python3.12/dist-packages/typing_inspection/` (있음)
- `attrs`(`attr`) 26.1.0 → `/usr/local/lib/python3.12/dist-packages/attr/` (있음)
- 같은 경로에서 `pydantic` 2.12.3, `pydantic_core` 2.41.4, `starlette` 0.52.1, `urllib3` 2.5.0, `pygments` 2.20.0, `pytest` 8.4.2. 대회 기본 휠에는 `typing_inspection`·`attrs`가 없고 `pydantic` 1.10.15/2.13.4, `pydantic_core` 2.46.4, `urllib3` 2.7.0, `pytest` 6.2.5/8.3.4/9.1.1이 있다.
- 샌드박스 A의 `pyvenv.cfg`: **`include-system-site-packages = true`**, 명령 `python3 -m venv --without-pip --system-site-packages`. `_host_env.pth`가 있고 내용은 빈 줄뿐이다(Kaggle의 `sys.path`에는 `site-packages`라는 이름의 경로가 없고 `dist-packages`라서 pth에 적히는 것이 없다). 그래도 A의 `sys.path`에는 `/usr/local/lib/python3.12/dist-packages`와 `/usr/lib/python3/dist-packages`가 들어 있다(venv의 system-site-packages 기능).
- 샌드박스 B의 `pyvenv.cfg`: `include-system-site-packages = false`, `_host_env.pth` 없음, `sys.path`에 `dist-packages` 없음.
- 샌드박스 venv 로컬 패키지는 0개(`pip list --local`이 빈 목록)이고 venv에 pip는 없다(`--without-pip`). **pip 부재는 원인이 아니다**: 하네스는 subprocess 모드에서 pip가 있어도 휠·repo를 설치하지 않는다(아래 "원인").

## 원인 (하네스 소스 근거, swegemma 0.2.11; 0.2.7 `.venv`에도 같은 줄)
- `harness/container_setup.py` L512 `install_editable_package`와 L529 `install_test_dependencies`는 `SubprocessManager`이면 곧바로 `return`한다. `setup_container_wheels`는 휠을 `/wheels`에 복사만 한다. `sandbox/subprocess.py` L488 실행 env는 `PYTHONPATH=<workspace>`뿐이다.
- 따라서 **subprocess 모드는 하네스가 휠·repo 설치를 건너뛴다. 채점 환경 = Kaggle 이미지 전체**(호스트 969개 패키지: pydantic 2.12.3, starlette 0.52.1, pytest 8.4.2, requests 2.32.4). 대회 기본 휠은 샌드박스에 0개 설치된다.
- 실행 데이터 근거: A 프로브 658/658이 호스트 dist-packages 경로, 샌드박스 venv 로컬 패키지 0개.
- Docker(기본 휠 설치)와 판정이 갈리는 이유는 "휠 일부를 호스트가 보충해서"가 아니라 두 환경의 패키지 집합 전체가 다르기 때문이다.

## 과제별 결과 (표: `results/audit_cause/compare.txt`, 쌍은 empty/gold, P=resolved)
분류: `host_env` = A와 로컬 0.2.11 Docker가 다른 칸에서 Docker gold 로그의 첫 실패 모듈(`No module named X`)이 호스트에 있음 / `same_as_docker` = A = 로컬 / `unexplained`. **`host_env`의 모듈명은 "기본 휠 Docker에서 처음 실패한 모듈"이지 원인이 아니다.**
칸 규칙: gold 칸에서 A PASS & Docker FAIL이고 Docker 로그에 `No module named X`가 있으며 X가 호스트에 설치돼 있으면 `host:X`로 표시한다. empty 칸 차이에는 이 규칙을 쓰지 않는다.
충분조건 아님: typing_inspection 휠이 들어 있는 controls_v3_r1에서 H1 분모 28개 중 gold PASS는 8개, 비모듈 실패(inline_snapshot·on_startup 등)는 20개다(`analysis/audit_cause_compare.py` 출력의 h1_v3_gold_pass).

| 분류 | 과제 | 수 | 기본 휠 Docker 첫 실패 모듈(원인 아님) |
|---|---|---|---|
| host_env | fastapi 11194, 13537, 13920, 14258, 14301, 14306, 14372, 14419, 14448, 14458, 14463, 14479, 14487, 14492, 14616, 14786, 14794, 14873, 14986, 15280, 15588, 15589, 15800, 5077, 5624, 9425, 9555, 9753 | 28 | `typing_inspection` (Docker gold 로그 ModuleNotFoundError, A는 호스트 0.4.2) |
| host_env | rich_3472 | 1 | `attr` (Docker gold 로그 `No module named 'attr'`, A는 호스트 attrs 26.1.0) |
| same_as_docker | fastapi 14953, 14962, 14964, 14978, 15023, 15030 (전부 F/F), fastapi_15661, rich_3006, rich_3518, rich_3905 (F/P, 대조) | 10 | — (대회 기본 휠 Docker와 A가 같다. 이 6개는 controls_v3(다른 휠 폴더)에서만 gold PASS였다) |
| unexplained | fastapi_14077, fastapi_14851 | 2 | gold 칸은 Docker 첫 실패 모듈이 `typing_inspection`이나 **Kaggle empty가 PASS**(A P/P)인 이유는 모른다 |
| unexplained | requests_6644, 7309, 7315, 7427 | 4 | 아래 |
| unexplained | rich_3468, rich_4079 | 2 | 아래 |

합계: host_env 29, same_as_docker 10, unexplained 8 (= 47). (칸 단위 한 칸이라도 설명 못한 과제를 unexplained로 센다.)

### 미설명 과제와 한 줄 원인 후보 (후보는 가설이다. 이번 실행으로 확정하지 않았다)
- requests_7309(A F/F, Docker P/P): A의 실패 traceback 경로가 호스트 `/usr/local/lib/python3.12/dist-packages/requests/utils.py`다(AttributeError 계열, 테스트 6건 실패). 후보: repo 미설치(container_setup.py L512 return) + `PYTHONPATH=workspace` + src 레이아웃이라 repo의 requests가 잡히지 않고, 테스트가 **호스트 requests 2.32.4**를 import한다(7309는 tail에서 경로 확인). 7315·7427도 A가 F/F, Docker P/P로 같은 패턴이지만 이 둘은 tail에서 경로를 확인하지 못했다(후보만).
- requests_6644(A P/P, Docker F/F): 같은 후보의 반대편 — 호스트 requests를 import하면 패치 유무와 무관하게 통과(empty PASS)한다. Docker는 empty·gold 모두 테스트 1건 FAIL(모듈 부재가 아님, exit 1)이다. 이 과제는 repo 패치가 import되는지에 따라 갈린다는 후보 외에 확인한 것이 없다.
- rich_3468(A F/P, Docker P/P): Docker에서는 empty가 PASS(98 passed)이고 A에서는 `BrokenPipeError` 관련 1건이 FAIL. 후보: stdout 파이프 처리가 Docker exec와 subprocess에서 다르다(Docker 쪽이 이상한 쪽).
- rich_4079(A F/P, Docker F/F): Docker gold 1건 FAIL은 ANSI 색상 출력 차이(pygments 스타일 렌더링). 후보: 휠 폴더/호스트의 pygments 버전 차이(호스트 2.20.0, 대회 휠에 2.20.0·2.21.0 둘 다 있음).
- fastapi_14077·14851(A P/P): Kaggle empty PASS의 원인. 후보: 호스트의 새 starlette 0.52.1·pydantic 2.12.3 조합에서 수정 전 코드도 테스트를 통과(14851은 이전 감사에서도 FP 재현).

## 해석과 한계 (중요)
1. **B는 교락됐다.** B 행의 pytest 부재 **47/47**(`No module named pytest`), B gold PASS **0/47**, 호스트 sitecustomize 오류 메시지(`No module named 'wrapt'`)가 매 실행마다 찍힌다. B에서는 venv에 pip가 없고 호스트 패키지도 안 보이므로 **pytest 자체가 없어서** 모든 과제가 실패한다. 그래서 B의 gold FAIL이 `typing_inspection` 부재 때문이라고 말할 수 없다. 규칙대로 센 H1 28/28은 형식상 충족이지만, 대조 4개(rich 3·fastapi 1; Docker에서는 gold PASS)도 B에서 FAIL이라 **B는 Docker의 대용으로 쓸 수 없다**(B = 로컬 Docker 쌍이 39/47인 것은 대부분 둘 다 F/F라서다). 같은 사정으로 "B가 Docker와 같다"는 근거로도 쓰지 않았다.
2. 교락 없는 증거는 두 가지다. (a) A 샌드박스의 프로브: S 47과제 전부에서 모듈 7종이 모두 샌드박스 venv가 아니라 호스트 `dist-packages`에서 import된다(47/47; B 프로브는 658건 전부 'missing')(venv는 빈 상태: 하네스가 휠·repo를 설치하지 않는다). (b) 로컬 Docker 0.2.11의 gold 로그: S 47 중 `typing_inspection` 부재 36과제, `attr` 부재 1과제. 이 둘로 [사후 보조] H1b = A gold PASS & Docker gold FAIL & 그 모듈이 호스트에 있음 → **28/28**. H1b는 "Docker 첫 실패 모듈이 호스트에 있다"는 뜻일 뿐 원인 증명이 아니다(typing_inspection이 있는 v3_r1에서도 gold PASS 8/28). 원인은 위 "원인" 절(하네스가 설치를 건너뜀).
3. 규칙 대비 사후 변경 정리: S 선택, 대조(4/4), H1 정의(28/28)는 사전 규칙 그대로다. "host_env" 분류와 H1b는 B 교락을 본 뒤 추가한 사후 분석이다(원래 초안은 B = Docker를 설명 기준으로 썼으나 B가 무효라 폐기했다). 판정 기준 숫자는 바꾸지 않았다.
4. 영향: Kaggle에서 gold가 통과하는 fastapi 28과제는 "대회 기본 휠이 작동해서"가 아니라 "Kaggle 이미지 패키지로 채점해서"다. 반대로 숨은 채점이 같은 subprocess 샌드박스라면 로컬 Docker(기본 휠)에서 FAIL로 나오는 과제도 Kaggle에서는 통과할 수 있다. 숨은 채점의 샌드박스 종류와 호스트 이미지는 확인하지 못했다.
5. 0.2.7 ↔ 0.2.11 차이는 0/47이다. 하네스 버전 교락은 종결(`docs/audit_sandbox.md`).
6. **B는 설계상 무정보다.** subprocess 모드는 아무것도 설치하지 않으므로 `system_site_packages=False`이면 pytest도 없다. B 조건 설계는 reviewer 스펙의 결함이었고 coder 책임이 아니다. 추가 Kaggle 실행은 필요 없다(하네스 소스로 확정). H1 28/28은 "규칙상 충족, B 다리는 무정보"로 읽는다.

## 재현
```
.venv/bin/python src/audit/select_s.py configs/audit_cause_S.json   # S, 대조, H1 분모
.venv/bin/python src/make_audit_kernel.py --mode cause                # kernels/audit_cause 재생성(결정적)
bash tests/run_tests.sh tests/audit -q                                # 29 passed
.venv_h0211/bin/python src/control_grade.py --ids-file configs/audit_cause_S.txt --conditions empty gold --concurrency 4 --out-dir results/audit_cause/local_h0211
kaggle kernels output weense/gemma4-audit-cause -p results/audit_cause
.venv/bin/python analysis/audit_cause_compare.py --json results/audit_cause/compare.json
```
