# 정답 패치 기반 합성 궤적 생성기 (gold_traj, 카드 B)

`src/sft/gold_traj.py` — CPU·로컬 Docker 전용. GPU 0, 모델·학습 없음, 외부 데이터 없음. 결과는 `results/gold_traj/`(git 제외)에 있고 이 문서가 요약이다.

## 방식
- 입력: `tasks.jsonl` 형식(`instance_id, repo, base_commit, problem_statement, patch`, 선택 `hints_text`). 스냅샷은 swegemma 규칙(`resolve_task_snapshot_paths`)으로 찾는다. 저장소 이름은 코드에 없다(출력 폴더 이름만 `repo.split("/")[-1].lower()`). SWE-rebench 과제도 같은 형식이면 들어간다.
- **V2 47과제는 입력 단계에서 제거**한다(`load_tasks`, 테스트 있음). 변환은 기존 `trace_to_sft.py`(오염 검사 포함)를 그대로 쓴다.
- 도구는 **swegemma 하네스의 실제 함수**(`SwegemmaContext.create_tools()`의 `run_command / read_file / edit_file / write_file / submit_patch`)를 실제 `swebench-sandbox:latest` 컨테이너(V2 채점과 같은 이미지·휠 `wheels_v2`·`control_grade.py`와 같은 휠별 tempdir, 네트워크 none, 4GB, 2CPU)에서 실행한다. 컨테이너 준비는 `agent_runner`와 같은 순서(휠 → 스냅샷 → git exclude → editable → 테스트 의존성 → test config → baseline 커밋). 도구 출력은 기록 그대로 trace에 들어간다.
- 순서(`policy(state) -> next_action`, 순수 함수. state = 메시지·도구 결과·작업 폴더·정답 패치):
  1. `run_command("git grep -n <식별자>")` 1~2회 (full 변형만)
  2. `read_file` — 고칠 파일의 hunk마다 ±20줄 창(가까운 창은 합치되 하네스 한도 150줄/10,000자 이내)
  3. `edit_file` hunk당 1회 — old_string = 바뀌는 줄, 필요하면 hunk 경계 안에서 문맥 줄을 늘려 파일에서 유일하게 만든다. 새 파일은 `write_file`. 하네스 매칭(exact→flexible)이 실패하면 그 과제는 실패로 기록하고 끝낸다(꼼수 없음).
  4. `submit_patch`
- 테스트 실행 단계는 넣지 않았다(trace에 pytest 호출·실패 출력 0).
- 식별자 규칙(trace meta `locate_rules`): 이슈 본문에 나오는 단어 중 정답 패치가 고치는 파일에도 있는 것(점수: hunk 주변 코드에 등장 > 코드형 이름(snake/Camel) > 백틱·호출 형태 > 빈도). 첫 grep 출력에 고칠 첫 파일이 안 나오면 같은 규칙으로 두 번째 식별자 grep. 이슈 본문에서 못 찾으면 hunk 헤더의 함수·클래스 이름, 그것도 없으면 hunk를 감싸는 심볼. 사용 횟수(full 63건): issue_identifier 53, 두 번째 grep 13, hunk_header_symbol 10.
- assistant 본문: 도구 호출 턴은 빈 문자열, 마지막 턴만 고정 문장 `The fix is applied and submitted.` 생각(thoughts) 없음(기준 번들 v5와 같이 생각 OFF).
- system·user 메시지: user = 하네스 `build_agent_prompt` 출력(V5 eval_config 예산 5분·60호출·100턴 표시, 워크스페이스 트리 포함, 그래프 도구 안내 없음). system = full은 고정 한 줄(`generic_v1`), coder_only는 v5 `prompts/system.md`(sha 앞 12자가 trace meta에 기록)를 v5 SequentialAgent처럼 채움.
- 출력(하네스 결과 폴더 형식): `results/gold_traj/<full|coder_only>/<저장소>/{task_results.jsonl, traces/trace_<id>.json}` + `summary.json` + `_records/<id>.json`. trace `extra`에 `synthetic: gold_patch`, `variant`, 사용 규칙, 도구 호출 수, 생성기·정답 패치·diff의 sha256, 검증 결과.
- **resolved = 합격**: (1) `submit_patch`가 뽑은 diff가 (2) 새 스냅샷에 정답 패치를 `apply_patch_in_container`로 적용하고 같은 `git diff --binary _swegemma_baseline` 명령으로 뽑은 diff와 **바이트 단위로 같다**(공백 정규화 없음). (3) 기록한 도구 호출을 **다시 새 컨테이너에서 처음부터 재실행**해도 같은 diff가 나온다. 하나라도 다르면 `diff_mismatch`/`replay_mismatch`로 버리고 trace를 쓰지 않는다. 통과한 trace만 저장된다.

