기준: v9_budgetfit (zip sha256 eb3d5ebf21ce39b186d42937de593e3be62bc329024d59e8693e6c5ce1b20c63, 커밋 f01763b, 제출 56960461 채점 대기).
바뀐 것 한 줄 (종류: sampling): configs/sampling.yaml 의 `temperature: 0.2` -> `temperature: 1.0`. 나머지 3파일은 v9와 바이트 동일.

diff -r submissions/v9_budgetfit submissions/v10_temp10:
  < temperature: 0.2
  > temperature: 1.0

zip: submissions/v10_temp10.zip 3,031 B, sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, md5 1538dcbb4402428b388cd9f0ef11a3e7

근거:
- 공개 토론 746250(Ayush Thakur): 같은 모델로 로컬 129과제를 1회씩 돌려 온도 0.2는 48, 0.4는 51, 1.0은 51과제를 풀었다(thinking 4096, summaries on). 1회 측정이다. 같은 설정 재실행에서 55->48로 7개가 흔들렸으므로 이 차이는 잡음 수준이다.
- Gemma 공식 권장 샘플링도 temperature 1.0 / top_p 0.95.
- 응답 길이가 크게 달라지지 않으므로 런타임 위험은 v9와 거의 같다고 본다. 측정한 값은 아니다.

한계:
- 기대 효과가 작다: LB로는 약 +1~2과제, 잡음 ±2. 이 번들 자체는 V2 채점 없음, 성능 주장 없음.
- 런타임 게이트(§1-6)는 v9와 같은 예외(max_time_minutes 8 x 120 = 16h 상한, 평균 미측정).
- 제출 여부는 사용자가 정한다.
