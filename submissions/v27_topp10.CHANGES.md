기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: sampling): configs/sampling.yaml 의 `top_p: 0.95` -> `top_p: 1.0`. 나머지 3파일은 v10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v27_topp10:
  < top_p: 0.95
  > top_p: 1.0

zip: submissions/v27_topp10.zip 3,030 B, sha256 63a52868ab1730d94c38e0a9e336f0b99ec9ee2d6b60447a2517ce5e16680167, md5 24fd1d0c63f90e3b1200d06348ab648f

근거(설계 t_d52951f4): 포럼 755066(10회 중 6/4/3)만 근거라 약함, 기대 효과 약 0. 시간 위험 없음(추정)이라 GPU 비교 없이 LB 전용 후보. 제출 여부는 사용자가 정한다.
