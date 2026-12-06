기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593, 공개 LB 0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md §7, §8을 따른다. 나머지 3파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일.
바뀐 것 한 줄 (종류: 프롬프트): prompts/system.md의 `## Anti-Patterns to Avoid`에서 `- **NEVER modify, create, or delete test files** ...` 줄 바로 다음에 "edit_file/write_file 거부 시 우회" 1줄을 추가했다.

diff -r submissions/v10_temp10 submissions/v14_editfallback:
  39a40
  > - **If `edit_file` or `write_file` is rejected with "mandatory input parameters are not present", your arguments were lost in transit — do NOT repeat the same call.** Retry once with a shorter `old_string` (one or two distinctive lines, no docstrings). If it is rejected again, make the change with a single `run_command` that runs a Python heredoc: `python3 - <<'PY'` that reads the file, checks `text.count(old) == 1`, replaces it, writes the file, and prints the result, followed by `PY`. For `write_file` rejections, always pass both `filepath` and `content`.

zip: submissions/v14_editfallback.zip 3,298 B, sha256 ffde3aeeef9e3f737a0dd62e3498686882b72d1fb3bbd3e26fc8de28a8dd0cbe, md5 4e751920e931760a813cbfbf2739972d (2회 빌드 동일). check_bundle_h0211 RESULT PASS.

근거 (abv2 v9·v10 68행 재분석 analysis/abv2_failure_v2.summary.txt, 최종점검 fable t_f5790898 코멘트 #123 재계산과 일치):
- edit_file 거부("mandatory input parameters are not present") 113회 / 9과제. 81회(3과제)는 비표준 키 없음, 32회는 코드 조각이 키로 새어 들어간 모양. write_file 거부 13회 / 4과제.
- 거부 직후 같은 호출을 연속 반복: 45·23·15·11·10·9·6·5·4·4회 등. 거부 직전 모델 메시지가 old_string을 언급한 경우 91/113(넣었다고 믿고 반복).
- run_command는 659회 중 손상 0. 코드가 든 38회 중 heredoc 문법/EOF 오류 0/12, `python -c` 문법 오류 3/26 → 폴백은 heredoc으로 썼다.
- 거부를 만난 9과제 중 모델이 스스로 우회한 과제 4개, 그중 2개 해결.
- 기대 효과: 뒤집힐 여지가 있는 과제는 68행 중 2개(rich_3934, rich_3063) → 공개 LB 58과제 기준 ≤ +1.7과제. 거부로 쓴 시간 814 s/68 = 0.2분/과제로 시간 절약은 미미.
- 한계: 프롬프트 규칙 준수율은 미측정(같은 프롬프트의 "12번째까지 편집" 규칙은 40/68 위반). V2 채점 없음, 성능 주장 없음.

해석 규칙:
- v10과 교대로 각 4회 이상 제출한 LB 평균으로 비교한다. 1회 점수로 판정하지 않는다.
- LB 평균 차 ≥ +3과제/58일 때만 GPU A/B 후보로 올린다. 그 외는 "차이 없음".
- "개선" 판정은 AGENTS.md §1-4(V2 A/B)로만 한다. 제출 여부는 사용자가 "제출해줘"라고 할 때 reviewer가 한다.

런타임: 도구 28·시간 8분·timeout 240·max_turns 80 모두 v10과 같다. 프롬프트 1줄이라 평균 시간 변화는 거부 반복이 줄어드는 쪽(작은 단축)으로 본다. 측정한 값은 아니다. §1-6 런타임 게이트는 v10과 같은 예외(v10 abv2 외삽 9.36h)다.
