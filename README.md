# Gemma 4 Developer Agent — 321위/7,142팀 은메달 (Kaggle 2026)

Google - The Gemma 4 Developer Agent Competition에 개인으로 참가해 낸 제출물, 검증 도구, 실험 기록을 모은 저장소다.

## 결과

- 대회: Google - The Gemma 4 Developer Agent Competition, 개인 참가
- 최종 321위/7,142팀(상위 4.5%), 은메달, private 0.17
- 최종으로 고른 2개
  - v10_temp10 `57042593` (public 0.17 / private 0.17)
  - v12_noscratch `57138844` (public 0.17 / private 0.13)
- 우리 제출 중 private 최고는 v36_nograph `58039502`(0.17 / 0.20)였다. 같은 zip을 다시 낸 `58289506`은 0.17 / 0.15였다.

## 접근

- 모델과 하네스는 고정이고, 바꿀 수 있는 것은 zip 안의 설정 파일뿐이다.
- 공개 Budget-Fit 번들(v9, Apache-2.0)에서 출발했다. 출처와 라이선스는 [NOTICE.md](NOTICE.md) 7절에 있다.
- v10은 temperature를 0.2에서 1.0으로 바꿨다. v12는 v10에 "임시 파일 금지" 프롬프트 규칙을 더했다.
- 번들마다 한 종류만 바꾸고(프롬프트 / eval_config / sampling / 스킬 / 서브에이전트 / LoRA), 바뀐 것은 `submissions/v<N>_<이름>.CHANGES.md`에 기준 번들과 함께 적었다.

## 검증 체계

- 공개 과제 108개 로컬 판정 세트(V4: fastapi 60, rich 45, requests 2, httpx 1)
- Kaggle L4×4에서 패치를 만들고, 로컬 Docker로 채점했다.
- 같은 커널 안에서 순서를 엇갈려 A/B를 돌렸다.
- 판정 규칙: Δ≥3이고 단측 부호검정 p<0.10. HARM 규칙: L−W≥3이고 p<0.10. 둘 다 결과를 보기 전에 고정했다.
- 측정값
  - v78(LoRA v7): 38 대 44, W2 L8, p 0.055 → HARM
  - v12 대 v10: 45 대 41, W6 L2, p 0.145 → 차이 없음
  - 같은 v10을 날짜만 바꿔 돌렸을 때 9/108(8.3%)이 갈렸다.

## 안 된 것

- LoRA 6회(SFT 5회, RFT 1회): 10월 시범 학습 1회(`gemma4-lora-p1`, 어댑터 제출 LB 0.08)와 11월 TPU 학습 5회(v3~v7, v4만 RFT)
- 예산 변경(도구 34·40회, 시간 10·12분)
- 위치 찾기·탐색 스킬
- 다중 에이전트·리뷰어 서브에이전트

각각 LB나 V4에서 잡음 범위이거나 손해였다.

## 실패 분석 (11/26 v10 실행, V4 108과제)

- 정답 패치의 추가(+) 줄이 5줄 이하인 과제는 68%(32/47), 20줄을 넘는 과제는 5%(2/37)를 풀었다.
- 예산 경고(18번째 호출) 때 아직 소스를 고치지 않은 과제가 37개였고, 그중 5~7개만 풀렸다.
- 남은 예산을 알려 주는 `get_status`는 106과제 중 8개에서만 불렸다.

## 교훈

- public과 private: 우리 v9 이후 제출 33개 안에서는 상관이 0.03이었다. v1~v8까지 넣은 42개에서는 0.79다. public은 세대 간 차이는 가려냈지만, 같은 계열 안의 차이는 가려내지 못했다.
- 같은 zip을 여러 번 냈을 때 private이 v10(3회)은 0.10~0.17, v69(4회)는 0.10~0.17, v36(2회)은 0.15~0.20으로 흔들렸다.
- 프롬프트의 숫자 기준은 모델이 실제로 볼 수 있는 신호에 묶어야 한다.

