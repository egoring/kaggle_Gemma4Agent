기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: 서브에이전트): 기준 v10_temp10, 바뀐 것: 서브에이전트(reviewer agent_tool) 추가와 제출 경로 연결. agent.yaml 에서 submit_patch 를 빼고 `agent_tool: {config_path: reviewer.yaml, skip_summarization: true}` 추가, 새 파일 reviewer.yaml · prompts/reviewer.md(submit_patch 는 reviewer 만 가짐), prompts/system.md 3줄(28·36·45행)만 교체. 나머지(모델·sampling·eval_config)는 v10 과 바이트 동일.

설계: ~/.hermes/profiles/reviewer-bot/outbox/gemma4_v28_reviewtool/design.md (t_9982abfd). 점검: docs/v28_reviewtool_check.md. GPU 비교와 LB 제출은 사용자 지시로 중지(2026-11-04), 제출 노트북은 push 하지 않음.

diff -r submissions/v10_temp10 submissions/v28_reviewtool:
  agent.yaml: -1 (`- submit_patch`) +1 (`- agent_tool: ...`)  (도구 목록만)
  prompts/system.md: 3줄 교체 (28, 36, 45행)
  reviewer.yaml: 새 파일 (12줄)
  prompts/reviewer.md: 새 파일 (14줄)

zip: submissions/v28_reviewtool.zip 4,363 B, sha256 f492cd747ed8dd786b35560a30690262444d87e1dda965971467cd95d7229800, md5 be3edded5909eb3e209c410abb3cd279
