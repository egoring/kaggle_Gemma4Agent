기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: sampling): configs/sampling.yaml의 top_p 줄 다음에 presence_penalty: 0.3 한 줄 추가. 값 0.3은 스윕 없이 미리 정한 LB 탐색값이다.
출처: reviewer 체크 문서 gemma4_타인방법_체크_20261105.md의 sampling 항목 presence_penalty

diff -r submissions/v10_temp10 submissions/v37_penalty: configs/sampling.yaml 2a3 (+1줄)

zip: submissions/v37_penalty.zip 3045 B, sha256 5c18b7e2d07e496d954dda34a416588ffa4e06ecd1fa9f12bdb6c143dee44bc6 (2회 빌드 동일).

나머지 파일은 v10과 바이트 동일. LB·V4 미측정, 제출 여부는 사용자가 정한다.
