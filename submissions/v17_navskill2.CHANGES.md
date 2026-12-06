기준: v16_navskill (zip sha256 63728405b19161bdcd0fbd19b7ea89d0b6ffb04f34fa0da9112b7f4a3b23270c)
바뀐 것 한 줄 (종류: 스킬 호출 안내 문구): `prompts/system.md` 13~14행 2줄을 3줄로, `skills/nav/SKILL.md` 6~7행 2줄을 2줄로 바꿔 파이썬 호출 문법·백틱 예시를 없애고 인수를 평문으로 서술했다. 나머지 5파일(agent.yaml, eval_config.yaml, configs/sampling.yaml, scripts/find.py, scripts/view.py)은 v16과 cmp 동일.

배경 (t_052b4fb8 31B 스모크, 판정 A): v16으로 5과제를 돌렸을 때 스킬을 부른 과제는 fastapi_14306 1개뿐이었다. 10회 호출 중 1회 성공, 9회는 같은 인수로 반복된 INVALID_ARGUMENTS(`file_path: "scripts/view.py`,skill_name:"`)였다. 문자열 경계가 백틱으로 깨지면서 skill_name이 file_path에 흡수됐다.
가설: 프롬프트와 SKILL.md의 파이썬 호출 문법 + 백틱 예시(`run_skill_script(skill_name="nav", ...)`)를 모델이 흉내 내다가 인수 경계를 깬다. 평문 서술로 바꾸면 skill_name 누락 오류가 줄 것이다. 거부 뒤 같은 호출을 반복하지 말라는 한 줄도 추가했다.
기대 효과는 작다(사용률 1/5, 포럼에서도 스킬·오케스트레이션 효과는 작다고 보고됨). 사용자 결정 "일단 진행이나 해보자"(10/29).

diff -r submissions/v16_navskill submissions/v17_navskill2:
  prompts/system.md : 13,14c13,15 (−2/+3)
    - To locate code, use the run_skill_script tool with skill_name nav, file_path scripts/find.py, and args set to a list of up to 5 exact symbols or strings from the issue. One call replaces several grep commands; its output is compact and never truncated.
    - To read code, use the run_skill_script tool with skill_name nav, file_path scripts/view.py, and args set to a list of up to 4 targets written as file:line or file:start-end. Never call read_file without start_line and end_line.
    - If a run_skill_script call is rejected, do not repeat it; use grep or read_file for that step instead.
  skills/nav/SKILL.md : 6,7c6,7 (−2/+2)
    find.py: tool run_skill_script, skill_name nav, file_path scripts/find.py, args a list of 1-5 symbols or strings, for example MyClass.method and an exact error message.
    view.py: tool run_skill_script, skill_name nav, file_path scripts/view.py, args a list of 1-4 targets, for example pkg/module.py:120 and pkg/other.py:300-340.

zip: submissions/v17_navskill2.zip 7,410 B, sha256 3b83fa7ce6c661101dce16574a51f48a70dde47f4a2e05aa9e4617f513443265, md5 deaff8b1a0ef47df79d4b48456efc4d6 (결정적 빌드 2회 동일).

한계: V2/V4 채점 없음, 성능 주장 없음. 문구가 모델 행동을 바꾸는지는 스모크(다음 카드)로만 본다. 제출 여부는 사용자가 정한다.
