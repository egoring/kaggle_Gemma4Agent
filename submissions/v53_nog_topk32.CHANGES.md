기준: v36_nograph (LB 0.17, 58039502; zip sha256 2143ef59…), 바뀐 것(sampling): configs/sampling.yaml 의 `top_p` 줄 다음에 `top_k: 32` 삽입 (1행 삽입). 나머지 3파일은 v36과 바이트 동일. v50/v51과 같은 변경을 그래프 도구가 없는 기준에 적용. 이유: 753973 파서 정지 위험 축소, v46 재제출 0.03. 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.

diff -r submissions/v36_nograph submissions/v53_nog_topk32:
  2a3
  > top_k: 32

zip: submissions/v53_nog_topk32.zip 3,007 B, sha256 7a30bcafd08d4e0e13e565c987ccdeff9ba19e612486971f3cd92ed64841094d, md5 b1736882095d3f65fa100e6194c96e2c (2회 빌드 동일)

(t_fef44be1, 사용자 결정 2026-11-09 "일단 만들어만두고"; LB·V4 미측정, 제출 여부는 사용자가 정한다)
