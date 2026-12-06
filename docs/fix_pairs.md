# C1 수정 단계 데이터: SWE-rebench 이슈–패치 쌍 (카드 t_19c0065f)

CPU·로컬 Docker 전용. GPU 0, 학습 없음. 입력은 사람이 쓴 이슈와 PR 패치뿐이고 모델이 만든 텍스트는 없다.
산출물은 `results/c1/`(git 제외), 외부 데이터는 `data/external/swe_rebench/`(git 제외). 이 문서가 요약이다.

## 방식
1. `src/sft/fix_pairs_select.py select` — SWE-rebench test 메타데이터(parquet 2개, 210 MB)에서 아래 필터로 고른다. 고정 seed 20261006. 목록 `analysis/c1_fix_pairs/{selection.json,selected_train.txt,selected_eval.txt,license_map.json}`.
2. `... fetch` — GitHub raw에서 패치가 건드린 파일의 수정 전 내용만 받는다(초당 1건 이하, 429면 Retry-After 또는 30분 대기 후 재개, 그 외 실패 3회, 상한 2 GiB·4시간). clone 없음.
3. `... build` — 과제마다 그 파일들만 원래 경로로 넣고 `git init` + 커밋, `<instance_id>.tgz`(`./` 접두, macOS AppleDouble 제외)로 묶어 `data/external/swe_rebench/snapshots/`에 둔다. `tasks_{train,eval}.jsonl`의 `hints_text`는 항상 `""`.
4. `src/sft/gold_traj.py --variant coder_only`(카드 B 그대로, 수정 없음)를 `KAGGLE_SANDBOX_DIR=.../data/raw/sandbox`로 실행. 하네스 실제 도구 + 정책 함수 + 새 컨테이너 재실행 검증. 입력 형식만 SWE-rebench. 후보 위치 = 정답 hunk + 같은 파일의 다른 함수 0~2개(미끼), 프롬프트는 v5 coder system.md.
5. `src/sft/c1_finalize.py` — 기존 `trace_to_sft.py`(수정 없음)로 train/eval 각각 변환, 표본별 매니페스트(`c1_manifest.jsonl`: source_dataset, row_id, repo, repo_license, generator) 작성, 독립 오염 검사 `analysis/c1_contamination_check.py` 실행.
6. `analysis/c1_stats.py` — 이 문서의 수치.

## 필터 단계별 남은 수 (nebius/SWE-rebench test 21,336행)
| 단계 | 남은 수 |
|---|---|
| 전체 | 21,336 |
| 허용 라이선스 화이트리스트 | 18,896 |
| 대회 저장소 제외(84행 제거) | 18,812 |
| 패치 파싱 가능(삭제·이름 변경·모드·바이너리 없음) | 15,301 |
| 파일 생성 없음 | 15,292 |
| 모든 변경 파일이 `.py` (Python) | 8,776 |
| 테스트가 아닌 `.py` 1~2개 | 6,741 |
| 헝크 3개 이하 | 4,792 |
| 이슈 본문 있음·instance 유일 | 4,792 |
| 저장소당 최대 10쌍(1,557개 저장소) | 3,799 |
| 평가용 분리(81개 저장소) | 207 |
| 학습 풀(1,476개 저장소) | 3,592 |
| 학습 추출(상한 1000−평가) | 793 |
| **최종 선택 = 학습 793 + 평가 207** | **1,000** |

