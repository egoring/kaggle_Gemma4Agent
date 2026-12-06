기준: v9_budgetfit (zip sha256 eb3d5ebf21ce39b186d42937de593e3be62bc329024d59e8693e6c5ce1b20c63). 출처·라이선스(verracodeguacas, Apache-2.0)는 v9_budgetfit.CHANGES.md와 NOTICE.md §7을 그대로 따른다.

바뀐 것 한 줄: 도구 호출 예산 28 -> 40 (종류는 "도구 호출 예산" 하나. 같은 숫자가 두 곳에 있어 함께 바꿨다).
- eval_config.yaml: `max_tool_calls: 28` -> `40`
- prompts/system.md 32행: `## Budget: 28 tool calls, 8 minutes` -> `40`
- prompts/system.md 33행: `You have at most 28 tool calls` -> `40`
- 바꾸지 않은 것: "about 10 tool calls", "12th tool call", "20th tool call", 8 minutes, timeout_seconds 240, max_turns 80, sampling 전부, agent.yaml.
`diff -r submissions/v9_budgetfit submissions/v11_tool40` 출력은 위 3줄(eval_config 3c3, system.md 32,33c32,33)뿐이다.

파일별 sha256: agent.yaml 68079929…(v9와 동일), configs/sampling.yaml 571a934e…(동일), eval_config.yaml e0a9b486990eda91593847baf7f3861aeead4e08ea3dc3a72f3c7332334fe908, prompts/system.md 22e522a11e8380c2bb0b49d8b8dc55e6f7aa1d00d683d81ec24a5cad59102638.
zip: submissions/v11_tool40.zip 3,029 B, sha256 25329ff014b6479a4f1ef9257bbb871a3bfcdb4b6915e7a97f79573bac641c42, md5 be23c7b99c517e4abcec57eb450918fb. check_bundle PASS.

근거: 공개 토론 746250 — 같은 모델에서 도구 50->25회로 줄이면 해결 수 -14 (129과제, 15분 상한, 1회 측정). Kaggle 시간 조건과 달라 효과 크기는 옮겨 오지 않는다.

사용 조건(제출 후보가 되는 조건): abv2 결과에서 "v9 과제당 평균 <= 3.5분" 이고 "도구 28회를 다 써서 끝난 과제 비율 >= 25%" 일 때만 제출 후보로 쓴다. 둘 중 하나라도 아니면 후보가 아니다.

위험: 도구 호출이 늘면 과제당 시간이 늘어 12시간 제한을 넘을 수 있다. 8분 상한은 그대로라 과제당 상한은 같지만 평균은 늘어난다 (§1-6: 평균 x 120 <= 8.4시간 기준, 평균 3.5분이면 7시간). V2 평균 시간은 미측정이다.

검증: V2 채점 없음, 성능 주장 없음. 준비(번들·노트북)만 했다. 사용자 지시(10/9 22시 KST) "준비만 해두자".
