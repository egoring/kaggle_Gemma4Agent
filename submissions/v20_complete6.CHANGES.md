기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593, 공개 LB 0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md §7, §8을 따른다. 나머지 2파일(configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일.
사용자 결정(override), 2026-11-01: "읽어보고 추천대로 진행해보자". AGENTS §3.5 "한 종류만" 예외로 세 변경(완결 수정 프롬프트 / 조기 편집·빈 diff 금지 / 그래프 도구 3개 선언 제거)을 한 번들에 묶는다. 기반은 v10_temp10이다.
바뀐 것 (종류: 프롬프트 + 도구 선언, 위 override로 한 번들에 묶음):

diff -r submissions/v10_temp10 submissions/v20_complete6:
  agent.yaml        : tools 에서 `get_code_neighbors`, `search_similar_code`, `get_code_subgraph` 3줄 삭제 (삭제 3줄뿐)
  prompts/system.md : 아래 변경 1·2 (reviewer 설계 사본 ~/.hermes/profiles/reviewer-bot/outbox/gemma4_v20/system.md 와 바이트 동일, sha256 4e4cc309b24e8a5ceb0d470e5993fcae8de94603f6d75e3bbad4746a0bfa16e6)

변경 1. 완결 수정 프롬프트: "Core Objective" 를 "Complete and Precise Fixes, Fast" 로 바꾸고, 이슈가 말하는 이름·파라미터·예외 종류와 메시지·병렬 경로(sync/async, 서브클래스, CLI/API)를 모두 구현하라고 지시. REQUIREMENTS 1~5줄 메모, 읽기 150줄 제한, 주변 코드의 예외 클래스·명명 관례를 따르라는 문구 추가.
  근거: abv2 68실행에서 미해결 43 중 "맞는 파일·틀린 수정" 22(첫 증상만 고치거나 예외 종류·메시지가 틀림).
변경 2. 조기 편집·빈 diff 금지: 8번째 도구 호출까지 첫 소스 편집(최선 추정), 20번째 호출에 빈 `git diff`면 즉시 추정 편집, 빈 diff로 끝내지 않기. 편집 뒤 테스트 관례 확인 1회: `git grep -n "<function_or_class>" -- '*test*.py' | head -20` (설계: 비공개 저장소는 `tests/` 가 아닌 `test/`, 패키지 내 테스트, `*_test.py` 를 쓸 수 있어 `grep -r tests/` 에서 pathspec 방식으로 변경). 3b 요구사항 점검(`git diff --stat && git diff | head -150` 1회) 추가. §3 문단은 "한 번 확인, 한 번 수정" 으로 축약(의미 같음).
  근거: abv2 68실행 빈 패치 11(전부 상한 소진). 첫 소스 편집 8번째 이내 14/24 해결, 9~12번째 5/15, 13번째 이후 7/25, 없음 0/4 (연관이지 인과는 아님).
변경 3. 그래프 도구 3개 선언 제거: 도구 목록 9개 -> 6개 (run_command, read_file, edit_file, write_file, get_status, submit_patch), system.md 의 "search_similar_code 등을 쓰지 말라" 줄은 REQUIREMENTS 줄로 대체.
  근거: 그래프 도구 호출 0/1,607 인데 안내 문단은 68/68 에 들어갔다. 선언을 빼면 과제 프롬프트의 "Code Intelligence Tools" 문단도 사라질 것으로 기대한다(로컬 확인으로 점검).

zip: submissions/v20_complete6.zip 3,524 B, sha256 5ac08a6ff12f982af0c39941fd067e2bfab8e810a6d8413cee8a2299fe4fed4d, md5 c8057f70db1ec92deef93c616870ade6 (2회 빌드 동일). check_bundle(0.2.7/0.2.12)·check_bundle_h0211(0.2.11/0.2.13) PASS.
상태: 비교 커널(weense/gemma4-compare-v20) 준비 단계. 성능 주장 없음. 위험: 프롬프트 4,683 B -> 5,971 B(+27%, wc -c)에 테스트 grep 1회와 diff 대조 1회가 추가돼 과제당 시간(v10 약 285초)이 늘 수 있다. 제출 여부는 사용자가 정한다.
