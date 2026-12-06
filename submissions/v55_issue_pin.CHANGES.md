기준: v36_nograph (LB 0.17, 58039502, zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7), 바뀐 것 (종류: 프롬프트): 시스템 지시 끝에 {problem_description} 고정 블록(prompts/system.md 45행 뒤 +5줄). 근거: ADK 압축이 이슈 원문 이벤트를 요약으로 바꿈, 하네스 세션 상태 problem_description.

diff -r submissions/v36_nograph submissions/v55_issue_pin: prompts/system.md 45a46,50 (+5줄)만. agent.yaml은 v36과 같아 그래프 도구 선언 0개.
zip: submissions/v55_issue_pin.zip 3105 B, sha256 455661b93c223fadef816d9bed7824fbff8e26c20b88990d64b9b65a7d659761 (2회 빌드 동일).
