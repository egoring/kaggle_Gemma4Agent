기준: v36_nograph (LB 0.17, 58039502; zip sha256 2143ef59…), 바뀐 것(sampling): configs/sampling.yaml 의 `top_p: 0.95` -> `top_p: 0.90` (1행 교체). 나머지 3파일은 v36과 바이트 동일. v50/v51과 같은 변경을 그래프 도구가 없는 기준에 적용. 이유: 753973 파서 정지 위험 축소, v46 재제출 0.03. 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.

diff -r submissions/v36_nograph submissions/v52_nog_topp090:
  < top_p: 0.95
  > top_p: 0.90

zip: submissions/v52_nog_topp090.zip 2,999 B, sha256 4979c537a38d901f0986127c5a82ef8e9724408d676e2a7e7bcb22df0bb1993f, md5 049fc0a1ca12128dfc17d3641c908ed5 (2회 빌드 동일)

(t_fef44be1, 사용자 결정 2026-11-09 "일단 만들어만두고"; LB·V4 미측정, 제출 여부는 사용자가 정한다)