- 라이선스 행 수 18,896은 reviewer 재계산 18,845(대회 저장소 제외 기준)와 비교해야 한다. 같은 기준으로 대회 저장소 제외 후는 18,812이다(차이 33행, −0.18%, ±1% 안). 차이 원인은 확인하지 못했다(허용 목록 표기 변형을 내가 정한 것과 reviewer가 센 것의 경계로 보이나 미확인). 화이트리스트에서 `BSD`·`BSD License`(1,288행)는 제외했다.
- 대회 저장소 제외 84행(허용 라이선스 통과분): `encode/httpx` 62행이 진짜 대회 저장소다. 나머지 22행(`ewels/rich-click`, `requests/requests-kerberos`, `mozilla-services/requests-hawk`, `requests/requests-oauthlib` 등 12개 저장소)은 대회 저장소가 아니지만 instance_id 접두 판정(`__rich-`, `__requests-`, `__fastapi-`)이 지시대로 소문자 부분 일치라 함께 빠졌다(과잉 제외, 안전한 쪽).
- 패치 파싱 불가 3,511행은 전부 파일 삭제·이름 변경·모드 변경 등(`gold_traj.parse_patch`의 `gold_patch_unsupported`).
- 허용 라이선스 선택 결과: MIT 468 / Apache-2.0 283 / BSD-3-Clause 218 / BSD-2-Clause 26 / ISC 5(1,000쌍 중, 평가 포함).
- "한 번에 몇 쌍": 저장소 단위로 평가용 81개 저장소 207쌍을 먼저 떼고(저장소를 섞은 뒤 200 이상이 될 때까지, 300 초과 안 함), 나머지에서 793쌍을 고정 seed로 뽑았다.

## 원본 파일 조회 (GitHub raw)
| | |
|---|---|
| 요청 수(파일 단위) | 1,162 |
| 성공(200) | 1,158 |
| 404 | 4 (0.34%) — NREL/hescore-hpxml ×2, pennsignals/dsdk, polygraph-python/polygraph (오래된 저장소 삭제·이름 변경 추정) |
| 429 | 0 (대기 없음) |
| 받은 용량 | 28,800,278 B (27.5 MiB), 상한 2 GiB의 1.3% |
| 걸린 시간 | 1,298 s (21.6분), 상한 4시간 |
- 404가 난 4개 과제는 스냅샷을 만들 수 없어 빠졌다(1,000 → 996). 요청 로그 `data/external/swe_rebench/fetch_log.jsonl`.

## 생성 결과 (coder_only, 이미지 swebench-sandbox:latest linux/amd64, 휠 wheels_v2 138개, 동시 4)
| | 학습용 | 평가용 |
|---|---|---|
| 입력 과제 | 790 | 206 |
| 생성 성공(diff == 정답 패치, 새 컨테이너 재실행 통과) | **790/790** | **206/206** |
| 실패 사유 | 없음 | 없음 |
| 재실행 시 도구 출력 문자열까지 동일 | 790/790 | 206/206 |
| 도구 호출 수 최소 / 중앙값 / 최대 | 3 / 5 / 9 | 3 / 5 / 9 |
| 저장소 수 | 564 | 80 |
| 학습↔평가 저장소 겹침 | 0 | |
| 과제별 시간 합(초) | 17,116 | 4,534 |
- 시험 실행(실행 조건 (e)): 처음 3과제를 같은 조건으로 돌려 **3/3 resolved**를 확인한 뒤 전체를 돌렸다.
- 카드 B(회수율 64/82)와 달리 실패가 0인 이유는 이 필터가 헝크 3개 이하·테스트 아닌 .py 2개 이하로 호출 수 12 상한 안에 들어오는 과제만 남겼기 때문이다. "정답을 알고 만든 쉬운 과제"라는 선택 편향이다.
- 사용자 프롬프트 디렉터리 트리 줄 수(헤더 제외, 3단계 `find`): 학습 최소 7 / 중앙값 9 / 최대 12, 평가 7 / 9 / 11. 카드 B는 121줄이었다. 이유: 외부 저장소 스냅샷에는 패치가 건드린 파일만 들어 있다. **구조적 차이이고 합격 조건이 아니다**. 실제 대회 과제의 트리는 훨씬 크므로, 이 데이터로 학습하면 "작은 트리"에서의 행동에 치우친다.

## 오염 검사
`trace_to_sft.py`는 `<owner>__<repo>-<N>` 형식 id를 풀지 못해(`split_instance_id` → `(id, None)`) C1에서는 **`excluded_v2_overlap`이 증거가 되지 않는다**. 이 한계는 `trace_to_sft.py`를 고치지 않고 둔다. 대신 최종 산출물에 독립 스크립트 `analysis/c1_contamination_check.py`를 쓴다(out.jsonl과 manifest의 instance_id·repo 전부).