## 변형
- `--variant full`: 위 4단계 전체. 정책이 위치(정답 파일·hunk)를 식별자 grep으로 찾는 척 한다.
- `--variant coder_only`(reviewer-bot 추가 지시): 위치를 **입력**으로 받는다 — 정답 hunk 위치 + 같은 파일의 다른 함수 0~2개(고정 seed 0, `random.Random("gold_traj/1:0:<id>")`)를 섞은 목록(v5 explore 단계 산출물처럼 system 프롬프트의 plan 칸에 들어감). 궤적은 grep 없이 `read_file`(목록의 모든 위치, 미끼 포함) → `edit_file` → `submit_patch`. 출력 폴더는 `results/gold_traj/coder_only/`, trace meta `variant: coder_only`.
- 둘 다 같은 82과제·같은 합격 조건.

## 결과 (2026-10-06, 82과제 = 공개 129 − V2 47, 동시 4, 이미지 swebench-sandbox:latest linux/amd64, 휠 wheels_v2 138개)
입력 82과제 구성: fastapi 58 / requests 13 / rich 10 / httpx 1. V2와 겹침 0(입력에서 제거).

| | full | coder_only |
|---|---|---|
| 생성 성공(diff==정답, 새 컨테이너 재실행 통과) | **63/82** | **64/82** |
| 실패 | 19 | 18 |
| fastapi | 45/58 | 45/58 |
| requests | 11/13 | 12/13 |
| rich | 7/10 | 7/10 |
| httpx | 0/1 | 0/1 |
| 도구 호출 수(성공 궤적) 최소 / 중앙값 / 최대 | 4 / 4 / 12 | 3 / 4 / 12 |
| 재실행 시 도구 출력 문자열까지 동일 | 63/63 | 64/64 |
| diff_mismatch / replay_mismatch | 0 / 0 | 0 / 0 |

완료 기준 1은 **미달**(63 < 65, 기준은 바꾸지 않음). 실패 사유 분포:

| 사유 | full | coder_only | 뜻 |
|---|---|---|---|
| too_many_tool_calls | 18 | 18 | 기준 2(≤12호출)를 지키려고 계획 단계에서 포기. hunk 수·파일 수가 많은 과제(필요 호출 13~153) |
| no_identifier | 1 (requests_6592) | 0 | 이슈 본문 식별자도 hunk 헤더 심볼도 없음(status code 딕셔너리 수정). coder_only는 위치를 입력으로 받아 성공 |
| 편집 매칭 실패·샌드박스 오류·정답 패치 불일치·지원 불가 형식 | 0 | 0 | 이번 82과제에서는 발생 안 함(테스트로는 분류 동작 확인) |

실패 과제 id(too_many_tool_calls, 두 변형 공통 18개): fastapi_13786, 14099, 14186, 14262, 14306, 14371, 14419, 14459, 14605, 14609, 14978, 15030, 15745, httpx_3672, requests_7505, rich_3486, 3782, 4070. full은 여기에 requests_6592(no_identifier)가 더해져 19개. 상세는 `results/gold_traj/<변형>/summary.json`.

다른 지표:
- `trace_to_sft.py` 변환(두 변형 각각 results 폴더 4개 입력, `--include-unresolved` 없음): exit 0, `excluded_v2_overlap` = 0 (입력에서 이미 뺐으므로). **같은 PR·이슈로 제외된 수: 각 1(fastapi_14873, `shared_ref:fastapi#14851` — V2 과제 fastapi_14851과 같은 이슈)**. 출력 줄 수 full 62(63−1), coder_only 63(64−1). 왕복 검사 62/62, 63/63. `unresolved` 제외 19/18은 생성 실패 과제(task_results에 resolved=false로 기록)다.
- 재현성: `trace_to_sft.py`를 같은 명령으로 두 번 → out.jsonl sha256 동일(full `496de81c…5f60`, coder_only `9129e67f…dfb`). 생성기 재실행 재현도 별도 확인: full 4과제를 다른 폴더에 다시 생성 → trace 파일 sha256 4/4 동일(생성기는 시각을 고정값으로 쓴다).
- 실행 시간(Docker CPU, 동시 4): full 과제별 시간 합 3,612초(과제당 평균 44.0초), 벽시계 933초; coder_only 합 3,525초(평균 43.0초), 벽시계 912초. 각 과제에 컨테이너 3개(생성·정답 diff·재실행)가 쓰인다. 82과제 중 실패 18~19개는 계획 단계에서 끝나 시간이 짧다(8~22초).

