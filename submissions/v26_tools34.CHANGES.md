기준: v25_think2048 (zip sha256 5e06babca7c6f8701ef362ad11de6b8e15040f4c1103d2f843a78b6fe87483ac). 판정 비교 기준은 v10_temp10. 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: eval_config): eval_config.yaml 의 `max_tool_calls: 28` -> `max_tool_calls: 34`. prompts/system.md 의 "28 tool calls" 문구는 그대로 둔다(프롬프트를 바꾸면 두 종류가 바뀐다). 시간 상한 8분 불변. 나머지 3파일은 v25와 바이트 동일(v10 대비로는 thinking_budget 2048도 포함).

diff -r submissions/v25_think2048 submissions/v26_tools34:
  < max_tool_calls: 28
  > max_tool_calls: 34

zip: submissions/v26_tools34.zip 3,032 B, sha256 c9a4726273c468511839b19b67db29bf2b7601262a41edbc99aaee30d4fb68a8, md5 cdaefddc557fb02aacac1fc7579ab842

근거(설계 t_d52951f4): 편집 실패 분석(t_f93ab2db) 실패 254건 중 82%가 인수 흡수형, 늘어난 6회는 실패 편집이 먹던 몫을 메우는 숨은 여유분. v11_tool40이 12h 초과 ERROR였던 전례가 있어 시간 관문(T26 <= 1.10 x T10)을 먼저 잰다. 제출 여부는 사용자가 정한다.
