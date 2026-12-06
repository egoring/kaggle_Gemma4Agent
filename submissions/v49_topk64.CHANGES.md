기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다. top_k 64의 출처는 Idris v24(v48_idris24.CHANGES.md, Apache-2.0)의 sampling.yaml이다.
바뀐 것 한 줄 (종류: sampling): configs/sampling.yaml 에서 `top_p: 0.95` 다음 줄에 `top_k: 64` 한 줄 추가. 나머지 3파일은 v10과 바이트 동일. configs/sampling.yaml은 Idris v24의 것과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v49_topk64:
  configs/sampling.yaml 2a3
  > top_k: 64

zip: submissions/v49_topk64.zip 3,038 B, sha256 787cf536262593927f93f5160fd555b2e6928d161c147005106080602a8004a6, md5 4e6d9985fd2a9983698d3cd4820da5bf (2회 빌드 동일)

주의: 하네스 litellm이 `drop_params=True`라서 top_k가 vLLM 요청 본문까지 가는지는 별도 확인이 필요하다(작업 기록 참조).
LB·V4 미측정, 제출 여부는 사용자가 정한다.
