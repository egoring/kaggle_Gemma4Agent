기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
기준 v10_temp10. 바뀐 것: prompts/system.md(v23 2b 블록 + Core/Budget 3줄 정합). 나머지 3파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일. (종류: 프롬프트)

세부: v23_sibling의 `### 2b` 블록은 그대로 두고, 2b와 모순된 Core Objective 둘째 문장("under 8–10 turns", 2b 없음)과 Budget 절 두 줄("find and read the code" 10호출, "After your edit: one compile check…")을 3줄 교체했다. `diff v23_sibling/prompts/system.md v24_2bfit/prompts/system.md` = 정확히 -3/+3. v10 대비 다른 파일은 system.md 하나뿐.

설계: reviewer 설계 카드 t_3b17398b (~/.hermes/profiles/reviewer-bot/outbox/gemma4_v24_2bfit/design.md). 문구는 설계 그대로(문자 그대로).

zip: submissions/v24_2bfit.zip 3,505 B, sha256 41f3c281aceea78f590f6fdd5726acbd30a577c7f92e4f3c5edf2406ddafde73, md5 8916498018e9d82778c4093b82e8d173.

용도: GPU 비교(kernels/compare_v24, v10_temp10 대 v24_2bfit 11과제)의 기전 판정(analysis/sibling_summary.py)을 통과하면 LB 2회 후보. 성능 주장 없음. 제출 여부는 사용자가 정한다.
