기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: sampling): configs/sampling.yaml 에서 `top_p: 0.95` 다음 줄에 `top_k: 32` 한 줄 추가 (v49와 같은 위치). 나머지 3파일은 v10과 바이트 동일.
근거: v27(top_p 1.0) 0.13 = 꼬리를 넓히면 하락, 반대 방향 시험. 서버 기본 top_k는 64(generation_config.json)라 32는 꼬리를 줄인다. (t_b19b73c0, temperature 1.0 유지)

diff -r submissions/v10_temp10 submissions/v51_topk32:
  configs/sampling.yaml 2a3
  > top_k: 32

zip: submissions/v51_topk32.zip 3,039 B, sha256 9d08930b6c7247123bb971b27a563f02fd70bafd83a6d05cc375dcee5c06a64d, md5 309fd41a65a72010745cbd20ce41f10a (2회 빌드 동일)

판정 규칙(사전 등록): v50과 같다. LB·V4 미측정, 제출 여부는 사용자가 정한다.
