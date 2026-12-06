# Gemma4 작업총정리

## 1. Phase 0 (kanban t_2a101bf0, 2026-10-02, coder-bot)

### 한 일
- 폴더 구조·git init·.gitignore·`.git/info/exclude`(AGENTS.md) 설정.
- 소형 파일만 다운로드(`src/dl_small.py`, 목록은 `kaggle competitions files --page-size 200 --csv` + `--page-token` 순회로 524개 확인: snapshots 129 / embeddings 127 / graphs 127 / wheels 124 / sample_submission 10 / docker 4 / HARNESS_README.md / sandbox/setup.py / tasks.jsonl). snapshots·graphs·embeddings는 받지 않음. 하네스 휠 5개는 `kaggle datasets download metric/gemma-4-developer-agent-wheelhouse -f ...`.
- `.venv`(Python 3.12.15, 근거 `swegemma` Requires-Python >=3.12) 구성, 휠 5개 설치(vLLM 미설치) → `docs/harness_api.md`.
- `src/check_bundle.py`(공식 함수만 호출) — 세 번들 모두 PASS(아래).
- EDA(`analysis/eda_phase0.py` → `docs/eda_phase0.md`), 공개 노트북 조사(`docs/public_notebooks.md`, 17개), 제출 방식(`docs/submission_mechanics.md`).
- 번들 빌드: `submissions/v1_public_top/`(+zip), `submissions/v0_sample/`(+zip).

### 중요한 사실(이 카드 중 reviewer-bot 지시 반영)
- v1_public_top = Black Cat 노트북 셀 5 `ANCHOR`의 5개 파일(eval_config.yaml 없음). 결정적 zip(`src/build_zip.py`, Black Cat package()와 동일 방식).
- **zip sha256 = f3534769cd8c7761b8ae83722b0f2fd381c0349587a10e84bd63e0554a4a7aa4 == ANCHOR_SHA256 (일치).**
- romanrozen 노트북 코드로 재생성한 5개 파일의 sha256이 ANCHOR와 모두 일치(`docs/public_notebooks.md` 비교표). 0.12의 근거는 Black Cat 본문 표.
- 제출 경로(파일 직접 vs 노트북): 미확인(`docs/submission_mechanics.md`). 제출 시도 안 함.

### 번들 zip (md5 / 바이트 수)
| 번들 | zip 바이트 | md5 | sha256 |
|---|---|---|---|
| submissions/v1_public_top.zip | 3,277 | 74e4de3934bd3fee3bf0e2d9b4af530c | f3534769cd8c7761b8ae83722b0f2fd381c0349587a10e84bd63e0554a4a7aa4 |
| submissions/v0_sample.zip | 175,156 | bebe8ae947350613a7ebab332279f631 | 68daef7faebd4ab424888afbf0c1ab9d773a8e3b419f7428006cf80c23b1cfec |

v0_sample.zip은 `src/build_zip.py`(결정적 방식)으로 만든 것이라 `shutil.make_archive` 결과와 바이트가 다를 수 있다(내용은 동일).

### check_bundle.py 결과 (공식 validate_directory + compile_submission, 모델 서버 불필요)
| 번들 | (a) validate | (b) compile / root | 압축해제 바이트 (3 GiB 대비) | (d) 허용외 확장자 |
|---|---|---|---|---|
| data/raw/sample_submission | PASS (10파일) | PASS / swe_baseline_agent | 442,238 (0.0137%) | 0 |
| submissions/v0_sample | PASS (10파일) | PASS / swe_baseline_agent | 442,238 (0.0137%) | 0 |
| submissions/v1_public_top | PASS (5파일) | PASS / swe_coder (tools: run_command, read_file, edit_file, write_file, get_status, submit_patch, code_analyzer) | 4,577 (0.0001%) | 0 |

원문 출력: 터미널 로그(`.venv/bin/python src/check_bundle.py <dir>`); 세 번 모두 `== RESULT: PASS`.

### v0_sample vs v1_public_top 차이
| | v0_sample (공식 sample + Ryan sampling) | v1_public_top (0.12 번들) |
|---|---|---|
| 파일 수 | 10 (adapters 2개, eval_config.yaml 포함) | 5 (adapters·eval_config·skills 없음) |
| 루트 에이전트 | swe_baseline_agent | swe_coder |
| 코더 도구 | 9개 + code_analyzer_agent (graph 도구 3개 포함) | 6개 + code_analyzer (graph 도구는 분석기에만) |
| adapter | main_lora(코더), tool_lora(분석기) | 없음 |
| sampling | temp 0.2, top_p 0.95, max_out 16384, thinking 4096, include_thoughts true | temp 0.2, top_p 0.95, top_k 40, max_out 8192, thinking 4096, include_thoughts false |
| eval_config | 60초/10호출/1분/50턴 (샘플 값) | 없음(하네스 기본: 300초/100호출/60분) — Ryan 노트북 L238-240 기본값 근거 |
| 프롬프트 | system.md 3,888B, analyzer.md 527B | system.md 2,517B, analyzer.md 1,111B |

경고(공개 노트북 주장, 미검증): 무수정 샘플은 제출 시 error, 샘플 eval_config(1분)로는 0.00, 어댑터 가중치가 no-op이라는 보고(zhukovoleksiy). v0_sample은 비교 기준용이며 제출 후보가 아니다.

### 미완/주의
- `AGENTS.md`: 쓰기 시도가 보호 파일 승인 프롬프트 타임아웃으로 차단됨(무응답=불허). 재시도·우회하지 않았다. 부록 A 본문(`<EDA>` 채움)을 `analysis/AGENTS.md.proposed`에 두었으니 사용자/오퍼레이터가 `AGENTS.md`로 복사해야 완료기준 1이 충족된다. `.git/info/exclude`에는 AGENTS.md 이미 등록.
- `data/valset/valset_v1.txt`: 이 카드 범위 밖(비어 있음).
- git 커밋은 하지 않음.

## 2. Phase 0b (kanban t_d37219f1, 2026-10-02, coder-bot) — 제출용 노트북 + 사실 반영 (제출 금지)

### 한 일
- `src/make_submit_kernel.py`가 `kernels/submit_v1_public_top/`(`submit_v1_public_top.py` script + `kernel-metadata.json`)를 생성. 스크립트는 번들 5개 파일 내용을 문자열로 넣어 결정적 zip(이름 정렬, 1980-01-01, DEFLATED, create_system 3, 0o644)을 `/kaggle/working/submission.zip`으로 쓰고 sha256 불일치 시 raise. 맨 위 주석에 출처(romanrozen, lucifer19; 라이선스 미표기).
- 메타데이터: id weense/gemma4-agent-submit-v1-public-top, is_private true, GPU/TPU/인터넷 off, competition_sources ["gemma-4-developer-agent"], 다른 소스 없음.
- 로컬 드라이런(경로만 치환): 3277 bytes, sha256 f3534769…7aa4 일치.
- `kaggle kernels push` **1회**(재push 없음) -> "Kernel version 1 successfully pushed". 최종 버전 번호 = **1**. 약 20초 후 status KernelWorkerStatus.COMPLETE.
- `kaggle kernels output`: 받은 파일 = submission.zip(3277 B) + 커널 로그 1개(커널 출력 파일은 zip 1개뿐). 로컬 sha256 = f3534769cd8c7761b8ae83722b0f2fd381c0349587a10e84bd63e0554a4a7aa4 (ANCHOR와 일치). 커널 로그에도 "sha256 OK; /kaggle/working: ['submission.zip']".
- 사실 반영: `docs/submission_mechanics.md` §1(노트북 출력 방식, staff 근거 URL+문장), §2(미확인 유지), `analysis/AGENTS.md.proposed` §1-6 런타임 게이트(순차 실행)·§5 한 줄 추가(diff는 두 곳뿐).

### 제출 명령 (미실행)
    kaggle competitions submit -c gemma-4-developer-agent -k weense/gemma4-agent-submit-v1-public-top -f submission.zip -v 1 -m "v1_public_top anchor sha f3534769"
(`-k` 노트북, `-v` 노트북 버전, `-f` 노트북이 만든 출력 파일명, `-m` 메시지 필수. 하루 1회 제한이므로 사용자가 지시할 때만 실행.)

## 3. Phase 1 (kanban t_e62b9b8a, 2026-10-02, coder-bot) — 검증 세트 V1 대조군 채점 (GPU 0)

### 한 일
- Docker 데몬 기동, amd64 이미지 빌드(`data/build_ctx/` 컨텍스트, digest sha256:03ab9389…53, Architecture amd64). Rosetta 설정 키는 settings-store.json에 없음(VirtualApple CPU 근거로 추정만 가능, 설정 변경 없음).
- 스냅샷 129개 다운로드(`src/dl_snapshots.py`, 21G, 실패 0, 소요 약 45분(13:54→14:40경, 개략)).
- `src/control_grade.py`(verify_task 직접 호출, empty/gold, 재시작 가능, progress.json), `src/select_gate.py`(seed 0 게이트 5과제), `analysis/valset_v1_summary.py`, `analysis/sample_verification_crosscheck.py`.
- 시험 채점 10회: 평균 25.2초, 예상 본 채점 약 0.45시간 → 진행. 본 채점 258회: 평균 27.9초, 최대 326.1초, 벽시계 32분 6초(동시 4).

### 결과 (조건: 공식 verify_task, linux/amd64 이미지, empty/gold 각 1회, 129과제)
- V1 유지 n=39/129 (fastapi 1/67, rich 38/48, requests 0/13, httpx 0/1). `data/valset/valset_v1.txt`.
- 제외 90: (a) 테스트 실패 9, (b) 설치/임포트/픽스처 76, (c) JUnit 1, (d) empty PASS 4, (e) 0, (f) 0. 상세는 `docs/valset_v1.md`.
- 핵심 원인: fastapi 66/67이 `typing_inspection`(일부 `dirty_equals`, `inline_snapshot`) 휠 부재로 gold가 수집 단계에서 실패(`data/raw/wheels`에 없고 네트워크 none). requests는 httpbin 픽스처 재귀. 하네스·정답 patch·판정 기준은 수정하지 않았다.
- sample_verification 교차: 12과제 중 11개 판정 일치, 불일치 1(httpx_3672).

### 한계·미확인
- Kaggle 실제 채점 환경에서 fastapi 휠 부재가 같은 식으로 재현되는지는 로컬로 알 수 없음. V1이 rich 편중(38/39).
- 재실행하지 않았으므로 판정 안정성(재현성) 미측정.
- `analysis/AGENTS.md.proposed`는 현재 AGENTS.md 복사본 + §1-1 끝에 V1 확정 한 줄만 추가(`diff AGENTS.md analysis/AGENTS.md.proposed` = 해당 1줄).

## 4. Phase 1b (kanban t_06736621, 2026-10-02, coder-bot) — 검증 세트 V2 (휠 보충 후 대조군 재채점, GPU 0)

### 한 일
- 참고 조사(공개 Kaggle 데이터셋 3개, 판정에 안 씀) → 휠 후보 확정. `data/raw/wheels_extra/` 14개(버전 고정·근거·라이선스는 `NOTICE.md`), `data/raw/wheels_v2/` = 원본 124 + extra 14 = 138(하드링크). 원본 124개 sha256 불변 확인.
- `src/control_grade.py`에 `--wheels-dir`(기본 `data/raw/wheels` = V1과 동일) 추가만 했다.
- 회차: 1차 V1 (b) 76개 → gold PASS 12/76; 2차 python_multipart·ujson·orjson 추가로 fastapi 3개 회복; 최종 129×{empty,gold} 전체 재채점 1회 → **V2 = 47/129**(fastapi 9, rich 38, requests 0, httpx 0). `data/valset/valset_v2.txt`, `docs/valset_v2.md`, `analysis/valset_v2_summary.py`.

### 결과 (조건: 공식 verify_task, linux/amd64 이미지, empty/gold 각 1회, 129과제, wheels_v2(138), 동시 4)
- V1 39 → V2 47. V1 유지 39 전부 유지, 새로 +8(전부 fastapi: 14258, 14372, 14851, 14986, 15280, 15588, 15589, 15800). 제외 82: (a)17 (b)58 (c)1 (d)5 (e)0 (f)1 (g)0.
- 안정성(gold 재채점, seed 0, 10개): 불안정 0.
- V1 게이트 5과제 기본 인자 재실행: resolved·exit 10/10 동일.

### 실패·한계 (숨기지 않음)
- **inline_snapshot을 넣으면 rich 38개 중 32개가 empty PASS로 뒤집힘**(3차 전체 실행, ablation으로 원인 패키지 분리). 그래서 inline_snapshot(+asttokens, executing)을 뺀 최종 실행을 V2로 삼았다. 이 때문에 fastapi `inline_snapshot` 누락 30개는 (b)로 남는다. 비공개 채점 환경에 inline_snapshot이 있는지는 로컬 확인 불가 — 사용자 판단 필요. 메커니즘은 미확인.
- 보충으로 풀리지 않는 것: requests 8개(하네스가 pytest_httpbin 주입을 제외), fastapi `Router.__init__ … on_startup` 25개(원인 미확인, 추정은 새 starlette와의 불일치).
- V2도 rich 편중(38/47=81%). fastapi는 9/67. 표본 안정성은 10/47만 확인.
- 3차 실행(`results/controls_v2_attempt1_inline_snapshot/`)은 V2 판정에 쓰지 않았고, 최종 실행은 (id, 조건) 재선택이 아니라 휠 구성이 다른 별개의 전체 실행이다.
- `analysis/AGENTS.md.proposed`: V1 한 줄 뒤에 V2 문장 추가(diff 한 줄). AGENTS.md 자체는 수정하지 않음.

## 5. kanban t_76899f08 (2026-10-02, coder-bot) — control_grade 휠 캐시(TMPDIR) 오염 방지 (GPU 0)

### 문제
하네스 `container_setup._build_unpacked_wheels_tar`가 `tempfile.gettempdir()/swegemma_sp_cache_v8/sp_base.tar`를 고정 이름으로 캐시하고 휠 폴더와 무관하게 재사용한다. 기본 TMPDIR 캐시(13:59)는 V1 원본 124개 휠로 만들어져, TMPDIR 지정 없이 `--wheels-dir data/raw/wheels_v2`를 돌리면 조용히 V1 휠로 채점된다. `/tmp/swegemma_sp_cache_v8/sp_base.tar`(15:52)는 inline_snapshot 포함 구성이라 이것도 오염원.

### 변경 (하네스 코드는 수정 안 함)
- `src/control_grade.py`: `EvalConfig` 생성 전에 `tempfile.tempdir = <ROOT>/<--tmp-root>/<wheels_key>/`(자동 생성). wheels_key = 폴더 안 `*.whl`의 (파일명 + 파일 sha256)을 파일명순으로 이어 붙인 문자열의 sha256 앞 12자. 시작 시 `wheels_key`·휠 개수를 stdout과 `progress.json`(`wheels_key`, `wheels_count`)에 기록. 새 인자 `--tmp-root`(기본 `.cache/swegemma_tmp`)만 추가, 기존 인자·기본값·출력 형식 그대로.
- `.gitignore`에 `.cache/`. `docs/valset_v2.md` §1에 TMPDIR 조건 문단 추가. 검증 스크립트 `analysis/check_tmpkey.py`.

### 검증 (기본 TMPDIR의 오염 캐시는 지우지 않고 남긴 상태; 끝난 뒤에도 13:59, 42158592 bytes 그대로)
1. wheels_key: `data/raw/wheels` → A=`241ab06d8e24`(124개), `data/raw/wheels_v2` → B=`51724b99f11f`(138개), A≠B. 각 키 폴더 sp_base.tar 최상위 항목: `typing_inspection` A 없음 / B 있음(`typing_inspection`, `typing_inspection-0.4.2.dist-info`); inline_snapshot은 둘 다 없음.
2. V1 게이트 5과제×{empty,gold}, 기본 인자 → `results/_check_tmpkey_v1`: `results/controls_v1_gate`와 resolved·exit 10/10 동일.
3. V2 신규 fastapi 8개×{empty,gold}, `--wheels-dir data/raw/wheels_v2` → `results/_check_tmpkey_v2`: `results/controls_v2`와 resolved·exit 16/16 동일(empty 전부 FAIL, gold 전부 PASS).
4. sha256 전후 비교(src/, docs/, data/valset/, results/ 로그 제외 파일, 하네스 `swegemma/harness/*.py`): 변경은 `src/control_grade.py` 하나뿐(문서 두 개는 편집 전 해시를 잡았으므로 아래 참고).

### 비고
- 결과 폴더 `results/_check_tmpkey_v1/`, `results/_check_tmpkey_v2/`는 완료기준 증빙으로 유지(`.cache/swegemma_tmp/`도 재사용 가능한 캐시). 필요 없으면 지워도 됨.
- 기본 TMPDIR과 `/tmp`의 오염 캐시는 요청대로 그대로 두었다. control_grade는 이제 이 경로를 쓰지 않는다.

## 첫 제출 결과 (2026-10-02)
- 제출 id 56765653, 2026-10-02 04:30:18 UTC, 채널 weense/gemma4-agent-submit-v1-public-top v1, 번들 v1_public_top(zip sha256 f3534769cd8c7761b8ae83722b0f2fd381c0349587a10e84bd63e0554a4a7aa4, md5 74e4de3934bd3fee3bf0e2d9b4af530c), eval_config 없음.
- 상태 COMPLETE, 공개 점수 **0.10** (약 6/58과제, 공개 과제 수 58은 추정). 12시간 제한 안에 끝냈다(초과 시 오류 처리). 채점에 걸린 정확한 시간은 미확인(08:07 UTC에는 아직 PENDING).
- 같은 바이트의 번들이 받은 공개 점수: Black Cat 0.12, romanrozen 포크(Geremie Yeo) 0.08, 우리 0.10. 범위 0.08~0.12 = 약 ±1~2과제로, 제출 1회의 이항 잡음 수준이다. 그래서 LB만으로 1~2과제 차이를 판정하지 않는다(AGENTS §0).
- 공개 LB(2026-10-02 다운로드, 1,442팀): 우리 529위, 0.10 동점 277팀(287~563위). 0.12 동점 188팀.
- GPU 쿼터 차감 여부: 차감 없음(사용자가 쿼터 화면으로 확인). 제출은 하루 1회 제한만 받는다.

## v2_timecap15 번들 + 제출용 노트북 (2026-10-03, 제출 전)
- 번들 `submissions/v2_timecap15/` = v1_public_top 5파일 바이트 그대로 + `eval_config.yaml`(`evaluation:\n  max_time_minutes: 15`) 1개. 바뀐 것 한 종류(eval_config). `diff -r` = "Only in v2_timecap15: eval_config.yaml" 한 줄. v1 폴더·zip(sha256 f3534769…7aa4)·v1 커널 생성 결과(sha 79baf882…/3eb35d2b… 전후 동일)는 그대로.
- check_bundle PASS. 채점기 방식(yaml.safe_load → evaluation.get) 파싱: max_time_minutes=15, timeout_seconds/max_tool_calls/max_turns=None(`analysis/read_eval_config.py`).
- zip `submissions/v2_timecap15.zip`: 3422 bytes, sha256 e09e212bd8c1555e3fe277c8e998acc418037f53b8d0f5f691dbcd5935c7fce0, md5 1a3ac510bb8c782d1aea5d15074c7b47.
- 커널 `weense/gemma4-agent-submit-v2-timecap15` 버전 1 (private, GPU/TPU/인터넷 off, competition_sources=gemma-4-developer-agent). `src/make_submit_kernel.py`에 인자(번들명, 기대 sha) 추가(생략 시 v1 동작 동일). 상태 COMPLETE, `kernels output`의 submission.zip 1개 sha256 = 로컬 v2 zip과 동일.
- 제출 명령(미실행, 사용자 결정 후 실행): `kaggle competitions submit -c gemma-4-developer-agent -k weense/gemma4-agent-submit-v2-timecap15 -f submission.zip -v 1 -m "v2_timecap15 = v1 + max_time_minutes 15, sha e09e212b"`

## 제출 기록과 사용자 지시 (최종점검 기준 6 보완)
- 제출은 모두 사용자의 Discord 지시 후 reviewer-bot이 실행했다. 원문 기록은 Discord 스레드 1555418846876147772에 있다.
- 56765653 (2026-10-02 04:30:18 UTC): 사용자 지시 "직접 복사해주고 제출해줘" 직후. 번들 v1_public_top(sha256 f3534769…7aa4). 공개 0.10.
- 56786869 (2026-10-03 01:44:34 UTC): 사용자 지시 "일단 제출해줘" → 번들 선택 질문 → "A로 일단 해보자" 직후. 번들 v2_timecap15 = v1 + eval_config.yaml(max_time_minutes 15)(sha256 e09e212b…ce0), 커널 weense/gemma4-agent-submit-v2-timecap15 v1. 결과 대기.

## v2 제출 결과 (2026-10-03)
- 제출 56786869, 2026-10-03 01:44:34 UTC, 번들 v2_timecap15(= v1_public_top + eval_config.yaml max_time_minutes 15, zip sha256 e09e212b…ce0), 카넬 weense/gemma4-agent-submit-v2-timecap15 v1.
- 상태 COMPLETE, 공개 점수 **0.08** (약 5/58과제). 12:51 UTC 확인 시 완료. 03:48 UTC에는 PENDING이었으므로 채점 소요는 2h04m~11h07m 사이(정확한 시간 미확인). 12시간 초과 오류는 아니었다.
- v1(0.10)과 차이 −0.02 ≈ −1과제. 같은 v1 바이트가 받은 공개 점수 범위 0.08~0.12 안이므로 시간 제한 15분의 효과는 "차이 없음"(AGENTS §0, 최종점검 t_aa47e2c1: LB 1회 제출로 ±3과제 미만은 구분 불가).
- 공개 LB(2026-10-03 12:51 UTC, 1,515팀): 우리 최고 0.10, 560위.
- 최종 2개 선택 후보는 아직 정하지 않음(사용자 결정).

## v3_timecap5 번들 + 제출용 노트북 (2026-10-03, 제출 전·제출 안 함)
- 번들 `submissions/v3_timecap5/` = v2_timecap15 6파일 바이트 그대로 복사 + `eval_config.yaml`만 `max_time_minutes: 15 → 5`. `diff -r` v2↔v3 = eval_config.yaml 해당 한 줄뿐. 목적: 과제당 5분×120과제 = 10시간 상한(과제당 셋업 여유 약 60초, 채점기 셋업 시간 미측정)(다음 실험의 안전장치). v1·v2 폴더·zip 불변(v1 f3534769…7aa4, v2 e09e212b…ce0 재확인).
- check_bundle PASS(validate, compile root_agent=swe_coder, 4,611 B, 금지 확장자 0). eval_config yaml 파싱: max_time_minutes=5, 그 외 필드 없음(max_tool_calls·max_turns·max_steps = None).
- zip `submissions/v3_timecap5.zip`(`src/build_zip.py` 결정적): 3421 bytes, sha256 455d86d6198f146ba84c1eefa8e46ef65abd2edb1dc754f50a8770535787bf65, md5 840ed9393548e524553d38a6b4e2b68c.
- 커널 `weense/gemma4-agent-submit-v3-timecap5` 버전 1 (private, GPU/TPU/인터넷 off, competition_sources=gemma-4-developer-agent). 스크립트 수정 없이 `make_submit_kernel.py v3_timecap5 <sha>`로 생성. 상태 COMPLETE, `kernels output`의 submission.zip 1개 sha256 = 로컬 v3 zip과 동일.
- 제출 명령(**미실행**, 사용자 결정 후): `kaggle competitions submit -c gemma-4-developer-agent -k weense/gemma4-agent-submit-v3-timecap5 -f submission.zip -v 1 -m "v3_timecap5 = v2 with max_time_minutes 5, sha 455d86d6"`
- 참고: 이 절 추가 전부터 문서에 미커밋이던 "v2 제출 결과" 절도 같은 커밋에 포함됨.
- v3 제출 56809908, 2026-10-04 00:19:24 UTC, 사전 확인: UTC 날짜 10/4·당일 제출 0건·커널 출력 sha256 455d86d6 == 로컬.

## v4_think1024 번들 + 제출용 노트북 (2026-10-04, 제출 전·제출 안 함)
- 목적: 생각(thinking) ON의 효과. 대조군은 v3_timecap5. 판정은 LB 1회라 큰 변화만 본다(§0: LB만으로 개선 주장 금지, V2 미측정).
- 번들 `submissions/v4_think1024/` = v3 6파일 바이트 그대로 복사 + `configs/sampling.yaml` 두 줄만 변경(thinking_budget 4096→1024, include_thoughts false→true). `diff -r` v3↔v4 = 그 두 줄뿐. 메인·code_analyzer가 같은 sampling.yaml을 !include하므로 둘 다 적용(의도). agent yaml 불변. eval_config 5분 유지. v1/v2/v3 zip sha256 불변(f3534769…/e09e212b…/455d86d6…).
- check_bundle PASS (validate, compile root_agent=swe_coder, 4,610 B, 금지 확장자 0).
- 하네스 오프라인 확인(모델 서버 미사용): 번들을 check_bundle과 같은 경로로 compile한 뒤 각 에이전트의 LiteLlm._additional_args와 `adk_submission.resolvers.generation.apply_thinking_config_to_model(model, generate_content_config)` 결과를 출력(임시 프로브, 삭제함).
  - v3: swe_coder·code_analyzer 모두 extra_body = {chat_template_kwargs:{enable_thinking:False}} (budget 없음).
  - v4: swe_coder·code_analyzer 모두 extra_body = {chat_template_kwargs:{enable_thinking:True}, thinking_token_budget:1024}.
- zip `submissions/v4_think1024.zip`(`src/build_zip.py`): 3420 bytes, sha256 18b5856b21af1b55b0c8ad89643a7e245bed7967def6bf59af62daabdef34f7b, md5 4ce39fc5d8ae4111fdf4dd670c2a0c2d.
- 커널 `weense/gemma4-agent-submit-v4-think1024` 버전 1 (private, GPU/TPU/인터넷 off, competition_sources=gemma-4-developer-agent). `make_submit_kernel.py v4_think1024 <sha>`로 생성(스크립트 수정 없음; 생성된 스크립트 주석의 DESC 문구는 도구 고정 문구라 부정확하나 동작 무관). 상태 COMPLETE, `kernels output` submission.zip sha256 = 로컬 v4 zip.
- 제출 명령(**미실행**, 사용자 결정 후): `kaggle competitions submit -c gemma-4-developer-agent -k weense/gemma4-agent-submit-v4-think1024 -f submission.zip -v 1 -m "v4_think1024 = v3 + thinking ON budget 1024, sha 18b5856b"`
- 미측정: V2 런타임·성능, 생각 ON 시 vLLM의 thinking_token_budget 지원 여부(서버 미기동), GPU 미사용.

## v3 제출 결과 (2026-10-04)
|- 제출 56809908, 2026-10-04 00:19:24 UTC, 번들 v3_timecap5(= v2 + max_time_minutes 15→5, zip sha256 455d86d6…), 카널 weense/gemma4-agent-submit-v3-timecap5 v1.
|- 상태 COMPLETE, 공개 점수 **0.05** (약 3/58과제). 11:31 UTC 확인 시 완료(채점 소요 ≤11h12m, 정확한 시간 미확인). 12시간 초과 오류 없음.
|- 추세: v1(제한 없음) 0.10 →6과제 → v2(15분) 0.08 →5 → v3(5분) 0.05 →3. 쌍별 차이는 LB 잡음 안이다(실제 6/58일 때 3 이하가 나올 확률 0.137, 5/58이면 0.252, 이항 n=58). 단 3개가 같은 방향이므로 시간 제한이 짧을수록 손해는 가설로 뒀다(판정 아님, AGENTS §0).
- 사전에 정한 기준(0.08~0.12 = 문제없음, ≤0.03 = 5분이 너무 짧음)의 중간 값이라 결론을 보류했다. v4_think1024(5분 + 생각 ON)는 이 결과를 보고 제출 여부를 사용자가 정한다.
- 공개 LB 최고 점수는 v1 0.10 그대로.

## v5_hsiaosuan013 번들 + 제출용 노트북 (2026-10-04, 기준 교체(앵커), 제출 전·제출 안 함)
- 사용자 결정(2026-10-04): 공개 0.13 번들을 새 기준(앵커)으로 삼는다. v1 계열(0.10/0.08/0.05)과는 구조가 통째로 달라 "한 가지 변경"이 아니라 **기준 교체**다. 이후 실험은 v5 위에서 한 번에 한 종류씩 바꾼다.
- 출처: https://www.kaggle.com/code/hsiaosuan/gemma-developer-agent-0-13-submission (작성자 hsiaosuan, Version 2 of 2, API lastRunTime 2026-10-01T11:56:39.943Z). 본문: "0.13 on the public leaderboard (October 3, 2026)".
- 라이선스: Apache-2.0. 확인 방법: 노트북 페이지 License 항목 문구("This Notebook has been released under the Apache 2.0 open source license.", 브라우저 직접 확인). `kaggle kernels pull` 메타에는 필드 없음. NOTICE.md §3에 기록.
- 원본 확보: `kaggle kernels pull` → 노트북 PAYLOAD(base64) 디코드 → `data/raw/public/hsiaosuan013/original_submission.zip`(git 제외). 4,667 B, sha256 6b3ebb33f2688515a5493ed299248ca169501d33e283facd0453d4af0a6a92f6 = 노트북 코드의 EXPECTED_SHA256과 일치. zip testzip OK, 멤버 10개, AGENTS.md 이름 0개.
- 번들 `submissions/v5_hsiaosuan013/` = 원문 zip 풀기만 함. 파일별 sha256 원문 멤버 vs 우리 폴더 **10/10 일치**(agent.yaml, configs/{sampling,explore_sampling}.yaml, eval_config.yaml, prompts/{system,explore}.md, skills/{swe-workflow,verify-before-submit}/SKILL.md, sub_agents/{coder,explore}.yaml).
- 구조: SequentialAgent `swe_workflow` = explore(planner; 읽기 전용: run_command, read_file, get_code_neighbors, get_code_subgraph; thinking_budget 1024; temp 0.1; 출력 repair_plan) → swe_agent(coder; read_file, edit_file, run_command, get_status, submit_patch + SkillToolset[swe-workflow, verify-before-submit]; thinking_budget 2048; temp 0.2). LoRA 없음. 예산(eval_config): timeout_seconds 60 / max_tool_calls 60 / max_time_minutes 5 / max_turns 100. 5분×120과제 = 10시간 상한(§1-6의 8.4시간 기준보다 큼 — V2 런타임 미측정, 공개 0.13 제출이 채점 완료된 사례이나 본 번들의 우리 측정은 아님).
- check_bundle PASS (validate files=10, compile root_agent=swe_workflow SequentialAgent, 5,871 B, 금지 확장자 0). 스킬 2개 인식(SkillToolset skills: swe-workflow, verify-before-submit).
- 생각 설정(오프라인 프로브, 임시 스크립트 삭제): compile 후 explore·swe_agent 모두 extra_body = {chat_template_kwargs:{enable_thinking:False}}; `apply_thinking_config_to_model` 적용 뒤에도 동일(thinking_budget 1024/2048이 yaml에 있으나 include_thoughts False라서 budget이 extra_body에 반영되지 않음). 이 번들에서 sub_agents는 AgentTool 래핑이 아니라 SequentialAgent 하위 LlmAgent로 컴파일되어 래핑 경로는 없음.
- zip `submissions/v5_hsiaosuan013.zip`(`src/build_zip.py`): 4667 bytes, sha256 3dffd6adb51745d9d3bacacf7f48aa0f1afb1e06b81ad67908b819f8a316e678, md5 bf2faaa73919b10dcaab8ff47438f5c6. 원문 zip과 sha가 다른 것은 타임스탬프·순서 차이로 정상이며 근거는 파일별 10/10 일치.
- 커널 `weense/gemma4-agent-submit-v5-hsiaosuan013` 버전 1 (private, GPU/TPU/인터넷 off, competition_sources=gemma-4-developer-agent). `make_submit_kernel.py v5_hsiaosuan013 <sha>`로 생성(스크립트 수정 없음; 생성 스크립트 주석의 DESC/출처 문구는 도구 고정 문구라 이 번들에는 부정확하나 동작 무관). 상태 COMPLETE, `kernels output` submission.zip sha256 = 로컬 v5 zip(3dffd6ad…).
- 제출 명령(**미실행**, 사용자 결정 후): `kaggle competitions submit -c gemma-4-developer-agent -k weense/gemma4-agent-submit-v5-hsiaosuan013 -f submission.zip -v 1 -m "v5_hsiaosuan013 = public 0.13 anchor, sha 3dffd6ad"`
- 주의(해석 한계): 본문이 주장하는 0.13은 저자의 여러 제출 중 최고값일 수 있다(본문도 "어떤 변경이 점수를 만들었는지는 확정하지 않는다"고 적음). **우리 1회 재측정이 필요**하며, 그 전에는 v1(0.10)보다 낫다고 말하지 않는다. LB 1과제 ≈ 0.017 잡음(AGENTS §0).

## v6_locate 번들 + 오프라인 위치 찾기 평가 (kanban t_036628fd, 2026-10-05, GPU 0·제출 안 함)
- 변경: `submissions/v6_locate/` = v5 10파일 바이트 그대로 + (신규) `skills/locate/SKILL.md`, `skills/locate/scripts/locate.py`, (변경) `sub_agents/explore.yaml` +2줄(`skills:` / `- skills/locate`), `prompts/explore.md` +1줄(0번 단계). diff -r v5↔v6 = 이 4건뿐. §3.5의 "스킬" 한 종류로 묶음(스킬 + 호출 지시). 에이전트 레벨 ablation(스킬 on/off)은 GPU가 필요해 10/23 이후로 미룸. **스킬이 해결률을 올리는지는 미측정**이고, 아래 수치는 파일 위치 적중률(Hit@k)뿐이다.
- locate.py: stdlib + git만, 저장소/모듈 이름 하드코딩 0(`grep -i fastapi|starlette|rich|requests|httpx|pydantic` = 0줄), 네트워크·쓰기 없음, 예외 시 한 줄 오류 + exit 0. 식별자 추출 → `git grep -n -F` → idf 점수(+def/class +2·idf, 경로 직접 언급 +5, tests/docs 등 ×0.3) → top-k 출력(≤1,800자).
- 평가기 `src/locate_eval.py`: 질의 = problem_statement 앞 1,500자(고정). 정답 = `patch`의 .py. B0 = 가장 긴 식별자 하나로 `git grep -c -F`, 매치 수 내림차순. 분할 dev=129−V2=82, held-out=V2 47. 스냅샷은 과제 하나씩 scratch에 풀고 즉시 삭제(잔여 0 확인, 동시 최대 349~351 MB). 스냅샷 전부 `.git` 포함이라 임시 `git init`은 0건.
- **개발 이력(정직 보고)**: (1) 첫 구현을 dev에서 측정: ours Hit@1/3/5 = 0.402/0.500/0.512, 후보 0개 25/82(식별자가 없는 짧은 PR 제목 위주). (2) 식별자로 아무것도 못 찾을 때만 일반 단어(길이≥5 빈출 6개)로 재검색하는 fallback 추가(일반 규칙, 저장소 규칙 아님). dev 재측정: 0.476/0.671/0.707. 이 조정은 dev만 보고 했고 held-out은 이 시점까지 한 번도 실행하지 않았다. (3) 확정 = locate.py sha256 `c733c9cd869a85ab94ab56456fef8ecb95b03b71a29c8d0f5ca9f95003356f56`(held-out 실행 2026-10-05 20:26:30 KST; 번들 커밋 = 이 문서를 포함한 \"bundle: v6_locate (+locate skill, offline Hit@k)\" 커밋, 해시는 자기 참조라 문서에 못 적고 `git log`로 확인), **1회만**. held-out 후 상수 변경 없음.
- 결과(질의 1,500자, dev 82 / held-out V2 47, 로컬 arm64 mac):

| 분할 | n | 방법 | Hit@1 | Hit@3 | Hit@5 |
|---|---|---|---|---|---|
| dev | 82 | ours | 0.476 | 0.671 | 0.707 |
| dev | 82 | B0 | 0.146 | 0.220 | 0.244 |
| held-out | 47 | ours | 0.319 | 0.596 | 0.638 |
| held-out | 47 | B0 | 0.085 | 0.128 | 0.149 |

| 분할 | 저장소 | n | ours@1 | @3 | @5 | B0@1 | @3 | @5 |
|---|---|---|---|---|---|---|---|---|
| dev | rich | 10 | 0.500 | 0.700 | 0.700 | 0.100 | 0.200 | 0.200 |
| dev | httpx | 1 | 1.000 | 1.000 | 1.000 | 0 | 0 | 0 |
| dev | fastapi | 58 | 0.414 | 0.586 | 0.638 | 0.121 | 0.155 | 0.190 |
| dev | requests | 13 | 0.692 | 1.000 | 1.000 | 0.308 | 0.538 | 0.538 |
| held-out | rich | 38 | 0.368 | 0.579 | 0.632 | 0.079 | 0.105 | 0.132 |
| held-out | fastapi | 9 | 0.111 | 0.667 | 0.667 | 0.111 | 0.222 | 0.222 |

- 완료기준: (1) held-out Hit@5 0.638 < 0.70 → **미달**; ours−B0 = +0.489 ≥ +0.10 → 충족. Hit@1 0.319(기준 없음). (2) |0.707−0.638| = 0.069 ≤ 0.15 충족(다만 dev 수치 자체가 dev 튜닝 1회 후 값). (3) 로컬 129과제 실행시간 p50 0.10s / p95 0.45s / max 0.64s, 출력 길이 max 1,792자(≤1,800), 오류 0, 후보 없음 0 — 충족. (4) 일반성 grep 0줄 충족. n이 작은 저장소(httpx 1, held-out fastapi 9)는 참고만.
- 한계: Hit@5는 "정답 .py 중 하나라도 top5"라 다중 파일 과제가 유리하다. 질의가 PR 제목뿐인 과제는 일반 단어 fallback이라 정밀도가 낮고, held-out 놓친 17건의 원인 분석은 하지 않았다(held-out 보고 튜닝 금지). 에이전트가 실제로 이 출력을 활용하는지는 GPU 실행 없이는 모른다.
- 샌드박스 실측: `swebench-sandbox:latest`(= Dockerfile.sandbox 이미지, linux/amd64, Python 3.13.16, git 2.47.3; Mac arm64 위 에뮬레이션), `--memory 4g --cpus 2`, 스냅샷을 `/workspace`에 읽기 전용 마운트. 실행 코드는 ADK `_SkillScriptCodeExecutor._build_wrapper_code(skill, 'scripts/locate.py', {'text': ...})`가 만든 문자열 그대로(공개 함수가 아닌 private 메서드를 .venv의 adk로 직접 호출, 실행기만 docker로 대체) `python3 /tmp/run.py`. held-out 가장 큰 fastapi_15800: exit 0, 0.89 s, 출력 1,040자 정상(후보 상위가 scripts/*.py여서 이 과제의 적중 여부는 확인 안 함). 가장 작은 rich_3061: exit 0, 0.87 s, 1,438자 정상. 둘 다 ≤30 s. 단 이 2건의 출력 품질은 노이즈가 많다(rich_3061은 `Text.extend_tabs` 정의가 아닌 일반 `extend` 줄이 상위) — 아래 수치와 같은 특성.
- 번들: check_bundle PASS(validate files=12, compile root_agent=swe_workflow, explore 도구 목록에 SkillToolset 포함, 16,229 B). zip `submissions/v6_locate.zip` 8,943 B, sha256 99202866890db52374a5600c8375dfd564c6250bc33a751a4f40d7493ef07c30, md5 eda6b725b05a15bfc2e0a9bc886d320d. v1~v5 zip sha256 앞 16자 불변(f3534769/e09e212b/455d86d6/18b5856b/3dffd6ad). `.pyc`가 번들에 들어가 check_bundle이 한 번 FAIL해서 삭제함(평가기에 bytecode 쓰기 금지 추가).
- 커널 `weense/gemma4-agent-submit-v6-locate` 버전 1: private, GPU/TPU/인터넷 off, 상태 COMPLETE, `kernels output` submission.zip sha256 = 로컬 zip. **제출 안 함.**
- 파일: `results/locate_eval/{dev,heldout}.jsonl`, `{dev,heldout}.meta.json`, `summary.md`, `iter/dev_iter1.jsonl`(fallback 전 dev 원본).
- 정정(최종점검 t_bfcd078b): B0는 held-out 47과제 중 38에서 빈 결과를 냈다. 그래서 "ours−B0 = +0.489"는 스킬의 우위가 아니라 B0의 공백 때문이다(B0가 무언가를 찾은 9과제에서는 ours 8/9 vs B0 7/9). 이후 기준선은 B1(식별자 3개 grep)으로 바꿨다.

## v7_locate2 = v6 + locate.py 튜닝 + LORO 검증 (kanban t_a43f41b3, 2026-10-05, GPU 0·제출 안 함)
- 변경: `submissions/v7_locate2/` = v6_locate 12파일 복사 후 `skills/locate/scripts/locate.py` 1개만 변경(`diff -r v6↔v7` = 이 파일 하나). 변경 내용(모두 일반 규칙, 저장소·모듈 이름 grep 0줄): (1) 경로 감점 목록 확장(`test,tests,testing,doc,docs,docs_src,example(s),benchmark(s),bench,scripts,script,tools,bin,ci,.github` + `test_*.py`/`*_test.py`/`conftest.py`) × `W_PEN`, (2) 본체 패키지(루트 또는 `src/` 바로 아래 `__init__.py` 디렉터리 중 `.py` 최다) 가산 × `W_PKG`, (3) 이슈 제목+앞 300자 단어(≥4자, 불용어 제외, ≤8)와 파일명/경로·def/class 이름 일치 점수 `W_NAME×idf`, (4) `--text` 값이 `-`로 시작해도 처리(argparse 제거, `--text=...` 지원). 시간 20 s·출력 ≤1,800자·예외 시 한 줄+exit 0은 유지.
- 평가기 `src/locate_eval2.py`(신규): 과제별 스냅샷을 scratch에 하나씩 풀어 파일별 원점수 성분(v6 기본점수, 감점대상, 본체 패키지, 이름 일치)을 `results/locate_eval2/features.jsonl`에 캐시하고 즉시 삭제 → 격자(27칸)·LORO는 캐시만 사용. 기존 `src/locate_eval.py`·`results/locate_eval/`는 수정 안 함. 질의=problem_statement 앞 1,500자, 정답=patch의 `--- a/` .py. B1 = 같은 추출기의 길이순 상위 3 식별자를 각각 `git grep -c -F` 후 (일치 식별자 수, 총 매치 수, 경로순) 정렬, 식별자 0개면 빈 결과. `src/locate_sandbox_check.py`(신규): 샌드박스 실측.
- LORO 폴드 A=fastapi(67), B=rich(48), C=requests+httpx(14). 폴드별로 나머지 두 폴드에서 Hit@5 최대(동률 Hit@1, 그다음 격자 순서) 가중치를 골라 빠진 폴드에서 평가.

| 폴드 | n | 고른 (w_pen,w_pkg,w_name) | v7 oof Hit@1/3/5 | v6 Hit@1/3/5 | Hit@5 차 | 퇴보 기준(−0.03) |
|---|---|---|---|---|---|---|
| A fastapi | 67 | (0.1,1.5,1) | 0.269/0.552/0.597 | 0.373/0.597/0.642 | −0.045 | **FAIL** |
| B rich | 48 | (0.1,1.0,0) | 0.396/0.604/0.646 | 0.396/0.604/0.646 | 0.000 | PASS |
| C requests+httpx | 14 | (0.1,1.0,0) | 0.714/1.000/1.000 | 0.714/1.000/1.000 | 0.000 | PASS |

| 방법(n=129, Hit@1/3/5) | 값 |
|---|---|
| v6 (고정, results/locate_eval 합침) | 0.419/0.643/0.682 (88/129) |
| **v7 LORO(out-of-fold 합산)** | 0.364/0.620/**0.659** (85/129) |
| v7 in-sample 최선 (0.1,1.0,0) | 0.434/0.659/0.721 (93/129) |
| B1 (새 기준선) | 0.217/0.318/0.364 (47/129) |
| B0 (v6 결과 값 그대로, 참고) | 0.124/0.186/0.209 |

- 완료기준(원문 그대로 수치): (1) v7 LORO − v6 = 0.659 − 0.682 = **−0.023 (기준 ≥ +0.05 미달)**. (2) v7 LORO − B1 = +0.295 (≥ +0.10 충족). (3) 폴드 퇴보: A fastapi −0.045 **미달**(B, C 충족). (4) 캐시 vs 실제 실행 top5: 129/129 일치(순서까지). (5) 실제 locate.py(최종 가중치) 129개: p50 0.10 s / p95 0.46 s / max 0.64 s, 출력 max 1,799자, 오류·비정상 종료·후보 없음 0, 잔여 스냅샷 디렉터리 0 — 충족. 샌드박스 3건 모두 exit 0·≤0.9 s·정상 출력(rich_3061 0.88 s 1,439자, fastapi_15800 0.86 s 1,037자, `-`로 시작하는 `--text` 1건 0.66 s 1,196자·식별자 추출 정상). (6) 일반성 grep 0줄. (7) 번들: check_bundle PASS, zip sha256 897c3a18f8ad7345463a2f7572f81b29d3c35de16f1b75c36879da22fa7ba681 (md5 c0501477138fcac4b85b7898480c377c), v1~v6 zip sha256 앞 16자 불변, 커널 `weense/gemma4-agent-submit-v7-locate2` 버전 1 COMPLETE·private·GPU/인터넷 off·출력 sha256 == 로컬 zip.
- **고른 가중치와 in-sample 표시**: 최종 가중치 (W_PEN, W_PKG, W_NAME) = (0.1, 1.0, 0)은 129개 전체에서 Hit@5가 가장 높은 칸(93/129, (0.3,1.0,0)과 동률 → 격자 순서)이고 **본 데이터로 고른 값(in-sample)**이다. 위 "최종 가중치와 129개 전체 Hit@k"(0.434/0.659/0.721)는 in-sample이며 일반화 추정이 아니다. 일반화 추정은 LORO 0.659뿐이다.
- 해석(실패 포함, 스펙 방어 없음): 일반화 개선은 **관측되지 않았다**(−0.023, fastapi 폴드 −0.045). 이름 일치(W_NAME=1~2)와 본체 패키지 가산(W_PKG>1)은 in-sample 격자에서 모두 Hit@5를 낮췄다(w_name=0 칸 최대 93, w_name=1 최대 91, w_name=2 최대 84; w_pkg 1.5/2.0은 동률 또는 하락). fastapi 폴드는 나머지(rich 등)로 고른 가중치 (0.1,1.5,1)이 fastapi에서 나빴다 → 폴드 간 최적 가중치가 다르다. 감점 목록 확장만 한 칸 (0.3,1.0,0)은 in-sample 93/129로 v6 88/129보다 +5이나 이것도 in-sample이다. 오류 프로파일(Hit@5, 식별자 있음/없음, n=91/38): v6 0.758/0.500, v7 LORO 0.736/0.474, v7 in-sample 0.802/0.526, B1 0.516/0.000. 1위 오답 비율: v6 58%(75/129), v7 LORO 64%, v7 in-sample 57%, B1 78%. 1위가 감점 대상 경로인 과제 수(v7 감점 정의 기준): v6 11, v7 LORO 16, v7 in-sample 5, B1 24. (참고: 작업 지시의 "68%"와 달리 129개 전체 기준 v6 1위 오답은 58%; 68%는 held-out 47 기준.)
- 한계: 이 평가는 폴드 단위가 저장소라 fastapi 67개(52%)가 한 폴드이고 C 폴드는 n=14라 분산이 크다. 에이전트 해결률에 대한 효과는 미측정(GPU 필요, 10/23 이후). Hit@5는 정답 파일이 여럿인 과제에 유리.
- 다음 후보(이번엔 시도 안 함, 격자 밖이라 금지): 폴드별로 최적이 갈린 점으로 보아 이름 일치 점수를 식별자 부재 과제에만 적용하는 방식, 감점 목록과 PEN을 분리한 경로 prior, 질의 길이(1,500자) 변경, fallback 단어 선택 개선.
- 파일: `src/locate_eval2.py`, `src/locate_sandbox_check.py`, `results/locate_eval2/{features.jsonl,grid.json,loro.json,verify.jsonl,verify.meta.json,sandbox.json,summary.md}`, `submissions/v7_locate2/`, `.CHANGES.md`, `.zip`, `kernels/submit_v7_locate2/`. **제출 안 함.**
- 정정(최종점검 t_d2462dd0): A(fastapi) 폴드 −8과제의 원인은 main_pkg='tests'(fastapi 67/67) 하나가 아니다. 이름 일치 점수가 경로 감점을 받지 않는 수식(base×pen + w_name×name)이 함께 작용했다(분해: pkg 1.5 단독 0, name 1 단독 −4, 결합 −8). 사후 0.721(+5)은 전부 fastapi(docs_src/scripts 감점, +6/−1, 단측 p=0.062)에서 나왔고 rich/requests/httpx는 v6와 같다 → 저장소 하나의 효과다. 위치 찾기 튜닝은 여기서 멈추고, 다음 단계는 10/23 이후 GPU 궤적 분석이다.

## v7b_locate3 = v7 + W_PEN 0.1→0.3 + 작업기록 정정 (kanban t_065f542f, 2026-10-05, GPU 0·제출 안 함)
- 변경: `submissions/v7b_locate3/` = v7_locate2 12파일 바이트 복사 후 `skills/locate/scripts/locate.py`의 `W_PEN = 0.1` → `W_PEN = 0.3` 한 줄(상수 주석 포함)만 변경. `diff -r v7_locate2 v7b_locate3` = 이 한 줄뿐. 근거: 최종점검 t_d2462dd0 🟡(b) — 0.1과 0.3은 129 전체와 모든 LORO 폴드에서 동률(Hit@5 93/129)이고 0.1은 격자 순서 때문에 뽑혔을 뿐이다. 비공개 저장소의 `tools/`·`scripts/`·`bin/` 안 본체 코드에 ×0.1을 거는 근거는 없으므로 공개 데이터에서 같다면 덜 공격적인 0.3을 쓴다. 효과 주장 아님(동률).
- 캐시 재계산(`results/locate_eval2/features.jsonl` + `locate.final_score`, 129과제, 가중치 (0.3,1.0,0)): Hit@1/3/5 = 56/85/93 (= grid.json과 일치; (0.1,1.0,0)도 56/85/93으로 동일). `src/locate_eval3.py cache`.
- 0.1 vs 0.3 top5(순서 포함)가 다른 과제 12/129 (`results/locate_eval3/{cache.json,diff.md}`): fastapi_15588, requests_7315, rich_4077, rich_4079, fastapi_14851, fastapi_14786, fastapi_14349, fastapi_15745, fastapi_14297, requests_6629, rich_3470, rich_3063. 이 12개 모두에서 Hit@1·Hit@5 적중 여부가 0.1과 0.3에서 같다(적중 변화 0). 정답 파일의 top5 내 순위도 11개는 동일(fastapi_15588 3, requests_7315 1, rich_4077 미적중, rich_4079 1, fastapi_14851 2, fastapi_14786 미적중, fastapi_14349 4, fastapi_14297 1, requests_6629 1, rich_3470 1, rich_3063 2). 다른 것은 후보 구성(top5 안의 다른 파일) 뿐. 정답이 감점 경로인 과제는 fastapi_15745(정답 4개 중 `docs_src/path_operation_advanced_configuration/tutorial002_py310.py`만 감점 경로)가 유일하며 그 파일은 0.1·0.3 모두 top5 밖이다. 같은 과제에서 `fastapi/openapi/utils.py`가 3위(0.1) → top5 밖(0.3)으로 내려갔으나 `fastapi/routing.py` 1위·`fastapi/applications.py` 2위는 그대로여서 적중은 유지. top5 집합이 같고 순서만 다른 과제는 2개(requests_7315, rich_3063).
- 실제 실행(v7b locate.py, 129과제, arm64 mac, 서브프로세스, 스냅샷 하나씩 풀고 즉시 삭제): top5가 캐시 (0.3,1.0,0)와 순서까지 129/129 일치(집합 129/129). 시간 p50 0.10 s / p95 0.46 s / max 0.64 s, 출력 길이 max 1,765자, 비정상 종료 0·오류 출력 0·후보 없음 0, 실제 실행 Hit@1/5 = 56/93, 잔여 스냅샷 디렉터리 0. locate.py sha256 b6ec0842…ac2a. 파일: `results/locate_eval3/{verify.jsonl,verify.meta.json}`.
- 합성 점검(정보용, 판정 기준 아님): scratch 가짜 git 저장소(`tools/cli_core.py`에 `def parse_widget_spec`, `pkg/__init__.py`, `pkg/other.py`, `tests/test_x.py`), 이슈 텍스트 "parse_widget_spec crashes on empty input". W_PEN 0.1: top5 = [tools/cli_core.py] (1위, score 0.33). W_PEN 0.3: top5 = [tools/cli_core.py] (1위, score 0.99). 정답이 두 설정 모두 top5에 든다. 후보가 1개뿐인 단순한 구성이라 순위 비교의 정보량은 작다(감점 강도에 따른 절대 점수만 다름). 저장소는 점검 후 삭제. `results/locate_eval3/synth.txt`.
- 번들: check_bundle PASS(files=12, compile root_agent=swe_workflow). `.pyc`·`__pycache__` 0. 저장소 이름 grep(`fastapi|starlette|rich|requests|httpx|pydantic|typer|textual`) locate.py 0줄. zip `submissions/v7b_locate3.zip` 10,654 B, sha256 4e2dab9f036f4725cda674b3dadd4cbf631e8617fe66f4e34fc64cf36674a735, md5 88ebf5c81d51e9a0c67bceb11a1e3d9a (`src/build_zip.py`). v1~v7 zip sha256 불변(f3534769/e09e212b/455d86d6/18b5856b/3dffd6ad/99202866/897c3a18).
- 커널 `weense/gemma4-agent-submit-v7b-locate3` 버전 1: private, GPU/TPU/인터넷 off, 상태 COMPLETE, `kernels output` submission.zip sha256 = 로컬 zip(4e2dab9f…a735). **제출 안 함.**
- 제출 명령(**미실행**, 사용자 결정 후): `kaggle competitions submit -c gemma-4-developer-agent -k weense/gemma4-agent-submit-v7b-locate3 -f submission.zip -v 1 -m "v7b_locate3 = v7 + W_PEN 0.3, sha 4e2dab9f"`
- 한계: 이 변경은 공개 129과제에서 성능이 같다는 사실과 사전 판단(덜 공격적)에 근거한 것이며 개선 주장이 아니다. 에이전트 해결률 효과는 미측정(GPU 필요, 10/23 이후). 합성 점검은 n=1.
- 파일: `src/locate_eval3.py`, `results/locate_eval3/`, `submissions/v7b_locate3/`, `.CHANGES.md`, `.zip`, `kernels/submit_v7b_locate3/`.

## 조건부 가드 제출 스크립트 + v7b 계획 (t_0bb8f2e0, 2026-10-05, 제출·cron 등록 안 함)
- 신규: `~/.hermes/profiles/reviewer-bot/scripts/gemma_submit_cond.py`(gemma_submit_daily.py 복사 + 가드 7 "선행 제출 조건"), `cache/gemma_submit_plans_cond/v7b_locate3_20261007.json`(신규 폴더, 기존 `gemma_submit_plans/`와 분리). 가드 7: 계획에 `require_prior{description_prefix,min_score}`가 있으면 가드 6 뒤·실제 제출 전에, 가드 3의 제출 목록에서 prefix 일치 행 1개가 COMPLETE이고 publicScore ≥ min_score(1e-9 허용)인지 검사. 0개/2개 이상/PENDING/ERROR/점수 미달 → FAIL, 제출 안 함, exit 1, 잠금 파일 안 만듦. require_prior 없으면 N/A 통과.
- v7b 계획: kernel_version 1 확인(`kernels pull -m` 메타·작업기록 258행·COMPLETE 출력 sha 일치). prefix "v5_hsiaosuan013 = public 0.13 anchor"가 v5 계획 message 앞부분과 일치(startswith True). min_score 0.06.
|- 검증: (1) GEMMA_TODAY_UTC=2026-10-07 dry-run → v7b 계획 선택, 가드 1 PASS/2 FAIL/3 FAIL(현재 날짜 기준 UTC 10-05 제출 1건)/4 PASS/5 PASS/6 PASS(4e2dab9f 3자 일치)/7 FAIL(선행 제출 없음), 잠금 없음. (2) 가드 7 단위 테스트 6/6(+모호 2행 케이스 FAIL 확인). (3) 10-08 실행: stdout 0바이트, subprocess(Kaggle) 호출 0회. (4) 기존 daily dry-run 2026-10-06: v5 계획 선택, 가드 4/6 통과(2·3은 날짜 때문). (5) 기존 4개 파일·watch·quiet_hours sha256 불변. (6) py_compile 통과.
|
|## 사용자 결정(override) 기록 (2026-10-05)
|- 사용자 결정(override): v6 위치 찾기 스킬의 완료기준 1(held-out V2 47 Hit@5 ≥ 0.70) 미달(0.638)을 받아들이고 진행한다. 근거: 0.70은 근거 없이 정한 값이고 n=47에서 0.638과 통계적으로 구별되지 않는다(P(X≤30|p=0.70)=0.22, 최종점검 t_bfcd078b).
|- 사용자 결정(override): held-out을 한 번만 쓴다는 원칙을 끝고 결과를 보며 튜닝한다("결과를 보고 튜닝하는 게 낫지 않나" → "진행하고 결과나오면 최종점검해줘"). 이후 일반화 검증은 leave-one-repo-out(LORO, 필드 A fastapi / B rich / C requests+httpx)으로 한다(t_a43f41b3). 본 데이터로 고친 수치는 in-sample로 표시한다.
|- 사용자 결정: 위치 찾기 후보 = v7b_locate3, 튜닝 중단, 다음 단계는 10/23 이후 GPU 궤적 분석(최종점검 t_33787c9e).
||- 사용자 결정: v7b는 10/7 09:05 KST 조건부 자동 제출(v5 공개 점수 ≥ 0.06일 때만, cron 09cdd613f18c, t_0bb8f2e0).
|
|## 사용자 결정: 상금권 계획 1~2단계 진행 (2026-10-05)
|- 사용자 결정: 논문 트랙은 지금 진행하지 않는다. 상금권 계획의 1~2단계를 먼저 진행하고, 결과를 보고 이후 방향을 정한다.
|- 1단계: 폐쇄 12과제(v5, V2 중 고정 목록 data/valset/traj12.txt) + LoRA 부착 확인 GPU 노트북 준비. GPU 실행은 쿼터 숫자를 확인해 사용자 승인을 따로 받은 뒤에만.
|- 2단계(CPU): 폐쇄 → SFT 데이터 변환 파이프라인 밸대(오염 검사 포함). 학습·GPU 없음.
|- 다른 공개 모델이 만든 공개 궤적 데이터셋은 1~2단계 결과를 본 후 검토 대상에 넣는다(사용 전 라이선스·대회 저장소 겹침 확인 후 사용자 승인).
|- 판정일: 10/30 전후 — (1) LoRA가 QAT 모델에 실제로 붙음 (2) 규칙상 쓸 수 있는 학습 데이터 수백 개 이상 확보 가능 (3) 외부 GPU 예산 승인. 셋 중 하나라도 빠지면 목표를 메달권으로 낮춘다.

## 궤적 12과제 + LoRA 부착 확인 GPU 노트북 준비 (t_b5139446, 2026-10-05, **아직 실행 안 함 · push 안 함 · GPU 0**)
- 준비한 것: `kernels/traj12_v5/`(traj12_v5.py + kernel-metadata.json, 슬러그 weense/gemma4-traj12-v5, private, GPU, 인터넷 off, 대회·wheelhouse·모델 마운트), 생성기 `src/make_traj12_kernel.py`, `data/valset/traj12.txt`, 자체 검사 `results/traj12_prep/selfcheck.md`.
- 방식(reviewer-bot 결정): `swegemma eval` CLI가 아니라 공식 스타터(ryanholbrook/getting-started-gemma-4-developer-agent)와 같은 Evaluator python API. 예산은 v5 zip의 eval_config.yaml(5분/60호출/100턴/60초)을 코드에서 읽어 EvalConfig에 넣고, 컨텍스트 관리는 README §7.2 값(compaction 5/2/14336/5, cache 2048/1800/10). vLLM은 README §3.1 설정(TP4, 0.80, 32768, gemma4 파서, enable_thinking, LoRA 8/128). sandbox=subprocess(4GB/2CPU 제한 없음 — 채점기와 차이).
- 순서: 환경 → v5 sha256(3dffd6ad…) 대조 → vLLM → 스모크 rich_3063(파싱 오류/빈 패치+오류 시 즉시 중단) → 12과제 → rank 8 어댑터(lora_B 비영) 생성·vLLM 재기동·프롬프트 3개 base vs lora 비교(`lora_check.json`). 총 2h15m 시간 가드(12과제 루프는 1h55m에서 절단, LoRA 20분 예약).
- 고정 12과제: fastapi_14258, fastapi_15589, fastapi_14372, fastapi_14986, rich_2943, rich_3063, rich_3454, rich_3521, rich_4006, rich_3535, rich_3676, rich_3938 (fastapi 4 / rich 8). **V2 과제이므로 분석 전용 — 학습 데이터·few-shot·스킬 리소스로 쓰지 않는다(AGENTS §1-5).** 해결률 측정용 아님.
- 예상 쿼터(추정, 실측 전): 실제 약 85~130분, 상한 2h15m → L4×4 ×2 차감 시 약 2.8~4.3시간(상한 4.5시간). 남은 주간 쿼터는 미확인.
- CPU 검증: py_compile PASS, 번들 sha256 일치 확인, DRYRUN으로 Evaluator·EvalConfig 생성 통과, LoRA 보조 함수 가짜 모델 테스트 통과. 미확인: L4×4 전용 machine_shape 문자열(NvidiaL4는 스타터 값), 실제 체크포인트 텐서 이름, vLLM 0.19.1 일치, PEFT 키가 vLLM Gemma4 로더에 맞는지(GPU에서만 확인 가능).
- GPU 실행은 reviewer-bot이 쿼터 숫자를 확인해 사용자 승인을 받은 뒤에만.

## 궤적 → SFT 변환 파이프라인 뼈대 (t_ec5ea118, 2026-10-05, CPU·GPU 0·학습 없음)
- 만든 것: `src/sft/trace_to_sft.py`, `src/sft/gemma4_chat_template.jinja`(Google 공식 템플릿 2026-07-09판, sha256 ae53464b…c6d4), `tests/sft/`(테스트 + 합성 픽스처 `make_fixtures.py`), `docs/sft_pipeline.md`.
- 입력 = 하네스 `--results-dir`(task_results.jsonl + traces/trace_<id>.json, ATIF-v1.7). 출처 무관. 해결된 과제만, V2 47개와 id·같은 저장소+번호·이슈/PR 참조가 겹치면 제외, 쓰기 직전 독립 재검사에서 걸리면 exit 1.
- 측정 조건: 합성 픽스처 3개(해결 2·미해결 1, 그중 `rich_3063`은 V2). 실제 궤적 아님, Python 3.13 + transformers 5.15.1(gemma4 파서 규칙 사용; vLLM 파서는 로컬에 없음).
- 결과: 출력 1줄(rich_9001), `excluded_v2_overlap`=1, 미해결 제외=1. V2 필터를 일부러 끈 입력 → exit 1, 출력 파일 없음. 라운드트립 도구 호출 5/5(이름·인자 일치, 인자에 따옴표·중괄호·`\n`·불리언·리스트 포함), tool_response 블록 수 일치. `pytest tests/sft -q` 16/16 통과.
- 한계: 실제 궤적 미검증, 서브에이전트 instruction·도구 선언·컴팩션 미재현, 토큰 수는 글자수 추정. 자세한 것은 docs/sft_pipeline.md.

### 반려 round 1/3 수정 (t_ec5ea118, 2026-10-05) — 오염 검사 우회 차단
- 결함: `--valset`이 기본 V2 목록을 대체해, 일부 목록(`head -3`)만 주면 V2 과제 `rich_3063`이 출력에 남았다(exit 0, 2줄). 스펙 "끌 수 없음" 위반.
- 수정: 기본 `data/valset/valset_v2.txt`는 항상 읽고(없거나 47줄이 아니면 exit 1), `--valset`은 추가 목록 합집합만(반복 가능). manifest `v2`에 기본 목록 sha256·`n_default_ids`·`extra_valsets` 기록. 테스트 추가: 부분 목록 재현(→ 1줄, rich_3063 제외), 기본 목록 46줄 → exit 1·출력 없음, manifest sha.
- 검증: 반려 재현 명령 재실행 → exit 0이지만 출력 1줄, rich_3063 0건(예전: 2줄·포함). `/opt/anaconda3/bin/python -m pytest tests/sft -q` 결과는 요청 보고에 기재.

### trace_to_sft: tasks.jsonl 없으면 exit 1 (t_8a7fa7aa, 2026-10-05, CPU·GPU 0·학습 없음)
- 결함(reviewer-bot 재현, round 2 리뷰에서 놓침): `load_v2()`가 tasks.jsonl이 없으면 경고 없이 `refs_source="id_only"`로 내려가 `--tasks-jsonl /nonexistent`도 exit 0, manifest `n_keys` 81 → 47. V2 problem statement에서 뽑은 (repo, #N) 키 34개가 검사에서 빠졌다. `data/`는 .gitignore라 새 clone·다른 머신에서 인자 없이 돌려도 같은 일이 생긴다. 상위 스펙 t_ec5ea118의 "같은 PR/이슈 번호 제외, 끌 수 없음"(AGENTS §1-5)을 어긴 경로였다.
- 수정: tasks.jsonl 경로(기본값·`--tasks-jsonl` 모두)가 없거나 읽을 수 없거나(JSON·UTF-8 오류) V2 47개 id 중 하나라도 없으면 `ContaminationError` → exit 1, out.jsonl·manifest 없음. `id_only` 폴백과 끄는 옵션 삭제. manifest `v2`에 `tasks_sha256`, `n_v2_found_in_tasks` 추가. 테스트 4개 추가(경로 없음, V2 id 1개 빠진 가짜 파일, 깨진 JSON, 정상 경로 n_keys=81·found=47·sha 일치); 기존 `test_same_reference_excluded`는 가짜 tasks.jsonl에 V2 47개 id 행을 넣도록 고침.
- 검증(합성 픽스처 synth_run, 실제 data/raw/tasks.jsonl sha256 e4b3fd60…8ad6): `--tasks-jsonl /nonexistent` → exit 1, 출력 폴더에 파일 0개. 기본 실행 → exit 0, 출력 1줄, excluded_v2_overlap=1, unresolved 제외=1, n_keys=81, n_v2_found_in_tasks=47(이전과 동일). `pytest tests/sft -q` 23/23(기존 19 + 신규 4).
- 한계: 같은 종류의 우회가 없는지는 이 경로만 확인했다. tasks.jsonl이 V2 id를 모두 갖되 problem_statement가 비어 있는 경우(가짜 파일)는 못 잡는다(sha256을 manifest에 남겨 사후 대조).

### traj12_v5 노트북 Kaggle push 1회 (t_8ca88126, GPU 사용, 사용자 승인)
- push 시각: 2026-10-05 16:04:42 UTC = 2026-10-06 01:04:42 KST. 커널 `weense/gemma4-traj12-v5` (Kernel version 1, private, machine_shape NvidiaL4). push 횟수 1, 재push 없음.
- push 직전: `git status --short` 빈 출력, `git diff 15972ee -- kernels/traj12_v5` 0줄, traj12_v5.py sha256 `c3b2e233fca92936157f54306d83e937abd1f03f762f797f1060092054ab014f`. 중복 확인 `kernels list --mine --search traj12` → Not found.
- 사용자 승인(2026-10-06 00:00 KST): "시간이 남을거같아서 kaggle 사용해봐도될거같아". 남은 주간 쿼터 수치는 미확인(사용자가 여유 있다고 판단).
- 예상 쿼터: 실제 1.4~2.2시간, L4×4 2배 차감 시 2.8~4.3시간, 시간 가드 2h15m이므로 최대 4.5시간.
- 사용자 결정(override): GPU 전 ②단계를 노트북 안 스모크로 대체.
- 시작 확인: push 후 2분 간격 5회(16:04:54~16:13:40 UTC) 모두 QUEUED. RUNNING 미확인(기준 5회 소진 후 중단, 완료 대기 안 함).
- 완료 감시 스크립트 `~/.hermes/profiles/reviewer-bot/scripts/gemma_kernel_watch.py` 신규(cron 등록은 reviewer-bot). 가짜 status 5/5 일치.
- 결과 해석(5가지 결정 분기)은 kernel output 수령 후 별도 판단.

### traj12_v5 docker_image 고정 후 재push 1회 (t_775de901, GPU 사용, 사용자 승인 범위 안)
- 1차 실패 원인: 2026-10-05 21:11 UTC 첫 실행이 설치 단계에서 6초 만에 ERROR. 로그 인용: `ERROR: apache_tvm_ffi-0.1.13.post3-cp312-...whl is not a supported wheel on this platform.` (이어서 `/usr/lib/python3.13/subprocess.py`의 CalledProcessError). Kaggle 기본 이미지는 Python 3.13, 대회 wheelhouse는 cp312. 모델·vLLM은 시작되지 않아 GPU 사용 ≈ 0.
- 수정: `kernel-metadata.json`과 생성기 `src/make_traj12_kernel.py`에 `docker_image` 한 줄 추가(`gcr.io/kaggle-private-byod/python@sha256:37c64f7d...d461`, py3.12). 값은 `kaggle kernels pull ryanholbrook/getting-started-gemma-4-developer-agent -m`로 다시 받아 지시서 값과 일치 확인. 노트북 코드 `traj12_v5.py`는 수정 없음(`git diff 1895e23 -- traj12_v5.py` 0줄).
- 재push: 2026-10-06 00:14:12~14 UTC (09:14 KST), Kernel version 2, push 1회.
- 시작 확인: 2분 간격 5회(00:15:58, 00:18:01, 00:20:08, 00:22:12, 00:24:15 UTC) 모두 QUEUED. RUNNING 미확인 → 설치 통과 여부 미확인(로그 없음). 완료 대기 안 함.
- 감시 상태 파일 `gemma_kernel_watch_state.json`: 전 `{"last_status": "ERROR", "start_utc": "2026-10-05T21:11:36Z"}` → 후 `{}`.

### 외부 궤적·과제 데이터 조사 (t_ebaa65b0, 2026-10-06, CPU·GPU 0·학습 없음)
- 무엇: 후보 4개(SWE-Lego, SWE-Hero, Nebius openhands, CoderForge)·제외 3개·SWE-rebench V1/V2의 라이선스, 교사 모델, 도구 호출 분포, 대회 4개 저장소 행 수·V2 겹침, 교사 모델 약관 원문. 전체 정리는 `docs/external_data_survey.md`.
- 사고: 1차에 HfFileSystem 열 읽기가 선읽기로 약 4.1 GiB를 네트워크로 당김(디스크 0, 즉시 종료). 원인은 원격 파일 객체의 블록 캐시. 조치는 `requests` Range 전용 리더(파일당 50 MB·카드당 500 MB를 코드로 강제, 206 아니면 중단). 자체 검사에서 계산 바이트 = 실제 바이트(248,887 B)를 확인. 전체 재조사 총 42,769,958 B, 50 MB 초과로 건너뛴 파일 0.
- 숫자: fable의 도구 호출 최소 24·중앙값 56~59는 Lego Real resolved 전체(24/56), Hero 앞 22,500행(24/59)에서 일치. Nebius 64.3턴은 표본 100행 평균 67.8. rebench 17,552는 재현 못 함(V1 test MIT+Apache+BSD-3 = 17,659, 대회 저장소 제외 17,597). V2 rich 7개(2943, 3006, 3067, 3105, 3180, 3518, 3718)가 SWE-rebench-V2 train에 있음.
- 반례/정정: 저장소 판정을 정확 일치 → 이름 끝 일치로 바꿔 5개 분할을 다시 셌다. 첫 규칙(`__requests-` 부분 문자열)은 requests-hawk, rich-click, fastapi-mail을 오탐해 번호·해시 위치 고정으로 고쳤다.

### 정답 패치 기반 합성 궤적 생성기 (t_f32e24df, 2026-10-06, CPU·Docker·GPU 0·학습 없음)
- 무엇: `src/sft/gold_traj.py` — 공개 129 − V2 47 = 82과제(fastapi 58 / requests 13 / rich 10 / httpx 1)의 정답 패치로 swegemma 하네스 실제 도구(`run_command(git grep) → read_file → edit_file/write_file → submit_patch`)를 `swebench-sandbox:latest` 컨테이너에서 실행해 짧은 궤적을 만든다. 테스트 실행 단계 없음, 생각 없음, assistant 본문은 빈 문자열(마지막 턴만 고정 문장). `policy(state)->action` 순수 함수 구조(중간 상태에서 이어서 끝냄)와 coder_only 변형(위치 입력 + 같은 파일 미끼 0~2개, seed 고정) 포함(reviewer-bot 추가 지시). 방식·한계·재현 명령은 `docs/gold_traj.md`.
- 합격 조건: `submit_patch` diff == 새 스냅샷에 정답 패치를 적용해 같은 명령으로 뽑은 diff(바이트 동일, 공백 정규화 없음) **그리고** 기록한 도구 호출을 새 컨테이너에서 재실행해도 같은 diff.
- 결과(동시 4, wheels_v2 138개, linux/amd64): full 63/82, coder_only 64/82. 실패 전부 `too_many_tool_calls`(호출 ≤12 규칙 때문에 계획 단계 포기, 18개) + full에서 `no_identifier` 1(requests_6592). 완료 기준 1(성공 ≥65)은 **미달**이고 기준은 바꾸지 않았다. 성공 궤적 도구 호출 수 full 4/4/12, coder_only 3/4/12(최소/중앙/최대), 전부 ≤12. diff_mismatch·replay_mismatch 0, 재실행 도구 출력까지 동일 63/63·64/64.
- 변환: `trace_to_sft.py` exit 0, `excluded_v2_overlap` 0, 같은 이슈 제외 각 1(fastapi_14873 ← V2 fastapi_14851), 출력 62줄(full)·63줄(coder_only), 왕복 62/62·63/63, 같은 명령 2회 sha256 동일(`496de81c…`, `9129e67f…`). 실행 시간: full 합 3,612초(과제당 평균 44.0초, 벽시계 933초), coder_only 합 3,525초(평균 43.0초, 벽시계 912초).
- 테스트: `tests/sft/test_gold_traj.py` 18개(정책 중간 상태 7종, 사례 4종, 합성 과제 생성→변환), pytest 전체 41/41.
- 시행착오: 첫 시도에서 `Path.read_text(newline=)`가 3.12에서 지원되지 않아 전부 sandbox_error — `open(..., newline="")`로 수정(하네스 edit_file과 같은 읽기).
- 미확인/주의: 이 데이터는 시행착오 없는 최단 경로이며 서브에이전트 구조가 없다. 같은 저장소(V2와 fastapi·rich 공유)라 학습 시 V2 점수가 부풀 수 있다 — 저장소별 폴더로 선택. 학습에 쓸지·섞는 비율은 이 카드의 범위 밖.

## 사용자 결정(override): 카드 B 완료기준 1 미달 수용 (2026-10-06)
- 카드 B(t_f32e24df, 정답 패치 기반 합성 궤적 생성) 완료기준 1 "82과제 중 생성 성공 ≥ 65" 미달: full 63/82, coder_only 64/82.
- 실패는 도구 호출 12회 상한 때문에 계획 단계 포기(18개) + full에서 식별자 없음 1(requests_6592). 기준을 바꾸지 않음.
- 원인은 스펙의 기준 1과 기준 2의 상충(reviewer-bot 판단): 기준 1은 "성공 ≥65"이고 기준 2는 "12회 도구 상한"인데, 이 상한이 계획 단계를 포기하게 만들어 첫 번째 기준을 달성할 수 없는 구조다. 12회 상한을 늘리면 기준 2를 위반한다.
- 사용자가 재작업 없이 그대로 수용: 궤적 데이터는 학습 후보지 판정 기준이 아니며, 62~64줄이 원래 목표(수백 개)에 비해 작은 샘플이라도 진행하고 결과를 보기로 함. 12회 상한 유지.
- 한계 유지: 이 데이터는 시행착오 없는 최단 경로이며 서브에이전트 구조가 없다. 같은 저장소(V2와 fastapi·rich 공유)라 학습 시 V2 점수가 부풀 수 있다 — 저장소별 폴더로 선택. 학습에 쓸지·섞는 비율은 이후 판단.

### traj12_v5 노트북 수정: vLLM 기동을 채점기와 같게 (t_04bd61d5, 2026-10-06, 준비만·GPU 0·push 안 함)
- 배경: 2차 실행(f671c73)이 `Available KV cache memory: -0.46 GiB` → `No available memory for the cache blocks`로 기동 실패(과제 0, LoRA 확인 0, 813초). 원인: 어댑터 없는 기본 서버에 `--enable-lora --max-loras 8 --max-lora-rank 128`을 강제했고 LoRA 확인 서버도 8/128로 강제. 채점기 `adk_submission/server.py` L781-791은 어댑터가 있을 때만 `--enable-lora`를 붙이고 max-loras=어댑터 수, max-lora-rank=실제 rank 올림.
- 변경(`src/make_traj12_kernel.py` → `kernels/traj12_v5/traj12_v5.py` 재생성): ① 기본 서버 extra_args 제거(LoRA 플래그 0개). ② `HarnessLoraServer` 삭제, 일반 `VllmServer` + 가짜 어댑터 rank 16 1개 → `--max-loras 1 --max-lora-rank 16`. ③ 스모크 중단 시에도 (F) LoRA 확인 실행(12과제 루프만 생략). ④ `LORA_MAX`·`LORA_RESERVE` 20→30분(루프 마감 1h55m→1h45m, TOTAL_LIMIT 8100s 유지). ⑤ 기동 성공·실패 모두 `Model loading took / Available KV cache memory / Estimated CUDA graph memory` 줄을 run_meta.json(`server_diag_traj`,`server_diag_lora`)·lora_check.json에 기록(KV 토큰 수는 기존대로). ⑥ README §3.1 강제 서술을 채점기 server.py 기준으로 교체.
- 검증(CPU, 실제 GPU 실행 아님): DRYRUN에서 기본 서버 cmd의 `--enable-lora/--max-loras/--max-lora-rank` 각 0개. 로컬 `VllmServer.build_cmd()`로 rank16 어댑터 1개 서버 cmd 확인: `--enable-lora --max-loras 1 --max-lora-rank 16 --lora-modules check_lora=...`. 번들 sha 3dffd6ad…e678 / 4,667 B 일치, 예산 5/60/100/60. kernel-metadata.json 무변경. 실행 결과는 아직 없음(GPU 재실행은 별도 승인).

### traj12_v5 LoRA 단계 기동 시간 여유 (t_5ed84c0c, 2026-10-06, 준비만·GPU 0·push 안 함)
- 배경: 최종점검 t_64fded26 🟡1 — 12과제 루프가 마감까지 차면 LoRA 서버 startup_timeout이 900s로 잡히는데 2차 실측 기동은 13.5분 이상.
- 변경(`src/make_traj12_kernel.py` → `kernels/traj12_v5/traj12_v5.py` 재생성, 이 3가지뿐): ① `LORA_MAX`·`LORA_RESERVE` 30→40분(루프 마감 1h45m→1h35m, TOTAL_LIMIT 8100s 유지, 주석 갱신). ② LoRA 서버 startup 상한 `min(15*60,…)`→`min(25*60,…)`. ③ `lora_step_seconds`를 LoRA 단계 시작 시각 `lora_t0` 기준으로 계산(마감 절단 시에도 정확).
- 검증(CPU): `git diff 1bf22114 -- kernels/traj12_v5/traj12_v5.py` +6/−5줄, 위 1~3뿐. DRYRUN(.venv): limits loop_deadline_s 5700, lora_max_s 2400, 번들 sha 3dffd6ad…e678(4,667 B) 일치, 기본 서버 cmd의 LoRA 플래그 0개. kernel-metadata.json은 생성기가 키 순서를 바꿔 `git checkout`으로 원복. 실행 결과는 아직 없음.

### traj12_v5 3차 push (t_61cad394, 2026-10-06, 사용자 승인)
- 2026-10-06T12:33:39Z `kaggle kernels push -p kernels/traj12_v5` 1회 실행 → "Kernel version 3 successfully pushed", 직후 status QUEUED(`weense/gemma4-traj12-v5`). HEAD 315fe51(t_5ed84c0c 승인 커밋), push 전 대조: docker_image 37c64f7d…, machine_shape NvidiaL4, 생성기 재실행 traj12_v5.py sha d8c27f9b 동일(metadata는 키 순서만 달라져 git checkout 원복), DRYRUN 기본 서버 cmd LoRA 플래그 0개. 감시 상태 파일을 {}로 초기화(cron ec701fb2966b). 결과는 아직 없음.

## C1 수정 단계 데이터: SWE-rebench 이슈–패치 쌍 (t_19c0065f, 2026-10-06, CPU·GPU 0·학습 없음)
- 바꾼 것: `src/sft/fix_pairs_select.py`(선택·원본 파일 조회·스냅샷 빌드), `src/sft/c1_finalize.py`, `analysis/c1_contamination_check.py`, `analysis/c1_stats.py`, `NOTICE.md` §4, `docs/fix_pairs.md`. `gold_traj.py`·`trace_to_sft.py`는 수정 없음.
- 측정 조건: nebius/SWE-rebench test 21,336행(CC-BY-4.0), 허용 라이선스 화이트리스트·대회 4개 저장소 제외·Python(.py만)·테스트 아닌 .py ≤2·헝크 ≤3·저장소당 ≤10, seed 20261006. 선택 1,000쌍(학습 793 + 평가 207, 저장소 단위 분리). GitHub raw 1,162건(200: 1,158, 404: 4, 429: 0), 27.5 MiB, 21.6분. 생성기 = `gold_traj.py --variant coder_only`(카드 B), 이미지 swebench-sandbox:latest linux/amd64, 휠 wheels_v2.
- 결과: 생성+재실행 검증 학습 790/790, 평가 206/206(404 4건 제외). 도구 호출 3/5/9(최소/중앙/최대). 독립 오염 검사 0/0/0, `## Hints:` 0, 학습↔평가 저장소 겹침 0. `trace_to_sft.py` exit 0, 출력 790 + 206줄. 상세·한계는 `docs/fix_pairs.md`.
- 실패·수정 기록: 첫 생성에서 macOS tar의 `._*` 파일이 프롬프트 트리를 오염 → `COPYFILE_DISABLE=1` + assert로 고치고 전부 재생성.
- 결론: 데이터 준비만 했다. 학습 효과는 미측정(판단은 평가용 206쌍 오프라인 지표와 LB). 학습 프롬프트 트리가 7~12줄(카드 B 121줄)이라 분포가 다르다.

## P1 시범 LoRA 준비 (t_9540641e, 2026-10-07, CPU·GPU 0·push 안 함)
- 바꾼 것: `src/sft/{build_lora_train,extract_coder_tools}.py`, `src/sft/gemma4_serve_chat_template.jinja`(서빙 모델이 싣고 있는 템플릿 사본), `src/lora_p1/{train,run_train,offline_eval,cpu_precheck,cpu_precheck_bf16,make_dataset_stage}.py`, `src/make_lora_p1_kernel.py` → `kernels/lora_p1/`, `submissions/v8_lora_c1/`(+`.CHANGES.md`, zip 없음), `tests/lora_p1/`(+`tests/run_tests.sh`), `NOTICE.md` §5, `docs/lora_p1.md`(버전표·측정값·위험 전부). `data/lora_p1/`·`results/lora_p1_cpu/`는 git 제외.
- 측정 조건: 입력 C1 학습 790(`c0c7b648`)·B coder_only 63(`9129e67f`)·평가 206(`d8d4deb6`), 토크나이저/템플릿 = 서빙 모델 w4a16-ct v2, tools = coder 실제 도구 선언 9개(하네스 `compile_submission` + ADK Runner 스텁으로 캡처), enable_thinking=False, max_len 8192, 로컬 transformers 5.13.1 / peft 0.21.2 / torch 2.14.1(이미지 torch 2.10.0 과 다름).
- 결과: 853 중 **802 포함, 51 제외(>8192, C1 44 + B 7)**. 토큰 중앙값 5,042(전체)/4,945(포함), p95 8,398/7,264, 최대 20,347/8,147. 도구 선언 853/853, 왕복 4,059/4,059, 마스크 1 토큰만 디코드 후 파서 왕복 4,059/4,059, 서빙 입력 접두 == 학습 접두 853/853, V2 겹침 0(1,059개). train sha `1290d1ed…`, eval sha `1a4f6742…`.
- 학습 경로(2-layer 무작위 Gemma4, fp32, CPU): PEFT 가 7모듈(기대 7, 이름 일치, vision ClippableLinear 0), 마스크 손실 == 전체 로짓 손실(차이 0.0), 3스텝 loss 29.19→29.18→29.10(유한), grad 는 LoRA 에만, 저장 키 14/14 vLLM 패턴, `build_cmd` = `--enable-lora --max-loras 1 --max-lora-rank 16 --lora-modules coder_lora=…`.
- 커널 DRYRUN(CPU, 2-layer 모델·서버 없음) 완주: S1~S7 흐름·run_meta·어댑터 검사·오프라인 평가 코드 경로(가짜 모델 출력으로) 통과. 단계 상한 합 500분 = 8.33h ≤ 9h.
- pytest: 기존 41 + 신규 26 = **67 통과**(`tests/run_tests.sh tests -q`; 기존 41은 `/opt/anaconda3/bin/python -m pytest tests/sft` 로도 41 통과).
- 발견·판단 요청: (1) 오프라인 지표 (d)가 포화(noop 0.9645, 정답 첫 편집 0.9854 → 최대 +0.021) — 카드의 "(d) +0.05" 기준은 사실상 도달 불가, 보조 (d2) 추가. (2) 어댑터 없는 v8 초안은 `check_bundle` (b) compile 이 `AdapterNotFoundError` — 카드 문구와 하네스 동작이 다름(어댑터 포함 임시 사본은 (a)~(d) 전부 PASS). (3) 서빙 템플릿(Kaggle 사본)과 기존 vendored HF 템플릿이 문자열이 다르다(이 데이터에서는 렌더 결과 동일).
- 시행착오: `Path.read_text(newline=)` 는 py3.12 미지원(`open(..., newline="")`로 수정), 하네스 `apply_replacement` 는 실패 시 예외를 던진다(속성 `error_message` 없음), PEFT 가 `README.md` 를 같이 저장해 번들에 불필요하므로 export 에서 제거, CPU 에서 262k 어휘 bf16 학습은 수십 분 걸려 fp32 로 경로 검증 + bf16 은 어휘·MLP 폭을 줄여 따로 확인.

## P1 LoRA fable 🟡 4건 반영 (t_5bc556fb, 2026-10-07, CPU·push 안 함)
- 바꾼 것: `--sched-fit-to-limit 1` 전달(+max_steps), 학습 킬 `TOTAL_LIMIT-2.5h`(S3 자연 종료 최대 21,900s < 킬 23,400s), `compare()` verdict = reviewer 규칙(d2 +0.10, (d) 기록만), 스모크 시간 초과는 경고(`smoke_overtime`)·로드+스모크 75분 초과만 중단. 상세·수치는 `docs/lora_p1.md` §8. 검증: pytest 72 passed(67+5), DRYRUN S1~S7 ok.
- round 1 🔴 반영: 스모크가 75분까지 가도 S3 종료가 킬·hard_deadline 앞이 되도록 `effective_train_limit()` 로 S3 를 S2 초과분만큼 단축(스모크 75분 → S3 4.5h, 최악 종료 21,900s). 샘플당 시간은 seconds_per_1k_tokens×평균 토큰으로 추정. pytest 74 passed(+2), DRYRUN S1~S7 ok(259.8s). 상세 `docs/lora_p1.md` §8-1.

## P1 LoRA 데이터셋 업로드·커널 push 시도 (t_63b7ac7e, 2026-10-07)
- 04:05Z 비공개 데이터셋 weense/gemma4-lora-p1-data 업로드 완료(5파일, train 42,664,375B/eval 17,728,716B, isPrivate=True; subtitle만 80자 이하로 단축 f585b61, 데이터 sha 불변, 커널 sha 7a50ddd5 불변).
- 04:05:57Z 커널 push 1회: 400 Bad Request(SaveKernel), 커널 미생성(status 404). 재시도 안 함, GPU 미사용, 대회 제출 없음. 원인 조사 대기.

## P1 LoRA 커널 오프라인 설치 전환 (t_bbfa69f0, CPU, push·업로드 안 함)
- 배경: t_63b7ac7e push 2회 모두 400 "Internet cannot be enabled for this competition with the current accelerator." → 커널 `enable_internet: false`로 전환.
- 바꾼 것(생성기 `src/make_lora_p1_kernel.py`, 커널 재생성): (a) peft·accelerate를 데이터셋 **최상위** `*.whl`에서(리뷰 round 1: Kaggle CLI `--dir-mode` 기본 skip이라 하위 폴더는 업로드에서 빠져 평탄화) `pip install --no-index --no-deps`로 설치, 휠이 정확히 2개가 아니면 S1 ABORT. (b) bnb 자체시험 실패 시 인터넷 재설치 폴백 삭제 → 바로 ABORT, run_meta에 bnb 버전·torch CUDA·출력 기록. (c) 메타 enable_internet false. (d) S1에서 `import peft, accelerate` 후 버전 0.21.2/1.15.0 아니면 ABORT. 대회 wheelhouse 설치도 `--no-index` 추가(로컬 파일 설치라 동작 동일).
- 휠: peft-0.21.2-py3-none-any.whl sha256 106ab607…eac, accelerate-1.15.0-py3-none-any.whl sha256 97eacca0…cec, 둘 다 Apache-2.0. `data/lora_p1_upload/` 최상위(git 제외). **업로드 후 `kaggle datasets files weense/gemma4-lora-p1-data` 목록에 두 .whl이 보여야 커널을 push한다(안 보이면 push 금지)**. 기존 4개 파일 sha 불변.
- 검증: pytest 74 → 77(신규 3: pip install 전부 --no-index, 메타 false, 생성기 결정성). 오프라인 DRYRUN(`tests/lora_p1/run_offline_dryrun.sh`, PIP_NO_INDEX=1, `--target` 임시 설치): S1~S7 ok, final=completed, peft 0.21.2/accelerate 1.15.0 기록. 한계: GPU 단계(bnb 자체시험, vLLM)는 CPU에서 못 본다.

## P1 LoRA 데이터셋 새 버전 + 커널 push 1회 (t_d6a84683, 2026-10-07, 사용자 승인)
- 데이터셋: 04:39Z `weense/gemma4-lora-p1-data` 새 버전(peft-0.21.2 835,427B, accelerate-1.15.0 394,295B 목록 확인, 하위 폴더 0, isPrivate=true 유지, 기존 4파일 sha 불변).
- 커널: 04:39:27Z push 1회 성공(versionNumber 1, kernelId 137427093). 서버본 .py sha 9ae3e7af… = 로컬, 메타(docker_image, NvidiaL4, enable_internet=false, dataset/model sources) 로컬과 동일. 재push 안 함, 대회 제출 없음.
- 결과: 04:39:42Z 시작, 3.8초 만에 COMPLETE(실제 ABORT). S1에서 `installing_wheels: 0` → `pip install ... ` 가 requirement 없이 호출돼 실패. 대회 wheelhouse `/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse` glob(*.whl)이 0개 — 마운트 경로가 다르거나 비어 있는 것으로 추정(traj12_v5와 같은 경로 문자열). GPU 사용 약 0. 원인 확정·수정은 reviewer 판단 대기.
- 감시 스크립트: `gemma_kernel_watch.py`에 argv[3]=라벨, argv[4]=경고 시간 추가(기본 traj12/3h 불변). 가짜 상태 테스트 통과.

## P1 LoRA: /kaggle/input 경로 탐색 보강 + S0 환경 진단 (t_af434184, 2026-10-07, CPU·push/업로드/GPU 없음)
- 배경: t_d6a84683 push(04:39Z, v1)가 3.8초 만에 S1 ABORT(`installing_wheels: 0`, 고정 경로 `/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse`에서 .whl 0개 → 인자 없는 pip 호출 실패). 같은 경로 문자열이 traj12_v5 v3에서는 41개를 찾았다. 마운트 상태가 남지 않아 원인 미확인(실패 기록).
- 바꾼 것: 새 `src/lora_p1/inputs.py`(커널에 내장), `src/make_lora_p1_kernel.py`(S0_diag 신설, find_input 5종, wheel 30개 가드, pip 헬퍼 가드, 고정 후보 목록·`/kaggle/input/**` 임의 glob 제거), `tests/lora_p1/test_inputs.py`(신규 20), `run_offline_dryrun.sh`(가짜 input 루트 주입).
  - S0_diag(S1 앞): 트리 깊이 4·디렉터리당 이름 10·2,000줄 이하·8초 상한(`walk_timeout` 기록), `nvidia-smi -L`, `python -V`, `KAGGLE_*` 키 이름만. 예외는 기록만, ABORT 안 함. 단 `nvidia-smi -L`의 GPU 줄이 4가 아니면 설치 전에 ABORT(DRYRUN 제외).
  - find_input(kind): primary → alt → glob, run_meta.resolved에 path·method·tried. 못 찾으면 `not found: <kind>; see S0_diag tree`. wheelhouse .whl < 30이면 pip 전 ABORT. `build_pip_cmd`가 .whl 인자 없는 `pip install`을 예외로 막는다.
- 측정: `tests/run_tests.sh tests -q` 78 → 98 passed(신규 20; 기존 78 유지). 테스트: (a) datasets/<owner>/<slug>, (b) 평탄 `/kaggle/input/<slug>`, (c) `Transformers` 대문자 모델 경로에서 5종 모두 발견, (d) kind 하나씩 없애면 not found 사유에 kind 포함(5종), (e) whl 0·29개 → 커널을 DRYRUN으로 실제 실행해 pip 단계 진입 없이 `ABORT S1`, 30개는 통과. macOS는 대소문자 무시 FS라 (c)는 FS에 맞춰 primary/glob 기대를 분기하고, glob 단계 대소문자 무시는 `_glob_candidates`를 직접 호출해 검증. 소스에서 인자 없는 pip 호출 경로 0개를 테스트로 보장.
- 오프라인 DRYRUN(가짜 input 루트, PIP_NO_INDEX=1): S0~S7 8단계 모두 ok, final=completed, 262초. run_meta에 S0_diag 트리와 resolved 5종(method=primary) 기록.
- 한계: 실제 Kaggle 마운트 형식은 여전히 모른다. 이 수정은 경로가 달라도 찾게 하고, 실패하면 트리를 남긴다. 원인 확정은 다음 push 때 S0_diag로만 가능(push는 사용자 승인 필요).
- [round 1/3 반려 반영] 🔴 `diag_tree`가 깊이 3까지만 기록하던 off-by-one 수정(`depth + 1 < max_depth` → `depth < max_depth`). 이제 깊이 4 이름(`datasets/metric/<slug>/*.whl`, `models/google/gemma-4/<Transformers|other>/`)까지 나오고 깊이 5는 안 나온다. 신규 테스트 2(깊이 4 출력·깊이 5 미출력, glob timeout 표시). 🟡 반영: `nvidia-smi -L` timeout 10→2초(S0 최악 8+2=10초), `find_input` glob 항목에 `timeout` 플래그. 측정: pytest 98 → 100 passed, 생성기 2회 sha 동일(4eb44f68…), DRYRUN S0~S7 8단계 ok·final=completed(247초), S0 트리에 깊이 4 이름 기록(wheel 파일명, other/·transformers/).

## P1 LoRA 커널 v2 push 1회 (t_7893677e, 2026-10-07, 사용자 승인 "진행해줘", 대회 제출 없음)
- 사전 대조: HEAD ff2b4a6, git status 깨끗, lora_p1.py sha 4eb44f68…(일치), kernel-metadata.json sha 769d9dfc…(일치, enable_internet=false), 데이터셋에 peft-0.21.2·accelerate-1.15.0 .whl 둘 다 있음.
- push: 2026-10-07 05:29:43Z `kernels_push('kernels/lora_p1')` 1회 성공, versionNumber 2, kernelId 137427093, 예외·invalid*Sources 없음. 재push 안 함. 5초 뒤 status QUEUED.
- 서버본 대조: .py sha 4eb44f68…(로컬과 동일). 메타는 docker_image, NvidiaL4, enable_internet=false, dataset_sources 동일. 서버가 id_no·keywords를 추가하고 model_sources 순서만 바뀌었다(내용 동일, 서버 정렬).
- 초기 상태: 05:30~05:40Z 약 1분 간격 RUNNING 유지(05:35 한 번 Connection aborted, 재조회 시 RUNNING). 10분 안에 COMPLETE/ERROR 없음. 감시는 reviewer cron.

## P1 LoRA v2 결과 + v8_lora_c1 제출 준비 (t_e767b244, 2026-10-07, CPU·대회 제출 없음)
- P1 v2(`weense/gemma4-lora-p1`, 10/7 05:29Z push) COMPLETE(final=completed). 21/51 step 부분 학습, 어댑터 rank 16(90,099,408 B). 오프라인 평가(판정 아님): (a) −3.4%p, (c) +63.1%p, (d2) +0.103, 판정 HOLD. 12과제 궤적 4→2. 사용자 결정: "내일 오전에 제출해보고 정하자"(제출은 10/8 00:05Z reviewer guarded cron).
- 어댑터: reviewer 사본 `adapters/coder_lora/`와 `v8_bundle/adapters/coder_lora/` 같은 sha — config `176ade3f…2a919`, safetensors `2be69209…2f971`. `v8_bundle`에서 adapters를 뺀 나머지 vs `submissions/v8_lora_c1/`: `diff -r` 0건. 어댑터는 `.gitignore`(`submissions/v8_lora_c1/adapters/`)로 git 제외.
- 번들 `submissions/v8_lora_c1/` (기준 v5, 바뀐 것 = coder.yaml `adapter: coder_lora` + 어댑터). eval_config `max_time_minutes: 5`(v5와 동일). zip: 70,396,054 B, sha256 `5c1b61bc5ba0c997f4870dfb32509dc4f717a24e7915830415f4ba8b7dcf2c38`, md5 `f2187a36…bb26`, 압축 해제 90,105,643 B(3 GiB의 2.80%), 12파일, 확장자 위반 0.
- check_bundle: (a) validate PASS files=12 adapter_files=1, (b) compile PASS root_agent='swe_workflow', adapters discovered ['coder_lora'], (c) PASS, (d) 0건, `== RESULT: PASS`. (허용 확장자에 .safetensors·.json 포함 확인.)
- LoRA 플래그(`analysis/v8_buildcmd_check.py`, 하네스 `VllmServer.build_cmd`): `--enable-lora`, `--max-loras 1`, `--max-lora-rank 16`, `--lora-modules coder_lora=<번들>/adapters/coder_lora`. v5에는 LoRA 플래그 없음.
- `src/make_submit_kernel.py` 확장: `adapters/` 아래 파일은 문자열 내장 대신 kernel_sources 입력에서 찾아(primary → `/kaggle/input/**/coder_lora/<파일>` glob) **sha256이 기대값과 같을 때만** 복사, 없으면 RuntimeError(zip 쓰지 않음). `__pycache__`/`.pyc`는 생성에서 제외(v7b 폴더에 .pyc가 남아 생성이 깨졌음). 회귀: v7b 재생성 sha 동일(`submit_v7b_locate3.py` 8c68def9…, metadata 06afde1b… 변경 전후 같음, git diff 0).
- 로컬 시뮬(가짜 /kaggle/input 루트): 출력 zip sha = 로컬 zip, 입력 없을 때 RuntimeError·zip 미생성.
- 제출 커널 `weense/gemma4-agent-submit-v8-lora-c1`: 2026-10-07 12:14:56Z push 1회, version 1, enable_gpu=false, enable_internet=false, competition_sources=[gemma-4-developer-agent], kernel_sources=[weense/gemma4-lora-p1]. 12:16Z COMPLETE(약 25초 실행). 서버 로그에서 어댑터 두 파일 sha OK(`/kaggle/input/notebooks/weense/gemma4-lora-p1/adapters/coder_lora/…`), `kernels output` submission.zip sha `5c1b61bc…` = 로컬.
- 계획 파일 `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/v8_lora_c1_20261008.json`(not_before 2026-10-08T00:00:00Z, require_prior 없음). dry-run(GEMMA_TODAY_UTC=2026-10-08): 가드 5/7 통과. 가드 2(시간)·3(당일 제출 0건)은 지금 시각이 UTC 10/7이고 오늘 v7b 제출(ref 56894310)이 있어 FAIL — 10/8 00:05Z 이후 UTC 날짜가 바뀌면 해소되는 구조(env는 계획 선택만 바꾼다). cron은 reviewer 등록.
- 한계: LoRA가 L4×4 vLLM에서 실제로 붙는지는 이 카드에서 확인 안 함(CPU만). V2 채점 없음, 번들 성능 주장 없음.

## v9_budgetfit: 공개 Budget-Fit(0.18) 번들 재측정 준비 (t_78c11aaf, 2026-10-08, CPU·대회 제출 없음)
- 사용자 결정 "A+C로 진행하고 v8점수보고 그 다음 진행" 중 A. 이후 지시 "일단 준비만 해놓자": 10/9 자동 제출 cron은 등록하지 않고, 제출은 사용자가 따로 지시할 때만.
- 원본: `kaggle kernels pull verracodeguacas/gemma-4-agent-budget-fit-single-agent -m` 재수신, code 셀 `FILES`를 `ast.literal_eval`로 추출(실행 안 함). 공개 페이지 "Public Score 0.18, Best Score 0.18 V5, Version 5 of 5", 라이선스 Apache-2.0. API(`current_version_number`)는 0이라 버전 번호는 페이지 표기 기준.
- 대조: reviewer 사본 `pub4/budgetfit_files.json`과 4파일 바이트 단위 동일(ALL_SAME). 파일별 sha256: agent.yaml 68079929…, sampling.yaml 571a934e…, eval_config.yaml 916cf6cb…, system.md 475cc9b7….
- 번들 `submissions/v9_budgetfit/`(무수정), zip 3,031 B sha256 `eb3d5ebf21ce39b186d42937de593e3be62bc329024d59e8693e6c5ce1b20c63` md5 `b2127a7a…5f61`. check_bundle(`.venv/bin/python`): (a) PASS files=4, (b) compile PASS root_agent='swe_agent', (c) 5,210 B, (d) 0건, `== RESULT: PASS`.
- 런타임 게이트: 8분×120=16h > 8.4h이나 "상한"이고 공개 채점 3건(0.15/0.17/0.18)이 12h 안에 종료. 예외로 CHANGES.md에 기록. 실제 평균 시간 미측정.
- 생성기: `make_submit_kernel.py`에 v9 전용 헤더 주석 분기 추가(출처 URL·설명). 회귀 확인: v7b `submit_v7b_locate3.py` sha 8c68def9… 그대로, v8 `submit_v8_lora_c1.py` 1720ecbf… 그대로(재생성 전후 동일).
- 제출 노트북 `weense/gemma4-agent-submit-v9-budgetfit`: 2026-10-08 06:32:44Z push 1회, version 1, GPU off·인터넷 off·competition_sources만. 06:33:13Z COMPLETE(실행 약 1초). `kernels output` submission.zip sha256 = 로컬 zip `eb3d5ebf…0c63`, 로그 "sha256 OK".
- 계획 파일 `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/v9_budgetfit_20261009.json`(not_before 2026-10-09T00:00:00Z, require_prior 없음). dry-run(GEMMA_TODAY_UTC=2026-10-09, 10/8 06:33Z 실행): 가드 5/7 통과; FAIL 2건은 가드 2(시간 — 지금 UTC 10/8)·가드 3(UTC 10/8 제출 1건 ref 56925315)로 날짜 때문. 그 외 FAIL 0. cron 미등록.
- 한계: V2 채점 없음, 성능 주장 없음.

## 제출 감시 ERROR 후 재채점 알림 (t_92eae8e3, 2026-10-09)
- 변경: reviewer-bot/scripts/gemma_sub_watch.py (백업 .bak_1009). status=ERROR ref를 ERROR 관측(done_seen_utc) 후 72h까지 계속 확인, COMPLETE+점수가 되면 `[Gemma 재채점] <ref> · <note> · ERROR → <score>` 1회 알림 후 seen을 COMPLETE로 갱신(rescored_from/rescored_utc 필드 추가). 기존 첫 알림·quiet_hours emit·상태 파일 형식 유지. 테스트용 GEMMA_NOW 환경변수 추가.
- 테스트: tests/test_gemma_sub_watch.py (가짜 CSV, tmp 상태 파일) (a)~(e) 8/8 통과.
- 실제 1회 실행: 56894310 ERROR→0.06, 56914495 ERROR→0.03 각 1회 알림, 재실행 시 0회. 56925315는 아직 ERROR 유지(72h 창 안, 감시 계속).

## v10_temp10: v9 + temperature 1.0 번들·제출 노트북 준비 (t_15dd5d98, 2026-10-09, CPU·대회 제출 없음)
- 사용자 결정 "v10 준비해보자"(10/9 16시 KST). 준비까지만 한다. 제출은 사용자가 따로 정한다.
- 변경(sampling 한 종류): `submissions/v10_temp10/configs/sampling.yaml` temperature 0.2 -> 1.0. `diff -r submissions/v9_budgetfit submissions/v10_temp10` 출력은 그 1줄뿐(1c1).
- zip `submissions/v10_temp10.zip` 3,031 B, sha256 `b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08`, md5 `1538dcbb4402428b388cd9f0ef11a3e7`. check_bundle(`.venv/bin/python`): (a) PASS files=4, (b) compile PASS root_agent='swe_agent', (c) 5,210 B, (d) 0건, RESULT: PASS.
- 생성기: `make_submit_kernel.py`의 v9 헤더 분기를 v10_temp10에도 적용(설명 문구만 다름). 회귀: v7b 8c68def9…, v8 1720ecbf…, v9 1da99067… 재생성 전후 sha 그대로.
- 제출 노트북 `weense/gemma4-agent-submit-v10-temp10`: 2026-10-09 07:11:03Z push 1회, version 1, GPU off·인터넷 off. 07:11:40Z 확인 시 COMPLETE. `kernels output` submission.zip sha256 = 로컬 zip `b217467b…0e08`, 로그 "sha256 OK".
- 계획 파일은 `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/_disabled/v10_temp10_draft.json`에 비활성으로만 만들었다. cron·dry-run 없음.
- 근거와 한계: 공개 토론 746250(온도 0.2/0.4/1.0 = 48/51/51, 1회 측정, 재실행 55->48 흔들림)이라 기대 효과 LB 약 +1~2과제, 잡음 ±2. V2 채점 없음, 성능 주장 없음.

## abv2: v9 vs v10 짝지은 V2 47과제 실행 커널 준비 (t_a91556d8, 2026-10-09, CPU·push 안 함·GPU 0)
- 만든 것: 생성기 `src/make_abv2_kernel.py`(+ `src/abv2/abv2_template.py`, `src/abv2/abv2_lib.py`) → `kernels/abv2_v9v10/{abv2_v9v10.py, kernel-metadata.json}`; 요약 `analysis/abv2_summary.py`, 투영 `analysis/abv2_projection.py`; 테스트 `tests/abv2/`(test_abv2.py, run_dryrun.sh). 슬러그 `weense/gemma4-abv2-v9v10`, private, L4(machine_shape NvidiaL4, traj12_v5와 같은 문자열·docker_image), 인터넷 off, GPU on, dataset=wheelhouse 1개, model_sources 1개(w4a16-ct/2), 학습 모델·lora 데이터 없음.
- 재사용: traj12_v5의 wheelhouse 설치·VllmServer(어댑터 없음 → LoRA 플래그 0)·EvalConfig/Evaluator(subprocess)·README §7.2 컨텍스트. LoRA 확인(F) 뺌. 입력 경로는 `src/lora_p1/inputs.py` `find_input` + S0 트리를 내장.
- 번들 sha256 대조(GPU 전 중단): v9_budgetfit.zip eb3d5ebf…, v10_temp10.zip b217467b…를 바이트 그대로 내장, 실행 시 결정적 zip 재구성 후 대조. eval_config(240초/28회/8분/80턴)와 sampling(0.2/1.0)은 각 번들 값 그대로.
- 순서·가드: V2 47개를 seed 20261009로 섞고 번들 순서 반반(v9 먼저 23/24), 과제의 v9·v10을 연달아 돌리는 짝 단위. 맨 앞 1짝은 스모크(파싱 오류·도구 0회·submit_patch 오류·예외 → 전체 ABORT). LOOP_DEADLINE 5h15m 이후 새 짝 시작 안 함, TOTAL_LIMIT 5h40m, 과제 1개 15분. 불완전한 짝은 요약에서 제외.
- 검증(CPU): 생성기 2회 sha 동일(py 5653f9fa…, 53,251 B). pytest 24개 통과(tests/run_tests.sh tests/abv2 -q). DRYRUN(가짜 /kaggle/input, 가짜 TaskResult) S0→끝 ok, 47짝 94행 기록. 가짜 데이터에서 abv2_summary 부호검정 p 등이 수동 계산과 일치(테스트 포함).
- [리뷰 round 1/3 🔴1 수정] parse_error_hits 오탐: 로그 전체에 정규식(ValidationError·JSONDecodeError·'unable to parse' 등)을 걸어 대상 저장소 일반 단어와 도구 출력·생각 미리보기에 걸렸다(reviewer 실측 gold_traj trace 127개 중 26개). 이제 `abv2_lib.count_parse_errors`는 (i) 에이전트 텍스트 줄(💬/✅)에 남은 미파싱 도구 호출 표기(`<|tool_call>`, `<tool_call|>`, `call:name{`는 vLLM gemma4_tool_parser 의 TOOL_CALL_START/END 와 정규식에서 따옴; `<tool_call`·```tool_code 는 방어용 추정), (ii) ADK 의 "Tool '<x>' not found"(마커 없는 줄·❌ 줄만)만 센다. 도구 응답(→ ✓ 🔧 …)·💭·🎯·📋 줄은 세지 않는다. 한계: 여러 줄 미리보기는 마커 줄만 본다. 이 정의의 실제 GPU 로그 적중은 미검증(진짜 vLLM 누출 로그를 본 적 없음). 구 PARSE_ERR_RE 는 참고용으로만 남김.
- 재검증: pytest 27개 통과(기존 24 + 신규 3: 오탐 로그 hits=0·스모크 통과 / 진짜 사례 hits≥1·스모크 ABORT / 로그→hits→run_pairs 연결). 생성기 재실행 새 커널 py sha256 3a73f65e17621fbba50f192d2d7f30e08b051653fa00b8f3dd95c4b9d0bbc987 (바이트 59,054 / 문자 54,985; 이전 커널은 바이트 56,673 / 문자 53,251 — 앞서 "53,251 B"로 적은 값은 문자 수였다). DRYRUN 재실행: S0→끝 ok, complete_pairs 47, 기록 94행, parse_error_hits 전부 0.
- 투영(5h15m 안에 시작/완료할 짝, 기동 20~30분 가정): 과제당 136초(traj12 3차, v5·thinking off)면 47/47(전체 3.6h), 338초면 25~27짝, 540초(8분 상한 최악)면 15~17짝. v9 조건(thinking on)의 실측은 이 실행이 처음이다.
- 한계: DRYRUN은 서버·Evaluator 실행 경로(ADK, vLLM)를 쓰지 않는다. 실제 TaskResult 필드(tool_calls, agent_elapsed)는 설치본 소스로만 확인. 이 카드에서 V2 성능 주장 없음.

## abv2 커널 push (t_ed892835, 2026-10-09, 사용자 GPU 승인, 대회 제출 아님)
- push: 1차 12:21Z는 "Maximum batch GPU session count of 2 reached."로 거부(버전 미생성). reviewer 갱신 허용으로 2차 push 1회: 2026-10-09T12:47:54Z~12:48:07Z, `KaggleApi().kernels_push('kernels/abv2_v9v10')` → versionNumber 1, kernelId 137872165, url https://www.kaggle.com/code/weense/gemma4-abv2-v9v10. push 직전 GPU 커널 확인: 다른 커널 RUNNING은 rsna-knee-p39-fullscale 1개뿐(2개 미만).
- 사전 대조: HEAD a47b694, git status 빈 상태, 생성기 재실행 후 py sha256 3a73f65e…c987 일치, 메타 enable_internet=false / model_sources 1 / dataset_sources=wheelhouse만.
- 서버본 대조(`kernels pull -m`): py sha256 로컬과 동일(3a73f65e…c987). 메타 차이는 서버가 붙인 id_no·keywords와 code_file 이름(서버가 gemma4-abv2-v9v10.py로 정규화)뿐, 나머지 동일.
- 관찰: 12:49Z~12:51Z QUEUED, 12:59Z RUNNING(push 후 약 11분). 10분 내 COMPLETE/ERROR 없음 → 결과 분석은 완료 후.
- 감시 래퍼: `~/.hermes/profiles/reviewer-bot/scripts/gemma_kernel_watch_abv2.py`(slug weense/gemma4-abv2-v9v10, label abv2, warn 6h, 상태 `cache/gemma_kernel_watch_abv2.json`). 가짜 status_fn 테스트(QUEUED/RUNNING 무출력, 7h 경고 1회, COMPLETE·ERROR 1회, None 무시) 통과, 실제 1회 실행은 RUNNING이라 출력 없음. cron 등록은 reviewer.

## v11_tool40: v9 + 도구 호출 예산 28->40 번들·제출 노트북 준비 (t_35c68dcb, 2026-10-09, CPU·대회 제출 없음·cron 없음·GPU 0)
- 사용자 지시 "준비만 해두자"(10/9 22시 KST). 기준 v9_budgetfit(zip eb3d5ebf). 바꾼 것은 "도구 호출 예산" 한 종류(같은 숫자 3줄): eval_config.yaml max_tool_calls 28->40, prompts/system.md 32·33행 28->40. 다른 숫자(about 10, 12th, 20th, 8 minutes, 240초, 80턴)는 그대로.
- `diff -r submissions/v9_budgetfit submissions/v11_tool40` 출력: eval_config.yaml 3c3 (`max_tool_calls: 28` -> `40`), prompts/system.md 32,33c32,33 (`28 tool calls` -> `40 tool calls`, `at most 28` -> `at most 40`). 이 3줄뿐.
- zip `submissions/v11_tool40.zip` 3,029 B, sha256 `25329ff014b6479a4f1ef9257bbb871a3bfcdb4b6915e7a97f79573bac641c42`, md5 `be23c7b99c517e4abcec57eb450918fb`(2회 빌드 동일). check_bundle(`.venv/bin/python`): validate PASS files=4, compile PASS root_agent='swe_agent', 5,210 B, 허용 외 확장자 0, RESULT PASS.
- 생성기: `make_submit_kernel.py`의 v9 헤더 분기를 v11_tool40에도 적용(설명 문구만). 회귀: v7b 8c68def9…, v8 1720ecbf…, v9 1da99067…, v10 502fac30… 재생성 전후 py sha 그대로(4/4).
- 제출 노트북 `weense/gemma4-agent-submit-v11-tool40`: 2026-10-09 13:33:57Z push 1회, version 1, GPU off·인터넷 off. COMPLETE. `kernels output` submission.zip sha256 = 로컬 zip `25329ff0…1c42`, 로그 "sha256 OK".
- 비활성 계획 초안: `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/_disabled/v11_tool40_draft.json` (not_before 빈 값, cron·dry-run 없음).
- 사용 조건: abv2 결과가 "v9 과제당 평균 <= 3.5분이고 도구 28회를 다 써서 끝난 비율 >= 25%"일 때만 제출 후보. 위험: 과제당 평균 시간 증가로 12시간 제한 초과 가능(8분 상한은 불변). 근거 토론 746250(도구 50->25 시 -14, 1회 측정)은 효과 크기를 옮겨 오지 않는다. V2 채점 없음, 성능 주장 없음.

## 하네스 갱신 확인: swegemma 0.2.11 / adk_submission 0.2.13에서 v9·v10·v11 검증 (t_cfe0e491, 2026-10-10, CPU만·제출/push/GPU 없음)
- 배경: Kaggle wheelhouse가 2026-10-09 14:43Z 갱신(swegemma 0.2.7→0.2.11, adk_submission 0.2.12→0.2.13, google_adk 1.36.1 동일). 새 wheel은 `data/wheelhouse_v0211/`(git 제외, `data/` 규칙), 기존 `data/wheelhouse/`·`.venv`·`src/check_bundle.py`·`submissions/*`는 손대지 않음.
- 새 venv `.venv_h0211`(python 3.12.15, 기존 `.venv`와 동일): 기존 freeze 160줄에서 5개 wheel만 새 버전으로 바꿔 설치(`--find-links data/wheelhouse_v0211 --pre`; 오프라인 `--no-index`는 opentelemetry-exporter-gcp-logging 1.12.0a0이 wheelhouse에 없어 실패했고 PyPI에서 받음). freeze `analysis/harness_0211/freeze.txt`: swegemma 0.2.11, adk-submission 0.2.13, google-adk 1.36.1, google-genai 2.11.0, adk-eval-core 0.1.0. 나머지 패키지 버전은 기존 freeze와 diff 없음. `.venv_h0211/`은 .gitignore에 추가.
- wheel sha256: swegemma-0.2.11 63f054a3…cf5480 / adk_submission-0.2.13 69642a13…ef371 / adk_eval_core-0.1.0 ca261146…404e1f / google_adk-1.36.1 1a2f6868…31a0 / google_genai-2.11.0 5bc81861…accf95 (전체: `analysis/harness_0211/sha256.txt`).
- 기존 `src/check_bundle.py`를 새 venv에서 그대로 실행: v9·v10·v11 모두 **FAIL**(rc=1), 사유 동일 — `ModuleNotFoundError: No module named 'swegemma.models.discovery'` (line 23 import, 0.2.11에서 registry.py·discovery.py 삭제). 원문 `analysis/harness_0211/old_check_*.txt`. 번들 문제가 아니라 검증기의 import 문제.
- 새 검증기 `src/check_bundle_h0211.py`: 모델 레지스트리는 `swegemma.cli._build_cli_model_registry`(cli.py:37-107, `swegemma eval`이 쓰는 경로; 서버 경로는 adk_submission/server.py:397 `create_model_registry`)를 사용. 서버 접속 없음. thinking은 builders/llm.py:74-75 `resolve_generation_config`→`apply_thinking_config_to_model`이 모델에 반영한 값을 컴파일된 agent에서 읽어 assert.
  - v9_budgetfit / v10_temp10 / v11_tool40 모두 **PASS** (a) validate_directory, (b) compile_submission, (c) 크기 5,210 B, (d) 확장자 위반 0, (e) 아래.
  - declared_tools(세 번들 동일, 9개): edit_file, get_code_neighbors, get_code_subgraph, get_status, read_file, run_command, search_similar_code, submit_patch, write_file.
  - enable_thinking assert: 세 번들 모두 PASS — extra_body.chat_template_kwargs.enable_thinking=True, thinking_token_budget=4096(sampling.yaml thinking_budget 4096과 일치), _adk_include_thoughts=True. 원문 `analysis/harness_0211/new_check_*.txt`.
  - 한계: 컴파일·설정 확인만. vLLM 서빙·실제 generate 경로(0.2.13의 include_thoughts=False thought 제거, ToolErrorPlugin 등 런타임 변경)는 실행하지 않았음.
- 회귀(`tests/abv2 tests/lora_p1 tests/sft`; `tests/run_tests.sh tests`는 `tests/test_gemma_sub_watch.py`가 import 시 sys.exit(0)을 호출해 수집 단계에서 INTERNALERROR → 전체 폴더 실행 불가, 두 venv 모두 동일): 이전 `.venv` 125 passed / 1 failed / 1 skipped, 새 `.venv_h0211` 125 passed / 1 failed / 1 skipped — 수 동일. 실패는 양쪽 같은 `tests/lora_p1/test_lora_p1.py::test_kernel_generator_is_deterministic`(make_lora_p1_kernel.py의 UnicodeDecodeError, 하네스 버전과 무관). 고치지 않음. 원문 `tests_old_venv.txt`, `tests_new_venv.txt`.
- 결론: 세 번들은 새 하네스에서 공식 validate·compile 통과, thinking 설정 유지. 기존 check_bundle.py는 새 하네스에서 쓸 수 없음(새 검증기 사용). 번들 수정 필요 여부는 reviewer 판단.

## v12_noscratch: v10 + 임시 스크립트 금지 프롬프트 1줄, 번들·제출 노트북 준비 (t_cf6665b4, 2026-10-13, CPU·대회 제출 없음·cron 없음·GPU 0)
- 사용자 지시 "일단 진행해둬"(준비만). 기준 v10_temp10(zip b217467b, 제출 57042593, 공개 LB 0.17). 바꾼 것은 프롬프트 한 종류: `prompts/system.md` Anti-Patterns의 `NEVER modify, create, or delete test files` 줄 바로 다음에 `NEVER create scratch files ...` 1줄 추가. `diff -r submissions/v10_temp10 submissions/v12_noscratch` 출력은 그 1줄뿐(39a40). 나머지 3파일 바이트 동일.
- 근거: abv2(v10, 34과제) 도구 호출 791회 중 107회(14%)가 임시 스크립트(repro.py 등) 작성·실행, 해당 과제 20/34, 도구 28회 전부 사용 후 종료 13과제(reviewer 분석, `~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/`). 규칙은 공개 SuperAgent(matterhorn3838, Apache-2.0)에서 가져옴(NOTICE.md §10).
- zip `submissions/v12_noscratch.zip` 3,134 B, sha256 `f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597`, md5 `5b922aa2176bfc8ef09f65b874b17aea`(2회 빌드 동일). check_bundle_h0211(.venv_h0211, swegemma 0.2.11/adk 0.2.13) RESULT PASS, check_bundle(.venv) RESULT PASS.
- 생성기: `make_submit_kernel.py`의 v9 헤더 분기에 v12_noscratch 추가(설명 문구만). 회귀: v7b 8c68def9…, v8 1720ecbf…, v9 1da99067…, v10 502fac30…, v11 391a6a0c… 재생성 전후 py sha 그대로(5/5).
- 제출 노트북 `weense/gemma4-agent-submit-v12-noscratch`: 2026-10-13 07:09:54Z push 1회, version 1, GPU off·인터넷 off. 07:16Z COMPLETE. `kernels output` submission.zip sha256 = 로컬 zip `f027ff6e…1597`, 로그 "sha256 OK".
- 비활성 계획 초안: `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/_disabled/v12_noscratch_draft.json`(not_before 빈 값).
- 해석: 기대 +1~3과제, LB 잡음 ±2. LB >= 0.20 "유망", 0.15~0.19 "구분 불가", <= 0.13 "악화 의심". "개선" 판정은 §1-4 V2 A/B로만. V2 채점 없음, 성능 주장 없음. 제출 안 함.

## 검증 세트 V3: 저장소별 채점 환경 + 에이전트 패치 채점기 (t_f205c658, 2026-10-23, CPU·로컬 Docker만, GPU/제출/push 없음)
- 상세: `docs/valset_v3.md`. 환경 `configs/valset_v3_envs.yaml`(fastapi만 inline_snapshot 3종 추가, 나머지 wheels_v2), 채점기 `src/grade_patches_v3.py`.
- 대조군 129×{empty,gold}×2회(동시 4, 1회 약 33분): 회차 판정 **258/258 일치**. **V3a n=53**(fastapi 15, rich 38; 목표 60 미달), V2 47/47 유지(rich 38/38).
- on_startup 원인 확인: starlette 1.x가 `Router(on_startup=…)`를 제거했다. r1 gold 로그 기준 해당 fastapi 48개를 과제 pyproject 범위의 starlette 단일 버전 폴더(E_fastapi_old, 대회 휠만)에서 2회 재채점 → 45개 통과(회차 96/96 일치). **V3b n=98**(fastapi 60, rich 38).
- abv2 패치 채점기 검증: Kaggle `resolved`와 67/68 = 98.5%. 불일치 fastapi_14851(v9: 빈 패치인데 Kaggle은 PASS, 로컬은 FAIL; 원인: Kaggle 쪽 채점 환경의 starlette 버전 차이).
- 외부 휠: inline_snapshot·asttokens·executing 3종을 V2와 같은 버전으로 재다운로드(디스크에 없었음). NOTICE.md 기록.
- V3는 아직 판정 세트로 확정되지 않았다(사용자 확정 대기). `analysis/AGENTS.md.proposed` §1-8에 한 줄 제안.

## 판정 세트 V3b 전환 (사용자 결정 2026-10-23, t_01032661, 문서만·CPU)
- 무엇을: 개선 판정 세트를 V2(n=47)에서 **V3b(n=98: fastapi 60, rich 38)**로 바꾸는 안을 `analysis/AGENTS.md.proposed`(§1-1·1-4·1-6·1-7·1-8·§2 GPU 후보)에 반영했다. 사용자 결정 "추천해주는대로 해줘". 보호 파일 `AGENTS.md`는 수정하지 않았다(적용은 사용자 몫).
- 근거 커밋: 8fb5fa2, 80638be (t_f205c658). 대조군 2회 일치 258/258, V3b 재채점 96/96, V2 47/47 유지, abv2 패치 68건 중 67건이 Kaggle 판정과 일치(불일치 fastapi_14851).
- 이후 판정 방법: 목록 `data/valset/valset_v3b.txt`, 환경 `configs/valset_v3_envs.yaml` + `configs/valset_v3b_starlette.json`, 채점은 Kaggle `resolved`가 아니라 로컬 `src/grade_patches_v3.py`. 기준 숫자 Δ ≥ 3과 부호검정 p < 0.10은 그대로, σ_run은 V3b 기준 미측정. V2·V3a 결과와 섞지 않고 fastapi/rich를 나눠 보고한다.
- GPU 쿼터 추정: V3b 98과제 1회 약 14h(L4×4 2배 차감, 실측 과제당 약 4.4분 기준). GPU는 쓰지 않았다.

## 공식 샌드박스 감사: Kaggle CPU 커널 129과제 빈/정답 채점 vs 로컬 V3 (t_621917c8, 2026-10-28, CPU·GPU 0·대회 제출 없음)
- 상세: `docs/audit_sandbox.md`. 커널 `weense/gemma4-audit-sandbox`(private), 생성기 `src/make_audit_kernel.py`(py sha256 `b0e2edae…61f5`, 결정적), 비교 `analysis/audit_compare.py`(+ 사후 보조 `audit_compare_supp.py`), 테스트 `tests/audit` 14 passed.
- 무엇을: Kaggle 노트북 subprocess 샌드박스에서 공식 `verify_task`로(대회 휠은 폴더에 있으나 subprocess 모드는 설치하지 않으므로 채점 환경은 Kaggle 이미지 전체. t_9ad31838) 129과제 × {empty, gold} × 2회 채점, 로컬 V3b 판정과 비교. 가설: 공식 환경이 일부 과제를 잘못 판정한다.
- push 2회: v1 ERROR(커널 하네스 swegemma 0.2.11에 `setup_gemma_model_registry` 없음 → `adk_submission.ModelRegistry()`로 수정), v2 COMPLETE 45.8분, **516/516**, cpu 4·동시 4, 하네스 swegemma 0.2.11 / adk-submission 0.2.13 / python 3.12.13, wheels key `241ab06d8e24`(124).
- 결과(규칙대로): Kaggle 회차 간 일치 258/258, 불안정 0. FP 2(fastapi_14851, requests_6644), FN 34(fastapi 31, requests 3), **D = 36**(25/36은 비교군이 구 starlette를 쓴 on_startup 과제). fastapi_14851 FP **재현**. V2 멤버 중 FP/FN 1, V3b 멤버 32. Kaggle 유효 70(fastapi 29, rich 41, requests 0, httpx 0), 로컬 V3b 유효 98, 겹침 66.
- 주의: FN 34 중 25가 on_startup 과제로, 로컬 V3b 판정이 starlette 구버전 휠(대회 기본이 아님)에서 나온 것이라 비교 자체가 환경 차이를 포함한다. 같은 휠 계열 Docker 대조군과 보조 비교하면 FP 3·FN 3~9. 하네스 버전(0.2.7 vs 0.2.11)과 샌드박스 종류가 함께 바뀐 교락이 있다(→ 아래 t_9ad31838에서 종결: 판정 차이 0/47). D 해석(≥5 / <5)은 reviewer·사용자 결정.

## 샌드박스 차이 원인 확인: 갈린 과제 Kaggle CPU 재채점 + 환경 덤프 (t_9ad31838, 2026-10-28, CPU·GPU 0·대회 제출 없음)
- 상세: `docs/audit_cause.md`. 커널 `weense/gemma4-audit-cause`(private, push 1회 COMPLETE 9.4분), 생성기 `src/make_audit_kernel.py --mode cause`(py sha256 `9b4a9aa8…f42e`, 결정적), 비교 `analysis/audit_cause_compare.py`, S 선택 `src/audit/select_s.py`, 테스트 `tests/audit` 29 passed.
- 무엇을: 감사에서 Kaggle과 로컬 Docker 판정이 갈린 과제 집합 S(47과제; fastapi 37·requests 4·rich 6)를 Kaggle subprocess 샌드박스에서 A(기본) / B(`system_site_packages=False` 주입)로 다시 채점하고, 샌드박스 환경을 덤프했다. 로컬은 swegemma 0.2.11 Docker로 같은 S를 채점했다. 완료 188/188.
- 결과: 대조 4/4 일치(fastapi 후보가 1개뿐이라 본문 6개 대신 4개), A = 감사 r1 47/47. **H1 28/28 = 100%**(기준 ≥ 90%). 호스트에 `typing_inspection` 0.4.2·`attrs` 26.1.0이 `/usr/local/lib/python3.12/dist-packages`에 있고, 샌드박스 `pyvenv.cfg`는 `include-system-site-packages = true`. 로컬 0.2.7 ↔ 0.2.11 판정 차이 **0/47**.
- 원인(하네스 소스): swegemma `container_setup.py` L512·L529가 `SubprocessManager`이면 휠·repo 설치를 건너뛴다(`subprocess.py` L488 env는 `PYTHONPATH=<workspace>`뿐). **채점 환경 = Kaggle 이미지 전체**(프로브 658/658 호스트, venv 로컬 패키지 0개). pip 부재는 원인이 아니다.
- 한계: **B는 설계상 무정보**(subprocess 모드는 아무것도 설치하지 않아 `system_site_packages=False`면 pytest도 없다 → B 47/47 FAIL. reviewer 스펙 결함). H1 28/28은 "규칙상 충족, B 다리는 무정보". 분류 `host_env`의 모듈명(typing_inspection 36과제·attr 1과제)은 "기본 휠 Docker 첫 실패 모듈"이지 원인이 아니다(v3_r1에서 gold PASS 8/28, 비모듈 실패 20/28). 미설명 8과제: fastapi_14077·14851(Kaggle empty PASS), requests_6644·7309·7315·7427(후보: repo 미설치 + PYTHONPATH=workspace + src 레이아웃 → 호스트 requests 2.32.4 import. 7309만 tail에서 경로 확인), rich_3468(후보: 파이프 처리 차이)·4079(후보: pygments 렌더링).
- 추가 Kaggle 실행(A')은 필요 없다(소스로 확정). D=36 해석(≥5 / <5)은 reviewer·사용자(D=36의 25/36은 비교군이 구 starlette를 쓴 on_startup 과제).

## v13_pub022: v9 + 공개 budget-aware v2(V10) 프롬프트 번들·제출 노트북 준비 (t_a73e016a, 2026-10-28, CPU·GPU 0·대회 제출 없음)
- 무엇을: v9_budgetfit의 `prompts/system.md`만 공개 노트북 `flexonafft/gemma-4-budget-aware-coding-agent-v2` Version 10(Apache-2.0, 원 소스 matterhorn3838)의 `SYSTEM_PROMPT`로 교체(노트북 셀 1을 python으로 실행해 얻은 값을 그대로 기록). 공개 LB 0.22 표기, 같은 노트북 댓글에 "같은 파일 제출 시 0.15" 보고 → 잡음 범위. 상세 `submissions/v13_pub022.CHANGES.md`, 출처 NOTICE.md §11.
- 검증: 노트북 FILES vs 번들 바이트 일치 4/4. `diff -r v9_budgetfit v13_pub022` = prompts/system.md 1개. zip `submissions/v13_pub022.zip` 3,713 B, sha256 `807f4a38293a633eb3ccacbb683d26c382de3b05f51e1c55503356e9ff753ca7`, md5 `e179467747d1909a196772d3e84dbc3a`(2회 동일). 노트북 방식 zip sha는 `6ff73d10…4887`로 다름 — 원인은 ZipInfo.external_attr(노트북 0o100644 vs 우리 0o644) 하나뿐, 0o100644로 바꾸면 일치, 내용은 동일.
- check_bundle_h0211 RESULT PASS. 제출 커널 `kernels/submit_v13_pub022/`(GPU off·인터넷 off; `src/make_submit_kernel.py`에 v13 헤더 분기만 추가, 이전 6개 커널 .py sha 불변). Kaggle push 1회 → v1 COMPLETE, 출력 zip sha256 = 로컬과 동일.
- 비활성 계획 초안 `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/_disabled/v13_pub022_draft.json`.
- 해석: LB >= 0.20 "유망(V3b 측정 후보)", 0.15~0.19 "구분 불가", <= 0.13 "악화 의심". "개선"은 §1-4 V3b A/B로만. 성능 주장 없음, 제출 안 함.

## 공개 아이디어 조사 + abv2 실패 유형 재분석 (t_aa4e9714, 2026-10-28, CPU만·GPU/제출/push/Docker 없음)
- 무엇을: 공개 노트북 44개(요청 14 + 득표 상위 40의 합집합 43 + 인용 1)를 `kaggle kernels pull/output`으로 받아 `analysis/pub_ideas/`에 두고(번들 텍스트만 커밋), 번들 37개를 추출해 `analysis/pub_ideas/inventory.csv`와 `docs/pub_ideas.md`로 우리 v9/v10/v13과 비교했다. 토론은 목록 101건을 훑고 본문 51건을 읽어 주장 31건(staff 10 포함)을 표로 옮겼다. 추천·순위는 없다.
- abv2 재분석(`analysis/abv2_failure_v2.py` → `analysis/abv2_failure_v2.csv`, 판정은 `results/v3_abv2`): 68건에서 문맥 초과(32k) 0, 도구 상한(28) 도달 21(records budget_hit=tool, 하네스 집계), 시간 상한(8분) 도달 8, 빈 패치 11(전부 상한 소진), `edit_file` 실패 129회/17과제(인수 누락 거부 113회/9과제, no-match 11, multiple-match 4, 동일 문자열 1; 상한 소진 뒤 호출 9회 별도). 미해결 43건 중 25건이 도구·시간 상한 소진(도구 17 + 시간 8). 첫 소스 편집(임시 스크립트 제외) 호출 번호 중앙값 14; 인수 누락 거부 edit 113회 중 32회는 old_string 조각이 키 이름이 된 형태, 81회는 old_string 키 없음.
- 한계: 공개 노트북의 점수는 1회 LB이고 같은 파일 반복 편차(1회 SD ≈ 1.56과제)가 프롬프트 변형 간 차이보다 크다. 토론 본문은 Kaggle 요청 제한 때문에 일부만 읽었다. 정규식 범주 개수는 전수 검증이 아니다. 기존 "시간·예산 11, 테스트 실패 9"의 출처는 저장소에서 못 찾았다.

## v14_editfallback(C1a) + v15_time10(C3): v10 기준 번들·제출 노트북 준비 (t_1b7d9bd1, 2026-10-28, CPU만·GPU 0·대회 제출 없음·cron 없음)
- 배경: fable 최종점검 t_f5790898(코멘트 #123) 후 사용자 결정 "v14도 일단 준비해줘", "c3 한번 해도 될 것 같은데". 두 번들 모두 기준 v10_temp10(zip b217467b, LB 0.17), 각각 한 종류만 변경(§3.5), 서로 독립. 준비까지만 했고 제출은 사용자가 "제출해줘"라고 할 때 reviewer가 한다.
- **사용자 결정(override) 2026-10-28: AGENTS §1-6 런타임 게이트(120과제 외삽 ≤ 8.4h) 예외로 v15_time10을 1회 제출 후보로 준비한다. 근거: v10의 abv2 외삽이 이미 9.36h로 게이트 밖인데 실제 채점은 완료됐다(0.17). v11(도구 40, 외삽 10.3h) ERROR는 대기열 장애 시기(공지 747519)라 원인 미확정이다. v15 외삽은 9.7h(fable 하한 추정)이다. 위험: 12h 초과 시 제출 1회가 무점수가 된다.**
- v14_editfallback(프롬프트): `prompts/system.md` Anti-Patterns의 test-file 금지 줄 바로 다음에 "edit_file/write_file가 `mandatory input parameters are not present`로 거부되면 같은 호출 반복 금지 → 짧은 old_string으로 1회 재시도 → 또 거부되면 python3 heredoc을 run_command 1회로" 1줄 추가. `diff -r v10_temp10 v14_editfallback` = 39a40 한 줄. 근거: abv2 거부 113회/9과제(81 키 없음 + 32 조각이 키로 샘), 연속 반복 45·23·15…, run_command 손상 0/659, heredoc 오류 0/12 대 `python -c` 3/26, 자발적 우회 4과제 중 2 해결. 기대 ≤ +1.7과제/58. zip 3,298 B, sha256 `ffde3aeeef9e3f737a0dd62e3498686882b72d1fb3bbd3e26fc8de28a8dd0cbe`, md5 `4e751920e931760a813cbfbf2739972d`.
- v15_time10(예산): eval_config `max_time_minutes 8→10`, system.md 32·33행 `8 minutes→10 minutes`. `diff -r v10_temp10 v15_time10` = eval_config 4c4, system.md 32,33c32,33(3줄). 도구 28·timeout 240·max_turns 80 불변. zip 3,034 B, sha256 `647a6129ab2bce24d66c0a0bb949a348c2153cc044b74e87a93dc3aecb770014`, md5 `ba37d07e0cbbbe25233f3f221444e686`.
- v15 런타임 하한(`analysis/v15_runtime_estimate.py`): abv2 68행에서 시간 상한 과제 8개만 10분까지 연장, 120 × 평균 task_wall + 시작 476.5 s. 기준선 277.0 s → 9.36h(fable과 일치), v15 9.80h(28호출 한도 반영)~9.84h(+120 s 전부). v10만(34행): 기준선 9.63h → 9.98h. fable 하한 9.7h와 같은 범위. 하한이다(다른 과제 궤적 변화·숨은 세트 분포·공식 채점기 오버헤드 미포함, v11이 10.3h 외삽인데 ERROR).
- 검증: 두 번들 2회 빌드 동일 zip, check_bundle_h0211(.venv_h0211, swegemma 0.2.11/adk 0.2.13) RESULT PASS. `make_submit_kernel.py`는 헤더 문구 분기만 추가(이전 14개 커널 .py/.json 28파일 sha 전후 동일). 제출 노트북 `weense/gemma4-agent-submit-v14-editfallback`, `...-v15-time10`: 2026-10-28 08:51Z push 각 1회, version 1, GPU off·인터넷 off, 둘 다 COMPLETE, `kernels output` submission.zip sha256 = 로컬 zip과 동일(로그 "sha256 OK").
- 비활성 계획 초안: `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/_disabled/v14_editfallback_draft.json`, `v15_time10_draft.json`.
- 해석 규칙: v14는 v10과 교대 각 4회 이상 LB 평균 비교, 평균 차 ≥ +3과제/58일 때만 GPU A/B 후보. v15는 1회 제출의 목적이 12h 완주 확인이고, ERROR면 "12h 초과 또는 시스템 오류(구분 불가)"로 기록하고 예산 증가 방향을 접으며, 완료되면 v14와 같은 반복 비교 대상에 넣는다. 성능 주장 없음(V2 채점 없음).

## 검증 세트 V4: 과제별 버전 고정으로 V3b 98 → 108 (t_4c0a5201, 2026-10-28, CPU·로컬 Docker만·GPU/제출/push 없음)
- 무엇: 공개 노트북 3개(zbigniewkirchner·busyaprime·dmitriigluzdov, 모두 Apache-2.0)의 방법만 참고해(코드·CALIBRATION 표는 안 가져옴) 129과제 각자의 휠 폴더를 pyproject 제약·created_at·PyPI 릴리스 날짜로만 정했다(`analysis/v4_build_envs.py` → `configs/valset_v4_envs.json`, 대조군 실행 전 커밋 `61c7dc2`). 규칙 P1 pyproject 최고 버전, P2 의존 폐포, P3 rich Pygments/requests werkzeug·flask 시점 고정, P4 requests·httpx 자기 패키지 휠 제외+pytest_httpbin 복사, P5 requests 플러그인 체인 빠진 의존 채움. 상세 `docs/valset_v4.md`.
- 결과(129×{empty,gold}×2회, 동시 4, swegemma 0.2.7, linux/amd64): **V4 n=108** (fastapi 60/67, rich 45/48, requests 2/13, httpx 1/1). 목표 n≥115 **미달**(−7). V3b 98 중 **97 유지**(빠진 것 fastapi_14851: starlette 0.50.0에서 빈 패치 통과), 신규 11. 회차 일치 258/258 = 100%, 갈림 0, harness error 0. gold PASS 110/129(공개 노트북 127/129).
- 새로 받은 휠 14개(NOTICE 기록): Pygments 2.15.1·2.16.1·2.18.0·2.19.1·2.19.2(BSD-2-Clause) + requests 플러그인 체인 9개(blinker, flasgger(sdist→로컬 빌드), jsonschema, jsonschema_specifications, referencing, rpds_py, mistune, PyYAML, attrs).
- 규칙을 결과 뒤에 건드린 유일한 곳: requests r1 13/13이 `No module named 'blinker'`로 전부 실패 → P5(빠진 의존 휠)를 추가해 requests만 재실행(`3141781`, attempt1 결과는 `results/controls_v4_requests_attempt1_*` 보존). 버전 규칙 P1~P4와 다른 저장소 폴더는 불변(wheels_key 동일 확인).
- 제외 21: fastapi 7(empty PASS 2, 필수 노드 1, 응답 불일치 3, 미분석 1), rich 3, requests 11(컨테이너 네트워크 none 때문에 timeout 테스트 4, httpbin 0.10.1과 werkzeug 3.1.8 비호환 7). 진단(V4 아님): werkzeug 2.3.8로 바꾸면 requests 3개가 더 살아 최대 111 — 115에는 못 미치고 결과 뒤 규칙 변경이라 적용하지 않았다(V4b로 하려면 사용자 결정).
- abv2 68건 V4 재채점(`src/grade_patches_v3.py --v4-envs`, 기존 동작 불변을 4패치 회귀로 확인): V3 대비 판정 차이 2건(v9·v10 둘 다 fastapi_14851, 빈 패치 V3 False → V4 True). Kaggle 일치 V3 67/68, V4 67/68.
- 한계: 같은 날·같은 머신 2회, 대표성은 rich 42%·fastapi 56%·requests 2개, requests 환경은 하네스 기본과 다름, 호스트 채점기가 어떤 starlette를 쓰는지 미확인. 개선 판정(§1-4)은 이 세트로 바꾸지 않았다(V2가 기준, V4는 후보).

## 맞는 파일·틀린 수정 29건 유형 분석 (t_b307d40b, 2026-10-28, CPU만·GPU/제출/push/Docker 없음)
- 무엇을: abv2 미해결 43 실행에서 fable의 "편집 29"를 재현하고(= 트레이스에서 정답 소스 파일에 edit/write를 호출한 실행 29, 읽음 38, 못 찾음 5) 유형으로 나눴다. 최종 패치에 정답 소스 파일이 들어간 정의로는 22, 나머지 7은 편집이 실패해 패치에 없다. 상세 `docs/wrongfix_analysis.md`, 과제별 표 `analysis/wrongfix_types.csv`(ID·수치·오류 종류 이름만), 본문 포함 원자료 `results/wrongfix/`(gitignore).
- 어떻게: `analysis/wrongfix_features.py`(패치 파싱·V3 로그 파싱·트레이스 추출) → `analysis/wrongfix_build.py`(수동 유형표 M + 집계). V3 채점 로그를 그대로 썼고 재채점은 하지 않았다.
- 숫자: 29 실행 = 18 과제(v9 15, v10 14). 유형 A 편집 미반영 7, B 파일 파손 1, C 새 이름·구조 미구현 4, D 예외 타입 불일치 2, E 다른 위치 우회 3, F 부분 구현 4, G 동작·값 세부 불일치 7, H 기존 동작 파괴 1(합 29). 패치에 들어간 22 중 자체 검증 통과·숨은 테스트 실패 11, hunk 커버 중앙값 0.375, 크기 비율 중앙값 0.295, 상한 도달 6(29 중 13). 이슈에 정확한 이름이 있었는데 다르게 쓴 과제 0. v9·v10 둘 다 있는 11 과제 중 같은 유형 8(둘 다 패치에 들어간 8 중 7).
- 결론: 한 가지로 모이는 뚜렷한 유형은 없다(G 7·A 7이 각 24%). 한계: 과제 18개·과제당 2 실행, 유형은 사람 판정, 자체 검증 통과 여부는 문자열 규칙 근사.

## 판정 세트 V4 채택 (사용자 결정 2026-10-28, t_b7ded344, 문서만·GPU/제출/push 없음)
- 결정: 개선 판정 세트를 V3b(n=98)에서 V4(n=108: fastapi 60, rich 45, requests 2, httpx 1)로 바꾼다("추천대로 해보자"). 근거는 t_4c0a5201: 대조군 2회 일치 258/258, V3b 97/98 유지, abv2 V4 대 V3 판정 차이 2행(둘 다 비멤버 fastapi_14851).
- 반영 위치: `AGENTS.md`는 보호 파일이라 수정하지 않았고 `analysis/AGENTS.md.proposed`(git 제외 파일)에만 반영했다. 사용자 확인 후 본문 반영은 따로 한다.
- 제안문 변경: 논문 트랙 보류(포럼 744370·747248에 선행 공개, fable t_924726ba); §1-1 V4 정의; §1-4 V4 기준·검출력 주의(Δ=3은 p<0.10 불가, 실질 Δ≥6, fable t_f5790898)·`--v4-envs`; §1-5 오염 금지 범위를 V4·V2·V3b 합집합으로; §1-6 판정 세트 평균 시간 기준 + v15_time10 게이트 예외(override 2026-10-28); §1-7 V4 rich 45/108; §1-8 9번 V4 항목; §2 GPU 후보 V4 108과제(약 15h)·A/B(약 30h)·LB 반복 sd 약 1.6과제/58; §3.5 V1~V4.
- 주의: 이후 판정은 V4로 하고 V2·V3a·V3b 결과와 섞지 않는다. σ_run은 V4 기준으로 미측정.

## v16_navskill: v10 + 탐색 스킬(find.py·view.py) 번들·검증·제출 노트북 준비 (t_9c208e91, 2026-10-29, CPU·로컬 Docker만·GPU 0·대회 제출 없음)
- 배경: reviewer 하네스 감사(abv2 68회: run_command 5,000자 잘림 22/659, read_file 150줄 제한 149/485, 도구 상한 21회 실행). 명령 출력 압축을 프롬프트 규칙 대신 스크립트가 형식을 강제하는 방식으로 시도한다. 기준 v10_temp10(zip b217467b, LB 0.17). 바꾼 종류는 스킬 한 가지(§3.5).
- **사전 확인**(`analysis/nav_precheck.py`, `.venv_h0211`=swegemma 0.2.11/adk_submission 0.2.13/google-adk 1.36.1, Docker `swebench-sandbox`, 모델 없음). 방법: 하네스 `agent_runner`와 같은 `AdkSandboxCodeExecutor(budget_check_fn=context.check_budget)`·`compile_submission`·`_wrap_skill_toolset_tools`로 에이전트를 만들고 SkillToolset 도구를 `run_async`로 직접 호출. 장난감 스킬(`toy`)은 scratch에만 두었다. 하네스 코드는 수정하지 않았다.

| 항목 | 실측 |
|---|---|
| (a) run_skill_script 1회의 tool_calls_used | **+1** (list args·dict args·20k 출력 호출 모두 +1) |
| (b) load_skill / load_skill_resource | **+0 / +0** (budget_gated 아님. 형식 오류 args 호출도 +0) |
| (c) 스크립트 출력 20,000자 | 반환 stdout 20,354자 전체 보존, `BIG_START`·`BIG_END` 둘 다 있음, `[truncated]` 표지 없음 → **잘림 없음** (코드상 ADK 경로에 stdout 절단 없음. `ExecutionResult.to_json`의 5,000자 절단은 run_command용이며 스킬 경로는 안 거침) |
| (d) 실행 위치 | cwd = 하네스가 만든 임시 디렉터리(`/tmp/tmpXXXX`)라 **/workspace를 직접 써야 함**. `/workspace` 읽기 가능(`.adk_exec_*.py` 임시 파일이 실행 중 /workspace에 보이지만 untracked라 git grep에 안 걸림). python3 3.13.16(`/usr/local/bin/python3`), git `/usr/bin/git`, `git -C /workspace rev-parse` 동작 |
| (e) args 형식 | `args={"k":"v"}` → argv `--k v`, `args=["a","b c"]` → argv `a`, `b c`(위치 인수). 문자열 args는 `INVALID_ARGUMENTS`. v7b형 `run_skill_script(skill_name, file_path="scripts/x.py", args={...})`는 0.2.11/0.2.13에서도 유효. 번들 프롬프트는 list 형식, 스크립트는 둘 다 받음 |
- 중단 조건((c) 잘림 있음 또는 (a) > 1)에 해당하지 않아 2번 이후를 진행했다.
- **번들** `submissions/v16_navskill/`(7파일): v10 4파일 복사 + `skills/nav/{SKILL.md,scripts/find.py,scripts/view.py}`. `diff -r v10_temp10 v16_navskill`: agent.yaml 14a15,16(`skills: - skills/nav`), prompts/system.md 12a13,14(요청 문구 2줄, 첫 줄 args만 `["SYMBOL", ...]`로 조정). eval_config·sampling 바이트 동일. 구현 선택·스펙 예외는 `submissions/v16_navskill.CHANGES.md`.
- **스크립트 검증**(`analysis/nav_verify.py` → `results/nav_verify/v16_nav_verify.json`, gitignore): V4(valset_v4.txt, n=108)에서 `random.Random(0).sample`로 rich 5·fastapi 5 선택(rich_3676, 3772, 3006, 3470, 3930 / fastapi_14485, 14455, 9555, 15280, 15661). 질의는 이슈 본문에서 규칙으로 뽑은 식별자(백틱·snake/Camel·`foo(`·대문자 단어, 최대 5개, 코드로 고정), view 대상은 find 출력의 파일별 첫 줄 최대 4개. 실행은 위 하네스 경로(Docker 컨테이너 + run_skill_script)로 과제당 find 1회 + view 1회. 정답 패치 본문은 결과에 넣지 않았다(파일 경로 일치만).

| 항목 | 10과제 최대/값 |
|---|---|
| find 출력 줄 수 | 최대 **31** (≤80) |
| find 출력 문자 수 | 최대 **1,849** |
| find 최장 줄 | 153자 (≤160) |
| view 출력 줄 수 | 최대 **199** (≤200) |
| view 출력 문자 수 | 최대 **9,011** |
| 실행 시간(Docker exec 포함, 호출당) | find 0.44~0.66 s, view 0.37~0.38 s (호스트에서 rich 스냅샷 직접 실행 find 0.05 s) → 5초 이내 |
| 호출당 tool_calls_used | find+view 2회 호출 = +2 (과제 모두 동일) |
| 정답 패치가 고친 파일이 find 출력에 나온 과제 (참고값, 판정에 안 씀) | **3/10** (rich_3930, fastapi_14455, fastapi_9555). 내 자동 식별자 추출이 약해(백틱 없는 이슈는 일반 단어가 뽑힘) 모델이 직접 고른 식별자보다 낮을 수 있음. 질의가 비어 있던 과제는 없으나 fastapi_15280은 `no match` 1줄 |
- 엣지 확인(호스트, rich_3061 스냅샷): 없는 심볼 `no match: <arg>`, `A.b`는 `b`로 검색, dict 형식(`--q "Console Text"`), 없는 파일/범위 밖 한 줄 오류, 영역 4개×200줄 요청이 200줄에서 잘림.
- 번들 게이트: 결정적 zip 2회 동일 → `submissions/v16_navskill.zip` **7,309 B, sha256 `f9fbfeee6fc5e29c86837395a0b9c1580b302305db6150f33b632ed64d5cb4c4`**, md5 `f8ad8a2aac3ead4fd3322afe292eb6be`. `check_bundle_h0211` RESULT **PASS**((a) files=7, (b) compile, (c) 14,179 B, (d) 위반 0, (e) 선언 도구에 list_skills·load_skill·load_skill_resource·run_skill_script 포함, enable_thinking True/budget 4096).
- 제출 노트북: `make_submit_kernel.py`에 v16 헤더 문구 분기만 추가(v10·v15 재생성 결과 git 변화 없음). `weense/gemma4-agent-submit-v16-navskill` 2026-10-29 02:12Z push **1회**, version 1, GPU off·인터넷 off, status **COMPLETE**, `kernels output` submission.zip 7,309 B sha256 = 로컬 zip과 일치(로그 "sha256 OK"). 대회 제출 없음. 비활성 draft: `~/.hermes/profiles/reviewer-bot/cache/gemma_submit_plans_cond/_disabled/v16_navskill_draft.json`.
- 해석 규칙(CHANGES.md): v10과 교대 각 4회 이상 LB 평균, 평균 차 ≥ +3과제/58이면 GPU A/B 후보. 첫 제출 ERROR면 스킬 호출 경로 문제로 보고 보류.
- 한계: 모델이 실제로 스킬을 쓰는지·도구 호출이 줄어드는지는 미확인(모델 실행 없음, 성능 주장 없음). 대회 채점기가 Docker가 아닌 subprocess 샌드박스면 `/workspace` 경로가 다를 수 있어 PYTHONPATH 대체 경로를 넣었으나 그 경로는 호스트 직접 실행으로만 확인했다. 스크립트 안의 `benchmarks` 제외와 docs_src/examples 폴백은 스펙에 없는 추가다.

### v16_navskill 수정 1회차 (t_9c208e91, 리뷰 round 1 🔴: 검증 세트 오염)
- 원인: SKILL.md 예시와 find.py 주석에 rich_3061 이슈에만 있는 `Text.extend_tabs`(V1/V2/V3b/V4 포함)를 썼다(AGENTS §1-5 위반). 중립 자리표시자로 교체했고 rich/fastapi 경로를 넣지 않았다.
- 🟡 반영: `--x 값` 인수를 옵션 이름으로 읽으면 note 한 줄 출력, def 목록에서 키워드 인수 줄(`name=...,`) 제외.
- 오염 검사 `analysis/nav_leak_check.py`(V2∪V3b∪V4 109과제, 본문 출력 없음): 과제 특이 토큰 0(1~5과제에만 나오는 토큰 70개는 모두 일반 단어·표준 라이브러리 이름).
- 새 zip `submissions/v16_navskill.zip` **7,382 B, sha256 `63728405b19161bdcd0fbd19b7ea89d0b6ffb04f34fa0da9112b7f4a3b23270c`**, md5 `0af96e2be52328b239e9fe11aa35b06f`. 결정적 zip 3회 동일, `check_bundle_h0211` PASS(작업 폴더, 7파일, __pycache__ 제거; 호스트 실행은 `python3 -B`). 이전 sha f9fbfeee는 폐기.
- 커널: version 2는 `make_submit_kernel.py`에 sha 인수를 빠뜨려 낡은 내용이 push된 실수(폐기). version 3이 올바른 내용, COMPLETE, 출력 submission.zip sha = 로컬 zip. 이번 수정에서 push 2회(그중 1회 실수). 대회 제출 없음. 비활성 draft sha·kernel_version(3) 갱신.

## 제출 전 점검 스크립트 presubmit_check.py (t_f10a380b, 2026-10-29, CPU만·GPU/제출/push 없음)
- 배경: 제출 1회가 결과까지 22~30시간이고 채점 중에는 다음 제출이 막힌다(공지 747519). ERROR면 1~2일 손실. 점검을 카드마다 손으로 하다 v16 1차에서 `__pycache__`와 검증 과제 문자열(`extend_tabs`, rich_3061)이 리뷰에서야 잡혔다.
- 사용: `python3 -B src/presubmit_check.py <번들>` (예: `v16_navskill`). 항목 1~9를 PASS/FAIL/WARN 한 줄씩 출력, 마지막 `RESULT: PASS|FAIL`, FAIL이 있으면 exit 1. JSON은 `results/presubmit/<번들>_<UTC시각>.json`(results/는 git 제외). 번들·zip은 읽기만 한다(임시 폴더에서 zip 재빌드·커널 출력 다운로드 후 삭제).
- 항목: 1 번들 검사(check_bundle_h0211, 작업 폴더+zip 푼 폴더) / 2 zip 결정성(2회 빌드+커밋된 zip sha 일치) / 3 금지 파일(`__pycache__`·`*.pyc`·`.DS_Store`·`AGENTS.md`·`.git`·허용 확장자 밖) / 4 오염 검사(식별자형·경로형 토큰 vs V2∪V3b∪V4 109과제 본문, 1~5과제에만 나오면 FAIL) / 5 기준 번들 대비 변경(+eval_config가 v10 8분·28회보다 크면 WARN, max_time_minutes 없으면 FAIL) / 6 제출 노트북 COMPLETE + 출력 sha = 로컬 zip / 7 제출 가능 여부(PENDING/RUNNING 있음 또는 오늘(UTC) 제출 있음 → FAIL) / 8 같은 sha 이전 제출 WARN / 9 요약 줄(`SUMMARY:`).
- 구현 선택(스펙 보충): 항목 4의 제외 대상은 Python 표준 라이브러리 모듈·내장 이름·키워드, `obj.method`의 마지막이 내장 타입 메서드(startswith 등)인 토큰, 하네스 도구 이름·인자 이름(read_file, start_line 등, venv의 `create_tools`에서 읽음)이다. `.`·`/`가 든 토큰은 전체와 함께 **각 성분도 후보**로 대조하고(`self.extend_tabs`의 `extend_tabs`), 제외는 성분 단위로만 한다. 기준 번들 상속 예외는 **두지 않는다**(오염된 조상의 토큰이 후손에서 통과하므로). 대신 `ALLOW_TOKENS`(토큰→사유) 명시 허용 목록을 두고 허용된 토큰은 `(허용) 파일 토큰 tasks(n): ids — 사유`로 출력한다. 현재 허용: `python3`(인터프리터 이름), `test_data`(일반 테스트 관용어), `_test`(pytest `*_test.py` 패턴 조각). 허용 추가 기준은 일반 단어 / 하네스·대회 공식 문서 이름 / 테스트 관용어 중 하나다. 과제 본문 수가 합집합 수보다 적으면 FAIL. `PRESUBMIT_SKIP_KAGGLE=1`·`PRESUBMIT_ROOT` 사용 시에는 `RESULT: TEST-ONLY (not a submit gate)`, exit 2. 제출 목록은 `--page-size 200`으로 조회하고 200건 이상이면 FAIL(페이지네이션 필요).
- 검증(2026-10-29 09:01~09:04Z): 양성 4번들, 항목별 결과(1~3·4·6 전부 PASS, 5는 v15만 WARN, 8은 v10만 WARN(57042593), 7은 v13(57730016)이 PENDING이라 4번들 모두 FAIL = 정상). 번들당 9.6~10.5초(Kaggle 조회 포함). 음성(저장소 밖 임시 복사본, `analysis/presubmit_negative_test.sh`): (a) `__pycache__/x.pyc` 추가 → 1·3 FAIL, (b) SKILL.md에 `Text.extend_tabs` → 4 FAIL(rich_3061), 2도 FAIL, (c) zip 1바이트 변경 → 1·2 FAIL. 번들·zip 변경 0(git status 확인).
- 리뷰 round 1 반영(2026-10-29 09:14Z 재측정): 음성 10/10 FAIL — (d1~d6) `foo.extend_tabs()`·`self.extend_tabs(8)`·`text.extend_tabs`(rich_3061), `processed_keys.add`(fastapi_14360 등 3과제), `current_swagger_ui_parameters.items()`·`attacker_client.get`(fastapi_14986) 모두 [4] FAIL, (g) v10 system.md+v16 SKILL.md 양쪽에 `Text.extend_tabs` → [4] FAIL(rich_3061). 양성 4번들 [4] PASS 유지(허용 3~4건), 번들당 9.7~11.3초.
- **운영 규칙: 앞으로 제출 승인 요청(사용자에게 "이 번들을 제출할까요")에는 이 스크립트의 출력 전체(항목 1~9 + 요약 줄 + RESULT)를 그대로 붙인다.** 7(제출 가능 여부)이 FAIL이면 제출 승인을 요청하지 않고 채점 종료나 다음 UTC 날짜를 기다린다. 5의 WARN(예산 증가)은 사용자 override 근거를 함께 적고, 8의 WARN은 반복 측정 의도를 적는다. 4의 `(허용)` 목록과 `ALLOW_TOKENS`는 사람이 한 번 읽고 승인 요청에 확인했다고 적는다. 스크립트는 제출하지 않으며, 제출 여부는 계속 사용자가 정한다(§5).

## v16_navskill 실모델 스모크 준비: AGENTS §2 ①② + 스모크 커널 생성 (t_f3235437, 2026-10-29, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음)

- **사용자 결정(override), 2026-10-29**: AGENTS §2는 "실패해도 손실이 제출 1회뿐인 번들의 동작 확인"을 GPU를 쓰지 않는 항목으로 둔다. 사용자는 제출 대기열(22~30h, 채점 중에는 다음 제출이 막혀 ERROR 1회가 1~2일 손실) 사정을 근거로 v16 실모델 스모크(L4×4, 쿼터 약 2~2.5h)를 승인했다("둘 다 진행해줘"). 이 카드는 그 스모크의 **준비**만 한다(GPU 0, push 없음). push는 별도 카드가 사용자 쿼터 확인 후 한다.
- **§2 ① PASS 2개** (v16_navskill 작업 폴더): `.venv/bin/python src/check_bundle.py` (swegemma 0.2.7/adk_submission 0.2.12) RESULT PASS, `.venv_h0211/bin/python src/check_bundle_h0211.py` (0.2.11/0.2.13) RESULT PASS, 선언 도구에 run_skill_script·load_skill·load_skill_resource·list_skills 포함, enable_thinking assert PASS. 프로젝트 루트가 아니라 venv의 python으로 실행해야 한다(시스템 python3은 adk_submission 없음).
- **§2 ② 로컬 소형 모델 (Mac, Ollama 0.40.11)**: `ollama pull gemma4:e4b`(9.5 GB, 공개 가중치) → `ollama create gemma-4-31b-it-qat-w4a16-ct`(FROM gemma4:e4b, num_ctx 32768; 번들이 선언한 모델 이름으로 서버가 응답하게 하는 별칭) → curl로 OpenAI 호환 `/v1/chat/completions` tool_calls 확인(`get_weather` 호출 정상, 모델 준비에 약 25분은 다운로드). 공식 하네스 `.venv_h0211/bin/swegemma eval --sandbox subprocess`에 `OPENAI_BASE_URL=http://localhost:11434/v1`을 주고 v16 번들을 V4 과제 12개(스모크 후보 3개 + 추가 9개; 과제당 1~2분)에 실행. **이 결과는 §1-2 "비교 불가"이며 해결 수를 판정에 쓰지 않는다**(전부 resolved=false였으나 의미 없음).
  - 하네스 예외 0, 도구 호출 파싱 오류 0, 12/12 submit_patch 호출·완료. 결과: `analysis/smoke_prep_local/{table_out,table_out2}.txt`, `summary_out*.json`(원본 trace·patch는 git 제외, 임시 폴더).
  - run_skill_script: 12과제 중 2과제(fastapi_11194, fastapi_11355)에서 각 1회, **둘 다 오류**(성공 0). load_skill 0회. 오류 내용은 둘 다 `{"error": "Script 'fastapi/params.py' not found in skill 'nav'.", ...}`·`Script 'fastapi/' not found in skill 'nav'`: e4b가 `file_path`에 스크립트 경로(`scripts/find.py`)가 아니라 **저장소 파일 경로**를 넣었다. 인수 형식 실례: `{"skill_name":"nav","file_path":"fastapi/params.py","args":["annotation","string","eval"]}`(args=list, 프롬프트 예시와 같은 형식), `{"args":["File","Form","endpoint","parameter"],"file_path":"fastapi/", ...}`(skill_name 생략). 이 경로(도구 호출 → SkillToolset → 오류 JSON 반환 → 모델이 다음 턴에서 복구)는 하네스 예외 없이 끝까지 돈다.
  - 해석 한계: e4b는 31B와 모델·템플릿·사고 예산이 달라 "스킬을 쓰는지(판정 B/C의 기준)"를 예측하지 못한다. 확인한 것은 도구 노출·파싱·오류 경로가 하네스에서 깨지지 않는다는 점이고, `file_path` 인수의 오용 위험은 31B 스모크에서 다시 봐야 한다(오류율이 높으면 판정 A).
- **스모크 커널** `src/make_smoke_kernel.py` → `kernels/smoke_v16_navskill/{smoke_v16_navskill.py,kernel-metadata.json}`(id `weense/gemma4-smoke-v16-navskill`, 비공개, L4, 인터넷 없음; **push 안 함**). 템플릿 `src/smoke/smoke_template.py`는 abv2_template.py의 서빙·평가 경로(wheelhouse 설치, VllmServer TP4·gpu_mem 0.80·32768, EvalConfig+Evaluator subprocess, README §7.2 컨텍스트)를 그대로 쓰고 abv2_lib.py(기록 행·파싱 오류 계수)와 analysis/smoke_summary.py를 내장한다. 번들은 v16 zip 하나(sha256 63728405…270c)를 내장한다. 결정적(두 번 생성 py sha256 동일 2e0c3f47…, round 1 수정 후).
  - 과제 5개(V4 `valset_v4.txt`, 저장소별로 정렬 후 `random.Random(0).sample`; rich 3 → fastapi 2): `rich_3676, rich_3772, rich_3006, fastapi_14306, fastapi_14487`. 순차 실행, eval_config는 번들 그대로(timeout 240초·max_tool_calls 28·max_time 8분·max_turns 80, C_plan 단계에 기록).
  - sha 대조: 템플릿 `B_bundle_sha` 단계(생성 커널 134~150줄, 비교 146줄, 중단 150줄)가 **S0 진단·wheel 설치·vLLM 기동보다 먼저** 내장 파일로 결정적 zip을 다시 만들어 기대 sha와 비교하고 다르면 `finish("ABORT B …")`로 서버 전에 종료한다. 검증: 번들 문자열을 한 글자 바꾼 사본을 DRYRUN → `ABORT B: 번들 sha256 불일치 …`로 B에서 종료, S0 이후 단계 없음.
  - 95분 상한: 생성 커널 `TOTAL_LIMIT = 95 * 60`(41줄), `NEXT_TASK_MIN_S = 9 * 60`(42줄), 과제 루프(456~457줄)에서 `remaining = TOTAL_LIMIT - elapsed()`가 540초 미만이면 새 과제를 시작하지 않고 결과를 저장한다. 과제 1개 상한은 `min(15분, remaining-60초)`. 검증: TOTAL_LIMIT을 300초로 바꾼 사본을 DRYRUN → `time guard: remaining 297s < 540s -> skip [5개]`, `completed(time_guard skipped 5)`로 정상 종료.
  - DRYRUN(`tests/smoke/run_dryrun.sh`, 가짜 /kaggle/input·가짜 TaskResult·서버 없음): 5과제 전부 기록, `smoke_summary.json` 생성, exit 0. 가짜 결과에는 trace가 없어 요약이 하네스 오류로 표시한다(정상). VllmServer 기동·`create_model_registry`만 DRYRUN·LOCAL 모두로 검증되지 않아 첫 실행에서 확인된다(나머지는 아래 LOCAL 모드로 검증).
  - [round 1/3 🔴 반영] import 2개 교체: `swegemma.models.discovery.validate_single_declared_model`(0.2.11에 없음) → `adk_submission.discover_declared_models`(정확히 1개 아니면 서버 기동 전 `ABORT C`), DRYRUN 레지스트리 `setup_gemma_model_registry`(0.2.11에 없음) → `adk_submission.ModelRegistry()`. 검증 A: 기본 PYBIN `.venv_h0211`(swegemma 0.2.11, adk-submission 0.2.13)로 `run_dryrun.sh` exit 0·5과제 기록, A_env 줄 `{"swegemma": "0.2.11", "adk-submission": "0.2.13", "google-adk": "1.36.1", ...}`, 변조 사본 → `ABORT B` (로그 analysis/smoke_prep_local/local_mode_r1/dryrun_*_h0211.log).
  - [round 1/3 🔴 반영] LOCAL 모드(`SMOKE_LOCAL_OPENAI=1`, 기본 꺼짐, `tests/smoke/run_local.sh`): wheel 설치·GPU 검사·vLLM 기동을 건너뛰고 로컬 ollama 별칭을 `ModelRegistry`에 LiteLlm으로 등록(swegemma.cli `_build_cli_model_registry`와 같은 방식)한 뒤 **실제 `Evaluator.evaluate_task`**를 `run_task`로 돌린다(`SMOKE_LOCAL_TASKS`로 과제 선택). `.venv_h0211`(0.2.11)에서 rich_3676 실행 51.1초: status=done, harness_error 0, tools 8, submit_patch 1, TimedContext·asyncio.wait_for·append_task_result·trace_path 모두 동작(records.jsonl·task_results.jsonl 1행, traces/trace_rich_3676.json 존재). 증거: analysis/smoke_prep_local/local_mode_r1/. 점수는 e4b라 비교 불가.
  - 출력: `/kaggle/working/smoke/records.jsonl`, `smoke/v16_navskill/{logs,traces,patches,test_outputs,task_results.jsonl}`, `smoke_summary.json`, `run_meta.json`, `vllm_server.log`.
- **요약 스크립트** `analysis/smoke_summary.py <출력 폴더> [json 경로]`: 열 = 완료, 하네스 오류, 총 도구 호출, run_skill_script 성공/오류, load_skill, read_file, run_command(grep), submit_patch, 경과 시간, budget_hit(+ 인수 형식 예, 관찰 예). 판정 규칙 A/B/C를 `verdict_rule`로 계산한다. **검증**: abv2 v10_temp10 폴더(`~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/v10_temp10`)에서 n_tasks 34(= task_results.jsonl 34줄 = records의 v10 행 34 = trace 34), run_skill_script 성공 0·오류 0, load_skill 0, 하네스 오류 0, 평균 agent 266.8초·과제 벽시계 285.0초(판정 C의 12h 비교 기준). 스크립트의 run_skill_script 성공/오류 판정(관찰 JSON의 error/status)은 위 로컬 오류 사례로 오류 쪽만 확인했다. 성공 사례의 관찰 형식은 31B 실행 후 확인.
- **제출 전 점검** `src/presubmit_check.py v16_navskill`: [1]~[6][8] PASS, [7] FAIL(v13 57730016 PENDING = 정상), RESULT FAIL. 출력 전체는 카드 결과에 붙였다.
- **다음 카드(스모크 push) 판정 규칙**: A 제출 보류+원인 카드 = 하네스 오류 ≥1 또는 run_skill_script 오류 > 성공. B 순서 뒤로(v14 다음) = A가 아니고 스킬 성공 호출 과제 ≤2/5(사실상 v10과 같게 동작). C 제출 순환(v10과 번갈아) = A가 아니고 스킬 성공 호출 과제 ≥3/5; 과제당 평균 시간이 v10 abv2 평균(agent 266.8초) 이하면 12h 위험 없음, 초과하면 그 값을 보고. 해결 수(n=5)는 참고만.

## v16 실모델 스모크 push (t_052b4fb8, 2026-10-29)
- 커널 `weense/gemma4-smoke-v16-navskill` v1, push 1회. 변경은 vLLM startup_timeout 20→30분 1줄(커널 py sha256 `b9cba129…`, 이전 `2e0c3f47…`, commit e113e5e). DRYRUN(.venv_h0211) exit 0, records 5.
- 번들 v16_navskill sha 일치(`63728405…`, run_meta B_bundle_sha match). 상태 COMPLETE, run_meta.final=completed, records 5행, time guard skip 0.
- 시간: 커널 2,170.6s(약 36분; vLLM 기동 366.5s) → GPU 쿼터 약 0.72h×2 ≈ 1.2h. 남은 쿼터 약 21h−1.2h ≈ 19.8h(사용자 확인값 기준 추정).
- 출력: `data/smoke_v16_gpu/`(git 제외). 채점: V4 채점기 `--v4-envs` → `v4_grade.jsonl`(참고용; 커널 내 resolved와 일치: rich_3006·rich_3676 해결 2/5).
- 31B의 run_skill_script: 5과제 중 1과제(fastapi_14306)만 호출, 10회 중 성공 1·실패 9. 실패 9개 모두 `INVALID_ARGUMENTS "Argument 'skill_name' is required"` — 모델이 `file_path`에 `scripts/view.py\`,skill_name:\``처럼 따옴표 깨진 문자열을 넣어 skill_name이 사라짐. 첫 호출은 정상(skill_name=nav, file_path=scripts/view.py, args=list). 저장소 경로를 file_path에 넣는 e4b식 오류는 0회.
- 실패 분류: fastapi_14306 빈 패치(도구 예산 28 소진, 스킬 오류 9회 중 소모), fastapi_14487 테스트 실패, rich_3772 테스트 실패(로컬 채점 exit 137, 커널도 미해결; 도구 예산 소진).
- 판정 규칙 A (run_skill_err 9 > ok 1) → 제출 보류 + 원인 카드.

## v17_navskill2: 스킬 호출 문구 수정 번들 + 스모크 커널 준비 (t_0cde1731, 2026-10-29, CPU·로컬만·GPU 0·대회 제출 없음)
- **배경**: v16 31B 스모크(t_052b4fb8)에서 스킬 호출 과제 1/5, 10회 중 9회가 같은 인수의 INVALID_ARGUMENTS(백틱 경계 깨짐으로 skill_name이 file_path에 흡수). 가설: 파이썬 호출 문법·백틱 예시를 모델이 흉내 내며 경계를 깬다. 사용자 결정 "일단 진행이나 해보자"(10/29). 기대 효과는 작다(사용률 1/5; 포럼도 스킬 효과 작다고 보고).
- **번들** `submissions/v17_navskill2/` (종류: 스킬 호출 안내 문구, 기준 v16_navskill): `diff -r` = system.md −2/+3, SKILL.md −2/+2. agent.yaml·eval_config.yaml·configs/sampling.yaml·find.py·view.py는 v16과 `cmp` 동일. zip 7,410 B, sha256 `3b83fa7ce6c661101dce16574a51f48a70dde47f4a2e05aa9e4617f513443265`, md5 `deaff8b1a0ef47df79d4b48456efc4d6`(빌드 2회 동일). `check_bundle_h0211` PASS(files=7, compile OK, enable_thinking assert). 상세 `submissions/v17_navskill2.CHANGES.md`.
- **제출 노트북** `kernels/submit_v17_navskill2/`(`make_submit_kernel.py`에 헤더 분기 1개 추가; 기존 submit 커널 전부 재생성 후 `git status` 변화 0). push 1회(CPU, GPU off): `weense/gemma4-agent-submit-v17-navskill2` v1 COMPLETE, 출력 sha `3b83fa7c…` = 로컬 zip. 대회 제출 안 함.
- **presubmit_check v17_navskill2**: [1]~[6][8] PASS, [7] FAIL(v15 57770807 PENDING = 정상), RESULT FAIL. 전체 출력은 카드 결과에 붙였다.
- **스모크 커널**: `make_smoke_kernel.py <번들> <기대 sha> [out_dir]` (인수 없으면 v16). 템플릿 `BUNDLE`·`notebook` 2곳을 플레이스홀더로 바꿨다. (a) v16으로 재생성한 py sha256 = `b9cba1293a9c84bde7bd7c00e12e4cc9edd09b0f60aef63941125deeaede428f`(커밋본과 동일, 이 시점 smoke_summary는 확장 전). 참고: smoke_summary.py가 커널에 내장되므로 확장 뒤 v16 커널을 다시 만들면 sha가 달라진다 — 커밋된 v16 커널은 그대로 두었다. (b) `kernels/smoke_v17_navskill2/`(id `weense/gemma4-smoke-v17-navskill2`, 과제 5개 v16과 동일, startup 30분, 95분 상한, sha 대조 동일; 내장 smoke_summary는 확장판). push 안 함. (c) `.venv_h0211` DRYRUN exit 0(5과제), tamper → `ABORT B`. `tests/smoke/run_{dryrun,local}.sh`는 `KERNEL` 환경변수로 커널 경로를 받는다(기본 v16).
- **§2 ② 로컬 e4b**(ollama gemma4:e4b 별칭, `SMOKE_LOCAL_OPENAI=1`, 비교 불가·점수 판정 안 씀): 3과제 276초, 하네스 오류 0, submit_patch 3/3.

  | 과제 | 도구 | run_skill_script 성공/오류 | 오류 메시지 |
  |---|---|---|---|
  | rich_3676 | 12 | 0/0 | - |
  | fastapi_14306 | 10 | 0/1 | `Script 'fastapi' not found in skill 'nav'.` (SCRIPT_NOT_FOUND; args는 올바른 리스트, file_path에 디렉터리명) — 거부 뒤 같은 호출 재시도 없음, grep으로 전환 |
  | fastapi_14487 | 7 | 0/0 | - |
  e4b는 31B와 달라 사용률을 예측하지 못한다. 확인한 것은 새 문구에서도 도구 경로가 깨지지 않고, 거부 뒤 반복 호출이 없다는 점뿐이다.
- **smoke_summary.py 확장**(기존 열·JSON 키 불변, 추가만): run_skill_script 오류 종류(skill_name 누락(INVALID_ARGUMENTS) / script not found / 기타), 거부 직후 같은 도구·같은 인수 재호출 횟수(도구별). 검증: `data/smoke_v16_gpu` → fastapi_14306 INVALID_ARGUMENTS **9**, run_skill_script 동일 재호출 **8**(다른 과제 0; rich_3676 edit_file 4는 다른 도구의 거부 후 재호출). 증거 `analysis/smoke_prep_local/v17_navskill2/`.
- 한계: v17 성능 주장 없음. 31B 스모크는 다음 카드(GPU 승인 필요).

## v17_navskill2 실모델 스모크 push (t_426ccd75, 2026-10-29, GPU)
- push 전 확인: `kaggle kernels list --mine`에 실행 중 GPU 커널 없음(v16 스모크 COMPLETE), 커널 EXPECTED_SHA `3b83fa7c…3265` = `submissions/v17_navskill2.zip`, startup 30분(`make_vllm_cfg(30*60)`), 과제 5개 v16과 동일. 사용자 override(2026-10-29)로 GPU 승인.
- 커널 `weense/gemma4-smoke-v17-navskill2` v1, push 1회(21:53 KST), COMPLETE. run_meta final=completed, B_bundle_sha match, `total_elapsed_s` 2,035.3s ≈ 0.565h → 쿼터 약 1.13h(×2). 남은 쿼터 약 19.8h−1.1h ≈ 18.7h(추정). 출력 `data/smoke_v17_gpu/`(git 제외).
- 결과(smoke_summary): 하네스 오류 0, run_skill_script 성공 1/오류 5, 스킬 성공 과제 1/5(rich_3772만 호출), 오류 5개 모두 `INVALID_ARGUMENTS 'skill_name' is required`(file_path=`scripts/view.py\`,skill_name:` — v16과 같은 백틱 흡수), 같은 인수 재호출 run_skill_script 4. 평균 agent 244.3s(v10 abv2 266.8s 이하), 과제 벽시계 310.8s. verdict_rule = **A**(run_skill_err 5 > ok 1).
- V4 채점(`--v4-envs`, 참고): rich_3006 해결, rich_3676·rich_3772(exit 137)·fastapi_14487 미해결, fastapi_14306 빈 패치 → **1/5**(v16 2/5).
- 도구별 인수 경계 깨짐(`analysis/malformed_args.py`: 키가 식별자 아님 또는 INVALID_ARGUMENTS/mandatory 거부; 참고용, 판정 미사용): v16 데이터에서 먼저 재현 **17**(run_skill_script 9, edit_file 7, read_file 1) → v17 **6**(run_skill_script 5, write_file 1).
- v16 대비(`analysis/smoke_compare_v16_v17.py`, 표 `data/smoke_v17_gpu/compare_v16_v17.md`):

| 과제 | 버전 | 도구 | 스킬 성공/오류 | 깨진 인수 | budget_hit | agent_s | V4 해결 |
|---|---|---|---|---|---|---|---|
| fastapi_14306 | v16 | 28 | 1/9 | run_skill 9 | tool | 216.8 | 빈 패치 |
| | v17 | 28 | 0/0 | - | tool | 187.8 | 빈 패치 |
| fastapi_14487 | v16 | 25 | 0/0 | - | none | 278.8 | N |
| | v17 | 28 | 0/0 | - | tool | 288.7 | N |
| rich_3006 | v16 | 16 | 0/0 | - | none | 92.7 | Y |
| | v17 | 15 | 0/0 | - | none | 114.4 | Y |
| rich_3676 | v16 | 28 | 0/0 | edit_file 7 | tool | 282.1 | Y |
| | v17 | 28 | 0/0 | - | tool | 182.7 | N |
| rich_3772 | v16 | 28 | 0/0 | read_file 1 | tool | 473.5 | N |
| | v17 | 28 | 1/5 | run_skill 5, write_file 1 | tool | 447.7 | N |

- **판정 A**: 스킬 오류 5 > 성공 1. 스킬 방향 종료, v17 제출 안 함. 문구 수정은 백틱 경계 깨짐을 없애지 못했다(스킬을 부른 과제 1개에서 다시 발생). 호출 과제 수가 1이라 문구 효과의 크기는 알 수 없고, 해결 수(1/5 vs 2/5, n=5)는 참고로만 쓴다.

## Gemma4 도구 인수 깨짐 역추적: vLLM 0.19.1 gemma4 파서로 거꾸로 재현 (t_741d8903, 2026-10-29, CPU만·GPU 0·제출/푸시 없음)
- 상세: `docs/argtrace.md`. 코드: `analysis/argtrace/{collect,reproduce,replay_plan,vllm_shim}.py`, 원본 파서 `vendor/`(sha256 기록). 데이터(`data/argtrace/`)는 gitignore.
- 파서: vLLM 0.19.1 sdist, `gemma4_tool_parser.py` sha256 `682b2152…b9de6b889`. 실행 방법 (a) linux/amd64 python3.12 컨테이너에 실제 vllm 0.19.1 설치 → 설치 파일 sha256이 vendor와 일치, 결과 바이트 동일 / (b) 호스트용 스텁(원본 파일 수정 없이 exec).
- 사례: v16 17 / v17 6 (기대와 일치), abv2 139 = 필수 누락 거부 126(CSV 113+13과 일치) + 거부 없이 실행된 read_file 키 따옴표 13. 모양: (a) 값 끝 `닫는문자,다음키:` 흡수 v16+v17 22/23, abv2 125/139 · (b) 비식별자 키만 1/23, 13/139 · (c) 1 · (d) 0. 닫는 문자는 백틱(22/22, abv2 118)·큰따옴표 6·작은따옴표 1.
- 거꾸로 재현: v16+v17 **23/23 정확 일치(100%)**, abv2 시드0 30건 30/30, abv2 전체 139/139. 닫는 문자만 `<|"|>`로 고친 대조는 22/22·125/125가 정상 인수. H2(정상 구분자 안 특수 문자열) 왕복 76/84, 실패는 글자 그대로 `<|"|>`·`}<tool_call|>` 텍스트뿐 → 관찰 사례 설명 0건. H3 기각(짧은 단일 줄에서도 발생, ≥1000자 0/34). H4는 다른 증상(호출 소실). H5 기각.
- **결론: M 우세(잠정, 원문 미관찰)**. 모델이 `<|"|>` 대신 `` ` ``/`"`/`'`를 닫는 문자로 쓰면 파서(오류 없이)가 다음 키 값의 여는 `<|"|>`를 닫는 구분자로 소비해 필수 키가 흡수된다. 토크나이저에 `` `, ``(8347)·`",`(827)·`',`(963) 병합 토큰이 있어 `<|"|>`+`,` 대신 병합 토큰을 고르는 실수로 의심 — 미검증.
- 포럼 MRE(thought 채널 안의 호출 소실)는 파서 코드로 증상을 확인했으나 우리 사례(호출 도달·인수 오염)와 겹치지 않음.
- GPU 재생 계획(실행 안 함): 깨진 10곳, `/tokenize`→`/v1/completions`(파서 없음, logprobs)로 원문 n=8, 예상 15분(최악 41분), L4×4 쿼터 약 0.5~1.4h. 도구 스키마 덤프가 선행 필요.

## Gemma4 원문 재생 실험 준비: 깨진 10곳 + 정상 5곳 × 프롬프트 2조건 (t_a935a524, 2026-10-29, CPU·로컬만·GPU 0·Kaggle push 없음·git push 없음)

사전 등록 설계(카드 본문)를 그대로 구현했다. 수치(R0 0.15 / R1 0.5배·+0.10 / M 0.90)는 `analysis/argtrace/replay_lib.py` 상단 상수로 고정. **이 카드는 준비만이다 — 모델 원문은 아직 한 줄도 보지 못했다.**

**1. 도구 스키마 덤프** (`analysis/argtrace/dump_tools.py`, `.venv_h0211` = swegemma 0.2.11 / adk_submission 0.2.13 / google-adk 1.36.1)
- 방법: 번들을 `compile_submission`(오프라인) → ADK `Runner`로 1턴 실행하되 `OPENAI_BASE_URL`을 로컬 **가짜 OpenAI 서버**로 둔다. LiteLlm이 vLLM에 보냈을 `/chat/completions` 요청 본문에서 `tools`·`messages[0]`(system)을 그대로 저장. 모델·GPU 불필요(가짜 서버는 "ok"만 답함).
- 산출(gitignore, `data/replay/`): `tools_{v9_budgetfit,v10_temp10,v16_navskill,v17_navskill2}.json`, `system_<번들>.txt`, `request_<번들>.json`.
- 도구 수: v9·v10 = 9개(`run_command`…`get_code_subgraph`), v16·v17 = 13개(+`list_skills`·`load_skill`·`load_skill_resource`·`run_skill_script`). 요청 본문 나머지 키: `max_completion_tokens 8192`, `temperature`(v9 0.2 / 나머지 1.0), `top_p 0.95`, `chat_template_kwargs{enable_thinking:true}`, `thinking_token_budget 4096`.
- 발견: 실제 시스템 메시지는 trace의 system 단계(5134자)에 **ADK가 덧붙인 블록**(에이전트 이름 안내 + v16/v17은 스킬 안내)이 더해진 것이다(v16 6524자, v17 6656자, v9·v10 4731자). trace의 system은 그 접두부일 뿐이라 재생에는 덤프한 시스템 메시지를 쓴다.

**2. 지점 15곳과 복원 검증** (`analysis/argtrace/build_sites.py` → `data/replay/sites.jsonl`, `sites_report.json`)
- 깨진 10곳 = `select_sites(cases.jsonl, 10)` 그대로. 정상 5곳 = 같은 10개 trace에서 edit_file/run_skill_script/write_file 호출이 1개뿐이고 cases.jsonl에 없으며 키·꼬리가 정상인 step 중 **ADK 컨텍스트 압축 이전**인 것(후보 16개)을 `random.Random(0)`으로 섞어 trace당 최대 2곳으로 5개.
- 검증 = Kaggle 모델 토크나이저 chat_template으로 렌더한 토큰 수 vs trace 그 step의 `metrics.prompt_tokens`, ±2%. **assistant 메시지의 `message`를 content로 넣었을 때 일치**(비우면 -1~-15%): 14/15 통과, 범위 -0.55%~+0.89%.

| 지지점 | 도구 | 종류 | 지운 백틱(=바이트) | trace 토큰 | 렌더 A | 차이 | valid |
|---|---|---|---|---|---|---|---|
| b01 v16 rich_3676 s14 | edit_file | 백틱 | 98 | 13217 | 13180 | -0.28% | ✓ |
| b02 v16 rich_3772 s4 | read_file | 키 따옴표 | 98 | 6580 | 6573 | -0.11% | ✓ |
| b03 v16 fastapi_14306 s10 | run_skill_script | 백틱 | 98 | 8192 | 8167 | -0.31% | ✓ |
| b04 v17 rich_3772 s5 | run_skill_script | 백틱 | 82 | 6250 | 6240 | -0.16% | ✓ |
| **b05 v17 rich_3772 s29** | write_file | 백틱 | 82 | 14054 | **22012** | **+56.6%** | **✗** |
| b06 v9 rich_3052 s4 | edit_file | 큰따옴표 | 64 | 6815 | 6808 | -0.10% | ✓ |
| b07 v9 fastapi_14258 s22 | edit_file | 백틱 | 64 | 12358 | 12297 | -0.49% | ✓ |
| b08 v10 rich_3454 s7 | edit_file | 백틱 | 64 | 9327 | 9311 | -0.17% | ✓ |
| b09 v10 rich_2725 s4 | read_file | 키 따옴표 | 64 | 6872 | 6865 | -0.10% | ✓ |
| b10 v9 rich_4077 s5 | write_file | 큰따옴표 | 64 | 6478 | 6468 | -0.15% | ✓ |
| n01 v9 rich_3052 s13 | edit_file | 정상 | 64 | 12300 | 12266 | -0.28% | ✓ |
| n02 v16 fastapi_14306 s9 | run_skill_script | 정상 | 98 | 6956 | 6934 | -0.32% | ✓ |
| n03 v9 fastapi_14258 s26 | edit_file | 정상 | 64 | 13226 | 13153 | -0.55% | ✓ |
| n04 v10 rich_2725 s9 | write_file | 정상 | 64 | 13777 | 13900 | +0.89% | ✓ |
| n05 v9 rich_3052 s12 | edit_file | 정상 | 64 | 12036 | 12005 | -0.26% | ✓ |

- **b05는 검증 실패**: 이 trace는 step 18·31에서 프롬프트가 15224→8190, 15622→7225로 줄었다(ADK 이벤트 압축). 압축 요약은 trace에 없어 step 29 프롬프트를 복원할 수 없다(복원본은 압축 전 전체 대화라 +56%). 지점 선택 규칙은 사전 등록이라 바꾸지 않았다. 요약 JSON은 전체 15곳 판정(사전 등록)과 **valid 14곳만의 민감도**(`sensitivity_valid_sites_only`)를 나란히 낸다. 판단은 리뷰어에게 넘긴다.
- 정상 5곳 중 v9 번들이 3곳이고 edit_file이 4곳이다(무작위 추출 결과 그대로). v9 번들의 실제 temperature는 0.2이지만 카드 설계대로 모든 지점에 1.0을 쓴다(커널 요약에 기록).
- 조건 B: 백틱만 지움. 시스템 프롬프트에서 v9·v10 64개, v16 98개, v17 82개(모두 ASCII 1바이트라 바이트 수와 같다). 대화 기록·도구 스키마는 두 조건이 같다. 도구 스키마 설명 안의 백틱은 카드 설계대로 건드리지 않는다.

**3. 분류 함수 검증** (`analysis/argtrace/replay_lib.py::classify_sample`, `test_classify.py`)
- 분류기는 vLLM 비스트리밍 서빙 경로(reasoning parser → tool parser, 실제 파서 코드)로 호출을 뽑고, 깨짐 = 흡수(값 끝 `닫는문자,키:`) / 키 오염(비식별자 키) / 필수 키 누락(덤프한 스키마의 required). 닫는 문자는 원문 정규식으로 backtick/dquote/squote, 키에 낀 따옴표는 key_quote. `<channel|>` 전에 낸 호출은 `mre_dropped`(서버에서 소실)로 따로 센다.
- reproduce.py로 역구성한 원문 162건: **162/162 깨짐**(v16 17, v17 6, abv2 139), 닫는 문자 분포 backtick 140·dquote 6·squote 1·key_quote 14·none 1, reproduce 기록과 불일치 0.
- 대조(카드 정의 = reproduce.py의 control_fixed와 같은 최소 원문에서 닫는 문자만 `<|"|>`로 고침): **0/147 깨짐**. 참고로 전체 원문에서 닫는 문자만 고친 엄격 대조는 4/147이 깨진다 — 관찰 인수에 닫는 문자 오류와 무관한 비식별자 키(앞선 오류 찌꺼기)가 이미 섞인 사례(rich_3454 s16·s18, rich_3052 s5, rich_4077 s36)라 역구성 자체의 한계다.
- 지어낸 단위 예시 10개(정상 2, 백틱·큰따옴표·작은따옴표·skill 접합부·키 따옴표·필수 키 누락 각 깨짐, 채널 안 호출 소실, 호출 없음) 전부 기대대로. 실행: `python3 analysis/argtrace/test_classify.py` → RESULT PASS.

**4. 재생 커널** (`src/make_replay_kernel.py` + `src/replay/replay_template.py` → `kernels/replay_argtrace/`, **gitignore·private**)
- 서빙은 스모크 커널과 같다(wheelhouse 설치, `VllmServer` TP4·gemma4 파서·startup 30분·max_model_len 32768). 생성은 지점·조건마다 `/tokenize`(서버 템플릿, tools, enable_thinking) → token ids → `/v1/completions`(n=8, max_tokens 4096, temperature 1.0, top_p 0.95, logprobs 5, skip_special_tokens false, return_token_ids, seed 고정). 최대 8개 요청 병렬. 시작 후 75분 상한(마지막 90초는 저장 몫) — 넘기면 남은 작업을 건너뛰고 요약 저장. 깨진 지점을 먼저 처리해 시간이 모자라면 정상 지점이 잘린다.
- 출력 `replay_raw.jsonl`(원문·token ids·token 문자열·logprob·도구 호출 구간 상위 5 logprob·병합 토큰 수), `replay_summary.json`(셀별 지표, 지점별, R0/R1/R2, M, valid-only 민감도, 작업 로그), `run_meta.json`. 서버 토큰 수를 로컬 렌더·trace와 비교해 작업 로그에 남긴다.
- 한계: `thinking_token_budget`(4096)은 chat 요청 전용 필드라 completions에 적용되지 않는다(vLLM 0.19.1 `CompletionRequest`에 없음, 소스 확인) → max_tokens 4096이 총 상한이고 thinking 중 잘린 샘플은 no_call로 센다. 서버 파서 분류는 설치된 vllm 클래스(`ARGTRACE_REAL=1`)를 쓰고 임포트 실패 시 vendor 파일로 대체(어느 쪽인지 meta에 기록).
- 모드: `REPLAY_MODE=vllm`(기본) / `ollama` / `dryrun`. 커널 py 290KB, sha256은 생성 시 출력(결정적). 대회 데이터가 내장되어 있으므로 이 폴더는 커밋하지 않는다.

**5. 로컬 검증**
- DRYRUN(`REPLAY_MODE=dryrun`, 가짜 원문): 30작업 전부 ok, exit 0, 요약 생성. **값은 의미 없다**(경로 점검용).
- ollama e4b raw(`REPLAY_MODE=ollama`, `/api/generate raw:true`, 지점 b06·b03 × 조건 2 × n=2, max_tokens 1024, **§1-2 비교 불가**): 렌더(HF chat_template) → raw 생성 → 서빙 경로 분류 → 요약까지 4작업 전부 완주, 26.8초, `replay_summary.json` 생성(R0=0.0 → "판정 불가"로 정상 출력). ollama raw 출력에 `<|tool_call>`·`<|"|>` 특수 토큰이 그대로 나오는 것을 확인(8/8). 첫 실행(스레드 간 transformers 임포트 경쟁으로 1작업 실패 → 락으로 수정)에서는 b03 A에서 e4b가 큰따옴표로 닫은 깨짐 1건이 분류기에 의해 `broken/dquote`로 잡혔다. 증거: `data/replay/local_ollama/`.

**6. 예상 GPU 시간** (지점 15 × 조건 2 × n=8 = 30작업 × 8 = 240샘플)
- 기동: 스모크 v16 기준 wheel 설치 79초 + vLLM 기동 366초 → 준비 완료까지 약 487초(8.1분). 이 커널은 번들·Evaluator 설정이 없어 같거나 약간 짧다.
- 생성: 스모크 trace 155호출의 완료 토큰 중앙값 118·평균 251·p90 585·최대 4785. 30요청을 8병렬로 4개 물결로 처리, 요청당 가장 긴 샘플이 시간을 정한다. 예상 6~12분(프리필 10k 토큰 프롬프트 8개/물결 포함), 최악(모든 요청에서 샘플이 4096토큰까지, 배치 시 스트림당 15~34 tok/s) 약 20~30분.
- 합계: **예상 약 15~22분 / 최악 약 40분 / 커널 상한 75분**. L4×4 쿼터 2배 차감 반영 예상 약 0.5~0.75시간, 상한 2.5시간. 남은 주간 쿼터는 이 카드에서 확인할 수 없다(실행 시점에 확인).
- AGENTS §2 GPU 필수 3항목(GPU 카드 작성용): ① CPU·LB로 안 되는 이유 — 모델 원문은 서버에서만 나온다(trace·vLLM 로그에는 파서 결과만). ② 결과별 결정 — R0<0.15면 판정 불가로 종료, R1 충족이면 v19_nobacktick을 다음 비교 후보로, R2면 v18(도구 제거) 후보 유지, M≥90%면 M 확정. ③ 쿼터 — 위. **t_741d8903 리뷰어 의견(🟡)대로 P/M 질문은 이미 CPU에서 결론 났고 이 재생이 바꾸는 결정은 "v19_nobacktick을 후보로 올리느냐"뿐이다 — AGENTS §2 "결정을 바꿀 때만" 조건 충족 여부와 이미 승인된 실행 끝에 붙이는 형태로 할지는 사용자 판단.**

**7. 변경 파일**: `analysis/argtrace/{dump_tools,build_sites,replay_lib,test_classify}.py`, `src/make_replay_kernel.py`, `src/replay/replay_template.py`, `.gitignore`(+`kernels/replay_argtrace/`), 이 절. 데이터·커널 폴더는 gitignore.

**8. round 1 리뷰 반영 — 분류기 보강 (사전 등록 수치·max_tokens·지점 불변)**
- 구멍: 흡수 뒤 값이 숫자(`filepath:<|"|>a.py`,start_line:5,…` — abv2 fastapi_15280 s4·s5 모양), 마지막 키·단일 키를 백틱으로 닫음, 앞선 코드에 `"x", b:`가 있어 닫는 문자 오판, 쉼표 앞 공백. 162건 재구성 세트는 거부된 흡수 모양만 담아 이를 못 잡았다.
- 수정(`replay_lib.classify_sample`): ① 호출 단위(`<|tool_call>`…`<tool_call|>`, 닫힘 없으면 끝까지)로 `<|"|>` 개수가 홀수면 broken, shape `unterminated`(absorb·bad_key가 먼저 걸리면 그 값, missing_key보다 앞). `raw_unbalanced`도 호출 단위. ② 닫는 문자 순서: 흡수된 값의 TAIL group(1) → 짝 없는 `<|"|>` 뒤 첫 `` [`"']\s*(,|}|$) `` → 마지막 대안 RAW_CLOSER. TAIL·RAW_CLOSER는 쉼표 앞 `\s*` 허용. ③ 🟡: `<|tool_call>`이 있는데 파싱 0개면 `unparsed_call`(no_call과 분리, 셀 요약 `n_unparsed_call`, R0 분모 불변).
- 검증: 재구성 162/162 깨짐·닫는 문자 불일치 0·대조 0/147 유지, 단위 10/10 유지 + 신규 probe 9개(P1·P2·P3·P4·P6·P9·P10·P11·P12) 전부 기대대로, RESULT PASS. 엄격 대조는 4→9/147(참고용; 닫는 문자만 고친 전체 원문에 앞선 오류 찌꺼기가 남아 `unterminated`로 잡히는 역구성 한계, 카드 정의 대조 아님).
- local_ollama 8샘플에 새 분류기 적용: 판정 바뀐 샘플 0. 커널 재생성 sha256 `712187e2…a88968`, DRYRUN exit 0(30작업).

## Gemma4 원문 재생 실험 push 결과 (t_7cd16dfa, 2026-10-29, GPU L4×4 1회·대회 제출 없음·git push 없음)

**1. push 이력**: 사전 확인 통과(DRYRUN 30작업=15지점×2조건, n=8, startup 30분·상한 75분, private, 커널 sha `712187e2…a88968`, `kernels list --mine` 실행 중 없음). `kaggle kernels push` 3회 시도 중 앞 2회(14:51:38Z·15:01:45Z)는 "Maximum batch GPU session count of 2 reached"로 거부(버전 미생성, 1회로 세지 않음). 3번째(15:11:43Z)에서 **Kernel version 1 생성 = push 1회**. 재push 없음. 다른 프로젝트 세션은 건드리지 않았다.
**2. 실행**: `weense/gemma4-replay-argtrace` v1 COMPLETE. 스크립트 시작 15:11:52Z, 생성 단계 종료 946초, 로그 끝 959초 → **실행 약 16분, L4×4 쿼터 2배 차감 약 0.53시간**(예상 0.5~0.75h 안, 상한 2.5h의 21%). 남은 주간 쿼터 약 18.7h → 약 18.2h(추정). 출력: `data/replay_gpu/`(gitignore). 프롬프트 토큰은 로컬 렌더와 ±0.02%, trace와 ±1.3% 안.
**3. 독립 재계산**: `analysis/argtrace/recompute_gpu.py`가 replay_raw.jsonl 240샘플에 `classify_sample`을 다시 적용한다. 커널 `replay_summary.json`과 셀별 n_call·n_broken·닫는 문자·shape가 전부 일치.
**4. 판정**(샘플 단위 = 호출 있는 샘플 중 깨진 호출이 있는 샘플 비율; 호출 2개 이상 샘플은 0이라 호출 단위 비율과 같다)
| | 사전등록 15곳 | 유효 14곳(b05 제외) |
|---|---|---|
| A 깨진 10곳 | 18/78 = 0.231 | 18/70 = 0.257 |
| B 깨진 10곳 | 22/79 = 0.278 | 22/71 = 0.310 |
| A 정상 5곳 | 4/39 = 0.103 | 같음 |
| B 정상 5곳 | 2/40 = 0.050 | 같음 |
- **R0 = 0.231 ≥ 0.15 → 재현됨**(판정 불가 아님). **R1 불충족**(B_broken ≤ 0.5·R0 = 0.115 필요, 실제 0.278; 정상 지점 조건은 충족). **R2 = 참 → 백틱 가설 기각, v18 후보 유지.** 14곳 민감도 판정도 같아 "판정 불확실" 아님.
- **M 확정 안 됨**: 조건 A 깨진 22개 중 닫는 문자가 백틱·따옴표인 것 13개 = 0.591(<0.90). 나머지 9개는 키에 낀 따옴표(key_quote, bad_key 모양). 닫는 문자 분포(A 전체): 백틱 9 / 큰따옴표 3 / 작은따옴표 1 / key_quote 9. B 전체: 백틱 9 / 큰따옴표 5 / 작은따옴표 1 / key_quote 9.
- 보정 규칙(#152)으로 다시 센 닫는 문자: unterminated는 A에 1건뿐이고, 커널식과 보정 모두 같은 값 → **바뀐 판정 0, M 값 동일**. shape별: A absorb 10 / bad_key 11 / unterminated 1 / missing_key 0, B absorb 13 / bad_key 11 / 0 / 0. clean인데 closer=none인 호출 0(A·B).
- 해석: 백틱을 시스템 프롬프트에서 지워도(조건 B) 깨짐이 줄지 않았고(0.231→0.278) 모델이 백틱·따옴표로 닫는 문자열을 계속 만든다. 정상 지점도 A 10%에서 깨진다(n03 fastapi 4/8, 지점 하나에 집중). 표본이 작아(지점당 8) B>A 차이 자체는 유의하지 않다 — 결론은 "백틱 제거가 절반 이하로 줄이지 못한다"까지.
**5. 한계·확인 항목**: 4096토큰 안에 도구 호출이 없는 샘플 A 3/120 = 2.5%(no_call 2, 추론 채널 안 호출 소실 1; finish=length 2), B 1/120 = 0.8%(unparsed_call 1, length) — 30% 훨씬 아래. 호출 2개 이상 샘플 0건(A·B). 샘플링 temperature 1.0·top_p 0.95·n=8, 지점당 근거는 8샘플.

**지점별 샘플 단위 깨짐(A/B, 호출 있는 샘플 중)**
| 지점 | A | B | A 닫는 문자 | B 닫는 문자 |
|---|---|---|---|---|
| b01 v16 rich | 2/8 | 1/8 | key_quote 2 | key_quote 1 |
| b02 v16 rich | 3/8 | 5/8 | key_quote 3 | key_quote 5 |
| b03 v16 fastapi | 1/8 | 2/8 | backtick 1 | backtick 2 |
| b04 v17 rich | 0/8 | 0/8 | – | – |
| b05 v17 rich (유효 아님) | 0/8 | 0/8 | – | – |
| b06 v9 rich | 0/6 | 3/7 | – | dquote 3 |
| b07 v9 fastapi | 1/8 | 2/8 | backtick 1 | backtick 2 |
| b08 v10 rich | 6/8 | 5/8 | dquote 2·backtick 3·squote 1 | backtick 3·squote 1·dquote 1 |
| b09 v10 rich | 4/8 | 3/8 | key_quote 4 | key_quote 3 |
| b10 v9 rich | 1/8 | 1/8 | dquote 1 | dquote 1 |
| n01 v9 rich | 0/8 | 0/8 | – | – |
| n02 v16 fastapi | 0/8 | 0/8 | – | – |
| n03 v9 fastapi | 4/8 | 2/8 | backtick 4 | backtick 2 |
| n04 v10 rich | 0/7 | 0/8 | – | – |
| n05 v9 rich | 0/8 | 0/8 | – | – |

**원문 예시**(대회 코드는 `<code>`로 가림)
- A, b03: `<|tool_call>call:run_skill_script{args:[<|"|><code><|"|>,<|"|><code><|"|>,<|"|><code><|"|>],file_path:<|"|><code>`,skill_name:<|"|><code>` — `file_path` 값을 `<|"|>` 대신 백틱(+쉼표 병합 토큰)으로 닫아 `skill_name`까지 값에 흡수.
- A, b08: `<|tool_call>call:edit_file{filepath:<|"|><code><|"|>,new_string:<|"|><code>",old_string:<|"|><code>` — `new_string`을 큰따옴표로 닫아 `old_string` 키가 값에 흡수.
**6. 변경 파일**: `analysis/argtrace/recompute_gpu.py`(신규), 이 절. 데이터·커널 출력은 gitignore, 하네스·커널 불변.

## v18 조건 재생 준비: v18_cmdedit 번들 + 같은 15지점 재생 커널 (t_4f86bc00, 2026-10-30, CPU·로컬만·GPU 0·Kaggle push 없음·git push 없음)

**이 카드는 준비만이다 — v18 조건의 모델 원문은 아직 한 줄도 보지 못했다.** 로컬 e4b 결과는 §1-2 "비교 불가"로 판정에 쓰지 않는다.

**1. 번들 `submissions/v18_cmdedit/`** (기준 v10_temp10, 설계 design_gemma4_editpath_compare.md §2 문구 그대로)
- 바뀐 것 한 종류(소스 편집 경로): `agent.yaml`에서 `- edit_file`·`- write_file` 2줄 삭제, `prompts/system.md` 15행 1줄 → heredoc 편집 블록 9줄. `configs/sampling.yaml`·`eval_config.yaml`은 v10과 cmp 동일(`diff -r`로 위 2파일만 다름).
- zip `submissions/v18_cmdedit.zip` 3,317 B, sha256 `f8edb6fd305bba7fa7ae78731caba753d1500b7a14632cf75d5e680e49659360`, md5 `deb5a52ec54079d61a45a33e54058f19`(**round 1 재작업으로 교체** — 이전 b757c0e7…/c6a28616…는 폐기. presubmit [2]에서 빌드1·빌드2·커밋된 zip 동일 확인, zip은 gitignore). `check_bundle_h0211` RESULT PASS(declared tools 7개, enable_thinking·budget 4096 확인).
- `src/presubmit_check.py v18_cmdedit`: 1·2·3·**4(오염 109과제, 과제 특이 토큰 0)**·5·8 PASS, 6(제출 노트북 없음)·7(오늘 제출 소진: v15가 PENDING)만 FAIL. 6은 허용된 FAIL, 7은 제출 시점의 문제라 이 카드와 무관.

**2. 도구 스키마 덤프** (`dump_tools.py v18_cmdedit` → `data/replay/{tools,system,request}_v18_cmdedit.*`, gitignore)
- tools 7개: run_command, read_file, get_status, submit_patch, get_code_neighbors, search_similar_code, get_code_subgraph. `"name": "edit_file"|"write_file"` 0건. system 5,324자(v10 4,731자 대비 +593자 = 15행 블록; round 1에서 펜스 블록·들여쓰기 없음으로 교체), `<<'PY'` 블록 1건, `edit_file`·`write_file` 문자열은 15행의 "not available" 안내에만 있다. 요청 본문 나머지 키는 v10과 같다(temperature 1.0, top_p 0.95, thinking_token_budget 4096).

**3. 재생 조건** (커널 `replay_v18`; sites.jsonl 그대로 — 깨짐 10 + 정상 5, sha256 `32682b8f…`)
- **A2**: t_7cd16dfa 조건 A와 같은 system(지점 번들 원본)·tools·대화. 시드 기준값만 20261029→**20261030**으로 바꿨다(시드까지 같으면 재생 간 변동이 아니라 서버 비결정성만 재므로 독립 추출로 둠. 샘플링 설정은 동일: n=8, max_tokens 4096, temperature 1.0, top_p 0.95, logprobs 5, `/tokenize`→`/v1/completions`).
- **C**: system = v18 덤프 전체, tools = v18 스키마. 대화 기록 그대로 → **한계: 과거 edit_file·write_file 호출과 그 결과가 대화에 남아 있어 모델이 없는 도구를 따라 부를 수 있다**(그것이 지표 (c)). v16/v17 지점도 스킬 안내 없이 v18 system 전체를 쓴다. C의 서버 프롬프트 토큰은 로컬 렌더 기준이 없어 vs_local은 None, vs_trace만 기록.
- b05(압축 지점, 복원 불가)는 이전과 같이 포함하되 유효 14곳 민감도 판정을 함께 낸다.

**4. C 전용 지표** — `analysis/argtrace/replay_v18_lib.py::sample_metrics`(새 모듈. `replay_lib.py`는 기존 재생 커널 sha 712187e2에 통째로 내장되므로 바이트를 건드릴 수 없어 같은 폴더의 새 모듈로 뒀다). 샘플 단위.
- (a) has_call·tools, (b) classify_sample 그대로(broken·shape·closer), (c) missing_tool_call: edit_file·write_file 호출, (d) edit_attempt: run_command의 command에 python 본문(heredoc 또는 `python -c`)의 `open(...,'w'|'a'|'x')`·`write_text`·`write_bytes` / `sed -i` / 셸 `>`·`>>` 리다이렉트 / `tee` — `2>&1`·`>/dev/null`·`/tmp` 대상은 편집으로 보지 않음(정의 보강), (e) syntax_valid: 편집 시도의 python 본문을 `compile()` — 종결 줄은 구분자와 정확히 같은 줄이어야 하며 프롬프트의 들여쓴 예시를 그대로 베끼면 IndentationError로 무효가 된다(실제 셸에서도 깨지는 경우). python 본문이 없는 편집(`sed -i`·`cat > f <<EOF`)은 검증 불가라 None(분모 제외, `n_nonpython_edit`로 따로 센다), (f) count_assert: 본문이 `.replace(`를 쓰면 `assert <x>.count(<y>) == 1` 존재 여부(참고 지표, 판정 외).
- 집계는 호출 있는 샘플(n_call) 기준 비율. 전체 15곳(`C_all`)에서 계산.

**5. 사전 등록 판정**(`replay_v18_lib.judge`, `replay_summary.json`에 계산; 수치는 카드 본문 그대로, 변경 없음)
- R0': A2 깨진 10곳 깨짐 비율 ≥ 0.15, 미만이면 "재현 실패 → 판정 불가".
- PASS = ① C 깨진 10곳 깨짐 ≤ 0.5×A2 깨진 10곳 ② C 정상 5곳 ≤ A2 정상 + 0.10 ③ C 없는 도구 호출 비율 ≤ 0.10 ④ C 편집 시도 중 문법 유효 ≥ 0.80(편집 시도 < 10건이면 "표본 부족"으로 쓰고 판정에서 뺀다). 하나라도 미달 → FAIL(v18 접고 v10/v14 반복).
- 참고(판정 외): A2 vs t_7cd16dfa A(18/78=0.231, 4/39=0.103) 차이를 `between_replay_variation`에 낸다. 유효 14곳 민감도 판정도 같은 요약에 `sensitivity_valid_sites_only`로 낸다.

**6. 분류 검증**
- 기존 `test_classify.py`: 재구성 **162/162** 깨짐, 대조 **0/147**, 단위 **19/19**(OK 19줄), RESULT PASS — `replay_lib.py` 불변이므로 그대로.
- 신규 `analysis/argtrace/test_v18_metrics.py`: **44/44** PASS(round 1 재작업 +6). (c)~(f) 단위: 정상 heredoc(편집·문법 유효·assert 있음), 문법 오류 heredoc(괄호 미닫힘), 들여쓴 예시 그대로 베낀 heredoc(IndentationError), `sed -i`(2형태), 리다이렉트(`>`·`>>`·`cat > f <<EOF`), `python -c`, `write_text`, edit_file·write_file 호출(파서 경로 포함), assert 누락 replace, 새 파일 쓰기(replace 없음 → assert N/A), 읽기 전용 명령·pytest·`> /dev/null`은 편집 아님, 호출 없음, 깨진 run_command. 판정 로직: PASS / ①~④ 각각 미달 FAIL / 표본 부족 제외 / R0' 미달 판정 불가 / 경계 0.15 합성 레코드.

**7. 커널** (`src/make_replay_kernel.py --variant v18` + `src/replay/replay_v18_template.py` → `kernels/replay_v18/{replay_v18.py, kernel-metadata.json}`, **gitignore·private**, id `weense/gemma4-replay-v18`)
- 생성기를 인수화(`--variant argtrace|v18`, 기본 argtrace). **기존 커널 재생성 sha256 `712187e2…a88968` 유지**(두 번 재생성해 `kernels/replay_argtrace/replay_argtrace.py`와 동일). 새 커널 py sha256 `670f8bce18bb97bfc9e1ec3d2e7441e6d12d6c1eddd6f521072aeacd768b6d9a`(round 1 재작업 후; 이전 a800bc9a…는 폐기. 두 번 재생성 동일).
- 서빙·가드는 기존과 같다(wheelhouse, VllmServer TP4, startup 30분, max_model_len 32768, 시작 후 **75분 상한**, 30작업 = 15지점 × 2조건, 깨진 지점 먼저). 내장 추가: tools_v18_cmdedit.json, system_v18_cmdedit.txt, replay_v18_lib.py. 시작 시 `REQUIRED_C`에 edit_file·write_file이 있으면 assert로 중단.
- **DRYRUN**(`REPLAY_MODE=dryrun`, 가짜 원문): exit 0, 30작업 전부 ok, 240레코드, skipped 0, 요약·판정 경로 동작(값은 의미 없음 — 가짜 원문으로 판정 FAIL이 정상 출력됨).
- **로컬 e4b 완주**(`REPLAY_MODE=ollama`, `/api/generate raw:true`, 지점 b06·b03 × 조건 2(A2·C) × n=2, max_tokens 1024, **§1-2 비교 불가**): 4작업 전부 ok, 약 60초, exit 0, `replay_summary.json` 생성(R0'=0.0 → "재현 실패, 판정 불가"로 정상 출력). 8샘플 중 C의 `b03` 샘플 하나가 실제 `run_command` heredoc 편집(py_write, 문법 유효, assert 있음)을 냈고 edit_file 호출은 0건 — 지표 (a)~(f) 경로가 실제 원문에서 동작함을 확인했을 뿐 수치는 판정에 쓰지 않는다. 출력은 `data/replay/local_ollama_v18/`(gitignore).

**8. 예상 시간·쿼터** (GPU 카드용; 이 카드는 GPU 0)
- 직전 재생(같은 30작업·같은 서빙)이 실행 약 16분, L4×4 쿼터 2배 차감 약 0.53시간이었다. C는 system이 짧고 도구 2개가 적어 프리필이 약간 작지만 heredoc 본문 때문에 출력이 길어질 수 있어 **예상 16~25분 / 쿼터 약 0.55~0.85시간 / 상한 75분 = 쿼터 2.5시간**. 남은 주간 쿼터는 직전 기록 기준 약 18.2시간(추정, 실행 시점에 확인). AGENTS §2 GPU 필수 3항목: ① CPU·LB로 안 되는 이유 — C 조건의 모델 원문(도구 호출 문법, 없는 도구 호출 비율, heredoc 문법)은 서버에서만 나온다. ② 결과별 결정 — R0' 미달이면 판정 불가로 종료, PASS면 전체 비교 실행(약 4.5h) 진행, FAIL이면 v18 방향을 접고 v10/v14 반복 제출 유지. ③ 쿼터 — 위. 10/22 이후이므로 RSNA 제한은 해당 없음. Kaggle push는 사용자 승인 후.

**9. 변경 파일**: `submissions/v18_cmdedit/`(4파일)·`submissions/v18_cmdedit.CHANGES.md`, `analysis/argtrace/{replay_v18_lib,test_v18_metrics}.py`, `src/replay/replay_v18_template.py`, `src/make_replay_kernel.py`(인수화), `.gitignore`(+`kernels/replay_v18/`), 이 절. 데이터·커널·zip은 gitignore. 하네스·기존 번들·기존 `replay_lib.py`·기존 템플릿 불변.

**10. round 1 재작업 (t_4f86bc00, reviewer-bot 반려 🔴1·🔴2·🟡3)**
- 🔴1 (스펙 정정): system.md 15행 블록을 들여쓰기 없는 펜스 블록으로 교체(문구는 reviewer 코멘트 그대로). 블록의 코드를 경로·old·new만 바꿔 `bash -c`로 실행 → `edited <path>` 출력, 파일 `x = 1` → `x = 2` 변경 확인. 번들 재빌드: zip 3,317 B sha256 `f8edb6fd305bba7fa7ae78731caba753d1500b7a14632cf75d5e680e49659360` md5 `deb5a52ec54079d61a45a33e54058f19`(presubmit [2] 빌드 2회·커밋 zip 동일), `check_bundle_h0211` PASS, presubmit 1~5·8 PASS(4번 오염 109과제 특이 토큰 0), 6·7만 FAIL. 재덤프: 도구 7개, edit_file·write_file 0건, system 5,324자, `<<'PY'` 1건, 단독 `PY` 종료 줄 1건(들여쓴 `  PY` 없음).
- 🔴2 (판정 규칙): 표본 부족 기준을 `n_syntax_checked`(python 본문이 있는 편집 시도) < 10으로 바꿨다. parts 문자열에 python 본문 편집 시도·편집 시도 전체·비 python 건수를 함께 쓴다. 수치(0.80, 10건)는 불변. 단위 테스트: 비 python 24건·python 0건·나머지 3항목 충족 → "표본 부족", PASS.
- 🟡3: `blank_quotes()`로 셸 부분의 '…'·"…" 안쪽을 비운 뒤 sed -i·리다이렉트·tee를 검사한다. `python3 -c 'print(1 > 0)'`·`grep -n "a > b"`·따옴표 안 `sed -i`/`tee`는 편집 아님, `echo 'x' > a.py`는 편집. 단위 테스트 추가: 들여쓴 종료 줄 `  PY`(syntax_valid False), 위 4건.
- 검증: test_v18_metrics **44/44**(38 + 6), test_classify 162/162·대조 0/147·단위 19/19(OK 19줄) 불변, `kernels/replay_argtrace` sha256 `712187e2…a88968` 불변. 새 커널 `replay_v18.py` sha256 `670f8bce18bb97bfc9e1ec3d2e7441e6d12d6c1eddd6f521072aeacd768b6d9a`(2회 생성 동일). DRYRUN exit 0(30작업 ok, 240레코드). 로컬 e4b 재실행(b06·b03 × 2조건 × n=2, `REPLAY_TOK_DIR=data/lora_p1/tok/serve_w4a16_ct`, 51초, exit 0, 비교 불가): C 4샘플 모두 read_file 호출, 편집·깨짐·없는 도구 호출 0건 — 경로 완주만 확인. 출력 `data/replay/local_ollama_v18_r2/`(gitignore).
- 🟢(`echo x 1> a.py`, `perl -pi`, `assert 1 == s.count(old)`)은 반려 사유가 아니라 이번에 고치지 않았다(범위 확대 금지).

## v18 조건 재생 push 결과 (t_35a9712c, 2026-10-30, GPU L4×4 1회·대회 제출 없음·git push 없음)

**1. push 이력**: 사전 확인 통과(기존 GPU 커널 3개 모두 COMPLETE·실행 중 없음, 커널 sha256 `670f8bce…6d9a`, kernel-metadata가 argtrace 커널과 id/title/code_file 외 동일, private, 15지점×2조건=30작업, n=8, 상한 75분, wheelhouse·VllmServer TP4·max_model_len 32768 동일). `kaggle kernels push` 2번 시도 중 1번째(16:21:23Z)는 "Maximum batch GPU session count of 2 reached"로 거부(버전 미생성, 1회로 세지 않음), 10분 뒤 2번째(16:31:31Z)에서 **Kernel version 1 생성 = push 1회**. 재push 없음. 다른 프로젝트 세션은 건드리지 않았다.
**2. 실행**: `weense/gemma4-replay-v18` v1 COMPLETE, 30작업 전부 ok(실패 0, 건너뜀 0), 레코드 240. vLLM 기동 348초, 생성 단계 919초, 스크립트 총 925초 → **실행 약 15.5분, L4×4 쿼터 2배 차감 약 0.52시간**(예상 0.55~0.85h 아래, 상한 2.5h의 21%). 남은 주간 쿼터 약 18.2h → 약 17.7h(추정). 출력 `data/replay_v18_gpu/`(gitignore). finish=length 5건(A2 1·C 4, 4096토큰).
**3. 독립 재계산**: `analysis/argtrace/recompute_v18_gpu.py`가 replay_raw.jsonl 240샘플에 `replay_v18_lib.sample_metrics`를 다시 적용(커널 판정 필드는 읽지 않음). 커널 `replay_summary.json`과 6셀×18필드 불일치 0건, 판정·parts 일치. 출력 `data/replay_v18_gpu/recompute_out.txt`.
**4. 판정: FAIL** (사전 등록 규칙 그대로, 변경 없음 → v18 방향을 접고 v10/v14 반복 제출 유지)
| 항목 | 값 | 기준 | 결과 |
|---|---|---|---|
| R0' (A2 깨진 10곳) | 22/80 = 0.275 | ≥ 0.15 | 충족(판정 가능) |
| ① C 깨진 10곳 | 7/76 = 0.092 | ≤ 0.5×0.275 = 0.138 | 충족 |
| ② C 정상 5곳 | 2/39 = 0.051 | ≤ A2 정상 0.051 + 0.10 = 0.151 | 충족 |
| ③ C 없는 도구 호출 | 21/115 = 0.183 | ≤ 0.10 | **미달** |
| ④ C 편집 시도 문법 유효 | 7/7 = 1.000 | ≥ 0.80, 분모 ≥ 10 | **표본 부족**(7건 < 10) → 판정에서 제외 |
유효 14곳(b05 제외) 민감도도 같은 판정(R0' 0.306, ③만 미달).

**지점 그룹 × 조건 깨짐 비율**(호출 있는 샘플 중 깨진 샘플)
| | A2 | C |
|---|---|---|
| 깨진 10곳 | 22/80 = 0.275 (key_quote 10·backtick 7·dquote 4·squote 1) | 7/76 = 0.092 (key_quote 7만) |
| 정상 5곳 | 2/39 = 0.051 (backtick 2) | 2/39 = 0.051 (backtick 2) |

**C 지표**(호출 있는 샘플 115/120): 도구 분포 run_command 50·read_file 44·**edit_file 21**·write_file 0·run_skill_script 0. 없는 도구 호출 21/115 = 0.183 — **전부 v9_budgetfit 번들의 정상 지점 3곳**(n01 8/8, n03 5/8, n05 8/8). v10(0/23)·v16(0/32)·v17(0/16)에서는 0건. 이 3곳은 대화 기록에 과거 edit_file 호출·결과가 남아 있어 모델이 그대로 따라 부른 것으로 보이며(카드가 사전에 적은 한계, 보수적 방향), 실제 v18 실행에서 같은 비율이 나온다는 뜻인지는 이 재생으로 구분할 수 없다. 단 규칙은 바꾸지 않았고 판정은 FAIL로 둔다. 편집 시도 7건(전부 run_command의 python heredoc `py_write`, sed·리다이렉트·비 python 0건), 문법 유효 7/7, 템플릿 assert(`count==1`) 지킴 7/7. 깨진 10곳 C에서는 edit_file 0건, 정상 5곳 C에서 21건.
**A2 대 이전 A(재생 간 변동, 판정 외)**: 깨진 10곳 22/80 = 0.275 vs 이전 18/78 = 0.231(+0.044), 정상 5곳 2/39 = 0.051 vs 4/39 = 0.103(−0.051). 시드만 다른 같은 조건에서 깨진 쪽 ±0.04, 정상 쪽 ±0.05 움직임 — 표본 지점당 8에서의 잡음 크기.
**원문 예시**(대회 코드는 `<code>`): C, b07 샘플 1 — thought 뒤 `<|tool_call>call:run_command{command:<|"|>python3 - <<'PY' … <code> … PY<|"|>}<tool_call|>`(문법 유효·assert 있음). C, n01 샘플 0 — 없는 도구 호출 `<|tool_call>call:edit_file{filepath:<|"|><code><|"|>,new_string:<|"|><code><|"|>,old_string:<|"|><code><|"|>}<tool_call|>`.
**해석·한계**: 깨짐 감소(①②)는 충족했고 문법·assert도 7건에서는 문제가 없었으나, ③이 사전 등록 기준(0.10)을 넘어 FAIL. ③은 대화 기록 오염이 의심되는 v9 3지점에 집중돼 있고 편집 시도 표본(7)이 작아 ④는 판정하지 못했다. 이 해석으로 판정을 바꾸지 않는다. 후속(예: 오염 제거 재생, 편집 시도 표본 확대)은 사용자 판단 사항이며 이 카드 범위 밖.
**변경 파일**: `analysis/argtrace/recompute_v18_gpu.py`(신규), 이 절. 데이터·커널 출력은 gitignore. 하네스·번들·판정 규칙·기존 라이브러리 불변.

## 편집 경로 비교 실행 준비: v10 / v14 / v18 × V4 과제 8개 커널 (t_c2e16052, 2026-10-30, CPU·로컬만·GPU 0·대회 제출 없음·git push 없음)

**사용자 결정(override), 2026-10-30: "B로 해봐".** v18 재생(t_35a9712c) FAIL(③ 없는 도구 호출 21/115 = 0.183 > 0.10)은 재생 방식(과거 기록 모방)의 한계일 가능성이 높으므로, 처음부터 v18로 도는 실제 과제 비교로 다시 확인한다. 사전 등록 설계는 카드 본문(번들 v10 b217467b / v14 ffde3aee / v18 f8edb6fd, 과제 8개, 판정 1~6)이며 수치는 바꾸지 않았다.

**1. 비교 커널** `src/make_compare_kernel.py` → `kernels/compare_editpath/{compare_editpath.py, kernel-metadata.json}` (py sha256 `2ba926c0…816c`, 98,582 B, 2회 생성 바이트 동일). 템플릿 `src/compare/compare_template.py`는 `src/smoke/smoke_template.py`를 `src/compare/derive_template.py`(치환마다 정확히 1회 일치 assert)로 파생한 것이라 **smoke_template·smoke_summary는 한 글자도 안 바꿨다**(스모크 커널 재생성 불변). 서빙·평가 경로(vLLM TP=4, EvalConfig+Evaluator subprocess)는 스모크와 같다. 줄 번호(compare_editpath.py): 번들 3개 이름·sha256 상수 31행, 과제 8개 33행(`rich_3063, 3934, 3454, 3882, 4077` + 대조 `3905, 3006, 3718`), 회전 순서 `rotated(k)` 77행(`[v10,v14,v18]`을 k%3 왼쪽 회전; k=0 v10,v14,v18 / k=1 v14,v18,v10 / k=2 v18,v10,v14 …), 상한 `TOTAL_LIMIT = 150*60` 43행(vLLM 기동 포함), 새 과제 시작 가드 `NEXT_TASK_MIN_S = 27*60` 44행·검사 494행, 실행 1건 상한 `TASK_WALL_CAP` 15분 49행, startup `make_vllm_cfg(30 * 60)` 313행, 번들별 sha 대조 `B_bundle_sha` 154~175행(하나라도 다르면 S0·wheel·서버 전에 `ABORT B`). 번들별 출력 폴더 `OUT/<bundle>/`, 공통 `records.jsonl`(번들·pair_index=과제 k·rot_pos 포함). 번들 간 선언 모델·eval_config 예산(8분·28회·timeout)이 다르면 서버 전에 `ABORT C`. 마지막에 번들별 `smoke_summary_<bundle>.json`과 `compare_summary.json`을 낸다. DRYRUN/LOCAL 전용 환경변수 `COMPARE_TOTAL_LIMIT_S`·`COMPARE_FAKE_ADVANCE_S`는 실제 실행(DRYRUN·LOCAL 아님)에서는 읽지 않는다.

**2. 스모크 커널 재생성 sha**: v17 `8778ebb5…91ea` = 커밋본과 동일(kernel-metadata도 동일). **v16은 커밋본과 다르다(재생성 b769e070…2d9, 커밋 b9cba129…428f)** — 차이는 37행 `EMBED_SUMMARY` 한 줄뿐이고, 원인은 커밋된 v16 커널이 smoke_summary.py 확장(ec384e3, t_0cde1731) 전에 만들어졌기 때문이다(작업 기록 652행에 이미 "확장 뒤 v16을 다시 만들면 sha가 달라진다"고 적혀 있다). `tests/compare/check_v16_regen.py`로 확인: 커밋 e113e5e 시점의 smoke_summary.py를 내장하면 v16 재생성이 `b9cba129…428f`로 **커밋본과 바이트 동일**. 즉 이 카드는 스모크 생성 경로를 건드리지 않았다. 커밋된 v16 커널 파일은 그대로 뒀다.

**3. `analysis/compare_summary.py`** (표준 라이브러리 + smoke_summary·malformed_args, 커널에도 내장): M1(깨진 인수 호출 = malformed_args 정의: 비식별자 키 또는 INVALID_ARGUMENTS/mandatory/missing required 거부), M1x(번들 도구 목록에 없는 이름 호출 = v18의 edit_file·write_file, 또는 관찰이 "Tool '…' not found"), M2(거부 직후 같은 도구·같은 인수 재호출), M3(budget_hit=tool 과제 수), M4(빈 패치), T(평균 agent_s), M5(`--m5 <번들>=<v4_grade.jsonl>`, 없으면 판정 3·4는 "보류"), 판정 1~6과 선택 규칙(M5 높은 쪽 → 같으면 M1 낮은 쪽 → 둘 다 미달이면 v10 유지, M1(v10)<4면 측정 불가). 과제 × 번들 표와 판정 표를 출력. **검증**: v16 GPU 스모크 출력 → M1 **17**(run_skill_script 9, edit_file 7, read_file 1), v17 → M1 **6**(run_skill_script 5, write_file 1) — 기존 malformed_args·작업 기록과 도구별까지 일치, M2는 v16에서 12(smoke_summary의 repeat_after_reject 8+4와 일치). 단위 시험 `tests/compare/test_compare_summary.py` 7개 통과(`/opt/anaconda3/bin/python -m pytest tests/compare`): 판정 조건 1~6 각각 경계(116>115, 11/100>0.10, 10/100 통과), 선택 규칙, 측정 불가, 보류, 17/6 재현, not-found 계수.

**4. DRYRUN**(`tests/compare/run_dryrun.sh`, `.venv_h0211` = swegemma 0.2.11/adk 0.2.13, 가짜 /kaggle/input·가짜 TaskResult): 정상 → **24작업 기록**(8과제×3번들), 회전 순서가 위 규칙과 일치(`analysis/compare_prep_local/dryrun_plain_order.txt`: k=1은 v14,v18,v10 / k=2는 v18,v10,v14), exit 0. **tamper**(v18 프롬프트 한 글자 변경) → `ABORT B` 에서 v18만 불일치로 보고하고 S0 이후 단계·records 없음. **시간 가드 시험**: (a) 가짜 실행 1건당 가상 시계를 600초 앞당기면(실제 상수 150분·27분 그대로) 과제 5개(15작업)만 시작하고 `time guard: remaining -2s < 1620s -> skip [rich_3905, rich_3006, rich_3718]`; (b) 상한을 300초로 줄이면 8과제 전부 건너뜀, records 0. 증거 `analysis/compare_prep_local/dryrun_*/dry.log`(작업 폴더·입력은 대회 데이터가 섞여 있어 커밋하지 않음).

**5. §2 ② 로컬**(ollama gemma4:e4b 별칭, LOCAL 모드로 실제 `Evaluator.evaluate_task`, rich_3006 × 번들 3개, **§1-2 비교 불가·점수 판정에 쓰지 않음**): 3작업 115초, 하네스 오류 0, 3번들 모두 submit_patch 도달.

| 번들 | 편집 | 패치 크기 | 도구 | M1/M1x |
|---|---|---|---|---|
| v10 | edit_file | 558 B | 5 | 0/0 |
| v14 | edit_file | 570 B | 5 | 0/0 |
| v18 | run_command heredoc(`python3 - <<'PY'` → 출력 `edited rich/repr.py`) | 558 B | 5 | 0/0 |

- **v18 heredoc 편집은 실제로 작업 트리를 바꾼다**(패치 크기 558 B > 0, 파일 1개). 이 e4b는 edit_file을 부르지 않았다(도구 목록에 없고 프롬프트가 안내).
- **edit_file 거부 확인**은 e4b가 우연히 부르기를 기다리지 않고 **스크립트된 가짜 모델 서버**(`tests/compare/fake_model_server.py`: edit_file → 같은 인수 edit_file → read_file → submit_patch)로 같은 LOCAL 경로를 돌렸다. v18에서 edit_file 호출은 **프로세스가 죽지 않고 소프트 오류**로 돌아온다: 관찰 `{'status': 'error', 'error_type': 'ValueError', 'error': "Tool 'edit_file' not found.\nAvailable tools: …"}`, 하네스 오류 0, 과제 정상 종료. compare_summary: v18 M1x=2, M2=1(같은 인수 재호출), M1에는 안 센다. 같은 시나리오에서 v10/v14는 가짜 인수 이름이 틀려 "mandatory input parameters" 거부(M1 3). 이 시험의 수치는 장치 확인용일 뿐 모델 행동이 아니다.
- 의미: v18에서 없는 도구를 부르는 것은 과제를 죽이지 않고 도구 호출 예산 1회만 쓴다(M1x 판정 6의 비용 모델과 일치).

**6. v18 제출 노트북**: `make_submit_kernel.py`에 v18 헤더 문구 분기만 추가(v10·v14·v17 재생성 결과 git 변화 없음), `kernels/submit_v18_cmdedit/`(py sha256 `ca83ea36…0257bce`). `weense/gemma4-agent-submit-v18-cmdedit` 2026-10-30 01:06Z push **1회**, version 1, GPU off·인터넷 off, status **COMPLETE**, `kernels output` submission.zip 3,317 B sha256 `f8edb6fd…59360` = 로컬 zip과 동일(로그 "sha256 OK"). `presubmit_check v18_cmdedit`(`analysis/compare_prep_local/presubmit_v18.txt`): 1~6·8 PASS(번들 검사, zip 결정성, 금지 파일 0, 오염 0, 변경 2파일 agent.yaml·system.md, 노트북 COMPLETE·sha 일치), **7 FAIL**(이전 제출 57770807 v15_time10 PENDING = 채점 중이라 정상), 대회 제출 없음.

**7. 예상 GPU 시간·쿼터**(GPU 카드용, 이 카드는 GPU 0). 근거: v10 abv2 평균 agent 266.8초, v17 스모크 과제 벽시계 ≈ agent + 66초, 편집 거부 많은 과제는 8분 상한에 자주 닿음, 재생 때 vLLM 기동 348초.
- 실행 1건 = 5.5분(평균) ~ 9분(상한 근처), 과제 1개(번들 3개) 16.5 ~ 27분, 24건 총 132 ~ 216분 + vLLM 기동 약 6분(최악 30분).
- 150분 상한이 있으므로 예상 **실행 138 ~ 150분 → L4×4 쿼터 2배 차감 약 4.6 ~ 5.0시간**(상한 150분 = 5.0시간). 남은 주간 쿼터 약 18.7시간(추정, 10/29 기록 기준) → 실행 후 약 13.7 ~ 14.1시간.
- **위험(과제 순서)**: 카드 순서대로 대조 3개(rich_3905, 3006, 3718)를 맨 뒤에 두었다. 과제당 평균이 20분을 넘으면 27분 가드로 마지막 2~3개가 건너뛰어 판정 3(대조 해결 수)을 못 낸다(예: 20분/과제 → 6과제만 시작, 대조는 rich_3905 하나). 대조를 앞쪽에 섞으면 이 위험이 줄지만 사전 등록된 순서 정의가 아니라서 바꾸지 않았다 — reviewer 결정 사항. 바꾼다면 `src/make_compare_kernel.py`의 `tasks = CORE_TASKS + controls` 한 줄과 CS 표만 영향.
- 짝 보전: 가드는 새 과제 시작만 막는다. 시작한 과제의 3번째 번들이 15분 상한이나 남은 시간-1분에 걸리면 `cut_by_time_guard`로 기록되고(빈 패치) 그 과제는 compare_summary에서 그대로 집계되므로 GPU 결과 해석 때 status를 같이 본다.

**8. 변경 파일**: `src/make_compare_kernel.py`, `src/compare/{derive_template.py, compare_template.py}`, `kernels/compare_editpath/`(2), `analysis/compare_summary.py`, `tests/compare/{run_dryrun.sh, run_local.sh, fake_model_server.py, show_order.py, check_v16_regen.py, test_compare_summary.py}`, `src/make_submit_kernel.py`(v18 분기), `kernels/submit_v18_cmdedit/`(2), `analysis/compare_prep_local/`(증거), 이 절. 번들·하네스·판정 수치·smoke_template·smoke_summary 불변.

## 편집 경로 비교 실행 push 결과: v10 / v14 / v18 × V4 과제 8개 (t_cef7039b, 2026-10-30, GPU L4×4 1회·대회 제출 없음·git push 없음)

**0. push 전 설계자 정정(reviewer 결정, 데이터 보기 전에 고정)**: (a) 과제 순서 `['rich_3063','rich_3905','rich_3934','rich_3006','rich_3454','rich_3718','rich_3882','rich_4077']`(대조 3개가 2·4·6번째, 번들 회전 k%3 불변) (b) TOTAL_LIMIT 150→**170분**(27분 가드 불변) (c) 판정은 완주 과제(번들 3개 모두 done)로 계산, 완주 <6 또는 완주 대조 <2면 판정 3 측정 불가 (c') 판정 1의 하네스 오류는 records.jsonl 모든 실행으로 센다(exception·cut_by_task_wall_cap = 오류, cut_by_time_guard·skipped_time_guard = 오류 아님·미완주). 판정 수치(1~6)는 바꾸지 않았다.
- 코드: `src/make_compare_kernel.py`(+3줄 TASK_ORDER), `src/compare/compare_template.py`(150→170 4곳: 주석 3·상수 1), `analysis/compare_summary.py`((c)(c')와 판정 밖 참고 지표 `edit_ref_metrics`), `tests/compare/test_compare_summary.py`(합성 폴더 시험 (a)(b)(c)+완주 기준+참고 지표, 12 passed), 커널 재생성. 커밋 `017536b`.
- 커널 sha256: 2ba926c0…816c → **22387730a5ea02e30604ca3378a7f5ab355f5f4b401c87e8d1abaa74fa39b29e**. 커널 파일 diff는 TASK_IDS·TOTAL_LIMIT(+주석 3줄)·내장 compare_summary뿐. kernel-metadata 불변.
- DRYRUN: 24작업 exit 0, 회전 순서 k%3 맞음, 상한 단축(가상 시계 600초/건) 시험에서도 가드로 3과제 건너뛰고 exit 0.

**1. push 전 확인**: 모든 gemma4 커널 COMPLETE(실행 중인 GPU 커널 없음), 커널 `is_private: true`, enable_internet false, 번들 zip sha256 3개가 상수와 일치(v10 `b217467b…`, v14 `ffde3aeeef…`, v18 `f8edb6fd…`), 과제 8개 위 순서, TOTAL_LIMIT 170×60, NEXT_TASK_MIN_S 27×60.

**2. push 이력**: `kaggle kernels push -p kernels/compare_editpath` **1회**(2026-10-30T01:23:19Z, "Kernel version 1 successfully pushed", 세션 한도 거부 0회). 재push 없음. COMPLETE 확인 03:47Z 이전. 커널 `total_elapsed_s` **8478.0초(141.3분)**, final=completed, summary_error 없음, 24실행 전부 status=done(cut_by_time_guard·exception·wall_cap 0, 시간 가드로 건너뛴 과제 0). 첫 실행 시작 555.9초(vLLM 기동 약 9분). 쿼터: 141.3분 × 2배 = **약 4.7시간**(상한 5.7시간 대비 여유 있음). 출력 `data/compare_editpath_gpu/`(git 제외), 요약본 `results/compare_editpath/`(git 제외).

**3. 측정 조건**: 모델 `gemma-4-31b-it-qat-w4a16-ct`, vLLM(TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parser, enable_thinking), L4×4, 번들 3개 순차(회전), 실행 회차 **1**, 번들 예산 = 각 번들 자체 eval_config(8분/28도구 호출). 검증 세트 = V4 중 8과제(rich 5 + 대조 3, n=8). 해결 수(M5)는 Kaggle `resolved`가 아니라 V4 채점기(`src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`, 로컬 Docker)로 채점했다 — 커널 resolved와 3개 번들 모두 일치(6/5/5). 빈 패치 과제는 패치 파일이 없어 채점 대상에서 빠지고 미해결로 센다.

**4. 과제 × 번들** (도구 = trace 호출 수; 하네스 도구 카운터와 달라 병렬 호출이 있는 과제는 trace 쪽이 큼. 시간 = agent_s)
| 과제 | 번들 | 도구 | M1 | M1x | M2 | budget_hit | 빈 패치 | 해결(V4) | 시간(s) |
|---|---|---|---|---|---|---|---|---|---|
| rich_3063 | v10 | 25 | 18 | 0 | 11 | time | - | N | 480 |
| | v14 | 8 | 0 | 0 | 0 | time | - | N | 480 |
| | v18 | 15 | 0 | 0 | 0 | time | Y | N | 480 |
| rich_3905(대조) | v10 | 19 | 1 | 0 | 0 | none | - | Y | 265 |
| | v14 | 21 | 0 | 0 | 0 | none | - | Y | 164 |
| | v18 | 9 | 0 | 0 | 0 | none | - | Y | 155 |
| rich_3934 | v10 | 14 | 0 | 0 | 0 | time | - | N | 480 |
| | v14 | 17 | 0 | 0 | 0 | time | - | N | 480 |
| | v18 | 14 | 0 | 0 | 0 | time | Y | N | 480 |
| rich_3006(대조) | v10 | 10 | 0 | 0 | 0 | none | - | Y | 158 |
| | v14 | 12 | 0 | 0 | 0 | none | - | Y | 143 |
| | v18 | 16 | 0 | 0 | 0 | none | - | Y | 224 |
| rich_3454 | v10 | 26 | 3 | 0 | 2 | none | - | Y | 339 |
| | v14 | 17 | 4 | 0 | 3 | none | - | Y | 381 |
| | v18 | 16 | 0 | 0 | 0 | none | - | Y | 292 |
| rich_3718(대조) | v10 | 15 | 1 | 0 | 0 | none | - | Y | 294 |
| | v14 | 20 | 0 | 0 | 0 | time | Y | N | 480 |
| | v18 | 14 | 0 | 0 | 0 | none | - | Y | 282 |
| rich_3882 | v10 | 19 | 0 | 0 | 0 | none | - | Y | 190 |
| | v14 | 18 | 0 | 0 | 0 | none | - | Y | 231 |
| | v18 | 11 | 0 | 0 | 0 | none | - | Y | 179 |
| rich_4077 | v10 | 20 | 0 | 0 | 0 | none | - | Y | 381 |
| | v14 | 16 | 0 | 0 | 0 | none | - | Y | 350 |
| | v18 | 29 | 0 | 0 | 0 | tool | - | N | 434 |

**5. 번들 합계** (n=8, 완주 8/8, 하네스 오류 0)
| 번들 | 도구 합 | M1 | M1x | M2 | M3(tool) | M4(빈 패치) | M5(해결) | 대조 해결 | T(평균 agent_s) |
|---|---|---|---|---|---|---|---|---|---|
| v10_temp10 | 148 | 23 (write_file 19, edit_file 3, read_file 1) | 0 | 13 | 0 | 0 | **6** | 3/3 | 323.3 |
| v14_editfallback | 129 | 4 (edit_file 4) | 0 | 3 | 0 | 1 | **5** | 2/3 | 338.7 |
| v18_cmdedit | 124 | 0 | 0 | 0 | 1 | 2 | **5** | 3/3 | 315.9 |
- **독립 파서 재집계**(`analysis/compare_indep_count.py`, compare_summary·malformed_args를 import하지 않음): 도구 합 148/129/124, M1 23/4/0, M1x 0/0/0, M2 13/3/0 — 모두 일치.

**6. 판정 1~6** (사전 등록 수치 그대로, 수정 규칙 (c)(c') 적용)
- **v14_editfallback: PASS** — 1 하네스 오류 0/0 PASS, 2 M1(v10)=23 ≥ 4, M1(X)=4 ≤ 11.5 PASS, 3 대조 v10=3 X=2 (≥ 2) PASS, 4 M5 v10=6 X=5 (≥ 5) PASS, 5 T 338.7 ≤ 371.8 PASS.
- **v18_cmdedit: PASS** — 1 PASS, 2 M1(X)=0 ≤ 11.5 PASS, 3 대조 3/3 PASS, 4 M5 5 ≥ 5 PASS, 5 T 315.9 ≤ 371.8 PASS, 6 M1x/도구 = 0/124 = 0.0 ≤ 0.10 PASS.
- 선택 규칙: 둘 다 PASS → M5 높은 쪽(5 = 5 동률) → M1 낮은 쪽 = **v18_cmdedit를 v10과 번갈아 LB 반복 제출 후보로 올림**(규칙상 결과). 이 절은 기준 적용 결과일 뿐이고 제출은 하지 않았다.

**7. 해석 시 주의(판정 규칙은 그대로, 사후 민감도·한계)**
- n=8, 실행 1회다. 6/5/5의 차이는 과제 1개씩(v14는 rich_3718 시간 초과·빈 패치, v18은 rich_4077 도구 예산 소진)이다. 판정 4·3의 여유 -1이 정확히 이 차이만큼이라 PASS가 여유 없이 걸쳤다. "v18이 v10보다 낫다"의 근거가 아니다(AGENTS §0·§1-4).
- **M1(v10)=23 중 18이 rich_3063 한 과제**(write_file 거부 반복, M2 11). 이 과제를 빼면 M1 v10=5, v14=4, v18=0이고 v14는 한도 2.5를 넘어 판정 2에서 FAIL, v18은 PASS다. 즉 v14의 "인수 깨짐 감소"는 한 과제 효과가 컸고 v18만 어느 쪽으로 보나 0이다. 규칙을 바꾸지는 않았다.
- rich_3063·rich_3934는 세 번들 모두 8분 시간 예산에서 끊겨 해결 못 함(편집 경로와 무관한 어려운 과제로 보임). v18은 이 둘이 빈 패치로 끝났다(v10·v14는 패치 있음, 테스트 실패).
- v18 M1=0은 키 깨짐/INVALID_ARGUMENTS만 센 값이다. 명령 문자열 내부 오류는 아래 참고 지표로 따로 본다.
- 판정 밖 참고 지표(reviewer 지정): v18 run_command 편집 시도 **37**, 그중 관찰 오류 **2**(병렬 미분류 0). v10 run_command 편집 시도 2(오류 1), v14 6(오류 0). edit_file/write_file 호출 대비 거부: v10 22/46, v14 4/23, v18 0/0(도구 없음, M1x=0 — 모델이 없는 도구를 한 번도 부르지 않음). → v18 heredoc 쪽 깨짐은 37건 중 2건(5%)이라 판정 2가 v18에 크게 유리하게 기운 것은 아니다. v10의 거부 비율 48%(22/46), v14 17%(4/23).
- 재생 실험(t_35a9712c)의 "없는 도구 호출 0.183"은 실제 과제 실행에서 재현되지 않았다(0/124).

**8. AGENTS §4 실패 분류**(V4 미해결, 모두 `분류기 우선순위: 시간·예산 초과` 해당; 괄호는 보조 정보)
| 과제 | 번들 | 분류 | 비고 | 로그 |
|---|---|---|---|---|
| rich_3063 | v10 | 시간·예산 초과 | 패치 392자, V4 테스트 exit 1 (테스트 실패 겸함) | compare/v10_temp10/logs/rich_3063.log, v4_grade_v10_temp10.logs/rich_3063.log |
| rich_3063 | v14 | 시간·예산 초과 | 패치 424자, V4 exit 1 | compare/v14_editfallback/logs/rich_3063.log |
| rich_3063 | v18 | 시간·예산 초과 (빈 패치 겸함) | 패치 0 | compare/v18_cmdedit/logs/rich_3063.log |
| rich_3934 | v10 | 시간·예산 초과 | 패치 1670자, V4 exit 1 | compare/v10_temp10/logs/rich_3934.log |
| rich_3934 | v14 | 시간·예산 초과 | 패치 284자, V4 exit 1 | compare/v14_editfallback/logs/rich_3934.log |
| rich_3934 | v18 | 시간·예산 초과 (빈 패치 겸함) | 패치 0 | compare/v18_cmdedit/logs/rich_3934.log |
| rich_3718 | v14 | 시간·예산 초과 (빈 패치 겸함) | 패치 0, 20도구 | compare/v14_editfallback/logs/rich_3718.log |
| rich_4077 | v18 | 시간·예산 초과(도구 예산 28 소진) | 패치 330자, V4 exit 1 | compare/v18_cmdedit/logs/rich_4077.log |
- 분류별 개수: v10 = 시간·예산 초과 2 (그 외 0) / v14 = 3 / v18 = 3. 패치 적용 실패 0, 도구 루프·형식 오류 0(분류기 기준). 로그 경로 접두 `data/compare_editpath_gpu/`. 이 분류는 "원인"이 아니라 예산 소진 여부 우선 분류이므로, 패치가 있는 5건은 테스트 실패이기도 하다.

**9. 완료 처리**: 미완주 과제 없음(판정 2~6 제외 목록 비어 있음). 시간 가드로 잘린 번들 없음. 재push 없음, 대회 제출 없음, 하네스·번들 수정 없음. 다음 결정(LB 반복 제출 후보 v18 vs 증거 부족으로 v10 유지)은 사용자·reviewer 몫이다.
- 변경 파일: `analysis/compare_summary.py`, `analysis/compare_indep_count.py`(신규), `src/make_compare_kernel.py`, `src/compare/compare_template.py`, `kernels/compare_editpath/compare_editpath.py`, `tests/compare/test_compare_summary.py`, 이 절.

## v18 대기 후 1회 자동 제출 준비 (t_f119e1d5, 2026-10-30)

**사용자 결정(override)**: 2026-10-30 13:0x KST 사용자 지시 "아직 제출중인데 제출완료되면 v18 바로 제출해줘". 그동안의 "제출 cron 미사용" 원칙에 대한 **v18 1회 한정 사용자 결정(override)** 이다. 이 카드는 실제 제출·cron 등록을 하지 않았고, reviewer가 리뷰 후 cron을 등록하면 cron이 1회 제출한다.

- 운영 스크립트(저장소 밖) `~/.hermes/profiles/reviewer-bot/scripts/gemma_submit_cond.py`에 **대기 모드** 추가. 계획 JSON에 `wait_prior`가 있을 때만 작동하고, 없는 기존 계획(require_prior)은 원래 코드 경로·출력 그대로다(원본 백업 `scripts/gemma_submit_cond.py.bak_1030`, 테스트가 원본과 출력·종료코드 동일을 대조).
  - 가드 0: 가드 1 다음에 제출 목록만 조회. 선행(`description_prefix`)이 PENDING·RUNNING이면 **무출력 exit 0**, 잠금·커널 출력 다운로드 없음. COMPLETE/ERROR(statuses_ok)면 진행. 선행 0건·2건 이상·허용 밖 상태는 FAIL(멘션).
  - 계획 선택: 대기 계획은 `not_before ≤ now < not_after`(날짜 일치 안 봄). 기한이 지나면 "기한 경과, 제출 안 함"을 멘션과 함께 1회(`cache/gemma_submit_expired_<plan_id>`).
  - 가드 8: 가드 6(·7) 통과 뒤 제출 직전 `src/presubmit_check.py <bundle>` 실행, 마지막 줄이 `RESULT: PASS`가 아니면 `[N] FAIL` 줄을 담아 FAIL(잠금 없음).
  - 출력은 `quiet_hours.emit()` 경유(23~09시 KST 보류). dry-run은 직접 출력. 완료 메시지에 선행 제출의 최종 상태·점수 포함.
  - 환경 변수(테스트·점검용): `GEMMA_KAGGLE`, `GEMMA_PRESUBMIT`, `GEMMA_SKIP_WAIT=1`(**--dry-run일 때만** 가드 0 건너뜀).
  - kaggle CLI 2.2.4가 `submissions --csv` stdout 맨 앞에 "outdated version" 경고를 찍어 기존 `startswith("ref,")` 검사가 실패한다(기존 계획에서는 가드 3·4 FAIL의 원인). 대기 모드에서만 경고 줄을 건너뛰도록 처리했고 기존 경로는 건드리지 않았다. 대기 모드에서 목록 조회가 6회 연속 실패하면 멘션 1회.
- 계획 `cache/gemma_submit_plans_cond/v18_cmdedit_wait.json`: kernel weense/gemma4-agent-submit-v18-cmdedit v1, sha256 f8edb6fd305bba7fa7ae78731caba753d1500b7a14632cf75d5e680e49659360, not_before 2026-10-30T13:17:00Z, not_after 2026-11-02T00:00:00Z, wait_prior `v15_time10 = `(57770807). 테스트 통과 후 활성 폴더로 이동했다. v7b·v8 계획은 날짜가 지나 선택되지 않는다.
- 테스트: `python3 -B -m unittest tests/ops/test_submit_wait.py` → 28건 OK (가짜 kaggle·임시 HOME/PLANS_DIR, 실제 kaggle 호출 없음).
- 실제 dry-run(읽기 전용 kaggle 조회): v15 PENDING → 무출력 exit 0. `GEMMA_SKIP_WAIT=1 --dry-run` → 가드 1·0(건너뜀)·2·3(당일 0건)·4·5·6(sha f8edb6fd 일치)·7(N/A) PASS, 가드 8만 FAIL(presubmit 7번 "이전 제출 채점 중": v15 PENDING 때문, 예상된 결과).

## v20_complete6 준비: 번들 + v10 대 v20 × V4 과제 11개 비교 커널 + 판정 요약 (t_8f588c0f, 2026-11-01, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정(override), 2026-11-01: "읽어보고 추천대로 진행해보자". AGENTS §3.5 "한 종류만" 예외로 세 변경(완결 수정 프롬프트 / 조기 편집·빈 diff 금지 / 그래프 도구 3개 선언 제거)을 한 번들에 묶는다. 기반은 v10_temp10이다.** (대가: 후보가 지면 어느 변경 탓인지 알 수 없다.)

**번들 `submissions/v20_complete6`** (zip sha256 `5ac08a6ff12f982af0c39941fd067e2bfab8e810a6d8413cee8a2299fe4fed4d`, md5 c8057f70db1ec92deef93c616870ade6, 3,524 B, 2회 빌드 동일). 기준 v10_temp10 zip sha256 `b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08`.
- `diff -r` 기준 바뀐 파일은 `prompts/system.md`(reviewer 설계 사본과 바이트 동일, sha256 `4e4cc309b24e8a5ceb0d470e5993fcae8de94603f6d75e3bbad4746a0bfa16e6`, 4,683 B -> 5,971 B), `agent.yaml`(tools 에서 `get_code_neighbors`·`search_similar_code`·`get_code_subgraph` 3줄 삭제) 2개뿐. `configs/sampling.yaml`·`eval_config.yaml`은 `cmp` 동일(240s/28회/8분, T 1.0 / top_p 0.95).
- 변경 1 완결 수정 프롬프트(이슈의 이름·파라미터·예외와 메시지·병렬 경로를 모두 구현, REQUIREMENTS 메모, 읽기 150줄 제한). 근거: abv2 68실행 미해결 43 중 "맞는 파일·틀린 수정" 22.
- 변경 2 조기 편집·빈 diff 금지(8번째 호출까지 첫 소스 편집, 20번째 호출에 빈 diff면 추정 편집, 편집 뒤 `git grep -n "<function_or_class>" -- '*test*.py' | head -20` 1회, 3b `git diff --stat && git diff | head -150` 1회, §3 문단 축약(의미 같음)). 근거: 빈 패치 11(전부 상한 소진), 첫 소스 편집 8번째 이내 14/24 해결 대 13번째 이후 7/25(연관이지 인과 아님).
- 변경 3 그래프 도구 선언 제거. 근거: 그래프 도구 호출 0/1,607인데 안내 문단은 68/68. 하네스(`swegemma/harness/agent_runner.py` 462행)는 도구 선언이 있을 때만 "Code Intelligence Tools" 문단을 넣는다.
- 검증: check_bundle(0.2.7/0.2.12, `.venv`) PASS, check_bundle_h0211(0.2.11/0.2.13) PASS(도구 6개, enable_thinking 확인), 한글 0줄, V2/V4 과제 id 문자열 0건(109과제 대조, presubmit [4] PASS). presubmit 9항목: [1][2][3][4][5][8] PASS, [6] FAIL(제출 노트북 `kernels/submit_v20_complete6` 없음 — 이 카드 범위 밖), [7] FAIL(이전 제출 57846166 v14_editfallback PENDING).

**비교 설계(사전 등록, 수치 변경 금지)** — 커널 `kernels/compare_v20/compare_v20.py`(id `weense/gemma4-compare-v20`, private·인터넷 off·GPU 켬, docker_image·데이터셋·모델 소스는 compare_editpath와 같음), 생성기 `src/make_compare2_kernel.py`(템플릿 `src/compare/compare2_template.py`는 compare_template.py에서 파생, 기존 파일 수정 없음).
- 번들 2개 v10_temp10 / v20_complete6, zip sha256 은 노트북이 서버 기동 전에 대조(불일치 시 ABORT B).
- 과제 11개(고정 순서, 생성기가 assert): rich_3052, rich_3905(대조), rich_3535, rich_3675, rich_3006(대조), rich_4077, rich_4006, rich_3718(대조), rich_3942, fastapi_14986, fastapi_15661. 11개 모두 valset_v4 안. CORE 8 = 대조 3을 뺀 나머지. 번들 순서는 과제 k 짝수면 v10 먼저, 홀수면 v20 먼저.
- 시간: TOTAL_LIMIT 170분(10200s, vLLM 기동 포함), NEXT_TASK_MIN 18분(1080s, 남은 시간이 이보다 적으면 새 과제를 시작하지 않음), task_wall_cap 15분, save_reserve 60s(지난 비교와 같음). 예상 22실행 × 약 285초 + 기동 20~30분 ≈ 125~135분. 쿼터 약 4.2~4.5h(L4×4 2배 차감, 추정).
- 판정(analysis/compare2_summary.py, 해결 수는 V4 채점기 `--m5` 입력만 사용):
  - ① 하네스 오류: records의 모든 실행(v10·v20 각각)에서 status 가 exception 또는 cut_by_task_wall_cap 인 실행 = 0
  - ② CORE 해결 수: v20 ≥ v10 + 2
  - ③ 대조 해결 수: v20 ≥ v10 − 1
  - ④ 과제당 평균 에이전트 시간(완주 과제만): T(v20) ≤ 1.15 × T(v10)
  - 완주 규칙: ②③④는 두 번들 모두 done 인 과제만 쓴다. 완주 CORE < 7 이면 ② "측정 불가", 완주 대조 < 2 이면 ③ "측정 불가". 측정 불가가 하나라도 있으면 최종 판정 문구는 "LB에 올리지 않음".
  - 단서: CORE 8과제는 v20 프롬프트를 설계하면서 실패 원인을 본 과제라 ②는 낙관적이다(출력 첫 줄에 고정). 처음 보는 과제의 판정은 LB뿐이다.
  - 결과별 행동: ①~④ 모두 통과 → LB에서 v20 2회 대 v10 2회 / ④만 실패 → 3b를 뺀 v20b를 CPU로 만들어 LB 1회 / ② 또는 ③ 실패 → v20 폐기, v10 반복 / ① 실패 → 원인을 고치기 전까지 제출 안 함.
  - LB 채택 규칙: v20 2회 평균 − v10 2회 평균 ≥ +2과제 → 채택, ≤ 0 → 폐기, 그 사이 → 각 1회 더 내서 3 대 3. v20 이 ERROR(12h 초과)면 즉시 폐기.
  - 참고 지표(판정 밖, 출력만): 도구 호출 수, 도구·시간 상한 도달 수, 첫 소스 편집 호출 번호 분포(테스트·docs_src 제외 .py 에 대한 첫 edit_file/write_file 시도), 빈 diff 수, M1(malformed_args 정의), 3b git diff 실행 과제 수, 테스트 git grep 실행 과제 수.
- 구현 중 발견: T 한도 비교가 부동소수 때문에 경계에서 틀렸다(`1.15*100.0 = 114.99999999999999` 라서 T(v20)=115.0 이 FAIL). 1e-9 허용오차를 두어 수치(1.15) 자체는 바꾸지 않았고 경계 단위 시험이 막는다.

**검증 결과**
- 단위 시험 `tests/compare2/test_compare2_summary.py` 13개 통과(① 두 번들 × 두 status FAIL, 시간가드는 하네스 오류 아님, ②③④ 경계 PASS/FAIL, 완주 CORE 6 → ② 측정 불가 / 7 → 측정, 완주 대조 1 → ③ 측정 불가, M5 없음 → 보류, 참고 지표). 기존 `tests/compare`·`tests/ops` 포함 53개 통과, `tests/ops/test_submit_wait.py` 28건 OK.
- 회귀: `src/make_compare_kernel.py` 재실행 후 `git status` 변화 0(kernels/compare_editpath 불변).
- DRYRUN(`SMOKE_DRYRUN=1`, 가짜 TaskResult): 22실행 계획이 과제 순서·번들 순서(k 짝수 v10 먼저)대로 출력됨. `COMPARE_TOTAL_LIMIT_S=3600`, 가짜 시계 700s/실행 → 4실행(과제 2개) 후 "remaining 797s < 1080s -> skip" 으로 나머지 9과제 시작 안 함. v20 번들 문자열 1글자 변조 → "ABORT B: 번들 sha256 불일치" 서버 단계 전 중단. 커널 py sha256 `03dd371e07e7d4e29741110e2fe4d135682f4c6cbd10b381b96b038d3cc6072e`, metadata sha256 `8cf91d746d0093d1cdb9923060f7eafe1dddbcbbec87c16b193fcba645aa016e`(id·title·code_file 외 모든 필드가 compare_editpath 와 같음).
- 로컬 소형 모델 확인(AGENTS §2 ②, ollama `gemma4:e4b` 별칭 `gemma-4-31b-it-qat-w4a16-ct`, `SMOKE_LOCAL_OPENAI=1`, `.venv_h0211` = **swegemma 0.2.11 + adk-submission 0.2.13**, google-adk 1.36.1; §1-2 비교 불가라 점수는 판정에 쓰지 않음): 과제 rich_3052·rich_3535·rich_3006 × 두 번들. v20 3개 모두 submit_patch 호출(1/1/1), 도구 호출 파싱 오류 0(parse_error_hits 0, 두 번들 합 6실행 모두 0), 그래프 도구 호출 0. 주입 문단: 이 로컬 데이터에는 graphs/embeddings 가 없어 v10 에서도 문단이 안 나오므로(대조 실패) 가짜 graphs/embeddings 파일(각 400B)을 둔 데이터 폴더로 rich_3006 을 다시 돌려 확인: **v10 에는 "Code Intelligence Tools" 문단 있음, v20 에는 없음**(v20 0/1, 앞 3과제 포함 0/4). 소형 모델은 3b `git diff`·테스트 `git grep` 을 한 번도 실행하지 않았다(v20 3과제 모두 0) — 지시 준수 여부는 이 모델로 판단할 수 없고 GPU 비교의 참고 지표로 본다.
- 커밋 해시: `cd36bc2` (번들·커널·요약·시험·본 절). 이 줄만 후속 커밋으로 기록.

## Gemma4 v20 비교 실행 결과 (v10_temp10 대 v20_complete6, V4 과제 11개, kanban t_929a467d)

**판정: ② 실패 → "v20 폐기, v10 반복"** (사전 등록 문구 그대로). 판정 수치는 바꾸지 않았다.

**사용자 결정(2026-11-01 18:2x KST, 결과 나오기 전에 확정, reviewer-bot 전달)**: "v10 재제출하고 추천하는대로 계속 해보자". 판정 ④(시간)만 실패했을 때의 행동을 "3b를 뺀 v20b"에서 "v20 + thinking_budget 4096→2048(max_output_tokens 8192 유지, 다른 변경 없음) = v20+2048"로 바꾼다. 근거: 3b는 v20 기전(변경 1)의 일부라 빼면 효과가 준다. thinking 2048은 생각을 다 쓴 스텝(전체 시간의 27%)만 줄인다. 공개 746250에서 2048/4096/6144 = 50/48/48(129과제, 1회). 이 카드의 판정 문구와 compare2_summary의 최종 문구는 바꾸지 않았다. ④를 통과하면 thinking 변경은 하지 않는다. v21은 (a) ④ 실패 (b) v14가 v10보다 확실히 좋을 때만 만든다. **이번 결과는 ④ PASS, ② FAIL이라 이 결정은 발동하지 않는다.**

**정정**: 위 "v20 준비" 절의 커널 sha `03dd371e…`는 수정 전 값이다. push한 확정값은 커널 py `c19b25295e06669bb320a2d4a01de5f886923480107077d965bc9a5cc2fbbc9d`(커밋 7c0b2e8), kernel-metadata `8cf91d746d0093d1cdb9923060f7eafe1dddbcbbec87c16b193fcba645aa016e`다.

**(a) 번들**: v10_temp10.zip md5 `1538dcbb4402428b388cd9f0ef11a3e7`(sha256 `b217467b…0e08`), v20_complete6.zip md5 `c8057f70db1ec92deef93c616870ade6`(sha256 `5ac08a6f…fed4d`). 노트북이 서버 기동 전에 sha256을 대조(일치).
**(b) 검증 세트**: V4 중 11과제 — rich_3052·3535·3675·4077·4006·3942, fastapi_14986·15661 (CORE 8), rich_3905·3006·3718 (대조 3).
**(c) 생성 환경**: Kaggle L4×4, vLLM 0.19.1, 모델 `gemma-4-31b-it-qat-w4a16-ct`(TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parser, enable_thinking), 노트북 `weense/gemma4-compare-v20` 버전 1.
**(d) 예산·sampling**: 각 번들 자체 eval_config(240s/28회/8분/80턴), sampling은 번들 기본(변경 없음). task_wall_cap 15분, TOTAL_LIMIT 170분.
**(e) 실행 회차**: 1 (번들당 11실행, 총 22).
**(f) 해결 수 (V4 채점기 `--v4-envs`, 로컬 Docker linux/amd64)**: CORE 8: v10 **1**, v20 **1** (둘 다 rich_4077만). 대조 3: v10 **3**, v20 **3**. 합계 4/11 대 4/11. 과제별 해결 여부는 같다(차이 0과제). 채점 파일 `results/compare_v20/v4_grade_v10_temp10.jsonl`, `v4_grade_v20_complete6.jsonl`(각 11행, harness_error 0), 리포트 `results/compare_v20/compare_report.txt`, 요약 `compare_summary_v20.json`. 원 출력 `data/compare_v20_gpu/`(git 제외). 커널 resolved(참고)도 양쪽 4.
**(g) 공개 LB**: 제출 없음.

**push 기록**: push 2026-11-01 17:49 KST(08:49Z), 세션 한도 거부 0회, 재push 없음. 커널 시작 08:50:35Z. 완주 확인 19:47 KST. `total_elapsed_s` **6907.8초(115.1분)**, run_meta.final=completed, records 22행 모두 status=done(exception·wall_cap·time_guard 0). 쿼터: 115.1분 × 2배 ≈ **3.84시간**(예상 4.2~4.5h보다 적음). 사용자 보고 쿼터 30h → 남은 값 약 26.2h(추정).

**판정**
| 판정 | 수치 | 결과 |
|---|---|---|
| ① 하네스 오류 0 | v10=0, v20=0 | PASS |
| ② CORE v20 ≥ v10+2 | v10=1, v20=1 (완주 CORE 8) | **FAIL** |
| ③ 대조 v20 ≥ v10−1 | v10=3, v20=3 | PASS |
| ④ T(v20) ≤ 1.15·T(v10) | 250.6 ≤ 303.4 (T(v10)=263.8, 완주 11) | PASS |
최종: ② 실패 → v20 폐기, v10 반복. 단서: CORE 8은 v20 설계에 쓴 과제라 ②는 낙관적인 기준인데도 개선이 0이었다.

**참고 지표(판정 밖)**
| 번들 | 도구 호출 | 상한 도달(tool/time) | 첫 소스 편집 중앙값 | 빈 diff | M1 | 3b git diff 실행 과제 | 테스트 git grep 과제 |
|---|---|---|---|---|---|---|---|
| v10 | 208 | 1/2 | 13 | 0 | 3 | 0 | 0 |
| v20 | 214 | 0/2 | 8 | 0 | 2 | 6 | 2 |
첫 소스 편집 분포 v10 [3,3,8,13,13,13,14,14,19,21,24], v20 [3,4,5,7,8,8,11,13,15,19,23]. 해석: 31B는 v20 지시를 따랐다(3b 6/11, 편집이 빨라짐). 그러나 해결 수로 이어지지 않았다.

**실패 분류** (해결 못 한 과제; 빈 패치·적용 실패·도구 루프 모두 0)
| 분류 | v10 | v20 |
|---|---|---|
| 빈 패치 | 0 | 0 |
| 패치 적용 실패 | 0 | 0 |
| 테스트 실패 | 4 (rich_3052, 3535, 3675, fastapi_15661) | 5 (rich_3052, 3535, 3675, 3942, fastapi_14986) |
| 시간·예산 초과 | 3 (rich_4006 time, rich_3942 time, fastapi_14986 tool) | 2 (rich_4006 time, fastapi_15661 time) |
| 도구 루프·형식 오류 | 0 | 0 |
| 합계(미해결) | 7 | 7 |
시간·예산 초과는 budget_hit이 있었고 패치가 있었으나 채점 실패한 과제다. rich_4006은 양쪽 모두 채점 pytest가 timeout(exit 124, 312초)이다. 로그: `data/compare_v20_gpu/compare/<번들>/{logs,test_outputs}/<과제>.log`.

## Gemma4 LoRA G-1 준비: 가짜 어댑터 2종 + 속도 재생·부착 확인 커널 + 판정 스크립트 (t_3042a301, 2026-11-01, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)
설계: t_ab5c0cfd(`~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_g1/design.md`). 측정 전용이다 — 번들·커널 모두 제출하지 않는다. 트레이스에서 복원한 대화(대회 데이터)는 **속도 측정 전용이며 학습에 쓰지 않는다**(AGENTS §1-5와 무관).

**사용자 결정 (2026-11-01, Discord "전부 추천대로 진행해주고 반영해줘")** — 설계 카드에서 그대로 옮김
- 논문 트랙: 보류 확정(FreshSWE-Py 663과제 선행, 파서 보고 753973 선행).
- E4B 소형 보너스: 하지 않음(최종 1자리 소모 ≈ 동메달 −20%p, 성공 < 3%, 추정).
- 시간 관문: 새 번들은 "같은 GPU 실행에서 잰 과제당 평균 시간 ≤ 1.10 × v10". AGENTS §1-6에 사용자 결정(override)으로 반영 완료(12시간 한도가 셋업 포함이라 1.15 → 1.10).
- 최종 후보에 v12 포함: 현재 최종 2개 = v10 57042593(10/10) + v12 57138844(10/13). 붕괴 필터: 공개 점수 ≤ 번들 평균 − 3과제(≤ 0.10)인 실행은 후보에서 제외. LoRA가 +3 관문을 통과하거나 붕괴 필터에 걸릴 때만 바뀐다.
- 31B LoRA v2: 진행. 첫 행동은 이 G-1. 결과가 나오기 전에는 데이터 작업(c)을 시작하지 않는다.
- AGENTS.md: `analysis/AGENTS.md.proposed`(V4 판정 세트, 오염 범위 V4·V2·V3b 합집합) + §1-6 한 줄을 본문에 반영 완료(reviewer, 백업 `AGENTS.md.bak_20261101_pre_v4proposed`. AGENTS.md는 .git/info/exclude 대상이라 커밋 없음).

**산출물**
| 파일 | 내용 |
|---|---|
| `src/lora_dummy/make_dummy_adapter.py` | 가짜 어댑터 생성·검증(커널에 내장). seed 20261101, numpy PCG64, bf16. 모듈 이름·shape 는 v8/P1 어댑터와 같은 규칙(attention 4종 키·shape 를 v8 파일과 대조: True) |
| `data/lora_dummy/{attn,attnmlp}/` (gitignore) | attn 230모듈 90,099,408 B(= v8 어댑터와 같은 크기) / attnmlp 410모듈(230 + MLP 180) 244,982,384 B. rank 16, alpha 32, lora_B 전부 0(**최댓값 절댓값 0.0**), 같은 seed 재생성 sha 동일. sha256 attn e5a23b33…80c9, attnmlp 0848e4ed…c062 |
| `submissions/v21_loradummy{,.zip,.CHANGES.md}` | v10_temp10 + `adapters/attnmlp/` + `agent.yaml` 에 `adapter: attnmlp` 한 줄(v8 의 `adapter:` 키와 같은 방식). 나머지 3파일 바이트 동일(`diff -r`: adapters 폴더와 그 한 줄뿐). check_bundle(.venv) PASS, check_bundle_h0211 PASS, discover_adapters → {'attnmlp': rank 16}. zip 87,516,603 B sha256 50bcc664…ef8f. 제출 노트북 없음 |
| `src/lorabench/lorabench_lib.py` | 순수 로직: 트레이스 시간 분해(f 정의), 압축 이전 유효 스텝, 트레이스 선택 규칙, 요청 구성, 시간 가드 함수 |
| `src/lorabench/lorabench_template.py` + `src/make_lorabench_kernel.py` | 커널 템플릿 + 생성기 → `kernels/lorabench/{lorabench.py, kernel-metadata.json}` (gitignore, private) |
| `src/lorabench/check_adapter_model_name.py` | S1 레지스트리로 v21 을 컴파일했을 때 모델명 확인(CPU): `openai/attnmlp` |
| `analysis/lorabench_summary.py`, `analysis/lorabench_f.json` | 판정 스크립트(커널에도 내장), f 고정값 |
| `tests/lorabench/{test_lorabench.py, run_dryrun.sh, run_local.sh}` | 단위 시험 22개, DRYRUN, 로컬(ollama) |

**커널 설계 요약(설계 §측정 설계 그대로)**: S0(LoRA 플래그 없음, 명령에 플래그가 있으면 중단) → A0 재생 → (가드) A0 반복(트레이스 1) → S0 종료·GPU 메모리 해제 대기 → S1(`discover_adapters` → `--enable-lora --max-loras 2 --max-lora-rank 16 --lora-modules attn=… attnmlp=…`, 명령 검증) → 부착 확인(Evaluator, V4 과제 fastapi_14258 + rich_3905) → 트레이스마다 A1/A2 번갈아(짝수 k 는 A1 먼저) → (가드) S1-base → (가드) A1 반복. 요청: 트레이스 messages·tools, temperature 0, `max_tokens = min_tokens = 기록 completion_tokens`(상한 8192), ignore_eos, 순차, 벽시계. 요청 기록 필드: arm, round, trace, step, seq, model, ok, prompt_tokens, completion_tokens, expect_completion, completion_match, trace_prompt_tokens, seconds. 부착 확인 기록(`lorabench_attach.json`): S1 명령 전문·LoRA 플래그 수, 서버 로그의 `lora` 줄(최대 80), `/v1/models`, 어댑터 이름 직접 요청 3종 시험(attn·attnmlp 200 + 응답 model, 없는 이름 400/404), litellm 콜백으로 센 하네스 모델명, `/metrics` 의 `vllm:lora_requests_info` 1초 표본, 과제 2개의 status·하네스 오류·도구 호출 수·파싱 오류 수.
- 어댑터 파일은 **커널에 내장하지 않는다**(245 MB). 커널 안에서 같은 생성기로 `/tmp` 에 만들고 구조 digest(키·shape)를 로컬 값과 대조한다. 난수 값 sha 는 numpy 버전에 따라 달라질 수 있어 판정에 쓰지 않는다(속도에 무관).
- 사전 등록 사양에서 **덧붙인 것 2가지**(수치·결정 규칙은 불변): ① prefix cache 가 arm 사이에서 공유되지 않도록 system 메시지 맨 앞에 `[lorabench <arm>-<round>]` 한 줄 표식(모든 arm 같은 길이, +약 8 토큰) — 부착 확인 과제가 A2 의 캐시를 미리 덥히는 것과 반복 확인이 캐시 적중으로 빨라지는 것을 막는다. ② arm(A0-m, A1-m, A2-m, S1base-m, A0-r, A1-r) 측정 직전에 실제 재생 요청 1개를 시간 측정 없이 보낸다(그 arm 이 보낼 트레이스 중 prompt 가 가장 긴 요청, completion=min(기록,256), 태그 `<arm>-w<round>`; 어댑터 첫 로드·JIT 비용이 첫 측정 요청에 실리지 않게. 기록은 warmup=true, 판정 제외). **[r2 정정]** 1차에는 "Say hello." 16토큰 워밍업의 완료 토큰이 16 이 아니면 중단한다고 적었으나 그 검사는 걸리지 않았다(min_tokens 를 무시해도 thinking 출력이 max_tokens=16 에서 잘려 늘 16=16). r2 에서 폐기하고 아래 두 검사로 바꿨다. (a) **탐침**: S0 기동 직후 측정 A0 0개인 시점에 user "Reply with the single word OK and nothing else." + thinking off + temperature 0 + min=max=64 + ignore_eos(probe)와 같은 메시지를 max_tokens=64 만으로 보낸 대조(control)를 비교. probe=64 AND control<64 → PASS / probe≠64 → FAIL / probe=64 인데 control=64 → 판별 불가. vllm 모드에서 FAIL 이면 `ABORT`(측정 A0 0개), ollama·dryrun 은 기록만(`min_tokens_probe` → run_meta·attach.json). (b) **예비 검사**: 판별 불가여도 A0 본 측정 첫 3요청 중 ok 인데 completion≠기록값인 것이 하나라도 있으면 vllm 에서 즉시 `ABORT`.
- 가드(TOTAL_LIMIT 170분): `guard_s0_repeat`(이후 필수 단계 몫 = S1 기동 28분 + 부착 15분 + 2×A0×1.3 을 남겨야 S0 반복 실행), `guard_pair`(다음 트레이스 쌍 예상 ×1.3), `guard_s1_base`(A0 한 번 + 트레이스 1 몫), `guard_s1_repeat`. DRYRUN(가상 시계, 서버 기동 600초 가정)에서 상한 10200: 모두 실행(총 4824초) / 4500: S0 반복·S1-base 건너뜀, A1 반복 실행 / 3500: 마지막 쌍(rich_3938)까지 건너뜀(본 측정 우선).

**재생 세트(규칙은 `lorabench_lib.select_traces`에 고정)**: abv2 v10_temp10 34트레이스 중 에이전트 시간 200~330초 & 압축 이전 유효 스텝(로컬 렌더 토큰 수가 트레이스 prompt_tokens 와 ±2% 이내) ≥ 12 & fastapi·rich 각 1개 이상 → 구간 중앙 265초에 가까운 순 4개.
| 과제 | 에이전트 시간 | 요청 수(스텝) | 프롬프트 토큰 | completion 합(최대) | 렌더 편차 최대 |
|---|---|---|---|---|---|
| rich_3278 | 269.8 s | 12 (2~13) | 4158~14599 | 8298 (2422) | 0.23% |
| rich_3777 | 274.5 s | 12 (2~13) | 3860~14869 | 2333 (1411) | 0.27% |
| fastapi_14986 | 276.7 s | 24 (2~25) | 3922~14363 | 5078 (1091) | 0.49% |
| rich_3938 | 243.7 s | 20 (2~21) | 4169~14850 | 3891 (918) | 0.39% |
arm 당 68요청(A0, A1, A2, S1-base 참고), 반복 확인 12요청(A0, A1). 8192 상한에 걸리는 요청 0. 후보 중 fastapi 는 fastapi_14986 하나뿐이다(범위 200~330초 & 유효 스텝 ≥ 12 만족). 출력이 짧은 요청이 많아 arm 당 실제 시간은 설계의 13~15분 추정보다 짧을 수 있다(미측정).

**f (GPU 전 확정값)**: abv2 v10_temp10 34트레이스, LLM 8928.24 s / 총 9001.08 s = **0.9919 (0.992)**, LLM 호출 824. 정의: 트레이스 각 agent step 의 (step 시각 − 직전 이벤트 끝 시각)을 LLM 구간으로, 트레이스의 최대 elapsed_s 를 총합으로 한 합산 비율(`lorabench_lib` 머리말). 참고(결정 밖): 분모를 셋업·검증 포함 과제 시간으로 바꾸면 0.9215, 트레이스별 비율의 평균은 0.9895. 따라서 T ≈ R 이고 T ≤ 1.10 은 R ≤ 1.1008 과 같다. `python3 analysis/lorabench_summary.py --recompute-f` 가 고정값과 일치를 확인한다.

**판정 스크립트**: 설계 §판정 그대로(R=짝지은 Σt 비, T=1+f(R−1), 관문 T≤1.10 포함, 결정 4가지 + 설계 밖 경우 2가지 별도 표시). 설계가 정하지 않아 **내가 정한 처리 3가지**(수치·규칙 변경 아님, 리뷰어 확인 요청): ① completion 불일치 요청이 한쪽에라도 있는 짝은 R 에서 빼고 개수 보고(포함 R_all 은 참고). ② 유효한 짝이 0 이면 `ABORT_INVALID`(측정 무효, 원인 확인 전 중단 — 부착 실패와 같은 취급). ③ A1 초과·A2 통과(비정상)면 A2 로 판정하되 이상 표시. 부착 확인 통과 조건: LoRA 로드 확인(어댑터 이름 직접 요청 200 + `/v1/models` 에 두 이름 + 없는 이름 거절) AND 어댑터 이름 사용(litellm 모델명 또는 `/metrics` 표본) AND 하네스 오류 0 AND 과제별 도구 호출 ≥ 1. 시험 22개 통과: 결정 4경로 + 경계 T=1.10 정확히 통과/1e-6 초과 탈락, completion 불일치 짝 제외·전부 불일치 시 무효, 실패 요청, 워밍업 무시, 길이 구간, 반복 잡음 3%, S1-base, f 시간 분해, 압축/유효 스텝, 트레이스 선택 규칙, 요청 본문, 가드, 가짜 어댑터 스펙(torch venv), discover_adapters 두 어댑터 rank 16, 고정 f=재계산 f.

**로컬 확인 (AGENTS §2 ②, ollama `gemma4:e4b`; 하네스 swegemma 0.2.11 / adk_submission 0.2.13 / google-adk 1.36.1 / litellm 1.103.2; 점수·시간은 §1-2 에 따라 비교 불가)**
- 재생 파이프라인(rich_3278 앞 3스텝 × A0·A1·A2·S1-base·반복 A1): 요청 구성·기록 형식·워밍업·가드 모두 동작. **ollama 는 min_tokens/ignore_eos 를 적용하지 않아 completion 이 기록값과 다름(A0·A1·A2 3/3) → 판정이 R=n/a, 불일치 보고 경로를 정상적으로 탔다.** 서버 렌더 prompt_tokens 가 트레이스 값과 일치(4155 vs 4158 등) — 요청 복원이 맞다는 독립 근거. vLLM 의 min_tokens/ignore_eos 지원은 vLLM 0.19.1 ChatCompletionRequest 의 샘플링 확장 필드로 알고 있으나 로컬에서는 시험할 수 없다(GPU 에서 S0 직후 탐침이 첫 확인; 미적용이면 측정 A0 0개 상태에서 커널이 중단 — r2. 1차의 "A0 워밍업이 확인" 서술은 틀렸다).
- **[r2] 탐침 로컬 결과(ollama gemma4:e4b, G1)**: `min_tokens_probe.verdict = FAIL` — probe completion 1 (기대 64), control completion 1. ollama 는 min_tokens/ignore_eos 를 적용하지 않으므로 기대대로 FAIL 이고, 비강제 모드라 기록만 하고 계속 진행했다. arm 별 워밍업 기록 6개(A0-m, A0-r, A1-m, A1-r, A2-m, S1base-m; 태그 `A0-wm` 등).
- **[r2] 시험 30개 통과**(1차 22 + 신규 8: 탐침 판정·본문, 예비 검사, 워밍업 대상 선택, DRYRUN 4종). DRYRUN 가짜 서버(`LORABENCH_ENFORCE_ABORT=1` 로 비-vllm 에서도 강제): ① `LORABENCH_FAKE_IGNORE_MIN=1`(min_tokens 무시) → 탐침 FAIL → ABORT, 요청 기록 0개 ② 기본 → 탐침 PASS 후 전 단계 완료, arm(·round)별 warm 기록 정확히 1개, 워밍업 기록을 지우고 다시 요약해도 summary.json 바이트 동일 ③ `LORABENCH_FAKE_PROBE_INDET=1`+`LORABENCH_FAKE_MISMATCH_A0=1`(판별 불가 + A0 전부 불일치) → 탐침 INDETERMINATE → A0 본 측정 첫 요청에서 ABORT(3요청 이내). 커널 sha256 **`0f916a0011e1a61f0aa250dd5cb5c2308c6802157351b9747f92b16b536cd7cb`**(184,018 B, 생성기 3회 동일, 내장 sites sha 불변 22a1badd…9072). DRYRUN 가드 3종은 1차와 같은 동작(상한 10200 전부 실행 / 4500 S0 반복·S1-base 건너뜀 + A1 반복 실행 / 3500 마지막 쌍·S1-base·A1 반복 건너뜀; 가상 총 4864 s / 3843 s / 3205 s). 위의 "커널 sha" 항목의 e9af4bc4… 는 1차 값이며 폐기.
- Evaluator 경로(rich_3905, 번들 v21_loradummy 실제 컴파일·실행): status=done, 하네스 오류 0, 도구 호출 14, litellm 콜백이 모델 호출 18건 포착(로컬 별칭이라 이름은 ollama 모델명). CPU 컴파일 확인: S1 레지스트리로 v21 을 컴파일한 에이전트의 모델명 = `openai/attnmlp`(= `--lora-modules` 이름), S1 명령 LoRA 부분 `--enable-lora --max-loras 2 --max-lora-rank 16 --lora-modules attn=… attnmlp=…`, S0 명령의 LoRA 플래그 0.
- DRYRUN(가짜 응답): 어댑터 생성·구조 digest 대조·번들 어댑터 발견(rank 16)·전 단계·요약까지 통과. 가짜 R(A1 1.048, A2 1.079)은 의미 없는 값이며 부착은 시험하지 않아 `ABORT_ATTACH` 로 나오는 것이 정상.
- **한계**: 어댑터 부착(vLLM 이 QAT w4a16 에 LoRA 를 붙이는지, MLP 모듈 포함 여부, `vllm:lora_requests_info` 라벨 형식, 어댑터 첫 로드 시간)은 로컬에서 시험할 수 없다. GPU 에서 처음 본다.

**커널 sha**: `kernels/lorabench/lorabench.py` 177,728 B, sha256 `e9af4bc4d6dbca9063291d586ced01066e1640659643bc7401c90a201736ae97`(생성기 2회 동일), 내장 sites sha256 `22a1badd5cbdcda6bcc11990e4d642838d03cdb676375a2a9e570f173b739072`. metadata: id weense/gemma4-lorabench, is_private true, enable_internet false, enable_gpu true, machine_shape NvidiaL4, docker_image·dataset_sources·model_sources·competition_sources 는 compare_v20 과 같음. **push 하지 않았다.** GPU 쿼터: push 시 약 110~130분(L4×4 2배 차감 약 3.7~4.3 h, 설계 추정), 상한 170분.

### G-1 push 결과 (t_e2d88755, 2026-11-02) — 판정: **END (LoRA v2 종료)**

**push 기록**: `weense/gemma4-lorabench` 버전 1, 2026-11-02 01:16:14 KST push, 거부 0회(재시도 없음), 두 번째 push 없음. push 전 확인: GPU 실행 중 세션 없음, 커널 py sha256 `0f916a0011e1a61f0aa250dd5cb5c2308c6802157351b9747f92b16b536cd7cb`(승인값과 일치), metadata private·인터넷 off·GPU·NvidiaL4. COMPLETE 확인 02:35~02:42(폴링 간격 약 7분). 커널 내부 `total_elapsed_s` 4362.4 s(72.7분), 벽시계 push→COMPLETE 약 86분 → L4×4 2배 차감 약 2.9 h(추정, 사전 추정 3.7~4.3 h보다 적음; 정확한 차감은 Kaggle 쪽 표기 기준). 남은 주간 쿼터 약 23 h(추정). 출력: `data/lorabench_gpu/`(gitignore), 판정 보고서 `results/lorabench/report.txt`(results/ 도 gitignore).

**실행 확인**: `run_meta.final` = completed(ABORT 아님), `prelim_abort` 없음. `min_tokens_probe`: probe 64 / control 2 → PASS, enforced=true.

**서버 기동 명령 2개**(vLLM 0.19.1, TP4, max-model-len 32768, gpu-mem 0.8, 공통: `--enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4 --reasoning-config {...} --default-chat-template-kwargs {"enable_thinking": true} --no-scheduler-reserve-full-isl`)
- S0: 위 공통 인자만(LoRA 플래그 없음). 기동 시간은 run_meta 참고.
- S1: 공통 인자 + `--enable-lora --max-loras 2 --max-lora-rank 16 --lora-modules attn=/tmp/lorabench/stage/adapters/attn attnmlp=/tmp/lorabench/stage/adapters/attnmlp` (기동 268.3 s, KV cache 27216 tokens).

**부착 확인**: OK. 로드 로그 `serving.py:201 Loaded new LoRA adapter: name 'attn'` / `name 'attnmlp'`. `/v1/models`에 attn·attnmlp. 어댑터명 직접 요청 attn·attnmlp 200 + 응답 model 일치, 없는 이름 404. 하네스 litellm 모델명 `attnmlp` 48건. 과제 2개: fastapi_14258 status=done(budget tool, 하네스 오류 0), rich_3905 status=done(resolved, 하네스 오류 0); harness_errors 0. `/metrics` `vllm:lora_requests_info` 528 표본, 오류 0. 어댑터 구조 digest 로컬과 일치(attn 230 모듈, attnmlp 410 모듈, B=0 더미).

**R·T** (f=0.9919, 관문 T ≤ 1.10, 요청 68/arm, 짝 커버리지 100%)
| arm | R | T | 짝 | completion 불일치 |
|---|---|---|---|---|
| A1 (attention) | 1.1239 | 1.1229 | 68/68 | 0 |
| A2 (attention+MLP) | 1.1212 | 1.1202 | 68/68 | 0 |
- A0·A1·A2·S1base 모두 not_ok 0, completion 불일치 0 (S1 쪽 포함).
- 길이 구간별 R(A1 / A2): <6k 1.1456 / 1.1337 (n=15), 6~12k 1.1192 / 1.1189 (n=33), >12k 1.1158 / 1.1154 (n=20). 모든 구간 > 1.10.
- 반복 잡음: A0 0.08%, A1 0.21% → 3% 이내(잡음 작음). 따라서 1.12 vs 관문 1.10 차이는 잡음으로 설명되지 않는다.
- S1-base(어댑터 플래그만 켠 서버, 어댑터 미사용) 대 A0: R=1.0096 (참고).
- 참고 관찰: A2(모듈 410개)가 A1(230개)보다 오히려 약간 빠르다 → 오버헤드가 어댑터 모듈 수보다 LoRA 경로 자체(고정 비용)에서 나오는 것으로 보인다. 이 해석은 측정으로 확인하지 않았다.

**판정 문구(사전 등록)**: A1·A2 모두 T > 1.10 → **LoRA v2 종료. 데이터 작업을 하지 않는다.** 사전 등록 밖의 이상(A1 초과·A2 통과)은 없음(둘 다 초과).

## Gemma4 v22_ctx 준비: 컨텍스트 압축 대응 프롬프트 번들 + 비교 커널(v10 대 v22, 11과제) + 기전 판정 스크립트 (t_216ff420, 2026-11-02, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정 (2026-11-02)** (설계 카드 t_d0d8065b 그대로)
- v22_ctx 진행(다른 세션 제안 이름은 v21_ctx. v21은 v21_loradummy가 이미 써서 v22로 한다).
- 비교 과제 = abv2에서 압축이 2회 이상 일어난 과제 중 무작위 8개 + 대조 3개.
- "테스트 먼저 쓰기": 하지 않는다(v22 기전 판정이 실패할 때만 다시 본다).
- thinking 2048: v22 판정 ⑤(시간)가 실패할 때만 쓰는 대안(11/01 결정 유지).
- GPU 비교는 준비 카드 승인 뒤 사용자에게 따로 승인을 받는다.

**1. 번들** `submissions/v22_ctx/` (+ `.zip`, `.CHANGES.md`). 기준 v10_temp10(zip sha `b217467b…`), 종류 한 개(프롬프트): `prompts/system.md`의 읽기 규칙 (a) 1줄→4줄 + `## Context` 절 (b)를 `## Budget` 줄 앞에 추가. 문구는 설계 그대로. `diff -r submissions/v10_temp10 submissions/v22_ctx` → 다른 파일 `prompts/system.md` 1개뿐, 추가 8줄(빈 줄 1 포함)/삭제 1줄. agent.yaml·eval_config.yaml·configs/sampling.yaml 바이트 동일.
- zip 3,423 B, sha256 `14914199aa0ecacc82c2a9eaa40e9a11759a27e1c7da7145d3b033552a6cc463`, md5 `67b5628630d9b0a4dca312397fe4def0`(zip은 gitignore).
- `check_bundle`(.venv) PASS, `check_bundle_h0211`(.venv_h0211) PASS(thinking budget 4096 유지), `presubmit_check v22_ctx`: [1][2][3][4][5][8] PASS(오염 109과제 특이 토큰 0, 변경 1파일), [6] 제출 노트북 미push(`status=UNKNOWN`)·[7] 오늘 제출 소진(57888895 PENDING)은 이 카드 범위 밖이라 FAIL이 정상.
- 제출 노트북 `kernels/submit_v22_ctx/`(`make_submit_kernel.py`에 v22 헤더 분기만 추가, v10 재생성 결과 git 변화 0), py sha256 `5c223f854bb14ca27397ff8b633c0ce146b5592a2d07327bb6286f177e8baec5`. **push 안 함.**

**2. 로컬 확인(AGENTS §2 ②, 비교 불가·점수 판정 안 씀)**: ollama `gemma4:e4b` 별칭, `tests/compare/run_local.sh` + `kernels/compare_v22`(`SMOKE_LOCAL_OPENAI=1`), 과제 rich_3105·rich_3454 × 번들 2개 = 4실행, 324초, exit 0. 파싱 오류(`parse_error_hits`) 0/4, 깨진 호출(malformed_args) 0, submit_patch 호출 4/4, 하네스 오류 0. 범위(start_line·end_line 둘 다 int) read_file: v22 4/4(100%), v10 2/6(33%). 한계: 모델 e4b가 NOTE 줄을 쓰지 않았다(NOTE는 시스템 프롬프트에만 있음), v22의 읽기 하나는 100줄(80줄 상한 초과)이었다. 지시 준수는 31B에서만 판단할 수 있다.

**3. 비교 커널** `kernels/compare_v22/`(`src/make_compare2_kernel.py` 매개변수화: 설정 `v20`(기본)·`v22`, `python3 src/make_compare2_kernel.py [v20|v22] [출력폴더]`).
- 기본값(v20) 재생성 py sha256 `c19b25295e06669bb320a2d4a01de5f886923480107077d965bc9a5cc2fbbc9d` = 기존 `kernels/compare_v20/compare_v20.py`와 **일치(YES)**, kernel-metadata.json sha `8cf91d74…`도 일치, `git status` 변화 0.
- v22: `compare_v22.py` 115,064 B, sha256 `97852c1665b109a8df4e91e9814ffcc2d8667b53342aa72048ca1da95070f403`(2회 생성 동일), kernel-metadata sha `d0bfbb4f…`(id `weense/gemma4-compare-v22`, private·인터넷 off·GPU·NvidiaL4, compare_v20과 id·title·code_file 3줄만 다름). 서버 설정·시간 가드(TOTAL_LIMIT 170분, NEXT_TASK_MIN_S 18분)·트레이스 저장은 템플릿 그대로(템플릿 바이트 불변). 노트북에 내장되는 compare2_summary 의 BASE/CAND/CORE 상수만 v22 용으로 치환(커널 안 요약이 끝에서 깨지지 않게). DRYRUN(가짜 응답) exit 0, `summary_error` 없음, 번들 sha 대조 통과.
- 과제 순서(고정): rich_3105, **3905**, 3454, 3480, **3006**, 3777, 3882, **3718**, 3934, 3944, 4077(굵게=대조; 자리 1·4·7은 compare_v20과 같고 CORE는 정렬 순). 번들 순서는 템플릿이 과제 짝/홀로 교대. 11개 모두 valset_v4 안(assert).
- **선택 규칙 재현(`analysis/ctx_abv2_ref.py`)**: abv2 68 trace(v9 34 + v10 34)에서 압축 71회, 압축 있는 실행 49(설계의 재계산과 일치). 과제 단위로 "두 번들 중 한쪽이라도 압축 ≥ 2회"이고 대조 3 제외·V4 안인 후보 12개 = 설계의 12개와 **일치**. `random.Random(1102).sample(정렬 후보, 8)` = {rich_4077, 3777, 3454, 3934, 3882, 3480, 3105, 3944}(순서는 섞여 나옴) → 정렬하면 설계 CORE 8과 **일치(YES)**. (후보를 "두 번들 합계 ≥ 2"로 세면 22개, "v10만"이면 11개라 12개가 안 나온다. 위 규칙만 재현됨.)
- 예상 시간: abv2 v10 기록으로 이 11과제 22실행 task_wall 합 ≈ 3,177 s × 2 = 106분 + 서버 기동(추정 5~10분) ≈ 111~116분 < 시간 가드 170분. CORE 8 평균 agent 321.6 s, 11개 평균 263.0 s.

**4. 판정 스크립트** `analysis/ctx_summary.py` + `tests/ctx_summary/test_ctx_summary.py`: 설계 ①~⑥·폐기 규칙을 수치 변경 없이 구현(정의는 docstring: 범위 읽기·압축·재읽기·깨진 호출). 해결 수는 `--m5 <번들>=<로컬 V4 채점 jsonl>`(compare2_summary 로더). 완주(두 번들 모두 done) 과제로 ①~⑤와 해결 수를 계산하고 완주 < 7이면 보류(compare2 와 같은 규칙, 내가 정한 해석). ⑤만 실패는 "다른 항목은 FAIL 없음"으로 해석. 깨진 호출은 `malformed_args`(argtrace 와 같은 기준)를 재사용. 단위 테스트 **18/18 통과**(pytest 와 직접 실행 모두): 정의 3개 + PASS, ① 폐기, ⑤만 실패(시간, 도구 상한 각각), ⑤+② 폐기, ⑥ 3종(하네스 오류·해결 하락·대조 하락) + 깨진 호출 경계(3 통과/4 실패), ②③④ 중 둘 폐기, 하나만 실패 시 PASS, ③ n/a(+④ 하나 실패는 PASS), m5 없음 보류, ①실패는 m5 없어도 폐기, 완주 부족 보류.
- **abv2 v10_temp10 34 trace 참고값(판정 아님, `analysis/ctx_abv2_ref.py`)**: ① 범위 읽기 137/239 = **57.3%**; ② 실행당 read 관찰 문자 평균 **20,627**(중앙값 18,943, 합 701,323); ③ 재읽기 **50회**; ④ 압축 **37회**(압축 있는 실행 25/34); 깨진 호출 55(read_file 12·edit_file 35·write_file 8). (68 trace 전체 재읽기 85회·압축 71회는 설계 카드 값과 일치.)
- 비교 커널 출력이 없어 판정 자체는 아직 돌리지 않았다(abv2 v10 vs v9 로 스크립트 동작만 확인).

**한계/주의**: CORE 8이 모두 rich(후보 12개 중 fastapi는 1개). 이 비교는 기전 판정이며 해결 수 개선 주장이 아니다. GPU 비교는 사용자 승인 후 별도 카드.

**변경 파일**: `submissions/v22_ctx{,.CHANGES.md}`, `kernels/submit_v22_ctx/`(2), `kernels/compare_v22/`(2), `src/make_compare2_kernel.py`(매개변수화), `src/make_submit_kernel.py`(v22 헤더 분기), `analysis/ctx_summary.py`, `analysis/ctx_abv2_ref.py`, `tests/ctx_summary/test_ctx_summary.py`, 이 절.

## v22_ctx GPU 비교 결과 (t_e86c0047)

**최종: DISCARD: ⑥ 실패** (스크립트 출력 그대로. v22 폐기, v10 유지). 부가: ④도 FAIL(②③④ 중 1개 FAIL이라 폐기 사유는 아님). ⑤ PASS이므로 "⑤만 실패"에 해당하지 않음.

**1. push**: 커널 py sha256 `97852c16…f403` 일치, private·인터넷 off·GPU·NvidiaL4 확인, 실행 중 GPU 세션 없음. `kaggle kernels push -p kernels/compare_v22` **1회**, 2026-11-02 23:21:45 KST, "Kernel version 1 successfully pushed", 세션 한도 거부 **0회**. 재push 없음.
**2. 실행**: 22실행 전부 status=done(trace 11/11, n_runs==n_complete==11, 미완주 없음), 하네스 오류 0, 누락 과제 없음. 커널 벽시계 **6509.7초(108.5분)**(vLLM 기동 약 8.6분 포함, 첫 실행 시작 518.9초). 쿼터: 108.5분 × 2배 ≈ **3.6시간**(예상 4~5h 이내). 출력 `data/compare_v22_gpu/`(git 제외).
**3. 측정 조건**: 번들 v10_temp10(zip sha `b217467b…`) vs v22_ctx(zip sha `14914199…c463`), V4 중 rich 11과제(대조 3 포함), L4×4, vLLM TP=4 gpu_mem 0.80 max_model_len 32768, 번들 자체 eval_config(8분/28도구), 실행 회차 1, 교대 순서. 해결 수는 로컬 `src/grade_patches_v3.py --v4-envs` 채점(`results/compare_v22/v4_grade_*.jsonl`; 빈 패치 과제 = 패치 파일 없음 → 미해결 줄을 수동 추가: v10 rich_3105·rich_3777, v22 rich_3105). 보고서 `results/compare_v22/report.txt`, `ctx_summary.json`(git 제외).

**4. 지표 ①~⑥**
| 지표 | v10 | v22 | 기준 | 판정 |
|---|---|---|---|---|
| ① 범위 읽기 비율 | 0.540 (47/87) | 0.866 (71/82) | ≥ 0.80 | PASS |
| ② 실행당 read 관찰 문자 | 24103 | 14008 | ≤ 0.7×v10 | PASS |
| ③ 첫 압축 뒤 재읽기 | 29 | 14 | ≤ 0.5×v10 | PASS |
| ④ 압축 횟수 | 12 | 14 | ≤ 0.75×v10 | FAIL |
| ⑤ 평균 에이전트 시간 / 도구 상한 도달 | 268.1s / 4 | 239.8s / 3 | ≤ 1.0×v10, ≤ v10 | PASS |
| ⑥ 하네스 오류·해결·깨진 호출 | 오류 0, 해결 7, 대조 3, 깨진 35 | 오류 0, 해결 6, 대조 3, 깨진 8 | 전체 해결 v22 ≥ v10 | **FAIL** (전체 해결 6 < 7) |

⑥ 실패는 rich_3480 한 과제(v10 해결, v22 미해결)에서 비롯. 갈린 과제는 이것 하나뿐(통계적 의미 없음, 수치는 판정대로 유지).

**5. 과제별**
| 과제 | 번들 | 해결(V4) | 시간(s) | 도구 | budget_hit | 읽기 | 범위 | 압축 | 재읽기 |
|---|---|---|---|---|---|---|---|---|---|
| rich_3006 | v10_temp10 | Y | 169.3 | 17 | none | 3 | 1 | 0 | 0 |
|  | v22_ctx | Y | 218.8 | 26 | none | 5 | 4 | 1 | 0 |
| rich_3105 | v10_temp10 | N | 223.3 | 28 | tool | 3 | 0 | 3 | 1 |
|  | v22_ctx | N | 278.4 | 28 | tool | 11 | 9 | 3 | 0 |
| rich_3454 | v10_temp10 | Y | 229.9 | 22 | none | 10 | 4 | 2 | 7 |
|  | v22_ctx | Y | 156.0 | 18 | none | 7 | 7 | 1 | 0 |
| rich_3480 | v10_temp10 | Y | 433.3 | 21 | none | 6 | 6 | 0 | 0 |
|  | v22_ctx | N | 400.9 | 20 | none | 6 | 5 | 0 | 0 |
| rich_3718 | v10_temp10 | Y | 116.7 | 13 | none | 3 | 0 | 0 | 0 |
|  | v22_ctx | Y | 221.3 | 26 | none | 8 | 6 | 1 | 3 |
| rich_3777 | v10_temp10 | N | 138.9 | 28 | tool | 15 | 13 | 1 | 4 |
|  | v22_ctx | N | 150.0 | 28 | tool | 16 | 16 | 1 | 7 |
| rich_3882 | v10_temp10 | Y | 480.0 | 19 | none | 12 | 1 | 2 | 5 |
|  | v22_ctx | Y | 72.1 | 17 | none | 4 | 4 | 0 | 0 |
| rich_3905 | v10_temp10 | Y | 99.7 | 16 | none | 6 | 4 | 0 | 0 |
|  | v22_ctx | Y | 68.8 | 14 | none | 4 | 4 | 0 | 0 |
| rich_3934 | v10_temp10 | N | 480.0 | 28 | tool | 11 | 5 | 2 | 3 |
|  | v22_ctx | N | 358.2 | 28 | tool | 12 | 10 | 1 | 2 |
| rich_3944 | v10_temp10 | N | 381.2 | 28 | tool | 15 | 12 | 2 | 9 |
|  | v22_ctx | N | 466.4 | 25 | none | 5 | 4 | 5 | 2 |
| rich_4077 | v10_temp10 | Y | 196.9 | 23 | none | 3 | 1 | 0 | 0 |
|  | v22_ctx | Y | 246.9 | 13 | none | 4 | 2 | 1 | 0 |


## Gemma4 v23_sibling 준비: 첫 편집 뒤 같은 파일 범위 읽기 프롬프트 번들 + 비교 커널(v10 대 v23, 11과제) + 기전 판정 스크립트 (t_c74ccba7, 2026-11-03, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정 (2026-11-03)** (설계 카드 t_acbbc4c1 그대로)
- L2 승인, L1(두 번째 에이전트) 보류(재설계 없이는 하지 않음), v12 재제출 안 함.
- 비교 과제: 같은 파일 미스 4과제 + 다중 hunk 4과제 + 대조 3과제.
- 판정: reviewer 기준 ①~④에 도구 상한 도달 조건을 추가한다. 해결 수 ≥ v10은 참고로만 본다.

**설계 개정 (reviewer 코멘트, 결과 전 확정; 설계 사본 갱신됨)**: (1) `### 2b` 문구 두 곳 교체 — `append_text`가 V4 rich_3480 식별자라 presubmit [4] 오염 검사에 걸렸다(개정 전 번들 sha `9be4c4c4…`은 폐기, 한 번도 실행·push하지 않음). (2) ① 이행 = 첫 소스 편집 바로 다음 4개 도구 호출 안에 (a) `git diff`·`-U0` 포함 run_command ≥1, (b) 같은 파일 범위 read_file(start/end 모두 int, 범위 ≥100행 또는 start_line=1) ≥2. 소스 편집 없는 실행은 분모 제외. (3) 설계 표본 4과제의 ②는 최종 문구 옆에 "참고(in-sample)"로만 표시, OOS 4과제 값은 따로 보고 유지.

**1. 번들** `submissions/v23_sibling/`(+`.zip`, `.CHANGES.md`). 기준 v10_temp10(zip sha `b217467b…`), 종류 한 개(프롬프트): `prompts/system.md`에 `### 2b` 절 추가(`### 2.` 마지막 bullet 뒤, `### 3.` 앞). 개정 설계 블록과 `sed` 추출 대조 `cmp` 일치(문자 그대로). `diff -r submissions/v10_temp10 submissions/v23_sibling` → 다른 파일 `prompts/system.md` 1개, **추가 6줄(빈 줄 1 포함) / 삭제 0줄**.
- zip 3,430 B, sha256 `8bbc0bbe9c566076e0976fcc60ee9b00b6b7f8b5a3ca32dea4343d64ef33d5f4`, md5 `2a8217c6c97bc170f7f08299e88b54cd`(zip은 gitignore, 결정적 빌드 2회 동일).
- 검사 3종: `check_bundle`(.venv, 0.2.7/0.2.12) PASS, `check_bundle_h0211`(.venv_h0211) PASS(thinking budget 4096 유지), `presubmit_check v23_sibling` [1][2][3][**4 오염 PASS(과제 특이 토큰 0)**][5][8] PASS. [6](제출 노트북 미push)·[7](이전 제출 57888895 PENDING)은 이 카드 범위 밖이라 FAIL이 정상. (개정 전 문구는 [4]에서 `append_text`로 FAIL이었다.)
- 제출 노트북 `kernels/submit_v23_sibling/`(`make_submit_kernel.py`에 v23 헤더 분기만 추가; v10·v22 재생성 결과 git 변화 0), py sha256 `556dac8d9900ea19d152b3df4caa5d41a52ac52c6c7341219a3279f7e8dcb62b`. **push 안 함.**

**2. 로컬 확인(AGENTS §2 ②, 비교 불가·점수 판정 안 씀)**: ollama `gemma4:e4b` 별칭, `tests/compare/run_local.sh` + `kernels/compare_v23`(`SMOKE_LOCAL_OPENAI=1`), 과제 rich_3052·rich_3772 × 번들 2개 = 4실행, 413.9초, exit 0. 파싱 오류(`parse_error` 줄) 0, M1(깨진 호출) 0/4, submit_patch 호출 4/4(v23의 rich_3772는 편집이 전부 FileEditError라 빈 패치 제출), 하네스 오류 0.
- **2b 지시 준수: 이 모델은 따르지 않았다.** v23 2실행에서 `git diff -U0` 호출 0회(두 번들 합쳐 `git diff` 0), 첫 성공 편집 뒤 4호출 창의 범위 read_file 0건 → 개정 이행 정의 기준 0/1(rich_3052: 성공 편집 있음, rich_3772: 성공 편집 없음이라 분모 제외). 범위 read_file 자체는 나온다(v23 rich_3772의 130–170, 95–115, 편집 실패 뒤라 이행과 무관). 즉 도구 호출 형식은 파싱되지만 e4b는 2b를 무시했고, 지시 준수 여부는 31B에서만 판단할 수 있다(소형 모델은 v22 때도 NOTE를 무시했다).

**3. 비교 커널** `kernels/compare_v23/`(`src/make_compare2_kernel.py`에 설정 `v23` 추가, `python3 src/make_compare2_kernel.py [v20|v22|v23] [출력폴더]`; `pick_tasks`에 "11과제 모두 `valset_v4_envs.json`의 tasks에 있음" assert 추가(출력 바이트 불변)).
- 기본값(v20) 재생성 py sha256 `c19b2529…bbc9d` = 기존 `kernels/compare_v20/compare_v20.py`와 **일치(YES)**, v22 재생성 `97852c16…f403` = 기존 `kernels/compare_v22/compare_v22.py`와 **일치(YES)**(두 kernel-metadata.json도 바이트 일치, `cmp`).
- v23: `compare_v23.py` 115,151 B, sha256 `7c649474da1df363629062a2a291cf33f1bc93ddfcb70bf5a39ee56ccd84cf3e`(3회 생성 동일), kernel-metadata sha `c4d99c3b…a5b`(id `weense/gemma4-compare-v23`). 서버 설정·시간 가드(170분, 다음 과제 18분)·metadata·트레이스 저장은 템플릿 그대로(바이트 불변), 노트북 내장 `compare2_summary`의 BASE/CAND/CORE 상수만 v23용으로 치환.
- 번들: v10_temp10(`b217467b…`) vs v23_sibling(`8bbc0bbe…`). 과제 순서(고정, 굵게=대조; 자리 1·4·7은 v20·v22와 같고 CORE는 정렬 순): fastapi_14463, **rich_3905**, fastapi_14616, fastapi_14986, **rich_3006**, rich_3052, rich_3468, **rich_3718**, rich_3675, rich_3772, rich_3935. CORE 8 = 같은 파일 미스(in-sample) fastapi_14986·rich_3052·rich_3675·rich_3772 + 다중 hunk(OOS) fastapi_14463·fastapi_14616·rich_3468·rich_3935. 11개 모두 valset_v4 안·envs 있음(assert 통과).
- **OOS 선택 재현(`analysis/sibling_ref.py`)**: V4 108 중 abv2 과제 34개와 겹침 33개를 빼고, "정답 소스 .py 1개·hunk 2~6·hunk 간 거리 ≥90행" 후보 **9개**(fastapi_11355·13920·14430·14463·14482·14616, rich_3468·3935·4075; 설계의 9개와 일치). `random.Random(1103).sample(sorted(후보), 4)` = {fastapi_14463, fastapi_14616, rich_3468, rich_3935} = 설계 **일치(YES)**(설계 근거 스크립트의 V4 파일 순서 sample도 같은 4개).
- 예상 시간: abv2 v10 기록(task_wall)으로 11과제 중 7개는 실측(합 1,561 s), abv2 밖 OOS 4개는 abv2 v10 평균 285.0 s로 대체 → 번들당 2,701 s, 2번들 ≈ 90분 + 서버 기동 5~10분 ≈ **95~100분** < 시간 가드 170분 (L4×4 2배 차감 약 3.2~3.3h 추정). OOS 4과제 시간은 추정치.

**4. 판정 스크립트** `analysis/sibling_summary.py` + `tests/sibling_summary/test_sibling_summary.py`: 설계 ①~④·최종 문구 3종을 수치 변경 없이 구현(정의는 docstring). 해결 수는 `--m5 <번들>=<로컬 V4 채점 jsonl>`(`src/grade_patches_v3.py --v4-envs`, compare2 로더)이고 커널 자체 resolved는 쓰지 않는다. 내 해석(설계에 없음): ①②③과 해결 수는 완주(두 번들 status=done) 과제로 계산, 완주 <7이면 "보류 -> 완주 부족"(ctx_summary 규칙 그대로); ④ 하네스 오류는 records 전체; ② 분모 0이면 FAIL(측정 불가); 소스 편집 성공 = 관찰 JSON status=="ok"; ① 문구와 다른 항목이 같이 실패해도 "지시 무시(①)"; 실패가 여러 개면 "DISCARD: ②, ③"; OOS 하락은 `flags`에 표시(최종 문구는 그대로 두고 옆에 `[OOS 하락]`), in-sample ②는 문구 옆 "참고(in-sample …)"로 출력.
- 단위 테스트 **22/22 통과**(pytest와 직접 실행 모두): 이행 정의(개정 2 포함 22개: 창 안 PASS·창 경계, **창 밖 5번째 호출 읽기 미이행**, **git diff 없이 읽기만 미이행**, -U0 없음, 범위 규칙, 소스 편집 정의, 경로 정규화), hunk 커버 경계, PASS, 경계값 PASS, ① 실패(+분모 0, ①②동시), ② 실패(+측정 불가), ③ 시간 실패, ③ 상한 실패, ④ 하네스·대조 실패, 복수 실패 문구, OOS 하락 표시(표시만·판정 불변), in-sample 참고 문구, m5 없음 보류(+다른 실패는 폐기), 완주 부족 보류, 가짜 폴더 end-to-end.
- **abv2 v10_temp10 34 trace 참고값(판정 아님, `analysis/sibling_ref.py`)**: ② v10 쪽 같은 파일 커버리지(in-sample 4과제) **12/23 = 0.522**(fastapi_14986 0/1, rich_3052 10/12, rich_3675 2/4, rich_3772 0/6). ① 개정 이행 정의를 v10에 적용한 우연 이행률 in-sample 4과제 **0/4 = 0.0**, abv2 v10 전체 소스 편집(개정 2 정의: 최종 패치에 기존 파일 수정으로 나오는 .py) 있는 24실행 중 **0/24 = 0.0** (개정 1 정의의 0/28은 폐기).

**한계/주의**: 설계 표본 4과제의 ②는 낙관적이라 근거가 아니다(OOS 4과제 값이 근거). GPU 비교는 사용자 승인 후 별도 카드.

**설계 개정 2 (reviewer 리뷰 r1/3, 결과 전 확정; design.md "개정 2")**: v10 실행 다수(v22 GPU 5/8, abv2 16/28)가 정답 소스를 고치기 전에 루트에 `repro.py` 같은 재현 스크립트를 write_file로 먼저 만들어, ①의 "첫 소스 편집"이 그 스크립트에 걸려 지시를 완벽히 따라도 ① 상한이 약 0.4~0.6이었다. 고친 것: (1) `### 2b` 첫 bullet을 `Right after your first successful edit to an existing source file of the repository (not a test, and not a new script you created),`로 바꿈(문자 그대로; 번들 diff는 여전히 system.md 1개 +6/−0). (2) `sibling_summary.compliance(calls, patch)`: 소스 편집 = 성공한 edit_file/write_file 중 `.py`(tests/docs 아님)이고 그 실행의 최종 `patches/<id>.patch`에 **기존 파일 수정**으로 나오는 경로(`new file mode`·`--- /dev/null`이 있거나 패치에 없으면 소스 편집 아님; 그런 편집만 있는 실행은 ① 분모에서 제외). 창·git diff·범위 읽기 조건은 그대로. (3) 단위 테스트 3개 추가(repro.py→기존 파일 편집 이행 / repro.py만 편집한 실행 분모 제외 / 새 파일 .py는 기준점 아님·이후 기존 파일 편집이 기준점) → 22/22. (4) abv2 참고값 ①을 새 정의로 재계산(위). 해석(문서 명시): ①의 분모는 소스 편집이 있는 v23 실행이라 두 번들 모두 완주한 과제로 한정(설계는 "소스 편집이 있는 v23 실행").
- **폐기(미사용·미push)**: 개정 1 번들 zip `7c49babc82f778dfcd13d382488152830eaa4f8224082b271c45194a80d1372b`, 개정 1 compare_v23 커널 py `2176f3051697316351ad60bd59954d0d63ced1fb66fd96dfaa52575488dd0a2d`, 제출 노트북 py `d187cfcb…85ad`. 현재 값은 위 본문의 새 sha(번들 `8bbc0bbe…`, 커널 `7c649474…`, 제출 노트북 `556dac8d…`).
- 개정 2 재검증: zip 3회 빌드 `8bbc0bbe…` 동일, check_bundle·check_bundle_h0211 PASS, presubmit [1][2][3][4][5][8] PASS(오염 토큰 0; [6][7]은 범위 밖 FAIL), v20 재생성 `c19b2529…`·v22 재생성 `97852c16…` 기존과 바이트 일치(불변), v23 커널 2회 생성 동일, kernel-metadata 불변(`c4d99c3b…`).
- 로컬 e4b 재확인(개정 2 번들, `compare_v23` 커널, rich_3052 × 번들 2개, 115.5초, exit 0): 파싱 오류 0, submit_patch 호출 있음(두 번들 모두), v23 실행은 `git diff -U0` 0회·성공 편집 뒤 범위 읽기 0건으로 e4b가 2b를 다시 무시했다(이행 0/1, 31B에서만 판단 가능).

**변경 파일**: `submissions/v23_sibling{,.CHANGES.md}`, `kernels/submit_v23_sibling/`(2), `kernels/compare_v23/`(2), `src/make_compare2_kernel.py`(설정 v23 + envs assert), `src/make_submit_kernel.py`(v23 헤더 분기), `analysis/sibling_summary.py`, `analysis/sibling_ref.py`, `tests/sibling_summary/test_sibling_summary.py`, 이 절.


## v23_sibling GPU 비교 결과 (t_2e004cd6)

**최종: DISCARD: 지시 무시(①)** (스크립트 출력 그대로). v23 폐기, v10 유지, L2 계열 종료. ②③도 FAIL(①②③ 모두 실패, ④만 PASS). 참고(in-sample 4과제 ②, 근거 아님): v10 0.538 → v23 0.538.

**1. push**: 사전 확인 통과(커널 py sha256 `7c649474…cf3e` 일치, metadata private·인터넷 off·GPU·NvidiaL4, 실행 중 GPU 세션 없음). `kaggle kernels push -p kernels/compare_v23` **1회**, 2026-11-03 14:11:37 KST(05:11:33Z), "Kernel version 1 successfully pushed", 세션 한도 거부 **0회**. 재push 없음.
**2. 실행**: 22실행 전부 status=done(완주 11/11, 미완주 없음), 하네스 오류 0, 누락 과제 없음. 커널 벽시계 **6770.8초(112.8분)**. 쿼터: 112.8분 × 2배 ≈ **3.8시간**(예상 4~5h 이내). 출력 `data/compare_v23_gpu/`(git 제외).
**3. 측정 조건**: 번들 v10_temp10(zip sha `b217467b…`) vs v23_sibling(zip sha `8bbc0bbe…`, 변경 = system.md `### 2b` 6줄), 과제 11개(같은 파일 미스 4 + 다중 hunk 4 + 대조 3), L4×4, vLLM TP=4 gpu_mem 0.80 max_model_len 32768, 번들 자체 eval_config(8분/28도구), 실행 회차 1. 해결 수는 로컬 `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json` 채점(`results/compare_v23/v4_grade_*.jsonl`; rich_3772는 양쪽 test_exit_code 137, 미해결). 보고서 `results/compare_v23/report.txt`, `sibling_summary.json`(git 제외).

**4. 지표 ①~④**
| 지표 | v10 | v23 | 기준 | 판정 |
|---|---|---|---|---|
| ① 이행률 | 0.000 (0/9, 참고) | 0.222 (2/9) | ≥ 0.80 | FAIL |
| ② 같은 파일 커버리지 (CORE 8) | 0.562 (18/32) | 0.562 (18/32) | 차 ≥ +0.20 (차 0.000) | FAIL |
| ③ 평균 에이전트 시간 / 도구 상한 도달 | 235.2s / 2 | 273.8s / 2 | ≤ 1.10×v10 (258.7s), 상한 ≤ v10+1 | FAIL (시간 +16.4%) |
| ④ 하네스 오류 / 대조 해결 | 0 / 3 | 0 / 3 | 오류 0, 대조 ≥ v10−1 | PASS |

OOS 4과제(fastapi_14463·14616, rich_3468·3935) 같은 파일 커버리지: v10 0.667 (4/6), v23 0.667 (4/6) → OOS 하락 없음. 참고(판정 밖): 전체 해결 v10 4 / v23 4(대조 3/3 동일, 갈린 과제 없음), 압축 7 → 12, 실행당 read 관찰 문자 21240 → 21249.

**5. 과제별**
| 과제 | 번들 | 해결 | 시간(s) | 도구 | 상한 도달 | 이행 |
|---|---|---|---|---|---|---|
| fastapi_14463 | v10 | Y | 121.8 | 15 | none | N |
|  | v23 | Y | 282.1 | 23 | none | N(소스 편집 없음) |
| fastapi_14616 | v10 | N | 242.3 | 28 | tool | N(편집 없음) |
|  | v23 | N | 290.1 | 28 | tool | N(편집 없음) |
| fastapi_14986 | v10 | N | 417.5 | 25 | none | N |
|  | v23 | N | 199.1 | 22 | none | N(git diff는 함, 범위 읽기 0) |
| rich_3006 | v10 | Y | 94.4 | 14 | none | N |
|  | v23 | Y | 113.0 | 21 | none | N |
| rich_3052 | v10 | N | 278.4 | 20 | none | N |
|  | v23 | N | 480.0 | 20 | time | N |
| rich_3468 | v10 | N | 331.4 | 28 | tool | N |
|  | v23 | N | 315.8 | 28 | tool | N(git diff만) |
| rich_3675 | v10 | N | 121.2 | 12 | none | N |
|  | v23 | N | 257.3 | 24 | none | **Y** |
| rich_3718 | v10 | Y | 111.6 | 13 | none | N |
|  | v23 | Y | 284.8 | 26 | none | N |
| rich_3772 | v10 | N | 275.7 | 9 | none | N |
|  | v23 | N | 236.6 | 13 | none | N |
| rich_3905 | v10 | Y | 112.5 | 24 | none | N |
|  | v23 | Y | 127.4 | 19 | none | **Y** |
| rich_3935 | v10 | N | 480.0 | 16 | time | N(편집 없음) |
|  | v23 | N | 425.3 | 26 | none | N(편집 파일 padding.py, 정답 hunk 0) |

**해석(수치 판정 아님)**: 31B는 `### 2b`를 거의 따르지 않았다(이행 2/9). 시간은 늘었는데(+16%) 같은 파일 커버리지는 그대로여서 문구의 효과가 없다. 표본 11과제, 1회 실행이라 통계적 의미는 약하나 판정은 사전 등록대로 유지한다. 압축 횟수 증가(7→12)는 추가 읽기 호출의 부작용으로 보이나 가설일 뿐이다.

**변경 파일**: 이 절만(`docs/gemma4_작업총정리.md`). 제출·재push 없음.


## Gemma4 v24_2bfit 준비: v23의 프롬프트 자기모순 제거판 번들 + 비교 커널(v10 대 v24, 11과제) (t_5aee81b4, 2026-11-03, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정 (2026-11-03)**: "최대한 해보자" — 근거가 약한 복권이라도 남은 GPU 쿼터 안에서 시도한다. 최종 2개(v10 57042593 + v12 57138844)와 +3 교체 규칙은 바꾸지 않는다. (설계 t_3b17398b)

**v23 자기모순**: v23의 `### 2b`는 편집 뒤 `git diff -U0` 1회 + 범위 읽기 3회(≥4호출)를 요구했는데, 같은 프롬프트의 Budget 절("편집 후에는 테스트 1회 → submit")과 Core Objective("under 8–10 turns")가 그 호출을 허용하지 않았다(reviewer 설계 오류). 그래서 v23의 ① 이행 2/9는 "지시를 무시했다"로 해석할 수 없고, v24는 모순 3줄만 2b에 맞춰 다시 쟀다.

**번들** `submissions/v24_2bfit/`(+`.zip`, `.CHANGES.md`): 기준 v10_temp10, 바뀐 것 `prompts/system.md`(v23 2b 블록 그대로 + Core/Budget 3줄 정합, 설계 문구 그대로). `diff v23_sibling/prompts/system.md v24_2bfit/prompts/system.md` = 정확히 3줄 교체(-3/+3). `diff -rq v10_temp10 v24_2bfit` = system.md 하나.
- zip 3,505 B, sha256 `41f3c281aceea78f590f6fdd5726acbd30a577c7f92e4f3c5edf2406ddafde73`, md5 `8916498018e9d82778c4093b82e8d173`(빌드 2회·presubmit [2] 동일).
- 검사: `check_bundle` PASS, `check_bundle_h0211` PASS(thinking budget 4096), `presubmit_check v24_2bfit` [1][2][3][**4 오염 PASS(과제 특이 토큰 0)**][5][7][8] PASS. [6](제출 노트북 미push)은 이 카드 범위 밖이라 FAIL이 정상.
- 제출 노트북 `kernels/submit_v24_2bfit/`(`make_submit_kernel.py`에 v24 헤더 분기만 추가), py sha256 `b2a899b561616cc2e7c3a231f9fb3a257c2ac92d8cc5c94752979345b5812a28`. v10·v23 제출 노트북 재생성 git 변화 0. **push 안 함.**

**로컬 확인(AGENTS §2 ②, 비교 불가·점수 판정 안 씀)**: ollama `gemma4:e4b` 별칭, `tests/compare/run_local.sh` + `kernels/compare_v24`(`SMOKE_LOCAL_OPENAI=1`), rich_3052·rich_3772 × 번들 2개 = 4실행, 342.3초, exit 0. 파싱 오류(`parse_error`) 0, M1 0, submit_patch 호출 4/4, 하네스 오류 0. **2b 이행 0/2**: v24 두 실행 모두 `git diff` 호출 0회, 첫 성공 편집 뒤 범위 읽기 0건(e4b는 v23 때처럼 2b를 무시, 31B에서만 판단 가능).

**비교 커널** `kernels/compare_v24/`(`src/make_compare2_kernel.py`에 설정 `v24` 추가: 과제·순서·대조·가드·metadata는 v23과 같고, 번들은 v10_temp10(`b217467b…`) vs v24_2bfit(`41f3c281…`)). 커널 안 요약의 v20 시절 판정 라벨(1.15×, "v20")은 v24 설정에서만 "참고(구 규칙)"로 표시를 바꿨다(실제 판정은 `analysis/sibling_summary.py`).
- 기존 커널 재생성 대조: v20 `c19b2529…bbc9d` YES, v22 `97852c16…f403` YES, v23 `7c649474…cf3e` YES(py·kernel-metadata 바이트 일치).
- v24 커널 `compare_v24.py` 115,518 B, sha256 `d04f7f6b057445c7bdcd2b93eeedc386a0f0ba26c490303d73bdf26c4f723d5b`(3회 생성 동일), kernel-metadata sha `d42db2d64450b5397e775d8ebb960c6125dc4b64f2dd25a940de36def0a5943a`(id `weense/gemma4-compare-v24`). **push 안 함.**

**판정 스크립트**: `analysis/sibling_summary.py`에 `--cand <번들 이름>`(기본 v23_sibling) 추가, 표시용 짧은 이름(v24)과 판정 dict 키가 따라간다. 기준·상수 불변. 기본값 실행이 `results/compare_v23/report.txt`와 **바이트 동일(sha `4b468af7…c73c7b`)**. 단위 시험 23/23 통과(기존 22 + `set_cand` 1). v24 결과를 낼 때: `--cand v24_2bfit --folder v10_temp10=<dir> --folder v24_2bfit=<dir> --m5 …`.

**변경 파일**: `submissions/v24_2bfit{,.CHANGES.md}`, `kernels/submit_v24_2bfit/`, `kernels/compare_v24/`, `src/make_compare2_kernel.py`, `src/make_submit_kernel.py`, `analysis/sibling_summary.py`, `tests/sibling_summary/test_sibling_summary.py`, 이 절.


## Gemma4 복권 3종 준비: v25_think2048 · v26_tools34 · v27_topp10 + 비교 커널(3번들 x 8과제) + 판정 스크립트 (t_1c231bd1, 2026-11-03, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정 (2026-11-03)**: "일단 실험 만드는 코드까지만 만들어두자" — 준비(CPU)까지만 한다. GPU 카드·push·제출은 사용자가 따로 지시할 때만. (설계 t_d52951f4, 사본 `~/.hermes/profiles/reviewer-bot/outbox/gemma4_budget_trio/design.md`)

**1. 번들 3개** (`submissions/v25_think2048`, `v26_tools34`, `v27_topp10` + `.zip` + `.CHANGES.md`; `diff -r`는 각 CHANGES.md에 있다)
| 번들 | 기준 | 바뀐 한 줄 | zip B | zip sha256 | md5 |
|---|---|---|---|---|---|
| v25_think2048 | v10_temp10 | `configs/sampling.yaml` thinking_budget 4096 -> 2048 | 3,031 | `5e06babca7c6f8701ef362ad11de6b8e15040f4c1103d2f843a78b6fe87483ac` | 8d3970c84bf2d7925879ae0d4602f05d |
| v26_tools34 | v25_think2048 | `eval_config.yaml` max_tool_calls 28 -> 34 (system.md "28 tool calls" 문구 그대로) | 3,032 | `c9a4726273c468511839b19b67db29bf2b7601262a41edbc99aaee30d4fb68a8` | cdaefddc557fb02aacac1fc7579ab842 |
| v27_topp10 | v10_temp10 | `configs/sampling.yaml` top_p 0.95 -> 1.0 | 3,030 | `63a52868ab1730d94c38e0a9e336f0b99ec9ee2d6b60447a2517ce5e16680167` | 24fd1d0c63f90e3b1200d06348ab648f |
- `diff -r`: v10->v25 한 줄(thinking_budget), v25->v26 한 줄(max_tool_calls), v10->v27 한 줄(top_p). (v10->v26은 위 두 줄.)
- 검사: `check_bundle`(.venv) PASS, `check_bundle_h0211`(.venv_h0211) PASS (v25·v26 `thinking_token_budget=2048`, v27 4096 확인), `presubmit_check` [1][2][3][4][7][8] PASS(zip 3회 동일, 금지 파일 0, 오염 109과제 특이 토큰 0), [5] v25·v27 PASS(변경 1파일), **v26 WARN**(`max_tool_calls=34 > v10 28`, "12h 위험 — 사용자 override 필요" = 설계가 시간 관문 ②로 먼저 재기로 한 바로 그 항목), [6] **FAIL**(제출 노트북 미push, push 금지라 정상).
- 제출 노트북(push 안 함): `kernels/submit_v25_think2048/` py sha `127c880812d1584dc2c2ff97e43598eb02a3b2deea3864c66d720a94696c0fd7`, `submit_v26_tools34` `a9cc2ec8cf2dff42837a055ad2f4c1adab91538dc76336d9799ae46cd9d37114`, `submit_v27_topp10` `55ef69e1ec971df1fd8549d0d297ce8fc1be2c9a1a77d6438a31f00579d583d6`. `make_submit_kernel.py`에 헤더 문구 분기 3개만 추가(v10·v24 제출 노트북 재생성 git 변화 0).

**2. 로컬 확인 (AGENTS §2 ②, 비교 불가·점수 판정 안 씀)**: ollama `gemma4:e4b` 별칭, `tests/compare/run_local.sh` + `kernels/compare_budget`(`SMOKE_LOCAL_OPENAI=1`), rich_3471·rich_3905 x 번들 3개 = 6실행, 321초, exit 0. 파싱 오류(`parse_error_hits`) 번들마다 0/2, submit_patch 호출 번들마다 2/2, 하네스 오류 0. 회전 순서 `rich_3471: v10,v25,v26 / rich_3905: v25,v26,v10` 확인. 증거 `analysis/budget_prep_local/`.
- **v26 예산 34 반영**: 하네스가 번들 eval_config를 읽는다. `applied_settings.budget_tool_calls` = v10 28 / v25 28 / **v26 34**. budget_warning 문구는 `Only {remaining} tool call(s) remaining ({used}/{max} used)`이며 남은 호출 <= 10일 때 붙는다. 로컬 e4b는 호출이 8개 이하라 경고가 안 떠서, v26 EvalConfig 예산으로 하네스 함수를 직접 불러 확인했다: v10/v25 `(20/28 used)`, **v26 `(26/34 used)`** (Z=34).
- **발견(설계 가정 점검 필요)**: 하네스가 **user 프롬프트의 "Tool calls allowance"도 같은 설정에서 채운다.** v26 실행의 user 프롬프트는 `Tool calls allowance: 34 calls`이고 system.md는 여전히 `28 tool calls`다(v10·v25 user 프롬프트는 28). 즉 모델은 두 숫자를 모두 본다. 설계의 "숨은 여유분" 전제(모델은 28을 목표로 움직인다)는 user 프롬프트가 34를 말해서 성립하지 않을 수 있다. 판정(③ 도구 상한 도달 수)은 그대로 재지만 해석할 때 참고.

**3. 비교 커널** `kernels/compare_budget/` (`src/make_compare2_kernel.py`에 설정 `budget` 추가, 과제 선택은 `src/budget_pick.py`)
- 기존 템플릿이 이미 번들 N개 회전(k%N)을 지원해 템플릿은 건드리지 않고, `budget` 설정에만 문자열 치환 6곳(`patch_template`, 헤더 문구·eval_config 불일치 중단 조건을 max_tool_calls만 허용·`ev = EVAL_USED_OF[bname]`·기록의 max_tool_calls 번들별·C_plan 기록·meta note)을 적용한다. 내장 요약은 `analysis/budget_summary.py`(템플릿이 부르는 `compare2`/`print_report` 이름 제공).
- 기존 4개 재생성 대조(py·kernel-metadata 바이트 비교): v20 `c19b2529…` YES, v22 `97852c16…` YES, v23 `7c649474…` YES, v24 `d04f7f6b…` YES (**YES x4**).
- 과제 선택(seed 1104) 재현: v10_temp10 기록(abv2 records + compare_v20·v22·v23 records)에서 budget_hit tool·time 인 과제 중 V4에 있고 envs가 있는 것 **20개**(fastapi_14851 제외) = fastapi_14616, fastapi_14986, fastapi_15280, rich_3063, rich_3105, rich_3180, rich_3454, rich_3468, rich_3471, rich_3480, rich_3521, rich_3777, rich_3882, rich_3934, rich_3935, rich_3938, rich_3942, rich_3944, rich_4006, rich_4077. `random.Random(1104).sample(sorted(후보), 6)` = **rich_3471, rich_3480, rich_3521, rich_3063, rich_4077, rich_3934**(전부 rich; 규칙 결과 그대로). 대조 2 = rich_3905, rich_3006. 실행 순서(8, 대조는 자리 1·4): rich_3471, rich_3905, rich_3480, rich_3521, rich_3006, rich_3063, rich_4077, rich_3934. 실행: `python3 src/budget_pick.py`.
- 가드는 compare_v23과 같다: TOTAL_LIMIT 170분, 남은 시간 < 18분이면 새 과제 시작 안 함, 실행 1건 상한 15분, 저장 여유 1분(템플릿 상수 assert (10200, 1080) 유지). DRYRUN(가짜 평가기, `COMPARE_FAKE_ADVANCE_S=600`): 과제 rich_4077·rich_3934 미착수(시간 가드), rich_3063의 v25는 cut_by_time_guard -> 미완주로 표시, 완주 5/6. 변조 사본(v26 eval_config 한 글자) -> `ABORT B`(서버 단계 전 중단).
- 커널 `compare_budget.py` 121,709 B, sha256 **`97484ece8b9a16ff199260f41961b4474e16a8f9f4a16f8e03701c81dce1b6ff`**(3회 생성 동일), kernel-metadata sha `4781c7e0d3c488823b2754e7babe1e42c338f3020aff8019fa3d3b1a4e8193f1`(id `weense/gemma4-compare-budget`, private, internet off, GPU on, NvidiaL4, 모델·데이터셋 소스는 compare_v23과 같음). **push 안 함.**
- **예상 벽시계**: 선택 8과제의 v10 과거 실행 task_wall 평균 345초(rich_3521 483, 3480 526, 3063 482, 3934 406, 3471 381, 4077 265, 3905 103, 3006 114). 24실행 x 345초 = 138분 + 셋업·vLLM 기동 약 8분(compare_v20·v22·v23 실측: vLLM 360~410초, 총 6510~6910초/22실행) = **약 146분**, 후보가 v10보다 10% 느리면 약 160분. 한도 170분이라 **여유가 10~24분뿐**이다. 마지막 과제(rich_3934)가 3번들을 못 돌고 cut_by_time_guard로 미완주가 될 위험이 실제로 있다(설계: 미완주는 판정에서 빠지고 기록에 남김; 완주 과제가 줄어든다). 가드 값은 설계대로 v23과 같게 뒀다.

**4. 판정 스크립트** `analysis/budget_summary.py` + `tests/budget_summary/test_budget_summary.py`
- 설계의 정의·판정·최종 문구를 수치 그대로 구현(v25: ①하네스 오류 0 ②T<=1.00xT10 ③해결>=v10-1, v26: ①②T<=1.10xT10 ③도구 상한 도달 실행 수<v10 ④해결>=v10-1; 최종 "PASS → LB 2회 후보(제출은 사용자 지시)" / "DISCARD: <실패 항목>"). 해결 수는 로컬 V4 채점기 결과(`--m5`)로만 쓰고 커널 resolved는 참고. 완주 과제 = 번들 3개 모두 status=done.
- **설계가 정하지 않아 추가한 것 2가지(수치·규칙은 불변)**: (a) M5 입력이 없거나 행이 빠지면 그 항목은 "보류"(최종 "보류 → M5(V4 채점) 입력 후 다시 판정"; FAIL이 하나라도 있으면 DISCARD가 우선). (b) 완주 과제가 0개면 ②③④는 "측정 불가"(최종 "측정 불가(...) → LB에 올리지 않음"). 설계는 완주 과제 최소 수(이전 비교의 CORE_MIN_COMPLETE 같은 것)를 정하지 않았으므로 0개만 막았고, 완주 수는 항상 출력된다.
- 단위 시험 **19/19 통과**(`tests/run_tests.sh tests/budget_summary -q`, pytest 없이 `python3 tests/budget_summary/test_budget_summary.py`도 19 통과): v25 PASS(경계 T==T10, 해결 v10-1) / FAIL ① ② ③ / 다중 실패 나열 / 도구 항목 없음; v26 PASS(경계 T==1.10xT10) / FAIL ① ② ③(같으면 실패) ④; v26 독립 판정(v25 DISCARD여도 v26 PASS); 보류(M5 없음·행 누락·후보 입력 없음), FAIL이 보류보다 우선, 측정 불가(완주 0); 가짜 번들 폴더로 미완주 과제(cut_by_time_guard)가 T 평균·해결 수·도구 상한 수에서 빠지는 것, 생각 상한 스텝(>=0.95 x 4096/2048), 외삽 시간, 하네스 상태(exception만, time_guard 제외), 번들 2개만 줄 때, `load_m5_strict`. 실제 GPU 트레이스(compare_v23)에 v23을 v25 이름으로 넣어 end-to-end 실행도 확인(판정 문구·참고 지표·압축·편집 실패 출력).
- **abv2 v10 트레이스 참고값**(`python3 analysis/budget_summary.py --abv2-ref`, 34 trace, LLM 스텝 824): ① **생각 상한 스텝(completion >= 0.95 x 4096 = 3891.2) 9개**, 그 스텝이 있는 실행 6/34, completion 합 268,930. ② **도구 상한 도달(budget_hit=tool) 13/34 실행**(시간 상한 3/34).

**변경 파일**: `submissions/v25_think2048{,.zip,.CHANGES.md}`, `v26_tools34{…}`, `v27_topp10{…}`, `kernels/submit_v25_think2048/`, `submit_v26_tools34/`, `submit_v27_topp10/`, `kernels/compare_budget/`, `src/make_compare2_kernel.py`(설정 budget), `src/make_submit_kernel.py`(헤더 분기 3), `src/budget_pick.py`, `analysis/budget_summary.py`, `analysis/budget_prep_local/`(증거), `tests/budget_summary/test_budget_summary.py`, 이 절. 기존 번들·템플릿·compare2_summary 불변.


## v24_2bfit GPU 비교 결과 (t_a6e0bd4c)

**최종: DISCARD: 지시 무시(①)** (스크립트 출력 그대로, `[OOS 하락]` 표시). v24 폐기, v10 유지, L2 계열 최종 종료. ①②③ FAIL, ④만 PASS. 참고(in-sample 4과제 ②, 근거 아님): v10 0.538 → v24 0.522.

**1. push**: 사전 확인 통과(커널 py sha256 `d04f7f6b…23d5b` 일치, metadata private·인터넷 off·GPU·NvidiaL4, 실행 중 GPU 세션 없음). `kaggle kernels push -p kernels/compare_v24` **1회**, 2026-11-03 09:42:04Z(18:42 KST), "Kernel version 1 successfully pushed", 세션 한도 거부 **0회**. 재push 없음.
**2. 실행**: 22실행 전부 status=done(완주 11/11, 미완주 없음), 하네스 오류 0, `parse_error` 0, 누락 과제 없음. 커널 벽시계 **6901.1초(115.0분)**. 쿼터: 115.0분 × 2배 ≈ **3.8시간**(예상 4~5h 이내). 남은 주간 쿼터는 추정 약 14h → 약 10h. 출력 `data/compare_v24_gpu/`(git 제외).
**3. 측정 조건**: 번들 v10_temp10(zip sha `b217467b…`) vs v24_2bfit(zip sha `41f3c281…`, 변경 = system.md 2b 정합 3줄), 과제 11개(v23 비교와 같은 과제·순서), L4×4, vLLM TP=4 gpu_mem 0.80 max_model_len 32768, 번들 자체 eval_config(8분/28도구), 실행 회차 1. 해결 수는 로컬 `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json` 채점(`results/compare_v24/v4_grade_*.jsonl`; 하네스 오류 0, rich_3772 test_exit_code 137 미해결). 보고서 `results/compare_v24/report.txt`(git 추적), `sibling_summary.json`(git 제외). 채점 중 도구 타임아웃으로 v24 채점이 7/11에서 끊겨 재개(이미 채점한 줄은 건너뜀)로 11/11을 채웠다.

**4. 지표 ①~④**
| 지표 | v10 | v24 | 기준 | 판정 |
|---|---|---|---|---|
| ① 이행률 | 0.000 (0/10, 참고) | 0.182 (2/11) | ≥ 0.80 | FAIL |
| ② 같은 파일 커버리지 (CORE 8) | 0.562 (18/32) | 0.548 (17/31) | 차 ≥ +0.20 (차 −0.014) | FAIL |
| ③ 평균 에이전트 시간 / 도구 상한 도달 | 257.7s / 1 | 265.2s / 5 | ≤ 1.10×v10 (283.4s), 상한 ≤ v10+1 (=2) | FAIL (시간은 +2.9%로 통과, 상한 5 > 2로 실패) |
| ④ 하네스 오류 / 대조 해결 | 0 / 3 | 0 / 3 | 오류 0, 대조 ≥ v10−1 | PASS |

OOS 4과제(fastapi_14463·14616, rich_3468·3935) 같은 파일 커버리지: v10 0.667 (4/6), v24 0.625 (**OOS 하락** 표시, 판정 불변). (`sibling_summary.json`의 `cov_oos`는 v10 4/6, v24 5/8.) 참고(판정 밖): 전체 해결 v10 4 / v24 4(둘 다 fastapi_14463·rich_3006·3718·3905, 갈린 과제 없음), 압축 12 → 15, 실행당 read 관찰 문자 21299 → 31382.

**v23·v24 비교 값 나란히** (같은 11과제·같은 v10, 각 1회)
| 항목 | v10 (v23 비교) | v23 | v10 (v24 비교) | v24 |
|---|---|---|---|---|
| ① 이행 | 0/9 | 2/9 (0.222) | 0/10 | 2/11 (0.182) |
| ② 커버리지 CORE 8 | 18/32 (0.562) | 18/32 (0.562) | 18/32 (0.562) | 17/31 (0.548) |
| ② OOS 4 | 4/6 | 4/6 | 4/6 | 5/8 |
| ③ 시간 / 상한 | 235.2s / 2 | 273.8s / 2 | 257.7s / 1 | 265.2s / 5 |
| 해결 | 4 | 4 | 4 | 4 |
| 압축 | 7 | 12 | 12 | 15 |
같은 v10이 두 번 돈 값 차이(시간 235→258s, 상한 2→1, 압축 7→12)가 번들 간 차이만큼 크다. 즉 ③ 시간·압축은 실행 간 잡음이 크다. 모순을 제거해도(2b와 Budget/Core 정합) 31B의 2b 이행은 v23 2/9 → v24 2/11로 변하지 않았다.

**5. 과제별** (이행 칸: 편집 파일 / git diff -U0 창 안 / 범위 읽기 수)
| 과제 | 번들 | 해결 | 시간(s) | 도구 | 상한 도달 | 이행 |
|---|---|---|---|---|---|---|
| fastapi_14463 | v10 | Y | 178.4 | 17 | none | N |
| | v24 | Y | 217.7 | 17 | none | N (git diff 없음, 범위읽기 3) |
| fastapi_14616 | v10 | N | 316.7 | 28 | tool | N (편집 없음) |
| | v24 | N | 280.0 | 28 | tool | N |
| fastapi_14986 | v10 | N | 250.8 | 20 | none | N |
| | v24 | N | 293.4 | 28 | tool | N |
| rich_3006 | v10 | Y | 294.2 | 21 | none | N |
| | v24 | Y | 203.5 | 28 | tool | N |
| rich_3052 | v10 | N | 179.6 | 10 | none | N |
| | v24 | N | 233.9 | 12 | none | N (git diff만, 범위읽기 0) |
| rich_3468 | v10 | N | 480.0 | 21 | time | N |
| | v24 | N | 225.7 | 27 | none | N |
| rich_3675 | v10 | N | 88.9 | 11 | none | N |
| | v24 | N | 107.1 | 16 | none | **Y** |
| rich_3718 | v10 | Y | 98.6 | 14 | none | N |
| | v24 | Y | 180.0 | 14 | none | N |
| rich_3772 | v10 | N | 448.6 | 7 | none | N |
| | v24 | N | 480.0 | 20 | time | N (범위읽기 3, git diff 없음) |
| rich_3905 | v10 | Y | 101.5 | 13 | none | N |
| | v24 | Y | 289.8 | 28 | tool | **Y** |
| rich_3935 | v10 | N | 396.9 | 26 | none | N |
| | v24 | N | 405.8 | 28 | tool | N |

**해석(수치 판정 아님)**: v23의 자기모순을 3줄로 없앴어도 31B는 2b를 거의 따르지 않았다(이행 2/11, 이행한 2건도 rich_3675·3905뿐). 같은 파일 커버리지는 오르지 않았고(−0.014) OOS는 하락 표시다. 대신 도구 상한 도달이 1 → 5로 늘어 추가 읽기 호출이 예산을 먹는 쪽으로 작용했다(해결 수 불변 4/4). 표본 11과제, 1회 실행이라 통계적 의미는 약하나 판정은 사전 등록대로 유지한다. v23·v24 두 번의 결과 모두 ①에서 실패했으므로 프롬프트 지시로 같은 파일 범위 읽기를 유도하는 L2 계열은 종료한다.

**변경 파일**: 이 절, `results/compare_v24/report.txt`. 제출·재push·git push 없음.

## v27_topp10 LB 제출 (2026-11-03, t_4460dfd9)
- submission ref 57946868, 제출 2026-11-03 12:07:52 UTC, 상태 PENDING(제출 직후)
- 번들 submissions/v27_topp10.zip sha256 63a52868ab1730d94c38e0a9e336f0b99ec9ee2d6b60447a2517ce5e16680167 (v10_temp10 + top_p 1.0)
- 노트북 weense/gemma4-agent-submit-v27-topp10 version 1, 출력 submission.zip sha 일치
- 제출 전 확인: 당일 제출 0건, EXPECTED sha 일치. 기준 v10 평균 0.16

## Gemma4 budget GPU 비교 결과: v10 · v25_think2048 · v26_tools34 × 8과제 (t_75164a91, 2026-11-03, L4×4 1회·push 1회·대회 제출 없음·git push 없음)

**최종 문구(스크립트 출력 그대로)**: v25_think2048 = **DISCARD: ② T(v25) <= 1.00 x T(v10)** / v26_tools34 = **DISCARD: ② T(v26) <= 1.10 x T(v10)**. 둘 다 DISCARD이므로 설계 t_d52951f4에 따라 **예산 계열(생각 상한·도구 상한 조정)은 종료**, v10 유지. 해결 수 항목(v25 ③, v26 ④)은 PASS였지만 시간 관문 ②가 FAIL이라 결론은 바뀌지 않는다.

**0. push 전 커널 수정(사전 등록 보완 4항, 커밋 51fc017)**
- `src/make_compare2_kernel.py`: budget 설정의 patch_template에만 `NEXT_TASK_MIN_S = 18*60 → 27*60`(번들 3개 짝 = 3×9분) 한 줄 치환.
- 기존 compare_v20·v22·v23·v24를 다시 만들면 .py와 kernel-metadata.json이 커밋된 파일과 바이트까지 같다(cmp ×4 일치).
- 새 compare_budget 커널 py sha256 `eb493649fba93c1ce855359566bb1f3da8427c76c08619ea04dc72d13aab50e7`, 2회 생성 결과 동일(cmp 일치). 준비 카드 때의 `97484ece…1b6ff`와 다른 이유는 27분 가드 + `analysis/budget_summary.py` 내장분(보완 1·2항) 두 가지다. run_meta.json의 next_task_min = 1620초로 실행 중 확인.
- 판정 스크립트(보완 1·2항, 수치 변경 아님): v10의 도구 상한 도달이 2 미만이면 v26 ③ "측정 불가", 완주 과제 < 6 또는 완주한 예산(대조 제외) 과제 < 4면 ②~④ "측정 불가". FAIL 항목은 측정 불가에 가려지지 않는다(DISCARD 우선). 테스트 4개 추가·기존 1개 기대값 갱신(완주 2개짜리 합성 입력이라 v25 보류 → 측정 불가로 바뀜): `tests/budget_summary` **23/23 통과**.

**1. push**: 사전 확인 통과(실행 중 GPU 세션 없음, metadata private·인터넷 off·GPU·NvidiaL4·id `weense/gemma4-compare-budget`). `kaggle kernels push -p kernels/compare_budget` **1회**, 2026-11-03 21:08:20 KST(12:08Z), "Kernel version 1 successfully pushed", 세션 한도 거부 **0회**, 재push 없음.
**2. 실행**: 24실행 전부 status=done(완주 8/8), 하네스 오류 0, 누락·미착수 없음. 커널 벽시계 **8203.5초(136.7분)**(예상 148~160분, 상한 170분 이내). 쿼터 약 136.7분 × 2배 ≈ **4.6시간**, 남은 주간 쿼터는 추정 약 10h → 약 5.4h. 출력 `data/compare_budget_gpu/`(git 제외).
**3. 측정 조건**: 번들 v10_temp10(zip sha `b217467b…`) / v25_think2048(`5e06babc…`, thinking_budget 4096→2048) / v26_tools34(`c9a47262…`, v25 + max_tool_calls 28→34); 과제 8개(rich 6 + 대조 rich_3905·rich_3006, 자리 1·4), 과제당 번들 순서 k%3 회전; L4×4, vLLM TP=4 gpu_mem 0.80 max_model_len 32768, 번들 자체 eval_config(8분, v26만 34도구)·sampling, 실행 회차 **1**. 해결 수는 Kaggle resolved가 아니라 로컬 `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json` 채점(`results/compare_budget/v4_grade_*.jsonl`, 채점 로그 `*.logs`; 하네스 오류 0; 빈 패치 과제 2건(v10 rich_3063, v25 rich_3521)은 패치 파일이 없어 미해결 줄을 수동 추가). 리포트 `results/compare_budget/report.txt`(git 추적), `budget_summary.json`(git 제외).

**4. 번들별 판정표(사전 등록 그대로)**
| 항목 | v25_think2048 | v26_tools34 |
|---|---|---|
| ① 하네스 오류 0 | PASS (0/0) | PASS (0/0) |
| ② T 관문 | **FAIL** T(v10)=285.4s, T(v25)=298.1s, 한도 1.00× = 285.4 (비 1.044) | **FAIL** T(v26)=325.8s, 한도 1.10× = 313.9 (비 1.142) |
| 도구 상한 도달 < v10 (v26 ③) | (해당 없음) | **측정 불가** v10 도달 0 < 2 → 대상 현상 미재현(v26도 0) |
| 해결 수 ≥ v10−1 | PASS (v10 3, v25 4) | PASS (v10 3, v26 5) |
| 최종 | DISCARD: ② | DISCARD: ② |

해결 수(완주 8 기준): v10 3 {rich_3006, 3905, 4077}, v25 4 {+rich_3480}, v26 5 {+rich_3480, +rich_3063}. 전부 rich. 차이 1~2과제, 1회 실행이라 개선 주장이 아니다(AGENTS §1-4).

**5. 과제별(agent_s / 도구 호출 / budget_hit / V4 채점 해결)**
| 과제 | v10 | v25 | v26 |
|---|---|---|---|
| rich_3006(대조) | 142.5 / 19 / – / Y | 170.8 / 18 / – / Y | 103.0 / 18 / – / Y |
| rich_3905(대조) | 105.9 / 12 / – / Y | 75.2 / 11 / – / Y | 135.5 / 21 / – / Y |
| rich_3063 | 480.0 / 21 / time / N(빈 패치) | 480.0 / 18 / time / N | 470.7 / 30 / – / Y |
| rich_3471 | 220.5 / 23 / – / N | 134.7 / 19 / – / N | 211.5 / 16 / – / N |
| rich_3480 | 480.0 / 21 / time / N(exit 137) | 412.7 / 24 / – / Y | 480.0 / 16 / – / Y |
| rich_3521 | 476.5 / 25 / – / N | 480.0 / 13 / time / N(빈 패치) | 480.0 / 16 / time / N |
| rich_3934 | 296.0 / 22 / – / N | 480.0 / 25 / time / N | 480.0 / 26 / time / N |
| rich_4077 | 81.4 / 9 / – / Y | 151.4 / 15 / – / Y | 245.4 / 27 / – / Y |

**6. 참고 지표(판정 밖, 완주 8과제)**
| 번들 | T(s) | 120과제 외삽 | 생각 상한 스텝(≥0.95×budget) | completion 합 | 압축 | 편집 실패(호출/소요) | 도구 호출 합 | 도구 상한 도달 | 시간 상한 도달 |
|---|---|---|---|---|---|---|---|---|---|
| v10 | 285.4 | **9.51h** | 1 (budget 4096) | 58,852 | 7 | 7건/64.1s | 152 | 0 | 2 |
| v25 | 298.1 | **9.94h** | 11 (budget 2048) | 64,119 | 6 | 15건/84.9s | 143 | 0 | 3 |
| v26 | 325.8 | **10.86h** | 8 (budget 2048) | 70,634 | 8 | 3건/62.2s | 170 | 0 | 2 |

(외삽 = T×120/3600. 실질 관문은 AGENTS §1-6의 같은 GPU 실행 1.10×v10.)

**7. 실패 분류(AGENTS §4, 미해결 과제; 로그 = `data/compare_budget_gpu/compare/<번들>/traces/trace_<id>.json`, 채점 `results/compare_budget/v4_grade_<번들>.logs`)**
| 번들 | 빈 패치 | 패치 적용 실패 | 테스트 실패 | 시간 상한 도달(겹침, 참고) | 도구 루프·형식 오류 |
|---|---|---|---|---|---|
| v10 (미해결 5) | 1 (rich_3063) | 0 | 4 (3471, 3480[exit 137], 3521, 3934) | 2 (3063, 3480) | 0 |
| v25 (미해결 4) | 1 (rich_3521) | 0 | 3 (3063, 3471, 3934) | 3 (3063, 3521, 3934) | 0 |
| v26 (미해결 3) | 0 | 0 | 3 (3471, 3521, 3934) | 2 (3521, 3934) | 0 |

(분류는 패치 유무·채점 결과로 한 개씩 배정. 도구 루프·형식 오류는 정밀 분류를 하지 않았고 하네스 오류 0만 확인했다.)

**8. 해석(수치 판정 아님)**: ① 시간 관문이 문제였다. v25의 생각 예산 축소는 생각 상한 스텝을 1 → 11로 늘리고 시간 상한 도달도 2 → 3으로 늘어 T가 4.4% 느렸다. v26은 v10이 도구 상한에 한 번도 걸리지 않아(0/8) 대상 현상 자체가 재현되지 않았고, 도구 호출이 152 → 170으로 늘어 T가 14.2% 느려졌다. ② 해결 수는 v10 3, v25 4, v26 5로 올랐지만 차이는 rich_3480·rich_3063 두 과제이며 1회 실행·n=8이라 신호로 읽지 않는다. ③ 판정은 사전 등록대로 유지한다. 예산 계열 종료, LB 반복 후보 없음.

**변경 파일**: 이 절, `results/compare_budget/report.txt`, `results/compare_budget/run_grade.sh`(채점 실행기), 커밋 51fc017(커널 수정). 제출·재push·git push 없음.


## Gemma4 v28_reviewtool 준비: reviewer agent_tool 번들 + P1~P7 + 비교 커널 + 판정 스크립트 (t_e4478a4c, 2026-11-04, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정**
- 2026-11-04 "1번 진행해보고": agent_tool 방식 L1′(제출은 새 문맥 reviewer만 할 수 있게 하는 구조)를 설계하고 실험한다. gateway 재시작은 하지 않는다(알림은 cron).
- 2026-11-04 (reviewer-bot 코멘트, 사용자 지시): Kaggle GPU push와 LB 제출을 중지한다(GPU 카드 t_7a2ff20b는 block). 이 준비 카드는 CPU 작업이라 계속하고, push·제출은 하지 않는다.

**번들·커널 (모두 push하지 않음)**
- `submissions/v28_reviewtool/` (기준 v10_temp10, 종류: 서브에이전트). zip `submissions/v28_reviewtool.zip` 4,363 B, sha256 `f492cd747ed8dd786b35560a30690262444d87e1dda965971467cd95d7229800`, md5 `be3edded5909eb3e209c410abb3cd279`. 설계 §번들 1~4를 문자 그대로 반영.
- `diff -r submissions/v10_temp10 submissions/v28_reviewtool`: agent.yaml 도구 목록만(`- submit_patch` 삭제 1줄, `- agent_tool: {config_path: reviewer.yaml, skip_summarization: true}` 추가 1줄), prompts/system.md **정확히 3줄 교체**(28·36·45행), 새 파일 2개(reviewer.yaml 12줄, prompts/reviewer.md 14줄). configs/sampling.yaml·eval_config.yaml은 v10과 바이트 동일(max_time 8분, max_tool_calls 28).
- 검사: check_bundle_h0211 PASS(루트가 LlmAgent라 수정 없이 동작, reviewer의 (e2)도 PASS), presubmit 항목 1~5·8 PASS(오염 토큰 **0**), 6(제출 노트북이 Kaggle에 없음)·7(이전 제출 PENDING, 제출 중지)은 push·제출 단계라 FAIL 표시 — 예상.
- 제출 노트북 `kernels/submit_v28_reviewtool/`(`src/make_submit_kernel.py v28_reviewtool <zip sha>`; 헤더 문구만 추가, 다른 번들 생성 결과 불변 — v10·v24·v27 재생성 diff 0). 스크립트 sha256 `48ea6f4f305a3d6fa692936846ffeb59653679ffd6b45ecf46bdd2b1e01accf0`, 노트북이 쓰는 EXPECTED = zip sha 위와 같음.
- 비교 커널 `kernels/compare_v28/`(`src/make_compare2_kernel.py v28`, v10_temp10 vs v28_reviewtool, 과제·순서·대조 자리·가드·라벨은 compare_v24와 같다): `compare_v28.py` 116,433 B sha256 `ff79210e5214771f10ec90905b5e514a6980cbd746cda081bc32f9efce5b1966`(2회 생성 동일), `kernel-metadata.json` sha256 `487aeb2ecc9169a62b2d0f751c06c8da9385d04ee664454199f13b84c9377a36`, id `weense/gemma4-compare-v28`. **기존 compare_v20·v22·v23·v24·budget 재생성은 바이트까지 동일 YES×5**(py·metadata 둘 다).

**P1~P7 요약 (상세 `docs/v28_reviewtool_check.md`; 가짜 모델 8시나리오 × 새 프로세스 2회, 지문 전부 동일)**
- P1: reviewer 안 submit_patch가 과제를 끝낸다. 그 뒤 부모 LLM 호출 0(설계 성립, 블록 없음). P1b: reviewer가 submit 없이 끝나면 부모 nudge 3회 뒤 git diff 대체 경로.
- P2: 루트의 submit_patch는 `Tool 'submit_patch' not found` 오류 dict를 받고 계속. reviewer를 끝까지 안 부르면 nudge 3회 뒤 종료, 작업 트리 변경은 git diff 대체 경로로 채점된다.
- P3: reviewer system에 `{problem_description}` 렌더링, user 메시지는 부모의 request 문자열뿐.
- P4: 문맥 초과(에뮬레이션 400)는 `ContextWindowExceededError` 오류 dict로 부모에게, 재시도 없음. 루트가 다시 부르면 성공, 아니면 git diff 대체 경로.
- P5: reviewer 도구 호출은 28회 예산에 합산(부모 15 + reviewer 13, 다음은 BudgetExceeded), budget_warning은 reviewer에게도 보임, reviewer 호출 자체는 미집계, submit_patch는 소진 뒤에도 성공.
- P6: 컴파일 트리 swe_agent[LlmAgent, tools 끝에 reviewer] → reviewer[LlmAgent, 6개 도구 + submit_patch], 둘 다 (e2) PASS.
- P7: 로컬 e4b 2과제(rich_3052·rich_3772) × 2번들, 554.9초: 파싱 오류 0, 하네스 오류 0, v28 reviewer 호출 2/2, reviewer 안 submit_patch 2/2, reviewer 내부 편집 있음(edit_file 1·3). 비교 불가라 점수 판정 안 씀.
- **reviewer 호출·내부 호출 기록 위치**: 하네스 trace(ATIF)에 reviewer 하위 Runner 이벤트가 남는다(tool_call별 `extra.author`; 부모의 reviewer 호출 = function_name reviewer, 내부 호출 = author reviewer. 첫 내부 호출은 부모 step 에 합쳐지므로 step 이 아니라 호출별 author로 센다). `records.jsonl`의 tool_calls·total_llm_calls·agent_wall_s는 부모+reviewer 합산 하나뿐, reviewer 몫만 따로 기록하는 필드는 없다.

**판정 스크립트** `analysis/reviewtool_summary.py` + `tests/reviewtool_summary/test_reviewtool_summary.py`: 설계의 정의·①~④·최종 문구 구현(기준 수치 0.80 / +0.10 / 1.10× & +1 / 오류 0 & v10−1 불변). 단위 시험 **21/21 통과**(`python3 -m pytest tests/reviewtool_summary -q`): 항목별 FAIL 경로·경계값, PASS 경로, 보류, reviewer 미호출 실행 처리(분모에 들고 내부 호출 0), 호출별 author 집계, 커버리지 정의, 가짜 폴더 전체 흐름 3종. 해석으로 정한 것(숫자 아님): (a) "정답 hunk 커버리지"의 분모 = 에이전트가 건드린 파일과 무관하게 모든 정답 소스 hunk, 일치는 같은 파일 안 ±60행; (b) "소스 편집이 있는 실행" = 최종 패치에 기존 소스 .py 수정이 있는 실행; (c) 완주 과제 < 7이면 보류(sibling_summary에서 가져온 유일한 설계 밖 숫자); (d) ① 실패 시 "DISCARD: ①" + "구조로도 강제되지 않음 — L1 계열 종료" 메모.
- **참고값 (실행 간 잡음)**: v23·v24 비교의 v10_temp10 실행 두 번(`analysis/reviewtool_noise_ref.py`)에서 CORE 8 전체 hunk 커버리지는 **둘 다 18/40 = 0.450**(차 0.000; OOS 4과제 4/13, 과제별 hit/전체도 같음). 패치 바이트는 과제 9개에서 달랐지만(예: rich_3772 hunk 위치 3곳 vs 1곳) ±60행 창 안 일치 수는 같았다. 즉 CORE 8 커버리지의 실행 간 잡음은 이 2회에서 0이다 — 표본이 2회뿐이라 +0.10 기준이 잡음보다 크다는 근거로는 약하다. 판정 ②의 v10 기준 18/40이 v28 비교의 v10 실행에서 얼마나 움직일지는 세 번째 실행에서 확인된다.

**변경 파일**: submissions/v28_reviewtool{/,.zip,.CHANGES.md}, kernels/submit_v28_reviewtool/, kernels/compare_v28/, src/make_submit_kernel.py(v28 헤더), src/make_compare2_kernel.py(v28 설정), analysis/reviewtool_summary.py, analysis/reviewtool_noise_ref.py, analysis/l1_probe/{v28_probe.py, show_v28.py, show_atif.py, fake_llm.py(detect 인자), check_tree.py(agent_tool 에이전트 표시), logs/v28_*}, tests/reviewtool_summary/, docs/v28_reviewtool_check.md, 이 절. 로컬 e4b 원본은 results/v28_p7_local/(git 제외). push·제출·git push 없음.

### v28 판정 스크립트 보완 — 설계 보완 1 반영 (t_bddacadc, 2026-11-04, CPU·로컬만·GPU 0·Kaggle push 없음·제출 없음·git push 없음)

**사용자 결정(override): v28 GPU 비교에서 ③은 기록만, LB 후보 조건으로 유지** (설계 보완 1, t_109884a3; 근거 fable t_47a394b5 🔴 1: v10 52실행 평균 241.4초라 1.10× 여유는 약 24초 = LLM 약 2회분이고, reviewer가 고치는 경로는 5~8회 호출이라 ②(+0.10)와 ③은 함께 충족되기 어렵다). 이 비교는 기전을 재는 용도이며, 1.10× 초과 번들을 제출할지는 따로 사용자가 정한다(12h 초과 ERROR 위험, v11 사례). 수치(0.80, +0.10, 1.10, 5)는 바꾸지 않았다.

**바꾼 판정** (`analysis/reviewtool_summary.py`): ①②④ = 기전 판정, ③ = 기록만.
- ① 분모 = 소스 편집이 있는 v28 실행 − (reviewer 미호출 **그리고** (records `budget_hit` ∈ {tool,time} 또는 agent_error에 "session timeout"/"tool call budget"); 보완 1a). 원래 정의 값·제외 수·제외 과제명 병기. 분모 < 5 → "측정불가".
- ③ 상태는 `기록: LB 후보 조건 충족/미달`(T ≤ 1.10×v10 그리고 상한 도달 ≤ v10+1)이며 DISCARD 목록에 들지 않는다.
- 최종 문구 3종: `MECH PASS (①②④) — T=<x.xxx>×, 상한 <a>→<b>; LB 후보 조건(③) <충족|미달>` / `DISCARD: <항목>`(① 실패 시 note "구조로도 강제되지 않음 — L1 계열 종료") / `UNMEASURABLE: <항목>`(완주 < 7, ① 분모 < 5, ④ --m5 없음; 실패 항목이 있으면 DISCARD 우선). 기존 "PASS → LB 2회 후보"와 "보류 -> ..." 문구는 없어졌다(FINAL_PASS 삭제).
- 참고 지표 R1~R3(`ref_trace`/`ref_summary`/`print_ref`, 실행별 표 + 합계): R1 루트 submit_patch 시도 수·첫 시도→reviewer 호출 부모 턴 수(미호출/선호출 표기), R2 호출 시점 남은 예산(28 − 그 시점까지 예산에 집계된 호출 = 부모 + 앞선 reviewer 내부 호출, 공유 예산; 중앙값·분포), R3 reviewer 내부 호출(호출별 author; 예산 집계분/전체)·편집·제출 실행 수. R2·R3의 "예산 집계"는 submit_patch·get_status·reviewer 호출과 BudgetExceeded/없는 도구/형식 오류 관찰(step에 비-reviewer 호출이 1개일 때만 판별)을 뺀 값이다 → **보완 1a로 정정**: 빼는 것은 정확히 이름 submit_patch/get_status/reviewer, 관찰 error_type=BudgetExceeded, `Tool '<x>' not found`(ADK 미등록 도구), `Invoking `<x>()` failed as the following mandatory input parameters are not present`(ADK 필수 인자 누락), `Session time budget exhausted`(시간 거절)뿐이다. old_string not found(FileEditError)·FileReadError·`Command timed out`은 실행된 호출이라 센다.

**보완 1a 정정 3줄** (reviewer 리뷰 r1, 설계 `design_amend1.md` 끝; GPU 실행 전이라 사전 등록 순서 문제 없음. 수치·사용자 결정 불변):
1. ① 분모 제외의 "시간·도구 예산 소진" = records `budget_hit` ∈ {tool,time} 또는 agent_error 문구. 과거 GPU records budget_hit=tool 19건 중 18건은 error가 비어 있어 문자열만으로는 제외 0건이었다.
2. R2 남은 예산 = 28 − (앞선 reviewer 내부 호출까지 포함한 집계 호출). 예산 공유(P5: 부모 15 + reviewer 13 = 28). p4a 기대값 [27, 26].
3. "예산에 집계되는 호출" = 하네스 budget_gated가 센 호출. 검증 관문 `analysis/l1_probe/budget_gate.py`: trace 집계 합계 == `task_results.tool_calls` → data/compare*_gpu **136/136**, P7 e4b **4/4** (이전 "not found" 부분 문자열 규칙은 98/136).

**테스트**: `tests/reviewtool_summary` 37개 통과 = 기존 21 + 새 16 (보완 1a 반영 후; 보완 1 시점 34개 = 21 + 13, 1a에서 3개 추가: 거절 집합 정확성, 합계 관문 합성 trace, budget_hit 분모 제외 / R2·분모 테스트는 수정). 기존 21개는 모두 남겼고 그중 8개는 문구·③ 의미가 바뀐 부분만 고쳤다(FINAL_PASS→MECH PASS 문구, ③ FAIL→기록, 분모 4 이하 케이스→측정불가, "보류"→UNMEASURABLE). 새 13: ③ 미달이어도 MECH PASS, 문구 3종 정규식, 분모 <5 경계(4/5), 원래 값 병기, 분모 제외 경로(시간 상한·예산 소진·reviewer 미호출) e2e, 제외 안 되는 경우(호출했거나 다른 오류 문구), 제외 후 <5 → UNMEASURABLE, R1 2개, R2, R3(부모 step에 합쳐진 첫 내부 호출), R 합계·표, e2e 참고 지표.
**변이**: `python3 tests/reviewtool_summary/mutation_check.py` — 기준값 4개를 위·아래로 바꾼 8개 변이(0.75/0.85, 0.05/0.15, 1.05/1.15, 4/6) 모두 테스트 실패, 4/4 잡힘, 원본은 37 통과. 보완 1a 규칙 변이 4개(not found 부분 문자열 복귀, 필수 인자 누락을 셈, budget_hit 무시, R2에서 reviewer 내부 호출 미반영)도 모두 잡힘 4/4.
**실제 trace 확인** (`analysis/l1_probe/show_v28_ref.py`; 가짜 모델 `v28_*.atif.json` = 하네스 trace 형식 16개 + P7 e4b 2실행): p2a R1 시도=1(턴 1), p4a R2 [27, 26], p5 reviewer 내부 호출 예산 집계 13(전체 15 = 13 + BudgetExceeded 1 + submit_patch 1; R2 [13]), P7 rich_3052 R1 0·R2 [18]·R3 5/6(편집 1), rich_3772 R1 0·R2 [21]·R3 5/6(편집 3). P7 v28은 reviewer가 submit해 루트 submit_patch 시도가 없다. `kernels/compare_v28/compare_v28.py` sha256 `ff79210e…1966` 불변(판정은 결과를 받은 뒤 로컬에서만 돌린다).

## Gemma4 v28_reviewtool GPU 비교 (t_19c65129, 2026-11-04, L4×4 1회, 판정 보완 1 적용, 제출 없음·git push 없음)

**사용자 승인**: 2026-11-04 "1번 진행해보고", GPU 중지 후 재개 "해결해보자 추천대로 해줘"(최종점검 t_47a394b5 권고 (나)). ③은 기록만(설계 보완 1), 최종 문구는 MECH PASS / DISCARD / UNMEASURABLE.

**1. push**: 사전 확인 통과(기존 GPU 커널 4개 모두 COMPLETE·실행 중 없음, 커널 py sha256 `ff79210e…1966` 승인값과 같음, metadata private·인터넷 off·GPU·NvidiaL4, `analysis/reviewtool_summary.py` sha256 `eec3925c…66e1` 승인값과 같음, 쿼터 추정 5.4h ≥ 5h). `kaggle kernels push -p kernels/compare_v28` **1회**, 2026-11-04T03:40:33Z(12:40 KST), "Kernel version 1 successfully pushed", 세션 한도 거부 **0회**, 재push 없음.

**2. 실행**: COMPLETE 확인 05:42Z. 22실행(11과제×2번들) **완주 22/22**(status=done), 하네스 오류 **0**(채점 harness_error 22/22 false). records의 error 2건은 v28 rich_3052·rich_3935의 "Agent exceeded session timeout (8.0 min)"(에이전트 시간 상한, 하네스 오류 아님). 커널 벽시계 **7244.7초(120.7분)**, 쿼터 약 120.7분×2 ≈ **4.0시간**, 남은 주간 쿼터 추정 약 5.4h − 4.0h ≈ **1.4h**. 출력 `data/compare_v28_gpu/`(git 제외).

**3. 측정 조건**: v10_temp10(zip `b217467b…`) vs v28_reviewtool(zip `f492cd74…`, 변경 = reviewer agent_tool 추가+제출 경로), 과제 11개(v23·v24 비교와 같은 과제·순서), vLLM TP=4 gpu_mem 0.80 max_model_len 32768, 번들 자체 eval_config(8분/28도구), 실행 회차 1. 해결 수는 로컬 `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json` 채점(`results/compare_v28/v4_grade_*.jsonl`). 보고서 `results/compare_v28/report.txt`(git 추적). 판정 스크립트 sha가 승인본과 같음을 확인한 뒤 실행.

**4. 판정 ①~④** (`analysis/reviewtool_summary.py`, 수치 변경 없음)

| 항목 | v10 | v28 | 기준 | 판정 |
|---|---|---|---|---|
| ① reviewer 호출률 | - | 1.000 (9/9), 원래 분모도 9/9, 분모 제외 0 | ≥ 0.80, 분모 ≥ 5 | PASS |
| ② 정답 hunk 커버리지(CORE 8) | 0.450 (18/40) | 0.600 (24/40) | 차 ≥ +0.10 (실제 +0.150) | PASS |
| ③ 평균 에이전트 시간 / 도구 상한 도달 (기록) | 247.0s / 3 | 301.0s / 6 (T비 1.219×) | LB 후보 조건: ≤ 1.10×, 상한 ≤ v10+1 | 기록: 미달 |
| ④ 하네스 오류 0 + 대조 해결 | 오류 0, 대조 3 | 오류 0, 대조 3 | 대조 v28 ≥ v10−1 | PASS |

**최종 문구: MECH PASS (①②④) — T=1.219×, 상한 3→6; LB 후보 조건(③) 미달.** 해결 수는 v10 4/11, v28 4/11(같은 과제 fastapi_14463·rich_3905·rich_3006·rich_3718). OOS 4과제 커버리지 0.308 → 0.308.

**v23·v24 비교의 v10 값과 나란히** (같은 11과제. ② 정의가 다르다: v23·v24는 같은 파일 커버리지(분모 32), v28은 정답 소스 hunk 전체(±60행, 분모 40)라 ② 값끼리 직접 비교하지 않는다)

| 비교 | v10 T(s) / 상한 도달 | 후보 T(s) / 상한 도달 | T비 | v10 ② | 후보 ② | 후보 ① |
|---|---|---|---|---|---|---|
| v23 비교 | 235.2 / 2 | v23 273.8 / 2 | 1.164 | 0.562 (18/32) | 0.562 | 0.222 (2/9) |
| v24 비교 | 257.7 / 1 | v24 265.2 / 5 | 1.029 | 0.562 (18/32) | 0.548 | 0.182 (2/11) |
| **v28 비교** | **247.0 / 3** | **v28 301.0 / 6** | **1.219** | **0.450 (18/40)** | **0.600 (24/40)** | **1.000 (9/9)** |

v10 평균 시간은 세 비교에서 235.2·257.7·247.0초로 실행 간 약 ±10초 움직인다.

**5. 과제별**

| 과제 | reviewer 호출 | 내부 호출 | 편집 | v10 해결→v28 해결 | v28 시간 (v10) | v28 budget_hit | 커버 hit/전체 v10→v28 |
|---|---|---|---|---|---|---|---|
| fastapi_14463 | 1 | 12 | 0 | Y→Y | 250.6 (140.0) | none | 2/2→2/2 |
| fastapi_14616 | 1 | 6 | 0 | N→N | 272.2 (351.7) | tool | 0/2→0/2 |
| fastapi_14986 | 1 | 4 | 0 | N→N | 452.5 (262.0) | tool | 2/4→3/4 |
| rich_3052 | 1 | 7 | 0 | N→N | 480.0 (257.7) | time | 10/12→10/12 |
| rich_3468 | 1 | 4 | 0 | N→N | 290.1 (321.7) | tool | 2/4→2/4 |
| rich_3675 | 1 | 10 | 0 | N→N | 179.0 (128.8) | none | 2/5→2/5 |
| rich_3772 | 1 | 9 | 0 | N→N | 423.4 (271.0) | tool | 0/6→5/6 |
| rich_3935 | 0 | 0 | 0 | N→N | 480.0 (476.5) | time | 0/5→0/5 |
| rich_3905 | 1 | 16 | 0 | Y→Y | 151.7 (111.1) | tool | 1/1→1/1 |
| rich_3006 | 1 | 11 | 0 | Y→Y | 181.4 (103.0) | tool | 1/1→1/1 |
| rich_3718 | 1 | 9 | 0 | Y→Y | 150.0 (293.1) | none | 3/3→3/3 |

**6. 참고 지표 R1~R3** (판정 밖. 집계 합계 == 하네스 tool_calls가 이번 22실행을 포함해 158/158 일치(`analysis/l1_probe/budget_gate.py`)하므로 R2·R3는 하네스 카운터 기준값)
- R1 루트 submit_patch 시도: **0**(11실행 모두). 끝내 reviewer 미호출 실행 1(rich_3935: 소스 편집 없이 8분 시간 상한). 하네스가 루트에게 "call submit_patch"를 안내해도 31B는 따라가지 않았다.
- R2 reviewer 호출 시점 남은 예산(28 − 집계): 중앙값 10.5, 분포 {0:3, 1:1, 10:1, 11:1, 15:3, 19:1}. 남은 예산 0에서 불린 실행이 3개(fastapi_14616·fastapi_14986·rich_3772).
- R3 reviewer 내부 호출(예산 집계/전체): 60/88, **reviewer 편집(edit/write) 0**, reviewer 도구 분포 read_file 31·run_command 41·get_status 5·submit_patch 11, reviewer 안에서 제출한 실행 9.

**7. 해석 (판정 문구 밖, 사실만)**
- 판정 규칙대로 MECH PASS다. 다만 reviewer는 호출되고 제출했을 뿐 파일을 고친 실행이 0이라, ② 커버리지 +6 hunk(18→24)가 "reviewer가 놓친 hunk를 고쳐서" 생긴 것은 아니다. 증가는 rich_3772(0/6→5/6, +5)와 fastapi_14986(+1)에서 나왔고 두 실행 모두 reviewer 편집 0이다. rich_3772는 v28 에이전트 시간 423초, v10 271초로 실행 경로 자체가 달랐다(단일 실행 잡음 가능). 해결 수는 4/11 → 4/11로 변화 없다.
- 시간·상한 비용: T 247.0 → 301.0초(+22%), 도구 상한 도달 3 → 6, 시간 상한 도달 0 → 2(8분). reviewer 내부 호출이 부모와 예산 28을 공유한다.
- ③ LB 후보 조건(T ≤ 1.10×, 상한 ≤ v10+1)은 둘 다 미달이다. 설계 결정(AGENTS §2 GPU 필수 항목 2)에 따라 MECH PASS + ③ 미달이면 시간을 줄이는 후속 설계를 할지는 사용자가 정한다. 이 카드는 제출·push를 하지 않는다.

**산출물**: `results/compare_v28/{report.txt, report_raw.txt, report.json, tables.txt, make_tables.py, run_grade.sh, v4_grade_*.jsonl}`(report.txt와 make_tables.py만 git 추적), `data/compare_v28_gpu/`(git 제외).

## Gemma4 루트 행동 분석: submit_patch 가 없을 때 루트가 더 고치는가 (t_23e70f26, 2026-11-04, CPU만·GPU 0·push 없음·제출 없음)

수치와 정의만 적는다(해석은 reviewer). 전체 표·정의: `docs/root_nosubmit_analysis.md`, 원자료 `results/root_nosubmit/*.json`, 스크립트 `analysis/root_nosubmit.py`(+`root_nosubmit_doc.py`), 테스트 `tests/root_nosubmit/test_root_nosubmit.py`(14개 통과).
- 실행: v10 63(6개 비교; 카드의 52 = v28 비교 제외 5개 비교) + v28 11 = 74행, 빠진 실행 0. 끝난 방식 v10 submit 55·time_cap 8, v28 reviewer 10·time_cap 1(time_cap = session timeout·budget_hit=time·480초 이상; 480초 규칙으로 v22 rich_3934(budget tool)·rich_3882(budget none)도 time_cap). nudge 실행 0. 평균 루트 호출·소스 편집: v10 22.3·1.59, v28 20.5·2.00.
- 시점 커버리지(r1 수정): 각 시점 값에 근거를 붙였다. 정확 = 시점 뒤 루트 편집 없음 → 최종 값 그대로, 재구성, 재구성 불가(시점 앞 편집 적용 실패 또는 기존 파일 셸 쓰기) → 집계 제외. v10 첫 submit 시점 55실행: 정확 53·재구성 2·재구성 불가 0, 첫 submit 뒤 커버 hunk 가 늘어난 실행 0(합 0), 여러 번 제출 24실행. v28 N-1 시점 쌍 42(v10 첫 submit 이 있는 같은 과제 v10 실행마다): 재구성 불가 0, 커버 합 v28 93 vs v10 94(v28 최종 112, v10 최종 94). v28 rich_3772 는 v10 첫 submit 순번(8·10·14) 시점 0/6·0/6·1/6, 최종 5/6. 전체 편집 재구성과 최종 패치 불일치: 커버리지 다른 실행 3, hunk 집합만 다른 실행 4(이 불일치 실행들의 시점 값은 정확/재구성 규칙으로 처리: 정확).
- 대상 집단(첫 submit 남은 예산>=8·<6분·미해결 또는 커버<1.0): 63중 12, 52중 9; 과제 fastapi_14986·rich_3052·rich_3675·rich_3772.
- v29 시간 추정(추정): 루트만 평균 221.8초 + nudge 3회 x 10.38초, 상한 2실행 480초 → 270.8초 = v10(246.96초)의 1.096배.
- 과제별 커버(CORE 8 hunk): v10 18·18·18, v28 24; 차이는 rich_3772 +5, fastapi_14986 +1.

## Gemma4 독립 재현 테스트 사전 분석: 틀린 수정이 모델 검증을 통과한 이유 (t_adc8dcf6, 2026-11-04, CPU·로컬 Docker만·GPU 0·push 없음·제출 없음)

수치와 정의만 적는다(GO/NO-GO 판단은 reviewer). 정의·전체 표·측정 주의: `docs/indeprepro_analysis.md`, 스크립트 `analysis/indeprepro.py`(build/probe/aggregate), 테스트 `tests/indeprepro/test_indeprepro.py`(9개 통과), 요약 `results/indeprepro/{summary.json, summary_runs.json, tables.md}`(`git add -f`), 본문(산출물·probe 출력)은 gitignore.
- 대상: headline = abv2(v9+v10 68실행) + cmp_v10(compare_* 7개 디렉터리의 v10_temp10 71실행). R(정답 소스 파일을 건드렸는데 미해결) 48실행(abv2 22 = wrongfix landed 22와 일치, cmp_v10 26)·S(해결) 57실행(abv2 25, cmp_v10 32). 과제 수 R 18·S 16. cmp_variant(v10 아닌 번들 84실행: R 30·S 41)는 조건이 달라 따로 표시.
- T 라벨(바뀐 API 이름 = 기준 소스 ast로 바뀐 줄을 감싸는 가장 안쪽 함수·클래스): R T0 20·T1 21·T2 7 / S T0 24·T1 24·T2 9. (T0+T1)/n = R 0.854, S 0.842. 민감도 T_any(관련성 무시): R T0 6·T1 35·T2 7.
- D 라벨(마지막 산출물을 Docker에서 empty·agent·gold 세 상태로 실행): R D-good 5·D-weak 21·D-wrong 15·D-none 6·D-unrun 1 / S D-good 0·D-weak 54·D-wrong 2·D-none 0·D-unrun 1. D-wrong/(n−D-unrun) = R 15/47 = 0.319, S 2/56 = 0.036. D-unrun/n = R 0.021(이유: agent timeout 1). R의 D-good 5개는 전부 정답 패치에서도 실패(gold_also_fails 5/5). 출처별: abv2 R D-wrong 7/22, cmp_v10 R 8/25(D-unrun 1 제외).
- 정답 동작 겹침(식별자 Jaccard 중앙값, 마지막 산출물): R 0.125·S 0.182. 리터럴 공통 수 중앙값 R 0·S 0. 이슈 구체성(specific_any) R 0.167·S 0.386, code_block R 0.125·S 0.088, expect_phrase R 0.042·S 0.316.
- 라벨별 해결률(headline 전 139 run, U 포함): T0 24/69 = 0.348, T1 24/51 = 0.471, T2 9/19 = 0.474.
- 수정 이력: (1) hunk 헤더 이름이 엉뚱해 ast 방식으로 교체 (2) 첫 probe가 산출물 사이에 untracked 파일 정리 명령을 돌려 패치가 만든 새 파일이 지워지는 버그를 고치고 다중 산출물 80실행을 재실행(headline 분포는 변화 없음) (3) 오류 관찰의 `details.exit_code`·`timeout` 접두·`echo >` 파일 인식 추가.

## Gemma4 저장소 관례 단서 사전 분석: D-wrong의 정답 동작이 저장소에 있었나 (t_4544cc43, 2026-11-04, CPU만·GPU 0·push 없음·제출 없음)

수치와 정의만 적는다(GO/NO-GO 판단은 reviewer). 정의·전체 표·측정 주의: `docs/convcue_analysis.md`, 스크립트 `analysis/convcue.py`(run/render), 테스트 `tests/convcue/test_convcue.py`(13개 통과), 원자료 `results/convcue/{tokens,hits,runs,summary}.json`.
- 대상: indeprepro headline R 중 D-wrong 15실행(7과제: fastapi_14258·fastapi_14986·rich_3052·rich_3471·rich_3675·rich_3930·rich_3934), D-weak 21실행(14과제). 정답 동작 토큰은 정답 test_patch 단언에서 규칙으로 추출(exc/lit/attr, 일반 토큰은 별도 칸), 범위 (a) 정답이 고치는 소스, (b) 짝 테스트(test_<모듈>.py, 앞 `_`·끝 `s` 변형), (c) 같은 디렉터리의 다른 소스, base 스냅샷 tgz 스트림 읽기.
- 범위별 적중률(과제 평균, primary / no_attr / control=다른 과제 토큰): D-wrong (a) 0.117 / 0.052 / 0.117, (b) 0.252 / 0.227 / 0.071, (c) 0.271 / 0.156 / 0.378, (a)(b)(c) 합 0.336 / 0.266; D-weak (a) 0.304 / 0.159 / 0.075, (b) 0.286 / 0.299 / 0.156, (c) 0.412 / 0.276 / 0.476, 합 0.533 / 0.386.
- C 라벨 primary (C-seen / C-unseen / C-absent): D-wrong 실행 7/4/4 (cue_rate 0.733, unseen_among_cue 0.364), 과제 단위 0.357/0.214/0.429 (cue 0.571, unseen_among_cue 0.375); D-weak 실행 7/4/10 (cue 0.524, unseen_among_cue 0.364), 과제 단위 0.429/0.214/0.357 (cue 0.643, unseen_among_cue 0.333).
- 변형 no_attr(exc·lit 토큰만): D-wrong 실행 3/6/6 (cue 0.600, unseen_among_cue 0.667), 과제 단위 0.214/0.214/0.571 (cue 0.429, unseen_among_cue 0.500); D-weak 실행 2/5/14, 과제 단위 0.143/0.214/0.643.
- 변형 D-wrong 실행(seen/unseen/absent): pre_edit 5/6/4, bc_only 7/4/4, content_fb·strict 7/4/4, control 7/5/3. D-weak 동작 토큰 없는 2과제 제외: 7/4/5(16실행).
- 수정 이력: 테스트 안 중첩 def 에서 단언이 버려지던 추출 버그 수정(토큰 fastapi_14986 7→12, rich_3675 3→5, rich_3772 0→1, rich_4077 0→1), 표 6 에 '본 적중 토큰' 칸 추가. 테스트 13개.
- 주의: 동작 토큰이 가벼운 과제 다수(rich_3052 는 리터럴 `foo` 하나), 실행은 독립 표본이 아님, control 적중률이 (c)에서 primary 와 가까움 — 자세한 내용은 문서 §3.

## Gemma4 V4 108과제 기준선(v10) GPU 실행 준비 (t_4236d96f, 2026-11-04, CPU만·GPU 0·push 없음·제출 없음)

**목적**: 지금까지 GPU 비교는 8~11과제라 +1~2과제를 구분하지 못했다. AGENTS §1-4 정식 판정 세트 V4 108과제에서 v10_temp10 기준선 1회를 돌릴 커널과 채점·집계 스크립트를 준비한다. 이 카드는 준비만 했고 **push는 하지 않았다**(11/7 이후 사용자 승인을 받아 별도 카드).

**1. 커널** `kernels/v4full_v10/` (생성: `python3 src/make_compare2_kernel.py v4full`)
- 방식: `src/make_compare2_kernel.py`에 설정 `v4full`을 추가했다(템플릿 `src/compare/compare2_template.py`는 그대로, 문자열 치환 `patch_template`만 사용 — budget 설정과 같은 방식). 번들 v10_temp10(zip sha256 `b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08`) 1개 × `data/valset/valset_v4.txt` 108과제 = 108실행.
- 치환 내용: 상한 `TOTAL_LIMIT` 170분→12h(43200초), `NEXT_TASK_MIN_S` 18분→30분(= 시작 후 11h30m이 지나면 새 과제를 시작하지 않음), 가드로 못 돈 과제는 `records.jsonl`에 `status=skipped_time_guard` 행으로 기록, 머리 주석·note 문구. 커널 안 요약은 `analysis/v4full_kernel_summary.py`(번들 1개용 상태·시간·budget_hit; 해결 수는 판정하지 않음). 과제당 상한 15분, 저장 여유 60초는 기존과 같다.
- 출력 형식은 기존 compare 커널과 같다: `compare/records.jsonl`, `compare/v10_temp10/{logs,patches,test_outputs,traces,task_results.jsonl}`, `run_meta.json`, `smoke_summary_v10_temp10.json`, `compare2_summary.json`, `vllm_server.log`.
- 커널 py: 98,416 B, sha256 `463ab956529fe278ad1b6d2ecc362c2a561847b5b95e6219df7011e5bccb1b05`. metadata sha256 `7b9aa42e5717f748a53528875a22b4a00abddb0e9cfd3421a0c815b4e6a9576e`: id `weense/gemma4-v4full-v10`, is_private true, enable_internet false, enable_gpu true, machine_shape NvidiaL4, 나머지 필드는 compare_v28과 같음.
- **생성 2회 동일**: py·metadata sha 모두 같음(YES). **기존 커널 재생성 일치**(py+metadata 바이트 비교, `tests/v4full/regen_check.sh`): v20 YES, v22 YES, v23 YES, v24 YES, budget YES, v28 YES → **6/6**.
- **과제 순서**(`src/v4full_pick.py`, seed 20261104): 저장소별로 `random.Random(seed)`로 섞은 뒤, 자리마다 "목표 비율×(i+1) − 이미 놓은 수"가 가장 큰 저장소의 다음 과제를 놓는다(동점은 큰 저장소 먼저). 같은 저장소가 3개 이상 연달아 나오지 않는다(테스트로 확인). 순서(번호:과제):
  0:fastapi_5077 1:rich_4006 2:fastapi_14964 3:rich_3676 4:fastapi_9555 5:rich_4077 6:fastapi_14361 7:fastapi_14419 8:rich_3521 9:fastapi_14262 10:rich_2943 11:fastapi_14953 12:rich_3105 13:fastapi_9753 14:fastapi_5624 15:rich_3535 16:fastapi_14099 17:rich_3894 18:fastapi_15030 19:requests_6644 20:rich_4079 21:fastapi_14487 22:fastapi_14605 23:rich_3064 24:fastapi_14246 25:rich_3953 26:fastapi_12942 27:rich_3905 28:fastapi_13786 29:fastapi_15800 30:rich_3782 31:fastapi_13713 32:rich_3772 33:fastapi_14459 34:rich_3942 35:fastapi_15588 36:fastapi_14458 37:rich_3518 38:fastapi_14266 39:rich_3480 40:fastapi_14873 41:rich_3061 42:fastapi_14455 43:fastapi_14978 44:rich_3930 45:fastapi_14306 46:rich_3278 47:fastapi_14349 48:httpx_3672 49:rich_3944 50:fastapi_14616 51:fastapi_14372 52:rich_3067 53:fastapi_15023 54:rich_4070 55:fastapi_13207 56:rich_3471 57:fastapi_9425 58:fastapi_14492 59:rich_3718 60:fastapi_14360 61:rich_3675 62:fastapi_13920 63:rich_3052 64:fastapi_14303 65:fastapi_14482 66:rich_3454 67:fastapi_14583 68:rich_3180 69:fastapi_14258 70:rich_3043 71:fastapi_14463 72:fastapi_15589 73:rich_3470 74:fastapi_15280 75:rich_3063 76:fastapi_14479 77:rich_3006 78:fastapi_13537 79:requests_7205 80:fastapi_14962 81:rich_3777 82:fastapi_14786 83:rich_3506 84:fastapi_15661 85:rich_3938 86:fastapi_14512 87:fastapi_14794 88:rich_3468 89:fastapi_11194 90:rich_3935 91:fastapi_14448 92:rich_3882 93:fastapi_14301 94:fastapi_11355 95:rich_4075 96:fastapi_14609 97:rich_2725 98:fastapi_14485 99:rich_3934 100:fastapi_14430 101:fastapi_14371 102:rich_4076 103:fastapi_14297 104:rich_3469 105:fastapi_14791 106:rich_3296 107:fastapi_14986

**2. 벽시계·쿼터 추정** (근거: v10_temp10 실행 기록 97건 = abv2 34 + compare v20 11 + v22 11 + v23 11 + v24 11 + v28 11 + budget 8; 전부 status=done)
- 과제당 `task_wall_s`(셋업+에이전트+검증): 평균 **286.3초**, 표준편차 166.9, 중앙 261.0, p90 485.7, 최대 784.4. 저장소별: rich 295.0(n=80), fastapi 245.2(n=17). 회차(출처)별 평균은 267.9~327.0(budget 327.0이 최대, 이 과제 8개는 예산 도달 과제를 골라서 편향).
- 과제 사이 오버헤드: 연속 실행의 시작 시각 간격 − 앞 실행 `task_wall_s` = 평균 0.00초, 최대 0.10초(195쌍) → 0으로 본다.
- vLLM 기동 + 셋업(첫 실행 시작 시각): 437.5~532.0초(7회), 평균 약 492초.
- 기본 추정 = 60×245.2 + 45×295.0 + 3×286.3 = 28,846초 + 492초 = 29,338초 = **8.15h**.
- 비관 추정 = 108×327.0 + 532 = 35,848초 = **9.96h**. 표본 오차: 과제 108개 합의 표준편차 166.9×√108 ≈ 1,735초 = 0.48h → 기본 추정의 95% 상단 ≈ 8.15 + 1.65×0.48 ≈ 8.94h.
- **분할 판단: 분할하지 않는다.** 예상 벽시계 8.2~10.0h로 기준 11h를 넘지 않고, 시간 가드(11h30m)까지 여유가 약 3.3h(기본) / 1.5h(비관)다. 54+54 두 커널은 만들지 않았다. 만약 실제로 가드가 걸리면 `skipped_time_guard` 과제만 따로 이어 돌린다(집계 스크립트는 미실행을 5종 분류와 따로 센다).
- **쿼터**(L4×4 2배 차감): 기본 8.15h×2 ≈ **16.3h**, 95% 상단 8.94h×2 ≈ 17.9h, 비관 9.96h×2 ≈ **19.9h**. 사용자 보고 주간 쿼터 30h(11/4 현재 남은 값은 v28 실행 뒤 추정 약 1.4h) → push 시점(11/7 이후)에 남은 쿼터가 **24h 이상**인지 확인해야 한다(가드 상한 약 11.8h×2 ≈ 23.6h; 미만이면 push 보류). 과제 8~11개 비교(약 3.6~4.6h)의 약 4배다.
- 한계: 근거 기록 중 fastapi는 17건뿐인데 fastapi가 60과제다. fastapi 평균이 rich와 같은 295초라고 해도 (60×295+45×295+3×286.3+492)/3600 ≈ 9.0h로 11h 기준 안이다.

**3. 채점·집계** `analysis/v4full_summary.py`
- `--run-grade`로 로컬 V4 채점(`.venv/bin/python src/grade_patches_v3.py --patches-dir <run>/v10_temp10/patches --out results/v4full_v10/v4_grade_v10_temp10.jsonl --v4-envs configs/valset_v4_envs.json`, Docker linux/amd64)을 돌리고, 결과로 집계한다. 커널의 `resolved`는 판정에 쓰지 않는다.
- 출력: 해결 수/108과 저장소별 / AGENTS §4 실패 5종의 과제별 표와 개수(분류는 `src/abv2/abv2_lib.classify_failure`와 같은 우선순위, 채점 로그에서 패치 적용 실패 감지; status cut_*→시간·예산 초과, exception→도구 루프·형식 오류, 미실행·채점 불가는 5종 밖에 따로 표시) / 시간 분포(agent·task, 저장소별)와 budget_hit / 정답 패치 특징별 해결률(파일 수·hunk 수·변경 줄 수·새 파일; tasks.jsonl의 patch는 `diff --git` 없이 `---/+++` 쌍이라 그 방식으로 센다. 본문은 출력하지 않음) / abv2·비교 실행(과거 v10 V4 채점 결과 10개 파일)과 겹치는 과제의 과거 항상/가끔/한 번도 못 품 × 이번 결과 교차표.
- 단위 시험 `tests/v4full/test_v4full_summary.py` **10개 통과** (`/opt/anaconda3/bin/python -m pytest tests/v4full -q`): 5종 분류·개수, 시간 가드 미실행·기록 없음 처리, 채점 행 없음/harness_error 미해결 처리, cut/exception 매핑, 시간 분포, 정답 패치 특징(두 형식), 과거 교차표, render, 순서 규칙(결정적·저장소 연속 ≤2·저장소별 개수).
- 실데이터 시험: compare_v28 기록·채점(11과제)을 입력으로 끝까지 실행해 표·교차표가 출력됨(files 1/2/3+ = 77/16/15 과제, 새 파일 10과제 등 특징 집계 정상, 과거 v10 V4 채점이 있는 37과제). 실제 108과제 결과는 아직 없다.

**4. DRYRUN** (`tests/compare/run_dryrun.sh`에 `KERNEL=kernels/v4full_v10/v4full_v10.py PYBIN=.venv_h0211/bin/python`; 가짜 `/kaggle/input`, 가짜 TaskResult)
- 3과제 + 가드(가상 시계): `COMPARE_TOTAL_LIMIT_S=3500`, 가짜 실행당 600초 전진 → **exit 0**, 3과제 실행(fastapi_5077, rich_4006, fastapi_14964) 후 "time guard: remaining 1697s < 1800s" 로 나머지 **105과제를 `skipped_time_guard` 행으로 기록**(records 108행 = done 3 + skipped 105), run_meta final = `completed(time_guard skipped 105)`, 커널 안 요약(`compare2_summary.json`)에서 budget_hit은 실행 3건만 셈.
- 가드 없이 전체: 가짜 108실행 exit 0, records 108행.
- 변조 시험: 번들 문자열 1글자 변조 → "ABORT B: 번들 sha256 불일치 … (서버·GPU 단계 전 중단)", compare 출력 폴더 생성 안 됨.
- 이 시험은 도구 호출 파싱·서빙 경로를 검증하지 않는다(가짜 evaluator). 서빙·평가 경로는 compare_v20~v28 커널과 같은 코드다.

**5. 푸시 전 확인(다음 카드)**: ① 남은 주간 쿼터 ≥ 24h ② 다른 GPU 커널 실행 중 아님 ③ 커널 py sha256 `463ab956…1b05` 일치 ④ 사용자 승인(11/7 이후). 판정 기준은 이 실행이 "기준선"이므로 사전 등록할 개선 판정이 없다; 이후 후보 A/B는 §1-4(Δ≥3, 부호검정 p<0.10)를 쓴다.

**리뷰 r1 반영(집계 스크립트)**: 채점기는 빈 패치 과제에 `.patch`를 쓰지 않아 채점 행이 없다. `classify()`는 행이 없고 status가 done/cut_*/exception이며 `agent_patch_chars==0`이면 미해결로 보고 기존 5분류 경로를 탄다(패치가 있는데 행이 없거나 harness_error일 때만 채점 불가). note 행을 뺀 v22 v10 채점으로 rich_3105·rich_3777 모두 시간·예산 초과, 채점 불가 0. 테스트 14개 통과(신규 4). 커널 py sha 불변 `463ab956…1b05`. push 카드 메모: 출력 파일 약 457개(목록 500개 한도) → 받은 patches 수가 `agent_patch_chars>0` records 수와 같은지 확인하고, 앞쪽 과제 실패에도 실행은 계속되며 성패는 `run_meta.final`과 records 행 수로 판정한다. `time_stats`는 done만 세므로 cut_* 실행(약 900s)은 별도로 봐야 한다.


## Gemma4 비교 1 준비: v31_act / v32_batch 번들 + P1~P5 + 비교 커널 + 판정 스크립트 (t_0f1f0767, 2026-11-04, CPU·로컬만·GPU 0·Kaggle push 없음·대회 제출 없음·git push 없음)

**사용자 결정**
- 2026-11-04: 사용자 문서 `gemma4-dev-agent-untried-1104.md` 리뷰 후 "추천대로 진행하고 일단 설계랑 준비까지만 해보자" → GPU push와 제출은 하지 않는다(설계 t_15c48e1d).
- V4 108과제 기준선 실행(t_4236d96f)은 11/14 주로 미룬다(준비는 계속).

**번들·커널 (모두 push하지 않음)**
- `submissions/v31_act/`(프롬프트: `## Run It, Don't Simulate It` 절), `submissions/v32_batch/`(프롬프트: `## Batch Independent Tool Calls` 절). 기준 v10_temp10(zip `b217467b…0e08`, 재빌드 일치). 만든 스크립트 `src/make_actbatch_bundles.py`(설계 문구 그대로 삽입).
- `diff -r`: system.md 6행 앞에 삽입만(v31 +8줄, v32 +6줄, 삭제 0), 나머지 3파일 바이트 동일. zip(2회 빌드 동일): v31 3,311 B sha256 `de12ef278253c217ecf20102b4f280a0042827a9b17d2d308e69c4c7ea4d36d9`, v32 3,187 B sha256 `95673e0099315ce75c2213744e1a5ccb3a1f41db4f038c789cbd4b5dbb5d3f67`.
- 검사: `check_bundle_h0211` PASS 2/2, presubmit 1~5·8 PASS(zip 결정성, 금지 파일 0, 오염 토큰 **0**, 변경 1파일), 6(제출 노트북 미push)·7(당일 제출 가능 조회, 제출 중지)은 push·제출 단계라 FAIL 표시 — 예상.
- 제출 노트북 `kernels/submit_v31_act/`(py sha `8ff5b240fcb1f9f6bedb9bdc9f5889b6e95a6d4811abfafa0b4fe003b7171e24`), `kernels/submit_v32_batch/`(py sha `2c3c0dc99d54a9b5bc0f2e0f965b21561ae416daf20ac6cce20ce660a0e18063`). `src/make_submit_kernel.py`에 헤더 분기 2개만 추가(v10·v27·v28 재생성 git 변화 0).
- 비교 커널 `kernels/compare_actbatch/`(`src/make_compare2_kernel.py actbatch`): py 130,912 B sha256 `e58605d17c9f93959e27888520f7608ea4708eac30486950d5e2bd2b5ba77ca5`(2회 생성 동일), metadata sha256 `d8a83918410c5334e3cd3498ebd9bc726eba173e56459922e38839caf4492a7a`. 기존 compare_v20·v22·v23·v24·v28·budget·v4full_v10 재생성 **바이트 동일 YES×7**.

**P1~P5 요약 (상세 `docs/actbatch_check.md`; 가짜 모델 10시나리오 × 새 프로세스 2회, 지문 전부 동일)**
- P1: 새 절이 compiled instruction에 문자 그대로 들어간다(v31 +573자, v32 +362자). 하네스 첫 user 메시지는 세 번들이 같고 "한 턴에 호출 하나"를 요구하는 충돌 문구는 없다(v32 자신의 "edit_file 한 턴 하나"만).
- P2: 한 응답 도구 2개를 하네스가 **둘 다 실행**(직렬), 예산 **+2**, trace는 **한 스텝에 tool_calls 2개**, 다음 요청 history에 호출 2·응답 2 모두 포함. 단 **trace의 observation은 첫 호출 결과 하나뿐**(LLM에는 전부 전달) → trace 기반 사후 분석은 다중 호출 스텝의 둘째 이후 결과를 못 본다.
- P3: 한 호출이 오류(없는 파일)여도 나머지 정상 실행·전달, 오류 호출도 예산 1을 센다. 한도에 한 쌍이 걸치면 앞 호출만 실행, 뒤 호출은 BudgetExceeded.
- P4: Kaggle 모델 chat_template(sha `94899c0f…`)로 렌더링 성공 — 병렬 호출은 `call,call,response,response` 한 model 턴(응답에 함수 이름), 순차와 길이 동일(3,152토큰). 서버 vLLM 0.19.1, vendor 파서 출처 0.19.1로 같다. 실제 파서 코드로 한 응답 2~3호출 정상 파싱, 단 닫는 문자 오류가 나면 첫 호출이 뒤 호출을 삼키고 둘째 호출이면 오류 없이 사라진다.
- P5: 로컬 e4b 2과제(rich_3535·rich_3772) × 3번들 6실행 709초: 파싱 오류 0, 하네스 오류 0, v32 다중 호출 턴 0, v31 python 실행 0(e4b는 지시를 따르지 않음; 경로만 확인, 비교 불가).

**과제 선택** (`src/actbatch_pick.py`; v10 트레이스 71개, 60초 스텝 정의 재현 53개): CORE 8 = rich_3063, rich_3468, rich_3521, rich_3535, rich_3772, rich_3934, rich_3935, rich_3942 (heavy/실행 3.00·2.00·2.00·2.00·1.67·1.50·1.33·1.33), 대조 3 = rich_3905, rich_3006, rich_3718. 계산표 `analysis/actbatch_core_pick.txt`.

**판정 스크립트** `analysis/actbatch_summary.py` + `tests/actbatch_summary/`: 설계의 정의·판정·문구 구현(기준 0.5/0.8/1.3·0.90/0.20/0.85). 단위 시험 **27/27 통과**, 변이 시험 기준값 **5/5**(0.90은 v31 ④·v32 ③ 둘 다 잡힘, 참고 상수 4/4, 규칙 6/6). 잡음 참고(v23·v24·v28 비교의 v10 세 번 실행): T 235.2/257.7/247.0초, heavy 합 6/11/5, 스텝당 completion 295.5/377.3/282.9, python/실행 2.45/2.45/3.00, 다중 호출 턴 0/0/0, LLM턴/실행 23.27/19.45/25.64, 60초 스텝 7/10/6.

**열린 항목(고치지 않음, 결정 필요)** — 개정 1(t_edb49838, 아래 절)에서 ①②③ 모두 정리됨: ① 커널 `TOTAL_LIMIT` 170분이 설계의 "벽시계 약 3.2h"와 안 맞아 마지막 과제가 시간 가드로 건너뛰어진다(DRYRUN 10/11) → 개정 1에서 240분. ② 완주 과제 수의 하한은 두지 않았다(설계 밖 숫자) → 개정 1에서 8/11. ③ ~~trace의 다중 호출 observation 한계(위 P2)~~ → **정정: 한계가 아니다.** 둘째 이후 호출의 결과는 바로 뒤 `source: system` 스텝의 observation에 있다(`actbatch_p2_parallel.run1.json.atif.json` step 4 확인). 준비 때 "첫 호출 결과 하나뿐"이라고 쓴 것은 틀렸다.

**변경 파일**: submissions/v31_act{/,.zip,.CHANGES.md}, v32_batch{/,.zip,.CHANGES.md}, kernels/submit_v31_act/, submit_v32_batch/, compare_actbatch/, src/make_actbatch_bundles.py, actbatch_pick.py, make_compare2_kernel.py(actbatch 설정), make_submit_kernel.py(헤더 분기), analysis/actbatch_summary.py, actbatch_p5_report.py(+ 증거 txt/json 5개), analysis/l1_probe/{actbatch_probe.py, actbatch_p1.py, actbatch_p4.py, actbatch_parser_check.py, show_actbatch.py, fake_llm.py(tools 단계·raw 보존; 기존 지문 불변), logs/actbatch_*}, tests/actbatch_summary/, docs/actbatch_check.md, 이 절. 로컬 e4b 원본은 results/actbatch_p5_local/·actbatch_dryrun*/(git 제외). push·제출·git push 없음.

## Gemma4 비교 1 사전등록 개정 1 반영: 커널 240분 + 완주 하한 8 + v32 ④ 재보정 (t_edb49838, 2026-11-04, CPU만·GPU 0·Kaggle push 없음·제출 없음·git push 없음)

설계 `~/.hermes/profiles/reviewer-bot/outbox/gemma4_actbatch/design.md` §개정 1(준비 리뷰에서 숫자 3개가 잘못 잡힌 것을 고침; GPU 실행·결과 전에 고정)을 그대로 반영했다. 번들 zip(v31 `de12ef27…4d36d9`, v32 `95673e00…3f67`)과 제출 노트북은 건드리지 않았다.

**변경 3개**
1. 시간 상한: actbatch 커널만 `TOTAL_LIMIT = 240 * 60`(`src/make_compare2_kernel.py`의 `_ACTBATCH_TPL_PATCH` 항목 4개: 상수 줄 + 170분이 적힌 주석 3곳). `NEXT_TASK_MIN_S` 27분·`TASK_WALL_CAP`·회전·과제 순서 불변. 실행당 ~409초까지 11과제 모두 시작.
2. 완주 하한: 완주 과제 < 8이면 v31·v32 최종 `측정 불가(완주 N/11 < 8) → LB에 올리지 않음`(`MIN_COMPLETE = 8`).
3. v32 ④ 재보정: (a) 하네스 오류 v10·v32 모두 0, (b) v32 파서 오류 합 ≤ v10 + 1(`V32_PARSE_SLACK = 1`), (c) 깨진 인수 발생 과제 수 v32 ≤ v10 + 2(`V32_MAL_TASK_SLACK = 2`), (d) 대조 해결 ≥ v10 − 1. 깨진 인수 합계는 참고. 참고 지표 `cross_call_absorb` 추가(판정 밖). 사실 정정: 다중 호출의 둘째 이후 결과는 뒤 system 스텝 observation에 있다.

**측정 (서로 다른 파일, 2026-11-04)**
- 새 커널 `kernels/compare_actbatch/compare_actbatch.py` 135,238 B, py sha256 `58c0bc706db6f4e3a283c23e51999c7783878f31734a6eab4af9dc998f144900`(2회 생성 동일), metadata sha256 `d8a83918410c5334e3cd3498ebd9bc726eba173e56459922e38839caf4492a7a`(불변). `grep`: `TOTAL_LIMIT = 240 * 60` 1줄, `170 * 60` 0줄. 기존 커널 7개(v20·v22·v23·v24·v28·budget·v4full) 재생성 py·metadata 14파일 모두 수정 전 결과와 바이트 동일 YES×7. (판정 스크립트가 커널에 내장되므로 새 sha는 `analysis/actbatch_summary.py`까지 반영한 값이다.)
- 단위 테스트 **34/34**(기존 27 + 신규 7; `tests/run_tests.sh tests/actbatch_summary -q`). 변이 `tests/actbatch_summary/mutation_check.py`: 기준값 **13/13**(기존 10 + 신규 6방향 6/6, 위·아래 모두 잡힘), 규칙 **9/9**(기존 6 중 옛 ④ 두 개는 코드가 사라져 새 ④ 같은 자리 규칙으로 옮김 + ④(a) 1 + 신규 (c)를 합계로 바꾸기 + v31 완주 하한 제거). 출력 `analysis/actbatch_mutation.out`.
- DRYRUN(`tests/compare/run_dryrun.sh`, 가짜 모델, 상한 14,400초): 330초 → 11/11 완주·33기록·내장 보고서 끝까지 출력·exit 0. 420초 → **11과제 모두 시작**(DRYRUN엔 vLLM 기동 약 500초가 없어 과제 11 시작 시점 12,600초 < 가드 12,780초; 카드의 "420이면 건너뜀" 기대와 다르다). 가드 생존 증거: 430초 → 10과제 시작, `time guard: remaining 1498s < 1620s -> skip ['rich_3942']`; 420초 + 상한 13,900초(500초 오프셋 환산) → 10과제 시작, `remaining 1298s < 1620s -> skip`. 모두 보고서 끝까지 출력(`results/actbatch_r1_dryrun_*/dry.log`, git 제외).
- 잡음 참고 추가 행(v23/v24/v28 비교의 v10): 깨진 인수 발생 과제 수 4 / 2 / 3, cross_call_absorb 0 / 0 / 0.
- 문서: `docs/actbatch_check.md` §1 P2 행·§2 사실 1번 정정, §8 시간 가드 🟡 해결, §9 개정 1 판정 변경. 이 절.
- **확인 못 한 것**: 31B가 실제로 지시를 따르는지, 실제 GPU 실행당 시간이 409초 이하인지. 실제 trace에서 system 스텝 timestamp가 60초 스텝 계산에 영향을 주는지 미확인.

## v31_act / v32_batch 제출 노트북 push + 출력 확인 (t_69069f88, 2026-11-04)
- 대회 제출 없음, GPU off. 사용자 결정: "확인까지 진행".
- push 전 확인: 두 커널 모두 enable_gpu=false, enable_internet=false, is_private=true, competition_sources=gemma-4-developer-agent. 노트북 안 sha가 승인값과 같음(t_0f1f0767).
- v32는 승인 코멘트가 P2~P4 통과로 적어서 대상.
- push(각 1회, 2026-11-04 10:00:17Z / 10:00:19Z UTC): weense/gemma4-agent-submit-v31-act version 1, weense/gemma4-agent-submit-v32-batch version 1. 둘 다 COMPLETE.
- 출력 submission.zip sha256: v31 de12ef278253c217ecf20102b4f280a0042827a9b17d2d308e69c4c7ea4d36d9 (로컬과 일치, 로그 "sha256 OK"), v32 95673e0099315ce75c2213744e1a5ccb3a1f41db4f038c789cbd4b5dbb5d3f67 (일치, "sha256 OK").
- 참고: 개정 1 카드(t_edb49838)는 GPU 비교 설정 변경이며 번들 zip은 바뀌지 않는다.

## v35_hygiene 준비: v10 + v12 줄 + v14 줄 (t_6086ae8b, 2026-11-05, GPU 0·대회 제출 없음·git push 없음)

**사용자 결정**: 2026-11-04~05 "gpu사용없이 바로 제출할수있으면서 오를가능성이 있는 방법은없고?" → reviewer가 v35_hygiene 추천 → "일단 준비만해줘".

**번들** `submissions/v35_hygiene/`(+`.zip`, `.CHANGES.md`). 기준 v10_temp10(zip `b217467b…0e08`, 재빌드 일치). 종류: 프롬프트. `prompts/system.md` 39행 다음에 v12_noscratch 40행(임시 파일 금지), v14_editfallback 40행(편집 거부 우회)을 바이트 그대로 삽입(바이트 슬라이스 복사).
- `diff -r v10_temp10 v35_hygiene`: system.md `39a40,41` +2줄만, 삭제 0. 나머지 3파일 바이트 동일. 추가 두 줄은 v12·v14 원본 40행과 `cmp` 일치.
- zip 3,394 B, sha256 `6a296a4754c0018f5843cbc1be7f6fc8079ef872e1e679a42b9ff777fa9745e0`, md5 `83caeecb9c49dc3206af97c2466b2ed4`. 2회 빌드 동일(presubmit까지 3회).

**검사**: `check_bundle_h0211` PASS(thinking budget 4096). presubmit [1][2][3][4][5][8] PASS(오염 109과제 특이 토큰 0, 변경 1파일 2줄, max_time 8·tools 28). [6] FAIL: 확인 시점에 제출 노트북이 아직 push 전(status UNKNOWN) → push 후 해소. [7] FAIL: 이전 제출 v31_act(57987968) 채점 중 PENDING. 오늘(UTC) 제출 0건. 둘 다 예상된 FAIL.

**로컬 e4b (AGENTS §2 ②, 비교 불가·판정 안 씀)**: ollama `gemma4:e4b` 별칭, `tests/compare/run_local.sh`, 비교 커널 템플릿에 v10+v35 두 번들을 넣은 임시 커널(저장소 밖 scratch, 설정 actbatch 복제), rich_3535·rich_3772 × 2번들 = 4실행 약 6.7분. v35: 파싱 오류 0/2, submit_patch 호출 2/2, 하네스 오류 0. 대조 v10도 0/2, 2/2. 증거 `analysis/v35_prep_local/records.jsonl`.

**제출 노트북** `kernels/submit_v35_hygiene/`: py sha256 `d842a9df4b2525a6af7bb96be4d77b9d02c7d29d346ad7011e5b4d20c59182fd`, metadata sha256 `048da6e1…19b3`. `src/make_submit_kernel.py`에 헤더 분기만 추가(번들 목록 + v35 문구). 기존 제출 노트북 28개 전부 재생성 → git 변화 0.
- push 전 확인(kernel-metadata): enable_gpu false, enable_internet false, is_private true, competition_sources gemma-4-developer-agent, EXPECTED = zip sha.
- push 1회(CPU): weense/gemma4-agent-submit-v35-hygiene **version 1**, COMPLETE. `kaggle kernels output`의 submission.zip 3,394 B sha256 `6a296a47…45e0` = 로컬 zip과 일치, 로그 "sha256 OK" 확인(`analysis/v35_prep_local/notebook_log.json`).

**주의**: 두 줄을 묶은 조합은 LB 미측정이며 효과 주장은 하지 않는다. 대회 제출은 하지 않았다. 제출 여부는 사용자가 정한다.

**변경 파일**: submissions/v35_hygiene{/,.zip(git 제외),.CHANGES.md}, kernels/submit_v35_hygiene/, src/make_submit_kernel.py, analysis/v35_prep_local/, 이 절.

## v36_nograph 준비: v10에서 그래프 도구 3개 선언 제거 (t_4d9b26d6, 2026-11-05, GPU 0·대회 제출 없음·git push 없음)

**배경**: v10 agent.yaml이 그래프 도구 3개(get_code_neighbors, search_similar_code, get_code_subgraph)를 선언 → 하네스 agent_runner.py 410~466행이 그래프·임베딩 파일이 있으면 "## Code Intelligence Tools" 절을 프롬프트에 붙인다(프롬프트 12행은 쓰지 말라고 함). get_code_subgraph는 배열 인수를 받는 유일한 도구(토론 753973의 파서 루프 우려). 사용자: "제출직전상태까지 준비만해줘".

**번들** `submissions/v36_nograph/`(+`.zip`(git 제외), `.CHANGES.md`). 기준 v10_temp10(zip `b217467b…0e08`, 재빌드 일치). 종류: 도구 선언(agent.yaml) 한 종류.
- `diff -r v10_temp10 v36_nograph`: agent.yaml `11,13d` −3줄만. system.md·sampling.yaml·eval_config.yaml 바이트 동일(`cmp`), 프롬프트 12행 유지.
- zip 2,999 B, sha256 `2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7`, md5 `8e15d94dd0792a2456bf1b7ebaf69cae`. 2회 빌드 동일(presubmit까지 3회).

**검사**: `check_bundle_h0211` PASS(선언 도구 6개, thinking budget 4096). presubmit 노트북 push 전: [1][2][3][4][5][8] PASS(오염 109과제 특이 토큰 0, 변경 1파일), [6] FAIL(노트북 push 전), [7] FAIL(v31_act 57987968 채점 중 PENDING) — 둘 다 예상. push 후 재실행: [1]~[8] 전부 PASS(그 사이 v31 채점이 끝나 [7]도 해소; 오늘(UTC) 제출 0건).

**로컬 e4b (AGENTS §2 ②, 비교 불가·판정 안 씀)**: ollama `gemma4:e4b` 별칭, `tests/compare/run_local.sh` 패턴, 비교 커널 템플릿(actbatch 설정)에 v10+v36 두 번들, rich_3535·rich_3772 × 2번들.
- 실행 1(그래프 파일 없음, 기본 data/raw): 파싱 오류 0/4, submit_patch 호출 4/4, "Code Intelligence Tools" v36·v10 모두 0회 → **대조 불성립**: 하네스는 그래프·임베딩 파일이 있어야 절을 붙인다(로컬엔 없음). 
- 실행 2(저장소 밖 스텁 `graphs/rich.json`·`embeddings/rich.npz`로 조건 충족): v36 파싱 오류 0/2, submit_patch 호출 2/2(rich_3535는 2회 호출), 하네스 오류 0, **시스템·사용자 메시지의 "Code Intelligence Tools" 0회 / 대조 v10 2/2 모두 1회**. (v10은 스텁 그래프를 get_code_neighbors로 한 번 호출해 GraphLookupError를 받음 — 스텁 때문이며 판정과 무관.) 증거 `analysis/v36_prep_local/{records.jsonl,records_run1_nograph_files_absent.jsonl,code_intel_counts.json}`.
- 한계: 대회 실제 그래프 데이터에서의 효과는 GPU 실행 없이는 모름. 해결 수는 판정에 쓰지 않음.

**제출 노트북** `kernels/submit_v36_nograph/`. `src/make_submit_kernel.py`에 헤더 분기만 추가(번들 목록 + v36 문구). 기존 제출 노트북 29개 전부 재생성 → git 변화 0.
- push 전 확인(kernel-metadata): enable_gpu false, enable_internet false, is_private true, competition_sources gemma-4-developer-agent, EXPECTED = zip sha.
- push 1회(CPU): weense/gemma4-agent-submit-v36-nograph **version 1**, COMPLETE. `kaggle kernels output`의 submission.zip 2,999 B sha256 `2143ef59…a8c0f7`(전체값 위) = 로컬 zip과 일치, 로그 "sha256 OK"(`analysis/v36_prep_local/notebook_log.json`).

**주의**: LB·V4 미측정이며 효과 주장은 하지 않는다(그래프 호출은 v10 트레이스에서 0/1,607이었으므로 기대 효과는 프롬프트 한 절 제거 정도). 대회 제출은 하지 않았다. 제출 여부는 사용자가 정한다.

**변경 파일**: submissions/v36_nograph{/,.zip(git 제외),.CHANGES.md}, kernels/submit_v36_nograph/, src/make_submit_kernel.py, analysis/v36_prep_local/, 이 절.

## v37~v43 안 해 본 방법 7개 번들 준비 (t_ce17846a, 2026-11-05, GPU 0·대회 제출 없음·git push 없음)

**배경**: 사용자 "안해본것도 해보고싶은데?" → reviewer가 공개 Code·Discussion 중 ⬜인 것을 골라 문구를 고정(`reviewer-bot/outbox/gemma4_타인방법_체크_20261105.md` C5·C20·C26·C29·C30·C32, presence_penalty). 기준은 모두 v10_temp10(zip `b217467b…0e08`), 번들당 한 종류만 변경, 문구는 문자 그대로. 생성 스크립트 `analysis/v37_43_prep_local/mk_bundles.py`.

| 번들 | 종류 | diff −r (줄) | zip sha256 (2회 빌드 동일) | check_h0211 | presubmit | e4b 파싱 오류 | submit_patch | 노트북 v1 / 출력 sha |
|---|---|---|---|---|---|---|---|---|
| v37_penalty | sampling | sampling.yaml 2a3 (+1) | `5c18b7e2…dee44bc6` | PASS | 1~6·8 PASS, 7 FAIL | 0/2 | 2/2 | COMPLETE / 일치, sha256 OK |
| v38_contract | 프롬프트 | system.md 11a12 (+1) | `50970733…1293ef3` | PASS | 〃 | 0/2 | 2/2 | 〃 |
| v39_donestop | 프롬프트 | system.md 30c30 (1 교체) | `3b891663…43e7d7` | PASS | 〃 | 0/2 | 2/2 | 〃 |
| v40_edit9 | 프롬프트 | system.md 34,35c34,35 (2 교체) | `9cff04e0…a0961` | PASS | 〃 | 0/2 | 2/2 | 〃 |
| v41_gitstatus | 프롬프트 | system.md 28c28 (1 교체) | `be9c817f…1c043` | PASS | 〃 | 0/2 | 2/2 | 〃 |
| v42_testsel | 프롬프트 | system.md 24a25 (+1) | `6e9dd6fd…e04147` | PASS | 〃 | 0/2 | 2/2 | 〃 |
| v43_altcause | 프롬프트 | system.md 22a23 (+1) | `3774a4e5…b938c` | PASS | 〃 | 0/2 | 2/2 | 〃 |

(zip 전체 sha는 각 `submissions/<번들>.CHANGES.md`. 오염 토큰 검사 7개 모두 0, [5] 기준 대비 변경 1파일. 3·4·5번째 열 줄 수는 `diff -r` 본문 기준: v39·v41은 `<`1+`>`1, v40은 2+2.)

**presubmit [7] FAIL의 이유**: 오늘(UTC 2026-11-05) 제출 슬롯을 v32_batch 58018139가 이미 사용(오늘 1건). 노트북 push 후 [6]은 PASS. 제출한 적 없음.

**로컬 e4b (AGENTS §2 ②, 비교 불가·판정 안 씀)**: ollama `gemma-4-31b-it-qat-w4a16-ct`(=gemma4:e4b) 별칭, `tests/compare/run_local.sh` + 비교 커널 템플릿(actbatch 설정)에 7번들, rich_3535·rich_3772 × 7 = 14회, 1,415 s. 파싱 오류 0/14, 하네스 오류 0, submit_patch 14/14(각 1회).
- v39 submit 뒤 도구 호출 수: 0/0 (두 과제 모두 submit_patch가 마지막 호출, 최종 응답 "Done.").
- v37 penalty 전달: 로깅 프록시(`logproxy.py`, LiteLLM→프록시→ollama)로 요청 본문 기록. `presence_penalty: 0.3`이 v37의 LLM 요청 21건 전부(9+12 = records의 total_llm_calls 9+12)에 들어갔고 다른 6개 번들의 138건에는 없음(`proxy_groups.txt`). 전달 OK → 중단 없음. 한계: 이는 LiteLLM 아웃바운드 본문이며 실제 vLLM이 값을 적용하는지는 GPU 없이 못 봄.
- 증거: `analysis/v37_43_prep_local/{records.jsonl,e4b_summary.txt,proxy_requests.jsonl,proxy_groups.txt,notebook_log.json,nb_out/*.log}`.

**제출 노트북**: `src/make_submit_kernel.py`에 번들 목록 + 헤더 분기 7개만 추가. 기존 제출 노트북 전부 재생성 → git 변화 0. push 전 확인: GPU off, internet off, private, 대회 source, EXPECTED = zip sha. push는 번들당 성공 1회(v42·v43은 첫 시도가 "batch CPU session 5개 한도"로 거절되어 생성되지 않았고, 앞선 커널 완료 후 1회 성공). 7개 모두 version 1, COMPLETE, 출력 submission.zip sha = 로컬 zip, 로그 "sha256 OK" 1회.

**주의**: LB·V4 미측정, 효과 주장 없음. 제출 여부는 사용자가 정한다.

## LoRA v3 0단계: 학습용 공개 데이터 조사 (t_cd9e7817, 2026-11-05, CPU·GPU 0·학습 없음·제출 없음·git push 없음)
- 바꾼 것: `docs/lora_v3_data_survey.md`(새 문서), `analysis/lora_v3_survey/`(조사 스크립트·통계 JSON·카드 README 사본·키트 메타). 기존 파일 수정 없음. 사용자 결정 "추천대로 조사만 먼저 해보자", reviewer 추가 범위 (B) 패치 쌍 포함.
- 측정 조건: HF Hub API, datasets-server `/rows`(데이터셋당 ≤200행 균등 오프셋 표본), HTTP Range로 parquet 열만(파일당 50 MB 상한, 큰 jsonl은 미확인으로 남김), Kaggle CLI 목록·작은 메타 파일. 길이는 문자수÷4(Gemma 토크나이저 아님).
- 결과 (A) 궤적 후보 17행: Qwen3-Coder 계열(Lego Real·Synth, Nebius openhands)의 대회 저장소 제외 Python resolved 합 46,148, Llama 교사 Nebius SWE-agent 13,389 포함 59,537(중복 제거 안 함). 표본 길이 중앙값 22k~58k 토큰(문자/4), 32k 안 비율 2.5~83.8%. SWE-Zero 전체 열에 valset id(rich 3006·3067·3105·3180) 12행, 대회 저장소 740행.
- 결과 (B) 패치 쌍 9행: 라이선스 OSI/CC-BY·F2P 있음·대회 저장소 제외 Python 합 37,282(SWE-rebench test 21,274 + V2 Python 7,210 + SWE-Gym 2,438 + SWE-bench-extra 6,360, 중복 제거 안 함). C1(1,000)은 SWE-rebench test와 100% 겹침. valset id는 rebench-V2 8·SWE-Gym-Raw 4(모두 rich, 이미 제외 행).
- `lora_native_resolved.jsonl`: 대회 Data 탭엔 없고, Kaggle 데이터셋 `dmitriigluzdov/gemma-4-serving-and-lora-verification-kit`(CC BY 4.0, 2026-10-20)에 있음(207,568,178 B, 103 궤적·55 과제, 생성 모델 gemma-4-31b-it-qat-w4a16-ct). `lora_build_notes.md`도 같은 곳. 대회 Data 탭에는 `sample_submission/adapters/{main_lora,tool_lora}`가 있음. 파일 본체(native 207 MB, 외부 B/B2 각 약 1.6~1.8 GB)는 받지 않음.
- 실패·수정 기록: 중첩 열(FAIL_TO_PASS)이 Range 리더에서 누락돼 `rr2.py`로 최상위 열 이름 처리; 첫 샘플 프로세스에서 hero/zero/nemo/smith HTTP 오류 → 재시도; 패치 열이 50 MB 상한을 넘는 셋은 표본으로 대체.
- 결론: 사실 수집만 했다. 판단은 reviewer.

## LoRA v3 1단계 준비 (t_101c783c)
상세: `docs/lora_v3_s1_prep.md` (single_v10 첫 두 메시지 26/26 바이트 동일, 후보 생성 112/214 중 105/197 resolved, 6144 이하 66%, 범위 변경으로 중단).

## LoRA v3 TPU 스모크 (카드 t_e2d1680d, 2026-11-06) — 판정용 학습 아님, 환경·대기열 확인
- **학습기**: damsolanke/gemma4-swe-kit 커밋 a9270ed `examples/tpu/` (Apache-2.0)를 `vendor/gemma4_swe_kit_tpu/examples/tpu/`에 수정 없이 복사(`diff -r` 원본 대비 0, LICENSE·NOTICE 동봉). 키트 테스트 `tests/test_tpu_example.py` 3 passed(커널 빌드, 런처의 모델·데이터 탐색, 학습기 단위; CPU).
- **스모크 데이터**: 키트 `lora_external_A.jsonl`(14 에피소드, sha256 `91e202b3…1aee4`, CC-BY-4.0)를 `src/lora_v3/smoke_adapt_A.py`로 키트 변환 형식에 맞춰 `g4kit-render-distill`(think, single, `--mask-error-turns tool`, max_len 8192, 시스템=v10 `system.md`, 사용자 템플릿=하네스 0.2.11 v10 예산 8.0분/28/80 + code-intel, 도구=v10 요청의 9개, 서빙 채팅 템플릿)로 렌더 → 79 창(train 71 / valid 8, 최대 8,104 토큰). 토크나이저 sha `cc8d3a0c…fe0f`(Kaggle 모델 v2와 동일). 마스크·형식은 스모크 수준.
- **오염 검사**(`src/lora_v3/smoke_contam.py`): 14 인스턴스가 valset_v1~v4·gate·traj12 합집합(110 id)과 0 겹침, 대회 4개 저장소 이름·텍스트 0.
- **데이터셋**: `weense/gemma4-lora-v3-smoke`(비공개) version 1, ready. 파일 sha256: train `d03d3f57…8455e0b`→(전체 `d03d3f57c71a64b48ba5da075de5cb11ff8ff9849c58628fa57c58b6d8455e0b`), valid `f88e1616…da45`, manifest `b55ae662…38d9d`.
- **커널**: `kernels/lora_v3_tpu_smoke/`(`build_kernel.py` 산출물 + 런처 가드 한 줄만 `8.5 * 3600`→`2.0 * 3600`으로 sed. 키트 코드 불변). 설정: `C2_CONFIGS=d:q,o,down@30-59@8k`, `SMOKE_RANK=32`, `SMOKE_ALPHA=32`, `C2_EPOCHS=1`, `C2_SWEEP=off`, 세션 타임아웃 9000초. kernel.py sha256 `b7c2be71…971d5`.
- **push 1회**: `weense/gemma4-lora-v3-tpu-smoke` version 1, 2026-11-06 01:08:30Z(10:08 KST). 직후 상태 QUEUED.

## t_b082510f (2026-11-06) LoRA v3 키트 궤적 → TPU 학습 데이터 + GPU 점검 커널 (CPU만, push/GPU/TPU 없음)
- **받은 것**: 키트 `dmitriigluzdov/gemma-4-serving-and-lora-verification-kit`(CC BY 4.0)의 native 103 + external B 729(4파트). sha는 `NOTICE.md` §13. 위치 `data/lora_v3_kit/`(git 제외).
- **[반려 1회차 반영, 커밋 아래] 고친 것 2가지**: (1) 호출 수를 하네스 예산과 같게 셈(`budget_calls`: submit_patch·get_status 제외, B 729/729에서 키트 `tool_calls` 필드와 일치). (2) 키트 `render.windows`가 학습 가능한 호출의 41.5%를 버리는 문제(설계 정정 3)를 `kit_build.windows2`로 고침(vendor는 그대로): 창 마지막 단위는 대상 토큰만 세고, 문맥은 2→1→0단위, 혼자서도 안 들어가는 단위만 건너뛰며 센다.
- **고른 것/제외**(`analysis/lora_v3_kit/build_report.json`): native 103 전부 렌더 성공(렌더 실패 0), B 729 중 httpx 6 제외, 호출(예산 기준) ≤ 28은 91개뿐이라 **상한을 40으로 넓힘**(>40 제외 0, 상한이 28이었다면 632개 제외), 평가 50(고정 시드 20261106, 학습과 저장소 겹침 없음)에서 겹치는 저장소 행 61 제외 → 학습 B 612. valset 텍스트 적중 0. 트리 대체: native는 키트 원본 103, B는 궤적 안 `find -maxdepth` 출력으로 부분 재구성(depth2 449 / depth1 163 / 없음 0).
- **렌더**: 시스템·첫 user는 v10 번들(single_v10) 렌더. 렌더러는 키트 `ChatRenderer` + 대회 serve 템플릿(`src/sft/gemma4_serve_chat_template.jinja`), 도구 응답 뒤에는 `<|channel>thought\n`. native 키트 prefix 1721개와 우리 렌더가 **전부 일치**(불일치 0, 보조 호출 45개는 제외). 첫 user는 native 103개 중 103개가 키트의 user와 일치(의도된 차이 2곳: "8.0 minutes"→"8 minutes", Code Intelligence 절 제거), system sha는 v10과 103/103.
- **결과**(max_len 8192): 학습 궤적 native 103 / B 612 (= 715), 창 train 4513 + valid 44, 손실 1 토큰 train **3,622,839** (valid 35,888), 오류 관찰 호출 마스킹 322턴. **학습 비율**: 학습 가능한 호출 22,408개 중 22,401개 학습 = **99.97%**(건너뜀 7: run_command 5, edit_file 1, write_file 1 — 혼자서도 창에 안 들어감). 도구별 학습/원본: run_command 13,337/13,342, read_file 4,822/4,822, write_file 2,277/2,278, edit_file 1,193/1,194, submit_patch 762/762, get_status 10/10. (키트 창 분할은 58.5%였다.) 불변식 위반 0(도구 응답 직후가 `<|channel>`이 아닌 곳 0, 사고 구간 안 손실 1 토큰 0, 손실 1 구간이 호출 1개가 아닌 곳 0, 8192 초과 0).
- **TPU 시간 추정**(키트 실측 2.80s / 창 2개 스텝 기준, 2 epoch): 4513창 ÷ 2 × 2.80s ≈ 1.75h/epoch → 약 3.5h(+ 적재·저장 여유). TPU 카드가 쿼터와 함께 다시 확인한다.
- **TPU 데이터셋 폴더** `data/lora_v3_tpu_ds/`(비공개 `weense/gemma4-lora-v3-data`, variant `think8k`): vendor `prep_data.py` 그대로 사용(`src/lora_v3/make_tpu_dataset.sh`). 업로드는 TPU 카드(t_79eaf412)가 한다.
- **오염**(`analysis/lora_v3_kit/contamination_check.py` → `contamination.json`): 대회 저장소·포크 0, valset(V4∪V2∪V3b) id·PR 번호 0(학습 창 4557개 + 평가 첫 상태 50개 검사), 학습↔평가 저장소 겹침 0, 인스턴스 겹침 0. 목록 `analysis/lora_v3_kit/instances_{train,eval}.txt`(715 / 50). 평가의 중간 상태 30개는 우리 v10 트레이스(평가 전용, 학습 안 함)라서 검사 대상이 아니다.
- **점검 커널** `kernels/lora_v3_verify/`(`src/make_lora_v3_verify_kernel.py` + `src/lora_v3/verify_template.py`; 판정 함수 `src/lora_v3/verify_summary.py`를 그대로 내장): 1) v10 어댑터 없음 서버 → 6과제 실하네스(rich_3905/3006/3718/3063/3934/3454), 2) v10+어댑터 1개 서버(`kernel_sources`=TPU 커널, sha256 검사) → 부착 확인 → 오프라인 G1/G2/G5(첫 상태 50 + 중간 상태 30, base와 lora를 같은 서버·v10 sampling) → 같은 6과제 실하네스. **사전 등록 판정**: G1·G2·G5 통과 AND 시간비(어댑터/없음, 6과제 평균의 비) ≤ 1.15 AND 하네스 오류 0(양 arm) → PASS, 아니면 FAIL + 미달 항목; 측정 못 한 항목은 미달로 센다. 상한 합 230분(≤ 4h): setup 10 + 서버 18 + 하네스 78 + 서버 18 + 오프라인 25 + 하네스 78 + 마무리 3. private, internet off, GPU L4. 어댑터 sha를 고정해 만들려면 TPU 학습 후 `--adapter-sha256 <sha>`(고정 안 하면 `--unpinned`, 이 경우 커널이 실서버에서 시작 단계에서 중단).
- **테스트**: `tests/lora_v3/run_kit_tests.sh -q` → 26 passed (마스크 5, 렌더 prefix/첫 메시지 3, 호출 수 2(키트 필드 729/729), 창 4(모든 flag=1 단위가 정확히 1번 + 키트 `windows`로 되돌리면 실패하는 변이 확인 + 혼자 안 들어가는 단위만 건너뜀 + 렌더 파일 학습 비율 ≥ 99%), manifest 해시 + 변조 음성 대조, 선택 규칙, 오염, vendor, 판정, 커널 DRYRUN 완주 + 느린 어댑터/긴 사고/잘못된 sha 음성 3종, 메타데이터, 결정성). 회귀: tests/sft 41 passed, tests/lora_p1 57 passed 1 skipped 1 failed(`test_kernel_generator_is_deterministic`, 원래 실패하던 1건), tests/lora_v3/test_lora_v3.py 18 passed 1 skipped.
- **GPU 카드 주의**: 점검 커널의 ABORT는 `SystemExit(0)`으로 끝나 Kaggle에 '완료'로 보인다. 커널 상태 말고 `run_meta.final`과 verdict로 판정해야 한다.
- 실행하지 않은 것: GPU/TPU/Kaggle push/제출. 실서버 경로(vLLM 기동, 실 Evaluator)는 DRYRUN이 가짜로 대체하므로 **GPU에서 처음 검증된다**(구성 객체 `EvalConfig`/`Evaluator`는 DRYRUN에서도 생성해 본다).

## t_79eaf412 (2026-11-06) LoRA v3 TPU 학습 커널 준비 — **push 거부됨(TPU 동시 세션 1개 한도), 학습 미실행**
- vendor 19파일 `check_vendor.py --list` diff 0(a9270ed). 키트 `tests/test_tpu_example.py` 3 passed(upstream clone, CPU).
- 데이터셋 `weense/gemma4-lora-v3-data` 비공개 업로드(ready). 다운로드 재해시: train `46e2568f27ac89ad…`, valid `16d954051cbb1c33…`, manifest `36e9c128…` = 로컬과 일치, isPrivate true.
- 커널 `kernels/lora_v3_tpu_train/`(build_kernel.py 산출물, 코드 불변): C2_CONFIGS=`d:q,o,down@30-59@8k`, RANK/ALPHA 32/32, EPOCHS 2, SWEEP auto, 세션 32000s. kernel.py sha256 `c6beaf87…ccbb7`. CPU 점검 `analysis/lora_v3_tpu/cpu_check.py`(설정 파싱, C2_FAKE_OOM 규칙): 통과. Tunix/Qwix 전체 CPU 경로는 로컬에 tunix가 없어 못 돌림.
- push 시도 2026-11-06 02:00:44Z: `Kernel push error: Maximum batch TPU session count of 1 reached.` 원인: 스모크 커널 `weense/gemma4-lora-v3-tpu-smoke`(t_e2d1680d, 10:08 KST push)가 여전히 QUEUED. 새 버전 생성 안 됨(push 0회 소진).

## v45_ruleslim · v46_argguard 규칙 좁히기 번들 준비 + 규칙 준수 측정 (t_21223e29, 2026-11-06, GPU 0·대회 제출 없음·git push 없음)

**배경**: 사용자 "준비만해두자". 영상(storycompiler 824)의 '금지 규칙과 성공 기준이 출력을 좁힌다'를 번들에 적용. 제출 여부는 사용자가 정한다.

**측정** `analysis/rule_compliance_v10.py`(트레이스 glob 인자 지원, 결과 `analysis/v45_46_prep_local/rule_compliance_v10.txt`, 판정 정의는 스크립트 머리말). 대상 v10 GPU 트레이스 71실행(`data/compare_*_gpu/compare/v10_temp10/traces`), 채점은 `results/compare_*/v4_grade_v10_temp10.jsonl`(같은 과제 id가 세트마다 있어 세트별로 짝지음).
- 71실행 / 1,550호출 / 해결 32/71. 도구: run_command 634, read_file 456, edit_file 216, write_file 140, submit_patch 95, get_status 9.
- 인수 깨짐(백틱 또는 `start_line:` 또는 `, end_line`): **119회(7.7%), 에이전트 시간 7.4%**(1270 s / 17,187 s). edit_file 71(3.9%), write_file 24(2.6%), read_file 24(0.9%).
- edit_file 필수 인수(old_string) 누락 82회: 백틱 79%(65/82) vs 정상 134회 4.5%. write_file filepath 누락 23회: 백틱 91%, 역슬래시 78% vs 정상 117회 3%, 20%.
- 규칙 위반(실행 수): bare pytest 0, /workspace 밖 0, 그래프 도구 0, 12번째 호출까지 편집 없음 **21**, 20번째 호출 뒤 탐색 21, submit 뒤 호출 28, submit 없이 끝남 10.
- **reviewer 값과 다른 곳**: 인수 깨짐 119(reviewer 118), 12번째 호출까지 편집 없음 21(reviewer 19). 나머지는 모두 일치. 판정 기준은 바꾸지 않았고 원인은 미확인.

**번들** (기준 v10_temp10 zip `b217467b…0e08`, 종류: 프롬프트, 문구는 명세 그대로)
| 번들 | diff −r | zip sha256 (2회 빌드 동일) | check_h0211 | presubmit | e4b 파싱 오류 | submit_patch | 노트북 v1 / 출력 sha |
|---|---|---|---|---|---|---|---|
| v45_ruleslim | system.md 4행 교체 1 + 40·41·43행 삭제 3 (`4c4`, `40,41d39`, `43d40`) | `f215cf468c9d6fbaf3aee3441be33d480266839e46b2264f33195bc93a9d4004` (2878 B) | PASS | 1~6·8 PASS, 7 FAIL | 0/2 | 2/2 | COMPLETE / 일치, sha256 OK |
| v46_argguard | system.md 15행 뒤 삽입 2 (`15a16,17`) | `bc0237f3675090288de0ee01b06c0bdf5bd51e6fad5cef8e2209f350500fb311` (3261 B) | PASS | 1~6·8 PASS, 7 FAIL | 0/2 | 2/2 | COMPLETE / 일치, sha256 OK |

- presubmit [7] FAIL 이유: 오늘(UTC 2026-11-06) 제출 슬롯이 이미 1건 사용됨(제출 21건). 이 카드는 제출하지 않았다. [5]는 CHANGES.md 첫 줄을 `기준: v10_temp10`(콜론)으로 써야 읽힘(스크립트가 `기준:` 정규식 사용).
- **로컬 e4b**(비교 불가, 판정 안 씀; rich_3535·rich_3772 × 2번들, 비교 커널 actbatch 템플릿): 파싱 오류 0/4, 하네스 오류 0, submit_patch 호출 4/4(각 1회). 호출 수 v45 11·7, v46 11·6. 측정 스크립트를 e4b 트레이스에 돌린 결과 **인수 깨짐 호출 v45 0/20, v46 0/19**, 필수 인수 누락 0 — e4b에서는 깨짐이 거의 안 나서 v46 효과를 볼 수 없다(참고값). 기록 `analysis/v45_46_prep_local/{records.jsonl,rule_compliance_e4b_*.txt}`.
- **제출 노트북**: `src/make_submit_kernel.py`에 번들 목록 + 헤더 분기만 추가. 기존 제출 노트북 전부 재생성 → git 변화 0. push 전 확인 GPU off·internet off·private·대회 source·EXPECTED=zip sha. push 번들당 1회(CPU), 둘 다 version 1 COMPLETE, 출력 submission.zip sha = 로컬 zip, 로그 "sha256 OK" 1회(`analysis/v45_46_prep_local/nb_out/*/*.log`).

**주의**: LB·V4 미측정이며 효과 주장은 없다. 제출 여부는 사용자가 정한다. 변경 파일: analysis/rule_compliance_v10.py, analysis/v45_46_prep_local/, submissions/v45_ruleslim·v46_argguard{/,.CHANGES.md,.zip(git 제외)}, kernels/submit_v45_ruleslim·submit_v46_argguard, src/make_submit_kernel.py, 이 절.

## 비교 1 GPU 결과: v10 / v31_act / v32_batch × rich 11과제 (t_6af6b9c4)

**최종: v31_act = `DISCARD: 지시 불이행`, v32_batch = `DISCARD: 지시 불이행`** (`results/compare_actbatch/report.txt` 출력 그대로, 판정 수치·규칙 변경 없음). v10 유지. 시간을 버는 방향(지시 변경으로 heavy 스텝·LLM 턴을 줄이기)은 이 31B에서 작동하지 않아 접는다. 비교 2(도구 상한 34)는 설계하지 않는다.

**1. push**: `kaggle kernels push -p kernels/compare_actbatch` **1회**, 2026-11-07 09:31:30 KST, 커널 `weense/gemma4-compare-actbatch` 버전 1, 세션 한도 거부 **0회**. push 전 확인 5항목 일치(실행 중 GPU 세션 없음 / 커널 py sha `58c0bc70…4900` / zip sha v10 `b217467b…0e08`, v31 `de12ef27…4d36d9`, v32 `95673e00…3f67` / private·인터넷 off·GPU·NvidiaL4 / `TOTAL_LIMIT = 240 * 60`).
**2. 실행**: 33실행 전부 status=done, 완주 **11/11**, 하네스 오류 0, 파서 오류 0/0/0. 커널 벽시계 **10789초(179.8분 = 3.0h)**(예상 3.2h 이내). 쿼터는 2배 차감으로 약 6.0h 사용(남은 주간 쿼터는 확인 불가, 초기화 직후 사용 0으로 기록). 출력 `data/compare_actbatch_gpu/`(git 제외).
**3. 측정 조건**: 번들 3개 순차 회전, V4 중 rich 11과제(대조 3 포함), L4×4, `gemma-4-31b-it-qat-w4a16-ct`, vLLM 하네스 기본 서빙, 번들 자체 eval_config(8분/28도구/턴 상한 max_turns 80, 세 번들 동일), sampling은 세 번들 모두 configs/sampling.yaml(temperature 1.0, top_p 0.95, max_output_tokens 8192, thinking_budget 4096·include_thoughts true)에 서빙 기본 top_k 64·top_p 0.95, 실행 회차 1. 해결 수는 로컬 `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`(`results/compare_actbatch/v4_grade_*.jsonl`; 빈 패치 과제는 패치 파일이 없어 미해결 줄을 `_merge.py`가 추가 → `m5_*.jsonl`). 커널 resolved와 33실행 모두 일치.

**4. v31_act ①~⑤** (v10 대비)
| 항목 | 기준 | v10 | v31 | 결과 |
|---|---|---|---|---|
| ① heavy 스텝 합 | ≤ 0.5×v10 (4.0) | 8 | 8 | FAIL |
| ② 스텝당 completion 토큰 | ≤ 0.8×v10 (266.9) | 333.6 | 371.8 | FAIL |
| ③ python 실행 수(참고) | ≥ 1.3×v10이면 증거 | 3.82 | 3.73 (0.98×) | 증거 아님 |
| ④ 평균 시간 | ≤ 0.90×v10 (273.9s) | 304.3s | 301.7s | FAIL |
| ⑤ 하네스 오류 0 / 대조 해결 ≥ v10−1 | | 0 / 3 | 0 / 3 | PASS |
→ ①②가 둘 다 미달이라 `DISCARD: 지시 불이행`. 해결 수 4/11 vs 4/11.

**5. v32_batch ①~④** (v10 대비)
| 항목 | 기준 | v10 | v32 | 결과 |
|---|---|---|---|---|
| ① 다중 호출 턴 비율 | ≥ 0.20 | 0/274 | 0/273 = 0.000 | FAIL |
| ② 실행당 LLM 턴 | ≤ 0.85×v10 (21.95) | 25.82 | 25.73 | FAIL |
| ③ 평균 시간 | ≤ 0.90×v10 (273.9s) | 304.3s | 293.3s | FAIL |
| ④ (a)하네스 0 (b)파서 ≤ v10+1 (c)깨진 인수 발생 과제 ≤ v10+2 (d)대조 ≥ v10−1 | | | 0 / 0 / 4(v10 7) / 3(v10 3) | PASS |
→ ①이 미달이라 `DISCARD: 지시 불이행`. 해결 수 3/11 vs 4/11. 다중 호출 턴이 33실행 어디에도 없었다(0/273). 31B는 "한 턴에 여러 호출" 지시를 전혀 따르지 않았다. 참고: 깨진 인수 합계 v10 10 / v31 3 / v32 14, cross_call_absorb 0/0/0, 60초 스텝 7/10/10.
**6. 해석(참고)**: 두 번들 모두 지시가 행동을 바꾸지 못했고(heavy·다중 호출·LLM 턴 불변), 시간 차(−0.9%, −3.6%)는 잡음 수준이다. 해결 수 차이(4/4/3)도 11과제 1회라 판정에 쓰지 않는다. 잡음 참고(`--noise-ref`): `results/compare_actbatch/noise_ref.txt`.

**7. 과제별 표** (시간(예산 종료 사유) / heavy / 다중 호출 턴 / LLM 턴 / 해결) — `results/compare_actbatch/table.md`
| 과제 | v10_temp10 시간/heavy/다중/LLM/해결 | v31_act 시간/heavy/다중/LLM/해결 | v32_batch 시간/heavy/다중/LLM/해결 |
|---|---|---|---|
| rich_3006 | 145s(none) / 0 / 0 / 24 / O | 99s(none) / 0 / 0 / 24 / O | 114s(none) / 0 / 0 / 20 / O |
| rich_3063 | 480s(tool) / 3 / 0 / 28 / O | 480s(time) / 2 / 0 / 25 / X | 343s(tool) / 1 / 0 / 31 / X |
| rich_3468 | 401s(tool) / 1 / 0 / 31 / X | 438s(tool) / 0 / 0 / 33 / X | 300s(none) / 0 / 0 / 29 / X |
| rich_3521 | 480s(time) / 2 / 0 / 19 / X | 382s(none) / 2 / 0 / 30 / O | 365s(none) / 2 / 0 / 30 / X |
| rich_3535 | 188s(none) / 0 / 0 / 14 / X | 126s(none) / 1 / 0 / 14 / X | 367s(none) / 2 / 0 / 20 / X |
| rich_3718 | 150s(none) / 0 / 0 / 23 / O | 174s(none) / 0 / 0 / 23 / O | 218s(none) / 0 / 0 / 27 / O |
| rich_3772 | 359s(tool) / 1 / 0 / 31 / X | 281s(none) / 1 / 0 / 15 / X | 397s(tool) / 1 / 0 / 35 / X |
| rich_3905 | 86s(none) / 0 / 0 / 16 / O | 100s(none) / 0 / 0 / 19 / O | 47s(none) / 0 / 0 / 13 / O |
| rich_3934 | 368s(tool) / 1 / 0 / 32 / X | 480s(time) / 2 / 0 / 22 / X | 480s(none) / 2 / 0 / 17 / X |
| rich_3935 | 404s(tool) / 0 / 0 / 34 / X | 468s(tool) / 0 / 0 / 32 / X | 275s(tool) / 0 / 0 / 31 / X |
| rich_3942 | 286s(tool) / 0 / 0 / 32 / X | 291s(tool) / 0 / 0 / 30 / X | 321s(tool) / 0 / 0 / 30 / X |

**8. 실패 분류(AGENTS §4)** — 미해결 과제 수. 로그: `data/compare_actbatch_gpu/compare/<번들>/logs|test_outputs/<과제>.log`
| 분류 | v10 (7) | v31 (7) | v32 (8) |
|---|---|---|---|
| 빈 패치 | 1 (rich_3521) | 0 | 0 |
| 패치 적용 실패 | 0 | 0 | 1 (rich_3934)† |
| 테스트 실패 | 6 (3468, 3535, 3772, 3934, 3935, 3942) | 7 (3063, 3468, 3535, 3772*, 3934, 3935, 3942) | 7 (3063, 3468, 3521, 3535, 3772, 3935, 3942) |
| 시간·예산 초과 | 0 (빈 패치 1건은 시간 종료) | 0 (3063·3934는 시간 종료 후 패치가 있어 테스트 실패로 분류) | 0 |
| 도구 루프·형식 오류 | 0 | 0 | 0 |
\* v31 rich_3772 채점은 exit 137(205초, 채점 컨테이너 종료). 하네스 오류 표시는 없었고 미해결로 센다. 리뷰어 독립 재채점에서도 같은 결과(137, 204.9초)로 재현됐다.
† v32 rich_3934: `corrupt patch at line 11`(v4_grade_v32_batch.jsonl 6행). 에이전트 스크립트가 남긴 output.bin·output.txt가 패치에 들어갔고 output.txt의 ANSI·CR이 diff를 깨뜨려, 소스 수정과 무관하게 0점이다. 같은 증상이 compare_v22의 v10에도 1건 있었다.

## t_79eaf412 결과 (2026-11-07/08) LoRA v3 TPU 학습 완료 — 어댑터 `ckpt_final` (판정용 평가는 아직 없음)
- push 1회: `weense/gemma4-lora-v3-tpu-train` v1, 2026-11-06T02:09:46Z. 재push 없음. 상태 QUEUED→RUNNING(세션 시작 약 13:35Z 11/07, 대기 약 35.4h; reviewer가 한도를 48h로 연장)→COMPLETE(18:15Z 이전 확인).
- 세션 벽시계 15,473s(4.30h, 학습 3.36h, sweep 1,800s 포함 아님 별도). TPU v5e-8 쿼터 사용 추정 ≈ 4.3h(주간 30h 한도 기준 약 14%).
- 설정: 구성 d(q,o,down / layers 30-59 / think8k), r=32 α=32, peak lr 2e-4(sweep 300스텝: 2e-4 val 0.2558 < 1e-4 0.2571 < 4e-4 0.2685), 2 epoch, batch 2, 학습 창 4,513, 4,514 스텝(epoch당 2,257), 처리 창 9,026, median 2.801 s/스텝. 오류 0, `final_verify_pass` true, 가드 종료 아님.
- 학습 손실(스텝 단위, 값이 거친 배치별): 첫 스텝 0.674 / 마지막 0.247; 처음 50스텝 평균 0.349 → 마지막 50스텝 평균 0.118.
- 검증 손실(valid 44창, 타깃 35,888토큰): 기준 0.6723 → 1000창 0.2518 → 4000창 0.2322 → 8001창 0.2214 → 9001창 0.2220 → final 0.2213. 마지막 3개 체크포인트에서 평탄(0.2214/0.2220/0.2213).
- 어댑터 sha256: `adapter_model.safetensors` 03c86bb9781669ae07071148350f53dd3e996bb971709e5d6aedfde87bf57666 (108,980,640B), `adapter_config.json` 9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837. base_model_name_or_path `google/gemma-4-31b-it-qat-w4a16-ct`, r32 α32, target down/o/q_proj, layers 30-59.
- 키 검사(`outputs/lora_v3_tpu/check_peft_keys_metrics.py`): 180키 = 30층×3모듈×A/B, 대상·층 밖 키 0, 모듈·층마다 A·B 한 쌍, dtype BF16, 형상 [r,in]/[out,r] → PASS. (실제 vLLM 로드는 GPU 점검 커널 몫, 미실행.)
- 산출물: `outputs/lora_v3_tpu/`(ckpt_*·resume·log는 .gitignore, train_out/metrics.json 등은 추적). 이 학습 결과는 V4 평가를 받지 않았으므로 개선 주장 없음. 다음은 어댑터 sha를 고정한 점검 커널(GPU 승인 필요).

## LoRA v3 GPU 점검 push (t_c5a951d2) — 완료: FAIL (G2 미달)
**1. push**: `weense/gemma4-lora-v3-verify` 버전 1, 2026-11-07T18:27:37Z(11/8 03:27 KST), "Kernel version 1 successfully pushed", 세션 한도 거부 0회, 두 번째 push 없음. 비교 1(t_6af6b9c4) done, 쿼터 11/7 초기화 후 6h 사용 추정(남은 약 24h ≥ 8h).
**2. 커널 고정**: `make_lora_v3_verify_kernel.py --tpu-kernel-id weense/gemma4-lora-v3-tpu-train --adapter-sha256 03c86bb9…7666`로 재생성. 93b1cee 대비 diff는 TPU_KERNEL_SLUG, EXPECTED_ADAPTER_SHA, metadata kernel_sources 세 곳뿐. 새 py sha256 `41f03ee12e2f2b104025ac3a3841c10f583953086c9438aecf1e97ae05a36882`, metadata sha256 `b33f4ca54ba04e2d561a1e717ce02b758fd5b9c42f6e8a4ee741bef0d8cb194b`. metadata: private, internet off, GPU, NvidiaL4.
**3. 결과**(run_meta.final=completed, B_adapter ok, 총 4553s). 상세 `results/lora_v3_verify/report.txt`(원자료 raw/는 .gitignore).
- G1 97.5→98.75%(+1.25pp) 통과. G2 사고 응답 비율 73.75→63.75%(-10pp, 기준 -5pp) 미달, 사고 토큰 중앙값 164→217(비 1.323, 상한 1.3) 미달. G5 190→214.5(비 1.129 ≤1.15) 통과.
- 6과제(rich): 시간 비 1.099(평균 235.3→258.5s; 과제별 0.28~2.84, 중앙값 1.46), 하네스 오류 0, 해결 base 4 / lora 3(참고, n=6).
- **판정 FAIL(G2). LoRA v3 종료.** v44_lora 번들·LB 제출 없음. 개선 주장 없음.

## v47_notes 준비: 압축 요약기 대응 지시 1줄 + 요약기 동작 확인 (t_eb5fe13c, 2026-11-08, GPU 0·대회 제출 없음·git push 없음)

**배경**: 사용자 "압축대응 지시 준비만해보고"(공개 토론 754783·756336). 제출 여부는 사용자가 정한다.

**1. 요약기 원문(코드 읽기만)**: 하네스 wheel `data/wheelhouse_v0211/google_adk-1.36.1-py3-none-any.whl`(sha256 `1a2f6868…31a0`; `.venv_h0211`에 설치된 파일과 `diff` 동일) 안 `google/adk/apps/llm_event_summarizer.py`, `LlmEventSummarizer._format_events_for_prompt` 73–81행:
`for event in events: if event.content and event.content.parts: for part in event.content.parts: if part.text: formatted_history.append(f'{event.author}: {part.text}')` → `'\n'.join`. 프롬프트는 같은 파일 49–55행 기본 템플릿("summarize … key information and decisions made, unresolved questions or tasks … concise").
- **(a) 예.** `part.text`가 빈 part(function_call·function_response)는 `if part.text:`에서 걸러져 요약 입력에 없다. 도구 이름·인수·출력은 요약 입력에 한 글자도 안 들어간다.
- **(b) 예(코드상).** `part.thought`를 검사하는 곳이 없어 `thought=True`인 part도 `part.text`가 있으면 `"{author}: {text}"`로 들어간다. 반면 정상 대화 경로는 사고를 뺀다(`flows/llm_flows/contents.py` 636–637행 "Exclude thoughts from the context" 쪽). 번들은 `include_thoughts=True, thinking_budget=4096`(check_bundle (e2): 모델 `_adk_include_thoughts=True`)이고 로컬 e4b 트레이스에도 사고가 `extra.event_type="thinking"` 스텝 메시지로 남는다. 그래서 사고 안에 적은 내용은 요약 입력에 들어간다. **미확인**: 31B+vLLM(reasoning_parser gemma4)이 사고를 실제 `thought=True` part로 세션 이벤트에 넣는지는 이 카드에서 코드로만 봤고 GPU 이벤트 덤프는 보지 않았다.
- **(c) 요약 뒤 대화** (`apps/compaction.py`, `flows/llm_flows/contents.py` `_process_compaction_events` 325–418행): 요약 이벤트는 `author='model'`, role `model`, 범위 `[첫 이벤트 timestamp, 마지막 이벤트 timestamp]`. 요약 범위 안의 원본 이벤트는 대화에서 전부 빠지고, 범위 뒤 이벤트만 원본으로 남는다. 하네스 설정은 두 방식이 모두 켜져 있다(`kernels/abv2_v9v10/abv2_v9v10.py` 296행: compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5). 토큰 경로(`_run_compaction_for_token_threshold_config`, 425–472행)는 마지막 프롬프트 토큰이 14,336 이상일 때 발동하고, **마지막 5개 원본 이벤트를 남기고** 앞쪽 전부(첫 사용자 과제문 포함)를 요약한다. 단 retained 이벤트의 function_response가 요약쪽 function_call과 짝이 깨지면 분할점을 더 앞으로 당기고(389–422행), 응답 없는 function_call은 요약하지 않는다. 직전 요약이 있으면 그 요약문을 맨 앞 `model` 이벤트로 넣어 다시 요약한다(롤링, 244–296행) — 따라서 첫 요약에서 빠진 도구 결과는 이후 요약에서도 복구되지 않는다. 슬라이딩 경로(interval 5/overlap 2)는 `invocation_id` 단위라 하네스에서 한 과제가 invocation 몇 개인지는 이 카드에서 확인하지 않았다.
- 결론(결과 그대로): (a)는 토론과 일치. (b)는 코드상 "들어간다"이므로 사고에 적은 파일 경로·원인도 요약에 남을 수 있어, 새 1줄이 사고 밖 평문을 요구하는 것이 필요한지는 reviewer가 정한다. 번들은 지시대로 만들었다.

**2. 번들** `submissions/v47_notes`(기준 v10_temp10 zip `b217467b…0e08`, 종류: 프롬프트): `diff -r submissions/v10_temp10 submissions/v47_notes` = `prompts/system.md 12a13`(삽입 1행, 문구는 명세 그대로). 나머지 3파일 v10과 바이트 동일. zip 3177 B sha256 `784f0883825ea82e6ba1617e7c1bfc5146266e146690e610462f6f456bada01a`(2회 빌드 동일, presubmit [2]도 동일).

**3. 검사**: check_bundle_h0211 PASS. presubmit 1·2·3·4·5·8 PASS(오염 토큰 0, 허용 3건은 일반어), [6] 노트북 push 뒤 PASS(COMPLETE). [7] FAIL: 오늘(UTC 2026-11-08) 제출 슬롯 1건 사용(v46_argguard 58109935 PENDING) — 정상. 이 카드는 제출하지 않았다.

**4. 로컬 e4b**(ollama gemma4:e4b 별칭, `tests/compare/run_local.sh` + actbatch 템플릿 커널, rich_3535·rich_3772 × {v10_temp10, v47_notes} = 4실행 761.5초, **§1-2 비교 불가·판정에 안 씀**): 파싱 오류 0/4, 하네스 오류 0, submit_patch 4/4(각 1회). 도구 호출 v10 16·8, v47 17·13. 도구 호출이 있는 에이전트 스텝 중 **일반 텍스트(사고 제외)를 동반한 비율** v10 1/26(3.8%), v47 1/32(3.1%) — 정의는 `analysis/v47_notes_local/text_before_tool.py` 머리말(트레이스 `extra.event_type`이 `thinking`이면 사고, `text`면 평문). e4b에서는 새 지시를 따라 평문을 늘리는 효과가 보이지 않았다(n=2과제, 참고값). 기록 `analysis/v47_notes_local/{records.jsonl,text_before_tool_e4b.txt}`.

**5. 제출 노트북**: `src/make_submit_kernel.py`에 번들 목록 + 헤더 분기만 추가. `kernels/submit_*` 전체를 각 파일의 EXPECTED로 재생성 → 기존 노트북 git 변화 0. push 전 확인 GPU off·internet off·private·대회 source·EXPECTED=zip sha. `kaggle kernels push` 1회(CPU), version 1 COMPLETE, 출력 submission.zip sha256 = 로컬 zip(`784f0883…a01a`), 로그 "sha256 OK" 1회(`analysis/v47_notes_local/nb_out/*.log`).

**주의**: LB·V4 미측정이며 효과 주장은 없다. 변경 파일: submissions/v47_notes{/,.CHANGES.md,.zip(git 제외)}, kernels/submit_v47_notes, src/make_submit_kernel.py, analysis/v47_notes_local/, 이 절.

## LoRA v4 데이터 준비 (카드 t_cce6e649, 2026-11-08, CPU만·push 없음)
- 상세와 전체 숫자: `docs/lora_v4_prep.md`. 코드 `src/lora_v4/`, 커널 `kernels/lora_v4_tpu_train/`(kernel.py sha `2ec8c95a…`, 시간 추정 1.81h)·`kernels/lora_v4_verify/`(unpinned), 테스트 `tests/lora_v4/`(32 통과).
- 키트 native 103(main 1,721턴) → 턴마다 창 1,600개(train 1,368 / valid 232, 검증 저장소 6). k>0 창은 생성 머리 H(3토큰)를 문맥에서 빼 손실 1로 둔다(리뷰 r1 R10), k>0 창은 이력 단위 ≥ 1(R11). 손실 1 = 생성 출력 전체 + k>0 창마다 H(train 352,377 토큰). 오류 97·가림 4(겹침 1)는 창 없음, 21턴은 건너뜀(8192 초과 7 + 이력 0단위 14).
- 명세와 다른 점: main 중 300턴은 ADK 압축 이후(첫 user = 요약). 각 요청의 messages를 그대로 렌더하고 머리는 키트가 서빙한 것을 썼다(원래 과제 턴 1,326창 / 압축 이후 274창, reviewer 승인).
- 위험: 키트 prefix는 k>0에서 `<|channel>thought\n`으로 끝나는데 v10 실서빙 프롬프트에는 없다(기록 prompt_tokens와 Δ 0으로 확인). R10으로 이 머리를 손실 1로 학습하고 G6이 효과를 잰다.
- mid 30 수정: 트레이스 thinking message를 reasoning으로 넣어 채널 30/30, Δ 중앙 0(옛 형식 −12). v3 원자료를 v4 판정에 넣으면 FAIL(G2-initial 1.387, G5-initial 1.290, 시간 중앙값 1.464, G6 23/150 vs 3/133).

## v48_idris24(공개 Idris v24 그대로) + v49_topk64(v10 + top_k 64) 준비 (t_39ac01b5, 2026-11-09, GPU 0·대회 제출 0·git push 없음)

**배경**: 사용자 "일단 준비만 해보자". 제출 여부는 사용자가 정한다. 효과 주장 없음(LB·V4 미측정, 우리 쪽).

**1. 번들·zip**
- `submissions/v48_idris24`: Kaggle 데이터셋 `muhammedidris28/gemma4-agent-runs`(Apache-2.0, MUHAMMED IDRIS BIN YACOOB)의 `agents/v24/` 4파일을 그대로 복사. 원본과 `diff -r` 출력 없음. 데이터셋 버전 번호는 API로 얻지 못했고(목록·메타데이터·Python API 모두 필드 없음) lastUpdated 2026-10-20 17:10:55 UTC와 받은 시각(2026-11-09 02:3x UTC)을 CHANGES에 적었다. 파일 sha256: agent.yaml `6ad913b0…5227`, configs/sampling.yaml `63005688…3f6`, eval_config.yaml `916cf6cb…c531`, prompts/system.md `7163e664…ba90`(전체 값은 CHANGES). zip 2,404 B sha256 `7c9766b478abb51519ba6fec8c53e0e3d8404343f092378da1aaadfd04df37f1` (2회 빌드 동일).
- `submissions/v49_topk64`(기준 v10_temp10 zip `b217467b…0e08`, 종류: sampling): `diff -r submissions/v10_temp10 submissions/v49_topk64` = configs/sampling.yaml `2a3 > top_k: 64` 한 줄뿐. v24 sampling.yaml과 바이트 동일. zip 3,038 B sha256 `787cf536262593927f93f5160fd555b2e6928d161c147005106080602a8004a6` (2회 빌드 동일).
- v24 vs v10 재확인: agent.yaml = v36_nograph와 동일, eval_config = v10과 동일, sampling = v10 + top_k 1행, system.md 553단어 전면 재작성(v10과 68줄 차이).

**2. 검사** (`analysis/v48_49_local/presubmit_*.txt`)
| | check_bundle_h0211 | [1] | [2] | [3] | [4] 오염 | [5] | [6] | [7] | [8] |
|---|---|---|---|---|---|---|---|---|---|
| v48 | PASS | PASS | PASS | PASS | **FAIL** | PASS | PASS | FAIL | PASS |
| v49 | PASS | PASS | PASS | PASS | PASS(0개) | PASS | PASS | FAIL | PASS |
- v48 [4] FAIL: 과제 특이 토큰 2개 `test_file`(fastapi_11194·14371·14953, rich_4077)·`test_name`(fastapi_14262). 위치는 system.md 26행 `pytest tests/test_file.py -k test_name -q`의 자리표시 이름이다. 과제 식별자가 아니라 일반 관용어로 보이지만 ALLOW_TOKENS에 넣는 것은 정책 결정이라 **고치지 않았다**(원본 무수정 원칙, 체크 도구도 그대로). 허용 여부는 reviewer가 정한다.
- [7] FAIL: 오늘(UTC 2026-11-09) 제출 1건(58144872 v46_argguard 재제출 PENDING) — 정상. 제출하지 않았다.
- [5]를 읽히려고 v48 CHANGES에 "(비교 기준) 기준: v10_temp10" 줄을 별도로 달았다(번들은 v10에서 만든 것이 아니라 공개 복사본이며 참고용 diff).

**3. top_k 전달 확인** (`analysis/v48_49_local/`: logproxy.py, mkcmp.py, proxy.jsonl, records.jsonl, topk_check.txt, e4b_summary.txt)
- 방법: 하네스 LiteLLM → 로깅 프록시(포트 11501, 요청 본문 기록) → ollama(`gemma-4-31b-it-qat-w4a16-ct` 별칭 = e4b). `tests/compare/run_local.sh` + actbatch 템플릿 커널(`drop_params=True` 포함 하네스 경로 그대로), rich_3535·rich_3772 × {v48, v49} = 4실행. **§1-2 비교 불가·판정에 안 씀.**
- **결과: top_k가 요청 본문에 들어간다.** 요청 63건 중 60건에 `top_k: 64.0`. 첫 요청 본문(messages·tools 제외) 원문:
  `{"model": "gemma-4-31b-it-qat-w4a16-ct", "max_completion_tokens": 8192, "temperature": 1.0, "top_p": 0.95, "chat_template_kwargs": {"enable_thinking": true}, "thinking_token_budget": 4096, "top_k": 64.0}`
- top_k 없는 3건은 `messages` 1개짜리 요청으로 본문 키가 `chat_template_kwargs, messages, model, thinking_token_budget`뿐이다(temperature·top_p·max_completion_tokens도 없음). ADK 압축 요약기 호출로 보이며(추정, 요청 내용은 확인하지 않음) 요약 호출은 샘플링 설정 없이 나간다 → v48·v49의 top_k는 에이전트 턴에만 적용된다. (v10의 temperature·top_p도 같다.)
- 형식: 값이 정수 64가 아니라 `64.0`(float)이다. vLLM이 이를 받아들이는지는 GPU 없이 확인하지 못했다(한계; 값이 위 경로에서 drop되지는 않는다). ollama 쪽 적용 여부도 보지 않았다 — 이것은 LiteLLM 아웃바운드 본문이다.
- e4b 4실행(참고): 파싱 오류 0/4, 하네스 오류 0, submit_patch 4/4(각 1회, 제출 뒤 추가 호출 0). 도구 호출 v48 18·9, v49 8·13. (e4b_summary.txt의 시각 기준 번들별 요청 수 배정은 어긋나 신뢰하지 않는다.)
- **v49는 "효과 없는 번들"이 아니다**(전달 확인). 다만 vLLM 수신 형식은 미확인.

**4. 제출 노트북**: `src/make_submit_kernel.py`에 번들 목록 + 헤더 분기만 추가(v48은 출처 주석도 Idris 데이터셋으로 교체). `kernels/submit_*` 전체를 각 파일의 EXPECTED로 재생성해 기존 노트북 git 변화 0 확인. push 전 확인 GPU off·internet off·private·대회 source·EXPECTED=zip sha. `kaggle kernels push` 번들마다 1회(CPU): `weense/gemma4-agent-submit-v48-idris24` version 1, `weense/gemma4-agent-submit-v49-topk64` version 1, 둘 다 COMPLETE, 출력 submission.zip sha = 로컬 zip, 로그 "sha256 OK" 각 1회(`analysis/v48_49_local/nb_out/`).

**주의**: 효과 주장 없음. §3.5: v48은 여러 종류(도구 선언·sampling·프롬프트)가 한꺼번에 바뀐 공개 번들이라 사용자 override 필요. 런타임 게이트(§1-6): v48은 eval_config가 v10과 같지만 프롬프트가 달라 평균 에이전트 시간은 미측정.

## v50_topp090(top_p 0.90) + v51_topk32(top_k 32) 샘플링 번들 준비 (t_b19b73c0, 2026-11-09, GPU 0·대회 제출 0·git push 없음)

**배경**: 사용자 결정(2026-11-09) — 샘플링 꼬리 축을 GPU 없이 LB로 판정한다. 순서 v50 → v51, 둘 다 temperature 1.0 유지. 판정 규칙(사전 등록): 1회에서 11/58 이상이면 1회 더 내서 2회 평균 ≥ 10.5면 채택, 둘 다 10/58 이하면 샘플링 축 종료. 근거: v27(top_p 1.0) 0.13 = 꼬리를 넓히면 하락 → 반대 방향 시험. 효과 주장 없음(LB·V4 미측정). 제출은 하지 않았고 사용자가 정한다.

**정정(v49_topk64)**: v49_topk64는 서버 기본값과 같아서 v10과 같은 번들이다(제출하지 않음). vLLM 0.19.1은 generation_config가 auto라서 v10의 실제 sampling은 이미 T 1.0 / top_k 64 / top_p 0.95다(`data/lora_p1/tok/serve_w4a16_ct/generation_config.json`). 근거: vllm/config/model.py 267행 `generation_config="auto"`, `get_diff_sampling_param`, `adk_submission/server.py`에 `--generation-config` 인자 없음. 앞 절(v48/v49)의 "v49는 효과 없는 번들이 아니다"는 요청 본문에 top_k가 들어간다는 뜻일 뿐이고, 서버 쪽 유효 값은 v10과 같다. (이 절의 정정은 위 사실을 카드에서 받아 적은 것이며 vLLM 소스는 이 카드에서 다시 열어보지 않았다.) 이 기준에서 v51의 top_k 32는 기본 64보다 꼬리를 줄이는 실제 변경이다.

**1. 번들·zip**
- `submissions/v50_topp090`: `diff -r submissions/v10_temp10 ...` = configs/sampling.yaml `top_p: 0.95` → `top_p: 0.90` 1행뿐. zip 3,031 B sha256 `2692e16977ddd51afb739487f6adf47d58011bf40458adf94e6aada967b95f0a` (2회 빌드 동일).
- `submissions/v51_topk32`: sampling.yaml `2a3 > top_k: 32` 1행(v49와 같은 위치)뿐. zip 3,039 B sha256 `9d08930b6c7247123bb971b27a563f02fd70bafd83a6d05cc375dcee5c06a64d` (2회 빌드 동일).
- 기준 v10_temp10 zip `b217467b…0e08`. 각 `.CHANGES.md` 작성.

**2. 검사** (`analysis/v50_51_local/check_*.txt`, `presubmit_*.txt`)
| | check_bundle_h0211 | [1] | [2] | [3] | [4] 오염 | [5] | [6] | [7] | [8] |
|---|---|---|---|---|---|---|---|---|---|
| v50 | PASS | PASS | PASS | PASS | PASS(0개) | PASS | FAIL→push 후 PASS 예상 | FAIL | PASS |
| v51 | PASS | PASS | PASS | PASS | PASS(0개) | PASS | FAIL→push 후 PASS 예상 | FAIL | PASS |
- 위 presubmit 파일은 노트북 push **전** 실행본이다(push 후 재실행은 하지 않았다; [6]은 COMPLETE를 아래 4에서 직접 확인).
- [6] FAIL: 노트북 push 전(status UNKNOWN). [7] FAIL: 오늘(UTC 2026-11-09) 제출 1건(58144872 v46_argguard 재제출 PENDING) — 정상. [5]의 v50 "2줄"은 교체 1행이 -/+ 2줄로 센 것.

**3. 전달 확인** (로컬 e4b, rich_3535 × {v50, v51}; §1-2 비교 불가·판정에 안 씀; `analysis/v50_51_local/`: proxy.jsonl, req_check.txt, e4b_summary.txt, logproxy.py)
- 방법: v48/49 때와 같다(하네스 LiteLLM → 로깅 프록시 11502 → ollama e4b 별칭, actbatch 템플릿 커널). req_check.py는 records.start_utc가 실제 요청 시각과 약 2.5분 어긋나서 시각 창 대신 첫 턴(messages 2개) 기준으로 순서대로 번들을 배정한다.
- **v50 첫 요청 본문 원문(messages·tools 제외)**: `{"model": "gemma-4-31b-it-qat-w4a16-ct", "max_completion_tokens": 8192, "temperature": 1.0, "top_p": 0.9, "chat_template_kwargs": {"enable_thinking": true}, "thinking_token_budget": 4096}` — 13건 중 12건 top_p 0.9, top_k 없음.
- **v51 첫 요청 본문 원문**: `{"model": "gemma-4-31b-it-qat-w4a16-ct", "max_completion_tokens": 8192, "temperature": 1.0, "top_p": 0.95, "chat_template_kwargs": {"enable_thinking": true}, "thinking_token_budget": 4096, "top_k": 32.0}` — 15건 중 14건 top_k 32.0, top_p 0.95.
- 나머지 번들당 1건은 messages 1개짜리 요청(키: chat_template_kwargs, messages, model, thinking_token_budget)으로 샘플링 키 없음(ADK 압축 요약 호출로 추정; v49 절과 같음) → 값은 에이전트 턴에만 적용된다. top_k는 `32.0`(float)으로 나가며 vLLM 수신 형식은 미확인(v49 절과 같은 한계).
- e4b 결과(참고): v50 파싱 오류 0, 하네스 오류 0, submit_patch 1회(제출 뒤 추가 호출 0), 도구 9, 140.7초. v51 파싱 오류 0, 하네스 오류 0, submit_patch 1회(추가 호출 0), 도구 11, 161.6초. 끝의 `compare2_summary` AssertionError("v10_temp10 폴더가 필요하다")는 요약 단계 오류이고 records는 정상 기록됨(v10 폴더 없이 돌려서 발생, 결과에 영향 없음). e4b_summary.txt의 presence_penalty 줄은 이 카드와 무관(시각 배정 방식이라 신뢰하지 않음).

**4. 제출 노트북**: `src/make_submit_kernel.py`에 번들 목록 + 헤더 분기 2개만 추가. `kernels/submit_*` 전체를 각 파일의 EXPECTED로 재생성해 기존 노트북 git 변화 0 확인. push 전 확인 GPU off·internet off·private·대회 source·EXPECTED=zip sha(kernel-metadata.json). `kaggle kernels push` 번들마다 1회(CPU): `weense/gemma4-agent-submit-v50-topp090` version 1, `weense/gemma4-agent-submit-v51-topk32` version 1, 둘 다 COMPLETE. 출력 submission.zip sha = 로컬 zip(v50 `2692e169…5f0a`, v51 `9d08930b…a64d`), 로그 "sha256 OK" 각 1회(`analysis/v50_51_local/nb_out/`).
- 2026-11-09 t_b7f4651f: presubmit ALLOW_TOKENS에 test_file·test_name 추가(pytest 자리표시 오탐). v48_idris24 [4] FAIL→PASS, 회귀 4번들 [4] 동일.

## v52_nog_topp090(top_p 0.90) + v53_nog_topk32(top_k 32): v36_nograph 기반 샘플링 번들 준비 (t_fef44be1, 2026-11-09, GPU 0·대회 제출 0·git push 없음)

**배경**: v46 재제출(58144872)이 같은 zip(sha bc0237f3)인데 0.18에서 0.03으로 떨어졌다. **원인 후보(미확정)**: 공개 토론 753973의 vLLM 0.19.1 gemma4 tool parser 무한 루프(배열 인수 + `]`에서 서버 전체가 멈춤). 이 카드에서 토론을 직접 재현하거나 확인하지 않았고 사용자 카드에서 받아 적은 것이다. 배열 인수 도구 `get_code_subgraph`를 선언하지 않은 v36_nograph(LB 0.17, 58039502)를 기준으로 v50/v51과 같은 샘플링 변경을 다시 만들었다(사용자 결정 "일단 만들어만두고"). v50/v51은 그대로 둔다. 효과 주장 없음(LB·V4 미측정), 제출은 사용자가 정한다.

사용자 결정(override) 2026-11-09: v48_idris24(공개 Idris v24 그대로)를 LB에 1회 판정용으로 제출한다. §3.5(한 번들 여러 종류 변경: 그래프 도구 제거 + 프롬프트 재작성)와 §1-6(같은 GPU 실행 시간 측정 없음; 예산 28회·8분은 v10과 같고 Idris v24는 실제 채점 완주)의 예외. 최종 2개 후보가 아니다. 근거: fable t_33ad1130 🔴0. 사용자 지시 '내일 오전 9시에 v48제출해줘', '오전에 제출하자'.

**1. 번들·zip** (기준 v36_nograph zip 2143ef59…)
- `submissions/v52_nog_topp090`: `diff -r v36_nograph` = sampling.yaml `top_p: 0.95`→`0.90` 1행. zip 2,999 B sha256 `4979c537a38d901f0986127c5a82ef8e9724408d676e2a7e7bcb22df0bb1993f` (2회 빌드 동일).
- `submissions/v53_nog_topk32`: sampling.yaml `2a3 > top_k: 32` 1행. zip 3,007 B sha256 `7a30bcafd08d4e0e13e565c987ccdeff9ba19e612486971f3cd92ed64841094d` (2회 빌드 동일).
- `diff v50/configs/sampling.yaml v52/...`, `diff v51/... v53/...` 둘 다 비어 있음. 나머지 3파일은 v36과 바이트 동일. CHANGES.md의 첫 줄은 presubmit [5] 정규식 때문에 `기준: v36_nograph (...)` 형식.

**2. 검사** (`analysis/v52_53_local/check_*.txt`, `presubmit_*.txt`)
| | check_bundle_h0211 | [1] | [2] | [3] | [4] | [5] | [6] | [7] | [8] |
|---|---|---|---|---|---|---|---|---|---|
| v52 | PASS | PASS | PASS | PASS | PASS | PASS(변경 1파일) | FAIL(push 전 실행본, 아래 4에서 COMPLETE 확인) | FAIL | PASS |
| v53 | PASS | PASS | PASS | PASS | PASS | PASS(변경 1파일) | FAIL(동) | FAIL | PASS |
- [7] FAIL: 오늘(UTC 2026-11-09) 제출 1건(58144872 v46 재제출) — 정상.

**3. 요청 본문** (로컬 e4b, rich_3535 × 2번들, 로깅 프록시 11503; §1-2 비교 불가·판정에 안 씀; `analysis/v52_53_local/{proxy.jsonl,req_check.txt,tools_check.txt,e4b_summary.txt}`)
- v52 첫 요청 본문(messages·tools 제외): `{"model": "gemma-4-31b-it-qat-w4a16-ct", "max_completion_tokens": 8192, "temperature": 1.0, "top_p": 0.9, "chat_template_kwargs": {"enable_thinking": true}, "thinking_token_budget": 4096}` — 21건 중 20건 top_p 0.9, top_k 없음.
- v53 첫 요청 본문: `{"model": "gemma-4-31b-it-qat-w4a16-ct", "max_completion_tokens": 8192, "temperature": 1.0, "top_p": 0.95, "chat_template_kwargs": {"enable_thinking": true}, "thinking_token_budget": 4096, "top_k": 32.0}` — 9건 모두 top_k 32.0.
- 요약(messages 1개짜리) 요청 1건은 샘플링 키 없음(v50/v51 절과 같음). 
- **tools**: 전체 30건 중 도구가 실린 29건이 모두 `[edit_file, get_status, read_file, run_command, submit_patch, write_file]`; get_code_*/search_similar_code 0건.
- e4b(참고): v52 파싱 오류 0, submit_patch 1회(이후 호출 0), 도구 18; v53 파싱 오류 0, submit_patch 1회, 도구 7. 끝의 compare2_summary AssertionError(v10 폴더 없음)는 v50/v51 때와 같고 records는 정상. (첫 실행은 프록시가 tools를 기록하지 않아 버리고, tools 기록을 추가해 다시 돌렸다. 첫 실행 프록시 로그 `proxy_run1_notools.jsonl`.)

**4. 제출 노트북**: `src/make_submit_kernel.py`에 번들 목록 + 헤더 분기 2개만 추가. `analysis/v52_53_local/regen_all.sh`로 기존 `kernels/submit_*` 전체를 각 EXPECTED로 재생성해 git 변화 0 확인. push 전 GPU off·internet off·private·대회 source·EXPECTED=zip sha 확인. `kaggle kernels push` 번들마다 1회(CPU):
- `weense/gemma4-agent-submit-v52-nog-topp090` version 1: COMPLETE(약 3분), 출력 submission.zip sha256 `4979c537…993f` = 로컬 zip, 로그 "sha256 OK" 1회 (`analysis/v52_53_local/nb_out/v52-nog-topp090/`).
- `weense/gemma4-agent-submit-v53-nog-topk32` version 1: push 완료(1회). 이 줄을 쓰는 시점(21:47 KST)에 약 70분째 QUEUED(Kaggle 큐; v52는 같은 조건에서 3분에 끝남). COMPLETE·출력 sha 확인은 아래 추가 줄 참고(없으면 미확인).
- v53 노트북: v1 QUEUED 15h+ → 사용자 결정(2026-11-10 "추천대로 진행하자")으로 v2 재push 1회. v2 COMPLETE(약 3분), 출력 submission.zip sha256 `7a30bcafd08d4e0e13e565c987ccdeff9ba19e612486971f3cd92ed64841094d` = 로컬 일치, 로그 "sha256 OK" 1회. (기준 4 충족)

## v54_nog_argguard: v36_nograph + v46 인수 분리 2줄 번들 준비 (t_92a953ca, 2026-11-10, GPU 0·대회 제출 0·git push 없음)

**배경**: 사용자 결정 "추천대로 진행하자". v46(58109935) 0.18, 같은 zip 재제출(58144872) 0.03(서버 정지 추정, 미확정)이라, 배열 인수 도구(get_code_subgraph)를 선언하지 않은 v36_nograph(LB 0.17, 58039502) 기준에 v46과 같은 2줄을 넣었다. 효과 주장 없음(LB·V4 미측정), 제출은 사용자가 정한다.

**1. 번들·zip**: `submissions/v54_nog_argguard`. `diff v46_argguard/prompts/system.md`(v54) = 비어 있음. `diff -r v36_nograph` = prompts/system.md `15a16,17` (+2줄)만. agent.yaml의 get_code 문자열 0개. zip 3,229 B sha256 `9763ead301a544b7ce8cf124caa51ca38b5e73954d35d263fa51372f9619a973` (2회 빌드 동일).

**2. 검사** (`analysis/v54_local/check_v54.txt`, `presubmit_v54.txt`): check_bundle_h0211 PASS. presubmit [1]~[5]·[8] PASS (오염 토큰 0, 허용 3건은 일반어), [6] PASS(COMPLETE, 출력 sha 일치). [7] FAIL: 오늘(UTC 2026-11-10) 제출 1건(58179226 v48_idris24 PENDING) — 정상. [5]는 CHANGES.md 첫 줄을 "기준: ..." 형식으로 고친 뒤 PASS.

**3. 로컬 e4b** (rich_3535 1과제, 로깅 프록시 11504, §1-2 비교 불가·판정에 안 씀; `analysis/v54_local/{proxy.jsonl,req_check.txt,tools_check.txt,e4b_summary.txt}`): 파싱 오류 0, 하네스 오류 0, submit_patch 1회(이후 호출 0), 도구 21, 293초. 요청 27건 중 tools가 실린 25건 모두 `[edit_file, get_status, read_file, run_command, submit_patch, write_file]`, get_code_* 0건. 끝의 compare2_summary AssertionError(v10 폴더 없음)는 이전 카드와 같고 records는 정상.

**4. 제출 노트북**: make_submit_kernel.py에 번들 목록 + 헤더 분기만 추가. `analysis/v54_local/regen_all.sh`로 기존 kernels/submit_* 전체 재생성 → git 변화 0(새 경로만 추가). 첫 push 명령은 CLI 응답 지연으로 200초 타임아웃, 커널이 생성되지 않은 것을 목록 조회로 확인한 뒤 다시 push(실제 성공한 push 1회). `weense/gemma4-agent-submit-v54-nog-argguard` version 1: COMPLETE, 출력 submission.zip sha256 = 로컬 zip, 로그 "sha256 OK" 1회 (`analysis/v54_local/nb_out/`).

## v55_issue_pin: v36_nograph + 시스템 지시 끝 이슈 원문 `{problem_description}` 고정 번들 준비 (t_58308f6b, 2026-11-10, GPU 0·대회 제출 0·git push 없음)

**배경**: 사용자 제안(2026-11-10). ADK 토큰 문턱 압축이 첫 user 메시지(이슈 원문)까지 요약으로 바꾸므로, 하네스가 세션 상태에 넣는 `problem_description`을 시스템 지시 끝에 고정했다. 효과 주장 없음(LB·V4 미측정), 제출은 사용자가 정한다.

**1. 번들·zip**: `submissions/v55_issue_pin`(종류: 프롬프트, 기준 v36_nograph). `diff -r v36_nograph` = prompts/system.md `45a46,50`(+5줄, 지시문 그대로)뿐, agent.yaml의 get_code 문자열 0개. zip 3,105 B sha256 `455661b93c223fadef816d9bed7824fbff8e26c20b88990d64b9b65a7d659761` (2회 빌드 동일).

**2. 검사** (`analysis/v55_local/check_v55.txt`, `presubmit_v55.txt`): check_bundle_h0211 PASS. presubmit [1]~[6]·[8] PASS. [7] FAIL: 오늘(UTC 2026-11-10) 제출 1건(58179226 v48_idris24 PENDING) — 정상(제출 안 함).

**3. 렌더링 확인** (가짜 OpenAI 서버 `fakellm.py` + 하네스 실제 경로 `Evaluator.evaluate_task`, `run_one.sh`; 대본: 도구 8회 → submit_patch → "Done."; 응답 usage.prompt_tokens=16000으로 고정해 ADK 토큰 문턱 압축(14,336, 보존 5이벤트)이 첫 응답 뒤부터 걸림. 증거 `analysis/v55_local/runs_evidence/`(스크립트는 runs/ 경로를 가정하며 증거만 runs_evidence/로 옮겼다), 요약 `render_summary.txt`, 발췌 `render_excerpts.txt`). 요청 17건/실행, 압축 요약 요청 7건.
- (a) **PASS**: v55 rich_3535 첫 요청(#1) system에 이슈 원문(193자) 그대로 포함, `{problem_description}` 문자열 0. v36은 system에 이슈 없음(user 쪽에만). 가장 긴 이슈 fastapi_14463(10,095자/10,100바이트)도 v55 system에 전체 포함.
- (b) **PASS**: 압축 뒤 요청 #5(turn 4)부터 v55 system에 이슈 원문이 있고(#5~#17 모두), user 쪽은 `For context:[model] said: …` 요약 1개로 바뀌어 원문 이벤트가 없음(`nonsys_has_issue=False`). v36 대조: 같은 요청 #5에서 이슈가 user에도 system에도 없음(가짜 요약만) → v36은 압축 뒤 이슈 원문 소실, v55는 유지. 첫 압축 요약 요청은 #4.
- (c) **PASS**: 이슈에 `{foo}`, `{{x}}`, `{'a': {'b': 1}}`, 홀로 `{` 포함(rich_3535 변형 `data_brace`). KeyError 0, Traceback 0, status done, 중괄호가 시스템 지시에 그대로 들어감(`sys_has_issue=True`).
- (d) **PASS**: hints 없음(공개 129과제 모두 hints_text 비어 있음) rich_3535, hints 있음(합성 `data_hints`) rich_3535 모두 오류 0, status done.
- (e) 첫 요청 prompt_tokens(로컬 ollama gemma e4b 별칭에 같은 요청 본문 전송, max_tokens=1; `tokcount.txt`): rich_3535 v36 3,166 → v55 3,250 (+84, +2.7%). 공개 최장 이슈 fastapi_14463: v36 6,127 → v55 9,282 (**+3,155, +51.5%**). 이슈가 user 프롬프트에도 있어 두 번 들어가므로 증가는 이슈 길이만큼이다.
- 참고: ADK가 지시 뒤에 `\n\nYou are an agent. Your internal name is "swe_agent".`를 덧붙이므로 시스템 지시의 맨 끝은 이슈가 아니라 이 한 줄이다(명세와 충돌 없음).

**4. 로컬 e4b** (rich_3535·rich_3772, 로깅 프록시 11510, §1-2 비교 불가·판정에 안 씀; `e4b_summary.txt`): 두 번들 모두 파싱 오류 0, 하네스 오류 0, 4실행 모두 submit_patch 1회. 요청 수/압축(요약기 요청): v36 28건/2, v55 32건/2(과제별 v36 rich_3535 2·rich_3772 0, v55 1·1). 도구 호출 15·7(v36), 15·10(v55). e4b 샘플링 잡음이 커서 압축 횟수 차이는 참고값이다.

**5. 제출 노트북**: make_submit_kernel.py에 번들 목록 + 헤더 분기만 추가, `regen_all.sh`로 기존 kernels/submit_* 전체 재생성 → 기존 파일 git 변화 0. `weense/gemma4-agent-submit-v55-issue-pin` version 1: push 1회, COMPLETE, 출력 submission.zip sha256 = 로컬 zip, 로그 "sha256 OK" 1회 (`analysis/v55_local/nb_out/`).

## 2026-11-10 LB 후보 4개 제출 순서·판정 규칙 (사용자 결정)

사용자 결정(override) 2026-11-10 '추천해주는대로 진행해보자': v52_nog_topp090·v53_nog_topk32·v54_nog_argguard·v55_issue_pin을 GPU 시간 측정 없이 LB 판정용으로 낸다(§1-6 예외). 완화 근거: eval_config 28회·8분 v10과 동일, 기준 v36·v46 채점 완주, 배열 인수 도구 0. 순서(fable t_b061d337 반영): 11/11 v54 → 11/12 v55 → 11/13 v54≥11이면 v54 2회차 아니면 v52 → 11/14 v55≥11이면 v55 2회차 아니면 v52/v53 → v53은 v52≥10일 때만, v54+v55 조합은 둘 다 2회 모두 ≥11일 때만. 판정(사전 등록): ≤5 서버 정지로 보고 같은 파일 재측정 / 6~8 기록만 / ≥11 2회차 / 2회 모두 ≥11 기준선 / 2회 합 ≥23 또는 1회 ≥13 최종 2개 상의 / 전부 ≤10이면 계속 여부는 사용자 결정.

## v58_coldedit: v36_nograph + 편집 전담 하위 에이전트(editor, T 0.4) 준비 (t_72644548, 2026-11-10, GPU 0·push 0·대회 제출 0·git push 없음)

**배경**: 사용자 결정 2026-11-10 "준비만하고 54먼저 제출해보자". 가설: 탐색은 T 1.0, 편집 결정만 T 0.4(전체 T 0.2인 v9는 0.13, 포럼 보고는 T 0.4≈1.0). 효과 주장 없음(LB·V4·GPU 미측정). 알려진 위험: v28(reviewer agent_tool)은 시간 1.219×로 1.10× 관문 초과.

**1. 번들·zip** `submissions/v58_coldedit`(종류: 서브에이전트, 기준 v36_nograph). `diff -r v36_nograph`: agent.yaml(−edit_file −write_file +`agent_tool: {config_path: editor.yaml, skip_summarization: true}`), prompts/system.md 15행 1줄, 새 파일 3개(editor.yaml, prompts/editor.md 80단어, configs/sampling_edit.yaml temperature 0.4만 다름). eval_config.yaml은 v36과 같음(28회·8분). zip 4,004 B sha256 `0bbc0733083272c2af8f44886c1c59e49670747cce133b1b00dc5dae25abe8a9` md5 `799659087f7f5563d4eb6d6b6c8eb782` (2회 빌드 동일, presubmit [2]에서 세 번째 빌드도 동일). CHANGES: `submissions/v58_coldedit.CHANGES.md`.

**2. 검사** (`analysis/v58_local/check_v58.txt`, `presubmit_v58.txt`): check_bundle_h0211 PASS(validate·compile, e2/e 포함). presubmit [1]~[5]·[8] PASS(오염 토큰 0, 허용 3건은 기존과 같은 일반어). [6] FAIL(제출 노트북 없음: 만들지 않음, 예상), [7] FAIL(오늘 제출 1건 58179226: 제출 안 함). 참고: `_extract_declared_tools`는 하위 에이전트까지 모아서 edit_file·write_file이 목록에 다시 나온다(루트 선언 아님; 컴파일 트리는 아래 (a)가 요청 본문으로 확인).

**3. 가짜 LLM** (`analysis/v58_local/fakellm58.py` + `run_one58.sh` = v55와 같은 방식: 하네스 실제 경로 `Evaluator.evaluate_task`, 도커 실제, 모델만 대본 서버; 증거 `runs/{main,ambiguous,budget}/`, 요약 `render_summary.txt`, 발췌 `render_excerpts.txt`; 과제 rich_3535).
- (a) **PASS**: 루트 요청 tools = `['run_command','read_file','get_status','submit_patch','editor']` (edit_file·write_file 없음). editor 요청 tools = `['read_file','edit_file','write_file']`.
- (b) **PASS**: 요청 본문 값 루트 `temperature: 1.0`, editor `temperature: 0.4` (top_p 0.95, max_completion_tokens 8192, thinking_token_budget 4096, enable_thinking true는 둘 다 같음).
- (c) **PASS**: editor가 write_file(zz_probe.py `x = 1`) → edit_file(`x = 1`→`x = 2`) → read_file. 작업 공간에 반영되어 submit_patch 패치가 `diff --git a/zz_probe.py … +x = 2`(138자, agent_patch_chars=138).
- (d) **PASS(집계에 들어감)**: 기록 `tool_calls=4`(run_command 1 + editor 내부 3). `editor`(agent_tool 호출 자체)와 submit_patch는 세지 않는다. 예산 시나리오: 루트 run_command 14 + editor 내부 read_file 16 → 합계 28에서 `BudgetExceeded`가 editor 안 도구 결과에 나옴(`Tool call budget exhausted (28 calls)`), 기록 tool_calls=28, `budget_hit=tool`. **주의(발견)**: editor 안에서 예산이 소진되면 editor가 끝난 뒤 루트가 다시 불리지 않고 실행이 `Agent exceeded tool call budget (28 calls)` 오류로 끝난다(루트 submit_patch 호출 없음, 패치는 git diff 대체 경로). v28 P5(reviewer가 submit하는 구조)와 달리 루트가 submit하는 구조라 예산 말미에 editor를 부르면 submit_patch 기회를 잃을 수 있다. 고치지 않았다(명세 밖), reviewer 판단용.
- (e) **PASS(읽기)**: editor 첫 요청 messages = 2건(system = editor.md + ADK 덧붙임, user = 루트가 넘긴 `request` 문자열 79자 한 건). 부모 이력 없음, **이슈 원문 포함 안 됨**(`issue_in_msgs=False`; 루트 첫 요청은 True). 그래서 editor는 루트가 요청에 담은 파일·교체 코드만 안다.
- (f) **PASS**: editor가 "Ambiguous: I need the file path…"로 답하면 루트는 `{"result": "Ambiguous: …"}` 도구 결과를 받고 하네스 nudge("Please continue your work…")를 받은 뒤 run_command → submit_patch → "Done."으로 계속. status=done, error=None, 패치 비어 있음(편집 없음, 정상).

**4. 로컬 e4b** (rich_3535·rich_3772·fastapi_14463, 로깅 프록시 11510, ollama gemma4:e4b 별칭, §1-2 비교 불가·판정에 안 씀; `e4b_summary.txt`, 증거 `analysis/v58_local/e4b_*`; 회차 1):

| 과제 | v36 시간(s) | v58 시간(s) | v58/v36 | v36 패치(자) | v58 패치(자) | v58 editor 호출 | 루트 직접 편집 실패 |
|---|---|---|---|---|---|---|---|
| rich_3535 | 148.1 | 112.1 | 0.76 | 1189 | 362 | 1 | 0 |
| rich_3772 | 83.4 | 301.7 | 3.62 | 1930 | 1104 | 2 | 0 |
| fastapi_14463 | 41.6 | 86.0 | 2.07 | 1031 | 951 | 3 | 0 |
| 합계/평균 | 91.0 | 166.6 | 1.83 | | | 3/3 과제 | 0 |

- 파싱 오류 0/0, 하네스 오류 0/0, 6실행 모두 status=done·submit_patch 1회, **빈 패치 0/6**.
- editor 호출률 **3/3**(편집이 필요한 실행 중 editor를 부른 비율; 분모 3 < 5라 GPU 기준 ①의 분모 조건은 아직 못 채움). 프록시 요청: v36 root 36(summarizer 1), v58 root 28 + editor 16(temperature 1.0 / 0.4 집합이 분리되어 기록, summarizer 1).
- 시간비 1.83×는 e4b·n=3·1회라 참고값일 뿐이다(같은 v36도 이전 실행에서 rich_3535 202.7s였음; v55 e4b 기록). 다만 v58은 LLM 호출이 늘었다(total_llm_calls v36 17/11/8 → v58 13/15/16, editor 요청 16건(호출 6회)이 추가됨, 편집 후 read_file 확인 포함). v28의 1.219× 위험이 이 구조에서도 남아 있다고 보는 게 안전하다.

**5. GPU 비교 커널(만들기만, push 0)**: `src/make_compare2_kernel.py`에 설정 `v58` 추가(`python3 src/make_compare2_kernel.py v58`), 출력 `kernels/compare_v58/`. 번들 v36_nograph(`2143ef59…a0f7`) vs v58_coldedit(`0bbc0733…e8a9`), 과제·순서·대조 자리·가드(170분, 다음 과제 18분)는 compare_v28과 같은 11과제: `fastapi_14463, rich_3905, fastapi_14616, fastapi_14986, rich_3006, rich_3052, rich_3468, rich_3718, rich_3675, rich_3772, rich_3935`(대조 rich_3905·rich_3006·rich_3718). `compare_v58.py` 115,423 B sha256 `c11e6df2a8c4b79a69c1afda14943bf8d602ba409dc1c30eeac7d7ac4ad932e6`, `kernel-metadata.json` sha256 `04424f05dbe48912575e28abc6115c024f5062ebd6844aaa671a5c1f6c72821e`(id `weense/gemma4-compare-v58`, private·인터넷 off·GPU·NvidiaL4). 2회 생성 동일. **기존 compare_v23·v24·v28 재생성은 바이트 동일**(py·metadata 모두 `cmp` 일치; v28 py `ff79210e…1966`, metadata `487aeb2e…7a36`). 커널 안 요약(compare2_summary)은 BASE/CAND 상수만 치환했다(v24와 같은 "참고(구 규칙)" 표시; editor 호출률 등은 커널이 계산하지 않으므로 저장된 trace로 로컬에서 센다).

**사전 등록 기준 초안(GPU 카드용, 결과를 보기 전에 고정할 것)**: ① editor 호출률 ≥ 0.80(분모 ≥ 5; 분모 = v58 실행 중 편집(edit_file/write_file/editor)이 있었거나 패치가 비어 있지 않은 실행, 분자 = editor를 1회 이상 부른 실행) ② 평균 에이전트 시간(agent_wall_s, 같은 GPU 실행) ≤ 1.10 × v36 ③ 도구 상한 도달 횟수(budget_hit=tool) ≤ v36 + 1 ④ 하네스 오류 0, 해결 수(로컬 V4 채점기 `--v4-envs`) v58 ≥ v36 − 1. 넷 다 PASS일 때만 LB 후보. 관측할 보조 지표: editor 안 예산 소진으로 루트가 submit하지 못한 실행 수(위 (d) 발견), 루트 직접 편집 실패 호출 수.
**예상 쿼터**(L4×4 2배 차감): compare_v28 실측 22실행 120.7분 → 4.0h(v10 vs v28). v36≈v10 시간으로 보고 v58이 1.0~1.25배면 벽시계 약 120~135분 → 쿼터 약 **4.0~4.5h**, 가드 상한(170분) 도달 시 최대 약 5.7h. 남은 주간 쿼터는 이 카드에서 확인 불가(11/7 초기화 뒤 lora_v3_verify 등 사용분이 있다) — GPU 카드 전에 사용자 확인 필요. 승인·push는 하지 않았다.

**변경 파일**: `submissions/v58_coldedit{/,.zip(git 제외),.CHANGES.md}`, `kernels/compare_v58/`(2), `src/make_compare2_kernel.py`(설정 v58 추가만), `analysis/v58_local/`(fakellm58.py, run_one58.sh, analyze58.py, excerpt58.py, run_e4b58.sh, e4b_summary58.py, 결과·증거), 이 절.

## LoRA v4 TPU 학습 1회 결과 (카드 t_22c09743, 2026-11-08~11, GPU 0·대회 제출 0·git push 없음)
- 데이터셋 `weense/gemma4-lora-v4-data`(비공개) v1, 다시 받은 sha가 로컬과 같음(manifest 4671e2b7…, train 3b14da9e…, valid 043f1632…).
- push 1회: `kernels/lora_v4_tpu_train`, 2026-11-08T03:08:01Z, TpuV5E8, 커널 version 1. 재push·취소 0.
- 대기: QUEUED 03:08Z → 실행 시작 11/10 17:11Z(t0) = 약 62.1h(48h 한도는 사용자 결정으로 72h로 연장). 학습 세션: launcher 4,932s(82.2분, 설치 98s 포함), 가드 3h 대비 여유, 오류 0, status COMPLETE.
- 학습: step 1368(2 epoch, 창 2,736), q,o,down × 층 30~59, r32 α32, lr 2e-4 → 끝 2e-5, 2.80s/step. 
- 검증 손실(232창 중 max_val 64): base 0.1918 → ckpt_01000 0.2004 → ckpt_02000 0.1914 → ckpt_final 0.1865. 학습 손실(10스텝 단위 로그): step310 0.304 → step1360 0.096. 개선 폭은 작다(−0.005). 이것이 에이전트 성능과 이어지는지는 GPU 점검(G6)에서만 알 수 있다.
- 어댑터 `ckpt_final`: adapter_model.safetensors sha256 `53e83235145e9b6f8a1778c73c33ad8a7343a35900307f1998ca948c175c1b90`(104MB, 180텐서), adapter_config.json sha256 `9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837`. ckpt_01000 `43c27e08…`, ckpt_02000 `23cd0c43…`(같은 config).
- 키 검사: 기대 q,o,down × 층 30~59 × (A,B) = 180, 빠진 키 0, 여분 키 0. 형상: 전역 어텐션 층 35,41,47,53,59에서만 q_B 16384·o_A 16384, 나머지 층은 8192(같은 5개 층이 q와 o에서 일치). 학습기 내부 verify(최악 상대오차 0.0022) 통과. 로컬에서 모델 형상과 직접 대조하지는 않았다.
- 어댑터 원본은 scratch(`cache/scratch/v4out/`)에만 두고 git에서 제외. 작은 로그·config만 `analysis/lora_v4_train/`에 커밋.

## v59_fewshot_demo: v36_nograph + 작업 흐름 시범 블록 1개 준비 (t_24b8d3c9, 2026-11-14, GPU 0·대회 제출 0·git push 없음)

**배경**: zero-shot 지시 문구를 바꾼 번들 약 15종은 모두 9~11/58이었고 모델은 새 단계 추가 지시를 무시했다. 지시가 아니라 "보여 주기"(시범 1개)가 다르게 작동하는지 시험하는 번들이다. 효과 주장 없음(LB·V4·GPU 미측정), 제출은 사용자가 정한다. 설계: reviewer-bot `outbox/gemma4_v59/design.md`.

**0. 스펙 수정(r1)**: 1차 시도는 스펙 조건 4(실패 호출 0)·5(고친 파일 1개)를 그대로 적용해 후보 0개(103→43→43→6→1→0)라 block했다. 원인은 스펙 쪽 오류: 키트에서 run_command의 status "error"는 0이 아닌 종료 코드(grep 일치 없음, `pytest` 명령 없음)이지 도구 실패가 아니다. reviewer가 조건을 4′(run_command 외 도구 실패 0·schema_invalid 0·마지막 테스트 run_command ok)·5′(test 파일 편집 0·편집−rm 정확히 1개·submit files_changed=1)로 고쳤다.

**1. 선택** (`analysis/v59_demo_select.py`, `analysis/v59_demo_select.json`): 필터 103 → 43(6~12 actions) → 43(v36 도구만) → 6(검색→read→성공편집→테스트→submit) → 5(4′) → 4(5′). 후보 4개: hyp3-sdk-53(10), chess_master-12(10), satella-11(11), csaps-3(12). 선택(최소 actions, id 사전순) = id `e48c90408828598261fe0d08f` ASFHyP3__hyp3-sdk-53, 고친 파일 hyp3_sdk/jobs.py. reviewer 기대값(43→43→6→5→4)과 일치. 블록은 실패한 bare `pytest` 단계를 뺀 10단계 + diff 4줄 + 원칙 1줄.

**2. 번들·zip** `submissions/v59_fewshot_demo`(종류: 프롬프트, 기준 v36_nograph). C1: `diff -r v36_nograph` = prompts/system.md `45a46,70`(+25줄)뿐, agent.yaml·eval_config.yaml·configs/sampling.yaml sha256 동일. zip 3,704 B sha256 `c603181614b44755671bde10ba492d6e69bca2ebce959797890b98a1723f425d` (2회 빌드 동일).

**3. 블록 검사** (`analysis/v59_local/check_v59.txt`): C2 270단어(250~450), Gemma tokenizer.json 실측 518토큰(≤800), system.md 단어 739→1009, 토큰 1108→1626. C3 `{`·`}` 0개. C4 (a) V4∪V2∪V3b 109·공개 129 id 0건 (b) 저장소 asfhyp3/hyp3-sdk (c) fastapi|httpx|starlette 0건, rich|requests 단어 0건. C5 선택 스크립트 2회 실행, 블록 sha256 `a8cb16c8…1b69` 동일.

**4. 렌더링(C6)** (가짜 LLM + 하네스 실제 경로, rich_3535, v55와 같은 방식 `analysis/v59_local/run_one.sh`, `c6_summary.txt`): v59 첫 요청 system에 블록 제목 1회(모든 agent 요청 1회), KeyError 0, Traceback 0, status done. 첫 요청 prompt_tokens(ollama e4b 별칭) v36 3,166 → v59 3,684 (+518, +16.4%; tokenizer 실측 518과 일치).

**5. 로컬 e4b(C7)** (rich_3535·rich_3772, §1-2 비교 불가·판정에 안 씀, `e4b_summary.txt`): 파싱 오류 0·하네스 오류 0, 두 과제 모두 submit_patch 1회. rich_3535 도구 18회·patch 386자, rich_3772 도구 11회·patch 0자(소형 모델 잡음).

**6. 검사·노트북(C8·C9)**: check_bundle_h0211 PASS(압축 해제 6,985 B, 허용 확장자만), presubmit [1]~[6]·[8] PASS. [7] FAIL: 오늘(UTC 2026-11-14) 제출 1건(58326127 v52_nog_topp090 PENDING) — 정상(제출 안 함). 제출 노트북 `weense/gemma4-agent-submit-v59-fewshot-demo` version 1: push 1회(CPU), COMPLETE, 출력 submission.zip sha256 = 로컬 zip, 로그 "sha256 OK". make_submit_kernel.py에 번들 목록 + 헤더 분기만 추가, `regen_all.sh`로 기존 kernels 재생성 → 기존 파일 git 변화 0.

**위험(미측정)**: system 토큰 +518로 14,336 압축이 그만큼 일찍 걸린다. 예시의 파일 구조·명령(repro.py 생성 후 rm)을 다른 과제에서 그대로 따라 할 수 있다. §1-6 시간 관문은 GPU 없이 못 재므로 LB에 낼 때는 사용자 override가 필요하다.

## LoRA v4 점검 커널 고정 (카드 t_dc9b832b, 2026-11-15, CPU만·GPU 0·push 없음·대회 제출 없음)
**1. 체크포인트 선택 규칙**(`analysis/lora_v4_train/metrics.json`, 검증 64창·타깃 14,085): base 0.19183 / ckpt_01000 0.20044 / ckpt_02000 0.19142 / ckpt_final 0.18652. 체크포인트 최소값 0.18652(=final) ×1.05 = 0.19585, final 0.18652 ≤ 0.19585 → **ckpt_final 확정**(final이 최소값이라 규칙상 다른 체크포인트 불필요).
**2. 어댑터 sha**: `kaggle kernels output weense/gemma4-lora-v4-tpu-train --file-pattern ckpt_final`로 받은 `ckpt_final/adapter_model.safetensors` sha256 = `53e83235145e9b6f8a1778c73c33ad8a7343a35900307f1998ca948c175c1b90` → 고정값과 일치. 받은 파일은 확인 후 삭제(저장소 밖 scratch).
**3. 고정·diff**: `make_lora_v4_verify_kernel.py --tpu-kernel-id weense/gemma4-lora-v4-tpu-train --adapter-sha256 53e83235…1b90`로 재생성. 고정 전 커밋본(702f83d)과의 diff는 **`EXPECTED_ADAPTER_SHA` 한 줄뿐**(TPU_KERNEL_SLUG와 metadata kernel_sources는 v4 생성기 기본값이 이미 `gemma4-lora-v4-tpu-train`이라 변화 없음 — 카드가 말한 세 곳 중 두 곳은 바뀔 게 없었다). 새 py sha256 `2438a75fe99ebd7b455753beb2e812d9458232175d716e1da30fa7ca8b6f601c`, metadata sha256 `d18e7f355406e6838d98e904ba2ffce58e6793f3d52d7fbea97030cf68a5b4a4`(변경 없음).
**4. metadata**: id weense/gemma4-lora-v4-verify, private true, internet off, GPU on(TPU off), machine_shape NvidiaL4, kernel_sources=[weense/gemma4-lora-v4-tpu-train], 모델 gemma-4-31b-it-qat-w4a16-ct/2, 번들 v10 sampling 기준(설계대로, eval_sha 2f6285ad…, bundle_sha b217467b…, 오프라인 50+30, 상한 합 230분).
**5. 검사**: `tests/lora_v4/run_tests.sh -q`를 커밋 상태(HEAD)에서 그대로 돌려 **33/33 통과**. 리뷰 r1 반영으로 테스트만 고쳤다(커널 py·metadata 바이트 불변): ① 커밋본이 53e83235…로 고정돼 있고 tmp_path의 `--unpinned` 빌드와는 `EXPECTED_ADAPTER_SHA` 한 줄만 다름(metadata 동일)을 단정, ② DRYRUN PASS·음성(G6·time) 테스트는 tmp_path에 더미 어댑터 sha로 고정 빌드한 커널을 쓰고 run_meta adapter.pinned·ok=True 단정, ③ 새 테스트: 커밋된 고정 커널 + 더미 어댑터 → `ABORT B: adapter sha256 … != expected 53e83235`. 이전의 '미고정 빌드로 바꿔 끼운 32/32'는 폐기. DRYRUN은 가짜 서버·가짜 평가기라 G1·G2·G5·G6·시간·행동 판정 함수의 **경로 검증**일 뿐 성능 근거가 아님.
**참고**: 미고정 DRYRUN 가정 이외에 GPU에서만 확인되는 것(vLLM에서 v4 어댑터 부착)은 미확인. 다음은 자식 카드 t_fb7fbeb8의 GPU push.

## LoRA v4 GPU 점검 결과 (카드 t_fb7fbeb8, 2026-11-15, push 1회·대회 제출 0·git push 없음)
**실행**: `weense/gemma4-lora-v4-verify` version 1, push 2026-11-15 01:55:07Z, 커널 시작 01:58:40Z~03:11:25Z(총 4,364초, 약 73분). sha 사전 확인 일치(py 2438a75f…601c, meta d18e7f35…b4a4). `run_meta.final=completed`, B_adapter ok(ckpt_final sha 53e83235…1b90 pinned, rank 32), S2_attach adapter_loaded=true(단 outputs_differ 1/2). 환경 L4×4, vLLM 0.19.1, 31b-it-qat-w4a16-ct, 8분·28도구·80턴.
**관문(사전 등록 그대로)**: 
- G1 도구 파싱(80): base 97.5 / lora 98.75, +1.25%p → PASS
- G2 initial(50): 사고 응답 100/100%(0.0%p), 사고 토큰 중앙값 비 0.887 → PASS. mid(30): 100/100%, 비 0.886 → PASS
- G5 completion 중앙값 비: initial 1.068, mid 0.840 → PASS
- G6 첫 호출 이후 사고 없는 호출: base 0/133, lora 0/126, 차 0.0%p → PASS
- 시간(6과제 agent_wall 비): 중앙값 1.251(>1.15) → **FAIL**; 상한 제외 평균 비 1.317(n=4, 제외 rich_3063·rich_3934) → **FAIL**; 평균의 비 1.181(보고만). 과제별 비 3006 1.22 / 3063 0.93 / 3454 0.744 / 3718 2.022 / 3905 1.282 / 3934 1.417. 평균 agent 초 base 222.4 / lora 262.7.
- 행동: 빈 패치 0/0, 비영어 응답 0/0 → PASS. 하네스 오류 base 0 / lora 0 → PASS (예산 소진: base 3063 시간, lora 3063 도구·3934 시간)
**종합: FAIL (시간 관문 2개 미달).** 결정 규칙대로면 LoRA 축 종료·번들 없음. 판정 기준은 결과를 본 뒤 바꾸지 않았다.
**참고(판정 외, n=6)**: 해결 base 4/6, lora 4/6 (둘 다 rich_3063·3934 미해결). 단 3718은 lora가 도구 23회로 2.0배 느림. 과제별 시간 변동이 커 n=6 비는 잡음이 크다.
**파일**: `results/lora_v4_verify/{VERDICT.txt,lora_v4_verify_summary.json}`, 원자료 `results/lora_v4_verify/raw/`(results/는 .gitignore).

## v58_coldedit GPU 시간 측정 (kanban t_e5f479a5, compare_v58 push 1회)
**1. push**: 사전 확인(py sha `c11e6df2…32e6`, metadata sha `04424f05…2821e` 일치, 실행 중 GPU 세션 없음). `kaggle kernels push -p kernels/compare_v58` **1회**, `weense/gemma4-compare-v58` version 1, 2026-11-15 01:41:04Z(10:41 KST). 거부 0회, 재push 없음. COMPLETE. 커널 벽시계 **6894.9초(114.9분)**(vLLM 기동 354초 포함), 쿼터 약 3.8h(2배 차감). 22실행 모두 status=done, 시간 가드 미발동.
**2. 측정 조건**: v36_nograph(zip `2143ef59…a0f7`) vs v58_coldedit(zip `0bbc0733…e8a9`), V4 과제 11개(compare_v28과 같은 과제·순서), L4×4·vLLM 0.19.1 TP=4·`gemma-4-31b-it-qat-w4a16-ct`, 8분/28도구/80턴, 두 번들 sampling 동일(T1.0, top_p 0.95; editor T0.4), 실행 회차 1. 해결 수는 로컬 Docker(linux/amd64) `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`(Kaggle `resolved`는 쓰지 않음; 참고로 둘은 22건 모두 일치).
**3. 해결 수(V4, n=11)**: v36 **5/11**(fastapi 1/3, rich 4/8), v58 **4/11**(fastapi 1/3, rich 3/8). 갈린 과제 1개(rich_3772: v36만 해결). 채점 harness_error 0/22.
**4. 사전 등록 판정**
- ① editor 호출률 ≥0.80, 분모 ≥5: 11/11 = 1.00, 분모 11 → **PASS**
- ② 평균 agent_wall_s ≤ 1.10×v36: v36 242.6 s, v58 305.1 s, 비 **1.258**(한도 266.9) → **FAIL**
- ③ budget_hit=tool v58 ≤ v36+1: v36 4, v58 1 → PASS(시간 상한 도달은 v36 2건, v58 4건으로 늘었다)
- ④ 하네스 오류 0, 해결 수 v58 ≥ v36−1: 오류 0, 4 ≥ 4 → PASS
- **종합: ② FAIL → 사전 등록 규칙대로 v58 폐기, 서브에이전트 편집 축 종료**(LB 후보 아님). 판정 기준은 결과를 본 뒤 바꾸지 않았다.
**5. 보조 지표(보고만)**: 과제별 시간비(v58/v36) 1.02·1.97·1.58·1.69·1.22·1.08·1.00·1.21·1.02·1.00·1.56, 중앙값 **1.21**. 루트가 submit_patch를 못 한 v58 실행 4건(fastapi_14986·rich_3468·rich_3772·rich_3935; 모두 8분 시간 상한; v36은 rich_3468 1건). 그중 사전 등록 정의('editor 안에서 예산이 다 떨어져 루트가 submit 못 함' = 마지막 도구 호출의 author가 editor)에 맞는 실행은 **1건**(fastapi_14986)이다. editor 호출 15회 중 편집 없이 돌아온 호출은 **1회**(fastapi_14986)다. 루트의 직접 편집 실패 호출은 **0**이다(v58 루트에는 편집 도구가 없고, 루트 run_command 중 소스 파일을 쓴 호출은 v58 0 / v36 0). rich_3772의 v58 패치에는 소스 변경이 없다(루트가 editor에게 자기 수정을 되돌리게 한 뒤 시간 상한). [리뷰 정정 t_e5f479a5: 처음 적은 '편집 없이 돌아온 호출 10건'과 '루트 run_command 편집 v58 13 / v36 3'은 휴리스틱 오류였다. 앞의 것은 editor의 첫 하위 호출이 부모 step에 합쳐지는 구조 때문에 잘못 셌고, 뒤의 것은 `python3 -c` 탐색과 debug 스크립트를 편집으로 셌다. 재계산은 tool_call별 `extra.author` 기준이며 `results/compare_v58/reviewer_recount.py`로 재현한다.] 시간이 늘어난 원인: LLM 호출 수는 v36 257 / v58 252로 비슷하고, 생성 토큰이 69.4k → 100.8k(+45%)로 늘었다. v58 agent 시간 합 3,356 s 중 editor 안에서 쓴 시간은 829 s(25%)다(`results/compare_v58/reviewer_timeshare.py`).
**6. 실패 분류(v36 / v58)**: 해결 5/4. 미해결: fastapi_14616 시간·예산 초과 후 테스트 실패 / 동일(tool 상한), fastapi_14986 초과 후 테스트 실패(tool) / 초과·미제출(time), rich_3052 테스트 실패 / 동일, rich_3468 초과·미제출(time) / 동일, rich_3675 테스트 실패 / 동일, rich_3772(v36 해결) / 초과·미제출(time), rich_3935 초과 후 테스트 실패(tool) / 초과·미제출(time). 분류별 개수: 빈 패치 0/0, 패치 적용 실패 0/0, 테스트 실패 2/2, 시간·예산 초과 4/5(v36는 tool 상한 후 제출 포함), 도구 루프·형식 오류 0/0 (과제별 상세 `results/compare_v58/tables.txt`).
**산출물**: `results/compare_v58/{tables.txt, metrics.py, tables.py, metrics.json, run_grade.sh, v4_grade_*.jsonl}`(results/는 .gitignore, 앞의 5개는 강제 추적), 원자료 `data/compare_v58_gpu/`(git 제외).

## 트레이스 확인 3건 + 최종 2개 재계산 (외부 분석 claude_1115, 2026-11-15, 읽기 전용·GPU 0·제출 0)

**자료**: GPU 트레이스 225개(단일 에이전트 193), V4 로컬 채점 `results/compare_*/v4_grade_*.jsonl`, 공개 추적기 kawchar85/gemma4-agent-leaderboard 커밋 f65b3cb(스냅샷 2026-11-01, 4,298팀, sha256은 README). 스크립트·출력은 `analysis/claude_1115/`(README 참고). reviewer-bot 재확인 항목은 표시(✔).

- **nudge 뒤 추론 소실**: nudge 10회 모두 다음 프롬프트가 292~7,206토큰 줄었다. 서빙 템플릿을 직접 렌더해도 이전 턴의 추론이 빠진다(템플릿의 정상 동작). nudge가 있던 9실행 해결 1, 같은 과제 다른 실행으로 본 기대 1.12 → 점수 영향 근거 없음.
- **인수 손실**: write_file 거부 49/49가 filepath, edit_file 136/138이 old_string을 잃었다. 거부된 edit_file 128건 중 108건이 백틱으로 닫혔다. 재시도가 아닌 호출만 보면 거부 34건 중 23건은 의도한 내용에 백틱이 없다(모델이 문자열을 백틱으로 닫는다).
- ✔ **거부 호출은 도구 예산 28회를 쓰지 않는다**: 경고 795건 중 두 셈법이 다른 79건에서 '거부 제외'와 일치 66, '포함'과 일치 0. 하네스 `swegemma/tools/base.py` budget_gated.
- ✔ **거부는 연쇄된다**: 직전 편집이 거부면 82.2% 다시 거부, 직전이 수락이면 4.1%. 연쇄 3회 이상 14실행 해결 9, 기대 9.7 → 점수 손실 근거 없음.
- ✔ **재시도가 아닌 호출의 세션별 거부율**: v10 3/33, 3/23, 4/25, 2/36, 3/34, 3/42, 0/39, 2/54(합 20/286 = 7.0%), 그 밖 단일 에이전트 번들 13/400 = 3.2%. 프롬프트를 바꾸지 않은 v25·v26도 같은 세션 v10보다 낮다 → 문구가 이 비율을 바꾼다는 근거 없음. 닫는 글자를 겨냥한 새 번들은 만들지 않는다.
- **v46·v54 해석 정정**: 두 번들의 2줄은 같다("값을 백틱으로 감싸지 말 것, 다른 인수 값 안에 `old_string:`·`filepath:`를 쓰지 말 것" + "필수 인수 누락으로 실패하면 같은 꼴로 반복하지 말 것"). 닫는 글자와 연쇄를 바로 겨냥한다. 거부가 줄었는지는 GPU 트레이스가 없어 측정되지 않았다. LB가 그대로인 이유는 거부가 예산을 쓰지 않고 연쇄 실행도 기대만큼 풀었기 때문으로 본다(깨진 호출 0인 v18도 0.15).
- ✔ **번들 사이 불일치**: 같은 번들 재실행 2/96 = 2.1%, 다른 단일 에이전트 번들끼리 7/93 = 7.5%. 다른 번들도 "새 추첨"이 되지 않는다.
- ✔ **stop_sequences**: 스키마(`adk_submission/schema.py` 208행)와 HARNESS_README 151행에서 허용된다. 후보 8개 문자열은 메시지 5,541개·문자열 인수 6,305개에서 0회. 목적은 vLLM 0.19.1 파서 무한 루프 보험이고 점수용이 아니다. 채점 서버 동작 미확인. 단독 후보로 내지 않는다.
- **최종 2개**: 동점이면 먼저 낸 제출이 이긴다. 같은 점수 팀 중 v10(10/10)보다 앞서는 팀 약 12%, v12(10/13)보다 앞서는 팀 약 24%. 동메달 확률은 0.02~0.84로 좁히지 못했다(다른 팀 실행 간 SD에 따라 갈림, 추적기가 11/01 자료이고 상위 팀 수를 적게 잡음). 결론: v10 + v12 유지.
- ✔ **교체 조건 제안**: v10 계열 공개 LB SD 0.61(reviewer 셈 15회 평균 9.67). "공개 2회 모두 11 이상"은 평균 +1 후보를 약 41% 잡고 오탐 약 1%(reviewer 정규 근사 40%/0.9%). 기존 "2회 합 23 이상"은 약 11%(reviewer 10.5%). 공개 상승이 비공개로 옮겨 가는지는 확인 불가(숨은 과제의 공개/비공개 분할 미상). 채택 여부는 사용자 결정.
- 한계: nudge 9실행, 연쇄 14실행이라 "영향 없음"은 "큰 손실은 없다"까지만 말한다.

## v10 기반 프롬프트 번들 7개 → v36_nograph 기반 이식 v60~v66 (kanban t_20877673, CPU만, 제출 0·GPU 0)
**방법**: `cp -r submissions/v36_nograph <새>` 뒤 `prompts/system.md`만 원 번들 파일로 교체(문구 수정 없음). v10과 v36의 system.md가 같아서 새 번들 = 원 번들에서 agent.yaml 그래프 도구 3줄(배열 인수, vLLM 0.19.1 파서 정지 위험)만 뺀 것. 종류: 프롬프트. 기준 v36_nograph zip `2143ef59…a0f7`.
| 새 번들 | 원 번들 | system.md sha256(원과 동일) | zip sha256 (2회 빌드 동일) |
|---|---|---|---|
| v60_nog_hygiene | v35_hygiene | 67bd7c1f54aa… | e178477026f6… |
| v61_nog_contract | v38_contract | 327b02ee601c… | 8e6a63bb3f5a… |
| v62_nog_donestop | v39_donestop | 5598bf2e10bc… | 9c92ba2e976c… |
| v63_nog_gitstatus | v41_gitstatus | d87951f2b5ee… | 585d003bff86… |
| v64_nog_testsel | v42_testsel | 1c1efe13ee01… | f471f58d4c99… |
| v65_nog_altcause | v43_altcause | d8c239d69022… | 947b164a8ddd… |
| v66_nog_ruleslim | v45_ruleslim | 285e22279b7c… | 316f84a571e6… |
**검사(7/7)**: `diff -rq`가 system.md 1파일만, 그래프 도구 0개, system.md 중괄호 0개, check_bundle_h0211 PASS, presubmit [1]~[5]·[8] PASS. [7](제출 가능 여부)은 오늘 UTC 제출 1건이라 FAIL 표시(제출하지 않으므로 무관).
**노트북**: `make_submit_kernel.py`에 7개 번들명과 헤더 분기 추가(회귀: v55·v59 재생성 결과 git diff 0). 각 `weense/gemma4-agent-submit-v6X-nog-…` version 1, push 각 1회(CPU), 2026-11-15 06:54:44~06:56:19Z, 전부 COMPLETE, 출력 submission.zip sha256 = 로컬 zip(7/7). v65·v66은 첫 시도에서 "Maximum batch CPU session count of 5"로 거절돼(push 미성립) 앞 5개 완료 뒤 1회씩 push.
LB·V4 미측정. 제출 순서·제출은 사용자가 정한다.

## v67_nog_cochange 준비 (kanban t_849d84ca, 2026-11-16, CPU 노트북 push 1회·GPU push 0·대회 제출 0·git push 없음)
**1. 번들** `submissions/v67_nog_cochange`(기준 v36_nograph zip `2143ef59…a0f7`, 종류 프롬프트). `prompts/system.md` 17행 뒤에 3줄 추가(첫 소스 수정 직후 `git log --first-parent -m --full-diff -n 30 --name-only --format= -- PATH | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -10`를 1회 실행, 같은 동작의 나머지 절반이 목록 파일에 있으면 맞춰 고침) + 원래 36행(실제 38행 → 삽입 후 39행) 예산 줄 1줄 수정. `diff -r`: system.md 한 파일만, +3줄·1줄 변경, 다른 줄 변경 0. agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md `{`·`}` 0개, 명령은 한 줄. zip 3,281 B sha256 `c573b95ade5c89e8027c2eeb71dd705be35a6976c7cf80f458914241ea666dc3`(2회 빌드 동일).
**2. 명령 실행 확인(항목 3)** 공개 과제 스냅샷 5개를 임시로 풀어(끝나고 삭제) PATH를 실제 소스 파일로 바꿔 `/bin/bash -c`·`sh -c`로 각각 실행(`analysis/v67_local/cmd_check.txt`, 스크립트 `cmd_check.sh`): rich_3486 rich/console.py, rich_3130 rich/text.py, fastapi_14356 fastapi/routing.py, fastapi_14077 fastapi/applications.py, requests_7505 src/requests/models.py. 10/10 실행 종료 코드 0, 출력 10줄 모두 `<횟수> <경로>.py` 꼴, 197~301자(<5,000).
**3. 검사(항목 4)** `check_bundle_h0211` PASS(`check_v67.txt`), `presubmit_check` [1]~[6]·[8] PASS(`presubmit_v67.txt`; [5] 변경 1파일 prompts/system.md, [6] 노트북 COMPLETE·출력 sha 일치). [7] FAIL: 오늘(UTC 2026-11-16) 제출 1건(58406648 v60_nog_hygiene PENDING) — 제출하지 않으므로 무관.
**4. 가짜 LLM 렌더(항목 5)** v55·v59 방식(`analysis/v67_local/run_one.sh`, 증거 `runs/a_v67`, 요약 `c5_summary.txt`), rich_3535: 첫 요청 system에 명령 줄 1회·도입 줄 1회·새 예산 줄 1회·옛 예산 줄 0회, 모든 agent 요청에서 명령 줄 1회, KeyError 0, Traceback 0, status done.
**5. 로컬 e4b 2과제(항목 6; V4∪V2∪V3b 밖 공개 과제 rich_3486, rich_3130; 판정에 안 씀, §1-2 비교 불가)** `analysis/v67_local/e4b_summary.txt`, `e4b_cmd_use.txt`: 파싱 오류 0, 2건 status done, submit_patch 각 1회, 패치 비어 있지 않음(1,633·579자). 명령을 친 과제 1/2(rich_3486: `-- rich/segment.py`, 종료 코드 0, 10줄 출력), rich_3130은 치지 않음(e4b는 작은 모델이라 참고용).
**6. 제출 노트북(항목 7)** `make_submit_kernel.py`에 번들명과 헤더 분기 추가(기존 submit_* 재생성 git 변화 0). `weense/gemma4-agent-submit-v67-nog-cochange` version 1, push 1회(CPU), COMPLETE, 출력 submission.zip sha256 = 로컬 zip(`analysis/v67_local/nb_out/`, 로그 "sha256 OK").
**7. GPU 비교 커널(항목 8, 만들기만·push 0)** `make_compare2_kernel.py`에 설정 `v67`(+`n_tasks==9` 검사 분기; 다른 설정 경로 불변, 회귀: v28·v58 재생성 py cmp 동일) 추가. `python3 src/make_compare2_kernel.py v67` → `kernels/compare_v67/`. 번들 v36_nograph(`2143ef59…a0f7`) vs v67_nog_cochange(`c573b95a…c3`), 과제(이 순서) rich_3535, rich_3777, rich_3935, fastapi_14986, rich_3675 | 대조 fastapi_14463, rich_3006, rich_3718, rich_3905(자리 5~8). 가드는 compare_v58과 같다(TOTAL_LIMIT 170분, 다음 과제 18분, 과제 상한 15분, 2번들 짝 교대). `compare_v67.py` 114,809 B sha256 `5ca1d55d35f545d42d372f98d37bf7cd86c79b679e1ee0b5a8bb44033940e084`, `kernel-metadata.json` 654 B sha256 `393825411f5e4b5ccb48c16dec88f368c1fb9ac4a3f610750b052df449749fef`(id `weense/gemma4-compare-v67`, private·인터넷 off·GPU·NvidiaL4). **예상 시간·쿼터**: compare_v58 실측 과제당 실행 시간(task_wall) 평균 v36 174초·v58 245초(같은 7과제), 18실행 × 평균 209초 ≈ 63분 + vLLM 기동 약 6분. v67이 v36의 1.1~1.25배라면 벽시계 약 70~85분, L4×4 2배 차감 쿼터 약 **2.3~2.8h**, 가드 상한(170분) 도달 시 최대 약 5.7h. 남은 주간 쿼터는 이 카드에서 확인 불가(GPU 카드 전에 사용자 확인 필요).
**8. 판정 스크립트(항목 9)** `python3 analysis/claude_1115/cochange_verdict.py --selftest` → all passed(`analysis/v67_local/selftest.txt`, 5/5 ok). compare_v58 데이터로 `… . compare_v58 v58_coldedit v36_nograph` 오류 없이 실행(`verdict_on_v58.txt`; 이 데이터엔 명령이 없어 기준 1·2 FAIL, 3은 시간 비 1.215로 FAIL — 기전 확인용일 뿐 v67 결과 아님).
**사전 등록 판정(GPU 카드에서 그대로 사용)**: `python3 analysis/claude_1115/cochange_verdict.py . compare_v67 v67_nog_cochange v36_nograph`. 1 따랐는가(75% 이상, 9건 중 7건 이상에서 명령이 종료 코드 0·`<횟수> <경로>.py` 줄 1개 이상; "쳤는가"는 따로 보고), 2 닿았는가(rich_3535·3777·3935 중 2개 이상에서 정답 패치 파일 전부), 3 잃지 않았는가(대조 4과제 모두 해결, 두 번들 모두 돈 과제 에이전트 시간 합 ≤ 1.10×v36, 하네스 오류 0). 셋 다 통과 = PASS(기전 동작).
**9. 커밋 포함**: `analysis/claude_1115/`의 미추적 파일·README 수정분을 내용 수정 없이 포함.
LB·V4 미측정. GPU push·제출은 사용자 지시 후 별도 카드.

## v67_nog_cochange GPU 기전 확인 (kanban t_3ec9c05f, compare_v67 push 1회)
**1. push**: 사전 확인(py sha `5ca1d55d…40e084`, metadata sha `39382541…49fef` 일치). 첫 시도는 "Maximum batch GPU session count of 2 reached"로 거부(버전 없음, 1회로 세지 않음; 사용자 보류 후 0/3부터 재계수). `kaggle kernels push -p kernels/compare_v67` **1회**, `weense/gemma4-compare-v67` version 1, 2026-11-16 14:28Z(23:28 KST). COMPLETE, run_meta final=completed, 커널 벽시계 **4096.5초(68.3분)**(vLLM 기동 355초 포함), 18실행 모두 status=done, 시간 가드 미발동. 쿼터 약 2.3h(2배 차감).
**2. 측정 조건**: v36_nograph(`2143ef59…a0f7`) vs v67_nog_cochange(`c573b95a…c3`), V4 9과제, L4×4·vLLM 0.19.1 TP=4·`gemma-4-31b-it-qat-w4a16-ct`, 8분/28도구/80턴, 두 번들 sampling 동일(T1.0, top_p 0.95), 실행 회차 1. 채점은 로컬 Docker(linux/amd64) `grade_patches_v3.py --v4-envs`.
**3. 해결 수(V4, n=9)**: v36 **5/9**(fastapi 1/2, rich 4/7), v67 **4/9**(fastapi 1/2, rich 3/7). 갈린 과제 1개(rich_3777: v36만 해결, v67은 tool 상한). 채점 harness_error 0/18.
**4. 사전 등록 판정(`cochange_verdict.py`, 수정 없이 실행)**
- 기준 1 동작: 명령이 동작한 실행 **5/9**(쳤음 5/9, 깨진 것 0) < 7 → **FAIL**. 안 친 실행: rich_3777, rich_3935, fastapi_14986, rich_3006.
- 기준 2 닿음: 3개 목표 과제 중 정답 파일 전부 건드린 과제 **0/3**(rich_3535·rich_3777은 정답 파일 2개 중 일부만, rich_3935는 하나도 못 건드림; 명령을 친 건 rich_3535뿐) → **FAIL**.
- 기준 3 유지: 대조 4개(fastapi_14463, rich_3006, rich_3718, rich_3905) 모두 해결 PASS. 시간 비: 판정 스크립트(trace 기준, 9과제) **0.882**, records agent_wall_s 합 비 **0.882**(v36 1880.4 s, v67 1658.4 s) → 큰 쪽 0.882 ≤ 1.10 PASS. 하네스 오류: 채점 0, records status exception/cut_by_task_wall_cap 0 → PASS.
- **종합: 기준 1·2 FAIL → FAIL(v67 폐기)**. 판정 기준은 결과를 본 뒤 바꾸지 않았다.
**5. 보고만**: fastapi_14986 v67 미해결(정답 파일 둘 다 건드렸지만 테스트 실패, tool 상한), rich_3675 양쪽 미해결(명령은 침). 과제별 시간비(v67/v36): fastapi_14463 1.03, fastapi_14986 0.83, rich_3006 1.50, rich_3535 0.86, rich_3675 0.49, rich_3718 0.51, rich_3777 1.08, rich_3905 1.05, rich_3935 0.97.
**6. 실패 분류(v36 / v67)**: 미해결 v36 4건 / v67 5건. 빈 패치 0/0, 패치 적용 실패 0/0, 테스트 실패(예산 내) 4/2(v36: 14986·3535·3675·3935, v67: 3535·3675), 시간·예산 초과 후 테스트 실패 0/3(v67: 14986·3935·3777, 모두 tool 상한), 도구 루프·형식 오류 0/0.
**산출물**: `results/compare_v67/{v4_grade_*.jsonl, verdict.txt, summary.txt, summary.py, run_grade.sh}`(results/는 .gitignore, 일부 강제 추적), 원자료 `data/compare_v67_gpu/`(git 제외).

## 5070 Ti 로컬 선별 1·2단계 (kanban t_15c8405d, 2026-11-17; 제출·Kaggle GPU·git push 없음)
**사용자 결정(override) 2026-11-17 00:xx "추천대로 진행해보자"**: AGENTS §2 "GPU는 Kaggle에서만"과 §1-2 "다른 엔진·모델·GPU 결과는 비교 불가"의 예외다. knee-gpu의 RTX 5070 Ti(16GB)로 3비트 양자화 31B를 돌린다. **이 결과는 후보 선별(새 지시를 따르는가)에만 쓰고, 판정·LB 후보 결정·개선 주장에는 쓰지 않는다.** 결과 문서마다 "비교 불가(§1-2), 선별용"을 표시한다. 이번 카드는 1·2단계만 한다. 3단계(후보 7개 선별, 약 70회)는 2단계 PASS 뒤 reviewer가 따로 카드로 만든다.

**비교 불가(§1-2), 선별용.** 자세한 구성·표: `analysis/local5070/RESULT.md`. 모델 UD-IQ3_XXS(11.84 GB, sha256 beb8b6e6…39b8, Apache-2.0), llama.cpp b12441 CUDA 프리빌드, ctx 24,576, GPU 최대 14,881/16,303 MiB.
**1단계**: rich_3905·rich_3454 — 파싱 오류 0, 사고 응답 100%, 8분 안에 submit_patch까지(wall 113~209 s), 생성 ~43 tok/s, 요청당 중앙값 ~10 s. 통과.
**2단계(7과제 x 2회, v36_nograph, V4 채점기)**: 1회차 5/7, 2회차 6/7, 합 **11/14 (기준 ≥12) → FAIL**. **도구 호출 형식 오류(JSONDecodeError, 8192토큰에서 잘린 도구 인수)로 끝난 실행 2/14 → "파싱 오류 0" 기준도 미충족**(이전 "0"은 정정). 8분 초과 1, 사고 없는 도구 호출 ~0.5%, 압축 관측 있음. 속도 r = 1.49(기준 ≤1.25 미충족; 시간 비 1.20).
실패 분류(§4; 기준 번들 Kaggle v10/v36은 같은 7과제에서 실패 0): fastapi_14463 1회차 = 도구 루프·형식 오류, rich_3882 1회차 = 도구 루프·형식 오류, rich_3882 2회차 = 시간 초과(원인: length 턴 1, edit_file 인수 오류 4건).
원인 정정: 8192 length 턴 3개의 reasoning은 70~1292자로 짧았고 폭주는 **도구 호출 인수 안**에서 났다. 사고가 4096토큰을 넘은 턴은 0개라 `--reasoning-budget`은 시험되지 않았다(2,500토큰 이상 턴 4개: length 3 + rich_3718 3057토큰 → 문구상 "안 듣는다" 판독). 인수 오류율: 로컬 10/256호출, Kaggle 16/2262, not_str·empty_old·name_too_long 3종은 Kaggle 0. 결론: IQ3_XXS + llama.cpp 조합은 도구 인수 채널이 Kaggle과 다르며 사고 상한으로 살릴 수 없다. 서버: SWA 재계산으로 턴당 6~9 s prefill 지연, `-ctxcp 64 -cms 256`은 호스트 OOM을 일으켜 stage2a 일부 무효(재실행 대체, 원자료 보존).
정리: FAIL이라 로컬 선별 종료. knee-gpu llama-server·Mac ssh 터널 종료 확인(`analysis/local5070/shutdown.txt`). 모델 파일은 유지. 3단계는 하지 않는다.

## v11 ERROR 기록 정정 (kanban t_a5cb9ba7, 2026-11-17)
**정정**: v11_tool40 제출(57094545)의 ERROR는 12h 초과가 아니었다. Kaggle API의 `error_description` 원문: "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists." (reviewer-bot이 2026-11-17 확인; 근거 포럼 752017). 위 "v11(도구 40, 외삽 10.3h) ERROR는 대기열 장애 시기…" 등 이전 서술 중 v11 ERROR를 12h 초과 사례로 읽히게 하는 문구는 이 절로 대체한다(이전 줄은 건드리지 않음). `AGENTS.md` §1-6 문구도 같은 내용으로 고쳤다(AGENTS.md는 git 제외 파일이라 커밋에 안 들어간다). 12h 한도 자체(포럼 743063: 공개·비공개가 같은 12h 실행)는 그대로다.

## v68_nog_tools34 준비 (kanban t_a5cb9ba7, 2026-11-17, CPU 노트북 push 1회·GPU 0·대회 제출 0·git push 없음)
**1. 번들** `submissions/v68_nog_tools34`(기준 v36_nograph, 종류 eval_config): `max_tool_calls: 28` → `34` 1줄만. `diff -r` eval_config.yaml 1줄, 나머지 3파일 sha256은 v36과 같다. prompts/system.md의 "28" 문구는 의도적으로 유지(user 프롬프트의 allowance만 34). zip 3,000 B sha256 `f839d7288415b9619e63d5bb7170971a452fb567a88f171feef94cef7982e613`(2회 빌드 동일).
**2. 가짜 LLM 렌더·예산 게이트**(v55·v59 방식, `analysis/v68_local/run_one.sh`·`fakellm.py`(도구 40회 호출, submit 안 함)·`chk.py`·`chk_trace.py`, 요약 `chk_summary.txt`·`chk_trace_summary.txt`, rich_3535): 첫 요청 user에 `Tool calls allowance: 34 calls`, system에 "at most 28 tool calls" 1회·"34" 0회. 하네스는 도구 1~34번째를 실행(28·29번째 포함 거부 0), **35번째부터 `BudgetExceeded: Tool call budget exhausted (34 calls)`로 거부**(첫 거부 번호 35, 거부 아닌 호출 34). record tool_calls=34, budget_hit=tool, KeyError 0, Traceback 0.
**3. 검사** `check_bundle_h0211` PASS(`check_v68.txt`), `presubmit_check` [1]~[4]·[6]·[8] PASS, [5] WARN(max_tool_calls 34 > v10 28: "12h 위험 — 사용자 override 필요", 예상된 결과), [7] FAIL(오늘 제출 1건: v65_nog_altcause 58449920 — 제출 안 하므로 무관) (`presubmit_v68.txt`).
**4. 제출 노트북** `make_submit_kernel.py`에 번들명 + 헤더 분기 추가(기존 submit_* 재생성 변화 0; v67 재생성 확인). `weense/gemma4-agent-submit-v68-nog-tools34` version 1, push 1회(CPU, GPU off·internet off·private), COMPLETE, 출력 submission.zip sha256 = 로컬 zip(`analysis/v68_local/nb_out/`, 로그 "sha256 OK").
**제출 여부는 v65 시리즈가 멈춘 뒤 사용자가 정한다. 기대 +0.1~0.4과제(추정), 시간 +3~11%.**

## v69_nog_time10 준비 (kanban t_d0c4bd9b, 2026-11-17, CPU 노트북 push 1회·GPU 0·대회 제출 0·git push 없음)
**1. 번들** `submissions/v69_nog_time10`(기준 v36_nograph, 종류 eval_config): `max_time_minutes: 8` → `10` 1줄만. `diff -r` eval_config.yaml 1줄, 나머지 3파일 sha256은 v36과 같다. prompts/system.md의 "8 minutes"(32·33행)는 의도적으로 유지(v15_time10은 문구도 10분으로 바꿨음). zip 3,001 B sha256 `238f83bc7c9c44f4d05937034c714fc75495c54e2f2ac45f0834caf8b8f4af01`(2회 빌드 동일). 기대 +0~0.5과제(추정), 4회 규칙 통과 3~16%.
**2. 가짜 LLM 시간 게이트**(v68 방식 + 도구 응답마다 55초 지연, `analysis/v69_local/run_one.sh`·`fakellm.py`(FAKE_DELAY)·`chk_time.py`, 요약 `chk_time_summary.txt`, rich_3535, 데이터 `data/raw`): 첫 요청 user에 `Time allowance: 10.0 minutes`, system에 "8 minutes" 2회·"10 minutes" 0회. 하네스(swegemma/context.py: `elapsed_minutes > budget.time_minutes`이면 TimeoutExceeded)는 480초를 넘긴 9·10번째 호출(496초·551초 시점)을 실행했고, 600초에 `Agent exceeded session timeout (10.0 min)`로 끊었다(record budget_hit=time, tools=10, wall=600.0). 8분 번들이면 9번째부터 거부될 지점이다. KeyError 0, Traceback 0.
**3. 검사** `check_bundle_h0211` PASS(`check_v69.txt`), `presubmit_check` [1]~[4]·[6]·[8] PASS, [5] WARN(max_time_minutes 10 > v10 8: "12h 위험 — 사용자 override 필요"), [7] FAIL(오늘 제출 1건 소진 — 제출 안 하므로 무관) (`presubmit_v69.txt`).
**4. 제출 노트북** `make_submit_kernel.py`에 번들명 + 헤더 분기 추가(기존 submit_* 재생성 변화 0, regen_all 확인). `weense/gemma4-agent-submit-v69-nog-time10` version 1, push 1회(CPU), COMPLETE, 출력 sha256 = 로컬 zip(`analysis/v69_local/nb_out/`, 로그 "sha256 OK").
**제출 여부·순서는 사용자가 정한다(v68은 이 번들로 대체되어 대기열에서 빠짐).**

## v70_nog_time10_tools34 준비 (kanban t_6015679f, 2026-11-17, CPU 노트북 push 1회·GPU 0·대회 제출 0·git push 없음)
**사용자 결정(override) 2026-11-17**: v70은 시간 상한과 도구 호출 수 두 가지를 함께 바꾼다(§3.5 예외, 탐색용). §1-6 시간 관문도 탐색용 LB 제출에 한해 적용하지 않는다. GPU 런타임 측정은 하지 않는다. 1회차가 'Notebook Timeout'이면 이 후보를 끝낸다. 순서는 v65 → v69 → v70.
**1. 번들** `submissions/v70_nog_time10_tools34`(기준 v36_nograph, 종류 eval_config 2줄): `max_tool_calls: 28`→`34`, `max_time_minutes: 8`→`10`. `diff -r` 결과 eval_config.yaml 2줄뿐, 나머지 3파일 sha는 v36과 같다. prompts/system.md의 "28 tool calls, 8 minutes"는 의도적으로 유지(v68·v69와 같은 방침). zip 3,001 B sha256 `1d51846aa8d4c658df144f965567754e85690357405be1292b0a82a13a8fb7a7`(2회 빌드 동일). 기대 +0.20~0.65과제(추정, budget_relief_model_out.txt), 시간은 기준선의 1.10~1.13배(추정), 기준선이 10.2h 이하여야 12h 안에 듦(추정, 실측 없음), 완주 선례 없음.
**2. 가짜 LLM**(v68·v69 방식, `analysis/v70_local/`, rich_3535, 데이터 `data/raw`): (a) 지연 없음(`runs/a_v70`, chk.py·chk_trace.py): 첫 요청 user `Tool calls allowance: 34 calls`, system "at most 28 tool calls" 1회·"34" 0회. 도구 1~34번째 실행(28·29번째 포함 거부 0), 35번째부터 `BudgetExceeded: Tool call budget exhausted (34 calls)`(첫 거부 35, 거부 아닌 호출 34, record tool=34 budget_hit=tool). (b) 도구 응답마다 55초 지연(`runs/b_v70`, chk_time.py): 첫 요청 user `Time allowance: 10.0 minutes`, system "8 minutes" 2회·"10 minutes" 0회. 하네스(swegemma/context.py:538 `elapsed_minutes > budget.time_minutes`)는 480초를 넘긴 9·10번째 호출(496초·551초)을 실행하고 600초에 `Agent exceeded session timeout (10.0 min)`로 끊음(DONE 604s, budget_hit=time, tools=10). KeyError 0, Traceback 0. (compare2_summary의 `v10_temp10 폴더가 필요하다` 오류는 v69 때도 있던 요약 후처리 단계 오류로 실행과 무관.)
**3. 검사** `check_bundle_h0211` PASS(`check_v70.txt`), presubmit(`presubmit_v70.txt`) [1]~[4]·[6]·[8] PASS, **[5] WARN**(기준 v36 대비 변경 1파일), [7] FAIL(오늘 제출 1건 소진 — 제출 안 하므로 무관). 마지막 줄 `RESULT: FAIL`은 [7] 때문.
**4. 제출 노트북** `make_submit_kernel.py`에 번들명 + 헤더 분기 추가. `weense/gemma4-agent-submit-v70-nog-time10-tools34` version 1, push 1회(CPU), COMPLETE, 출력 sha256 = 로컬 zip(`analysis/v70_local/nb_out/`, 로그 "sha256 OK").

## v71_nog_time12 준비 (kanban t_399a8402, 2026-11-17, CPU 노트북 push 1회·GPU 0·대회 제출 0·git push 없음)
**1. 번들** `submissions/v71_nog_time12`(기준 v36_nograph, 종류 eval_config): `max_time_minutes: 8` → `12` 1줄만. `diff -r` eval_config.yaml 1줄, 나머지 3파일 sha256은 v36과 같다. prompts/system.md의 "8 minutes"는 의도적으로 유지(v69와 같은 방침). zip 3,001 B sha256 `4b0b5460e7a2a65d5f7ade99b6410532e56fe19fb6668c8c40f82fb40751ab1d`(2회 빌드 동일). 기대 +0.23~0.72과제, 1회차 시간 초과 17~23%, 4회 완주 54~64%, 4회 규칙 통과 2.9~24.8%(전달받은 보수적 추정, 측정값 아님; 10분+34회는 38%/37%/1.7~11.9%).
**2. 가짜 LLM 시간 게이트**(v69 방식, 도구 응답마다 55초 지연, `analysis/v71_local/run_one.sh`·`chk_time.py`, 요약 `chk_time_summary.txt`, rich_3535, 데이터 `data/raw`): 첫 요청 user에 `Time allowance: 12.0 minutes`, system에 "8 minutes" 2회·"12 minutes" 0회. 하네스는 480초·600초를 넘겨도 계속 실행해 13번째 호출(716.6초)까지 돌렸고, 720초에 `Agent exceeded session timeout (12.0 min)`로 끊었다(budget_hit=time, tools=13, 전체 723.8초). KeyError 0, Traceback 0. (local.log의 compare2_summary AssertionError는 v69 때와 같은 요약기 폴더 요구 메시지이며 무관.)
**3. 검사** `check_bundle_h0211` PASS(`check_v71.txt`), `presubmit_check` [1]~[4]·[6]·[8] PASS, [5] WARN(max_time_minutes 12 > v10 8, "12h 위험 — 사용자 override 필요"), [7] FAIL(오늘 제출 1건 소진: v65 58449920 — 제출 안 하므로 무관) (`presubmit_v71.txt`). 마지막 줄 `RESULT: FAIL`은 [7] 때문.
**4. 제출 노트북** `make_submit_kernel.py`의 v71 분기는 병행 카드 커밋 fd0359e에 이미 포함됨. `weense/gemma4-agent-submit-v71-nog-time12` version 1, push 1회(CPU), COMPLETE, 출력 sha256 = 로컬 zip(`analysis/v71_local/nb_out/`).
**제출 여부·순서는 사용자가 정한다.**


## compare_v71late — 12분 상한 효과 확인 GPU 1회 (카드 t_3edebc7a, 제출 없음)
**조건** Kaggle L4×4, vLLM 0.19.1 TP4, 32768, gpu-mem 0.80, 커널 weense/gemma4-compare-v71late v1(push 1회, 2026-11-18 07:34 UTC), 커널 py sha256 4544ffb5…eea8. 번들 v71_nog_time12(zip sha256 4b0b5460e7a2a65d5f7ade99b6410532e56fe19fb6668c8c40f82fb40751ab1d), 한쪽만 21실행: rich_3718 1회 + [rich_3063, rich_3480, rich_3521, rich_3772, rich_3777]×4바퀴. 커널 벽시계 9,730초(약 2.7h). 실행별 산출물 `results/compare_v71late/raw/compare/v71_nog_time12/runs/<NN>_<iid>/`, 채점 `results/compare_v71late/v4_grade_v71_nog_time12.jsonl`(run_index 포함, 20행: run 10은 빈 패치라 미해결), 판정 출력 `results/compare_v71late/verdict.txt`.
**판정(사전 등록 규칙): 미검증** — L=0, M=3(<4). 대조 rich_3718 해결, 하네스 오류 0. 해결 9/21.
M=3 (run 7 487.8s, 12 660.3s, 16 569.3s). 끝난 방식(전체 21): 12분 상한 0, 도구 상한 1(M 중), 제출 2(M 중). 해결 실행의 이기는 편집은 78~426초로 모두 480초 전(run 12는 351초에 편집, 660초에 종료). run 16의 편집 510초는 미해결.
과제별 해결/실행(v71 평균 agent_s | v36 평균): 3063 1/4(456|-), 3480 2/4(446|-), 3521 2/4(389|-), 3718 1/1(122|196), 3772 0/4(344|480), 3777 3/4(171|225).
**예산·sampling(§4)**: max_time_minutes 12(720초; 커널 실행당 안전 상한 15분), max_tool_calls 28, max_turns 80, 명령 timeout 240초. sampling temperature 1.0, top_p 0.95, max_output_tokens 8192, thinking_budget 4096(include_thoughts). 실행 회차: 단일 GPU 실행 1회(21실행).
**실패 분류(§4, 미해결 12건)**: 기준 번들 v36은 3063·3480·3521에 기존 행이 없어 나란히 적지 못한다. 실행 로그 `results/compare_v71late/raw/compare/v71_nog_time12/runs/<NN>_<iid>/logs/`, 채점 로그 `results/compare_v71late/_grade_run_<NN>_<iid>.log`.
| 분류 | 건수 | run(과제) |
|---|---|---|
| 빈 패치 | 1 | 10(rich_3777, 도구 상한 139초) |
| 패치 적용 실패 | 0 | 채점 로그 'Failed to apply' 0건 |
| 테스트 실패(예산 내) | 6 | 9(3772), 13(3521), 14(3772), 16(3063), 18(3521), 19(3772) |
| 시간·예산 초과 후 테스트 실패 | 5 | 1(3063), 4(3772), 6(3063), 7(3480), 17(3480): 모두 도구 상한 28회, run 1·4의 패치는 repro.py뿐이라 소스 변경 없음 |
| 도구 루프·형식 오류 | 0 | |
**해석**: 시간 상한(12분)보다 도구 상한(28회)이 먼저 걸린다. 21실행 중 8건이 도구 상한 28회에서 끝났고 그중 7건은 480초 전에 끝났다(12분 상한에서 끝난 실행은 0건). 480초를 넘긴 실행은 3건뿐이다: run 7(도구 상한, 미해결), run 12(해결, 마지막 소스 편집 351초, 660초에 종료), run 16(510초에 편집, 미해결). 해결 9건의 이기는 편집은 모두 480초 전(L=0)이라 이 표본에서 12분이 더한 해결은 0건이다. 시간 상한까지 간 실행이 없고 도구 상한이 먼저 걸리므로, 이 측정은 12분의 효과를 확인도 반증도 하지 못한다(미검증).

## v72_nog_tools40 준비 (kanban t_492da641, 2026-11-18, CPU 노트북 push 1회·GPU 0·대회 제출 0·git push 없음)
**1. 번들** `submissions/v72_nog_tools40`(기준 v36_nograph, 종류 eval_config): `max_tool_calls: 28` → `40` 1줄만. `diff -r` eval_config.yaml 1줄, 나머지 3파일 sha256은 v36과 같다. prompts/system.md의 "28 tool calls, 8 minutes" 문구는 의도적으로 유지(v68과 같은 방침). zip 2,999 B sha256 `d3973ebeead8adda2ab223c4f7d2ef898bfe65af5deed6d522a7d8dbb8008536`(2회 빌드 동일). 근거: v71 12분 테스트에서 미해결 12실행 중 도구 28회 상한 6건·12분 상한 0건; 공개 노트북 도구 40회+8분 완주 사례(temperature 0.2). 총 시간 약 +0.9h(추정, 실측 없음).
**2. 가짜 LLM**(v68 방식, `analysis/v72_local/run_one.sh`·`fakellm.py`(도구 50회 호출)·`chk.py`·`chk_trace.py`, rich_3535, 데이터 `data/raw`): 첫 요청 user에 `Tool calls allowance: 40 calls`·`Time allowance: 8.0 minutes`, system에 "at most 28 tool calls" 1회·"40" 0회·"8 minutes" 2회·"10 minutes" 0회. 도구 1~40번째 실행(28·29번째 거부 0), **41번째부터 `BudgetExceeded: Tool call budget exhausted (40 calls)`로 거부**(첫 거부 41, 거부 아닌 호출 40, record tool_calls=40 budget_hit=tool). 시간 상한은 eval_config max_time_minutes 8 = 480초 그대로(시간 게이트 자체의 지연 시험은 v69·v71에서 수행, 이 번들은 그 줄을 바꾸지 않음). KeyError 0, Traceback 0.
**3. 검사** `check_bundle_h0211` PASS(`check_v72.txt`), `presubmit_check` [1]~[4]·[6]·[8] PASS, [5] WARN(`기준 v36_nograph: 추가 0, 삭제 0, 변경 1`), [7] FAIL(오늘 제출 1건: v69 58487052 PENDING — 제출 안 하므로 무관). 마지막 줄 `RESULT: FAIL`은 [7] 때문(`presubmit_v72.txt`).
**4. 제출 노트북** `make_submit_kernel.py`에 번들명 + 헤더 분기 추가. `weense/gemma4-agent-submit-v72-nog-tools40` version 1, push 1회(CPU), COMPLETE, 출력 submission.zip sha256 = 로컬 zip(`analysis/v72_local/nb_out/`, 로그 "sha256 OK").
**제출 여부는 v68 GPU 테스트(t_dfb92c2a) 결과를 보고 사용자가 정한다. §1-6 override는 제출할 때 확인.**

## Gemma4 Notion 단방향 동기화 구현 (NTL 구조 이식, 카드 t_d469d3e8, 2026-11-18, CPU만·GPU 0·대회 제출 0·`--apply` 실행 0·git push 없음)

**한 일**: 저장소가 원본이고 Notion은 읽기 전용 화면이다. Name That LLM의 `tools/notion_sync.py`와 `analysis/notion/*`(커밋 8b2456d)를 복사해 Gemma 4에 맞게 고쳤다. NTL 저장소는 수정하지 않았다. Notion에는 한 번도 접속하지 않았다(`--apply` 실행 0, 키 없음).

**파일**: `src/notion_sync.py`(동기화 본체, 기본 `--dry-run`, `--apply`, `--canary`, `--canary-only`, `--no-dashboard-regen`, `--lb`) / `analysis/notion/`: `extract_experiments.py`·`overrides.py`·`exp_ids.json`(G번호 고정) · `extract_submissions.py`·`submission_cols.py`·`submissions_raw.json` · `make_pages.py`(결정 기록·현재 상태) · `make_dashboard.py`·`axes.json`·`queue.json`(손으로 관리하는 두 목록) · `doc_list.txt` · `verify_extraction.py` · `dashboard/`(PNG 4장 + dashboard.md) / `tests/notion_sync/test_notion_sync_mock.py`.

**만드는 것(상위 = Notion 페이지 41094628-ed2c-80b8-8224-fa164f336030)**: 대시보드(page_start), 실험 DB, 제출 DB, 결정 기록, 현재 상태, 분석 문서(+문서별 하위 페이지). 기존 자식 페이지「진행 정리」는 이름으로 찾지도 쓰지도 않는다(mock 테스트에서 미리 넣어 둔 페이지의 블록이 불변임을 확인).

**추출(120행 기준)**: 실험 120행 = 작업총정리 `## ` 절 120개, 제출 33행 = Kaggle API 제출 33건(`KaggleApi().competition_submissions`, 오래된 것이 no 1, 시각은 UTC+9). 번호 `G1`~`G120`은 절 순서로 붙이고 `exp_ids.json`에 고정했다(제목이 키. 새 절은 다음 번호). 이 절이 추가되면 행 수는 121이 되고 이 절이 G121이다. 분류·판정은 규칙(제목·판정 줄 정규식)으로 먼저 정하고, 규칙이 틀린 27개 절만 `overrides.py`에 수동 확정했다(원문 구절만 인용, 판정을 새로 내리지 않음). 판정 문구가 없으면 `측정·보고`, 제목에 `준비`·`제출 전`이 있으면 `준비 완료`다.

**검증(`verify_extraction.py`, FAIL 0, 아래 숫자는 120행 기준이고 이 절을 더한 121행에서는 숫자 토큰 2,841/2,841·측정·보고 55로 같은 검증을 다시 통과했다)**: 숫자 토큰 일치 2,826/2,826 = 100%(result·variable·verdict_src·section_title), result가 절 원문의 부분 문자열인 행 120/120, 판정 문구 줄이 있는 절 14개 모두 그 줄을 result로 가져옴(14/14), 산문 판정 구절을 override로 인용한 절 G12·G51, 제출 tasks 역산(58과제, 2자리 절삭) 31/31(점수 없는 제출 2건 = ERROR 1·PENDING 1은 tasks 빈칸), 설명의 sha 8자와 zip_sha12 대조 33/33, ERROR 1건의 `error_description` 원문 보존. verdict 분포(120행): 준비 완료 51 / 측정·보고 54 / 기각 11 / 미검증 2 / 보류 2 / 채택 0. 채택 0은 '채택'이라고 쓴 판정 줄이 없다는 뜻이고(`PASS`·`통과`만으로는 올리지 않았다), 점검 통과(G36)나 판정 세트 채택(G47)은 측정·보고로 뒀다. G75(v28)는 원문 최종 문구가 `MECH PASS`이지만 ③ LB 후보 조건 미달이라 채택으로 올리지 않았다.

**안전(대회 규칙: 대회 데이터 외부 전송 금지)**: `data/raw/tasks.jsonl`의 problem_statement·hints_text·patch·test_patch 387개 텍스트에서 40자 슬라이딩 해시 859,958개를 만들어 올릴 모든 문자열과 대조한다. 실제 입력 결과: 핵심 행·페이지(실험 120, 제출 33, 결정 기록, 현재 상태, 대시보드) 겹침 0건, 분석 문서 16개 중 3개(editfail_analysis·convcue_analysis·valset_v4)가 겹쳐 자동 제외, 13개 업로드 대상. 가짜 이슈 문장을 실험 행에 겹치면 `--apply`가 종료 코드 3으로 거부하고 API를 0번 부른다(60자 검출, 39자 통과).

**mock 테스트(`tests/notion_sync/test_notion_sync_mock.py`, 전부 통과)**: dry-run 네트워크 0회(urlopen과 클라이언트 생성 모두 차단), 3회 apply 후 행(실험 120/제출 33)·DB 2·페이지 불변(대시보드는 같은 산출물이면 unchanged), 속성 이름 `title` 없음(제목 열은 `section_title`), 문서만 겹치면 그 문서만 제외, 대시보드 생성 실패·dashboard.md 없음 격리(나머지 동기화), `--canary`(DB + 각 1행 + 다시 읽기 통과 → 전체, 읽은 값이 다르면 종료 코드 4이고 전체 동기화 안 함), 점수↔과제 수 왕복(0..58).

**대시보드 그림 4장**(`analysis/notion/dashboard/`): fig1_lb_history(제출 이력 + 상위 10% 선), fig2_lb_dist(점수별 팀 수), fig3_unresolved(미해결 실행이 끝난 방식), fig4_budget_gpu(compare_v71late, compare_v68late는 있을 때만). 숫자는 모두 입력 파일에서 다시 계산한다: 상위 10% 선은 `data/lb/`의 가장 최근 공개 LB csv(11/18 6,046팀)에서 604위 = 0.20, 우리 최고 0.18은 동점 677~1,838위 구간. 11/18 수동 페이지의 1,465위와 다른 값이다(그쪽은 동점 안 순서를 다른 기준으로 센 것으로 보이며 이 카드에서는 확인하지 않았다). 5번째 항목(축별 상태)은 PNG가 아니라 dashboard.md의 표다. 미래 형태 입력(가짜 34번째 제출, compare_v68late 폴더 있음/없음/반쯤 쓰임, LB csv 없음, 결과 폴더 전부 없음)으로 다시 그려 오류가 없음을 확인했다.

**한계**: ① `--apply`는 실행하지 않았으므로 실제 Notion API 동작(속성 타입 `number`/`select`, `position=page_start`, 이미지 업로드)은 mock으로만 확인했다. 첫 apply는 `--apply --canary`로 하는 것이 안전하다. ② `hermes kanban list --json`이 이 실행 컨텍스트에서 막혀 있어(`delegate_task child contexts cannot mutate…`) 현재 상태 페이지의 카드 목록은 보드 sqlite를 읽기 전용으로 읽었다. 같은 카드 집합(done·archived 제외)이다. ③ `axes.json`·`queue.json`은 손으로 관리하는 목록이다(숫자는 verify가 src 절 원문과 대조). ④ 분류·판정은 규칙 + 27개 수동 확정이라 사람 검토 대상이다. ⑤ 대시보드는 matplotlib가 있는 인터프리터(/opt/anaconda3/bin/python3)가 필요하다.

**리뷰 r1 수정(G58 판정 줄)**: VLINE이 "4. 판정:" 번호 접두를 놓쳐 G58(`**4. 판정: FAIL**`, 857줄)이 측정·보고로 나갔다. VLINE이 `숫자.` 접두를 `판정|결론 :` 형태에 한해 허용(헤더형 "4. 판정 ①~④" 등은 계속 제외) -> G58=기각, result·verdict_src가 857줄. verify_extraction에 VLINE과 독립된 넓은 스캔 추가: 후보 23개 절 = result가 그 줄 15 + 사유 있는 설계·사전 등록·테스트 줄 8(WIDE_OK) + 미처리 0. G9의 "차이 없음"은 실제 결과 결론이라 result로 가져오되 verdict는 측정·보고 유지(구분 불가이지 기각이 아님). verdict 분포(121행): 채택 0 / 기각 12 / 측정·보고 54 / 미검증 2 / 준비 완료 51 / 보류 2. mock 15개 통과, FAIL 0.

**리뷰 r2 수정(G56·G60 판정)**: VLINE 부정 전방탐색에 `밖|함수`를 추가해 "판정 밖 참고 지표" 줄이 result로 들어가던 G60을 막았다. 콜론 없는 머리줄 "4. 판정" 아래 줄을 놓친 G56은 overrides.py로 원문 구절을 인용해 고정: G56 = 기각("백틱 가설 기각, v18 후보 유지"), G60 = 채택("LB 반복 제출 후보로 올림", 사전 등록 선택 규칙의 결과). verify_extraction에 머리줄 블록 스캔과 "판정 밖" 시작 result 금지 검사를 추가했다. 바뀐 행은 G56·G60뿐.

## Notion 동기화 보정: 대시보드 맨 위 콜아웃 + 대기열·축 최신화 + --refresh (카드 t_063c665a, 2026-11-18, CPU만·GPU 0·대회 제출 0·`--apply` 실행 0·git push 없음)

**배경**: t_d469d3e8 동기화(11/18 21:12)는 올라갔지만 대시보드 맨 위에 한 줄뿐이었고, 원본 queue.json·axes.json이 낡았으며(v68 "11/21 이후 push 예약", v70 "보류", 도구 축 "예약됨"), status.md가 동기화 때 다시 만들어지지 않았다. 원칙대로 Notion은 손대지 않고 원본을 고쳤다.

**바꾼 것**: ① `analysis/notion/make_dashboard.py`: dashboard.md 맨 위에 `> [!NOTE]` 콜아웃(최종 2개, 공개 최고와 횟수, 효과 없는 계열 n·평균·SD, 상위 10% 선과 팀 수, 채점 중 제출, GPU 테스트 줄(queue.json gpu_runs), 순서·다음 결정)을 만든다. 모든 값은 입력에서 매번 계산하고 줄마다 출처를 적는다. 새 원본 `finals.json`(최종 2개 ref, 손 관리), `family.json`(계열 16회 값·출처·ref). ② `src/notion_sync.py`: `> [!NOTE]`를 Notion callout 블록으로 변환, `--refresh`(apply 전에 make_pages.py 실행, dry-run에서도 가능, 실패하면 종료 코드 5). ③ `make_pages.py`: status.md에 순서 열(queue.json의 `order`)·순서 줄·다음 결정 줄. ④ queue.json(as_of 2026-11-18 21:40, `order_note`·`next_decision`·항목별 `order` 추가), axes.json(시간 축 문구, 도구 축 상태 "GPU 테스트 실행 중") 최신화.

**family 검증**: family.json의 16개 값(9×5, 10×8, 11, 8, 9 = lb_rule_numbers.py 11·60줄)에서 n=16, 평균 9.5625, 표본 SD 0.7274 = 출력 파일 51줄 8)번의 9.56/0.73과 같다. ref는 출처 스크립트에 없다. 값 10(8회)·11·8·v60의 9는 제출 DB에서 후보가 하나로 정해져 ref를 적었고(10은 "값이 10인 제출 8건 전부"라는 추정), 값 9의 5회는 후보가 7건(#14·15·17·25·26·27·29)이라 "ref 미확정"으로 두었다. 대시보드는 ref가 있는 11개의 과제 수가 제출 DB와 같은지 확인하고, 계산값이 expected와 다르면 경고만 한다.

**시험**: `tests/notion_sync/test_notion_sync_mock.py` 18개 OK(기존 15 + 3d 분석 문서 아래 관리하지 않는 페이지 2개 보존(apply 2회 뒤에도 존재·본문 불변·DELETE 0건) / 9 콜아웃(현재 입력, gpu_runs 줄 (a)현재·(b)카드 done이면 경고 1·(c)목록 없음이면 '없음', 34번째 제출 COMPLETE + compare_v68late 폴더, family 불일치 경고) / 10 --refresh). `--dry-run --refresh`: 경고 0, 네트워크 0.

**호출당 시간 근거(axes 시간 축의 12.3초·15.2초)**: `analysis/v71late_speed.py` 출력 `analysis/v71late_speed_out.txt`. 정의: 대상 과제 T = rich_3063·3480·3521·3772·3777(대조 3718 제외). v71 = `results/compare_v71late/raw/compare/v71_nog_time12/runs/*` 중 디렉터리 이름에 T가 든 run의 `traces/*.json`, 과거 = `data/compare_*_gpu/compare/*/traces/trace_<T>.json`. trace마다 `steps[].extra.elapsed_s`의 (마지막 − 처음)을 합하고 `steps[].llm_call_count`의 합으로 나눈다(둘 중 하나라도 없는 trace는 건너뜀, 건너뛴 trace 0). 결과: v71 12.26초/호출(589호출, 20 trace), 과거 15.24초/호출(875호출, 35 trace). 단서: 과거 35 trace에는 설정이 다른 번들(think2048, tools34, act, batch 등 compare_*_gpu의 여러 번들)이 섞여 있어 같은 설정끼리의 비교가 아니다.

**GPU 테스트 줄**: 콜아웃의 GPU 줄은 queue.json의 손 관리 `gpu_runs`(Kaggle 커널 실제 상태: weense/gemma4-compare-v68late 실행 중 11/18 11:01Z push, weense/gemma4-compare-v72never push 대기)에서 만든다. kanban 카드의 상태·제목은 GPU 실행 상태를 재는 값이 아니어서 출력하지 않고, 카드가 done·archived인데 state가 '실행 중'·'대기'이면 경고만 낸다.

## compare_v68late — 도구 34회 효과 확인 GPU 1회 (카드 t_dfb92c2a, 제출 없음)
**조건** Kaggle L4×4, vLLM 0.19.1 TP4, 커널 weense/gemma4-compare-v68late v1(push 1회, 2026-11-18 11:00 UTC; 사용자 지시로 11/21 대기 취소), 커널 py sha256 de858767…d3339. 번들 v68_nog_tools34(zip sha256 f839d7288415b9619e63d5bb7170971a452fb567a88f171feef94cef7982e613, 8분/34회), 한쪽만 21실행: rich_3718 1회 + [rich_3063, rich_3480, rich_3521, rich_3772, rich_3777]×4바퀴. 커널 벽시계 약 9,570초(2.7h). 산출물 `results/compare_v68late/raw/compare/v68_nog_tools34/runs/<NN>_<iid>/`, 채점 `results/compare_v68late/v4_grade_v68_nog_tools34.jsonl`(19행; run 1·10은 빈 패치), 판정 `results/compare_v68late/verdict.txt`.
**판정(사전 등록): 보류** — L'=1, M'=9(도구 상한 5, 제출 4, 시간 0). 대조 rich_3718 해결, 하네스 오류 0. 8분 상한 종료 2실행(run 6, 18).
**과제별 해결** 3063 2/4, 3480 2/4, 3521 2/4, 3718 1/1, 3772 0/4, 3777 1/4(늦은 이김 run 15, 호출 33번째 편집). 합계 8/21.
**시간(평균 agent_s, v68 | v71late)** 3063 410.8|455.9, 3480 427.4|446.0, 3521 378.6|389.0, 3718 112.3|121.7, 3772 385.4|343.8, 3777 248.3|170.9.
**실패 분류(미해결 13)** 빈 패치 2(run 1,10, 도구 상한) / 시간 상한 2(run 6,18) / 도구 상한 후 패치 테스트 실패 1(run 20) / 테스트 실패 8(run 2,4,5,9,12,13,14,19). 패치 적용 실패·형식 오류 0(채점 harness_error 없음).
**해석 주의** reviewer-bot 판독 보정: 검정력 낮음(PASS 4~13%), 보류·FAIL이어도 도구 축을 닫지 않는다. 기존 순서 유지하고 기록만 한다.

## sibling_check — "같은 패턴 더 찾기" 전제 CPU 확인 (카드 t_9bf95330, CPU만·GPU 0·제출 0·번들 0·git push 없음)
- 무엇을: `analysis/sibling_check.py`(+`tests/sibling_check` 10개 통과)로 `results/indeprepro/summary_runs.json` 223실행(38과제)을 정답 소스 hunk와 대조. 정의·수치는 `docs/sibling_check.md`, 표는 `results/sibling_check/tables.md`.
- 숫자: S 98실행(17과제), W 78실행(21과제; 한 번도 못 푼 과제 71실행/16과제). median cov S 1.000 / W 0.083. 형제 위치 놓친 W 67실행·17과제, 본 겹침률 0.639 vs 대조군 0.195(0.305배).
- 판정(사전 등록 기준): (a) PASS, (b) PASS → **GO**. 단 한계는 docs 참조(W가 정의상 놓친 hunk를 갖고, 대조군이 같은 파일 근접성을 통제하지 못함).
- 이 카드는 v75 번들을 만들지 않았다(결정은 사용자·reviewer-bot).

## v76_nog_time12_fx 번들 + 제출 노트북 (카드 t_bc692bab, CPU만·GPU 0·대회 제출 0·git push 없음)
- 사용자 결정 2026-11-19 "만들어두고". v76 = v71_nog_time12 + fast exit 두 줄(v73과 같은 두 줄). eval_config(12분, 기준에서 물려받음)와 프롬프트를 함께 바꾸므로 **§3.5 override·탐색용**. 근거: timeout_risk.py 추정 첫 제출 시간 초과 15~33% → 4~11%(fast exit ×0.965 가정, 효과는 compare_v73fx 결과 그대로 적용).
- `diff -r v71 v76`: prompts/system.md 30행 교체·33행 뒤 1줄 삽입 두 곳뿐. `diff v73_nog_tools40_fx/prompts/system.md v76.../prompts/system.md` 비어 있음. eval_config 240/28/12/80. `submissions/v76_nog_time12_fx.CHANGES.md`.
- zip `submissions/v76_nog_time12_fx.zip`(.gitignore *.zip) 3,096 B, sha256 `e54777b7ca9707bcc94cd68eab1a5beb2d88ade940ec03bfc1e7e3592c0f5013`, md5 `81a6da598950dced672c2e3d8463d4ab` (2회 빌드 동일).
- check_bundle_h0211 PASS(`analysis/v76fx_local/check_v76_nog_time12_fx.txt`), presubmit(`presubmit_v76_*.txt`): [1][2][3][4][6][8] PASS, [5] WARN(12h 위험, override 필요), [7] FAIL=오늘 제출 1건 소진(제출 안 하므로 무관). 과제 식별자 토큰 0개.
- 가짜 LLM(`analysis/v76fx_local/run_one.sh`·`chk.py`, v73fx 방식, rich_3535, 점수 아님): submit·summary·budget 3종 모두 status done, 새 두 줄 렌더 1회씩·옛 줄 0회, KeyError/Traceback 0. budget 시나리오는 도구 28회에서 거부 뒤 submit_patch 1회 → "Done" 종료.
- 제출 노트북 `kernels/submit_v76_nog_time12_fx`(GPU off) push v1 COMPLETE, 출력 zip sha256 = 로컬 zip과 동일(`analysis/v76fx_local/nb_out/`).
- `src/make_submit_kernel.py`: v76 헤더 분기·목록 추가(다른 번들 결과 불변). 작업 트리에 있던 v75 목록 추가분도 같은 커밋에 포함됨.

## compare_v72never — 못 푸는 과제에 도구 40회 효과 확인 GPU 1회 (카드 t_ce94029d, 제출 없음·git push 없음)
**조건** Kaggle L4×4, vLLM 0.19.1 TP4(기대값과 일치, 서버 기동 363.5초, KV 36,720 토큰), swegemma 0.2.11·adk-submission 0.2.13·google-adk 1.36.1, 모델 gemma-4-31b-it-qat-w4a16-ct. 커널 weense/gemma4-compare-v72never v1(push 1회 2026-11-21 00:17:23Z, 거부 0회; 11/18 시도는 주간 쿼터 거부로 횟수 미산입), 커널 py sha256 2d413573…ae684·metadata sha 718e8c6c…8532(승인값과 같음). 노트북 시작 01:24:22Z(push 후 대기 약 67분), 커널 벽시계 10,455.9초(2.90h, 전체 상한 330분 안), 상태 COMPLETE, 하네스 final=completed. 번들 v72_nog_tools40(zip sha256 d3973ebeead8adda2ab223c4f7d2ef898bfe65af5deed6d522a7d8dbb8008536 = run_meta 값과 같음; 8분/도구 40회/턴 80, 프롬프트 문구는 28/8 유지, sampling temperature 1.0·top_p 0.95 번들 그대로). 한쪽만 26실행: rich_3718 1회(대조) + [fastapi_14616, fastapi_15280, rich_3105, rich_3935, rich_3944]×5바퀴(fastapi_14851 제외). 실행 회차 1회씩(재실행 없음). 쿼터 사용은 약 2.9h×2 ≈ 5.8h 차감(추정, 카드 예상 6h과 같은 수준).
**산출물** pull `results/compare_v72never/raw/compare/v72_nog_tools40/runs/<NN>_<iid>/`, records `.../raw/compare/records.jsonl`, 채점 `results/compare_v72never/v4_grade_v72_nog_tools40.jsonl`(20행; 빈 패치 6실행 run 3·7·8·10·18·22는 채점 행 없음, 미해결로 센다; `analysis/v71late_grade.py`로 V4 로컬 Docker 채점, harness_error 0), 판정 `results/compare_v72never/verdict.txt`·`v72never_verdict.json`(판정 스크립트 `analysis/v72never_verdict.py` 커밋 088c1bd 그대로, 수정 없음), 보조표 `results/compare_v72never/extra.txt`(`analysis/v72never_extra.py`). 하네스 오류 0(records error 필드는 8분 상한 7건뿐), 번호 불일치 0(최대 번호 = records tool_calls, budget_warning k와 모두 일치).
**판정(사전 등록): MECH PASS** — L'=2, M'=21(도구 상한 12 / 시간 상한 5 / 제출·자체 종료 4). 대조 rich_3718 해결(13호출 103초), 하네스 오류 0.
**과제별 해결** fastapi_14616 2/5, fastapi_15280 0/5, rich_3105 0/5, rich_3935 0/5, rich_3944 0/5, 대조 rich_3718 1/1. 합계 3/26. 같은 5과제는 이전 22실행(다른 설정; summary_runs.json)에서 모두 미해결이었다.
**정답 파일에 처음 닿은 과금 호출(대조 제외 25실행)** 28 이하 11 / 29~40 2 / 닿지 않음 12. 29~40의 2건은 fastapi_15280(30번째·31번째)이고 둘 다 미해결. 닿지 않은 12는 rich_3105 3, rich_3935 4, rich_3944 5. fastapi_14616은 5실행 모두 1번째 호출에서 닿았다.
**시간(평균 agent_s | 8분 상한 종료 실행 수)** 14616 401.4|1, 15280 378.2|1, 3105 382.9|1, 3935 379.5|1, 3944 414.4|3, 3718 103.1|0. 전체 평균 380.2초, 8분 상한 종료 7/26(v68late는 2/21).
**실패 분류(미해결 23)** 테스트 실패 17(도구 상한 7, 자체 종료·제출 6, 8분 상한 4) / 빈 패치 6(도구 상한 3, 8분 상한 3) / 패치 적용 실패 0 / 도구 루프·형식 오류 0(parse_error_hits는 run 23의 1건뿐). 실행별 로그 경로는 extra.txt 3절.
**해석 주의(reviewer 확인용)** ① L'=2는 모두 fastapi_14616에서 나왔고 다른 4과제는 0/20이다. ② 이기는 편집 번호는 사전 등록대로 "순서상 마지막 성공 소스 편집"이다. run 16(31번째)의 마지막 편집은 `_get_multidict_value`에 DEBUG print 줄만 더한 것이다(old→new 논리 동일, extra.txt 2b절). 그 앞(27·28번째 utils.py 편집)에 이미 같은 논리가 있었으므로 이 실행은 28번째까지 해결 상태였을 가능성이 크다. run 21(40번째)은 28번째 이후 편집 6건 중 36번째(`is_json_field`를 이름·모듈 비교로 재작성)와 40번째(`"Json" in str(m)`)에서 논리가 바뀌었고 나머지(30·32·34·38번째)는 DEBUG 줄 추가여서, 28번째 이후에 논리가 실제로 바뀐 사례다. run 16의 31번째 편집은 trace 관찰에서 status ok(strategy unescaped)로 성공이 확인됐다. 두 실행 모두 최종 패치에 DEBUG print 줄이 남았다(6줄·2줄). 사전 등록 판정 문구는 바꾸지 않았다. 마지막 편집이 필요했는지(인과)는 trace로 확정하지 못했고, 28번째 상태의 패치를 따로 채점하지 않았다. ③ 검정력은 카드 참고값 그대로(전환율 10%면 PASS 71%).
**reviewer 반사실 확인(28번째 상태 채점, 카드 t_ce94029d 리뷰 r1)** 해결된 2실행의 최종 패치를 스냅샷에 적용한 뒤, 과금 호출 28번째보다 뒤의 성공 소스 편집을 역순으로 되돌려 '28번째까지의 상태' 패치를 만들고, 같은 V4 로컬 Docker 채점(`src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`)으로 돌렸다. 대조로 최종 패치를 다시 채점하면 둘 다 해결이었다(run 16 4,987자, run 21 3,421자). run 16: 31번째 편집만 되돌린 28번째 상태 패치(4,426자, DEBUG 줄 0)도 **해결**이었다. 그래서 31번째 편집은 해결에 필요하지 않았다. run 21: 30·32·34·36·38·40번째 편집을 되돌린 28번째 상태 패치(3,246자)는 **미해결**(exit 1)이었다. 29번째 이후 편집이 실제로 해결을 만든 사례다. 인과 기준 L'=1이고, 사전 등록 문구로는 '보류'에 해당한다. 사전 등록 판정 MECH PASS는 바꾸지 않고, 이 값은 결정 정보로만 쓴다. 반사실 스크립트와 채점 결과는 카드 t_ce94029d 첨부(recon.py, cf28_grades.txt)에 있다.

## v73·v74 fast exit 번들 + 제출 노트북 + compare_v73fx GPU 1회 (카드 t_e4cd2af5, 제출 없음·git push 없음)
**결정** 사용자 결정 2026-11-19 "만들어두고 테스트까지". v73·v74는 §3.5 override(eval_config는 기준 번들에서 물려받고 프롬프트 두 줄을 함께 바꿈, 탐색용). GPU push 1회.
**번들(CPU)** v73_nog_tools40_fx = v72_nog_tools40 + 두 줄, v74_nog_time10_tools34_fx = v70_nog_time10_tools34 + 같은 두 줄. `diff`는 `prompts/system.md` 30행 교체("Then reply with the single word \"Done\"…")와 33행 뒤 1줄 삽입(예산 소진 뒤 submit_patch 1회 → "Done") 두 곳뿐, 프롬프트의 예산 문구(28 tool calls, 8 minutes)는 v70·v72와 같음. eval_config v73 240/40/8/80, v74 240/34/10/80. zip sha256 v73 `ad1439dbb09509dc79d28cae661eb530f1d5025d58c31bcc5620a4a81636387b`, v74 `082ff90762f2e8d33cbfc6570edff1a55e1935df7a2ee940a7d67baebe9efe28`. 공식 validate·compile PASS, presubmit [1]~[6],[8] PASS([5] WARN은 12h 위험 표시, [7] FAIL은 그날 제출 1건 소진 — 제출 안 함). 새 문구에 과제 식별자 0개. `submissions/v73_….CHANGES.md`, `v74_….CHANGES.md`. 제출 노트북 `weense/gemma4-agent-submit-v73-nog-tools40-fx`, `…-v74-nog-time10-tools34-fx`(GPU off) COMPLETE, 출력 zip sha = 로컬 zip. 커밋 d5895d6.
**GPU 전 확인** 가짜 LLM 4회(submit·summary·budget·v74, `analysis/v73fx_local/chk_summary.txt`): "Done" 종료·submit_patch 경로·예산 거부 뒤 submit 모두 status done, 새 두 줄 렌더 1회, 옛 줄 0회. 판정 스크립트 `analysis/v73fx_verdict.py` 사전 등록(커밋 ffa0856, 자체 시험 48/48 `analysis/test_v73fx.py`).
**조건** Kaggle L4×4, vLLM 0.19.1 TP4(기대값과 일치, 서버 기동 354.4초, KV 36,720 토큰), swegemma 0.2.11·adk-submission 0.2.13·google-adk 1.36.1, 모델 gemma-4-31b-it-qat-w4a16-ct. 커널 weense/gemma4-compare-v73fx v1(push 1회 2026-11-21 04:30:17Z, 거부 0회, push 1/1), 커널 py sha256 `e7f0e01ec2f6dccb70819908a403dd825de18566571237965fcba18c0e735b79`·metadata sha `b2ea980bd81e29e539007e10dda71a487f26868aa2bcc456a81271b0763aca88`(커밋 ffa0856과 같음). 노트북 시작 04:31:50Z, 루프 04:39:17Z~06:18:36Z, 커널 벽시계 6,411.0초(1.78h, 상한 270분 안), 상태 COMPLETE, 하네스 final=completed. 번들 v73_nog_tools40_fx(zip sha run_meta = 위 값, 8분/도구 40회/턴 80, sampling 번들 그대로 temperature 1.0·top_p 0.95). 대조 rich_3718 1회 + [fastapi_14616, fastapi_15280, rich_3105, rich_3935, rich_3944]×3바퀴 = 16실행, 실행 회차 1회씩(재실행 없음, 건너뜀 0). 쿼터 사용은 약 1.78h×2 ≈ 3.6h 차감(추정, 카드 예상 3.7h와 같은 수준).
**산출물** pull `results/compare_v73fx/raw/compare/v73_nog_tools40_fx/runs/<NN>_<iid>/`, records `results/compare_v73fx/raw/compare/records.jsonl`, 채점 `results/compare_v73fx/v4_grade_v73_nog_tools40_fx.jsonl`(14행; 빈 패치 2실행 run 8·13은 채점 행 없음, 미해결로 센다; `analysis/v71late_grade.py`로 V4 로컬 Docker 채점, harness_error 0), 판정 `results/compare_v73fx/verdict.txt`·`v73fx_verdict.json`(판정 스크립트 커밋 ffa0856 그대로, 수정 없음), 보조표 `results/compare_v73fx/extra.txt`(`analysis/v73fx_extra.py`, 사후 분석). 비교군은 `results/compare_v72never`(같은 6과제 26실행, v72_nog_tools40, 채점은 t_ce94029d). results/는 .gitignore라 커밋하지 않음.
**판정(사전 등록): FX PASS**, 단 SUBMIT 경로 하나만 근거다. INVALID 아님(대조 rich_3718 해결, 하네스 오류 0). HARM 아님(빈 패치·submit 없이 종료 비율 차 ×16 = −1.69, 기준 > 2).
- **SUBMIT 경로(submit_patch로 끝난 10실행): PASS** — tail_submit 중앙값 1.79초(v72never 5.70초, n=15), final_words 중앙값 1(v72never 70), final_words ≤ 3 비율 100%(v72never 13%).
- **BUDGET 경로: 미검증** — BudgetExceeded를 받은 실행 2(< 3, run 1·13). v72never는 7실행. 참고로 이 2실행은 tail_budget 33.1초(호출 0)·80.9초(호출 1)로 v72never 중앙값 17.2초보다 길었다(표본 2, 판정에 쓰지 않음).
- 안전 지표(new/base): 하네스 오류 0/0, 대조 해결 예/예, "completed without calling submit_patch" 0/0, continuation_nudge 0/2, 빈 패치 실행 2/16 vs 6/26(도구 상한 2 / 도구 3·8분 3), agent_wall 평균 366.9s/380.2s.
- 과제별 해결(참고, 판정에 쓰지 않음): 대조 rich_3718 1/1, fastapi_14616 0/3, fastapi_15280 0/3, rich_3105 0/3, rich_3935 0/3, rich_3944 0/3. 합계 1/16(v72never 3/26, 그쪽 fastapi_14616 2/5).
**실패 분류(미해결 15)** 테스트 실패 13(도구 상한 4: run 1·6·11·12 / 8분 상한 5: run 3·4·5·9·15 / 자체 종료·제출 4: run 2·7·10·14) / 빈 패치 2(도구 상한: run 8·13) / 패치 적용 실패 0 / 도구 루프·형식 오류 0(parse_error_hits 전 실행 0). v72never(미해결 23)는 테스트 실패 17 / 빈 패치 6 / 0 / 0. 실행별 로그 `results/compare_v73fx/raw/compare/v73_nog_tools40_fx/runs/<NN>_<iid>/logs/`.
**해석 주의(reviewer 확인용, 사후 분석 — 판정 문구는 바꾸지 않았다)** ① 판정은 **중앙값** 기준이다. 총 시간을 정하는 것은 평균이다. 보조표에서 tail_submit 평균은 7.79초(new, 10실행) vs 8.66초(base, 15실행)이고, 긴 꼬리 2실행(run 1 29.9초, run 10 31.1초)이 평균을 끌어올린다. ② 실행당 평균 꼬리(submit으로 끝나지 않은 실행은 0)는 new 4.87초 vs base 5.00초로 차이 −0.13초이고 평균 agent_wall의 −0.04%다. 표본이 작아 오차 안이며, 이 실험으로는 총 시간 절감을 확인하지 못했다. 카드가 가정한 상한(총 시간의 3.3~3.6%)과 v76 카드의 ×0.965 가정은 이 결과로 뒷받침되지 않는다. ③ 긴 꼬리 2실행의 원인은 프롬프트로 줄일 수 없는 것으로 보인다. 두 실행 모두 마지막 LLM 호출(완료 토큰 9·14개, 내용은 "Done."·"The patch has been submitted successfully.")이 30초 걸렸고, 그 호출의 prompt_tokens가 직전 호출의 40%대로 줄었다(15,776→6,483, 15,992→6,670). eval_config의 events_compaction(token_threshold 14,336)이 끼어든 흔적으로 보이며(trace에 압축 호출은 따로 기록되지 않아 직접 확인은 못 함), v72never에서도 같은 패턴 1건(32.7초, 14,630→4,521)이 있다. 압축 흔적이 없는 submit 종료 실행만 보면 new 8실행 중앙값 0.97초·평균 2.11초·최대 6.3초, base 14실행 중앙값 5.30초·평균 6.95초·최대 15.6초다. 즉 "Done" 한 단어 종료는 압축이 끼지 않는 실행에서 꼬리를 약 5초 줄였고, 압축이 끼는 실행(new 2/10, base 1/15, 차이는 우연 범위)에서는 효과가 없다. 그 결과 평균은 비슷해졌다. ④ run 14는 submit_patch 뒤 get_status를 한 번 더 부르고 "Done"으로 끝나 사전 등록 정의상(마지막 도구가 submit_patch인 실행만) SUBMIT 경로에 세지 않았다(세면 11실행). ⑤ run 13(BUDGET): 예산 소진 응답 뒤 edit_file을 다시 부르고(거부), 빈 패치(patch_size 0)로 submit_patch 2회 → "Done". 프롬프트의 새 줄은 이 실행에서 완전히 지켜지지 않았다. 빈 패치 자체는 40회를 편집 없이 탐색에 쓴 것이라 fast exit와 무관하다. ⑥ v72never는 5바퀴, v73fx는 3바퀴이고 서로 다른 GPU 세션이다.

## LoRA v5 0단계: 교사 생각 복원 — D0 둘째 기준 미달로 중단 (카드 t_5b7289de, 2026-11-21, CPU만·TPU/GPU push 0·대회 제출 0·git push 없음)
- 상세와 전체 숫자: `docs/lora_v5_prep.md`. 코드 `src/lora_v5/{restore_thoughts,d0_stats}.py`, 독립 재계산 `analysis/lora_v5/d0_crosscheck.py`, 테스트 `tests/lora_v5/`(12 통과, 변이 거부 포함), 출처 `NOTICE.md` §17.
- 원본: `nebius/SWE-rebench-openhands-trajectories` @ `35455389…`(키트 행의 리비전), `trajectories.parquet` 2,079,503,354 B sha256 `14048dd1…efa1`(HF LFS oid 일치). `data/lora_v5_src/`(git 제외).
- 줄 맞추기: 키트 `id` = 원본 `trajectory_id`. 후보 593(v3 교사 612 − native 검증 저장소 6곳 19). **593/593 일치**, 버린 궤적 0. 행 sha256(7열 직렬화) = 키트 `source_row_sha256` 593/593. 명령·파일 경로·편집 문자열을 키트 변환과 같은 규칙으로 만든 기대값과 전체 문자열 비교.
- 대조: think 1,477 = 1,477(593/593), task_tracker 282 = 282, 글자 수(모든 `content` + `finish` 메시지) 4,971,408 = 4,971,408(차이 0.00%, 593/593 글자 단위 일치). 497만 자 중 1,024,285자(20.6%)는 `finish` 최종 요약이고 단계 생각이 아니다. `think`의 `thought` 2,205,313자는 키트 숫자에 없다(키트가 think 호출을 지웠다). 단계에 붙는 글(think + content, 시간순) 6,152,436자.
- **D0: 줄 맞춤 593 ≥ 534 충족, 생각 있는 학습 대상 단계 14,634/20,234 = 72.32% < 80% 미달 → 1단계 하지 않음.** 문자 그대로 읽으면 72.13%, 오류 단계 포함 전체 72.36%(독립 재계산 14,827/20,490 일치). 도구별 write_file 99.8 · edit_file 89.5 · submit_patch 84.2 · read_file 71.5 · run_command(bash) 65.3%. 1단계의 "빈 단계 20% 초과 궤적 제거"를 정리 전 글에 적용하면 110/593 궤적만 남는다(≤25% 232, ≤30% 372, ≤40% 563).
- 결정은 reviewer·사용자: 설계대로 종료 / D0·20% 규칙을 바꿔 진행(`사용자 결정(override)` 기록) / 설계 변경. 진행하면 TPU 시간 추정은 6.15M자 기준으로 다시 잡는다(설계의 497만 자 기준 4,256창 가정이 맞지 않는다).

## LoRA v5 1단계: 사용자 결정(override) — D0 둘째 기준 미달인데 규칙을 고쳐 1단계로 진행 (카드 t_5400271f, 2026-11-21, CPU만·TPU/GPU push 0·대회 제출 0·git push 없음)
**사용자 결정(override), 2026-11-21 20시**: 0단계(t_5b7289de, 커밋 13eb627)에서 D0 둘째 기준(학습 대상 단계 중 생각 있는 단계 ≥ 80%)은 **72.32%로 미달**했다. 80%는 원본을 보기 전에 정한 어림값이었으므로, 아래처럼 설계 §3-1의 규칙을 고쳐 1단계로 간다. 이 절은 그 결정의 기록이다(결과 숫자는 이 절 아래쪽에 이어서 적는다).
- 바꾼 규칙(설계 §3-1 가운데 이것만):
  1. 궤적은 593개를 모두 쓴다. "빈 단계 20% 초과 궤적 제거"는 지운다.
  2. **글이 남는 단계만 학습한다.** 학습 범위는 생각 머리 + 글 + 호출 + 멈춤 토큰. 글이 없는 단계는 손실 0으로 이력에만 두고, 이력에서는 서빙 템플릿이 빈 reasoning을 그리는 방식 그대로 둔다. 글을 지어 넣거나 다른 단계에서 옮겨 붙이지 않는다.
  3. 글 채우기는 0단계의 시간순 규칙(`src/lora_v5/restore_thoughts.py`) 그대로. **finish 최종 요약은 쓰지 않는다.**
  4. 정리: `# … Phase <숫자>` 머리줄은 그 줄만 지움 / 글 속 원본 작업 폴더 경로는 호출과 같은 규칙으로 `/workspace` / 한중일 문자가 든 글은 그 단계를 학습하지 않음 / `lora_sanitize.py` 규칙 그대로 / "OpenHands 도구 이름이 든 문장 삭제"는 하지 않음(해당 0건) / 정리 뒤 글이 비면 그 단계는 학습하지 않음 / 규칙마다 적용 건수 보고.
  5. 나머지는 설계 그대로(포장 벗기기, 예산 문구 교사 40·native 28, v10 system·single_v10, v4 R10 손실, windows2 8,192, native는 v4 창 1,368개 두 번, 검증은 v4 232창, 코드는 v3 `kit_build.py`를 `src/lora_v5/`로 복사).
- 멈춤 기준(결과를 보기 전에 고정, 카드 본문 7번): 학습되는 교사 단계 < 13,171(정리 전 14,634의 90%) / 학습 단계가 하나도 없는 궤적 / TPU 시간 추정 > 7.5h. D1의 "학습 비율 ≥ 99%"는 글이 남는 단계를 분모로 센다(8번).
- 금지: 기준에 맞추려고 상한이나 문턱을 고르는 것, TPU·GPU push, Kaggle 데이터셋 업로드, 대회 제출, git push, 원본과 학습 데이터 커밋(`data/lora_v5_ds/`는 git 제외).
**결과(같은 카드, CPU만)** 상세와 전체 표는 `docs/lora_v5_prep.md` "1단계" 절, 출력은 `analysis/lora_v5/{build_report.json,d1_report.txt,instances_train.txt}`.
- 코드 `src/lora_v5/{kit_build,make_tpu_dataset.sh,check_dataset,d1_summary}.py`(v3 `kit_build.py`를 복사해 고침, v3·v4 코드는 그대로), 테스트 `tests/lora_v5/test_kit_build.py` 14개(0단계 12개와 함께 26개 통과), 변이 15/15 검출(`tests/lora_v5/mutants.py`). 산출 `data/lora_v5_build/`·`data/lora_v5_ds/`(git 제외, 업로드 0).
- 7번 멈춤 기준 **해당 없음**: 학습되는 교사 단계 14,295(학습 대상 14,296 중 1개는 8,192토큰에 혼자서도 안 들어감) ≥ 13,171, 학습 단계 0인 궤적 0(궤적별 최소 14), TPU 시간 추정 6.19 h ≤ 7.5 h(6,994스텝 × 2.80 s + 0.75 h; 설계 0.5 h면 5.94 h).
- 정리 규칙 건수(20,490단계 중 글이 있던 14,827): 경로 치환 글 1,002개 · Scanner 0 · `Phase <n>` 머리줄 글 3,763개(줄 4,769) · 한중일 3단계 · 정리로 빈 345단계 · OpenHands 도구 이름 문장 삭제 안 함(0건). 퍼널: 글 없음 5,663 → 한중일 3 → 정리로 빔 345 → 오류 관찰 183 → 학습 대상 14,296 → 학습 14,295.
- 교사 학습 단계(도구별) run_command 7,858 · read_file 3,050 · write_file 2,011 · edit_file 877 · submit_patch 499. 글 길이: 중앙값 102자 / 평균 406자(22 / 100토큰), **첫 단계 중앙값 2,070자(489토큰)**, 첫 단계 뒤 중앙값 99자(21토큰). 창: 교사 4,257 + native 1,368×2 = 에폭당 6,993, 검증 232(v4 파일 그대로).
- D1 전 항목 통과: 마스크 불변식(글 없는·한중일·정리로 빈·오류 관찰 단계 손실 토큰 모두 0, 손실 1 구간 14,295 = 학습 단계), 두 번 빌드 sha 동일(train `b0f04382…`, valid `043f1632…`, manifest `31ed0273…`), manifest 재계산 ok, 오염 0(교사 593 인스턴스·430 저장소, native 55 인스턴스·52 저장소, 평가 50 저장소, valset id 109 + PR 번호, 창 7,225개 전체 텍스트), `__public_sft` 0, 학습 비율 99.993%(14,295/14,296), TPU 6.19 h.
- 리뷰어가 정할 것(`docs/lora_v5_prep.md` 마지막 절): ① 교사 창에서 system은 "28 tool calls", user는 40 ② 오류 관찰 규칙을 포장 벗긴 명령에 적용(243단계, 포장 상태 256) ③ 학습 비율 분모에 오류 관찰 단계 183을 넣으면 98.73% ④ 포장을 벗기며 사라진 `cd` 23개 ⑤ 한중일 3단계는 이력에서도 글 제외.


## v75_nog_sibling 번들 + 제출 노트북 + compare_v75sib GPU 1회 (카드 t_d520dce4, 2026-11-21, 제출 없음·git push 없음)
**결정** 사전 확인 sibling_check(t_9bf95330) 사전 등록 판정 GO(cov 중앙값 W 0.083 vs S 1.000, 형제 위치 놓친 67실행·17과제). 같은 파일끼리 대조하면 신호가 약해(대조/본 0.75) 기대 효과는 작다고 카드에 적혀 있었다. 사용자 지시 2026-11-19 "일단 진행해보자". §3.5 한 종류(프롬프트 1줄)만 바꿈, override 없음. GPU push 1회.
**번들(CPU, 커밋 636c69c)** `submissions/v75_nog_sibling/` = v36_nograph(zip 2143ef59…) + `prompts/system.md` 15행 뒤 1줄(수정 뒤 같은 패키지에서 `git grep -n` 1회, 같은 패턴이 있으면 같게 고치기, 이슈의 코드는 힌트). diff 1줄 삽입뿐, `{`·`}` 0개, 과제 식별자 0개. zip 3,140 B sha256 `ae92f404f1800719579019bb4bf346311cb17eef461236f588f039bb3817eb6e`(2회 빌드 동일). check_bundle·공식 validate·compile PASS, presubmit [1]~[5] PASS. 제출 노트북 `weense/gemma4-agent-submit-v75-nog-sibling`(GPU off) COMPLETE, 출력 zip sha = 로컬. `submissions/v75_nog_sibling.CHANGES.md`.
**과제 선택(결과 보기 전 고정, `analysis/v75sib_pick.py`·`v75sib_pick_out.txt`)** sibling_check W 실행 중 0<cov<1 & 형제 위치 놓친 실행 수 내림차순, 동률 id순, fastapi_14851·rich_3718 제외 → rich_3052(10), rich_3675(10), fastapi_14986(8), rich_3535(4), rich_3480(동률 3과제 중 id순). 대조 rich_3718 ×1 → 5과제 ×3바퀴 = 16실행.
**GPU 전 확인** 가짜 LLM 2과제(rich_3535, fastapi_14986; 실제 커널 코드·하네스 경로): system 프롬프트에 새 줄 1회, `git grep -n` 호출 파싱·submit_patch·"Done" 종료 OK, KeyError·Traceback 0(`analysis/v75sib_local/chk_summary.txt`). 판정 스크립트 `analysis/v75sib_verdict.py` 사전 등록(커밋 636c69c, 자체 시험 51/51 `analysis/test_v75sib.py`·`v75sib_test_out.txt`). 이 스크립트는 결과를 본 뒤 수정하지 않았다(`git status` 변경 없음).
**조건** Kaggle L4×4, vLLM 0.19.1 TP4(기대값과 일치, 서버 기동 357.4초, KV 36,720 토큰), swegemma 0.2.11·adk-submission 0.2.13·google-adk 1.36.1·litellm 1.82.4, torch 2.10.0+cu128, Python 3.12.13, 모델 gemma-4-31b-it-qat-w4a16-ct. 커널 `weense/gemma4-compare-v75sib` v1(push 1회 2026-11-21T10:02:24Z, 세션 한도 거부 0회, push 1/1), 커널 py sha256 `0e9b53d3a57527fdc3c66b27c1bc738f443858c856a88184089d42f0332338aa`·metadata sha256 `21e732a267894e997c541eb7821d504d25affc4ff20656555a8dbe0ce0d4ea36`(로컬 파일과 일치). 노트북 시작 10:02:31Z, 루프 10:10:04Z~11:24:26Z(74분), 커널 벽시계 4,924.9초(1.37h, 상한 270분 안), COMPLETE, 하네스 final=completed. 번들 v75_nog_sibling(run_meta의 zip sha = 위 값; 예산 8분/도구 28회/턴 80, 하네스 명령 timeout 240초; events_compaction 14,336; sampling 번들 그대로 temperature 1.0·top_p 0.95·max_output 8192·thinking_budget 4096). 16실행 모두 시작(건너뜀 0), 실행 회차 1회씩(재실행 없음). 쿼터 약 1.37h×2 ≈ 2.7h 차감(추정, 카드 예상 3.7h보다 작음; 남은 주간 쿼터는 확인 불가).
**산출물** pull `results/compare_v75sib/raw/compare/v75_nog_sibling/runs/<NN>_<iid>/{patches,traces,logs,test_outputs}`, records `…/raw/compare/records.jsonl`, 채점 `results/compare_v75sib/v4_grade_v75_nog_sibling.jsonl`(16행, 실행별 `analysis/v71late_grade.py`·V4 로컬 Docker, harness_error 0, 빈 패치 0), 판정 `results/compare_v75sib/verdict.txt`·`v75sib_verdict.json`, 사후 보조표 `results/compare_v75sib/extra.txt`(`analysis/v75sib_extra.py`). results/는 .gitignore라 커밋하지 않음.
**판정(사전 등록): "지시 무시 → DISCARD"** (INVALID 아님: 대조 rich_3718 해결, 하네스 오류 0. 미검증 아님: landed v75 14·BASE 26 ≥ 5)
- **C(조작 확인) = 7/15 = 0.467 < 0.50.** 첫 소스 편집 뒤 grep 명령이 있는 실행 11/15, 그중 검색어가 에이전트가 바꾼 줄의 식별자와 겹친 실행 7. 8이었으면 통과였다(1실행 차이).
- **cov 중앙값**(정답 소스 파일을 하나 이상 고친 실행만): v75 **0.375**(n=14) vs BASE **0.200**(n=26), Δ = **+0.175**(MECH PASS 기준 +0.20 미달, 사전 등록상 보류 구간이지만 C 단계에서 먼저 DISCARD). 과제별 cov 중앙값 v75|BASE: rich_3052 0.083|0.083, rich_3675 0.200|0.200, fastapi_14986 0.500|0.250, rich_3535 0.500|0.500, rich_3480 1.000|0.750(landed 2|2).
- 해결(참고용, 판정에 쓰지 않음): v75 3/15(rich_3052 1/3, rich_3480 2/3, rich_3675 0/3, fastapi_14986 0/3, rich_3535 0/3) vs BASE 1/27(rich_3480 1/3). 대조 1/1.
- 평균 에이전트 시간 비 = **0.933**(v75 256.5초 ÷ 같은 과제 BASE 274.9초, 경고 기준 1.10 이하). 하네스 오류 0.
- **BASE는 `results/indeprepro/summary_runs.json`의 같은 5과제 기존 실행(번들 v10_temp10·v36_nograph, 27실행)이며 다른 세션·다른 GPU 실행이라 같은 조건 비교가 아니다.** 판정 규칙 자체가 이 비교를 전제로 사전 등록되었다.
**실패 분류(핵심 15실행 중 미해결 12)** 테스트 실패 11 / 시간·예산 초과 1(run 10 rich_3480, 8분 상한, 패치는 있음) / 빈 패치 0 / 패치 적용 실패 0 / 도구 루프·형식 오류 0(parse_error_hits 전 실행 0). 실행별 로그 `results/compare_v75sib/raw/compare/v75_nog_sibling/runs/<NN>_<iid>/logs/`.
**기준 번들 실패 분류(AGENTS §4, 리뷰 r1 🔴1 반영: 이전 판의 "BASE는 같은 분류로 나눈 자료가 없다(patch·예산 기록이 없다)"는 틀렸다 — `indeprepro.list_runs()` 27행 모두 patch·trace 경로가 있고, 출처 폴더마다 `records.jsonl`(budget_hit·error·parse_error_hits·agent_patch_chars)과 Docker 채점 로그가 있다)**
- 집계: `analysis/v75sib_base_fail.py`(분류 함수는 프로젝트 기존 `src/abv2/abv2_lib.py::classify_failure` 그대로: 패치 적용 실패 > 시간·예산 초과 > 도구 루프·형식 오류 > 빈 패치 > 테스트 실패, 실행마다 하나). 출력 `analysis/v75sib_base_fail_out.txt`(실행별 27+15행·경로·분포 포함, 자체 시험 13/13). 판정 스크립트·문구는 건드리지 않았다.
- 입력: BASE = 같은 5과제·번들 v10_temp10/v36_nograph 27실행(`indeprepro.list_runs()`, 판정 스크립트와 같은 선택). records = `data/compare_{v20,v22,v23,v24,v28,v58,v67,actbatch,budget}_gpu/compare/records.jsonl`·abv2는 `~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/records.jsonl`, 채점 행·로그 = `results/compare_<X>/v4_grade_<번들>.jsonl(.logs/)`·abv2는 `results/v3_abv2/<번들>.jsonl(.logs/)`(**abv2 5행은 V3 채점기**), 패치 = list_runs의 patch 경로. 27행 모두 records·채점 행이 1:1로 맞고 채점 행 resolved와 list_runs의 resolved가 27행 모두 일치하고(BASE 해결 1/27, 판정 스크립트와 같은 값), records의 agent_patch_chars와 패치 파일의 비어 있음이 모든 행에서 같은 방향임을 assert로 확인했다.
- 표(미해결 실행 수; v75는 핵심 5과제 15실행, 대조 rich_3718 제외):

| 번들 | 실행 | 해결 | 미해결 | 빈 패치 | 패치 적용 실패 | 테스트 실패 | 시간·예산 초과 | 도구 루프·형식 오류 |
|---|---|---|---|---|---|---|---|---|
| BASE v10_temp10 | 21 | 1 | 20 | 0 | 0 | 13 | 5 | 2 |
| BASE v36_nograph | 6 | 0 | 6 | 0 | 0 | 5 | 1 | 0 |
| **BASE 합계** | 27 | 1 | 26 | 0 | 0 | 18 | 6 | 2 |
| v75_nog_sibling | 15 | 3 | 12 | 0 | 0 | 11 | 1 | 0 |

- 시간·예산 초과의 내역: BASE 6 = budget_hit `tool` 5(abv2 fastapi_14986·rich_3480, v20·v28 fastapi_14986, v58 fastapi_14986) + `time` 1(compare_budget rich_3480); v75 1 = `time`(run 10 rich_3480). 이 중 패치가 빈 실행은 없고 모두 채점까지 갔다(채점 exit 1·2·137).
- 도구 루프·형식 오류 2 = parse_error_hits ≥ 1(abv2 rich_3535, v23 rich_3675). v28 fastapi_14986은 parse_error_hits ≥ 1이면서 budget_hit `tool`이라 우선순위로 시간·예산 초과에 센다(겹침 1건).
- 패치 적용 실패 0: 채점 행 error는 미해결 38실행(BASE 26 + v75 12) 모두 None이고, 채점 로그 38개에도 적용 실패 표지(APPLY_FAIL_RE)가 없다. 빈 패치 0: 패치 파일이 빈 실행이 42실행 중 0.
- 해석 주의: 분류별로 보면 v75의 미해결 12는 거의 테스트 실패(11/12 = 0.92)이고 BASE도 18/26 = 0.69가 테스트 실패다. BASE의 budget_hit `tool`(도구 한도 소진) 5건은 v75에는 0건이지만, BASE는 다른 세션·다른 GPU 실행이라 v75 효과로 읽지 않는다. 이 표는 §4 보고용이며 판정(사전 등록)에는 쓰지 않는다.
**해석 주의(reviewer 확인용, 사후 분석 — 판정 문구는 바꾸지 않았다; `analysis/v75sib_extra.py`)**
① 프롬프트 문구 그대로(편집 뒤 `git grep`)를 따른 실행은 6/15, 편집 뒤 어떤 grep이든 11/15, 어느 때든 `git grep` 9/15다. 사전 등록 C는 "편집 뒤 grep + 검색어가 바꾼 줄의 식별자와 겹침"이라 문구 이행보다 엄격하다. 편집 뒤 grep을 했는데 겹침이 없어 센 대로 빠진 4실행(run 2·7·12 rich_3675 3회와 run 6 rich_3052)은 모두 편집 뒤 `git grep`을 했다(예: `isatty`·`class Progress`·`check_choice` 검색). 즉 지시를 아예 무시한 것은 아니고, 사전 등록 지표가 이들을 못 센다.
② 위 ①로 C를 "편집 뒤 grep 아무거나"로 읽으면 0.733이라 DISCARD가 아니고, 그러면 Δ +0.175는 보류(0<Δ<0.20)다. 카드의 결과별 쓰임에서 MECH PASS가 아닌 결과(보류·FAIL·DISCARD)는 모두 "이 기법을 닫는다"이므로 어느 쪽으로 읽어도 결론은 같다.
③ cov Δ의 출처는 fastapi_14986(0.25→0.50)과 rich_3480(0.75→1.00, landed 각 2)뿐이고 나머지 세 과제는 중앙값이 같다. 풀링 중앙값(n=14 vs 26)과 다른 세션 BASE의 차이라 +0.175는 오차 안일 가능성이 크다(검정은 사전 등록에 없음, 하지 않음).
④ 실행 시간은 늘지 않았다(비 0.933). 부작용 경고 없음.
**쓰임(카드 규칙)** MECH PASS가 아니므로 v75는 11/27 시리즈 후보로 올리지 않고 이 기법(형제 위치 grep 1줄)을 닫는다. 대회 제출 0건, 번들·기존 커널 수정 0.

## LoRA v5 TPU push 준비 (카드 t_c991d176, 2026-11-21, CPU만·**데이터셋 업로드 0·커널 push 0**·대회 제출 0·git push 없음)
사용자 지시(11/21 22시): "LoRA v5 TPU push는 준비되면 코드까지 최종점검 후 진행해줘". 이 카드는 준비만 한다(리뷰 → fable-bot 최종점검 t_4a836684 → 필수 결함 0이면 reviewer가 push 카드). 앞 단계 t_5400271f(653096d). 학습 설정은 바꾸지 않았다.
**1. 데이터셋 `data/lora_v5_ds/`(git 제외, 비공개 `weense/gemma4-lora-v5-data`)**: 올라가는 파일 3개 + 메타.
| 파일 | 바이트 | 줄 | sha256 |
|---|---:|---:|---|
| manifest.json | 28,711 | 740 | `31ed027387d0721d2a691025a47867177b693a514ce37a692fbb2b9691caf5ff` |
| think8k_train.jsonl | 197,315,773 | 6,993 | `b0f04382c7bde07070513dd53a0e76884f7240a15f628eda3b91f8f72e879670` |
| think8k_valid.jsonl | 5,860,224 | 232 | `043f1632d81873f9c5cf400d9c44ceeb31bca8aacaffd7693cd6ad6c87b06a37` |
| dataset-metadata.json(메타) | 467 | 9 | `edecaecf1f9a660d92b0fad3f844698c34a5da72ebe3cd357c7638ab74aabd76` |
- `check_dataset.py` `ok: true`(토큰 49,020,504·창 6,993/232·검증 행 규칙·앞 64창 해시·토크나이저 sha 모두 일치, 출력 `analysis/lora_v5/tpu_dataset_check.json`).
- 메타데이터: v4 형식 그대로, license CC-BY-4.0, 설명에 **교사 모델과 라이선스를 추가**했다(키트 CC BY 4.0, Nebius SWE-rebench-openhands-trajectories CC BY 4.0, 교사 궤적 Qwen3-Coder-480B-A35B-Instruct 생성 Apache-2.0). 이전 설명에는 Qwen3-Coder가 없었다. `src/lora_v5/make_tpu_dataset.sh`의 `--description` 문자열만 같게 고쳤고, 그 스크립트를 scratch에 다시 돌려 manifest·train·valid 3파일이 출하본과 **바이트 동일**함을 `cmp`로 확인한 뒤 새 `dataset-metadata.json`을 가져왔다. 메타 사본 `analysis/lora_v5/tpu_dataset-metadata.json`(data/는 git 제외라서). 표 원본 `analysis/lora_v5/tpu_dataset_files.txt`.
**2. 커널 `kernels/lora_v5_tpu_train/`(v4 복사 + 6줄)**: `diff -r kernels/lora_v4_tpu_train kernels/lora_v5_tpu_train` 전체 = `analysis/lora_v5/tpu_kernel_diff.txt`. ① slug: metadata `id`·`title`(v4→v5). ② 데이터셋 소스: metadata `dataset_sources`, kernel.py `DATA_SLUG`. ③ 시간 가드: kernel.py `GUARD_S` 3.0→8.0 h, metadata `session_timeout_seconds` 11,400→29,400(= 가드 + 600초, v4와 같은 규칙). 그 밖의 차이 0: `check_tpu_kernel.py`가 ⓐ kernel.py 변경이 정확히 위 두 줄인지 ⓑ metadata가 v4 + 위 4개 키만 다른지(TpuV5E8, 비공개, `enable_internet` true, `enable_gpu` false, 모델 소스 같음) ⓒ 같은 인자로 다시 만든 vendor `build_kernel.py` 결과와 kernel.py가 **가드 줄(8.5→8.0)만** 다르고 metadata는 완전히 같은지 ⓓ vendor 19파일 diff 0(`check_vendor.py`) ⓔ 안에 든 학습기 파일(train.py·train_lib.py)이 v4와 같은지를 확인한다. 학습 설정(EXTRA_ENV: `C2_CONFIGS='d:q,o,down@30-59@8k'`, rank 32, alpha 32, lr 2e-4, sweep off, 2 epoch, 장치 8)은 v4와 같다. kernel.py sha256 `903f8672e111d2c7a5c97db931ce4934ed6c9689d3aaf538c759ec13eff64ebd`, kernel-metadata.json `cd86a90dff9681c757ed3f7262615c18f9179d168eb89b869ea30ae4f5437fef`.
- 데이터 경로(정적, `analysis/lora_v5/tpu_static_grep.txt`): kernel.py 안 데이터셋 이름은 `DATA_SLUG = 'gemma4-lora-v5-data'`와 metadata 소스 둘뿐이고 v4 이름 0건. 커널의 glob `{INPUT}/**/{DATA_SLUG}/**/manifest.json`을 `/kaggle/input/datasets/weense/<slug>/` 모양 임시 폴더에서 돌리면 v5 slug로 1건, v4 slug로 0건(v4 실행의 `launcher.json`도 `data_dir` = `/kaggle/input/datasets/weense/gemma4-lora-v4-data`). 학습기가 요구하는 manifest 변형 `think8k`가 `think8k_train.jsonl`·`think8k_valid.jsonl`을 가리키고 그 파일이 폴더에 있다. 학습기의 `load_variant`를 커널 텍스트에서 그대로 불러와 v5 데이터에 돌리면 해시 불일치 0(128개 확인)·검증 행 규칙 일치.
**3. 로컬 점검**(`bash src/lora_v5/tpu_prep_checks.sh`, 약 50초, 네트워크 없음, 결과 `ALL LOCAL CHECKS PASS`)
- 구문: Python 3.12.15 `py_compile` kernel.py(커널 폴더에 `__pycache__`가 안 생기게 같은 내용 사본으로), 안에 든 train.py·train_lib.py `compile()`, `bash -n` 3개(`make_tpu_dataset.sh`·`verify_download.sh`·`tpu_prep_checks.sh`). 커널 폴더 = kernel.py + kernel-metadata.json 2개뿐(`tpu_syntax_check.txt`).
- **스텝**: 학습기 코드(`make_plan`·`bucketize`)를 커널에서 불러와 v5 데이터에 돌린 값: 창 6,993/에폭(전부 손실 토큰 있음, 버려진 창 0), 스텝당 2창 → **에폭당 3,497스텝(마지막은 빈 짝), 2 epoch = 6,994스텝**, 학습 창 13,986. 같은 코드를 v4 데이터에 돌리면 1,368스텝([684, 684])·체크포인트 step 500·1000으로 v4 실행 기록(`analysis/lora_v4_train/metrics.json`)과 같다(재현 확인).
- **시간(가드 8h 안에 끝남)**: 근거는 v4 실측(같은 커널·설정·8,192 버킷 하나라 스텝 비용이 글 길이와 무관): 스텝 중앙값 2.803초, 시작 전 오버헤드 896.7초(가드 42.7 + 설치 98 + 모델 로드 352.8 + LoRA 적용 132.2 + 컴파일·probe 201.8 + 그 밖), 기준 검증 40.9초, 체크포인트 1개 평균 47.0초(48.8·43.4·48.7). v5 = 896.7 + 토큰화 증가 12.0 + 40.9 + 6,994 × 2.803(= 19,604) + 어댑터 14개 × 47.0(= 658) = **21,211초 = 5.89h**. 트레이너 중단 시각 `GUARD − 480초` = 7.867h → **여유 1.97h**. 스텝이 **3.82초(v4의 1.36배)**를 넘어야 가드에 걸린다. 학습기의 `update_horizon` 규칙(스텝 300과 체크포인트마다)을 같은 수치로 재생하면 어느 시점에도 horizon이 계획 6,994를 안 줄인다(코사인이 계획 끝까지 간다). 1단계 D1의 6.19h는 고정 시간 0.75h를 넉넉히 잡은 값이라 5.89h와 다르다. 가드 안에 끝난다는 뜻이고 **실제 TPU 값은 아니다**.
- **체크포인트**: 규칙은 v4와 같다(`FULL_EVERY` 1,000창마다 검증 손실 + PEFT 어댑터 + `resume/`(fp32 LoRA·Adam, 덮어씀), 끝에 `ckpt_final`; 커널 불변). 그래서 개수만 다르다.
| | v4 | v5 |
|---|---|---|
| 학습 창(2 epoch) | 2,736 | 13,986 |
| 스텝 | 1,368 | 6,994 |
| 어댑터 | 3개(ckpt_01000·02000·final) | 14개(ckpt_01000, 02000, 03000, 04000, 05000, 06000, 07001, 08001, 09001, 10001, 11001, 12001, 13001, final) |
| 어댑터 1개 | 108,980,640 B(180텐서, 같음) | 같음 |
| resume/(덮어씀) | 653,721,600 B(54,476,800 × 4 × 3) | 같음 |
| 출력 합계(로그 제외) | 980,663,520 B(0.98GB) | 2,179,450,560 B(2.18GB) |
  로그(`train_out/*`)는 v4 metrics 122,507 B·inner.log 66,114 B의 약 5배, 1MB 미만. Kaggle `/kaggle/working` 한도 20GB는 일반 지식이고 이 저장소 자료로 확인하지 않았다(2.18GB라 여유).
**4. push 절차서** `analysis/lora_v5/tpu_push_runbook.md`(실행 안 함): 사전 점검(P1~P6; P5 쿼터 기준은 남은 TPU 시간 **8.2h 이상**, 세션 상한 29,400초 = 8.17h) → 데이터셋 생성 → **올라간 데이터 확인(§4)** → 커널 push → 상태·판독(COMPLETE여도 `launcher.json`·`metrics.json`으로 성공 확인) → 거부·실패 처리표(TPU 재push 최대 2회, 세션 한도 거부는 세지 않고 +1h 뒤). 0B 아카이브 방어용 `src/lora_v5/verify_download.sh`는 로컬 사본으로 통과 3·실패 4(0B 학습 파일, 빠진 valid, 1바이트 변조 manifest, 0B zip)를 확인했다(`tpu_verify_download_selftest.txt`).
- **리뷰 r1 수정(0B 아카이브 대응)**: 알려진 사고(파일 목록·파일별 크기는 정상인데 **전체 zip만 0B·404가 ~2h**, 재업로드로 안 고쳐짐, 데이터는 정상)를 reviewer 스킬 기록(`kaggle-competition-lifecycle/references/dataset-upload-0b-archive.md`, 읽기만 함)에서 옮겨 절차를 뒤집었다. ⓐ **업로드 판정은 4a 서버 목록**(3개 파일, 0 없음, 크기 = §1 표). 4a가 틀릴 때만 §7-D 재업로드(최대 2회). ⓑ zip이 0B·404·`unzip -t` 실패이거나 내용이 어긋나면 **§7-Z**(재업로드 금지): `datasets download -f <name> -p $DL/files -o`를 3개 파일에 하고(`<name>.zip`으로 오면 풀어서), `verify_download.sh $DL/files`(ZIP 인자 없음) PASS + `check_dataset.py` ok + isPrivate이면 zip 0B는 코멘트에만 기록하고 커널 push로 진행. 받기 실패(0B·빠짐·404)는 30분 간격 최대 4회 더(2h), 내용 불일치는 기다리지 않고 바로 mount-check. ⓒ 그래도 안 되면 **§7-M CPU mount-check 커널** `kernels/lora_v5_ds_mountcheck/`(이 카드에서 만듦, **push 안 함**): 스크립트 커널, `enable_gpu`·`enable_tpu`·`enable_internet` false, 비공개, `dataset_sources` v5 데이터셋 하나, TPU 커널과 같은 glob으로 폴더를 찾아 3개 파일 크기·sha256을 §1 표와 비교, `/kaggle/working/mountcheck.json`(`{ok, files:[{name,size,sha256,match}]}`)을 쓰고 하나라도 틀리면 exit 1, 입력 루트는 env(`MC_INPUT_ROOT`·`MC_OUT`)로 바꿀 수 있음. `ok: true`면 TPU push로 진행, `ok: false`면 §7-D. push 1회 + 재push 최대 1회, GPU·TPU 쿼터 0, TPU 재push 횟수에 안 넣음. **로컬 시험**(`src/lora_v5/check_mountcheck.py`, `tpu_prep_checks.sh` 6절, 결과 `analysis/lora_v5/tpu_mountcheck_check.txt`): `data/lora_v5_ds` 복사본을 `input/datasets/weense/gemma4-lora-v5-data/`에 둔 가짜 입력 루트에서 **통과 1**(exit 0, ok true, 3/3 일치), **실패 4**(manifest 1바이트 변조(크기 같음, sha가 잡음)·학습 파일 0B·valid 빠짐·v4 slug 폴더에 마운트(glob 0건): 모두 exit 1, ok false). 정적: 메타 CPU·인터넷 끔·비공개·소스 1개, 스크립트의 기대값 = 로컬 파일, glob 문자열 = TPU 커널 glob. 7절은 절차서 §1 표에 실제 파일 sha256 8개가 다 있는지 확인한다(손으로 고치는 문서라서). **Kaggle에서 실제 실행은 안 했다.**
**5. 읽기 전용 Kaggle 호출(업로드 아님)**: v4·v3 자원에 `datasets status/files -v/metadata`, `kernels status/list --mine`을 돌려 출력 형식을 확인했다. 없는 데이터셋 id는 `403 Forbidden`, 없는 커널은 `Cannot access kernel ... kernels.get denied`로 나오고 둘 다 지금 v5가 없음을 뜻한다. v4 데이터셋 목록은 3개 파일(메타는 안 나옴), 크기가 로컬 v4와 같다. v3-tpu-smoke `CANCEL_ACKNOWLEDGED`, v3-tpu-train·v4-tpu-train `COMPLETE`. 쓰기 명령(`datasets create/version`, `kernels push`)은 실행하지 않았고 `-h`로 플래그만 봤다.
**파일**: `kernels/lora_v5_tpu_train/{kernel.py, kernel-metadata.json}`, `kernels/lora_v5_ds_mountcheck/{lora_v5_ds_mountcheck.py, kernel-metadata.json}`(리뷰 r1, 둘 다 push 안 함), `src/lora_v5/{check_tpu_kernel.py, check_mountcheck.py, tpu_report.py, tpu_prep_checks.sh, verify_download.sh}`, `make_tpu_dataset.sh`(설명 문자열만), `analysis/lora_v5/tpu_*`(10개), `.gitignore`(`outputs/lora_v5/` 1줄), `NOTICE.md` §17 1줄, 이 절.
**리뷰어가 볼 곳** (리뷰 r1: 🔴1 0B 아카이브 대응 뒤집기 → 위 4절 "리뷰 r1 수정", 🟡1 P5 쿼터 8.2h → 4절, 🟢 1·2·3·4는 reviewer가 확정: 29,400초 유지, 재업로드 상한 2회 승인, 6,994스텝 표기 맞음, 8.5h 템플릿 문구 그대로)
1. **카드의 "바꾸는 것은 셋뿐"과 6줄.** `title`은 slug와 함께 바뀌고, `session_timeout_seconds`는 가드에 딸린다. 11,400을 그대로 두면 Kaggle이 3.17h에 세션을 끊어 학습이 잘린다. v4 규칙(가드 + 600초)을 따라 29,400으로 했다(vendor 기본은 8.5h 가드에 32,000, 곧 여유 1,400초). 1,400초 여유를 원하면 30,200이다. 내가 정하지 않았다. → **리뷰 r1에서 reviewer가 29,400 확정**(학습기가 7.867h에 스스로 끝내므로 600초면 충분).
2. **스텝 수 표기.** 카드는 "6,993창 × 2 epoch", 설계 §3-2는 "6,992스텝"이라 썼다. 정확히는 창 6,993/에폭이고 스텝은 6,994다(스텝당 2창, 홀수라 에폭마다 빈 짝 1개). 최종점검 기준 5의 "약 6,993스텝/epoch"도 같은 혼동이다(에폭당 3,497스텝).
3. **`make_tpu_dataset.sh`의 설명 문자열을 고쳤다**(1단계에서 승인·커밋된 파일). 출하 데이터 3파일은 바이트 동일하고 바뀐 것은 `dataset-metadata.json`의 설명뿐이다.
4. **데이터셋 재업로드 상한 2회**는 내가 정한 제안값이다(카드는 커널 재push 2회만 정했다). → 리뷰 r1에서 승인, 단 **4a 서버 목록 불일치·ready 실패·mount-check `ok:false`에만** 적용(zip 0B는 해당 없음).
5. **0B 아카이브 사고**: 1차 제출 때는 저장소에서 경위를 못 찾아 "zip 0B면 실패 → 재업로드"로 썼고, 리뷰 r1(🔴)에서 사고 기록(reviewer 스킬, 저장소 밖)을 받아 **뒤집었다**: 4a 서버 목록으로 업로드를 판정하고, zip 0B·404는 §7-Z(파일별 받기, 재업로드 금지)·§7-M(CPU mount-check 커널)로 보낸다. 이 절차의 근거는 스킬 기록(rsna-knee 1건)이고 v5에서 같은 일이 생기는지, mount-check 커널이 Kaggle에서 실제로 도는지는 확인하지 못했다. §7-M의 재push 형식(새 slug에 `-b` 접미사)은 스킬 문장 "new slug (-b)"를 접미사로 읽은 해석이다. §7-Z에서 "받은 파일의 내용이 다르면 기다리지 않고 바로 mount-check"는 내가 더한 분기다(기다려도 내용은 안 바뀌므로).
6. **미확인**: 실제 TPU 실행(Tunix/Qwix는 로컬에서 못 돌림), 주간 TPU 쿼터 잔량(CLI로 못 읽음, 절차서 P5에서 사람이 확인), Kaggle 서버 처리·대기 시간(v4 대기 62.1h). 시간 5.89h는 v4 실측을 옮긴 추정이다(스텝당 비용이 v4와 같다는 가정: 모든 창이 8,192로 채워져 같은 모양이라는 점은 코드로 확인, TPU 상태는 확인 못 함).
7. 커널 docstring의 "8.5-hour wall-clock guard"와 train.py의 `FULL_GUARD_S` 기본값 8.5h는 vendor 원문이라 그대로 두었다(실제 값은 런처가 8h를 넘겨준다: `SMOKE_GUARD_S`·`FULL_GUARD_S` = `GUARD_S`).
8. **사용자 확인 대기 중인 항목(이 카드 범위 아님)**: 학습 비율 분모 14,296(1단계 카드 결정).

## LoRA v5 TPU 학습 1회 + T1 판정 (카드 t_f092ead5, 2026-11-21~23, **T1 PASS**, TPU push 1회·GPU 0·대회 제출 0·git push 없음)
사용자 승인 11/21 22시("준비되면 코드까지 최종점검 후 진행해줘", "Tpu쿼터는 20시간이고 나머지는 추천대로"). 앞 단계 t_c991d176(f11e901), 최종점검 t_4a836684(fable-bot, 필수 결함 0). 절차서 `analysis/lora_v5/tpu_push_runbook.md` 순서대로 했고 학습 설정·데이터는 바꾸지 않았다.
**1. 실행 기록(UTC)**
- 실행 전: 고정 sha 8/8 일치(`tpu_prep_checks.sh` ALL LOCAL CHECKS PASS, 7절 8/8), P5 TPU 쿼터 **20h**(사용자 확인, 2026-11-21 22시 KST, 기준 ≥8.2h 충족, CLI로 못 읽음), P3·P6(데이터셋·커널 없음)·P4(QUEUED·RUNNING 없음) 통과.
- 데이터셋 `weense/gemma4-lora-v5-data` 비공개 생성(`-u` 없음) 11-21 13:50:09~13:51:28Z, `datasets status` ready. 4a 서버 목록 3파일(28,711 / 197,315,773 / 5,860,224)=§1 표, 4b zip 18,212,774 B(0B·404 아님), 4c `verify_download.sh` VERIFY PASS, 4d `check_dataset.py` ok true, 4e isPrivate true. §7-Z·§7-M 불필요, **재업로드 0회**.
- TPU push **1회**: 2026-11-21 13:53:12Z, `weense/gemma4-lora-v5-tpu-train` **버전 1**. 거부(세션·쿼터) 0회, **TPU 재push 0회**(한도 2). 대기 중 상태 조회 3회(11-22 00:02Z·10:01Z QUEUED, 11-22 20:01Z COMPLETE), 자동 깨우기 3/12회.
- **대기(QUEUED)**: push 13:53:12Z → 학습 시작(`launcher.json` t0) 2026-11-22 12:43:53Z = **22.84h**(v4는 62.1h). 72시간 기한(11-24 13:53Z) 안에 시작.
- **실행**: 런처 349.82분 = 20,989.0초 = **5.83h**(트레이너 `elapsed_s` 20,977.6, 학습 `train_s` 19,353.2 = 5.376h, 모델 로드 252.9초). 종료 시각은 t0+경과로 계산해 약 11-22 18:33:42Z(추정). 절차서 예상 5.89h와 0.06h 차이.
- **쓴 쿼터**: 세션 5.83h(= 위 실행 시간). 실제 차감 값은 CLI로 못 읽는다(미확인). 사용자가 확인한 20h에서 빼면 약 14.2h 남았을 것(**추정**, Kaggle 웹 화면 확인 필요).
**2. 판독(절차서 §6)**: `launcher.json` `result` = "trainer finished", `inner_rc` 0. `metrics.json`: `done` true, `errors` [], `stopped_by_guard` false, `plan.steps` 6,994(에폭당 [3497, 3497]), `data.train_windows` 6,993, `hash_mismatches` [], `valid_rows_match_random0_rule` true, `summary.steps_done` 6,994, `epochs_done` 2.0, `final_verify_pass` true, 스텝 시간 중앙값 2.802초(v4 2.803, 한계 3.82초), `horizon_updates` 14개 모두 계획 6,994 유지(코사인 끝까지), 체크포인트 `ckpt_00000_base` + 어댑터 14개. 가드 종료(Q) 아님.
**3. 손실 추이**(`analysis/lora_v5_train/loss_trend_v5_out.txt`, 스텝당 값 6,994개, 전부 유한)
- 학습 손실: 에폭1 평균 0.3413 → 에폭2 0.2250(타깃 토큰 가중 0.3525 → 0.2517). 처음 100스텝 0.5253, 마지막 100스텝 0.2241. 500스텝 구간 평균: 0.4085 → 0.3612 → 0.3492 → 0.3308 → 0.3245 → 0.3132 → 0.3007 | (에폭 경계) 0.2432 → 0.2355 → 0.2360 → 0.2175 → 0.2215 → 0.2111 → 0.2106. 경계에서 한 번에 −0.058 떨어진다(v4에서 본 것과 같은 모양, 외움 가능성).
- grad_norm 중앙값 0.450, 최대 9.53(5 초과 2스텝), 학습률 최대 2e-4·마지막 2e-5.
- **검증 손실(native, 64창·14,085 타깃, 처음 값 그대로)**: 기준 0.191830 / 01000 0.221754 / 02000 0.227976 / 03000 0.227404 / 04000 0.228520 / 05000 0.229038 / 06000 0.225365 / **07001 0.218329(최소)** / 08001 0.223117 / 09001 0.223886 / 10001 0.222538 / 11001 0.219326 / 12001 0.223580 / 13001 0.221393 / **final 0.221234**. 기준 대비 final **+15.3%**(v4는 0.19183→0.18652로 −2.8%였다). 학습한 14개 모두 0.2183~0.2290 사이로 평평하다.
**4. 체크포인트 선택(v4 카드 t_dc9b832b 규칙)**: 학습된 체크포인트 최소 = ckpt_07001 0.218329, ×1.05 = 0.229245, final 0.221234 ≤ 0.229245 → **ckpt_final**. 다운로드: `outputs/lora_v5/ckpt_final/`(git 제외, .gitignore 확인).
**5. 어댑터 점검**(`check_adapter_keys_out.txt`, `check_adapter_values_out.txt`): 키 **180개, 빠진 키 0, 여분 키 0**(층 30~59 × q_proj·o_proj·down_proj × lora_A·B, 접두사 `base_model.model.model.language_model.layers.`), 형상이 모델 config(`data/gemma4_31b_config.json`; 전역층 head_dim 512, 슬라이딩 256)에서 계산한 값과 불일치 0, dtype BF16, 총 54,476,800개(metrics의 `lora_params`와 같음), 비유한값 0, B 텐서 90개 중 전부 0인 것 0(노름 2.91~7.72).
- `adapter_model.safetensors` sha256 **`e2c664a07e4908a8ad3c2739eb33a24b0de66c9e9aafba723ade0d1b1903b542`**(108,980,640 B), `adapter_config.json` sha256 `9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837`(v4와 같은 값; base_model `google/gemma-4-31b-it-qat-w4a16-ct`, r 32, α 32).
**6. T1 판정(사전 등록, 바꾸지 않음)**: ① 오류 없이 끝남 — **PASS**(done true, errors [], inner_rc 0, 가드 종료 아님, 6,994/6,994스텝, final_verify_pass true) ② 키 검사 — **PASS**(180/180, 빠짐 0, 여분 0) ③ native 검증 손실 ≤ 0.2398(= 0.19183 × 1.25 = 0.239787) — **PASS**(final 0.221234; 학습된 14개 중 최대 0.229038도 이하). **T1 PASS.**
**7. 읽을 때 조심할 것**
- 검증 손실이 기준보다 **올랐다**(+15.3%). T1 기준(+25% 이내)은 통과하지만 v4처럼 내려가지는 않았다. 가능한 설명은 검증 창이 v4와 같은 파일(`think8k_valid.jsonl` sha 043f1632…, 기준 손실이 v4와 소수 다섯째 자리까지 같음)이라 교사 생각이 복원된 새 학습 분포와 다르다는 것인데, 이것은 **가설이고 확인하지 않았다**. 이 손실은 64창 한 번 잰 값이라 에이전트 성능과 같은 말이 아니다.
- 학습 손실은 크게 내려갔지만(0.34→0.225) 검증 손실은 처음 1,000창 뒤 0.2218로 오른 뒤 평평하다. 에폭 경계 하락이 크고 검증은 같이 안 내려가서 외움 쪽을 의심하게 한다(근거는 모양뿐).
- 학습 비율 분모 14,296(오류 관찰 183개 제외, 사용자 승인 11/21 22시, t_b061d337)은 비율을 계산할 때만 쓰는 해석 값이다. 이 카드의 T1은 비율을 쓰지 않아 적용할 곳이 없었고 학습 설정·절차서도 바꾸지 않았다.
- **미확인**: vLLM·GPU에서 이 어댑터가 실제로 붙고 에이전트 결과가 나아지는지(GPU 점검은 별도 카드·사용자 승인 필요), TPU 쿼터 실제 차감 값.
**파일**(전부 `analysis/lora_v5_train/`): `metrics.json`·`launcher.json`·`inner.log`·`adapter_config.json`(Kaggle 출력 사본), `analyze_v5.py`(+`_out.txt`: 체크포인트·T1·선택 규칙), `loss_trend_v5.py`(+`_out.txt`), `check_adapter_keys.py`(+`_out.txt`), `check_adapter_values.py`(+`_out.txt`), `show_metrics.py`. 받은 원본 `outputs/lora_v5/`(git 제외): `train_out/`, `ckpt_final/`, 커널 로그 `gemma4-lora-v5-tpu-train.log`.

## LoRA v5 GPU 점검 1회 + 판정 — **FAIL, LoRA v5 종료·번들 안 만듦** (카드 t_80d29f36, 2026-11-23, GPU push 1회·TPU 0·대회 제출 0·git push 없음)
사용자 승인 11/23 "진행해줘". 앞 단계 t_f092ead5(T1 PASS, f95f3a7). 커널·판정 스크립트·사전 고정 해석은 결과 보기 전에 커밋 b8b9c0d(카드 댓글에 해석 기록).
**요약 맨 앞(사용자 지시 10번)**: 예산 문구 28(실제 배포 프롬프트)에서 **어댑터의 첫 응답은 기준과 구별되지 않는다**(생각 토큰 중앙값 148 vs 140, 비 1.057, Mann-Whitney p=0.354, 첫 도구 분포 TV 0.08 → 사전 규칙 셋 모두 충족). 교사 첫 단계 생각이 길었던(489토큰) 것은 28에서는 학습 효과로 나타나지 않았다.
**1. 실행**: 커널 `weense/gemma4-lora-v5-verify` 버전 1, push 2026-11-22T23:46:53Z(11/23 08:46:53 KST), 거부 0·재push 0. 어댑터 sha `e2c664a0…b542` 고정(`pinned: true`, 커널 안 확인 일치), 커널 COMPLETE, 커널 안 총 9,034.3초(2.51h). 어댑터 부착 확인 `adapter_loaded` true, `outputs_differ` 2/2. 쿼터 약 5.0h(= 2.51h × 2, **추정**; 웹 확인 못 함) → 남은 쿼터 약 11.3h(추정: 16.3 − 5.0). 단계 시간(`run_meta.json` 단계별 시작·끝 시각 차이): 서버(기준) 351초, 기준 팔 하네스 2,943초, 서버(LoRA) 4.4분, 오프라인 50+30프롬프트 9.9분, 예산 40 사본 7.9분, LoRA 팔 하네스 4,292초. 과제 12×2 순차, 단계 상한 합 239분 안에 끝남. 받은 원본 `results/lora_v5_verify/raw/`(git 제외, `run_meta.json` sha256 `96851df4…c0928`, `harness_records.jsonl` `f2b0a6b3…5222d`).
**2. 판정(사전 고정 관문, 스크립트 `analysis/lora_v5_verify_verdict.py`, 커널 VERDICT와 일치)**: **FAIL**. `time_only_miss` false(TIME 말고도 미달).
| 관문 | 기준 | 값 | 결과 |
|---|---|---|---|
| G1 파싱(n=80) | 하락 ≤2%p | 기준 97.5 → LoRA 98.75 (+1.25%p) | PASS |
| G2 initial(n=50) | 하락 ≤5%p | 100 → 100 (0%p), 생각 길이 비 1.057(보고만) | PASS |
| G2 mid(n=30) | 하락 ≤5%p | 100 → 100 (0%p), 생각 길이 비 0.79(보고만) | PASS |
| G6 첫 호출 뒤 생각 없는 호출 | 증가 ≤2%p | 기준 0/203, LoRA 0/260(트레이스 있는 11과제) | **스크립트가 "미측정"으로 FAIL**(rich_3772 LoRA 트레이스 없음, 닫는 쪽 처리). 잰 값은 0.0% vs 0.0% |
| 빈 패치 | LoRA ≤ 기준 | 기준 0, LoRA 1(rich_3772) | FAIL |
| 영어 아닌 응답 0 | LoRA 0 | 0(트레이스 있는 11과제) | "미측정"으로 FAIL(같은 이유) |
| `__public_sft` 명령 0 | LoRA 0 | 0(같음) | "미측정"으로 FAIL(같은 이유) |
| 하네스 오류 0(두 팔) | 0 | LoRA 1: rich_3772(`cut_by_task_wall_cap after 780s`) | FAIL |
| 호출 수 평균 | ≤ 기준 ×1.15 | 15.33 → 21.42, 비 **1.397** | FAIL |
| 도구 상한 걸린 실행 | ≤ 기준+2 | 기준 1, LoRA 4(rich_3006·3454·3882·3777; 예산 소진은 6과제) | FAIL |
| SAFE(항상 푸는 7 중 ≥6, 패치 비지 않음) | ≥6 | LoRA **5/7**(기준 7/7; rich_3006·3882 실패) | FAIL |
| TIME(과제당 평균 에이전트 시간) | ≤ 기준 ×1.10 | 186.5초 → 315.6초, 비 **1.692**(11/12쌍) | FAIL |
- **어느 해석에서도 결과는 같다**: G6·영어 아님·`__public_sft` 세 줄은 트레이스 누락 때문에 닫는 쪽으로 처리된 것이고 잰 값은 통과 수준이다. 그래도 실제로 잰 값이 미달인 관문이 6개(빈 패치, 하네스 오류, 호출 평균, 도구 상한, SAFE, TIME)다. rich_3772 쌍을 빼도 SAFE(7과제에 없음)·호출 평균·TIME(이미 11쌍)은 그대로라서 한 과제 때문에 뒤집히지 않는다.
- rich_3772 LoRA: 로그상 도구 12회 뒤, 재현 스크립트(`reproduce_recursion.py`, 무한 재귀 재현) `run_command` 두 번이 각각 약 240초(66.9→307.4초)·약 122초(357.1→479.6초) 걸려 에이전트 480초(8분 한도)를 다 쓰고, 과제 전체가 한도 780초에서 잘렸다(`cut_by_task_wall_cap`). 트레이스·패치 파일 없음(원인이 명령 시간 소모라는 것은 로그 읽기이고 다른 원인을 배제하지는 않았다). 기준 팔은 같은 과제에서 220초에 패치 2,691자를 냈다(해결 못 함).
**3. 시간 분해**: 시간비 1.692 = (과제당 완료 토큰 비 **1.301**: 5,021.5 → 6,532.4) × (토큰당 시간 비 **1.3005**) (곱 1.6918). 사전 위험 기록은 토큰당 시간 1.17배·토큰 ≤0.94배였는데 실제는 토큰이 1.30배로 늘고 토큰당 시간은 1.30배다(토큰당 시간에는 도구 실행 시간도 섞여 있어 decode만의 값이 아님).
**4. 추가 보고 9(생각 길이, 하네스 실행의 응답 단위, 토큰은 gemma tokenizer)**
| | 기준 | LoRA | LoRA/기준 |
|---|---|---|---|
| 첫 응답 생각 | n=12, 중앙값 90.5, 평균 110.5, 합 1,326 | n=11, 중앙값 105, 평균 116.1, 합 1,277 | 중앙 1.16, 평균 1.051 |
| 그 뒤 응답 생각 | n=203, 중앙값 47, 평균 223.9, 합 45,448 | n=260, 중앙값 33, 평균 209.4, 합 54,447 | 중앙 0.702, 평균 0.935 |
| 과제당 도구 호출(12쌍 평균) | 14.82 | 22.27 | 1.50 |
| 과제당 LLM 호출 | 17.45 | 24.64 | 1.41 |
- 뒤 응답 생각 중앙값은 줄었지만(47→33) 호출 수가 늘어(203→260) 합은 오히려 +20%다. 첫 응답 생각은 길어지지 않았다(교사의 489토큰 쪽으로 가지 않음).
- 과제별 호출(도구/LLM) 기준→LoRA: fastapi_14463 7/9→17/20, rich_3006 16/19→28/34, rich_3454 15/18→28/30, rich_3718 11/14→12/15, rich_3882 17/19→28/30, rich_3905 14/16→14/16, rich_4077 16/21→23/25, rich_3063 9/11→18/18, rich_3480 14/17→24/24, rich_3521 16/18→25/25, rich_3772 21/23→없음, rich_3777 28/30→28/34.
- 해결 수(커널 안 하네스 채점, 참고용, AGENTS §1-3상 판정 근거 아님): 기준 8/12, LoRA 6/12(항상 푸는 7 중 7 → 5, 가끔 푸는 5 중 1 → 1). 12과제라 개선·악화 주장은 하지 않는다.
**5. 추가 보고 10(오프라인 초기 프롬프트 50개, 같은 세션, 두 팔)**: b28 = 현재 문구, b40a = 예산 문구 전부 40(system 2곳+user 1곳), b40u = user의 허용 호출 줄만 40(학습 데이터와 같은 위치). 4개 작업 모두 n=50 완료, 건너뜀 0.
| 변형/팔 | 생각 토큰 중앙값(평균) | 첫 도구 | 계획 항목 수 평균 | "40" 언급 |
|---|---|---|---|---|
| b28 기준 | 140.0 (164.8) | run_command 32, read_file 17, write_file 1 | 0.56 | 0 |
| b28 LoRA | 148.0 (166.6) | run_command 28, read_file 21, write_file 1 | 0.34 | 0 |
| b40a 기준 | 129.5 (182.6) | 32/17/1 | 0.60 | 0 |
| b40a LoRA | 129.0 (147.0) | 30/19/1 | 0.48 | 0 |
| b40u 기준 | 130.5 (186.4) | 32/15/3 | 1.00 | 0 |
| b40u LoRA | **436.5 (338.0)** | run_command 42, read_file 8 | **2.56** | 2 |
- 어댑터 28→40 짝 비교(n=50): b40a는 생각 토큰 변화 중앙값 −1, 첫 도구 바뀐 것 5, 계획 항목 +0.14(사실상 변화 없음). **b40u는 생각 +267 토큰(중앙값), 첫 도구 바뀐 것 18, 계획 항목 +2.22**. 기준 팔의 28→40 변화는 b40a 중앙 +4·바뀐 첫 도구 12, b40u 중앙 +1.5·8로 작다.
- 읽는 법: 어댑터는 **user 허용 호출 줄이 40일 때만**(학습 데이터와 같은 모양) 길게 생각하고 계획을 쓴다. 배포 프롬프트(28)와 system까지 40으로 바꾼 b40a에서는 기준과 구별되지 않는다. 계획에 적힌 호출 수(`stated-calls`)는 모든 변형에서 추출된 것이 0개라서 비교하지 못했다. 이 해석은 50개 프롬프트 한 번 생성에서 나온 것이고 원인(학습 데이터 형식에 민감함)은 확인하지 않았다.
**6. 실패 분류(AGENTS §4, `analysis/lora_v5_verify_failure_class.py`, 프로젝트 classify_failure, 판정에는 안 씀)**
| 분류 | 기준 팔 | LoRA 팔 | LoRA 과제(로그) |
|---|---|---|---|
| 빈 패치 | 0 | 1 | rich_3772(`harness/lora/logs/rich_3772.log`; 원인은 시간: 480초 다 씀, 분류기는 빈 패치로 나옴) |
| 패치 적용 실패 | 0 | 0 | |
| 테스트 실패 | 3 (rich_3063·3480·3772) | 0 | |
| 시간·예산 초과 | 1 (rich_3777, 도구 상한) | 5 | rich_3006·3882·3777(도구 상한 28), rich_3063·3521(8분 세션 한도) |
| 도구 루프·형식 오류 | 0 | 0 | |
- 해결 못 한 수: 기준 4, LoRA 6. 분류 우선순위가 예산 소진 > 빈 패치 > 테스트 실패라서, LoRA의 못 푼 6개 중 5개는 예산(시간·도구)을 다 쓴 실행이고(그 5개도 패치는 있었고 테스트는 실패했다) 1개는 빈 패치다. 파일: `analysis/lora_v5_verify_failure_class_out.txt`. 과제별 표는 `analysis/lora_v5_verify_report_out.txt`.
**7. 결정(카드 규칙)**: FAIL → **LoRA v5 종료**. 번들 `v77_lora_v5`·제출 노트북·check_bundle·presubmit·validate는 **만들지 않았다**(PASS일 때만). 재push 0회(관문 미달은 다시 시도하지 않음, 커널 오류 아님). 대회 제출 0, TPU push 0, git push 없음.
**8. 읽을 때 조심할 것**: 12과제·한 번 실행이라 해결 수 차이(8→6)는 노이즈와 구별되지 않는다. 판정은 해결 수가 아니라 행동·시간 관문에서 났다(호출 +40%, 시간 ×1.69, 도구·시간 예산 소진 과제 6개). 오프라인 첫 응답 지표(28)로는 기준과 구별되지 않는데 하네스 실행에서는 호출 수와 시간이 늘었다는 점은 확인한 사실이고, 그 원인은 확인하지 않았다. 쿼터 값은 추정이다.
**파일**: `analysis/lora_v5_verify_verdict.py`(+자체시험), `analysis/lora_v5_verify_failure_class.py`, 출력 `analysis/lora_v5_verify_{VERDICT_out.txt,verdict_out.json,report_out.txt,failure_class_out.txt}`, 커널 `kernels/lora_v5_verify/`, 원본 `results/lora_v5_verify/`(git 제외).


## LoRA v6 데이터 빌드 D1′ (규칙 "나") — **PASS** (카드 t_48660de7, 2026-11-23~24, CPU만·**업로드 0**·TPU/GPU push 0·대회 제출 0·git push 없음)
사용자 승인 11/23 밤 "일단 해보자", 11/24 "시간제약은 나중에 생각하고 점수올리는 방법에 집중". 설계 `~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v6/design.md`를 구현했고, 선택 규칙은 두 번 바뀌었다(아래 경위). 상세·표는 `docs/lora_v6_prep.md`, 출력은 `analysis/lora_v6/`.
**기록(AGENTS §3.5, 설계 §기록)**: LoRA 학습 데이터 한 종류 안에서 **손실 선택과 예산 문구 두 가지를 바꿨고, 일정 때문에 ablation은 하지 않는다.** 이 데이터로 점수가 달라져도 둘 중 무엇 때문인지는 이 카드로 알 수 없다.
**0. 경위(선택 규칙)**: ① 설계 원안(최종 `model_patch`가 바꾼 파일의 edit_file·write_file + submit_patch)으로 만든 첫 빌드는 학습 단계 1,881·교사 창 1,482였고 train sha `01e0b266…65a4`는 **폐기(선택 규칙 정정 전)**. `model_patch`가 작업 폴더 전체의 git diff라 교사의 임시·검증 스크립트가 들어 있어(patch 파일 1,734 중 새 파일 1,090) 학습 단계의 667(35%)이 고치는 단계가 아니었다(사용자 지적 + 리뷰어 재분석). ② 리뷰어 정정 1′(테스트 경로·새 최상위 파일 제외, submit 유지)은 빌드하지 않았다. ③ **사용자 결정 2026-11-24 00:06 규칙 "나"**: 학습 = `edit_file`만, 대상이 최종 patch에서 상태 `modified`이고 `path_kind == other_nested`(테스트 경로·최상위 파일 제외). write_file·submit_patch는 학습 안 함(학습되던 submit 499 중 457이 28번째 호출 뒤라서 예산 28과 어긋남 — 리뷰어 측정). 문턱은 1,000 대신 D1′-n(672 ±1% = 665~679)·D1′-s(교사 손실 토큰 몫 ≥ 30%).
**1. 구현**: `src/lora_v6/kit_build.py`(v5 복사 + 세 가지만 변경, v3·v4·v5 코드 그대로, sha256 `223a8119…9cb9`). (1) 교사 학습 단계 = 규칙 "나"(`step_selected`; v5의 글 남음·오류 관찰 조건은 그 위에 그대로), 나머지 교사 단계는 손실 0 이력(글은 v5처럼 정리된 글 그대로 보임) (2) 교사 창 첫 user `Tool calls allowance` 28(v5 40) (3) 손실 토큰 0인 교사 창은 안 씀(`windows2`의 `if trained:` 가드는 v5에 이미 있었고, v6에서 새로 한 것은 학습 단계 0인 궤적(36개)을 오류 아닌 창 0개로 받기 + 출하 파일에서 손실 0 창 0개 검사 + 가드를 끈 변이 검출). 파일: `make_tpu_dataset.sh`(id `weense/gemma4-lora-v6-data`), `check_dataset.py`, `d1_summary.py`(출하 파일만으로 다시 셈 + 폐기한 첫 빌드와 호출 단위 비교), `build_twice_check.sh`, 테스트·변이 `tests/lora_v6/`.
**2. patch 파일 일치(카드 1번)**: 원본 parquet(sha `14048dd1…efa1` 확인)의 `model_patch`에서 `diff --git a/X b/Y` 머리줄 1,734개를 읽었고 읽지 못한 것 0, 빈 patch 0(modified 644·new 1,090). 호출 경로와 patch 경로를 같은 규칙(원본 작업 폴더→`/workspace`, `/workspace/`·`./` 떼기)으로 맞춘 뒤 **정확한 문자열 일치**로 판정. **불일치**: edit_file 997 중 130, write_file 2,057 중 1,437, 그중 이름만 같은 의심 3건(규칙 오류 아닌 다른 파일 2 + 잘못된 작업 폴더 이름 1), 작업 폴더 밖 절대 경로 0. patch 쪽: 1,734 중 edit/write 호출이 안 닿은 것 471(새 파일 470 + 기존 파일 수정 1). 따로 짠 patch 읽기와 `kit_build.patch_files`는 593개 patch 전부에서 같은 파일·상태를 읽는다.
**3. D1′ 수치(전부 충족, `analysis/lora_v6/d1_report.txt`)**: D1′-n 학습 교사 단계 **672**(edit_file 672만; 665~679) · D1′-s 교사 손실 토큰 몫 **41.44%**(교사 498,662 / native×2 704,754) ≥ 30% · 학습 단계 중 run_command·read_file **0**, write_file **0**, submit_patch **0**, 테스트 경로 **0**, 최상위 **0**(출하 파일의 호출 글에서 대상을 읽어 따로 분류; 전부 `edit_file|modified|other_nested`) · 교사 창 문구 28 **598/598 = 100%** · 오염 **0**(v5와 같은 검사, valset id 109·PR 번호, 교사 593 인스턴스·430 저장소, 출하 train+valid 3,566창 전체 텍스트) · `__public_sft` **0** · 두 번 빌드 **8/8 sha 일치**(train `482d608d6774356ff4e43a8f807ee2ec5a73d1ad9c50f1cf5abb077a0381938a`, valid `043f1632…06a37`(v4 파일 그대로), manifest `355136c1aa8614c010fd655d50da280aca63476b0261d0337e4eec721fa8384c`) · 테스트 **36 passed**(v6 24 + v5 정렬 12) · 변이 **32/32 검출**(v5에서 가져온 14 + v6 18: submit 학습·write_file 학습·최상위 포함·테스트 경로·새 파일·이름 바뀐/지운 파일·patch에 없는 파일 edit·write_file을 patch 파일에 켠 경우·read_file 선택·탐색 손실 다시 켬·문구 40·손실 0 창 유지·호출 경로 미정규화·파일 목록 무시·머리줄 a쪽만 읽기·문구 계수 누락·학습 단계 0인 궤적을 오류로 처리·손실 몫 native 1배) · TPU 추정 **3.34h**(3,334스텝 × 2.80초 + 0.75h; v5 실행 3.00초/스텝으로 교차 확인 2.78h) ≤ 6.5h.
**4. 보고만**: 학습 단계 (도구|patch 상태|경로 종류) `edit_file|modified|other_nested` 672 · 생각 길이 토큰 중앙값 **409.5**·평균 **416.2**(글자 1,604·1,615.3; 첫 빌드 90·251.7, v5 22·99.9) · 창 수 교사 **598**(첫 빌드 1,482, v5 4,257)·native 1,368×2 → 에폭당 **3,334**(첫 빌드 4,218, v5 6,993), 검증 232 · 궤적별 학습 단계 최소 0(36궤적)·중앙 1·최대 6, 1개 이상 557/593 · **첫 빌드 대비 빠진 단계 1,209** = write_file 602(테스트 경로 311·최상위 290·중첩 1) + submit_patch 499 + edit_file 108(modified 테스트 34·modified 최상위 42·new 테스트 14·new 최상위 18) · 학습된 edit 672 중 추가한 줄이 최종 patch에 하나도 안 남은 것 9(전부 남음 632·일부 24·삭제만 7; 리뷰어는 이전 714에서 12로 셌고 같은 714에 내 정의를 쓰면 9라 정의가 다르다).
**5. 읽을 때 조심할 것**: 학습 단계가 첫 빌드의 36%로 줄었고 36개 궤적은 학습 단계가 0이라 교사 창이 없다. submit_patch의 학습은 native 창(v4 창 그대로, 두 번)에만 남는다 — 이 변경이 호출 수·종료 시점에 주는 영향은 이 카드로 알 수 없다. TIME·일정은 사용자 결정대로 보고만 한다. 미확인: 이 데이터로 학습한 어댑터의 행동·점수(TPU·GPU 단계는 별도 카드·사용자 승인).
**파일**: 위 코드·`docs/lora_v6_prep.md`·`analysis/lora_v6/{build_report.json,instances_train.txt,d1_report.txt,twice_build_sha.txt,tests_out.txt,mutants_out.txt,unmatched_patch_files.py,unmatched_patch_files_out.txt}`. 산출 `data/lora_v6_build/`·`data/lora_v6_ds/`(git 제외, 업로드 0).

## LoRA v6 TPU 학습 1회 + T1 판정 (카드 t_7134c333, 2026-11-24, **T1 PASS**, TPU push 1회·GPU 0·대회 제출 0·git push 없음)
사용자 승인 11/24 "결과 좋으면 tpu gpu 바로 진행해줘", 선택 규칙 '나'(11/24 00:06). 부모 t_48660de7(D1′ PASS, 리뷰 r2 승인, 커밋 77b95d4). 절차는 v5 절차서(`analysis/lora_v5/tpu_push_runbook.md`)를 v6 이름으로 따랐고 학습 설정은 v5와 같다(커널 diff 4줄: `analysis/lora_v6_train/tpu_kernel_diff.txt`). 전 과정 로컬 커밋: 준비 933b0ff, 결과 이 절.
**1. 실행 기록(UTC)**
- 실행 전: 로컬 sha가 부모 8/8 표와 일치(train `482d608d…` 87,937,110 B 3,334줄, valid `043f1632…`, manifest `355136c1…`), `check_dataset.py` ok, 커널 점검 ok(3,334스텝·체크포인트 ckpt_01000~06000 + final + base, 예상 2.89h). P5 TPU 쿼터 약 14h(**추정**, 웹 미확인, 기준 ≥8.2h 충족), P3·P6(없음)·P4(QUEUED·RUNNING 없음) 통과.
- 데이터셋 `weense/gemma4-lora-v6-data` 비공개 생성(`-u` 없음) 2026-11-23 15:38:05~15:38:38Z, `datasets status` ready. 4a 서버 목록 3파일(28,903 / 87,937,110 / 5,860,224) = 표, 4b zip 5,327,565 B(0B·404 아님), 4c `verify_download.sh` VERIFY PASS, 4d `check_dataset.py` ok true, 4e isPrivate true. §7-Z·§7-M 불필요, **재업로드 0회**.
- TPU push **1회**: 2026-11-23 15:39:20Z, `weense/gemma4-lora-v6-tpu-train` **버전 1**. 거부 0회, **TPU 재push 0회**. 대기 중 상태 조회 2회(11-23 23:46Z QUEUED, 11-24 07:46Z RUNNING) + reviewer 조회 1회(COMPLETE, 11-24 08:58Z), 자동 깨우기 2/12.
- **대기(QUEUED)**: push 15:39:20Z → 학습 시작(`launcher.json` t0) 2026-11-24 05:47:35Z = **14.14h**(v5 22.84h, v4 62.1h). 72시간 기한(11-26 15:39Z) 안에 시작.
- **실행**: 런처 `elapsed_s` 10,401.8초 = **2.889h**(트레이너 10,391.2초, 학습 `train_s` 8,785.2초 = 2.44h, 모델 로드 253.1초, install 29.1초). 종료 약 11-24 08:40:57Z(t0+경과, 추정). 예상 2.89h와 같다(부모 추정 3.34h보다 0.45h 짧음).
- **쓴 쿼터**: 세션 2.89h. 실제 차감은 CLI로 못 읽는다(미확인). 11/23 추정 14h에서 빼면 약 **11.1h 남음(추정, 웹 확인 필요)**.
**2. 판독(절차서 §6)**: `launcher.json` `result` "trainer finished", `inner_rc` 0, 가드 `rc` 0(DEVCOUNT 8 tpu). `metrics.json`: `done` true, `errors` [], `stopped_by_guard` false, `plan.steps` 3,334(에폭당 [1667, 1667]), `data.train_windows` 3,334, `hash_mismatches` [], `hash_checked` 128, `valid_rows_match_random0_rule` true, `train_tokens` 22,691,973, `train_targets` 1,203,416, `summary.steps_done` 3,334, `epochs_done` 2.0, `final_verify_pass` true, 스텝 시간 중앙값 2.801초(v5 2.802), `horizon_updates` 7개 모두 계획 3,334 유지(코사인 끝까지), `sweep.ran` false(lr 2e-4 고정). 체크포인트 `ckpt_00000_base` + 어댑터 7개(01000~06000, final) = 설계와 같음. 가드 종료 아님.
**3. 손실 추이**(`analysis/lora_v6_train/loss_trend_v6_out.txt`, 스텝당 값 3,334개, 전부 유한)
- 학습 손실: 에폭1 평균 0.2460 → 에폭2 0.1348(타깃 토큰 가중 0.2966 → 0.1917). 처음 100스텝 0.3134, 마지막 100스텝 0.1346. 500스텝 구간 평균: 0.2828 → 0.2368 → 0.2304 → 0.1683(에폭 경계 1,667 포함) → 0.1418 → 0.1296 → 0.1197(마지막 334스텝). grad_norm 중앙값 0.497, 최대 5.31(5 초과 1스텝), 학습률 6.7e-6 → 피크 2e-4 → 마지막 2e-5.
- **검증 손실(native, 64창·14,085 타깃, 처음 값 그대로)**: 기준 0.191830 / 01000 **0.196949(최소)** / 02000 0.211644 / 03000 0.217306 / 04000 0.208209 / 05000 0.207899 / 06000 0.209767 / **final 0.211347**. 기준 대비 final **+10.2%**(v5 +15.3%, v4 −2.8%), ckpt_01000 +2.7%. 검증 손실은 처음 500스텝 뒤가 가장 낮고 02000~03000에서 오른 뒤 0.208~0.211에서 평평하다. 학습 손실은 에폭 경계 뒤 크게 내려가는데(0.246 → 0.135) 검증은 같이 안 내려간다(v4·v5에서 본 모양과 같고 외움 쪽 의심, 근거는 모양뿐).
**4. 체크포인트 선택(v4 카드 t_dc9b832b 규칙: final ≤ 학습된 체크포인트 최소 × 1.05면 final)**: 학습된 체크포인트 최소 = ckpt_01000 0.196949, ×1.05 = 0.206796, final 0.211347 > 0.206796(final/최소 = 1.0731) → **규칙상 final 아님, ckpt_01000**(규칙의 else는 "최소 체크포인트"로 읽었다; v4 카드는 이 경우 고정하지 말고 block하라고만 적었고 이번 카드는 규칙대로 고르라고만 적었다). 다운로드: `outputs/lora_v6/ckpt_01000/`, 비교용으로 `outputs/lora_v6/ckpt_final/`도 받음(둘 다 git 제외, .gitignore 확인). **주의**: ckpt_01000은 500/3,334스텝(15%) 시점이고 학습률이 피크 근처다. final은 T1 기준(0.2398)을 통과하지만 선택 규칙에는 못 든다.
**5. 어댑터 점검**(`check_adapter_keys_out.txt`, `check_adapter_values_out.txt`, `adapter_sha256.txt`; 두 체크포인트 모두): 키 **180개, 빠진 키 0, 여분 키 0**(층 30~59 × q·o·down × lora_A·B), 형상이 모델 config(`data/gemma4_31b_config.json`)에서 계산한 값과 불일치 0, dtype BF16, 총 54,476,800개, 비유한값 0, B 텐서 90개 중 전부 0인 것 0(B 노름 ckpt_01000 1.37~3.15, final 2.05~5.52).
| 체크포인트 | `adapter_model.safetensors` sha256 | 바이트 | `adapter_config.json` sha256 |
|---|---|---|---|
| **ckpt_01000(규칙 선택)** | `8156ed9fab786d05a0b6d5c282aec74858203ea665508a8325cf2adb3b479a9c` | 108,980,640 | `9c569980…f837`(v4·v5와 같음) |
| ckpt_final(비교용) | `b71da250e22c4654e7276cf58d75d170341bb191d5fb7e060156dde1d4ccfc32` | 108,980,640 | 같음 |
**6. T1 판정(사전 등록, 바꾸지 않음)**: ① 오류 없이 끝남 — **PASS**(done true, errors [], inner_rc 0, 가드 종료 아님, 3,334/3,334스텝, final_verify_pass true) ② 키 검사 — **PASS**(180/180, 빠짐 0, 여분 0) ③ native 검증 손실 ≤ 0.2398(= 0.19183 × 1.25 = 0.239787) — **PASS**(규칙 선택 ckpt_01000 0.196949; final 0.211347; 학습된 7개 최대 0.217306도 이하). **T1 PASS.**
**7. 읽을 때 조심할 것**
- 검증 손실이 기준보다 **올랐다**(final +10.2%, 최소 ckpt_01000도 +2.7%). 64창 한 번 잰 값이고 에이전트 성능과 같은 말이 아니다. 검증 파일은 v4·v5와 같다(`think8k_valid.jsonl` sha 043f1632…, 기준 손실 0.19183이 소수 다섯째 자리까지 같음).
- 선택 규칙이 가장 이른 체크포인트를 가리켰다. 이것이 "덜 외운 어댑터가 낫다"인지 "거의 안 학습된 어댑터"인지는 이 카드에서 구별하지 않았다(ckpt_01000은 B 노름이 final의 약 60%). GPU 점검에서 어느 쪽을 붙일지는 부모 카드 값(규칙)을 따르되, final을 쓸지는 reviewer·사용자 판단.
- 학습 시간은 v5(5.83h)의 절반이고 비용은 같은 스텝당 2.8초다(스텝 수 3,334 대 6,994).
- **미확인**: vLLM·GPU에서 이 어댑터가 실제로 붙고 에이전트 결과가 나아지는지(GPU 점검 t_c660c85f), TPU 쿼터 실제 차감 값.
**파일**(전부 `analysis/lora_v6_train/`): `metrics.json`·`launcher.json`·`inner.log`·`adapter_config.json`(Kaggle 출력 사본), `analyze_v6.py`(+`_out.txt`: 체크포인트·T1·선택 규칙), `loss_trend_v6.py`(+`_out.txt`), `check_adapter_keys.py`(+`_out.txt`), `check_adapter_values.py`(+`_out.txt`), `adapter_sha256.txt`, `show_metrics.py`. 받은 원본 `outputs/lora_v6/`(git 제외): `train_out/`, `ckpt_01000/`, `ckpt_final/`, 커널 로그 `gemma4-lora-v6-tpu-train.log`.

## LoRA v6 대비 2: v77_lora_v6 번들 + 제출 노트북 미리 올리기 (카드 t_5b944d9c, 2026-11-24, 노트북 push 1회·COMPLETE·출력 sha 일치, **대회 제출 0**·GPU/TPU push 0·git push 없음)
사용자 지시 11/24 17시("T1이 PASS면 대비 2를 해줘 … 제출은 하지 않는다"). 부모 t_7134c333 T1 PASS·리뷰 승인, reviewer 코멘트가 고정한 어댑터는 **ckpt_01000**(`8156ed9f…`, v4 규칙). GPU 점검 t_c660c85f와 따로·동시에 진행했고 서로 기다리지 않았다. 근거 문서 `analysis/claude_1115/last_tries_plan_1123.md` §4 대비 2. 이 노트북은 GPU 점검이 FAIL이면 쓰지 않는다(사용자 결정).
**1. 번들 `submissions/v77_lora_v6/`** (기준 v10_temp10, 바뀐 종류 LoRA 하나)
- 만든 법: `python3 -B src/make_v77_bundle.py`(v10 폴더 복사 + `agent.yaml` `model:` 줄 아래 `adapter: main_lora` + `adapters/main_lora/`에 ckpt_01000 두 파일; 부모 고정 sha와 다르면 중단, 폴더가 있으면 중단) → `python3 -B src/build_zip.py submissions/v77_lora_v6 submissions/v77_lora_v6.zip`. 어댑터 파일은 git 제외(`.gitignore` `submissions/v77_lora_v6/adapters/`; zip도 `*.zip`으로 제외), sha는 `submissions/v77_lora_v6.CHANGES.md`에 기록.
- 파일 6개: `agent.yaml`(v10 + 3행 `adapter: main_lora`), `configs/sampling.yaml`·`eval_config.yaml`·`prompts/system.md`(v10과 바이트 동일), `adapters/main_lora/adapter_config.json`(916 B, `9c569980…f837`), `adapters/main_lora/adapter_model.safetensors`(108,980,640 B, `8156ed9fab786d05a0b6d5c282aec74858203ea665508a8325cf2adb3b479a9c`). rank 32 alpha 32, 층 30~59, q·o·down. `diff -r submissions/v10_temp10 submissions/v77_lora_v6` = `Only in adapters` + agent.yaml 한 줄.
- **zip: `submissions/v77_lora_v6.zip` 86,342,962 B, sha256 `ff364d9ce4e7dd4ac3d7ae5db1e20ab31cc7e230ed2e600e0e3d9b18558ed32b`, md5 `965cf2b417a224ef7de28dd27fccba23`**, 압축 해제 108,986,785 B(3 GiB 한도의 3.38%), 확장자 위반 0, `max_time_minutes: 8`. 두 번 만들어 sha 같음(Python 3.13.9/zlib 1.2.13 두 번, Python 3.12.15/zlib 1.3.2 한 번도 같음). 회귀 확인: 같은 파이썬으로 v8_lora_c1을 다시 만들면 커밋된 zip과 같은 `5c1b61bc…`(10월에 Kaggle 출력과 일치한 값).
- 검사: `check_bundle.py`(.venv) PASS, `check_bundle_h0211.py`(.venv_h0211, swegemma 0.2.11 / adk_submission 0.2.13) PASS(validate_directory·compile_submission PASS, 어댑터 발견 `main_lora`, enable_thinking·thinking_budget 4096 확인), `presubmit_check.py v77_lora_v6` 1~5 PASS(작업 폴더·zip 푼 폴더 검사, zip 결정성, 금지 파일 0, 오염 검사 0건(허용 3건은 일반어), 기준 대비 추가 2·변경 1). 노트북 COMPLETE 뒤 같은 명령 전체: 6(노트북 COMPLETE, 출력 sha 일치)·8(같은 파일 이전 제출 없음) PASS, **7 FAIL — 이전 제출 58782750(v69 4/4)이 PENDING이라서**(오늘 UTC 제출 0건). 제출 직전 게이트 항목이고 이 카드는 제출하지 않으므로 그대로 둔다. 결과 `analysis/claude_1115/v77_presubmit_out.txt`.
- v8_lora_c1과 다른 점: ① v8은 SequentialAgent(explore+coder)이고 어댑터가 `sub_agents/coder.yaml`(`coder_lora`)에 붙었다. v77은 v10 단일 에이전트라 루트 `agent.yaml`에 붙는다(v21_loradummy·점검 어댑터 팔과 같은 위치). ② rank 32, 108,980,640 B(v8: rank 16, 90,099,408 B). ③ 출처가 `weense/gemma4-lora-v6-tpu-train`의 `ckpt_01000/`(같은 출력에 `ckpt_final/` 등이 있어 sha 일치 파일만 쓴다). ④ eval_config는 v10의 것(240초/28회/8분/80턴; v8은 60초/60회/5분/100턴).
**2. GPU 점검 어댑터 팔과의 대조** (`analysis/claude_1115/v77_vs_verify_arm.py` → `v77_vs_verify_arm_out.txt`; 대조 대상 `kernels/lora_v6_verify/lora_v6_verify.py` sha256 `7c40198b873caa42…`, 카드 t_c660c85f가 18:10에 생성한 것; 푸시 전이라 그쪽이 바뀌면 다시 돌려야 한다). 커널 소스를 ast로 읽고(실행 안 함) 커널과 같은 방식으로 어댑터 팔 폴더를 임시로 만든 뒤 v77과 바이트·파싱값으로 대조했다. **고치지 않았다.**
- **같음**: `prompts/system.md`·`configs/sampling.yaml`·`eval_config.yaml` 바이트(475cc9b7…, ad111bda…, 916cf6cb…), 파싱값(temperature 1.0 / top_p 0.95 / max_output_tokens 8192 / thinking_budget 4096 / include_thoughts true; 240초·28회·8분·80턴), 도구 9개(순서까지), `agent.yaml`(어댑터 이름 줄 제외), 어댑터 `adapter_model.safetensors`·`adapter_config.json` 바이트와 sha(`8156ed9f…`·`9c569980…`), rank 32·alpha 32·dropout 0·층 30~59·q/o/down·base 모델명, 어댑터 출처(`gemma4-lora-v6-tpu-train/ckpt_01000`), 기준 번들 zip sha(`b217467b…`), 어댑터 이름 정규화 뒤 폴더 전체(6파일 sha), `discover_adapters`(rank 32), vLLM 명령의 LoRA 플래그 4종·`--lora-modules` 항목 1개.
- **다름(5행, 원인은 두 가지)**: ① **어댑터 이름** 점검 `lora_v6` / v77 `main_lora`(카드가 `main_lora`로 지정). 이 이름 때문에 따라오는 것: `agent.yaml` 바이트(sha `49aef2e6…` / `1ca614e0…`), 압축 해제 크기(108,986,783 / 108,986,785 B, 이름 2자 차이), vLLM `--lora-modules` 이름. 가중치·프롬프트·설정은 같다. [해석] 이름은 레이블이라 동작에 영향이 없을 것으로 보지만 `main_lora` 이름으로 vLLM에 붙여 본 적은 없다(G-1 부착 확인은 `attnmlp` 이름의 가짜 어댑터였다). ② **config sha 고정**: 점검 커널은 `adapter_config.json`의 sha를 고정하지 않고(같은 폴더에서 복사만, 모델 파일 sha만 고정) v77 노트북은 둘 다 고정한다. Kaggle 출력의 `ckpt_01000/adapter_config.json`을 내려받아 `9c569980…`임을 확인했다.
- 참고: vLLM 서버 플래그(`--max-loras`·`--max-lora-rank` 값)는 스코어러가 정하며 번들이 정하지 않는다. 공식 제한 중 어댑터 관련은 확장자(`.safetensors`)뿐이고 rank 32는 validate·compile을 통과했다.
**3. 제출 노트북 `weense/gemma4-agent-submit-v77-lora-v6`** (`kernels/submit_v77_lora_v6/`, 생성 `python3 -B src/make_submit_v77_kernel.py`: 두 번 생성해 py sha 같음 `051ff2a3…`, 만들 때 폴더에서 다시 만든 zip sha가 커밋된 zip과 같은지 단언)
- 설정: CPU(`enable_gpu` false), `is_private` true, 인터넷 off, `competition_sources` = `gemma-4-developer-agent`, `kernel_sources` = `weense/gemma4-lora-v6-tpu-train`. `kaggle kernels pull -m`로 Kaggle 쪽 메타데이터와 원격 소스(sha `051ff2a3…`)가 로컬과 같음을 확인했다.
- 어댑터는 **내장하지 않고 kernel_sources로 받는다**(v8 방식). 이유: 내장하면 108,980,640 B의 base64 약 145 MB를 소스에 넣어야 한다(소스 한도는 확인하지 못했다). 규칙: 학습 커널은 우리 자신의 출력이고 외부 데이터가 아니다. 선례: 같은 방식의 v8_lora_c1 노트북은 10/8에 제출되어 COMPLETE(제출 56925315, 점수 0.08)였다. 노트북은 `/kaggle/input/notebooks/weense/gemma4-lora-v6-tpu-train/ckpt_01000/<파일>`에서 읽고(없으면 글롭), **두 파일의 sha256이 고정값과 같을 때만** 복사하며, 다르면 RuntimeError로 zip을 쓰지 않는다.
- 로컬 모의 실행(`analysis/claude_1115/v77_notebook_dryrun.sh`, `/kaggle/` 경로를 임시 폴더로 바꿈) 3종 PASS: ① 알려진 마운트 + `ckpt_final` 미끼 → 출력 zip sha = 기대값 ② 다른 이름 폴더 아래(글롭 경로) → 같음 ③ `ckpt_01000` 이름 아래 `ckpt_final` 파일 → RuntimeError, zip 0개(`v77_notebook_dryrun_out.txt`).
- **push 1회**: 2026-11-24 09:15:43Z(18:15:43 KST), **version 1**. 09:17:12Z COMPLETE(실행 약 20초). 재push 0.
- 노트북 로그: `adapter … ckpt_01000/adapter_config.json 916 bytes sha256 OK`, `… adapter_model.safetensors 108980640 bytes sha256 OK`, `submission.zip 86342962 bytes sha256 ff364d9c…`, **`sha256 OK; /kaggle/working: ['submission.zip']`**.
- **출력 `submission.zip`을 내려받아 sha256 `ff364d9ce4e7dd4ac3d7ae5db1e20ab31cc7e230ed2e600e0e3d9b18558ed32b` = 로컬 `submissions/v77_lora_v6.zip`**(86,342,962 B 같음).
- 마감: 11/26 08:59 KST 전에 push를 끝냈다(약 38시간 앞). 이 version 1이 이미 있어서 마감 뒤 새 비공개 버전이 막히더라도 낼 수 있다(제출은 사용자가 "제출해줘"라고 할 때만).
**4. 읽을 때 조심할 것**
- 이 번들은 V4 채점도 GPU 실행도 하지 않았다. 성능·속도 주장 없음. 어댑터가 vLLM에서 실제로 붙는지, 호출 수·시간·점수는 GPU 점검(t_c660c85f)과 점수 A/B가 알려 준다. 런타임 게이트(§1-6, 과제당 평균 에이전트 시간 ≤ 1.10 × v10)는 아직 측정 전이다. 점검이 FAIL이면 이 번들·노트북은 쓰지 않는다.
- 선택 체크포인트는 reviewer 코멘트의 규칙 값(ckpt_01000)이다. 사용자가 final(`b71da250…`)로 override하면 번들·노트북을 새 번호로 다시 만들어야 한다(기존 번들 수정 금지).
- `.gitignore`에 `submissions/v77_lora_v6/adapters/` 한 줄을 더했다. NOTICE.md 변경 없음(번들 본문은 v10_temp10 그대로, 어댑터 학습 데이터 출처는 LoRA v6 데이터 절에 이미 있음, 새 출처 없음).
**파일**: `src/make_v77_bundle.py`, `src/make_submit_v77_kernel.py`, `submissions/v77_lora_v6/`(+`.CHANGES.md`, zip은 git 제외), `kernels/submit_v77_lora_v6/`, `analysis/claude_1115/{v77_vs_verify_arm.py,v77_vs_verify_arm_out.txt,v77_notebook_dryrun.sh,v77_notebook_dryrun_out.txt,v77_presubmit_out.txt}`.

## LoRA v6 GPU 점검 1회 + 판정 — **FAIL, LoRA v6 종료·점수 A/B 요청 안 함** (카드 t_c660c85f, 2026-11-24, GPU push 1회·TPU 0·대회 제출 0·git push 없음)
사용자 승인 11/24 "결과 좋으면 tpu gpu 바로 진행해줘". 부모 t_7134c333(T1 PASS, 리뷰 승인, 고정 어댑터 ckpt_01000). 커널·판정 스크립트는 결과 보기 전에 커밋 3f2b71a(이후 두 파일 수정 0: `git diff 3f2b71a`로 확인). TIME은 사용자 결정 11/24("시간제약은 나중에")에 따라 **보고만**, 관문 아님.
**요약 맨 앞**: 사전 고정 관문 **FAIL**(미달 4: 빈 패치, 호출 수 비, 도구 상한 실행, SAFE). 파싱·생각 있는 응답·영어·`__public_sft`·하네스 오류는 통과. 어댑터 부착은 확인됨(`adapter_loaded` true, `outputs_differ` 2/2). 결정(카드 규칙): FAIL → **LoRA v6 종료**. 점수 A/B 요청 없음, 번들 만들기·제출 없음(대비 2 번들·노트북 t_5b944d9c의 v77_lora_v6은 점검 FAIL이라 쓰지 않는다는 사용자 결정에 따라 쓰지 않음).
**1. 실행**: 커널 `weense/gemma4-lora-v6-verify` **버전 1**, push 2026-11-24T09:17:15Z(18:17:15 KST), 거부 0·재push 0. push 전 실행·대기 커널 0 확인. QUEUED→RUNNING 약 4.5분(커널 본문 시작 09:21:45Z). 커널 안 총 **9,757.2초 = 2.71h**, 종료 12:04:20Z(F_verdict). 어댑터 `ckpt_01000` sha `8156ed9f…9a`·config `9c569980…f837` 고정, 커널 안 확인 일치(`pinned` true). **쿼터 약 5.4h = 2.71h × 2(추정, 웹 확인 못 함: 브라우저가 Kaggle에 로그인 안 됨)**. 남은 쿼터 약 10.2h(추정: 계획 문서 15.6 − 5.4; 사용자 화면값 11h16m은 TPU일 수 있다고 reviewer가 정정, GPU 실제 값 미확인). 단계 시간(로그 기준): 서버(기준) 392초, 기준 팔 하네스 3,132초, 서버(LoRA) 264초, 오프라인 80프롬프트 약 810초·예산 40 사본 약 881초, LoRA 팔 하네스 약 4,100초. 단계 상한 합 239분 안(162.6분)에 끝남. 받은 원본 `results/lora_v6_verify/raw/`(git 제외; `run_meta.json` sha256 `ed52cdc4…f991`, `harness_records.jsonl` `28ec2aec…8bba`).
**2. 판정(사전 고정 관문, `analysis/lora_v6_verify_verdict.py` 재계산 = 커널 VERDICT.txt, 일치 true)**: **FAIL**.
| 관문 | 기준 | 기준 팔 | LoRA 팔 | 결과 |
|---|---|---|---|---|
| G1 파싱(n=80) | 하락 ≤2%p | 98.75 | 98.75 (0.0%p) | PASS |
| G2 initial(n=50)/mid(n=30) | 하락 ≤5%p | 100 / 100 | 100 / 100 (0.0%p). 생각 길이 중앙값 비 1.124 / 1.304(보고만) | PASS |
| G6 첫 호출 뒤 생각 없는 호출 | 증가 ≤2%p | 0/264 | 1/320 (+0.31%p) | PASS |
| 빈 패치 | LoRA ≤ 기준 | 0 | **3** (rich_3063·3480·3772) | **FAIL** |
| 영어 아닌 응답 / `__public_sft` | 0 | 0 / 0 | 0 / 0 | PASS |
| 하네스 오류 | 0 | 0 | 0 (예산 소진 과제: 기준 2, LoRA 9) | PASS |
| 호출 수 평균(도구) | ≤ 기준×1.15 | 19.67 | 24.17, 비 **1.229** | **FAIL** |
| 도구 상한 걸린 실행 | ≤ 기준+2 | 2 | **8** | **FAIL** |
| SAFE(항상 푸는 7 중 ≥6) | ≥6 | 7/7 | **3/7** | **FAIL** |
| TIME(보고만, 관문 아님) | (v5 한도 1.10, 참고) | 230.6초 | 292.1초, 비 1.267(12/12쌍) | 보고 |
- 트레이스 12/12가 두 팔에 모두 있어서 "측정 못 해 FAIL로 처리한" 관문은 없다. 하네스 오류 과제가 없어서 "오류 과제를 뺀 값"은 공식 판정과 같다(스크립트 보고: no harness-error task).
- SAFE에서 놓친 4과제: rich_3454·3718·3882·4077(전부 도구 상한 28에서 끝났고 패치는 있었으나 해결 못 함). 푼 3: fastapi_14463·rich_3006·rich_3905. (v5는 rich_3006·3882를 놓침.) 기준 팔은 9/12 해결(항상 푸는 7 모두), LoRA 4/12(참고용, 커널 안 하네스 채점이며 AGENTS §1-3상 판정 근거 아님).
**3. 시간 분해(보고만)**: 시간비 1.267 = (과제당 완료 토큰 비 **1.205**: 6,181.3 → 7,450.2) × (토큰당 시간 비 **1.051**) (곱 1.267). v5는 1.692 = 1.301 × 1.3005였다. v6는 토큰 증가가 v5보다 작고 토큰당 시간은 거의 기준과 같다. 12쌍 모두 끝나서 쌍 수는 12(v5는 11).
**4. v5 대 v6 (각 실행은 자기 기준 팔을 가진다. 같은 12과제·같은 두 팔 구성)**
| | v5 (ckpt_final, e2c664a0) | v6 (ckpt_01000, 8156ed9f) |
|---|---|---|
| 과제당 도구 호출 기준 → LoRA (비) | 15.33 → 21.42 (1.397) | 19.67 → 24.17 (**1.229**) |
| 과제당 LLM 호출 기준 → LoRA (비) | 17.92 → 23.58 (1.316) | 23 → 27.67 (1.203) |
| 과제당 에이전트 시간 s (비) | 186.5 → 315.6 (1.692) | 230.6 → 292.1 (1.267) |
| 시간비 = 토큰비 × 토큰당 시간비 | 1.692 = 1.301 × 1.3005 | 1.267 = 1.205 × 1.051 |
| 과제당 완료 토큰 기준 → LoRA | 5,021.5 → 6,532.4 | 6,181.3 → 7,450.2 |
| 도구 상한 실행 기준 / LoRA | 1 / 4 | 2 / **8** |
| 예산 소진 실행(도구·시간) 기준 / LoRA | 1 / 6 | 2 / **9** |
| SAFE LoRA (기준) | 5 (7) | **3** (7) |
| 빈 패치 기준 / LoRA | 0 / 1 | 0 / **3** |
| 하네스 오류 | 1 | 0 |
| 해결 기준 / LoRA (참고) | 8 / 6 | 9 / **4** |
| G1 / G2 initial·mid / G6 (%p) | +1.25 / 0·0 / 미측정 | 0.0 / 0·0 / +0.31 |
- 같은 모델·같은 12과제의 **기준 팔끼리**도 v5 대 v6에서 과제당 도구 호출 15.33 → 19.67(+28%), 해결 8 → 9로 달랐다. 한 번 실행의 노이즈가 이 정도라는 뜻이고, 12과제·1회라 해결 수 차이로 개선·악화를 주장하지 않는다. 호출 비(1.397 → 1.229)가 줄어든 것의 일부는 기준 팔이 늘어난 데서 온다.
- 과제별 LoRA 호출(도구/LLM) v5 → v6: fastapi_14463 17/20→28/30, rich_3006 28/34→19/23, rich_3454 28/30→28/37, rich_3718 12/15→28/31, rich_3882 28/30→28/36, rich_3905 14/16→12/15, rich_4077 23/25→28/31, rich_3063 18/18→20/20, rich_3480 24/24→28/28, rich_3521 25/25→15/17, rich_3772 없음→28/34, rich_3777 28/34→28/30. 과제별 기준 대 LoRA 벽시계·패치 크기·해결은 `analysis/lora_v6_verify_report_out.txt`.
**5. 생각 길이(첫 응답 대 이후 응답, gemma tokenizer, 하네스 실행의 응답 단위)**
| | 기준 | LoRA | LoRA/기준 |
|---|---|---|---|
| 첫 응답 | n=12, 중앙값 98.0, 평균 104.6, 합 1,255 | n=12, 중앙값 90.0, **평균 226.4**, 합 2,717 | 중앙 0.918, 평균 2.165 |
| 이후 응답 | n=264, 중앙값 44.0, 평균 209.7, 합 55,365 | n=320, 중앙값 34.5, 평균 161.7, 합 51,736 | 중앙 0.784, 평균 0.771 |
- 이후 응답 생각은 중앙·평균 모두 줄었다. 첫 응답은 중앙값은 같은데 평균이 2배라서 긴 꼬리가 있다(어느 응답인지는 이 카드에서 보지 않았다). v5: 첫 응답 중앙값 90.5 → 105, 이후 47 → 33.
**6. 추가 보고(사용자 지시 11/24, 보고만, 관문 아님)**: 두 arm 각각 과제당 write_file 호출, 최종 패치의 새 파일 수, 테스트 경로를 고친 실행 수.
| | 기준 | LoRA |
|---|---|---|
| write_file 호출 합 / 과제당 평균 / ≥1 호출한 실행 | 19 / 1.58 / 10 | 32 / 2.67 / 9 |
| 최종 패치의 새 파일 합 / 패치 있는 과제 | 7 / 12 (평균 0.58, ≥1인 실행 4) | 4 / 9 (평균 0.44, ≥1인 실행 4) |
| 최종 패치가 테스트 경로를 건드린 실행 | **0** | **0** |
- 패치가 없는 LoRA 3과제(rich_3063·3480·3772)는 새 파일 0으로 셈. LoRA의 write_file 증가 32 중 8은 rich_3063 한 과제(`test_escape.py` 등 루트 스크립트 반복 작성, 소스는 못 고치고 480초 소진), rich_4077 7. 경로 규칙은 `src/lora_v6/kit_build.py::path_kind`.
**7. 실패 분류(AGENTS §4, `analysis/lora_v6_verify_failure_class.py`, 프로젝트 classify_failure, 판정에는 안 씀)**
| 분류 | 기준 팔 | LoRA 팔 | LoRA 과제(로그 `results/lora_v6_verify/raw/harness/lora/logs/<id>.log`) |
|---|---|---|---|
| 빈 패치 | 0 | 0 | (분류 우선순위상 예산 소진이 먼저라 0; 실제 빈 패치는 3) |
| 패치 적용 실패 | 0 | 0 | |
| 테스트 실패 | 2 (rich_3521·3772) | 1 | rich_3521 |
| 시간·예산 초과 | 1 (rich_3063, 도구 상한) | 7 | rich_3454·3718·3882·4077(도구 상한, 패치 있음), rich_3480·3772(도구 상한, 패치 0), rich_3063(8분 세션 한도, 패치 0) |
| 도구 루프·형식 오류 | 0 | 0 | (분류기 값. 아래 관찰 참고) |
- 해결 못 한 수: 기준 3, LoRA 8. 파일 `analysis/lora_v6_verify_failure_class_out.txt`.
**8. 트레이스를 읽은 관찰(`analysis/lora_v6_verify_trace_notes.py` 출력 `…_trace_notes_out.txt`. 세기만 한 것이고 원인은 확인하지 않았다)**
- **rich_3480 LoRA: 트레이스의 tool_call 항목 57개 중 submit_patch 27개**(응답 27개 중 25개가 한 응답에 `edit_file`+`submit_patch`를 같이 냄, `analysis/lora_v6_verify_parallel_calls_check_out.txt`). 결과가 잡힌 submit_patch 25개가 모두 `patch_size 0, files_changed 0`이고, 확인한 앞쪽 edit_file은 `old_string not found`로 실패했다. 첫 호출도 읽기 없는 `edit_file`. 하네스가 센 도구 호출은 28이라 트레이스 항목 수와 다르다(기준 팔 트레이스 항목 합 265 대 하네스 평균×12=236도 같은 식으로 다르다: 세는 방식 차이이고 이유는 확인하지 않았다). 분류기는 "도구 상한"이라 적지만 내용은 빈 submit_patch 반복이다. 기준 팔은 같은 과제에서 submit_patch 0번, 패치 1,364자로 해결.
- **rich_3772 LoRA: 첫 호출이 `submit_patch`**(아무 것도 고치기 전, 이어서 edit_file 2번). 그 뒤 읽기·grep을 반복하다 28회 상한 직전에 edit_file·submit_patch·edit_file을 냈지만 최종 패치는 0자로 끝났다(기준 팔은 15번 호출에 패치 2,053자, 해결은 못 함).
- 두 팔 첫 도구 호출(12과제, 트레이스 항목 기준): 기준 run_command 7·read_file 4·write_file 1, LoRA run_command 6·read_file 3·**edit_file 2·submit_patch 1**(읽기 없이 수정·제출로 시작). submit_patch 트레이스 항목 합 기준 15, LoRA 47(27이 rich_3480). 파일 `analysis/lora_v6_verify_parallel_calls_check.py`도 같은 트레이스 항목 기준.
- 오프라인 첫 응답(예산 문구 28, n=50) 첫 도구: 기준 run_command 28·read_file 21·write_file 1, LoRA run_command 24·**edit_file 10·write_file 7**·read_file 8·submit_patch 1. 첫 도구 분포 거리 TV 0.34(사전 규칙 기준 0.15, v5는 0.08), 생각 토큰 중앙값 비 1.124(p=0.251), "indistinguishable" **false**. 생각 평균은 LoRA 673 대 기준 184로 긴 꼬리. v5에서는 28에서 기준과 구별되지 않았던 것과 다르다.
- 이것은 교사 편집(edit_file) 단계를 학습한 어댑터가 읽기 전에 편집으로 시작하는 쪽으로 기울었다는 **가능한 읽기**이지만 이 카드에서 검증하지 않았다(학습 데이터 첫 단계 분포나 ckpt별 비교는 하지 않았다).
**9. 읽을 때 조심할 것**: 12과제·1회. 결론의 근거는 해결 수가 아니라 사전 고정 행동 관문이다. 미달 4개 중 빈 패치(0 → 3)·도구 상한(2 → 8)·SAFE(7 → 3)는 한도에서 멀고, 호출 비(1.229 대 1.15)는 한도에 가깝다. reviewer가 부모 승인 때 "ckpt_01000이 기준에서 덜 벗어나 행동 관문은 통과할 가능성이 크다"고 적은 예상은 맞지 않았다(확인한 사실). 쿼터 값은 추정이다. 점수 A/B는 요청하지 않는다.
**파일**: `analysis/lora_v6_verify_verdict.py`(+자체시험·`tests`, 3f2b71a), `analysis/lora_v6_verify_failure_class.py`, `analysis/lora_v6_verify_trace_notes.py`, 출력 `analysis/lora_v6_verify_{VERDICT_out.txt,verdict_out.json,report_out.txt,failure_class_out.txt,trace_notes_out.txt}`, 커널 `kernels/lora_v6_verify/`, 원본 `results/lora_v6_verify/`(git 제외).

## LoRA v6-B CPU 확인 — 탐침 번들 B1·B2 + 가짜 모델 S1~S4 + 판정 C1~C6: **C3 둘 다 FAIL → 두 형태 모두 종료(공식 읽기), B 종료** (카드 t_8f650b51, 2026-11-24, CPU만·**GPU 0·TPU 0**·대회 제출 0·`submissions/` 새 번들 0·git push 없음)
**1. 무엇을 했나**: 스펙(`~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v6b/design.md`)대로 "탐색은 기준 모델, 편집은 v6 어댑터(ckpt_01000)"인 SequentialAgent[explore, patch] 탐침 번들 두 형태를 만들고, 채점기와 같은 하네스(.venv_h0211: swegemma 0.2.11, adk_submission 0.2.13, google-adk 1.36.1)를 가짜 모델·가짜 도커로 돌려 요청 원문을 기록했다. 하네스·l1_probe 파일은 고치지 않았다(새 파일 `analysis/lora_v6b/`만).
**2. 측정 조건 (AGENTS §4)**
- 번들(zip 없음, `analysis/lora_v6b/probe_bundles/`): B1·B2 공통 `agent.yaml` sha 60a5e229…, `configs/sampling.yaml` ad111bda…·`eval_config.yaml` 916cf6cb…·`prompts/system.md` 475cc9b7…는 v10_temp10과 **바이트 동일**, 어댑터 `main_lora` = v77 복사(가중치 8156ed9f…, config 9c569980…, 두 번들 모두 확인). B1: explore.yaml 8257374f…, patch.yaml d1e4d3b7…(include_contents default). B2: explore.yaml 0ba4bf1a…(output_key repair_plan), patch.yaml bc5602c1…(include_contents none), patch.md 80cd2358…(system.md + 설계 꼬리 `{repair_plan}`). 둘 다 explore.md b5536528…(system.md 4,683 B + 설계 고정 문단). v10 대비 diff 표: `analysis/lora_v6b/out/bundle_diff.txt`.
- 검증 세트: **V4가 아님**(점수 안 씀). 공개 과제 2개, V4 밖: fastapi_14356(S1·S2·S2x·C0), rich_3130(S3·S4). 형태 B1·B2는 같은 과제를 받는다.
- 생성 환경: 가짜 OpenAI 서버(`fake_llm.py` 서브클래스, 요청 원문 그대로 기록) + FakeDocker, **실제** run_agent_sandbox·compile_submission·ADK Runner·nudge 루프·예산 게이트. 모델·GPU 없음, 응답은 대본. 어댑터 부착은 모델 필드(`main_lora`)로만 보임(행동은 모름).
- 예산: eval_config.yaml 값(timeout 240초 / 도구 28 / 8분 / 턴 80) 그대로. sampling은 v10 바이트. 압축 설정(events_compaction)은 안 넣음(l1_probe와 같음).
- 실행: 8회(S1~S4 × B1·B2) + 보충 S2x 2회, 전부 새 프로세스. 같은 10회를 한 번 더 새 프로세스로 돌려 요청 로그·트레이스·도커 명령 지문 **10/10 동일**(`determinism.txt`).
- 결과: `results/lora_v6b/{c1..c6,table,VERDICT,determinism,control}.txt`, 요청 원문 `results/lora_v6b/requests_dump/<형태>_<대본>_{patch,explore}_req0.json`(이슈 본문이 들어 있어 git 제외), 같은 표 사본 `analysis/lora_v6b/out/`.
**3. 실행 8회 (rc 전부 0)**
| 실행 | 요청 합(explore/patch) | 도구 사용(ctx) | 시도(explore/patch) | 막힘(BudgetExceeded) | 패치 B | 끝 |
|---|---|---|---|---|---|---|
| B1·B2 S1 | 14 (11/3) | 11 | 10/2 | 0 | 101 | submit_patch 정상 |
| B1·B2 S2 | 44 (41/3) | 28 | 40/2 | 13 | 0 | agent_error 없음, submit_patch는 실행(patch_size 0) |
| B1·B2 S3 | 8 (5/3) | 3 | 4/2 | 0 | 101 | 정상 |
| B1·B2 S4 | 47 (6/41) | 28 | 5/40 | 17 | 0 | `Agent exceeded tool call budget (28 calls)` |
| (보충) B1·B2 S2x | 80 (80/0) | 28 | 80/0 | 52 | 0 | `Agent exceeded turns budget (80 turns)` |
**4. 판정 (설계 표 그대로, 기준은 결과를 보기 전에 `judge.py`에 고정)**
| 번호 | 결과 | 숫자 |
|---|---|---|
| C1 | official PASS / literal FAIL | validate_directory·compile_submission·크기·확장자·선언 도구·리프별 enable_thinking·구조 19/19 모두 PASS(B1·B2). `check_bundle_h0211.py` 자체는 rc=1: 마지막 (e)가 루트의 `agent.model`을 읽는데 SequentialAgent에는 없어 AttributeError(docs/l1_harness_check.md Q8의 알려진 스크립트 한계). 어느 쪽으로 읽을지는 reviewer 판단 |
| C2 | PASS | S1·S4 × B1·B2: explore 요청 11/11·6/6이 모델 `gemma-4-31b-it-qat-w4a16-ct`, patch 요청 3/3·41/41이 `main_lora`. 다른 이름으로 간 요청 0 |
| C3-B1 | **FAIL** | S1의 patch 첫 요청(#11): native tool_calls **0**(기대 10), 역할 tool 메시지 **0**(기대 10), `For context:` **21**(기대 0 = 호출 10 + 결과 10 + 최종 답 1). 이슈 본문·explore 최종 답은 사용자 문장 안에 있음 |
| C3-B2 | **FAIL** | S1의 patch 첫 요청(#11): 메시지 2개(system, user). 이슈 본문 **없음**(system에도 messages에도 False), explore 최종 답은 있음(system의 `{repair_plan}` 자리 + 사용자 문장 `For context: [explore] said: …` 1개), tool 메시지 0, native 호출 0 |
| C4 | PASS (둘 다, 조작 확인 포함) | S4: 시도 45(explore 5 + patch 40) > 28이라 상한이 실제로 시험됨. ctx.tool_calls_used = **28**, 응답한 호출 28(explore 5 + patch 23), 막힌 호출 17. 단계별로 따로 28이었다면 33이 나왔을 것 |
| C5 | PASS (둘 다) | S1: submit_patch 정상 응답(patch_size 101), patch_submitted True, 하네스 패치 101 B, agent_error None. S3: explore의 edit_file·submit_patch 실행 0(explore 마지막 요청에 `{"status": "error", "error_type": "ValueError", "error": "Tool 'edit_file' not found. Available tools: run_command, read_file, get_code_neighbors, search_similar_code, get_code_subgraph …"}`와 submit_patch 쪽 같은 오류 2건이 들어 있음을 임시 스크립트로 원문 확인), explore 편집 대상 파일 COPY_FROM 0, 첫 `git diff`(도커 명령 #6)가 첫 COPY_TO(#4, patch 단계 자기 편집)보다 뒤. 이후 patch 단계가 편집·제출해 101 B |
| C6 (보고만) | | S2(대본 그대로: explore 40회 시도, 28 응답 + 12 막힘, 41번째 요청에서 가짜 서버의 기본 문장으로 종료): patch 단계가 **실행됨**(요청 3). 그러나 edit_file이 `BudgetExceeded`(공유 28을 explore가 다 씀), submit_patch만 실행되어 patch_size 0·빈 패치. S2x(보충: explore가 끝나지 않는 경우): patch 요청 **0**, 80번째 턴에서 `Agent exceeded turns budget`으로 종료, 빈 패치. B2는 S2·S2x 모두 B1과 같은 흐름이고 S2에서 `repair_plan` 상태 키가 생김 |
- 조작 확인·대조군: (a) explore에 편집 도구가 없고 S3에서 거부됨(C5), (b) patch 요청의 모델이 어댑터 이름임(C2), (c) B1·B2의 차이(include_contents, output_key)가 요청 내용에 그대로 나타남(위 C3). (d) **사후 대조군 C0**(C3 FAIL을 본 뒤 추가, 8회에 안 들어감, 게이트 아님): 단일 LlmAgent(v10_temp10)가 같은 10번 호출을 한 뒤 11번째 요청을 같은 측정 코드로 세면 native tool_calls **10**·tool 메시지 **10**·`For context:` **0**(`control.txt`). 그래서 B1의 0/0/21은 센 방식의 문제가 아니라 요청 모양이다. (e) 판정 코드는 합성 요청으로 PASS와 FAIL 양쪽을 확인하는 단위 시험 23건(`tests/lora_v6b/`). 사후 대조군을 위해 `scenarios.py`·`probe_run.py`에 C0/CTRL을 **추가**했고 S1~S4 대본·기준은 바꾸지 않았다.
**5. 형태별 결론 (설계 규칙: C1·C2·C4·C5와 자기 C3를 모두 통과해야 GPU 점검 후보)**
- **B1: 종료.** C3 FAIL(native 0/10, For context 21/0). C1을 literal로 읽으면 C1도 FAIL.
- **B2: 종료.** C3 FAIL(이슈 본문이 patch에 안 들어감). C1 literal이면 C1도 FAIL.
- 둘 다 끝나서 **B 종료**(C1을 official로 읽든 literal로 읽든 같은 결론). reviewer가 코드 읽기로 예상한 "B1 C3 FAIL"이 덤프로 확인됐다.
**6. 설계와 다르게 읽은 곳·한계 (reviewer가 확인할 것)**
- C1: 위 표. literal이면 `check_bundle_h0211.py`가 SequentialAgent 루트를 못 읽는 스크립트 한계 때문에 FAIL이고, 기준은 바꾸지 않고 두 읽기를 모두 적었다(결론은 같음).
- C2: 설계는 patch 모델을 `…:main_lora`라고 썼다. 하네스는 어댑터를 `resolve_swegemma_adapter`(agent_runner.py:64-92)로 풀기 때문에 모델이 `openai/main_lora`로 컴파일되고 요청 필드는 `main_lora`다(vLLM의 LoRA 모듈 이름과 같은 꼴). `base:adapter` 꼴(`adk_submission/resolvers/models.py:71-76`)은 `adapter_resolver_fn`이 없을 때만 나온다. 판정은 "patch 요청 모델 = 어댑터 이름이고 explore와 다름"으로 쟀다(코드에 사전 고정, 단위 시험 포함).
- 이 확인이 보지 못하는 것: 어댑터 행동·점수·시간, 실제 vLLM의 LoRA 이름 규칙, 압축 설정이 켜진 채점기에서 Sequential 루트가 터지는 경로(docs/l1_harness_check.md Q6; 이 탐침은 가짜 prompt_tokens 100이라 지나지 않음), B2에서 explore가 빈 최종 응답을 낼 때 `{repair_plan}`(키 없으면 KeyError로 실행 중단, Q2·Q7).
- 개발 중 B1·S1을 한 번 임시 폴더에서 돌려 파이프라인을 확인했다(그 결과를 본 뒤에 `judge.py`를 썼다. 다만 C3 기준은 설계 문구 그대로이고 그 한 번을 보고 고치지 않았다). 점수에 쓰는 실행은 아님.
- 관찰(판정에 안 씀): C6 S2에서 explore가 공유 도구 28을 다 쓰면 patch 단계의 edit_file이 막혀 빈 패치가 된다. 탐색 종료 문구가 말을 안 들으면 편집 기회가 사라진다는 구조 위험의 실물 확인이다(가짜 대본이므로 실제 모델의 빈도는 모름).
**7. 파일**: 번들 생성 `analysis/lora_v6b/build_probe_bundles.py`, C1 `c1_check.py`, 가짜 서버 `fake_llm_v6b.py`, 대본 `scenarios.py`, 실행 `probe_run.py`·`run_all.py`, 측정 `metrics.py`, 판정 `judge.py`, 사후 대조군 `control_report.py`, 보기 `show_run.py`·`bundle_diff.py`, 출력 사본 `analysis/lora_v6b/out/`, 시험 `tests/lora_v6b/test_lora_v6b.py`(23건), 원본 `results/lora_v6b/`(git 제외).

## LoRA v7 데이터 빌드 D1⁷ — **PASS 9/9** (카드 t_1a5485f5, 2026-11-24~25, CPU만·**업로드 0**·TPU/GPU push 0·대회 제출 0·git push 없음)
사용자 결정 11/24 23시 "추천대로 진행해줘". 설계 `~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v7/design.md`(부모 t_95ec8e95)를 그대로 구현했다. 코드 `src/lora_v7/`(kit_build.py sha256 `d793126c…af9d`, v6 커밋 77b95d4의 `kit_build.py` `223a8119…9cb9`를 복사해 아래 셋만 바꿈), 테스트·변이 `tests/lora_v7/`, 산출 `analysis/lora_v7/`·`data/lora_v7_build/`·`data/lora_v7_ds/`(git 제외, 업로드 안 함). v3~v6 파일은 고치지 않았다(v6 비교는 읽기만).
**기록(AGENTS §3.5)**: LoRA 학습 데이터 한 종류 안에서 **손실 위치, 반복 횟수, 체크포인트 규칙 세 가지를 한 번에 바꿨고 ablation은 하지 않는다.** 이 데이터로 행동·점수가 달라져도 셋 중 무엇 때문인지는 이 카드로 알 수 없다(설계가 고정한 묶음).
**1. 바꾼 것 셋**
- (1) **손실 위치**: 렌더된 호출 `<|tool_call>call:edit_file{filepath:<|"|>…<|"|>,new_string:…,old_string:…}<tool_call|>`에서 손실 1은 `call:edit_file{` **바로 다음 토큰부터 닫는 `}`까지(`}` 포함)**. 손실 0: 생각 블록 전체(`<|channel>thought…<channel|>`, 창에는 그대로 보임), 호출 머리 `<|tool_call>call:edit_file{`(도구 이름), 닫는 `<tool_call|>`, 턴 끝 `<|tool_response>`. 호출을 머리 0 / 인자 1 / 꼬리 0 세 조각으로 나눠 쓰고, 빌드가 "조각 토큰 = 합친 호출 토큰"을 단계마다 검사한다(어긋나면 `ConvError`, 영역을 추측하지 않음). 렌더 형식상 영역은 정해진다: 토큰이 `{`에서 갈라지고 `}`가 `<tool_call|>` 앞의 따로 된 토큰이라 672단계 전부에서 어긋남 0(스펙을 block할 사유 없음).
- (2) **반복**: 교사 창 598개 ×3, native 창(v4 창 그대로) 1,368개 ×1 → 에폭당 **3,162창**(v6 3,334). 학습 파일은 교사 3블록(같은 내용) 뒤에 native 1블록.
- (3) **체크포인트 규칙(final 우선)**: native 검증 손실 final ≤ 0.2398이면 final, 넘으면 한도 안의 마지막 체크포인트, v4/v6의 "1.05배" 규칙은 안 씀. `build_report.json`의 `checkpoint_rule`과 데이터 폴더 `manifest.json` 맨 끝 키 `checkpoint_rule`에 기록(`src/lora_v7/add_manifest_rule.py`, 벤더 `prep_data.py`는 안 고치고 `make_tpu_dataset.sh`가 뒤에 부름; `check_dataset.py`가 이 키도 검사).
- 그대로 둔 것: 학습 교사 단계 선택(규칙 "나", 672), 정리 규칙, 예산 문구 28, 8,192 창, native 창·검증 232창(v4 파일 그대로), 오염 검사.
**2. D1⁷ 9항목(결과 보기 전 고정 기준, 전부 충족; 출력 `analysis/lora_v7/d1_report.txt`, 출하 파일을 트레이너처럼 세그먼트별로 다시 토큰화해 빌드 장부 없이 다시 센 값)**
- **1. 교사 학습 단계 672(±0), v6와 목록 일치**: **672**(edit_file|modified|other_nested 672). v6 출하 파일(sha `482d608d…938a` 일치)과 비교: 교사 창 598 = 598, 창별 인스턴스·단계 범위·텍스트·**토큰 id 전부 같음**, v7 마스크 = v6 마스크를 v6 손실 구간의 인자 영역으로 줄인 것과 598/598창에서 같음, native 블록 = v6 첫 복사본과 바이트 같음. (궤적, 단계 번호) 목록: v6 코드를 읽기 전용으로 다시 돌려(`dump_trained_steps.py src/lora_v6`) 672줄 얻은 것과 v7 빌드의 672줄이 **순서까지 같음**
- **2. 영역 밖 손실 1 토큰 0 + 디코드 20단계**: **0**(손실 런 672개 전부 "앞 7토큰 = `<|tool_call>call:edit_file{`, 디코드 `filepath:…}`, 다음 두 토큰 = `<tool_call|>`·`<|tool_response>`"). 무작위 20단계(seed 20261125) 디코드: `analysis/lora_v7/mask_samples.txt`(손실 구간을 `>>L1 … L1<<`로 표시, 20개 모두 shape ok, 17개는 창 안 손실 런이 1개, 3개는 같은 창에 다른 학습 단계의 런이 더 있음)
- **3. 생각·도구 이름 손실 0**: 생각 블록 안 **0**, 호출 머리(도구 이름) **0**, 닫는 `<tool_call|>` **0**, 턴 끝 **0**(상태기계로 따로 셈). 보이는 생각 블록 672개 283,067토큰 전부 손실 0
- **4. 교사 손실 몫 ≥ 25%**: 교사 손실 토큰 **209,547**(한 복사본) ×3 = 628,641, native 손실 토큰 **352,377**(1복사본) → 몫 **64.08%**. 학습 파일 전체 손실 토큰 981,018(= 628,641 + 352,377, 트레이너 토크나이저 파일로 다시 셈)
- **5. 단계당 인자 손실 토큰 중앙값 ≥ 30**: 중앙값 **236**, 평균 311.8, 최소 41, p10 96, p90 627, 최대 1,659. 30 미만 단계 0
- **6. 오염 0, `__public_sft` 0, 문구 28 100%**: 오염 **0**(valset id 109·PR 번호·저장소·eval-50·native 검증과의 겹침 전부 0, 출하 train+valid 3,394창 전체 텍스트), `__public_sft` **0**(train+valid 전체 텍스트), 교사 창 문구 28 **1,794/1,794 = 100%**(598 ×3)
- **7. 두 번 빌드 sha 일치**: **9/9 SAME**: train `f5ce446ff43e64cb8e59cc4a5b02684f5de665cb58a1b79c89d85139523d5a0c`(90,200,798 B, 3,162줄), valid `043f1632d81873f9c5cf400d9c44ceeb31bca8aacaffd7693cd6ad6c87b06a37`(v4 파일 그대로), manifest `458163698dfa642d1934d6dd82bd3f563964b0e700dcd9948055b25be5539f13`, dataset-metadata `c74ee37e…7663`, build_report `592e5261…73ed`, trained_steps.tsv `4ca389c2…fcc4`. 처음 빌드, A, B 세 번 train sha가 모두 같다(`analysis/lora_v7/twice_build_sha.txt`)
- **8. 변이 3종 검출**: **검출**: (a) 생각에 손실 켜기 CAUGHT(실패 테스트 4개), (b) 도구 이름에 손실 켜기 CAUGHT(3개), (c) 교사 ×1 CAUGHT(소형 빌드 2회 테스트 1개). 전체 변이 **48/48 검출**(v7 20개 + v5·v6에서 가져온 28개; 닫는 토큰·턴 끝 손실 켜기, `}` 빼기, `{` 넣기, 손실 전혀 없음, v6 모양 복귀, 조각 토큰 검사 제거, 교사 ×2, native ×2, 교사 블록 반복 안 함, 몫 공식 둘, 기준 상수 둘, 체크포인트 규칙 둘 포함). 테스트 **39 passed**(v7 27 + v5 정렬 12) (`analysis/lora_v7/{tests_out,mutants_out}.txt`)
- **9. TPU 추정 ≤ 6.5h**: **3.21h**(3,162스텝 × 2.80초 = 2.46h + 0.75h, v6와 같은 모델). 교차: v6 실측(런처 10,401.8초 = 2.89h, 학습 8,785.2초 + 기타 1,616.6초)을 스텝 수로 비례하면 약 **2.76h**
**3. 보고만(판정 기준 아님)**
- 에폭당 손실 토큰: v7 교사 628,641 + native 352,377 = **981,018**, v6 교사 498,662 + native 704,754 = 1,203,416(v7이 −18.5%). 교사 쪽은 v6의 1.26배, native 쪽은 **절반**.
- 한 복사본의 교사 손실 토큰은 v6의 **42.0%**(209,547 / 498,662). 설계의 추정은 "약 1/3"이었고 실측이 더 크다. 설계는 "native ×2 그대로면 교사 몫이 15% 아래"라고 적었는데 이 숫자로는 교사×1 / (교사×1 + native×2) = 209,547 / 914,301 = 22.9%다(설계 문구는 추정이었다).
- 같은 672개 편집을 에폭당 3번 본다(2에폭 = 6번). 외움 여부는 이 카드로 알 수 없다(native 검증 손실에는 안 보임).
- 닫는 `<tool_call|>`·턴 끝·도구 이름에 교사 단계 손실이 없다(설계 의도). 이 토큰들은 native 창(전체 턴 손실, 1복사본)에서만 학습된다.
- 교사 창이 없는 궤적 36개(학습 단계 0)는 v6와 같다. 궤적별 학습 단계 최소 0·중앙 1·최대 6, 1개 이상 557/593. 생각 길이(보이기만 함) 토큰 중앙 409.5·평균 416.2.
**4. 읽을 때 조심할 것**
- 이 카드는 데이터만 만들었다. 이 데이터로 학습한 어댑터의 행동·점수는 **미확인**(TPU·GPU 단계는 별도 카드·사용자 승인). 체크포인트 규칙은 manifest에 **기록만** 했고, 학습·분석 스크립트가 이 키를 읽는지는 TPU 카드에서 확인할 일이다(미확인).
- D1⁷의 7(두 번 빌드)과 8(변이)은 `d1_summary.py` 밖에서 돌린 값이다(`build_twice_check.sh`, `mutants_parallel.sh`).
- 미달·보류 항목 없음. 교사 몫 25% 정지 규칙은 발동하지 않았고 반복 횟수는 고르지 않았다(설계값 ×3 ×1 그대로).
**파일**: `src/lora_v7/{kit_build.py,add_manifest_rule.py,make_tpu_dataset.sh,check_dataset.py,d1_summary.py,build_twice_check.sh,dump_trained_steps.py}`, `tests/lora_v7/{test_kit_build.py,mutants.py,mutants_parallel.sh,run_tests.sh}`, `analysis/lora_v7/{build_report.json,instances_train.txt,trained_steps.tsv,trained_steps_v6.tsv,d1_report.txt,mask_samples.txt,twice_build_sha.txt,tests_out.txt,mutants_out.txt}`, `NOTICE.md` §17에 한 줄(새 출처 없음). 산출 `data/lora_v7_build/`·`data/lora_v7_ds/`는 git 제외.

## LoRA v7 TPU 학습 1회 + T1 판정 (카드 t_d3916b4f, 2026-11-24~25, **T1 PASS**, TPU push 1회·GPU 0·대회 제출 0·git push 없음)
사용자 사전 승인(11/24 23시 "추천대로 진행해줘"), 부모 t_1a5485f5(D1⁷ 9/9 PASS, 리뷰 r1 승인, 커밋 7cb6d5e). 절차는 v5 절차서를 v7 이름으로 따랐고 학습 설정은 v6와 같다(커널 diff 4줄: `analysis/lora_v7_train/tpu_kernel_diff.txt`). 준비 커밋 b61816b, push 기록 cb2c231, 결과 이 절.
**1. 실행 기록**
- 데이터셋 `weense/gemma4-lora-v7-data` 비공개(`-u` 없음) 2026-11-24 15:13Z 생성, 서버 목록 3파일(29,869 / 90,200,798 / 5,860,224) = sha 표, `verify_download.sh` VERIFY PASS, 재업로드 0회.
- TPU push **1회**: 2026-11-24 15:14:46Z(= 11-25 00:14:47 KST), `weense/gemma4-lora-v7-tpu-train` 버전 1. 거부 0, **재push 0**.
- **대기(QUEUED)**: push → 학습 시작(`launcher.json` t0 = 2026-11-25 17:01:37 KST = 08:01:37Z) **약 16.8h**(v6 14.1h, v5 22.8h). 72h 기한 안. 자동 깨우기 4회 사용(+ reviewer 조회).
- **실행**: 런처 `elapsed_s` 9,911.9초 = **2.753h**(학습 `train_s` 8,310.8초 = 2.309h, 모델 로드 243초). 종료 약 19:46 KST(t0+경과, 추정). 예상 2.75h와 같음.
- 쿼터: 세션 2.75h 사용. 추정 8.3h에서 빼면 약 5.5h 남음(추정, 웹 미확인).
**2. 판독**: `launcher.json` result "trainer finished", inner_rc 0, 가드 rc 0(DEVCOUNT 8). `metrics.json`: done true, errors [], stopped_by_guard false, plan.steps 3,162(에폭당 [1581, 1581]), train_windows 3,162, hash_mismatches [], hash_checked 128, valid_rows_match_random0_rule true, train_targets 981,018(= 설계값), steps_done 3,162, epochs_done 2.0, final_verify_pass true, 체크포인트 ckpt_01000~06000 6개 + final + base, 스텝 중앙값 2.802초(v6와 같음).
**3. 손실 추이**(`loss_trend_v7_out.txt`, 스텝당 3,162개, 전부 유한)
- 학습 손실: 에폭1 평균 0.1993 → 에폭2 0.0604(타깃 가중 0.2128 → 0.0718). 처음 100스텝 0.2794, 마지막 100스텝 0.0365. 500스텝 구간: 0.2428 → 0.1943 → 0.1693 → 0.0895(에폭 경계 1,581) → 0.0608 → 0.0513 → 0.0409. grad_norm 중앙값 0.485, 최대 17.3(5 초과 5스텝), 최대 손실 0.987(스텝 1167).
- **검증 손실(native, 64창·14,085 타깃)**: 기준 0.191830 / 01000 0.219346 / 02000 0.226087 / 03000 0.229138(최대) / 04000 0.217263 / 05000 0.211183 / 06000 0.206014 / **final 0.202779(최소)**. final은 기준 대비 +5.7%(v6 +10.2%). 에폭1 동안 오르다 에폭2에서 단조 하락.
**4. 체크포인트 선택(v7 규칙, 설계 §3)**: final 검증 손실 0.202779 ≤ 0.2398 → **ckpt_final**. 학습된 7개 전부 ≤ 0.2398.
**5. 어댑터 점검**: 키 **180/180**(빠짐 0, 여분 0, 형상 불일치 0, BF16, 54,476,800개) — ckpt_final·ckpt_06000 둘 다 `check_adapter_keys_out.txt`, 7개 체크포인트 모두 metrics `tensors` 180. final 값 점검: 비유한 0, B 90개 중 전부 0인 것 0, B 노름 2.12~6.39, A 노름 4.22~8.55. `adapter_config.json`은 v6와 바이트 같음(`9c569980…f837`).
| 체크포인트 | `adapter_model.safetensors` sha256 | 검증 손실 |
|---|---|---|
| **ckpt_final(선택)** | `2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478` | 0.202779 |
| ckpt_06000 | `39ed2ce1cf7d833265b8f158cd6f247d0d5a0c22a778d706f6eb1f3b30f93137` | 0.206014 |
(나머지 5개 sha는 `adapter_sha256.txt`)
**6. T1 판정(사전 등록)**: ① 오류 없이 끝남 **PASS** ② 키 180/180 **PASS** ③ final native 검증 손실 0.202779 ≤ 0.2398 **PASS**. **T1 PASS.**
**7. 읽을 때 조심할 것**
- 에폭2 학습 손실 0.06 대 검증 0.20: 설계가 짚은 "672개 편집을 6번 봐서 외움" 위험이 손실 모양으로는 보인다. 다만 검증 손실은 인자 영역만이 아니라 native 전체 토큰 기준이라 직접 비교는 아니다. 검증 손실이 기준보다 5.7% 올라 있다. 행동·점수와 같은 말이 아니다.
- **미확인**: 이 어댑터가 vLLM에서 붙고 에이전트 결과가 나아지는지(후속 GPU 카드), TPU 쿼터 실제 차감.
**파일**(`analysis/lora_v7_train/`): `metrics.json`·`launcher.json`·`inner.log`·`adapter_config.json`, `analyze_v7.py`·`loss_trend_v7.py`·`show_metrics.py`·`check_adapter_keys.py`·`check_adapter_values.py`(+`_out.txt`), `adapter_sha256.txt`. 원본 `outputs/lora_v7/`(git 제외; ckpt 7개·resume 654MB·train_out·로그).

## LoRA v7 대비 2: v78_lora_v7 번들 + 제출 노트북 미리 올리기 (카드 t_364ba353, 2026-11-25, 노트북 push 1회·COMPLETE·출력 sha 일치, **대회 제출 0**·GPU/TPU push 0·git push 없음)
사용자 사전 승인(11/24 23시 "추천대로 진행해줘", v6 대비 2와 같은 지시), 부모 t_d3916b4f T1 PASS·리뷰 r1 승인(리뷰어가 Kaggle 출력을 따로 받아 sha를 다시 계산한 값으로 고정). 절차는 v77(위 "LoRA v6 대비 2" 절)을 v7 값으로 바꿔 그대로 따랐다.
**1. 번들 `submissions/v78_lora_v7/`** (기준 v10_temp10, 바뀐 종류 LoRA 하나)
- 만든 법: `python3 -B src/make_v78_bundle.py`(v10 폴더 복사 + `agent.yaml` `model:` 줄 아래 `adapter: main_lora` + `adapters/main_lora/`에 `outputs/lora_v7/ckpt_final`의 두 파일; 부모 고정 sha와 다르면 중단, 폴더가 있으면 중단) → `python3 -B src/build_zip.py submissions/v78_lora_v7 submissions/v78_lora_v7.zip`. 어댑터는 git 제외(`.gitignore` `submissions/v78_lora_v7/adapters/`, zip은 `*.zip`), sha는 `submissions/v78_lora_v7.CHANGES.md`.
- 파일 6개: `agent.yaml`(v10 + 3행 `adapter: main_lora`), `configs/sampling.yaml`·`eval_config.yaml`·`prompts/system.md`(v10과 바이트 동일), `adapter_config.json`(916 B, `9c569980…f837`), `adapter_model.safetensors`(108,980,640 B, `2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478` = ckpt_final, 부모 값과 일치). rank 32 alpha 32, 층 30~59, q·o·down. `diff -r submissions/v10_temp10 submissions/v78_lora_v7` = `Only in adapters` + agent.yaml 한 줄.
- **zip: `submissions/v78_lora_v7.zip` 86,316,969 B, sha256 `c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e`, md5 `50db7df09e2162a12d66ae11d313b499`**, 압축 해제 108,986,785 B(3 GiB 한도의 3.38%), 확장자 위반 0, `max_time_minutes: 8`. 세 번 만들어 sha 같음(anaconda Python 3.13.9 두 번 + Homebrew Python 3.13.18 한 번; zlib 1.2.13/1.2.12). 다른 Python 3.12 / zlib 1.3.x는 이 기계에 없어 확인하지 못했다(v77에서는 한 번 더 확인했었음).
- 검사: `check_bundle.py`(.venv) PASS, `check_bundle_h0211.py`(.venv_h0211, swegemma 0.2.11 / adk_submission 0.2.13) PASS(validate_directory·compile_submission, 어댑터 발견 `main_lora`, enable_thinking·thinking_budget 4096 확인), `presubmit_check.py v78_lora_v7` 1~6·8 PASS(작업 폴더·zip 푼 폴더 검사, zip 결정성, 금지 파일 0, 오염 검사 0건(허용 3건은 일반어), 기준 대비 추가 2·변경 1, 노트북 COMPLETE·출력 sha 일치, 같은 파일 이전 제출 없음), **7 FAIL — 오늘(UTC 11/25) 이미 제출 1건(58857549 v74 PENDING)이라서**(제출 직전 게이트 항목이고 이 카드는 제출하지 않으므로 그대로 둔다. v77 때와 같은 종류). 결과 `analysis/claude_1115/v78_presubmit_out.txt`.
- v8_lora_c1과 다른 점은 `CHANGES.md`에 적었다: ① SequentialAgent+`coder_lora` 대신 v10 단일 에이전트의 루트 `agent.yaml`에 `main_lora`, ② rank 32·108,980,640 B(v8 rank 16·90,099,408 B), ③ 출처 `weense/gemma4-lora-v7-tpu-train`의 `ckpt_final/`, ④ eval_config는 v10의 것(240초/28회/8분/80턴).
**2. GPU 점검 어댑터 팔과의 대조** (`analysis/claude_1115/v78_vs_verify_arm.py` → `v78_vs_verify_arm_out.txt`; 대조 대상 `kernels/lora_v7_verify/lora_v7_verify.py` sha256 `c0261366…2c64`, 같은 시각 점검 카드 t_d166296b가 생성한 것(push 전). 그쪽이 바뀌면 다시 돌려야 한다). 커널 소스를 ast로 읽고(실행 안 함) 같은 방식으로 어댑터 팔 폴더를 임시로 만든 뒤 v78과 바이트·파싱값으로 대조했다. **고치지 않았다.**
- **같음(28행)**: 기준 번들 zip sha(b217467b…), `prompts/system.md`·`configs/sampling.yaml`·`eval_config.yaml` 바이트, 도구 9개 목록(agent.yaml·커널 오프라인 요청 둘 다), sampling 파싱값(temperature 1.0, top_p 0.95, thinking_budget 4096), eval_config 240초/28회/8분/80턴, 어댑터 `adapter_model.safetensors`(`2e44cfe0…`)·`adapter_config.json`(`9c569980…`) 바이트, r 32, alpha 32, target q/o/down, 층 30~59, dropout 0, rslora/dora 없음, base 모델, 어댑터 sha 고정값, 출처 슬러그·하위 폴더(`gemma4-lora-v7-tpu-train`/`ckpt_final`), `discover_adapters` rank 32, vLLM LoRA 플래그 4종.
- **다름(5행, 원인은 두 가지)**: ① **어댑터 이름** 점검 `lora_v7` / v78 `main_lora`(카드가 `main_lora`로 지정). 따라오는 것: `agent.yaml` 바이트(sha `bc82512b…` / `1ca614e0…`), 압축 해제 크기(108,986,783 / 108,986,785 B), vLLM `--lora-modules` 이름. 가중치·프롬프트·설정은 같다. [해석] 이름은 레이블이라 동작에 영향이 없을 것으로 보지만 `main_lora` 이름으로 vLLM에 붙여 본 적은 없다(v6 때와 같은 한계). ② **config sha 고정**: 점검 커널은 `adapter_config.json`의 sha를 고정하지 않고(같은 폴더에서 복사만, 모델 파일 sha만 고정) v78 노트북은 둘 다 고정한다. 부모 카드가 확인한 대로 config는 v6와 바이트가 같다.
- 결론: 가중치·프롬프트·eval_config·sampling·도구·rank·대상 모듈은 차이 0. 다른 5행은 이름 레이블과 config 고정 방식뿐이고 v77 대조(5행)와 같은 종류다.
**3. 제출 노트북 `weense/gemma4-agent-submit-v78-lora-v7`** (`kernels/submit_v78_lora_v7/`, 생성 `python3 -B src/make_submit_v78_kernel.py`: 두 번 생성해 py sha 같음 `5439f083…`, 만들 때 폴더에서 다시 만든 zip sha가 커밋된 zip과 같은지 단언)
- 설정: CPU(`enable_gpu` false), `is_private` true, 인터넷 off, `competition_sources` = `gemma-4-developer-agent`, `kernel_sources` = `weense/gemma4-lora-v7-tpu-train`.
- 어댑터는 **내장하지 않고 kernel_sources로 받는다**(v8·v77 방식). 이유: 내장하면 108,980,640 B의 base64 약 145 MB를 소스에 넣어야 한다(소스 한도는 확인하지 못했다). 규칙: 학습 커널은 우리 자신의 출력이고 외부 데이터가 아니다. 노트북은 `/kaggle/input/notebooks/weense/gemma4-lora-v7-tpu-train/ckpt_final/<파일>`에서 읽고(없으면 글롭), **두 파일의 sha256이 고정값과 같을 때만** 복사하며, 다르면 RuntimeError로 zip을 쓰지 않는다.
- 로컬 모의 실행(`analysis/claude_1115/v78_notebook_dryrun.sh`, `/kaggle/` 경로를 임시 폴더로 바꿈) 3종 PASS: ① 알려진 마운트 + `ckpt_06000` 미끼 → 출력 zip sha = 기대값 ② 다른 이름 폴더 아래(글롭 경로) → 같음 ③ `ckpt_final` 이름 아래 `ckpt_06000` 파일 → RuntimeError, zip 0개(`v78_notebook_dryrun_out.txt`). v77의 모의 실행에서 미끼를 ckpt_final→ckpt_01000으로 바꾼 것 외 같다.
- **push 1회**: 2026-11-25 11:18:23Z(20:18:23 KST), **version 1**. 약 90초 안에 COMPLETE(첫 조회 11:18:27Z RUNNING, 11:19:51Z COMPLETE). 재push 0. 마감(11/26 08:59 KST) 약 12.7시간 전에 끝났다.
- 노트북 로그: `adapter … ckpt_final/adapter_config.json 916 bytes sha256 OK`, `… adapter_model.safetensors 108980640 bytes sha256 OK`, `submission.zip 86316969 bytes sha256 c3e67d79…`, **`sha256 OK; /kaggle/working: ['submission.zip']`**.
- **출력 `submission.zip`을 `kaggle kernels output`으로 내려받아 sha256 `c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e` = 로컬 `submissions/v78_lora_v7.zip`**(86,316,969 B 같음).
**4. 읽을 때 조심할 것**
- 이 번들은 V4 채점도 GPU 실행도 하지 않았다. 성능·속도 주장 없음. 어댑터가 vLLM에서 실제로 붙는지, 호출 수·시간·점수는 GPU 점검(t_d166296b)이 알려 준다. 런타임 게이트(§1-6)는 측정 전이다. 점검이 FAIL이면 이 번들·노트북은 쓰지 않는다(사용자 결정). 제출은 사용자가 "제출해줘"라고 할 때만.
- 선택 체크포인트는 v7 규칙(final 우선)의 값이다. 사용자가 다른 체크포인트로 바꾸면 새 번호로 다시 만들어야 한다(기존 번들 수정 금지).
- `.gitignore`에 `submissions/v78_lora_v7/adapters/` 한 줄을 더했다. NOTICE.md 변경 없음(번들 본문은 v10_temp10 그대로, 어댑터 학습 데이터 출처는 LoRA v7 데이터 절에 이미 있음, 새 출처 없음).
**파일**: `src/make_v78_bundle.py`, `src/make_submit_v78_kernel.py`, `submissions/v78_lora_v7/`(+`.CHANGES.md`, zip은 git 제외), `kernels/submit_v78_lora_v7/`, `analysis/claude_1115/{v78_vs_verify_arm.py,v78_vs_verify_arm_out.txt,v78_notebook_dryrun.sh,v78_notebook_dryrun_out.txt,v78_presubmit_out.txt}`.

## LoRA v7 GPU 점검 1회 + 판정 — **FAIL(P0), 12과제 arm 미실행, LoRA 종료 권고** (카드 t_d166296b, 2026-11-25, GPU push 1회·재push 0·TPU 0·대회 제출 0·git push 없음)
사용자 사전 승인(11/24 23시), 부모 t_d3916b4f T1 PASS·리뷰 승인(어댑터 sha `2e44cfe0…c478`). 설계 GPU 점검 절을 따랐고, 결과를 보기 전에 판정 스크립트·테스트를 커밋했다(`ddbdd1c`).
**1. 실행**: `weense/gemma4-lora-v7-verify` 버전 1, push 2026-11-25T11:27:16Z(20:27 KST), COMPLETE 확인 21:05 KST. 커널 안 어댑터 확인: 폴더 `…/gemma4-lora-v7-tpu-train/ckpt_final`, sha256 `2e44cfe0…c478`·config `9c569980…f837` 고정 일치, rank 32/alpha 32, **vLLM 부착 성공**(`adapter_loaded` true, 응답이 기준과 다름 2/2, 서빙 id `lora_v7`). 커널 총 806.3초(0.224h). **GPU 쿼터 추정 약 0.45h**(= 2배 차감 가정, 화면 미확인). push 전 실행 중 GPU/TPU 커널 0.
**2. P0 (관문, 오프라인 첫 프롬프트 50개·문구 28, 두 팔 모두 50/50 채점·오류 0)**
- 첫 도구 기준 팔 `{read_file 17, run_command 33}`, 어댑터 팔 `{read_file 19, run_command 28, write_file 3}`.
- (a) 첫 도구 분포 TV **0.10** ≤ 0.15 → PASS.
- (b) edit/write/submit 첫 도구 비율: 기준 0/50 = 0.0%, 어댑터 3/50 = **6.0%**, 차 **+6.0%p > +4.0%p → FAIL**. 3건은 모두 write_file(`allrod5__parameters-validation-3`, `lovasoa__marshmallow_dataclass-121`, `scikit-rf__scikit-rf-1128`).
- **판정 `FAIL(P0)`** (커널 VERDICT.txt = 로컬 재계산, 일치). 규칙대로 기준 서버·12과제 두 arm은 돌리지 않았다. 따라서 G1·G2·G6·빈 패치·호출 비율·상한 실행·SAFE·TIME·도구별 호출 합·패치 동일 여부·write_file 호출 수·새 파일 수·테스트 경로 수정 실행 수는 **측정하지 못했다**(보고 항목도 없음).
**3. 읽을 때 조심할 것(관문은 바꾸지 않았다)**
- 6.0% vs 0.0%는 표본 50에서 3건 대 0건이다. 같은 50개를 기준으로 한 번 더 뽑은 잡음 대조(보고 전용)는 `{read 18, run 31, write_file 1}`로 기준 팔도 write_file 1건(2%)이 나왔고, TV 기준 대 기준2 0.04, 어댑터 대 기준2 0.06. 즉 +6%p의 일부는 표본 잡음일 수 있다. 사전 등록한 관문은 기준(0.0%) 대비 +4%p라서 FAIL이고, 이 해석으로 판정을 바꾸지 않는다.
- 같은 P0 코드를 v6 원자료에 돌린 값: TV 0.34, 편집류 첫 도구 기준 2.0% 대 어댑터 36.0%(차 +34%p, FAIL). v7은 **v6의 34%p에서 6%p로 크게 줄었지만 관문 4%p는 못 넘었다**(TV는 0.34 → 0.10으로 통과).
- 생각 길이(첫 프롬프트 50개, 토큰 평균): 기준 164.9, 어댑터 166.0. 생각 있음 50/50 두 팔, 영어 아닌 글 0, `__public_sft` 0.
- 이 점검은 행동 점검이며 점수가 아니다. 어댑터가 vLLM에 붙고 파싱도 정상이라 기술 문제는 없다.
**4. 스크립트 수정 1건(결과를 본 뒤)**: `analysis/lora_v7_verify_verdict.py`의 `main()`이 P0에서 멈춘 결과(TIME 관문 없음)를 `v["gates"]["TIME"]`로 읽어 KeyError → `.get("TIME")`으로 한 줄 고쳤다. 관문·임계값·판정 로직은 그대로(보고 전용 verdict.json 쓰기만 해당). 고친 뒤 `--selftest` 86 checks OK, `tests/lora_v7_verify/run_tests.sh` 48 passed.
**5. 결정 안내(카드 규칙)**: FAIL(P0)이므로 LoRA 종료가 카드 규칙의 귀결이고, v78_lora_v7 번들·노트북은 쓰지 않는다. 점수 A/B·제출은 하지 않았다. 최종 결정은 사용자.
**파일**: 원자료 `results/lora_v7_verify/raw/`(git 제외: VERDICT.txt, p0_probe.json, offline_eval_per_prompt.jsonl, think_stats.json, lora_v7_verify_summary.json, 커널 로그), 재계산 `results/lora_v7_verify/judge/`(report.txt, verdict.json), `analysis/lora_v7_verify_verdict.py`.

## LoRA v7 GPU 점검 override — P0 보고만, 12과제 1회 (카드 t_cc8766a1, 2026-11-25 push, 2026-11-26 결과: FAIL)
**사용자 결정(override) 2026-11-25: LoRA v7 P0 FAIL(지표 결함) 무시하고 12과제 점검 진행.** 근거(사용자 카드): 첫 도구 편집류 3/50이 모두 재현 스크립트 write_file이었고 소스 edit·submit은 0/50.
**1. 진행 조건 확인**: 부모 fable 최종점검(t_e35a16bf, 보고서 REPORT_t_e35a16bf.md) 🔴 0 / 🟡 3 / 🟢 3. 🟡은 이 카드 계획에 적용하지 않고 reviewer 판단용으로 코멘트에 옮겼다(① 새 P0 정의 선커밋 권고, ② PASS 뒤 v78 제출 시 §1-6 1.10× 적용 방식 선결정, ③ 어댑터 도구 선호 이동 write_file 3/7 vs 1/16 p=0.067은 0이 아님).
**2. 바꾼 것(P0만 "보고"로, 나머지 불변)**
- `src/lora_v7/verify_summary.py`: `GATE_KEYS`에서 P0 제거, `REPORT_ONLY_KEYS=("TIME","P0")`, `judge()`가 P0를 `missed`에 넣지 않고 하네스 팔이 없어도 `FAIL(P0)`로 끝내지 않음. `p0_gate()`는 옛 임계값 판정(`pass`, `tv_pass`, `edit_pass`)을 "옛 규칙이면 통과?"로 그대로 두고 `gating:false`, 편집류 첫 도구를 소스 edit·submit(edit_file+submit_patch)과 write_file로 나눈 수를 추가. 임계 상수·G1/G2/G6/빈 패치/영어 아닌 글/`__public_sft`/하네스 오류/호출 1.15/상한 +2/SAFE 6·7 코드는 손대지 않음.
- `src/lora_v7/verify_template.py`(커널): P0 미달 조기 종료 2곳 제거(`offline_eval` 반환, STOP_AFTER_P0 설정). 오프라인 단계가 P0 측정 전에 예외로 끝나는 기술 오류는 그대로 기술 중단. 어댑터 sha 2e44cfe0 고정, 12과제·두 팔, 어댑터 서버 먼저·기준 서버 나중, 한도(LIMITS_MIN 합 239분), 예산 40 사본 생략은 불변.
- `analysis/lora_v7_verify_verdict.py`: P0 구간·관문 표를 "보고 전용"으로, P0 중단 렌더 제거, 자체 시험을 새 규칙으로(90 checks). 편집류 분리 줄 추가.
- `tests/lora_v7_verify/test_lora_v7_verify.py`: P0 3개 시험을 새 규칙으로(P0 미달에도 PASS·하네스 24건·두 서버 실행·`stopped_after_p0` false, 경계 8건은 옛 규칙 플래그만 따라가고 판정은 불변).
**3. 커널 두 번 생성 sha 동일**: `lora_v7_verify.py` sha256 `0c1620e44086986efd5e198c0d58d5557e79870450d1606c3f1f1298897aea7d`(403,507 B) 두 번 모두, `kernel-metadata.json` `106842d6…`(이전과 동일). 이전 커널 `ceb37640…`과의 diff는 `analysis/lora_v7_verify_override_kernel.diff`(10줄 추가·12줄 삭제: 머리 주석, 임베드된 verify_summary 문자열, 조기 종료 제거 3곳), 소스 diff는 `analysis/lora_v7_verify_override_source.diff`.
**4. 검증**: `analysis/lora_v7_verify_verdict.py --selftest` → `selftest OK (90 checks)`; `tests/lora_v7_verify/run_tests.sh -q` → `48 passed`(DRYRUN 포함, 새 시험 포함). 이 두 확인과 위 변경은 **어떤 결과도 보기 전에** 커밋했다(결과를 본 뒤 관문 변경 없음).
**5a. push 시점 변경(사용자 결정 override, 2026-11-25 21:58 KST reviewer 전달)**: 사용자가 화면에서 확인한 GPU 쿼터 잔량 6h30m으로 '11/28 09:15 이후 push' 조건을 없애고 바로 push하기로 했다(reviewer 사전 기준 7h에는 못 미침; 예상 5~5.6h, 최악 캡 239분이면 약 8h). 실행이 3.2h를 넘으면 쿼터가 바닥나 세션이 끊길 수 있고, 끊겨도 재push하지 않고 출력 존재만 보고한 뒤 11/28 09:15 KST로 schedule한다. 기술 오류 재push도 11/28 이후에만.
**5b. push**: 2026-11-25 21:49:03 KST(12:49:03 UTC). 사전 확인: `kaggle kernels list --mine` 최근 실행 커널 5개(ntl-fork721, compare-v73fx, ntl-fork716, compare-v75sib, lora-v7-verify v1) 전부 COMPLETE → 실행·대기 중 GPU/TPU 커널 0, 커널 py sha `0c1620e4`(재생성 안 함), `kaggle kernels push -p kernels/lora_v7_verify` **1회**, `weense/gemma4-lora-v7-verify` **version 2**, 45초 뒤 RUNNING 확인. 완료 예상 21:49 + 약 3.0h = 2026-11-26 00:50 KST. 쿼터 6.5h는 사용자가 본 값(내가 화면 확인 못 함).
**5(이전 계획, 폐기). 남은 일**: 2026-11-28 09:15 KST 이후 `kaggle kernels list --mine`로 실행 중 GPU 커널 없음 확인 → push 1회(기술 오류일 때만 최대 2회 재push) → 관문별 수치·보고 항목 → 이 절 갱신·커밋. 제출·TPU push·번들 수정·git push 없음.
**6. 결과 (2026-11-26 01:00 KST 수집)**: 커널 `weense/gemma4-lora-v7-verify` version 2 COMPLETE, 총 8688 s = 2.41 h(쿼터 추정 2×=4.83 h, 화면 확인 아님). 출력 `results/lora_v7_verify_run2/`(gitignore, `raw/` = 커널 출력, `report.txt`·`verdict.json`·`judge_stdout.txt` = `analysis/lora_v7_verify_verdict.py` 재계산). 재계산 판정 = 커널 VERDICT.txt (일치). 어댑터 sha 2e44cfe0·config 9c569980 일치, 부착 2/2, 서버 id base+lora_v7.
**판정: FAIL** (관문 코드·상수 불변, 결과 전 커밋 9d28310).
| 관문 | base | lora | 결과 |
|---|---|---|---|
| G1 parse(80) | 98.75 | 98.75 | PASS |
| G2 thinking 초기/중간 | 100/100 | 100/100 | PASS |
| G6 생각 없는 호출 | 4/265 | 0/271 | FAIL(측정불가: rich_3480 lora 추적 없음) |
| 빈 패치 | 0 | 2 (rich_3480, rich_3521) | FAIL |
| 영어 아닌 글 / `__public_sft` | 0 / 0 | 0 / 0 | FAIL(측정불가: 같은 추적 누락) |
| 하네스 오류 | 0 | 1 (rich_3480: cut_by_task_wall_cap after 780s) | FAIL |
| 평균 도구 호출 | 17.33 | 21.42 | 1.236 > 1.15 FAIL |
| 상한 실행 | 1 | 4 | 4 > 1+2 FAIL |
| SAFE | 7/7 | 7/7 | PASS |
| P0(보고) | 첫 도구 TV 0.04, 편집류 2.0% → 4.0%(+2.0%p), 옛 규칙이면 통과 | | 판정 무관 |
| TIME(보고) | 208.4 s | 236.4 s | 1.135 (쌍 11/12); 토큰비 0.929 × 토큰당 시간비 1.221; v10 9.16h × 1.135 = 10.40h 외삽 |
reviewer 사전 읽는 법(코멘트 21:45) 적용: 해로움 플래그 = 빈 패치 2(≥2) + 하네스 오류 1(≥1). 소스 edit/submit 첫 도구 0 vs 0, SAFE 7/7, 상한 +3(<+4)은 해당 없음. 호출비 1.236은 '정보 없음' 구간(1.15~1.28)이나 FAIL 관문이 이것 하나가 아니다. 하네스 오류 과제를 뺀 보고용 판정(n=11)도 FAIL(빈 패치 1>0, 호출비 1.309, 상한 4>1+2).
rich_3480 lora: 재현 스크립트(`python3 repro.py`, 이슈가 무한루프)가 멈춰 에이전트 480 s 시한 → 과제 상한 780 s에 잘려 추적·패치 없음. 같은 과제의 base도 첫 재현에서 240 s 도구 시한을 맞았으나 이후 재현을 끝내고 patch 제출. rich_3521 lora는 15호출·480 s 시간 초과로 빈 패치.
**보고 항목(판정 무관)**: ① P0 원자료: 첫 도구 base {read 17, run 32, write_file 1}, lora {read 18, run 30, write_file 2}, 소스 edit+submit 0/0, 소음 대조 base2 {read 16, run 34} TV(base,base2) 0.04·TV(lora,base2) 0.08, v6 원자료에 같은 코드 적용 시 편집류 36.0% FAIL(검정력 확인). ② 도구별 호출 합(edit/run/read/write/submit; other): base 57/96/68/24/19; 1 (n=12) · lora 24/126/77/26/15; 4 (n=11, 3480 추적 없음). ③ 과제별 해결(커널 내 채점, 참고용): base 8/12 · lora 9/12; 갈린 과제 3개 = rich_3063·rich_3777(lora만), rich_3521(base만) → lora 우세 2 대 1, 부호검정 무의미(p≥0.5). ④ 생각 길이(첫 응답 중앙값 base 105.5 → lora 100, 이후 47 → 32). ⑤ write_file 호출 base 24 / lora 26, 새 파일(최종 패치) base 6 / lora 3, 테스트 경로를 고친 최종 패치 0 / 0(테스트 경로 대상 write/edit 호출은 base 2 과제, lora 5 과제). ⑥ v6→v7: 호출비 1.229→1.236, TIME 1.267→1.135, 소스 edit/submit(lora 합) 43/47→24/15, 빈 패치 3→2, 하네스 오류 0→1, SAFE 3→7, 상한 8→4.
**읽는 법**: n=12·과제별 0/1은 호출비·상한·빈 패치 차이에 대한 검정력이 작고, 같은 12과제의 base 호출 평균도 v6 19.67 대 v7 17.33으로 런 사이에 흔들린다. 그래도 사전 고정된 관문은 6개가 FAIL이라 판정은 FAIL이고, 정한 대로 LoRA는 닫는 쪽이다(결정은 사용자·reviewer). 제출 0, TPU push 0, 재push 0, git push 없음.

## 판정 재감사 정정 (2026-11-25) (카드 t_85af39b4, 감사 ⑦, CPU만·GPU 0·TPU 0·대회 제출 0·번들 수정 0·git push 없음)

**원칙** 기록(라벨·주석·분류)만 바로잡는다. **기존 절의 본문은 고치지 않았고, 모든 판정 결론(DISCARD·보류·종료 등)은 그대로다.** 행 번호는 이 파일의 이 절을 추가하기 전 기준이다(= 지금도 같다, 이 절은 맨 끝에 붙였다). 이 문서 밖에 있는 원래 표기는 "문서 밖"으로 적는다.
**근거** 반려·종료 판정 재감사(reviewer-bot, 2026-11-25) `~/.hermes/profiles/reviewer-bot/outbox/gemma4_reject_audit_1125/01_상세정리.md`와 `group1~4.md`, 카드 `card_record_fix.md`. 감사의 계산은 [추정]이고, 이 절에서 그 계산을 다시 하지는 않았다(원문을 옮겼다).
**분류 기호(감사 §1-1)** A = 효과 없음이 제대로 검증됨 / B = 미검증(그 증거로는 "없음"을 말할 수 없음) / C = 판정 오류(규칙 적용·정의·기준 불일치·후보 누락) / D = 해로움이 확인됨. 조작 확인은 "전달"(문구가 요청에 들어갔나)과 "이행"(31B가 행동을 바꿨나)로 나눈다.

### (a) v75sib — "지시 무시 → DISCARD" 라벨 (원래 절 2432~2468행; 판정 줄 2439, 해석 주의 2462, 쓰임 2467)
- 2439행의 "지시 무시 → DISCARD"는 **사전 등록 정의를 글자대로 적용해 낸 값**이다(C = 7/15 = 0.467 < 0.50). 결과를 본 뒤 정의를 넓힌 0.733(편집 뒤 grep 11/15)은 판정에 쓸 수 없다.
- 다만 사전 정의가 지시문("바꾼 함수·호출·조건을 찾아라")보다 좁아서 오분류가 있다(`results/compare_v75sib/extra.txt`, group3 §2-10).
  - run 06 rich_3052: 편집 뒤 `git grep "check_choice"`(step 15)로 지시를 따랐는데, 바꾼 줄에 함수 이름이 없어서 빠졌다.
  - run 03 fastapi_14986: 편집 뒤 hit이 `grep -r "root_path_in_servers" tests` 하나뿐이다. tests 폴더 검색인데 포함됐다.
  - rich_3675 3실행(isatty, class Progress 검색)은 판단하기 어렵다.
- 측정 오차가 ±1실행 이상이고 판정은 문턱에서 1실행 모자라 갈렸다. 참 준수율이 0.6이어도 n=15에서 C<0.5가 나올 확률은 21.3%(0.7이면 5.0%) [추정].
- **정정 주석**: "지시 무시"는 지지되지 않는다. 기록은 **"조작 확인 지표(C = 0.467)가 경계값이고 측정 오차 안에 있음"**으로 읽는다. 문구 그대로 이행 6/15, 편집 뒤 `git grep` 9/15(2463행)는 그대로다.
- 효과(Δ cov 중앙값 +0.175)도 BASE 과제 구성 때문에 부풀었다(보정하면 +0.125, 효과가 0이어도 "보류"가 나올 확률 92.3% [추정]). BASE는 다른 세션·다른 GPU라 잡음 대조군이 없다.
- **결론은 같다**: 카드 규칙상 MECH PASS가 아닌 결과(보류·FAIL·DISCARD)는 모두 "이 기법을 닫는다"이므로 어느 정의로 읽어도 닫힌다(2464~2467행). 분류 C(라벨) + B(효과).

### (b) v65 — 7점의 분류 (원래 절 2213~2227행; v65 번들 행 2222, 노트북 2225)
- 이 문서에는 v65 LB 결과(7점, 제출 58449920)와 "1회차 중단" 표기가 없다(2270·2291행에 제출 id만 있다). 그 표기는 문서 밖(`outbox/gemma4_최종정리_20261121.md` L135)에 있다.
- 7점은 **당시 규칙("9 이하면 멈추고 v69")으로는 맞게 처리**했다. 그러나 11/19에 생긴 규칙("6~7은 의심값, 1회 재제출", 후보 문서 L57)으로 **다시 판독하지 않았다**(규칙이 바뀐 뒤 갱신 누락, C).
- **정정 분류: "의심값, 미해소"**. 7점은 "부분 서버 장애로 정보 없음"이거나 "해로움" 둘 중 하나이고, 어느 쪽이어도 +1은 아니다. 대상 실행이 6%로 작아(편집 뒤 테스트 실패를 좁게 센 값) 점수 이득의 사전 확률이 가장 낮다.
- **재제출은 하지 않는다**(이 카드 범위 밖, 판정·결정 불변). 해소하려면 LB 1슬롯이 들 뿐이고 점수 이득 검증은 아니다.

### (c) v46 — 유효 회차 1회 (원래 절 1847~1868행; 1회차 제출 1955행, 재제출 1985·2018행, 무효 처리 2032행, v54로 대체 2062행, 무효 규칙 신설 2094행)
- 1회차 11(58109935). 같은 zip(sha bc0237f3) 2회차 0.03(58144872, 출력 27,111 B)을 2032행에서 "서버 정지 추정(미확정)"으로 **무효 처리**했다.
- 2회차의 사전 규칙은 "≤0.17이면 v10+v12 확정 / ≥0.18이면 재상의"였고 무효 조항이 없었다. 무효(≤5 → 같은 파일 재측정) 규칙은 11/10에 v52~v55용으로 생겼다(2094행).
- 무효로 봤다면 같은 zip을 다시 쟀어야 하는데 기반을 바꾼 v54(v36 + 같은 2줄, 2062행)로 넘어갔다. **정정: 유효 회차는 1회(11)다. 0.03 회차 무효 처리 뒤 같은 zip을 다시 재지 않았다.** 분류 C(흐름 결함) + B.
- 효과 없는 번들이 ≥11을 낼 확률 9.9%(감사 §2-1, [추정]). 다시 재려면 LB 3슬롯이 든다(4회 규칙 통과 확률 +1 83% / 효과 없음 7.5% [추정]). **재측정은 하지 않는다**(동점 자리가 늦고 기전 전제가 약함, 2206행).

### (d) v22 — 해로움 가드 ⑥ (원래 절 1161~1190행 준비, 1192~1210행 결과; 판정 1194, ⑥ 행 1208, 해석 1210)
- 폐기 사유 ⑥ "전체 해결 v22 ≥ v10"은 **허용폭이 없었다**(7 대 6, rich_3480 한 과제, 1210행). 다른 카드는 대조 기준에 "v10−1"을 썼다(1063·1291행).
- 효과 없는 번들도 약 25%가 이 조건에서 떨어진다(11과제에서 Δ<0 탈락 확률: 효과 없음 24.8%, +1 고르게 18.2%, CORE에 몰린 +1 1.6% [추정]). 기전 지표 ①②③(범위 읽기 0.540→0.866, 읽기 문자 24,103→14,008, 재읽기 29→14)과 ⑤ 시간(268.1→239.8초)은 PASS였고, ④ 압축 횟수는 같은 v10끼리도 7 대 12로 흔들린다.
- **정정 분류: "C(조건 결함), 효과 미검증"**. 1194행의 "DISCARD: ⑥ 실패"(스크립트 출력 그대로)는 그대로 두고, 이것이 "효과 없음"의 근거가 되지 못한다고 적는다. [해석] CORE에서 −1(4→3)은 "CORE에 몰린 큰 효과"에는 약한 반대 증거다. 다시 재지 않는다(제출 노트북 push 0, LB 4슬롯 필요, 기대 이득 작음).

### (e) v26 — 비교 팔 혼입과 "예산 계열 종료" (원래 절 1348~1378행 준비, 1448~1503행 결과; 사전 기준 1375행, 최종 문구 1450행, 해석 1503행)
- v26 = **v25_think2048 + 도구 34**라서 v10과는 **두 줄 차이**다(1352~1358행 diff). 그런데 시간 관문 ②는 v26을 v10과 직접 비교했다(비 1.142, 한도 1.10). v10 대비 think 2048 효과(v25/v10 = 1.044)가 섞여 있고, 도구 34만의 효과는 v26/v25(1.093)로 재야 했다. **비교 팔이 섞였다.**
- 과제를 다시 뽑아 구한 시간 비 95% 구간(`g3_power_out.txt` 5절, [추정]): v26/v10 1.142(**0.972~1.454**), v26/v25 1.093(0.972~1.284), v25/v10 1.045(0.870~1.295). 이 관문은 1.10을 가를 수 없다.
- 조작 확인도 실패했다: 대상 현상인 도구 상한 도달이 세 팔 모두 0/8이라 ③은 "측정 불가"였다(1467행).
- **정정**: 1450행 "예산 계열(생각 상한·도구 상한 조정) 종료"와 1503행 "예산 계열 종료, LB 반복 후보 없음"은 **근거가 부족한 판정**이다(분류 C(설계)). 이 때문에 예산 축이 11/03~11/17 닫혀 있었다. 지금은 v68/v74로 다시 열려 있어 **추가 조치는 없다.** 원래 표기(DISCARD 문구)는 바꾸지 않는다. v25(1.044)도 v10 회차 간 ±5% 잡음 안이라 B다.

### (f) LoRA v4 — 종료 사유와 기준 불일치 (원래 절 2132~2140행 학습, 2162~2169행 커널 고정, 2170~2182행 점검 결과; 시간 관문 2177행, 종합 2179행)
- **정정된 종료 사유**: "시간 관문 **1.15** 미달(검정력 부족: 중립 어댑터도 약 57% FAIL)". 2179행의 "FAIL(시간 관문 2개 미달)" 결과 자체는 사전 등록대로이고 바뀌지 않는다.
- 수치(2177행 + 감사 group4 §3-1): 과제별 비 **중앙값 1.251**, 상한 제외 평균 1.317(둘 다 사전 관문 1.15 초과 → FAIL). AGENTS §1-6 정의(평균의 비)는 **1.181**로 1.10 기준에도 미달이다. 호출 1.072·상한 0→1·SAFE 해당 4/4·빈 패치 0·하네스 오류 0은 통과.
- **검정력**: 같은 6과제·같은 v10 번들 기준 팔끼리의 평균 비가 0.945(과제별 0.58~1.085)였다. 기준 팔 잡음(log SD 0.243)을 넣어 어림하면 아무것도 바꾸지 않는 어댑터(느려짐 m≈1.12, G-1 측정)도 두 관문을 동시에 통과할 확률이 0.43, 즉 **약 57% FAIL**한다(`v4_gate_power.py`, n=6 잡음 추정이라 거칠다, [추정]). v3 기준 팔 대비로 보면 중앙값 1.091(통과)이다(사후 분석, 판정 불변). 설계 문서가 이 위험을 결과 전에 적어 두었다(`design_prep.md` 81~82행).
- **기준 불일치 기록**: 시간 기준이 시도마다 달랐다.

| 시점 | 기준 | 출처 |
|---|---|---|
| 11/01 AGENTS §1-6 (사용자 결정) | 제출 번들: 과제당 평균 에이전트 시간 ≤ 1.10×v10 (12h 한도가 셋업 포함이라 1.15→1.10) | 이 문서 1091행, `AGENTS.md` §1-6 |
| 11/02 G-1 | T ≤ 1.10. 빈 어댑터 1.12 → "LoRA v2 종료" | 이 문서 1148~1159행 |
| 11/06 v3 점검 | 6과제 평균의 비 ≤ 1.15(선별용) | `outbox/gemma4_lora_v3/card_verify.md` 16행 |
| 11/08 v4 점검 | 과제별 비의 **중앙값** ≤ 1.15, 상한 제외 평균 ≤ 1.15, 평균의 비는 보고만 | `design_prep.md` 70~73행 |
| 11/21 v5 점검 | TIME ≤ 1.10, "TIME만 미달이어도 종료" | `outbox/gemma4_lora_v5/card_gpu_v2.md` 12·45행 |
| 11/24 v6·v7 점검 | **TIME 보고만**("시간제약은 나중에 생각하고 점수올리는 방법에 집중") | 이 문서 2593·2657행 |

  - v6·v7 잣대(TIME 보고만)로 읽으면 v4는 모든 관문을 통과한 유일한 학습 어댑터다. 11/24 결정이 v4를 다시 열지에 대해 정한 기록은 못 찾음. (감사 §4-6의 "정리 문서의 1.10은 오기"는 이 문서 밖 `LoRA_v6_정리_20261124.md` 233행이며, 이 문서 2177행은 처음부터 1.15였다.)
- **효과 증거는 0**이다: 해결 4 대 4(같은 과제), 검증 손실 0.1918→0.1865(−2.8%, 2137행), 출력 차이 `outputs_differ` 1/2(거의 중립), 토큰당 시간 1.24배(완료 토큰은 0.952배). 그래서 "D(해로움)"가 아니라 **"기준 불일치 + 검정력 부족"**으로 적는다(C + B).
- 12h 초과 위험(감사 §4-6 [추정]): 느려짐 1.12배면 6~20%, 1.25배면 44~81%. 번들·제출 노트북은 없고 어댑터는 Kaggle 학습 커널 출력에만 있다. **종료 결정(번들 없음)은 바뀌지 않는다**(LB 후보 기대값 0 이하).

### (g) 1회 LB로 "차이 없음"이라 쓴 번들 → "미검증" (원래 표기 위치는 아래 표)
C2 기준: LB 1회 또는 12과제 이하 GPU 1회로는 "효과 없음"을 쓰지 않는다. 아래 번들의 "차이 없음/구분 불가/효과 없음" 표기는 **"미검증"**으로 바꾼다. 점수 단위는 과제 수(공개 LB 약 58과제, 0.17≈10).

| 번들 | 1회 LB (제출 id) | 이 문서의 해당 행 | 원래 표기(위치) | 정정 라벨 | 메모(검정력: 감사 §1-2 표, [추정]) |
|---|---|---|---|---|---|
| v12_noscratch | 10 (57138844) | 490~497, 1092 | "0.15~0.19 = 구분 불가"(497행) + 최종 2개로 채택(1092행) | **미검증** | 이행은 측정 안 함. 10점은 +1이든 아니든 정보가 거의 없다(+1일 때 ≤10 확률 46.7%). 읽기(구분 불가)는 맞다 |
| v14_editfallback | 10 (57846166) | 540~548, 913~, 957 | "차이 없음"(문서 밖 최종정리 L126) | **미검증** | 사전 규칙 "v10과 교대 4회 이상"(548행)을 1회만 했다. GPU editpath(8과제 1회) 해결 v10 6 / v14 5, 이행은 예(거부율 48%→17%) |
| v18_cmdedit | 9 (57806889) | 804~, 852, 881, 913~, 973 | 재생 ③ FAIL(863행)은 정의 결함, override(881행)로 바로잡음 | **미검증**(약한 음성) | 9는 +1일 때 ≤9 확률 7.3%(SD 1.2면 18.9%). 이행은 예(heredoc 편집 37, 깨진 호출 0/124) |
| v31_act | 10 (57987968) | 1684~, 1729, 1870~ | GPU "지시 불이행" DISCARD + LB "차이 없음"(문서 밖 최종정리) | **미검증** | 이행 지표(heavy 8 대 8, python 0.98×)는 v10끼리도 흔들려(python/실행 2.45~3.82) 잡음 폭이 문턱과 비슷. 기전 미발동 쪽으로 기울 뿐 |
| v40_edit9 | 10 (58075562) | 1780, 1789 | "차이 없음"(문서 밖 최종정리 L130) | **미검증** | 이행 측정 없음(GPU trace 없음). 근거 부족 |
| v54_nog_argguard | 9 (58218966) | 2060~2070, 2094 | "효과 주장 없음"; 규칙 "≥11이면 2회차"를 맞게 적용(2094행) | **미검증**(약한 음성) | v46(11)과 합쳐도 서로 다른 zip이라 20점, +1일 때 ≤20 확률 0.27. 이행 없음 |
| v55_issue_pin | 9 (58254590) | 2072~2090, 2094 | 9는 규칙상 '기록'(2094행) | **미검증**(약한 음성) | 전달은 예(압축 뒤에도 이슈 원문 유지), 이행·효과 측정 없음 |
| v60_nog_hygiene | 9 (58406648) | 2213~2227, 2231 | "6~10 기록" | **미검증**(약한 음성) | v12 줄 + v14 줄 이식. 이행 없음 |
| v2_timecap15 | LB 0.08 (≈5/58, 56786869; v1은 0.10) | 132~147 | "시간 제한 15분의 효과는 **차이 없음**"(147행) | **미검증** | 1회 비교라 검정력 없음(v1이 받은 공개 점수 범위 0.08~0.12 안). 현재 기준(8분)과 무관해 다시 재지 않는다 |
| **v27_topp10** | **8** (57946868) | 1348~1378, 1442~1446 | "차이 없음"(문서 밖 최종정리 144행) | **"+1 배제, 약한 해로움 신호"** | 효과 0이면 ≤8 확률 7.3%인데 +1이면 0.2%(SD 1.2에서 4.3%). 요청 본문에 top_p 1.0이 실제로 실렸는지 확인 기록은 못 찾음. +1은 사실상 배제(A), 해로움 여부는 B |

- 같은 1회 LB 측정에서 "A(효과 없음 검증)"로 남는 것은 +1일 때 그 점수 이하일 확률이 ≤5%인 경우(v59 8점 등)와 기전 차단 번들(v32·v23·v24)뿐이다. 감사 §2-1·§7 참고(이 절은 목록에 없는 번들을 건드리지 않는다).
- 참고 집계(감사 §2-1): 프롬프트 번들 11개의 1회 LB 평균은 9.27(순수 기준 zip 9.75)이라 "문구가 대체로 +1을 준다"는 기각되지만, 하나하나에 대해서는 +1을 배제하지 못한다.

### (h) 검정력 표 두 개 (감사 `01_상세정리.md` §1-2, §1-4를 그대로 옮김)

**LB 1회 검정력표** (감사 §1-2, group1 §1-2, [추정])

| 관측 점수 | 효과 없음일 때 이 점수 이하 확률 | **+1 번들일 때 이 점수 이하 확률** | +1, SD 1.2 |
|---|---|---|---|
| 7 | 0.2% | 0.001% | 0.5% |
| 8 | 7.3% | **0.2%** | 4.3% |
| 9 | 46.7% | **7.3%** | 18.9% |
| 10 | 90.1% | **46.7%** | 48.0% |
| 11 | 99.6% | 90.1% | 78.3% |

- 1회 10점은 +1인지 아닌지 거의 정보가 없다.
- 1회 9점은 약한 음성이다. SD가 1.2면 그것도 아니다.
- 1회 8점 이하면 +1은 사실상 배제된다.
- 기준 분포 주의(감사 §1-3): "효과 없는 계열" 16회(평균 9.56, SD 0.73)는 감사 대상 번들들의 LB 점수로 만든 것이라 순환 구조다(`analysis/claude_1115/lb_rule_numbers.py`; v65의 7점은 뺐다. 넣으면 9.41/0.94). 같은 zip 반복만으로 잰 SD는 0.71(자유도 5, 95% 구간 0.44~1.73)이고, 같은 파일을 다른 팀이 낸 SD는 1.05~1.56이다. SD가 크면 위 검정력이 더 낮아진다.

**중단·교체 규칙의 검정력** (감사 §1-4, group3 §1, [추정])

| 참 효과 d | "1회차 ≤9면 중단"이 버릴 확률 | "≤10이면 중단"(11/21 v73 규칙) | 규칙 A(4회 합 ≥42) 통과 | 규칙 B 통과 |
|---|---|---|---|---|
| 0 | 46.7% | 90.1% | 1.7% | 0.3% |
| +0.5 | **22.2%** | 72.7% | **20.4%** | 15.4% |
| +1 | 7.3% | 46.7% | 67.7% | 75.3% |

- 규칙 A·B는 "교체 결정 규칙"이지 효과 검정이 아니다. 통과하지 못했다고 "효과 없음"이 되지 않는다.
- "1회차 ≤9 중단"이 +0.5 번들을 22% 확률로 버린다는 사실은 그동안 문서에 없었다.

### (i) v73fx — "총 시간 0.6% 절감" (원래 절 2391~2404행; 해석 주의 2403행)
- **작업 기록 값은 −0.04%다.** 2403행: 실행당 평균 꼬리(submit으로 끝나지 않은 실행은 0)가 new 4.87초 vs base 5.00초, 차이 −0.13초 = 평균 agent_wall의 −0.04%이고, "카드가 가정한 상한(총 시간의 3.3~3.6%)과 v76 카드의 ×0.965 가정은 이 결과로 뒷받침되지 않는다".
- "총 시간 약 0.6% 절감"은 문서 밖(`outbox/gemma4_최종정리_20261121.md` §6-2, L233~236)에 있는 값이고 **출처를 못 찾았다**(작업 기록과 다르다). **출처가 없는 0.6%는 쓰지 않는다.** 이 절을 추가하기 전 이 문서에는 0.6%가 없었다(`grep` 0건).
- fast exit의 기전 판정(꼬리 5.70→1.79초, SUBMIT PASS)은 바뀌지 않는다. 총 시간 시험의 최소 검출 효과가 약 24%라서 "fast exit는 시간을 줄이지 않는다"도 미검증(B)이다. v39/v62(Done 종료)의 "대리 증거" 설명에서도 0.6%를 인용하지 않는다(v39/v62는 31B 측정 0).

### (j) v68late run 15(rich_3777) 반사실 채점 (원래 절 2357~2363행; 판정 2359행 "L'=1, M'=9, 보류")
- **방법**: v72never와 같다(카드 t_ce94029d 첨부 `recon.py`, 2389행). 해결된 실행의 최종 패치를 기준 스냅샷(`data/raw/snapshots/rich_3777.tgz`)에 적용한 뒤, 28번째 과금 호출보다 뒤의 성공 소스 편집을 역순으로 되돌려 "28번째 호출 시점 작업 트리" 패치를 만들고, 같은 V4 로컬 Docker 채점(`src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`)으로 돌렸다. 첨부는 수정하지 않았고 경로·과제 id만 인자로 받는 사본 `analysis/v68late_recon28.py`를 새로 만들었다. 과금 호출 번호는 `analysis/v72never_verdict.py::billed_calls`(v72never와 같은 규칙).
- **재구성**: 이 실행의 성공 소스 편집은 **33번째 과금 호출의 `edit_file rich/console.py` 하나뿐**이다(28번째까지는 0건). 최종 패치(1,017자)가 그 한 편집이므로 28번째 상태의 패치는 **빈 패치(0자)**다. (v68late 판정 스크립트의 번호 규칙으로도 이기는 편집은 33번째로, 28 초과라 같다. 최대 과금 호출 번호는 v72 규칙 34 / v68 규칙 35로 1 차이가 나지만 컷 28과 편집 위치(33)에는 영향이 없다.)
- **채점(V4 로컬 Docker, env E_v4@env_ae5a5c0afcb0)**
  - 대조: 최종 패치(1,017자) 다시 채점 → **resolved = true**(exit 0, 하네스 오류 없음). 원래 채점(`_grade_run_15_rich_3777.jsonl`)과 같다.
  - **28번째 상태(0자) → resolved = false**(test_exit_code 1, 하네스 오류 없음).
  - 참고: 같은 과제의 빈 패치 대조(results/controls_v1·v2·v3·v4의 empty 조건) 7회가 모두 미해결이다.
- **확정: L' = 1** (이기는 편집 33번째가 해결에 실제로 필요했다: 28번째 상태는 미해결, 33번째 편집을 넣으면 해결). 늦은 이김은 인과적이다. **판정(사전 등록): "보류"는 그대로다**(L'=1 → 보류). v72never와 달리 "마지막 편집 번호만 보는 정의 때문에 L'가 실제보다 커 보일 수 있다"는 우려가 이 실행에서는 현실이 아니었다(편집이 하나뿐이라 28번째 상태와 최종 상태의 차이가 곧 그 편집이다).
- 한계: 1실행이다(rich_3777 4실행 중 1해결). 검정력은 낮다(전환율 10%에서 PASS 22.8%, 5%에서 7.5% [추정], 감사 group3 §2-4). 보류는 "효과 없음"의 근거가 아니며 도구 축을 닫지 않는다(2363행).
- 산출물: `analysis/v68late_recon28.py`, `analysis/v68late_recon28_out.txt`(실행 출력 그대로). 패치·채점 파일은 scratch에서만 만들었다(`results/`는 .gitignore).

### 정정 요약
| 항목 | 원래 표기 | 정정 표기 | 판정 결론 |
|---|---|---|---|
| (a) v75sib | 지시 무시 → DISCARD | 조작 확인 지표 경계값, 측정 오차 안(C=0.467) | 기법 닫음, 불변 |
| (b) v65 | 7점, 1회차 중단 | 의심값, 미해소(재제출 안 함) | 불변 |
| (c) v46 | 0.03 무효 | 유효 회차 1회(11), 재측정 없음 | 불변 |
| (d) v22 | DISCARD ⑥ | C(조건 결함), 효과 미검증 | 불변(폐기) |
| (e) v26 | 예산 계열 종료 | 비교 팔 혼입·시간 비 95% 0.97~1.45, 근거 부족 | 불변(DISCARD), 축은 이미 재개 |
| (f) LoRA v4 | 시간 관문 미달 → 종료 | 관문 1.15 미달(검정력 부족, 중립도 57% FAIL), 기준 불일치, 효과 증거 0 | 종료 불변 |
| (g) 9개 번들 | 차이 없음 | 미검증(v27은 +1 배제·약한 해로움 신호, LB 8) | 불변 |
| (i) v73fx | 총 시간 0.6% 절감 | 작업 기록 −0.04%, 0.6%는 출처 없음 | 기전 PASS 불변 |
| (j) v68late | L'=1, 보류(정의 결함 미확인) | run 15 반사실 28번째 상태 미해결 → L'=1 확정 | 보류 불변 |

## v78 대 v10 — V4 부분집합 64과제 GPU A/B 커널·집계 준비 (카드 t_e2892d31, 설계 t_2aef2d8f, 2026-11-26, **Kaggle push 0·GPU 0·대회 제출 0**·git push 없음)

**한 줄**: 토요일(11/28 09:00 KST) 쿼터 초기화 뒤 v78(제출 zip `c3e67d79…`)과 v10(zip `b217467b…`)을 V4 앞 64과제에서 짝지어 돌릴 커널 2개·집계 스크립트·시험을 만들었다. 실제 실행 결과는 아직 없다(전부 가짜 서버·가짜 평가기·가상 시계 DRYRUN).

**이탈(사용자 override 필요, 카드 기록 그대로)**: ① §1-1 판정 세트 V4 108 대신 고정 순서 앞 64과제(부분집합; 108×2팔은 쿼터 약 43h) ② §1-4 문턱(Δ ≥ 3, p < 0.10)은 그대로 쓰되 "V4 부분집합 판정" 표시, 정식 §1-4 판정 아님 ③ v78 관련 11/26 override(GPU FAIL 노트북 사용, 1.10 관문) 유지.

**만든 것**
| 파일 | 내용 |
|---|---|
| `src/v4sub_v78/kernel_template.py` | `src/lora_v7/verify_template.py`(49ed89e)에서 오프라인 단계(P0·G1/G2·budget40)와 판정을 뺀 템플릿. 하네스 두 팔 + 어댑터 부착 확인만 둠 |
| `src/make_v4sub_v78_kernel.py` | 커널 2개 생성(`kernels/v4sub_v78_k1/`: 과제 순서 0~31, 팔 base→v78; `kernels/v4sub_v78_k2/`: 32~63, 팔 v78→base). 과제는 `src/v4full_pick.py` 출력의 앞 64개 |
| `analysis/v4sub_v78_summary.py` | 두 커널 출력 + 로컬 V4 채점 → 팔별 해결 수(저장소별)·완료된 짝 W/L/Δ·단측 정확 부호검정·판정·실패 5종 두 팔 나란히·시간 비율·잡음 대조군·검정력 표·쿼터 추정 |
| `tests/v4sub_v78/` | `test_v4sub_v78.py`(34개), `run_dryrun.sh` |

**커널 고정값**(사전 등록, 바꾸지 않음): TASK_WALL_CAP 13분, 하네스 팔마다 3h05m(185분), TOTAL_LIMIT 6h50m(410분) = setup 6 + 서버 15 + 하네스 185 + 서버 15 + 하네스 185 + final 4. base 팔 = v10_temp10 번들 텍스트 내장(sha `b217467b…`을 서버 기동 전에 대조), v78 팔 = kernel_sources `weense/gemma4-agent-submit-v78-lora-v7`의 `submission.zip` **그대로**(sha `c3e67d79…` 대조 후 풀기만 함; 어댑터는 이 zip 안). 둘 중 하나라도 어긋나면 서버를 띄우기 전에 ABORT B, 이때 `harness/`·`harness_records.jsonl`·`vllm_server.log`가 생기지 않고 작업 폴더에는 `run_meta.json`·`KERNEL_STATUS.txt`만 남는다. metadata: is_private true, internet false, NvidiaL4, kernel_sources 에 v78 제출 노트북.
- **시간 가드 해석**(스펙에 숫자가 없는 부분, 한도 값은 추가·변경 없음): 팔 마감까지 남은 시간이 TASK_WALL_CAP + SAVE_RESERVE(780+30=810초) 미만이면 새 과제를 시작하지 않고 `skipped_time_guard` 행을 쓴다(v4full 커널의 "남은 시간이 적으면 새 과제를 시작하지 않는다" 규칙과 같은 방식). 그래서 시작한 과제는 항상 13분 상한을 다 받고, `cut_by_time_guard`는 생기지 않는다. 짝에서는 한쪽이라도 skipped·cut_by_time_guard·기록 없음·채점 불가면 뺀다(13분 상한 컷 `cut_by_task_wall_cap`은 실제 결과라서 짝에 남는다). **위험[추정]**: 카드 가정(v78 과제당 286×1.135=325초)이면 팔 하나가 32×325 ≈ 173분, 마감 185분에서 시작 차단선(13.5분) 전까지 쓸 수 있는 시간은 171.5분이라 마지막 한두 과제가 skipped 될 수 있다. 짝이 48 미만이 되려면 64개 중 17개 이상이 빠져야 한다.
- **조작 확인**: v78 서버에서 `/models`에 `main_lora` 있음 AND temperature 0 두 프롬프트에서 base 대 어댑터 출력이 2/2 다름. 실패하면 그 서버 뒤로 멈추고(`stop_why`) 요약에 `manipulation_ok=false`; 집계는 "미검증".
- 판정(집계 스크립트, 카드 사전 등록 그대로): 미검증(짝 < 48 또는 조작 확인 실패) → PASS(Δ ≥ +3, 단측 p < 0.10) → HARM(Δ ≤ −3) → 차이 없음. Δ = v78 − v10(완료된 짝), W = v78만 해결, L = v10만 해결.

**완료 기준 실측** (모든 명령은 저장소 루트에서 실행)
1. 생성 2회 동일: `python3 src/make_v4sub_v78_kernel.py --out-root A`/`B` → k1 py `43fdbbab…` meta `4fac584c…`, k2 py `cfa8e432…` meta `90d55162…` 4/4 동일, 커밋된 `kernels/`와도 같음. 기존 `lora_v7_verify`·`v4full_v10` 커널 재생성 바이트 일치 **2/2**(테스트 `test_existing_kernels_regenerate_byte_identical`).
2. 과제 순서: 커널 안 `TASK_IDS` = `src/v4full_pick.py` 출력의 앞 64개(0:fastapi_5077 1:rich_4006 …, 작업 기록 1654행의 순서와도 같음), K1 32·K2 32·겹침 0.
3. DRYRUN(가짜 서버·평가기·가상 시계, `.venv_h0211`): 정상(가짜 에이전트 시간 ×0.8) k1·k2 모두 exit 0, records 64행 = 팔마다 32행, 전부 done, 경과 18,959s·19,352s ≤ 24,600s. 가드 시험(×1.9): k1 base done 20·skipped 12 / v78 done 18·skipped 14, k2 같은 수, 경과 22,058s·22,222s ≤ 24,600s(TOTAL_LIMIT 안), 두 팔 모두 skipped 행은 팔 뒤쪽에 이어서만 나타남. 13분 컷 시험(×3.2): `cut_by_task_wall_cap` 행이 기록됨.
4. 변조 시험 **2/2**: v10 번들 문자열 1바이트 바꿈(`model: …-ct`→`…-cu`) → `ABORT B: v10 bundle sha …`, v78 zip 가운데 1바이트 바꿈 → `ABORT B: submission.zip sha256 …`; 둘 다 서버 단계 없음, `harness/` 없음, 작업 폴더 파일 2개(run_meta.json, KERNEL_STATUS.txt). zip 없음도 ABORT.
5. 조작 확인 음성 시험: 가짜 서버가 어댑터를 안 싣거나(NO_ADAPTER) 출력이 같으면(0/2) k1·k2 모두 `manipulation_ok=false`, `stop_why=manipulation check failed…`, 집계는 "미검증"(결과가 PASS 모양이어도). k2(v78 먼저)는 base 팔·plain 서버가 아예 안 돌아 GPU를 아낀다.
6. `python3 -m pytest tests/v4sub_v78 -q` → **34 passed**(부호검정 정확값 W4L0 0.0625 / W5L1 0.109375 / W3L0 0.125, 판정 경계 W4L0 PASS / W3L0 차이 없음 / W5L1 차이 없음 / W0L3 HARM / 짝 47 미검증, 짝 정의 시험, Δ=+3이면서 p<0.10인 조합 없음(Δ ≥ +4가 실제 PASS 최소) 포함).
7. 잡음 대조군: 과거 v10 V4 채점 9회 파일(`results/v4_abv2/v10_temp10.jsonl` + `results/compare_*/v4_grade_v10_temp10.jsonl` 8개)에서 같은 과제끼리 모든 짝 **206쌍 중 갈림 10쌍(4.9%)** — 카드와 같음. 전체 실행 해결률은 0.426(115실행 중 49)로 카드의 0.421과 0.005 차이(카드 값이 어느 정의인지 알 수 없어 같은 값은 못 만듦; 검정력 모형은 이 값을 쓰지 않고 갈림 비율만 쓴다).
8. 검정력 재현(모형: 과제마다 독립으로 P(W)=q/2+max(e,0), P(L)=q/2+max(−e,0), q=10/206, n=64; 다항분포 정확 계산 + 4,000회 모의 seed 20261126): PASS 확률 효과 0 → 정확 0.017 / 모의 0.015 (카드 0.017), +1.45pp → 0.068 / 0.067 (0.068), +4.7pp → 0.295 / 0.284 (0.303; 차이 −0.008 / −0.019, ±0.02 안 — 모의는 경계에 가까움), +3pp → 0.160 (0.164), +6pp → 0.409 (0.418). HARM 효과 −3pp → 0.386 (0.399, 차이 −0.013), 효과 0 → 0.074 (0.073). **필수 세 점 재현됨.** 카드 모형을 그대로 받은 것이 아니라 카드의 서술(잡음 모형 + 새로 푼 과제 비율)로 다시 구성한 것이라는 점은 한계다. 모형을 카드 숫자에 맞추려고 바꾸지는 않았다.
9. presubmit류 검사: 커널 코드·주석에 대회 저장소 이름 없음(과제 id·내장 번들·내장 라이브러리 텍스트 제외 후 검색), 비공개 설정 시험 통과.
10. 쿼터 추정(카드 계산): 커널 1개 ≈ 32×(286+325) + 2×600 + 셋업 ≈ 5.8h, 2배 차감 2개 ≈ 23h, 가드 상한 6h50m×2×2 = 27.3h. **push 조건: 사용자가 화면에서 확인한 남은 쿼터 ≥ 28h.** NTL과 같은 주간 쿼터라 배분은 사용자가 정한다. 집계 스크립트의 쿼터는 2 × 커널 경과시간 합으로 추정한 값이며 화면 값이 아니다.
11. 로컬 Docker 채점 시간(128 패치) [추정]: 기존 채점 112건의 패치당 `duration_seconds` 평균 23.3초(중앙 11.9, 최대 312.6) → 128패치 ÷ 동시 4 × 23.3 ≈ **12.5분**(이미지 준비·환경 구성 제외, 128패치 채점은 실측한 적 없음).

**사용**: 커널 출력 두 폴더를 받은 뒤 `.venv/bin/python analysis/v4sub_v78_summary.py --k1 <k1 출력> --k2 <k2 출력> --run-grade [--json out.json]` (Docker 필요; `--power-only`는 잡음 대조군·검정력 표만 출력). 커널 push·대회 제출은 하지 않았다.

**읽는 법**: 검정력 표대로 이 실험은 큰 효과(≥ +5pp)만 일부 잡는다(손익분기 +1.45pp 근처는 PASS 확률 0.068). 판정이 "차이 없음"이면 효과 없음이 아니라 미검증이다. v78과 v10은 모델이 달라 갈림 비율이 4.9%보다 크면 검정력이 더 낮아진다[추정].

## v78 대 v10 — V4 108과제 전부 GPU A/B 커널 2×54 확장·집계 일반화 (카드 t_7fff80d2, 부모 t_e2892d31, 2026-11-26, **Kaggle push 0·GPU 0·대회 제출 0**·git push 없음)

**한 줄**: 64과제 커널(`v4sub_v78_k1/k2`, 커밋 859d9ab, 바이트 그대로·push 안 함)을 108과제 전부로 넓혔다. 새 커널 `v4full_v78_k1`(순서 0~53, 팔 base→v78)·`v4full_v78_k2`(순서 54~107, 팔 v78→base), 집계 스크립트를 64/108 모두 받게 일반화하고 HARM 규칙을 대칭으로 바꿨다. 실제 실행 결과는 아직 없다(전부 가짜 서버·평가기·가상 시계 DRYRUN).

**사용자 결정(override 2026-11-26 20시 KST)**: 쿼터 시간을 넘겨도 끝까지 돌아가는 것으로 알고 한 번에 하고 싶다(근거: Kaggle 스태프 product-feedback 614109 "we don't cancel it when the user runs out of quota … allow them to run to completion"). 예상 사용량 38~44h(2배 차감)가 주간 30h를 넘는 것을 감수한다. 쿼터를 넘긴 만큼의 처리(이월 여부 등)는 **[미확인]**, NTL은 12/05까지 Kaggle GPU를 못 쓸 수 있다. 커널 2개를 동시에 push하면 두 번째 시작이 거부될 수 있고(같은 스태프 글의 사례), 그러면 첫 커널이 끝난 뒤 두 번째를 push한다(결과 약 10h 늦어짐).

**바뀐 파일**
| 파일 | 내용 |
|---|---|
| `src/make_v4sub_v78_kernel.py` | `SETS = {sub, full}` 두 세트. `--set sub\|full\|all`(기본 all). full: n=108, 팔마다 harness 315분(5h15m), TOTAL_LIMIT 690분(11h30m), TASK_WALL_CAP 13분 그대로. 커널 이름 `v4full_v78_k1/k2`, Kaggle id `weense/gemma4-v4full-v78-k1/k2`. sub 값은 하나도 바꾸지 않음 |
| `src/v4sub_v78/kernel_template.py` | 첫 줄 주석의 "첫 64과제"·카드 번호를 자리표시자 `__SCOPE_TEXT__`·`__CARD_TEXT__` 로 바꿈(코드 변경 0) |
| `kernels/v4full_v78_k1/`, `kernels/v4full_v78_k2/` | 새 커널(py + metadata). 비공개, 인터넷 끔, GPU NvidiaL4 |
| `analysis/v4sub_v78_summary.py` | `--n-tasks`(64 기본 / 108), `--n-kernels`(기본 2), `--kernels DIR…`. 완료된 짝 하한 = 과제의 75%(64→48, 108→81). **대칭 HARM**: L−W ≥ 3 이고 v10 쪽 단측 정확 부호검정 p(L,W) < 0.10. 검정력 표 n별 카드값(64: PASS 0.017/0.068/0.303, HARM −3pp 0.15·0 0.016; 108: PASS 0.035/0.138/0.51, HARM −3pp 0.294·0 0.035), 재현 허용 ±0.03을 PASS 세 점과 HARM 두 점 모두에 적용. 출력 첫 줄에 "V4 n=<완료된 짝>" 표기 |
| `tests/v4sub_v78/test_v4sub_v78.py` | 기존 34개 중 HARM 기대값(Δ ≤ −3 → 대칭)·검정력 값을 새 규칙으로 고치고 5개 추가 |
| `tests/v4sub_v78/test_v4full_v78.py` | 새 파일 21개(생성기·과제 순서·한도·DRYRUN·변조·조작 확인·end-to-end) |

**고정값(사전 등록, 바꾸지 않음)**: 팔마다 5h15m, 커널 전체 11h30m(= 690분 < Kaggle 12h), 과제 상한 13분. 단계 한도는 부모와 같아서(setup 6 + 서버 15 + 서버 15 + final 4) 합이 670분이고 **20분은 어느 단계에도 배정되지 않는 여유**다(한도를 추가·강화하지 않았다). 시간 가드 해석은 부모와 같다: 팔 마감까지 남은 시간이 13분+30초 미만이면 새 과제를 시작하지 않고 `skipped_time_guard` 행을 쓴다.

**판정 규칙(결과를 보기 전에 고정)**: PASS = 완료된 짝에서 Δ(v78−v10) ≥ +3 이고 단측 정확 부호검정 p < 0.10. **HARM = L−W ≥ 3 이고 v10 쪽 단측 p < 0.10(대칭)**. 그 밖 = 차이 없음(검출 한계 밖, 미검증). 완료된 짝 < 81 또는 조작 확인 실패 = 미검증. 시간 비율은 보고만(1.15 초과면 v78 2회차 전에 12h 위험 재계산). 부수 사실: Δ=+3(또는 L−W=3)이면 p ≥ 0.125 라서 PASS·HARM 은 실제로 W−L ≥ 4 / L−W ≥ 4 가 필요하다(예: (L,W)=(4,0) p 0.0625 HARM, (5,1) p 0.109 차이 없음, (6,1) p 0.0625 HARM, (7,2) p 0.0898 HARM).

**완료 기준 실측** (저장소 루트)
1. 생성기 2회 실행(`python3 src/make_v4sub_v78_kernel.py --out-root A|B`): 새 커널 k1 py `aa250b9e…` meta `fbdf2302…`, k2 py `9970b232…` meta `173b7f18…`, 두 번 모두 같고 커밋된 파일과도 같음. 기존 64과제 커널 k1 py `43fdbbab…`/meta `4fac584c…`, k2 py `cfa8e432…`/meta `90d55162…`(부모와 같은 sha), `lora_v7_verify`·`v4full_v10` 재생성도 바이트 같음 → **4/4**(테스트 `test_generator_all_kernels_deterministic_and_committed_equal`, `test_existing_kernels_regenerate_byte_identical`).
2. 과제: 커널 안 `TASK_IDS` = `src/v4full_pick.py` 출력의 0~107과 같음(diff 0), K1 54 + K2 54, 겹침 0, 합집합 = `data/valset/valset_v4.txt` 108개(테스트 `test_full_task_order_is_all_108_of_v4full_pick_and_halves_are_disjoint`).
3. DRYRUN(가짜 서버·평가기·가상 시계, `.venv_h0211`; 가상 시계 에이전트 시간 배율 ×): 
   | 배율 | 커널 | exit | 경과 s (h) | 팔별 상태 |
   |---|---|---|---|---|
   | ×0.8 | k1 | 0 | 31,555 (8.77) | base done 54 / v78 done 54 |
   | ×0.8 | k2 | 0 | 30,945 (8.60) | v78 done 54 / base done 54 |
   | ×1.0 | k1 | 0 | 36,352 (10.10) | base done 54 / v78 done 53 + skipped 1 |
   | ×1.0 | k2 | 0 | 35,951 (9.99) | v78 done 54 / base done 54 |
   | ×1.9(가드) | k1 | 0 | 38,432 (10.68) | base done 36 + skipped 18 / v78 done 33 + skipped 21 |
   | ×1.9(가드) | k2 | 0 | 37,794 (10.50) | v78 done 32 + skipped 22 / base done 36 + skipped 18 |
   모두 팔마다 records 54행(skipped 행 포함), TOTAL_LIMIT 41,400s(11h30m) 안. skipped 행은 팔 뒤쪽에 이어서만 생김, `cut_by_time_guard` 0. 가상 시계 값은 실제 GPU 시간이 아니다(×1.0에서 10h 안팎으로 나온 것은 가짜 에이전트 시간 모형이며 카드 추정 9.6h(비관 10.9h)와 다르다 — [해석] 실제 시간은 이 값으로 알 수 없다).
4. 변조 시험 **2/2** ABORT(v10 번들 문자열 1바이트, v78 zip 가운데 1바이트; 서버 단계 없음, `harness/` 없음, 작업 폴더 파일 2개). zip 없음도 ABORT. 조작 확인 음성(가짜 서버가 어댑터 안 싣기 / 출력 같음) k1·k2 × 2 = **4/4** `manipulation_ok=false` → 집계 "미검증"(W10 L0 PASS 모양이어도).
5. 테스트: `python3 -m pytest tests/v4sub_v78 -q` → **60 passed**(부모 34 → 수정·추가 39 + 새 파일 21). 필수 사례: W0 L4 → HARM, W1 L4 → 차이 없음, 짝 80(108 기준) → 미검증(이유 "80 < 81"), 짝 81 → 판정 가능.
6. 잡음 대조군: 과거 v10 V4 채점 9회 파일에서 같은 과제끼리 모든 짝 **206쌍 중 갈림 10쌍(4.9%)**, 해결률 0.426(115실행 중 49).
7. 검정력 재현(모형: 과제마다 독립 P(W)=q/2+max(e,0), P(L)=q/2+max(−e,0), q=10/206; 다항분포 정확 계산 + 4,000회 모의 seed 20261126; 허용 ±0.03):
   | n | 효과 | PASS 정확 (모의) | 카드 | HARM 정확 (모의) | 카드 |
   |---|---|---|---|---|---|
   | 108 | 0 | 0.034 (0.035) | 0.035 | 0.034 (0.029) | 0.035 |
   | 108 | +1.45pp | 0.131 (0.133) | 0.138 | 0.010 | - |
   | 108 | +4.7pp | 0.505 (0.500) | 0.51 | 0.001 | - |
   | 108 | −3pp | 0.003 | - | 0.298 (0.300) | 0.294 |
   | 64 | 0 | 0.017 (0.015) | 0.017 | 0.017 (0.017) | 0.016 |
   | 64 | +1.45pp | 0.068 (0.067) | 0.068 | 0.008 | - |
   | 64 | +4.7pp | 0.295 (0.284) | 0.303 | 0.001 | - |
   | 64 | −3pp | 0.003 | - | 0.160 (0.164) | 0.15 |
   전부 ±0.03 안(가장 큰 차이 0.010) → **재현됨**. 옛 규칙(Δ ≤ −3 만)이면 n=108 효과 0에서 HARM 오탐이 13.3%(카드 13.4%, 테스트 `test_old_harm_rule_would_have_flagged_13pct_at_n108…`로 재계산)라 대칭 규칙(정확 3.4%, 카드 3.5%)으로 바꿨다.
8. 쿼터 추정[추정]: 커널 1개 ≈ 54 × (286 + 325)s + 기동 약 1,500s ≈ 9.6h(비관 54 × (327 + 371)s + 1,500s ≈ 10.9h), 2배 차감 2개 ≈ 38~44h. 가드 상한 11h30m × 2 × 2 = 46h. 주간 30h를 넘는다(사용자 감수). 로컬 Docker 채점 216패치 ≈ 21분[추정, 패치당 평균 23.3s ÷ 동시 4; 실측 아님].

**사용**: 커널 출력 두 폴더를 받은 뒤 `.venv/bin/python analysis/v4sub_v78_summary.py --k1 <k1 출력> --k2 <k2 출력> --n-tasks 108 --run-grade [--json out.json]`(Docker 필요). 기본 채점 결과 위치는 `results/v4full_v78/`. 커널은 `ABORT`·`finish` 모두 SystemExit(0)이라 Kaggle 상태가 COMPLETE로 보이므로, push 뒤에는 `KERNEL_STATUS.txt`·`run_meta.final`·records 행 수로 판정한다.

**읽는 법**: n=108에서도 검출 한계는 크다. 새로 푼 과제 비율이 +1.45pp(손익분기 근처)이면 PASS 확률이 0.13, +4.7pp여야 0.5다. "차이 없음"은 효과 없음이 아니라 미검증이다. v78과 v10은 모델 조건이 달라 갈림 비율이 4.9%보다 크면 검정력이 더 낮아진다[추정].

**후속: 집계 과제 목록 가드 (카드 t_035b2bec, CPU만, Kaggle push 0·GPU 0·대회 제출 0)** — 위 108과제 커널 출력에 `--n-tasks 108`을 빠뜨리면 집계가 앞 64과제 밖 기록을 조용히 버리고 rc 0으로 판정하던 문제(t_7fff80d2 리뷰 🟡1)를 막았다.
- `analysis/v4sub_v78_summary.py`에 `check_task_lists()` 추가(판정 규칙·검정력·기본값 64·출력 형식 불변). summary가 있는 커널들의 `task_ids`가 겹치거나 `order()[:n]` 밖 과제를 가지면 `ap.error`(종료 코드 2), 모든 커널에 summary가 있는데 합집합이 `order()[:n]`과 다르면 역시 종료 코드 2(메시지: 기대 과제 수·받은 과제 수·"--n-tasks 를 확인하라"). summary 없는 커널(중간 ABORT)은 이 검사에서 빼고 조작 확인 실패 → 미검증으로 이어진다.
- 테스트 6개 추가(108 출력+기본값 → 코드 2, 108 출력+`--n-tasks 108` → rc 0 PASS, 64 커널 출력+108 → 코드 2, 겹침 → 코드 2, summary 없는 커널 → 미검증, 목록 밖 과제 → 코드 2). 기존 1개 수정: `--n-kernels 1 --n-tasks 108`(커널 1개 54과제)은 예전에 "미검증 완료된 짝 54"였으나 이제 과제 목록 불일치로 코드 2.
- `pytest tests/v4sub_v78 -q` 66 passed(60 → 66). `--power-only` 출력(n=64·108) 이전/이후 `cmp` 같음, `git diff be72920 --stat -- kernels src` 0줄.


## v78 대 v10 — V4 108과제 전부 GPU A/B 결과·로컬 채점·판정 (카드 t_4dd14372, 2026-11-27, Kaggle push 0·대회 제출 0)

**판정(사전 등록 규칙 그대로, t_7fff80d2 본문): HARM** — 완료된 짝 108, W 2 / L 8, L−W = 6 ≥ 3, v10 쪽 단측 정확 부호검정 p = 0.0547 < 0.10. 해결 수 v10 44/108, v78 38/108, Δ(v78−v10) = −6. 규칙을 바꾸거나 다시 해석하지 않았다. 결정 문구(사전 등록): HARM → v78을 최종 2개 후보에서 뺀다(결정은 사용자).

**측정 조건 (AGENTS §4)**
- 번들: v10 `b217467b…`(base, sha256 `b217467bc6f8…`), v78 `c3e67d79…`(sha256 `c3e67d7969ba…`, 어댑터 `main_lora` safetensors `2e44cfe0…`). 두 커널 모두 run_meta의 두 sha가 기대값과 일치.
- 검증 세트: V4 108과제 전부(fastapi 60, rich 45, requests 2, httpx 1), 완료된 짝 108(제외 0).
- 생성 환경: Kaggle L4×4, `gemma-4-31b-it-qat-w4a16-ct`, vLLM 0.19.1. 커널 `weense/gemma4-v4full-v78-k1` v1(순서 0~53, base→v78), `weense/gemma4-v4full-v78-k2` v1(순서 54~107, v78→base), 커널 파일 커밋 be72920.
- 예산 8분 / 28회 / 240초 / 80턴, T 1.0 / top_p 0.95. 과제당 13분 벽시계 상한(`cut_by_task_wall_cap`). 실행 회차: 팔·과제마다 1회.
- 채점: 로컬 Docker linux/amd64, `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`(집계 스크립트가 호출). 커널 안 `resolved`는 판정에 쓰지 않음.

**받기·무결성 (커널별)**
| 항목 | k1 | k2 |
|---|---|---|
| Kaggle 상태 | COMPLETE | COMPLETE |
| `KERNEL_STATUS.txt` | OK | OK |
| `run_meta.json` final | completed | completed |
| 받은 파일 수(로그 "downloaded" 줄 + 커널 로그 1) | 407 | 431 |
| records 행 수 | 108(base 54 + v78 54) | 108(v78 54 + base 54) |
| status | base done 53·cut 1 / v78 done 52·cut 2 | v78 done 54 / base done 53·cut 1 |
| exception · skipped_time_guard | 0 · 0 | 0 · 0 |
| `agent_patch_chars>0` records 수 = 받은 `.patch` 수 | base 46=46, v78 42=42 | v78 51=51, base 50=50 |
| `manipulation_ok` / served ids / outputs_differ | true / 기본 모델 + `main_lora` / 2/2 | true / 기본 모델 + `main_lora` / 2/2 |
| 커널 경과시간 | 34,466.9s (9.57h) | 32,541.7s (9.04h) |
- 두 커널 다 `within_total_limit` true, 과제 목록은 `--n-tasks 108` 가드(37cfaca) 통과. 쿼터 추정 = 2 × (9.57 + 9.04)h = **37.23h**(추정, 화면 값 아님).
- 패치 합계: 받은 .patch 189개(base 96 + v78 93)가 모두 채점됨(채점 행 96 + 93). 216은 팔×108이며, 나머지 27개는 빈 패치(base 10·v78 13은 done인 빈 패치, 나머지는 cut으로 패치 없음)라 채점 대상 아님·미해결로 셈.
- **채점 시간(실측)**: 1,116s(18.6분), 동시 채점 포함, 집계 스크립트 rc 0. 사전 추정 21분과 비슷.

**팔별 해결 수 (과제 전체 108 기준)**
| 저장소 | n | v10 | v78 | W | L |
|---|---|---|---|---|---|
| fastapi | 60 | 25 | 20 | 1 | 6 |
| rich | 45 | 16 | 15 | 1 | 2 |
| requests | 2 | 2 | 2 | 0 | 0 |
| httpx | 1 | 1 | 1 | 0 | 0 |
| 합계 | 108 | 44 | 38 | 2 | 8 |
- 둘 다 해결 36, 둘 다 못 품 62. 단측 p(v78이 낫다 쪽) = 0.989, v10이 낫다 쪽 p = 0.0547.

**실패 분류 (해결 못 한 과제; 두 팔 나란히)**
| 분류 | v10 | v78 |
|---|---|---|
| 빈 패치 | 0 | 0 |
| 패치 적용 실패 | 0 | 0 |
| 테스트 실패 | 24 | 22 |
| 시간·예산 초과 | 40 | 48 |
| 도구 루프·형식 오류 | 0 | 0 |
| 합계(미해결) | 64 | 70 |
- [주의] 집계 스크립트의 "시간·예산 초과"는 `budget_hit`(tool/time)이거나 cut인 미해결 과제를 모두 포함하고, "빈 패치" 분류는 0으로 나온다. 그래서 위 표의 빈 패치 0과 아래 "빈 패치(done) 10/13"은 정의가 다르다(후자는 records에서 done이면서 `agent_patch_chars`=0인 실행 수). 빈 패치/패치 없음 실행은 v10 12(done+도구상한 6·시간상한 4, 13분 컷 2), v78 15(done+도구상한 10·시간상한 3, 13분 컷 2)로 전부 예산 상한이나 컷에 걸린 실행이고(records 직접 집계), 분류표는 이를 "시간·예산 초과"로 센다.
- 과제별 표(로그 경로 포함): `results/v4full_v78/summary_stdout.txt`(집계 출력 전문), 채점 행 `results/v4full_v78/v4_grade_{base,v78}.jsonl`, 채점 로그 `results/v4full_v78/v4_grade_{base,v78}.logs/`, 커널 로그 `data/v4full_v78_gpu/<k>/harness/<팔>/logs/`, JSON `results/v4full_v78/summary.json`.

**시간·실행 지표**
- 에이전트 시간(agent_wall_s, 108실행 평균): v10 274.9s, v78 305.7s → 평균의 비 **1.112**(done 짝 105 기준 1.114), 짝별 비율 평균 1.203·중앙 1.109. 런타임 관문(AGENTS §1-6: v10의 1.10배 이하)에는 평균의 비 1.11로 **미달**(참고; 이번 판정은 HARM이라 의미는 작음).
- v10: 빈 패치(done) 10, 하네스 오류 0, 도구 상한 도달 36, 시간 상한 도달 9, 13분 컷 2. v78: 빈 패치(done) 13, 하네스 오류 0, 도구 상한 도달 42, 시간 상한 도달 14, 13분 컷 2.

**해석 [해석·추정]**
- 검출력 표(부록 B)에서 n=108, 효과 −3pp이면 HARM 확률 0.30이고 효과 0이면 오탐 0.034라서, p 0.0547은 우연으로 보기 어렵지만 단일 1회 측정이다. 같은 규칙의 오탐률(3.4%)을 감안하면 "v78이 v10보다 나쁘다"는 쪽 증거로는 중간 강도다.
- 팔별 `시간·예산 초과` 미해결 +8(40→48), 시간 비율 1.11배, 도구 상한 +6·시간 상한 +5가 함께 나왔다. v78이 같은 예산 안에서 더 느리게 일해 예산에 더 자주 걸렸다는 해석과 맞지만, 원인(어댑터 vs 순서 효과)을 분리한 실험은 아니다[추정]. 팔 순서는 커널마다 뒤바꿔(k1 base→v78, k2 v78→base) 두 커널 모두에서 방향이 같은지는 후속으로 쪼개 볼 수 있다(미실시).

**산출물 경로(git 제외: data/, results/)**: `data/v4full_v78_gpu/{k1,k2}`(838파일), `results/v4full_v78/`(summary.json sha256 `f2f99678…`, summary_stdout.txt 등). 커밋은 이 문서 1개.

## LoRA v8 사전 확인 — 학습 데이터 길이 vs v78 실제 탐색 (카드 t_582015dc, 2026-11-27, CPU만; GPU·TPU push 0·데이터셋 업로드 0·대회 제출 0)

**무엇을 했나**: 가설 H("학습 데이터 풀이 기록이 예산(28회·8분)보다 길어서 v78이 편집 전 탐색을 길게 배웠다")를 숫자로만 확인했다. 판정(G1~G3 충족 여부)과 v8 진행은 reviewer 몫이라 여기서는 하지 않는다. 문턱은 카드 본문 그대로이고 바꾸지 않았다.
스크립트 `analysis/lora_v8_check.py`(지표 함수 `traj_metrics`·`ended_by` 하나를 D·B·A·N에 공통 사용, 단위 시험 5개 내장: `python3 analysis/lora_v8_check.py --selftest`). 결과 `results/lora_v8_check/{per_traj_D.jsonl(696행), per_task_AB.jsonl(108), noise_N.jsonl(82), summary.txt}`(git 제외; 재실행 시 4개 파일 sha256 동일 확인).

**입력 경로**: 교사 593 = `data/lora_v3_kit/lora_external_B.part00{0..3}.jsonl`(messages; 593개 목록 `analysis/lora_v7/instances_train.txt`), native 103 = `data/lora_v3_kit/lora_native_resolved.jsonl`(sft_examples 턴별 요청·응답; 학습 창에 든 것은 87, 나머지 16은 검증 분할), 편집 단계 672 = `analysis/lora_v7/trained_steps.tsv`. 원본 궤적 단위 messages가 남아 있어 창(8192토큰) 복원 문제는 없었다. 실제 행동 = `data/v4full_v78_gpu/k{1,2}` 트레이스(ATIF), 잡음 대조군 = `data/compare_*_gpu/compare/v10_temp10`(과거 v10 GPU 실행 8회, V4 과제).

**지표(카드 정의 그대로)**: `calls_total`(submit_patch·get_status·거절·인자검증 실패 호출 모두 포함) / `calls_before_edit`(첫 *성공* edit_file·write_file 앞 호출 수, 편집 없으면 None) / `ended_by`(도구 상한 > 시간 > 하네스 컷(기타) > submit). 보충으로 `calls_counted`(하네스가 예산에 세는 호출; 하네스 `records.tool_calls`와 트레이스 있는 212건 중 불일치 0), `calls_invalid`, `calls_before_edit_counted`, `calls_before_edit_file`(edit_file만)을 함께 냈다. 문턱에는 앞의 두 지표만 쓴다.

**숫자** (V4 108과제, v10=base 팔, 1회 실행; 트레이스가 없는 13분 컷 팔(base 2·v78 2)은 calls_* None):

| | 궤적/과제 | calls_total 중앙·평균·p75·p90 | calls_before_edit 중앙·평균·p75·p90 (n) |
|---|---|---|---|
| D 교사 | 593 | 35 · 34.55 · 38 · 40 | 15 · 15.04 · 17 · 19 (593) |
| D native 103 | 103 | 15 · 15.71 · 19.5 · 24.8 | 4 · 4.72 · 6 · 8 (102) |
| B v10 | 108 | 26.5 · 24.48 · 30 · 31 (106) | 9 · 10.30 · 14 · 23.7 (94) |
| A v78 | 108 | 27.5 · 25.24 · 30 · 32 (106) | 9 · 10.29 · 15.75 · 21 (90) |

- D: `calls_total ≤ 28` 교사 궤적 49/593, 그 안의 교사 편집 단계 39/672(5.8%). 보충: 예산 계상 기준(`calls_counted ≤ 28`) 73궤적·66단계, `calls_total ≤ 36` 386궤적·418단계. native 103은 98/103이 ≤28.
- B/A `ended_by`: v10 submit 60·도구 상한 36·시간 9·기타 3, v78 submit 49·도구 상한 42·시간 14·기타 3(기타 = 13분 컷 2 + 시간 표시 없이 submit도 없는 1).
- A 짝(v78 − v10, 같은 과제, 단측 부호검정 p는 "늘어난 쪽"): `calls_before_edit` 짝 83, 늘어남 34·줄어듦 40·같음 9, p 0.7920(중앙값 v10 9 / v78 8). `calls_total` 짝 105, 53·41·11, p 0.1282. 보충 `calls_counted` 짝 105, 50·27·28, p 0.0058.
- N 잡음 대조군(과거 v10 vs 이번 base, diff = base − 과거): `calls_before_edit` (실행,과제) 짝 68, 29·31·8, p 0.6506. 같은 과제가 과거 실행에 반복되므로 과제 단위(과거 실행 중앙값 vs 이번 base)도 냈다: 짝 20, 7·11·2, p 0.8811. `calls_total`은 (실행,과제) 짝 80, 41·36·3, p 0.3244.
- 참고(5): v10만 푼 8과제 중 6과제에서 v78이 예산을 다 썼다(도구 상한 3·시간 3; 같은 과제에서 v10은 0/8). 그 8과제의 `calls_before_edit`는 값이 있는 6과제 모두 v78이 **더 일찍** 편집했다(줄어듦 6, 늘어남 0).

**관찰해 둘 것 [사실]**: (1) 인자 검증 실패 호출(`Invoking edit_file() failed ...`)이 calls_total에 들어가 v10 base 팔은 과제당 평균 1.33회, v78은 0.12회다(하네스는 이를 예산에 세지 않음). 그래서 calls_total 짝(p 0.13)과 예산 계상 `calls_counted` 짝(p 0.0058)의 방향·강도가 다르다. (2) native 103은 교사보다 짧다(calls_before_edit 중앙값 4 vs 15). **[해석·추정]**: 이 숫자만으로는 v78이 편집을 늦게 시작했다는 근거가 `calls_before_edit`에서는 나오지 않는다. 예산 소진 증가는 편집 시작 시점이 아니라 편집 이후 구간에서 생긴 것일 수 있으나, 이번 확인은 그 구간을 쪼개지 않았다.

**한계**: 과거 v10 실행은 하네스·번들 버전이 조금씩 다를 수 있고 과제 26개에 8회 반복이라 독립 짝 수는 (실행,과제) 68 / 과제 20이다. results/*_local의 v10_temp10(각 2과제)은 GPU 실행이 아니라 제외했다. 13분 컷 4팔(트레이스 없음)은 호출 수를 알 수 없어 짝에서 뺐다. G1·G2·G3 판정은 하지 않았다.

## v79_lora_v7_tools30 준비 — v78 + max_tool_calls 28→30 (카드 t_9cc044d6, 2026-11-27, **Kaggle push 0·GPU 0·대회 제출 0**)

**무엇을 했나**: 가설 "도구 상한을 2회 늘리면 도구 상한 손실이 일부 줄어든다"(근거 t_582015dc: V4 108에서 v78 도구 상한에 걸린 실행 36→42, v10만 푼 8과제 중 3과제가 도구 상한)를 시험할 번들·제출 노트북만 준비했다. 제출 여부는 v78 1회차 LB(58940288)를 본 뒤 사용자가 정한다. **AGENTS §3.5 이탈**: v10 기준으로는 LoRA+eval_config 두 가지가 바뀐다(v78 기준으로는 eval_config 한 줄). 탐색용이며 사용자 override는 제출할 때 기록한다. 성능·속도 주장 없음(V4 채점·GPU 실행 안 함).

**번들** `submissions/v79_lora_v7_tools30/` = `cp -Rp submissions/v78_lora_v7` + `eval_config.yaml` 3행 `max_tool_calls: 28`→`30`. `diff -r submissions/v78_lora_v7 submissions/v79_lora_v7_tools30` 출력은 이 한 줄뿐:
```
diff -r submissions/v78_lora_v7/eval_config.yaml submissions/v79_lora_v7_tools30/eval_config.yaml
3c3
<   max_tool_calls: 28
---
>   max_tool_calls: 30
```
어댑터는 v78과 같은 sha(safetensors `2e44cfe0…`, config `9c569980…`), `.gitignore`에 `submissions/v79_lora_v7_tools30/adapters/` 추가. `submissions/v79_lora_v7_tools30.CHANGES.md` 추가.

**zip** `submissions/v79_lora_v7_tools30.zip`(`src/build_zip.py`, v78과 같은 결정적 방식): 86,316,970 B, sha256 `fb22712fc36ab93a27693e5ee2f4cf753123c2eb5a42b3cfba080f3e5a07a21b`, md5 `17a67c136be532d44ecc2696f9da2a25`. 2회 빌드 sha 같음. 회귀: v78을 같은 방식으로 다시 빌드 → `c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e`(커밋된 v78 zip과 바이트 동일). 압축 해제 108,986,785 B(< 3 GiB), 6파일, `AGENTS.md` 없음, `max_time_minutes: 8`.

**제출 노트북** `kernels/submit_v79_lora_v7_tools30/`(생성기 `src/make_submit_v79_tools30_kernel.py` = v78 생성기 복사 + 번들·id·이름·머리말 주석 변경). id `weense/gemma4-agent-submit-v79-lora-v7-tools30`, CPU·비공개·인터넷 꺼짐, competition_sources=대회, kernel_sources=`weense/gemma4-lora-v7-tpu-train`, 어댑터 sha 불일치면 RuntimeError(zip 안 씀). v78 생성기를 다시 돌려 `kernels/submit_v78_lora_v7/` 두 파일 바이트 동일(cmp). 로컬 dry-run `analysis/claude_1115/v79_notebook_dryrun.sh`(가짜 `/kaggle`): 정상 경로 2(알려진 마운트+미끼, 글롭 경로+미끼) 출력 zip sha == `fb22712f…` PASS, 어댑터 safetensors 마지막 1바이트 변조 → RuntimeError·`/kaggle/working` 비어 있음 PASS. 출력 `analysis/claude_1115/v79_notebook_dryrun_out.txt`.

**검사**: `check_bundle_h0211`(작업 폴더·zip 푼 폴더) PASS, compile_submission PASS, enable_thinking assert PASS. presubmit(`analysis/claude_1115/v79_presubmit_out.txt`): [1]번들 검사 PASS [2]zip 결정성 PASS [3]금지 파일 0건 PASS [4]오염 검사 PASS(과제 특이 토큰 0) [5]기준 대비 변경 **WARN**(기준 v78, 변경 1파일; "12h 위험 — 사용자 override 필요": max_tool_calls 30 > v10 28) [6]제출 노트북 FAIL(미push, 정상) [7]제출 가능 여부 FAIL(v78 58940288 PENDING 채점 중, 정상) [8]이전 제출과 같은 sha 없음 PASS. 테스트: `tests/v79_tools30` 8 passed(diff 한 줄, 어댑터 sha, zip 결정성·v78 회귀, v78 생성기 바이트 동일, v79 생성기·메타데이터, dry-run 정상·변조), 기존 `tests/v4sub_v78` 66 passed.

**시간 위험 메모 [추정, 모형]**: v78 V4 108 시간비(평균의 비) 1.114(t_4dd14372, 측정). `budget_relief_model.py`(원본 미수정, 복사본에서 CONFIGS만 (8,30)·(8,34)로 바꿈, 8/34 행은 커밋된 출력과 같음) 5)절: 8분/30회는 8분/28회 대비 120과제 총시간 V4 혼합 8.93→9.07 h(×1.016), 혼합 A·B·C ×1.020·×1.023·×1.022(최대 ×1.023), 8분 기준이 보여야 할 상한(11.5 h 목표) 11.25 h. v78 시간비에 곱하면 1.114×1.016≈1.132(V4 혼합) ~ 1.114×1.023≈1.140(최대). 한계: 모형은 28회/8분 번들의 실행(v78 아님)으로 만든 계획 모형이고, v78은 도구 상한에 걸리는 실행이 더 많아(42 vs 36) 추가 2회가 실제로 쓰일 확률이 모형 가정보다 클 수 있다(과소추정 가능). 런타임 게이트(§1-6, ≤1.10×v10)는 v78 자체가 이미 1.114로 미통과. 출력 `analysis/claude_1115/v79_time_risk_out.txt`.

## 단독 팔 V4 108 커널 준비 — v69 · v46 · v12 (카드 t_83f4519f, 2026-11-27, **Kaggle push 0·GPU 0·대회 제출 0**)

**무엇을 했나**: 이미 LB 에 낸 후보 3개를 **그 후보의 팔만** V4 108과제로 돌려 기존 v10 기록(`results/v4full_v78/v4_grade_base.jsonl`, 커밋 56502b2, 44/108)과 과제별로 짝짓는 커널·집계·절차서를 준비했다. 서로 다른 실행끼리 짝을 짓는 근거는 v10 대 v10 따로 돌려도 갈린 비율 4.9%(206쌍 중 10쌍). 돌리는 것·판정은 이 카드의 일이 아니다.

**변경 파일**: `src/v4one/kernel_template.py`(신규, 단독 팔 템플릿 = `src/v4sub_v78/kernel_template.py` 에서 v78 zip·어댑터·조작 확인·두 번째 팔을 뺀 것), `src/make_v4sub_v78_kernel.py`(`ONE_SETS` + `--set v69one|v46one|v12one|one`; `--set all` 은 sub+full 그대로), `analysis/v4sub_v78_summary.py`(`--candidate v69|v46|v12`, `--base-kernels`, `--grade-cand`; 후보 팔만 채점), `analysis/v4one/{runbook.md,quota_estimate.py}`, `tests/v4one/test_v4one.py`, 새 커널 `kernels/v4one_{v69,v46,v12}_{k1,k2}/`(6개).

**커널 사양(사전 등록, 변경 없음)**: 팔 하나, 번들 텍스트를 내장하고 서버 전에 결정적 zip sha 확인(틀리면 `ABORT B`). 어댑터 조작 확인 대신 `served ids` 음성 확인(`main_lora`·`lora` 가 보이거나 `/models` 를 못 읽으면 하네스 전에 정지). v46·v12(8분 번들): 과제 13분·하네스 315분·TOTAL 350분(단계 한도 합 340). v69(10분 번들): 과제 15분·하네스 360분·TOTAL 400분(합 385). 고정 sha: v69 `238f83bc…af01`, v46 `bc0237f3…b311`, v12 `f027ff6e…1597`(전체값은 `analysis/v4one/runbook.md`) = `submissions/*.zip` 실측과 같음(결정적 재빌드도 같음). metadata: 비공개·인터넷 꺼짐·GPU·NvidiaL4, 모델·wheelhouse·docker 이미지는 v4full_v78 커널과 같고 `kernel_sources` 는 비어 있다.

**집계 `--candidate`**: 판정 규칙·출력 형식은 그대로(v78 자리에 후보 이름). 후보 팔만 채점(`--run-grade`, v10 은 기존 파일을 읽기만). 추가 미검증 조건 1개를 카드대로 넣었다: 하네스 오류(두 팔 합계 = `status=exception` + 채점기 `harness_error`/채점 행 없음) ≥ 10. 기본 모드(v78 대 v10)는 바뀌지 않았다: 실제 108 실행 데이터로 다시 집계한 보고서가 커밋된 `results/v4full_v78/summary_stdout.txt` 와 diff 0줄(테스트로 고정).

**검증 (CPU만)**
- 생성 2회: 새 커널 6개 py·metadata 모두 sha 동일. 기존 커널 4개(v4sub_v78_k1/k2, v4full_v78_k1/k2) py+metadata 8파일 재생성 바이트 동일.
- 과제: 6개 커널 모두 k1 = `v4full_pick` 0~53, k2 = 54~107, 합 108 = `data/valset/valset_v4.txt`, 겹침 0.
- DRYRUN(가상 시계): 6개 모두 exit 0·records 54행·served ids `["fake-base"]`. 가드(agent ×1.9): 6개에서 `skipped_time_guard` 발생, 뒤쪽에만, TOTAL 안(v46·v12 ≤350분, v69 ≤400분). 과제 상한 컷: v46·v12 780 s, v69 900 s. 번들 1바이트 변조 **ABORT B 6/6**(서버 단계·harness 폴더 없음). 서버에 어댑터 id 가 보이는 경우 6/6 하네스 전에 정지.
- 집계 end-to-end(가짜 채점): 후보만 푼 4·v10만 푼 0 → PASS(3후보 모두), 반대 → HARM, 완료된 짝 80 → 미검증, 하네스 오류 10 → 미검증(9 → PASS), 번들 sha 틀림·어댑터 id → 미검증, 다른 후보 출력·64과제·커널 1개 → 종료 코드 2.
- 테스트: `bash tests/run_tests.sh tests/v4one tests/v4sub_v78 tests/v4full -q` → **128 passed**(새 48 + 기존 80, 2분 14초).

**쿼터 추정 [추정]**(`python3 analysis/v4one/quota_estimate.py`; 근거 v10 실측 과제 시간 합 k1 255.3분·k2 238.6분, 서버 기동 6.4·3.3분; v69 는 10/8 배율 가정): 커널 벽시계 전형 v69 335.6·311.6분, v46·v12 271.8·251.9분. 6개 합 벽시계 전형 1695분(28.2 h), 상한(단계 한도 합) 2130분(35.5 h) → L4×4 2배 차감 쿼터 전형 56.5 h·상한 71.0 h. 후보별 쿼터 전형 v69 21.6 h, v46 17.5 h, v12 17.5 h. **세 후보를 모두 돌리면 한 주 쿼터를 넘을 가능성이 크다**; 남은 주간 쿼터는 모른다(사용자 확인). v69 는 전형 약 319분을 하네스 한도 360분 안에 쓰므로 v10 보다 1.4배 이상 느리면 뒤쪽 과제가 건너뛰어진다.

**한계**: 어댑터·kernel_sources 가 없는 새 템플릿이라 실제 vLLM 서버에서의 `/models` 응답 모양은 이 카드에서 확인하지 못했다(DRYRUN 은 가짜 응답). 응답에 모델 id 하나만 있으면 통과한다. 런타임 관문(AGENTS §1-6)은 같은 실행의 v10 팔이 없어 측정할 수 없다. 결정 연결(v69/v46 PASS → v12 자리 교체 상의, v12 HARM → v69 r1 또는 v9, 그 밖 → v10+v12 유지)은 reviewer·사용자 몫.

## 같은 커널 A/B 준비 — v12_noscratch 대 v10_temp10, V4 108과제 (카드 t_149d4ef8, 2026-11-27, **Kaggle push 0·GPU 0·대회 제출 0**)

**무엇을 했나**: 두 팔(v10, v12)을 같은 커널 쌍에서 번갈아 돌리는 GPU 커널 2개와 집계 `--ab-arm`, 절차서를 만들었다. 단독 팔 설계(t_83f4519f)는 11/26 v10 기록 하나를 모든 후보에 다시 쓰므로 기준 실행 하나의 운과 날짜·호스트 차이가 판정에 섞인다. 같은 커널 교차는 v78 판정(t_4dd14372)과 같은 방식이다. 돌리는 것·판정은 이 카드의 일이 아니다(push 는 사용자가 11/28 09:00 이후 결정).

**변경 파일**: `src/v4ab12/kernel_template.py`(신규; `src/v4sub_v78/kernel_template.py` 에서 v78 zip 찾기·어댑터 부착 확인을 빼고 두 번째 팔을 v12 텍스트 내장 번들로, 두 서버 모두 서버 명령 LoRA 플래그 없음 + served ids 음성 확인을 넣은 것), `src/make_v4sub_v78_kernel.py`(`AB12` + `--set ab12`; `--set all`·`one` 출력은 그대로), `analysis/v4sub_v78_summary.py`(`--ab-arm v12`, 후보 팔 이름만 인자; 판정 규칙·출력 형식 그대로, 하네스 오류 ≥ 10 미검증 추가, 참고 두 줄), `analysis/v4ab12/{runbook.md,quota_estimate_ab12.py}`, `tests/v4ab12/test_v4ab12.py`, `kernels/v4ab12_k1`·`k2`.

**커널 사양(사전 등록, `full` 과 같음)**: 과제 V4 108, `v4full_pick` 순서, k1 = 0~53(팔 v10 → v12), k2 = 54~107(v12 → v10), 겹침 0. 한도 과제 13분·하네스 팔당 315분·TOTAL 690분(단계 한도 합 670). 고정 sha: v10 `b217467b…`, v12 `f027ff6e…` = `submissions/*.zip` 실측; 커널이 서버 전에 결정적 zip 재구성으로 확인(틀리면 `ABORT B`). 비공개, 인터넷 꺼짐, NvidiaL4, 모델·wheelhouse 소스는 v4full_v78 과 같음, `kernel_sources` 비어 있음. 생성 sha: k1 py `e917b8ed…`, k2 py `3837120a…`(전체값은 `analysis/v4ab12/runbook.md`).

**검증 (CPU만)**
- 생성 2회: 새 커널 2개 py·metadata sha 동일. 기존 커널 10개(v4sub_v78 2, v4full_v78 2, v4one 6) 재생성 py+metadata 20파일 바이트 동일(테스트).
- 과제 108 = `v4full_pick.py` 출력, k1 54 + k2 54, 겹침 0. 과제별 팔 순서 슬롯이 `full` 과 같음(테스트).
- DRYRUN(가상 시계, agent ×0.8): 2개 모두 exit 0, records 108행(팔당 54), 경과 약 504분 < 690. 가드(×1.9): `skipped_time_guard` 가 팔 뒤쪽에만, TOTAL 안. 과제 상한 컷 780 s. 번들 1바이트 변조(v10·v12 텍스트 × k1·k2) ABORT B 4/4. 서버 명령에 `--enable-lora` 를 넣으면 ABORT C 2/2. served ids 에 어댑터가 보이면(양쪽 / v10만 / v12만 × k1·k2) 그 팔 하네스 전에 정지.
- 집계(가짜 채점): v12만 푼 4·v10만 푼 0 → PASS, 반대 → HARM, 짝 80 → 미검증(81 → PASS), 하네스 오류 10 → 미검증(9 → PASS), 번들 sha·어댑터 id·요약 없음 → 미검증, 다른 후보 요약·64과제·커널 1개·`--candidate` 동시·모르는 팔 → 종료 코드 2. 기본 모드 보고서는 실제 108 실행 데이터로 diff 0줄(기존 테스트 유지).
- 테스트: `bash tests/run_tests.sh tests/v4ab12 tests/v4one tests/v4sub_v78 tests/v4full -q` → **167 passed**(새 39 + 기존 128).

**쿼터 추정 [추정]**(`python3 analysis/v4ab12/quota_estimate_ab12.py`): 근거 v10 팔 실측 과제 시간 합 k1 255.3분·k2 238.6분, 서버 기동 6.4·3.3분. 벽시계 전형(v12 = v10 시간) k1 533.5분(8.9 h)·k2 493.8분(8.2 h), 합 17.1 h → 2배 차감 쿼터 34.2 h(v12 가 1.10배면 35.9 h). 상한(단계 한도 합) 22.3 h → 쿼터 44.7 h. 참고: v4full_v78 실제 경과 9.57 h·9.04 h(쿼터 37.2 h). 주간 쿼터 30 h(11/28 09:00 KST 초기화)를 어느 쪽으로도 넘는다; 사용자가 초과를 감수하기로 했다(11/26).

**한계**: 실제 vLLM 서버의 `/models` 응답 모양은 이 카드에서 확인하지 못했다(DRYRUN 은 가짜 응답; v4one 과 같은 한계). 생성 속도(완성 토큰/초)는 trace 의 completion_tokens 합 ÷ 에이전트 시간이라 도구 실행 시간이 분모에 들어간다(참고값). 결정 연결(v12 HARM → 최종 2번째 자리 상의, 그 밖 v10 + v12 유지)은 reviewer·사용자 몫.

## v4ab12 같은 커널 A/B 결과 — v12_noscratch 대 v10_temp10, V4 108과제 (카드 t_ca25c156, 2026-11-28, 커널 push는 t_149d4ef8 이후 사용자 승인 1회씩, **대회 제출 0·재push 0**)

**측정 조건(AGENTS §4)**: 번들 base = `submissions/v10_temp10.zip` sha256 `b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08`, v12 = `submissions/v12_noscratch.zip` `f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597`(두 커널 요약 json `bundle_sha256` 일치). 검증 세트 V4 n=108(`data/valset/valset_v4.txt`, fastapi 60·rich 45·requests 2·httpx 1). 생성 환경 Kaggle L4×4, `gemma-4-31b-it-qat-w4a16-ct`, vLLM, 어댑터 없음. 예산: 과제 13분·하네스 팔당 315분·TOTAL 690분, sampling은 각 번들의 기본값(커널에서 바꾸지 않음). 커널 2개(`weense/gemma4-v4ab12-k1` 과제 0~53 v10→v12 순, `-k2` 54~107 v12→v10 순) **1회차**, push 2026-11-28 09:08 KST(커널 커밋 d5b7c5e). 커널 경과: k1 32147.6 s(8.93 h), k2 29135.1 s(8.09 h). 채점: 로컬 Docker linux/amd64, `src/grade_patches_v3.py --v4-envs configs/valset_v4_envs.json`(커널의 `resolved`는 쓰지 않음). 집계: `analysis/v4sub_v78_summary.py --ab-arm v12 --k1 data/v4ab12/k1 --k2 data/v4ab12/k2 --n-tasks 108 --run-grade`(종료 코드 0).

**무결성(미검증 사유 없음)**: KERNEL_STATUS `OK` 2/2, harness_records 108+108=216(`bundle` base 108·v12 108), `stop_why` null·`adapter_free` true·`within_total_limit` true 2/2, run_meta `final` completed·B_integrity·S_served_ids_base·S_served_ids_v12 모두 true·C_plan.problems `[]` 2/2.

**결과(판정 = 차이 없음)**: 완료된 짝 108(제외 0). v10 **41/108**(fastapi 24/60, rich 14/45, requests 2/2, httpx 1/1), v12 **45/108**(fastapi 26/60, rich 16/45, requests 2/2, httpx 1/1). W(v12만 해결) 6 / L(v10만 해결) 2 / 둘 다 39 / 둘 다 못 품 61, Δ +4, 단측 정확 부호검정 p(v12 우세) = 0.1445 (v10 우세 0.9648). 저장소별 W/L: fastapi 3/1, rich 3/1, requests 0/0, httpx 0/0. 사전 등록 규칙(PASS: Δ ≥ +3 이고 p < 0.10)에서 **p가 기준 미달이라 PASS가 아니다**. HARM도 아니다. "차이 없음"은 검출 한계 밖(미검증)이지 효과 없음이 아니다. 하네스 오류(두 팔 합계) 0.

**실패 분류(AGENTS §4, 두 팔 나란히)**

| 분류 | v10 | v12 |
|---|---|---|
| 빈 패치 | 0 | 0 |
| 패치 적용 실패 | 0 | 0 |
| 테스트 실패 | 21 | 30 |
| 시간·예산 초과 | 46 | 31 |
| 도구 루프·형식 오류 | 0 | 2 |
| 미실행(skipped_time_guard) | 0 | 0 |
| 채점 불가(harness_error/행 없음) | 0 | 0 |

(해결하지 못한 과제 v10 67 + v12 63 = 합 130; 과제별 로그 경로는 `results/v4ab12/summary_stdout.txt` 표.) 패치 파일이 없는 과제는 두 팔 모두 15(빈 패치 done 14 + 과제 13분 컷 1)라 채점 행이 팔당 93이고, 이 15는 미해결로 센 값이다(집계기의 분류 표에서 '빈 패치' 항목은 0이며, 이 15가 어느 항목으로 들어갔는지는 확인하지 않았다). [참고] 도구 상한 도달: v10 46, v12 28. 시간 상한 도달 두 팔 7, 과제 13분 컷 두 팔 1.

**[참고·판정 무관]** 팔별 생성 속도(완성 토큰/초, trace completion_tokens 합 ÷ agent_wall_s 중앙값, 도구 실행 시간 포함): v10 29.60, v12 29.72, 비 1.004. 과제당 평균 에이전트 시간(status=done, n=107): v10 263.0 s, v12 264.6 s, **비 1.006**(AGENTS §1-6 런타임 관문 ≤ 1.10 이내). 쿼터 추정 2 × 커널 경과 합 = 34.05 h(추정, 화면 값 아님).

**v10 대 v10 날짜 간 잡음 [참고·판정 무관]**(reviewer 11/27 사전 등록; 같은 번들 b217467b, 11/26 `results/v4full_v78` 대 11/28 이번 base 팔; 채점 행 없음·harness_error는 미해결): 11/26 44/108(행 96, 행 없음 12), 11/28 41/108(행 93, 행 없음 15), harness_error 행 0/0. 11/26만 해결 a=6, 11/28만 해결 b=3, 둘 다 해결 38, 둘 다 미해결 61, **갈린 수 a+b = 9**(fastapi 5: a3 b2, rich 4: a3 b1, requests·httpx 0). 갈린 과제: a = fastapi_14419, fastapi_5624, fastapi_9425, rich_3454, rich_3506, rich_3777 / b = fastapi_14482, fastapi_14485, rich_3180. 표 `results/v4ab12/v10_vs_v10_1126_1128.md`, 스크립트 `analysis/v4ab12/v10_vs_v10.py`. [해석] 같은 번들 두 날짜에서 9과제(8.3%)가 갈렸으므로, 이번 A/B의 W+L = 8(7.4%)은 날짜 간 잡음과 비슷한 크기다.

**파일**: 판정 `results/v4ab12/summary.json`·`summary_stdout.txt`, 팔별 채점 `results/v4ab12/v4_grade_base.jsonl`·`v4_grade_v12.jsonl`(각 93행), 채점 로그 `results/v4ab12/v4_grade_{base,v12}.logs/`, 받은 커널 출력 `data/v4ab12/{k1,k2}/`(git 제외). LB 제출 id 없음(제출하지 않음).

**결정 연결(runbook §4)**: v12가 HARM이 아니므로 v10 + v12 유지. 최종 선택은 사용자.