## 저장소 구조

- `src/` — 번들 zip 빌드(`build_zip.py`), 번들 점검(`check_bundle.py`), 패치 채점(`grade_patches_v3.py`), Kaggle 커널 생성기(`make_*_kernel.py`), LoRA 데이터 변환·학습 코드(`lora_*/`)
- `tests/` — `src/`와 분석 스크립트의 단위 테스트
- `submissions/` — 우리가 바꾼 번들(프롬프트, `agent.yaml`, `eval_config.yaml`, 샘플링 설정, 스킬)과 번들별 `*.CHANGES.md`
- `kernels/` — 최종 제출 커널 2개(v10, v12)와 V4 A/B 커널
- `analysis/` — 실험별 분석·요약 스크립트와 보고서(결과 파일은 넣지 않았다)
- `docs/` — 검증 세트 설명, 분석 문서, 제출 방식 메모, 작업 기록(작업 기록에는 칸반 카드 id와 봇 이름이 남아 있다)
- `LICENSE`, `NOTICE.md` — 라이선스와 외부 자료 출처

## 재현

- 번들 zip 만들기: `src/build_zip.py`
- 패치 채점: `src/grade_patches_v3.py`. 대회 데이터(과제, 스냅샷, 휠)는 Kaggle 대회 페이지에서 직접 받아야 한다.
- `tests/v4ab12`, `tests/v4one`, `tests/v4sub_v78`는 `data/valset/valset_v4.txt`(과제 id 목록, 이 저장소에 없음)가 있어야 수집된다. 없으면 수집 단계에서 `FileNotFoundError`가 난다.
- 문서 안의 경로는 `~/`로 바꿔 두었다. 원래 작업 폴더는 `~/kaggle/gemma4-agent`다.

## 포함하지 않은 것

- 대회 데이터(과제 원문, 정답·테스트 패치, 스냅샷, 휠). 과제 id(공개 GitHub PR 번호 기반)는 문서와 `kernels/v4ab12_k*` 안에 남아 있다. 별도 목록 파일(`data/valset/*.txt`, `configs/valset_*_envs.json`)은 넣지 않았다.
- 모델 궤적·로그
- LoRA 어댑터
- 외부 원본 번들(링크만, 이 저장소에는 넣지 않았다)
  - `v1_public_top`: https://www.kaggle.com/code/romanrozen/gemma-eda-baseline-for-a-start-lb-top-1 , https://www.kaggle.com/code/lucifer19/black-cat-swe-agent-pack-instinct (라이선스 표기 없음)
  - `v5_hsiaosuan013`: https://www.kaggle.com/code/hsiaosuan/gemma-developer-agent-0-13-submission (Apache-2.0)
  - `v9_budgetfit`: https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent (Apache-2.0)
  - `v13_pub022`: https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2 (Apache-2.0)
  - `v48_idris24`: https://www.kaggle.com/datasets/muhammedidris28/gemma4-agent-runs (Apache-2.0)
- 외부 코드 사본(`vendor/`, `analysis/argtrace/vendor/`)
  - gemma4-swe-kit: https://github.com/damsolanke/gemma4-swe-kit (Apache-2.0)
  - vLLM: https://github.com/vllm-project/vllm (Apache-2.0). `analysis/argtrace/vllm_shim.py`가 일부를 복사했고 출처는 [NOTICE.md](NOTICE.md)에 있다.
- 외부 공개 노트북 사본(`pub_ideas/`, `pub_valset/`)은 넣지 않았다.

그 밖에 이 저장소에 있는 파일이 쓴 외부 자료의 출처와 라이선스는 [NOTICE.md](NOTICE.md)에 있다.

## 라이선스

Apache-2.0. [LICENSE](LICENSE)와 [NOTICE.md](NOTICE.md)를 참고한다.