## 테스트 (`tests/sft/test_gold_traj.py`, 18개)
pytest 전체(`/opt/anaconda3/bin/python -m pytest tests/sft -q`) **41/41 통과**(기존 23 + 신규 18). 실제 Docker 대신 로컬 git 저장소를 쓰는 가짜 샌드박스에서 **실제 하네스 도구**가 돈다.
- (a) 정책 중간 상태: 시작 / grep만 끝남 / 엉뚱한 파일을 읽음 / 읽기만 끝나고 편집 전 / 첫 hunk 편집 후 / 편집 오류 후 / coder_only 입력 — 7종(기준 3종 이상).
- (d) 사례 4종: 백슬래시·이스케이프가 든 old/new_string, 한 파일 여러 hunk(줄 번호 누적 오차: 3 hunk, 재실행 일치), old_string이 유일하지 않을 때(문맥 줄을 늘려 유일하게 만듦 / 못 만들면 실패 처리), 새 파일 생성(`write_file`)·이름 변경·삭제(`gold_patch_unsupported`로 분류).
- 합성 과제 1개로 생성 → 재실행 검증 → `trace_to_sft.py` 변환(exit 0, 왕복 1/1, 두 번 변환 sha 동일).
- 입력에서 V2 제거, 정답 hunk가 스냅샷과 안 맞을 때 `gold_patch_mismatch`, 호출 수 초과 시 `too_many_tool_calls`.

## 한계
- **시행착오가 없다.** 첫 grep부터 정답 위치를 알고 하는 최단 경로다. 실제 모델이 겪는 헛다리·되돌리기·테스트 실패 후 수정 과정이 데이터에 없다(reviewer-bot 지적). 이 데이터만으로 학습하면 "항상 한 번에 맞히는" 편향이 생길 수 있다.
- **서브에이전트 구조가 없다.** v5는 explore → coder 두 에이전트인데 full 변형은 한 에이전트 대화 하나다. coder_only는 v5 coder system 프롬프트를 쓰지만 explore가 쓴 plan은 합성 위치 목록이다(실제 explore의 문장·증거 형식과 다르다). 각 에이전트의 도구 선언은 trace에 없다.
- **같은 저장소 문제.** 82과제는 V2와 같은 저장소(fastapi 58 / rich 10 …)라 V2 점수가 실제보다 부풀 수 있다. 출력이 저장소별 폴더로 나뉘어 있으니 선택(예: rich 10개 제외)은 폴더 단위로 한다. 같은 이슈를 공유한 fastapi_14873은 변환 단계에서 이미 제외된다.
- 정답성 판정은 "정답 패치와 diff가 같다"일 뿐 테스트 통과가 아니다(로컬에서 이 82과제는 테스트로 정답을 가릴 수 없음). 정답 패치 자체가 잘못이어도 걸러지지 않는다.
- 호출 수 12 이하 규칙 때문에 크고 여러 파일을 고치는 과제(문서 예제 파일을 많이 바꾸는 fastapi 과제 등)가 빠진다 — 학습 분포가 "작은 패치"로 치우친다.
- 첫 편집은 이슈 설명과 무관하게 정답 패치의 문자열에서 나온다(모델이 이슈만 보고 만들 수 없는 정확한 줄 수정). 사람이 쓴 패치 스타일이 그대로 들어간다.
- 토큰 수는 `trace_to_sft`의 추정치(글자 수/3.5)이며 실제 토크나이저로 재지 않았다.

## 재현 명령
```
cd ~/kaggle/gemma4-agent
.venv/bin/python src/sft/gold_traj.py --variant full --fresh --concurrency 4          # -> results/gold_traj/full
.venv/bin/python src/sft/gold_traj.py --variant coder_only --fresh --concurrency 4    # -> results/gold_traj/coder_only
R=results/gold_traj/full; /opt/anaconda3/bin/python src/sft/trace_to_sft.py $R/fastapi $R/requests $R/rich $R/httpx --out results/gold_traj/sft_full/run1/out.jsonl
/opt/anaconda3/bin/python analysis/gold_traj_stats.py
/opt/anaconda3/bin/python -m pytest tests/sft -q
```
생성기 sha256 `df39880dca53…`(trace meta에 기록), tasks.jsonl sha256 `e4b3fd60…`.
