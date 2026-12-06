기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593, 공개 LB 0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md §7, §8을 따른다.
바뀐 것 한 줄 (종류: 프롬프트): prompts/system.md의 `## Anti-Patterns to Avoid`에서 `- **NEVER modify, create, or delete test files** ...` 줄 바로 다음에 "임시 스크립트 파일 금지" 1줄을 추가했다. 나머지 3파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v12_noscratch:
  39a40
  > - **NEVER create scratch files** (`repro.py`, `reproduce_issue.py`, `debug_*.py`, `verify_*.py` or any other helper script). If you need to reproduce the issue, run it once with `python3 -c "..."`. The only files you write are the source files that fix the issue.

파일별 sha256: agent.yaml 68079929…(v10과 동일), configs/sampling.yaml ad111bda…(동일), eval_config.yaml 916cf6cb…(동일), prompts/system.md 3588a4a48aa89ef44ee9d3e5b27e75676ef692f2d5f9eda77feb27ba6297b96f.
zip: submissions/v12_noscratch.zip 3,134 B, sha256 f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597, md5 5b922aa2176bfc8ef09f65b874b17aea (2회 빌드 동일). check_bundle_h0211 PASS, check_bundle(.venv) PASS.

근거 (reviewer 분석, 원 데이터 ~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/):
- abv2(v10, 34과제)에서 도구 호출 791회 중 107회(14%)가 작업 폴더에 repro.py, reproduce_issue.py, debug_*.py, verify_*.py 같은 임시 스크립트를 쓰거나 실행하는 데 쓰였다.
- 이런 과제가 20/34, 도구 28회를 모두 써서 끝난 과제가 13개.
- 규칙은 공개 SuperAgent 프롬프트(matterhorn3838, Apache-2.0)의 "이슈에 재현 코드가 있으면 `python -c`로 한 번만 실행하고 파일은 만들지 않는다"를 가져왔다.

사용 시 해석 (판정 기준):
- LB 한 번으로는 ±2과제 잡음을 넘기 어렵다(기대 +1~3과제).
- LB >= 0.20이면 "유망", 0.15~0.19이면 "구분 불가", <= 0.13이면 "악화 의심"으로 기록한다.
- "개선"이라는 판정은 AGENTS.md §1-4 V2 A/B로만 한다.

검증: V2 채점 없음, 성능 주장 없음. 준비(번들·노트북)만 했다. 제출 안 함.