| 검사 | 학습(790) | 평가(206) |
|---|---|---|
| 대회 저장소 이름 끝 일치(옛 소유자명 포함) | 0 | 0 |
| instance_id 접두 일치 | 0 | 0 |
| V2 47개와 같은 저장소+번호 | 0 | 0 |
| `## Hints:` 문자열 | 0 | 0 |
- `trace_to_sft.py`: 학습·평가 모두 exit 0, `excluded_v2_overlap` 0(참고용, 위 이유로 증거 아님), 제외 사유 전부 0. 출력 줄 수 학습 790, 평가 206.
- 학습·평가 out.jsonl sha256: 학습 `c0c7b648e246db161e004d8194e385694815d3fcdf037f8ae2e55eedffbaa686`, 평가 `d8d4deb672be549df0447a4c6fcfe22c32f0317f4b67ad8431b0025a2f9d7fbc`.
- 학습 out.jsonl에서 `/._` 문자열 1건은 이슈 본문 속 macOS 경로(`/Volumes/.../._2017….nwb`)로 tar 부산물이 아니다.

## 처음 실행에서 찾아 고친 것
첫 생성 때 스냅샷 tgz에 macOS tar가 넣은 `._*`(AppleDouble) 파일이 섞여 프롬프트 트리에 `./._.git`, `./._aiofiles` 같은 줄이 들어갔다(트리 줄 수 10~20). `COPYFILE_DISABLE=1`로 묶고 `._` 항목이 있으면 assert로 중단하도록 고친 뒤 스냅샷부터 전부 다시 만들고 다시 생성했다(위 수치는 재생성 후).

## 한계
- **사람이 쓴 패치 + 정답 위치 입력**: 시행착오가 없다(카드 B와 같음). 첫 편집은 정답 패치 문자열에서 나온다.
- **테스트 실행 단계 없음**, 정답성은 "diff가 정답 패치와 같다"일 뿐이다.
- **스냅샷은 패치 대상 파일만 있다.** 저장소 전체 문맥·테스트·설정이 없어, 모델이 "다른 파일을 열어 본다"는 행동을 배울 수 없다.
- **Python 판정**은 정답 패치의 변경 파일 확장자(`.py`)로 했다(V1에 language 열 없음).
- **선택 편향**: 작은 패치(헝크 ≤3, 파일 ≤2)만 있다. 저장소당 최대 10쌍이라 대형 인기 저장소의 비중이 낮다.
- **헝크 수 필터 근거**는 카드 B의 호출 수 상한(12)이며 스윕으로 정한 값이 아니다(AGENTS C3: 튜닝 근거 없음).
- `hints_text`는 대회 tasks.jsonl과 같이 빈 문자열로 고정(프롬프트에 Hints 절 없음).
- 기본 모델 대비 학습 효과는 이 문서에서 측정하지 않았다. 판단은 오프라인 평가(평가용 206쌍으로 파싱 성공률·`old_string` 적용률·`difflib` 유사도)와 LB로 한다.
- 이 데이터에 실제 대회 4개 저장소 행은 없다. 숨은 테스트 저장소와의 겹침 여부는 알 수 없다(비공개 저장소).

## 재현
```
cd ~/kaggle/gemma4-agent
export KAGGLE_SANDBOX_DIR=$PWD/data/raw/sandbox
# data/external/swe_rebench/test_{0,1}.parquet = https://huggingface.co/api/datasets/nebius/SWE-rebench/parquet/default/test/{0,1}.parquet
/opt/anaconda3/bin/python src/sft/fix_pairs_select.py select
/opt/anaconda3/bin/python src/sft/fix_pairs_select.py fetch
/opt/anaconda3/bin/python src/sft/fix_pairs_select.py build
for s in train eval; do .venv/bin/python src/sft/gold_traj.py --tasks-jsonl data/external/swe_rebench/tasks_$s.jsonl \
  --snapshots-dir data/external/swe_rebench/snapshots/ --out-dir results/c1/$s --variant coder_only --fresh --concurrency 4; done
/opt/anaconda3/bin/python src/sft/c1_finalize.py
/opt/anaconda3/bin/python analysis/c1_stats.py
```
