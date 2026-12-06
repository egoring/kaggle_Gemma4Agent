기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7).
바뀐 것 (종류: 프롬프트 1줄): prompts/system.md 15행(`- Apply the minimal necessary fix ...`) 바로 다음에 한 줄 삽입. 나머지 파일은 v36과 바이트 동일(agent.yaml, configs/sampling.yaml, eval_config.yaml 불변). §3.5 한 종류만 바꿈, override 없음.

diff -r submissions/v36_nograph submissions/v75_nog_sibling:
```
diff -r v36_nograph/prompts/system.md v75_nog_sibling/prompts/system.md
15a16
> - After the edit that fixes the case named in the issue, run one `git grep -n` for the function, call or condition you changed, within the same package. If the same pattern appears elsewhere and the issue's behaviour applies there too, fix it the same way. Treat code quoted in the issue as a hint, not as the final fix.
```
넣은 줄의 `{` `}` 개수 0, 과제 식별자 0(presubmit [4] 오염 검사).

근거: 사전 확인 sibling_check(카드 t_9bf95330, results/sibling_check): 사전 등록 판정 GO — (a) cov 중앙값 W 0.083 vs S 1.000, (b) 형제 위치를 놓친 실행 67개·17과제. 다만 같은 파일끼리 대조하면 신호가 약해(대조/본 0.75) 기대 효과는 작다. 방법의 출처 아이디어: AutoCodeRover(Zhang et al. 2024, 수정 뒤 같은 패턴 검색·일반화 단계). 사용자 지시 2026-11-19 "일단 진행해보자".
검증: analysis/v75sib_verdict.py(사전 등록), GPU 시험 compare_v75sib(카드 t_d520dce4). LB 미제출.
zip: submissions/v75_nog_sibling.zip 3,140 B, sha256 ae92f404f1800719579019bb4bf346311cb17eef461236f588f039bb3817eb6e (2회 빌드 동일).
결과(카드 t_d520dce4, GPU 시험 compare_v75sib, 2026-11-21): 사전 등록 판정 "지시 무시 → DISCARD"(C 7/15=0.467 < 0.50; cov 중앙값 v75 0.375 vs BASE 0.200, Δ +0.175; 해결 3/15 vs 1/27 참고; 시간 비 0.933). 이 기법은 닫음, 11/27 후보 아님. 자세한 것은 docs/gemma4_작업총정리.md "v75_nog_sibling 번들 + 제출 노트북 + compare_v75sib" 절. 번들 파일은 수정하지 않음.
