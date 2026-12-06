기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: 프롬프트): prompts/system.md에 ### 2b 절 추가 (`### 2.` 절 마지막 bullet 뒤, `### 3.` 앞; 첫 소스 편집 뒤 `git diff -U0`로 첫 변경 행 L을 구하고 같은 파일을 L-150~L-1, L~L+149, L+150~L+299 범위 읽기 3회로 훑어 형제 정의를 같이 고친다). 나머지 3파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일.

개정 2 (11/03, 결과 전): 2b 첫 bullet을 "an existing source file of the repository (not a test, and not a new script you created)"로 교체 — 재현 스크립트(repro.py)가 ① 기준점이 되는 문제. 개정 1 zip 7c49babc…는 폐기(미사용).

설계: reviewer 설계 카드 t_acbbc4c1 (11/03 개정본: L 정의 문구와 형제 예시 문구 교체 — append_text 가 V4 rich_3480 식별자라 presubmit [4] 오염 검사에 걸려 제거) (~/.hermes/profiles/reviewer-bot/outbox/gemma4_v23_sibling/design.md). 문구는 설계 그대로(문자 그대로).

diff -r submissions/v10_temp10 submissions/v23_sibling: 다른 파일 prompts/system.md 하나, 추가 6줄(빈 줄 1 포함) / 삭제 0줄.

zip: submissions/v23_sibling.zip 3,430 B, sha256 8bbc0bbe9c566076e0976fcc60ee9b00b6b7f8b5a3ca32dea4343d64ef33d5f4, md5 2a8217c6c97bc170f7f08299e88b54cd.

용도: GPU 비교(kernels/compare_v23, v10_temp10 대 v23_sibling 11과제)의 기전 판정(analysis/sibling_summary.py)을 통과하면 LB 2회 후보. 성능 주장 없음. 제출 여부는 사용자가 정한다.
