기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593, 공개 LB 0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md §7, §8을 따른다. 나머지 2파일(configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일.
바뀐 것 한 줄 (종류: 소스 편집 경로): agent.yaml에서 `edit_file`·`write_file` 도구 2개를 지우고, prompts/system.md 15행을 "run_command Python heredoc으로만 편집" 블록(설계 design_gemma4_editpath_compare.md §2 문구 그대로)으로 바꿨다.

diff -r submissions/v10_temp10 submissions/v18_cmdedit:
  agent.yaml          : -  - edit_file / -  - write_file (2줄 삭제)
  prompts/system.md   : 15행 1줄 -> 펜스 코드 블록 포함 14줄 (heredoc 예시는 들여쓰기 없음, 종료 PY 단독 줄)

zip: submissions/v18_cmdedit.zip 3,317 B, sha256 f8edb6fd305bba7fa7ae78731caba753d1500b7a14632cf75d5e680e49659360, md5 deb5a52ec54079d61a45a33e54058f19 (round 1: 예시를 들여쓰기 없는 펜스 블록으로 교체, 이전 zip b757c0e7 폐기) (2회 빌드 동일). check_bundle_h0211 RESULT PASS, presubmit 4번(오염) PASS.
도구 목록(dump_tools 실측): run_command, read_file, get_status, submit_patch, get_code_neighbors, search_similar_code, get_code_subgraph (edit_file·write_file 없음).

상태: 재생(t_4f86bc00) 준비 단계. 성능 주장 없음. 제출 노트북은 비교 실행이 결정된 뒤에 만든다.
