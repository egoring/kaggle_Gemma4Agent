기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593, 공개 LB 0.17).
바뀐 것 한 줄 (종류: 스킬): `skills/nav/`(SKILL.md, scripts/find.py, scripts/view.py) 추가 + `agent.yaml`에 `skills: [skills/nav]` 등록 + `prompts/system.md` Workflow 1절 끝에 안내 2줄. 스킬이 도구 출력 형식을 강제해 명령 출력 잘림(abv2: run_command 5,000자 잘림 22/659, read_file 150줄 제한 149/485)을 줄이는 것이 목적이다. eval_config.yaml·configs/sampling.yaml은 v10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v16_navskill (Only in 제외):
  agent.yaml        : 14a15,16  `skills:` / `  - skills/nav`
  prompts/system.md : 12a13,14  아래 2줄 추가(v10 문장은 수정 없음)
    - To locate code, call `run_skill_script(skill_name="nav", file_path="scripts/find.py", args=["SYMBOL", ...])` with up to 5 exact symbols or strings from the issue in ONE call, instead of several `grep` commands. Its output is compact and never truncated.
    - To read code, call `scripts/view.py` with `file:line` targets from find.py (up to 4 regions in ONE call) instead of `read_file` on whole files. Never call `read_file` without `start_line`/`end_line`.
  추가 파일: skills/nav/SKILL.md, skills/nav/scripts/find.py, skills/nav/scripts/view.py

args 형식 조정(원문 `args={...}` -> `args=["SYMBOL", ...]`): 사전 확인 실측에서 하네스(google-adk 1.36.1 SkillToolset)는 dict args를 `--key value` argv로, list args를 위치 인수 argv로 바꾼다. 위치 인수 목록이 가장 자연스러워 프롬프트 예시는 list로 썼다. 스크립트는 dict 형식(`{"q": "A B"}`, `{"targets": "a.py:10 b.py:20"}`)도 받는다(dict 값이 식별자 문자와 공백뿐이면 공백으로 쪼갬).

스크립트 동작(스펙 대비 구현 선택):
- find.py: `git grep -n -F`(*.py만). 정의 = `def/async def/class NAME`·대입 줄(최대 5), 사용 = 그 외(최대 8, 파일당 3줄, 정의 파일 우선, import·주석 줄은 뒤로), 테스트 = tests/test 경로·test_*.py·*_test.py 파일 경로(최대 3, 매치 수 순). 사용 검색에서 tests·test·docs·docs_src·examples·benchmarks 제외(benchmarks는 스펙 목록에 없는 추가 1개). `A.b` 형태 인수는 `b`로 검색하고 헤더에 표시. 소스 쪽 결과가 0이고 docs/docs_src/examples 쪽에만 있으면 그 3줄을 보여준다(스펙의 "결과 없으면 no match"에 대한 예외 1개). 결과가 전혀 없으면 `no match: <arg>`. 한 줄(들여쓰기 포함) 160자, 전체 80줄 이하.
- view.py: `파일:줄`(앞뒤 30줄), `파일:시작-끝`, 줄 없는 `파일`은 앞 60줄(스펙 외 관대한 처리). 영역당 80줄, 헤더 포함 전체 200줄 이하, 한 줄 220자. 없는 파일·범위 밖은 한 줄 `error: ...`. `/workspace/` 접두사와 `./`는 제거, 저장소 밖 경로는 거부.
- 루트: `/workspace`가 있으면 그것, 없으면 PYTHONPATH 중 .git이 있는 경로(subprocess 샌드박스 대비). 스크립트의 cwd는 하네스가 만든 임시 디렉터리라 /workspace를 직접 쓴다.
- 표준 라이브러리 + git만, 네트워크·파일 쓰기 없음.

사전 확인(docs/gemma4_작업총정리.md의 v16 절): run_skill_script 1회 = tool_calls_used +1, load_skill/load_skill_resource = +0, 20,354자 출력 무잘림, cwd=임시 디렉터리·/workspace 접근 가능·python3 3.13.16·git 있음, list/dict args 모두 동작.

해석 규칙:
- v10과 번갈아 각 4회 이상 제출한 LB 평균으로 비교한다. 평균 차가 +3과제/58 이상이면 GPU A/B 후보로 올린다. 그 미만이면 차이 없음.
- 첫 제출에서 ERROR가 나면 스킬 호출 경로 문제로 보고(원인을 볼 수 없음), v16 방향은 보류한다.

한계:
- V2/V4 채점 없음, 성능 주장 없음. 스크립트 검증은 출력 크기·시간·형식만 봤고 에이전트 행동은 보지 않았다. 모델이 스킬을 실제로 쓰는지, 도구 호출이 줄어드는지는 미확인(모델·GPU 실행 없음).
- 런타임 게이트(§1-6): eval_config는 v10과 같다(max_time_minutes 8 x 120 = 16h 상한, 평균 미측정). 스킬 호출은 도구 호출 1회로 계산된다(예산 28회는 그대로).
- 제출 여부는 사용자가 정한다.

수정 1회차 (리뷰 round 1 🔴 반영, 검증 세트 오염 제거):
- SKILL.md 예시와 find.py 주석을 중립 자리표시자로 교체(`["MyClass.method", "exact error message"]`, `["pkg/module.py:120", "pkg/other.py:300-340"]`). rich/fastapi 경로·과제 특이 식별자 없음.
- 🟡 반영: (1) find.py는 `--x 값`을 옵션 이름으로 읽을 때 `note: '--x' read as an option name; searched only '값'` 한 줄을 출력(조용히 버리지 않음). (2) def 목록에서 `name=...,`로 끝나는 줄(여러 줄 호출의 키워드 인수)을 제외.
- 오염 검사 `analysis/nav_leak_check.py`: V2∪V3b∪V4 109과제(problem_statement+patch+test_patch)에 대해 skills/nav/** 토큰(>=5자)을 조사. `extend_tabs`·`rich/…py:줄` 계열 0. 1~5개 과제에만 나오는 토큰 70개는 모두 일반 영어 단어·파이썬 표준 라이브러리 이름(Output, exact, subprocess, re.compile 등)이고 과제 특이 토큰은 0.
- 새 zip: 7,382 B, sha256 63728405b19161bdcd0fbd19b7ea89d0b6ffb04f34fa0da9112b7f4a3b23270c, md5 0af96e2be52328b239e9fe11aa35b06f (결정적 3회 동일, 작업 폴더에서 check_bundle_h0211 PASS, 7파일). 이전 sha f9fbfeee…는 폐기.
- 커널 weense/gemma4-agent-submit-v16-navskill: v2는 sha 인수를 빠뜨려 낡은 내용으로 잘못 push된 것(폐기), v3가 올바른 내용(COMPLETE, 출력 sha 일치).
