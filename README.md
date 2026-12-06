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

## 시도한 방향

방향별 표(번들, 기준, 바꾼 것, 같은 조건 비교, LB, 판정)와 근거는 [docs/METHODS.md](docs/METHODS.md)에 있다.

- 공개 번들 교체(번들 5개): 공개 번들을 출발점으로 재측정했다. 공개 표기(0.12~0.18)보다 우리 값이 낮았고 기준은 v9로 잡았다.
- 예산(번들 11개): 시간·도구 호출 상한을 올렸다. V4 비교를 받은 번들은 없고 LB는 v10의 폭과 구분되지 않았다.
- sampling(번들 10개): temperature 1.0(v10)이 최종 후보가 됐다. top_p·top_k 변경은 앞서지 못했다.
- 프롬프트 규칙(번들 31개): V4 108 비교를 받은 것은 v12 하나(차이 없음)이고, GPU 소표본 비교는 v73(submit 경로만 통과)을 빼고 사전 등록 관문에서 닫혔다.
- 스킬(번들 5개): 위치 찾기는 오프라인에서 개선이 없었고, nav 스킬은 호출이 거의 실패했다.
- 도구·하네스 경로(번들 5개): 편집 경로, 그래프 도구 제거, 인자 가드. 그래프 도구를 뺀 v36이 private 0.20으로 가장 높았지만 같은 zip 재제출은 0.15였다.
- 서브에이전트(번들 2개): reviewer와 editor 모두 시간이 1.2배 넘게 늘어 닫았다.
- LoRA·학습(번들 5개, 학습 6회): 학습한 어댑터는 사전 고정 관문을 통과하지 못했고, v78은 V4에서 v10 44 대 v78 38로 손해였다.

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
  - [docs/METHODS.md](docs/METHODS.md) — 시도한 방향과 방법 전체 정리(방향별 번들 표, 검증 체계, 원자료 분석, 최종 선택)
  - [docs/actbatch_check.md](docs/actbatch_check.md) — v31·v32 비교 준비 확인
  - [docs/argtrace.md](docs/argtrace.md) — 도구 인수 깨짐 원인 역추적과 GPU 원문 재생
  - [docs/audit_cause.md](docs/audit_cause.md) — 공식 샌드박스와 로컬 채점이 갈린 원인 확인
  - [docs/audit_sandbox.md](docs/audit_sandbox.md) — Kaggle CPU 커널 129과제 채점과 로컬 채점 비교
  - [docs/convcue_analysis.md](docs/convcue_analysis.md) — 저장소 관례 단서 분석
  - [docs/eda_phase0.md](docs/eda_phase0.md) — 공개 과제 129개 구성 분석
  - [docs/external_data_survey.md](docs/external_data_survey.md) — 외부 궤적·과제 데이터 조사
  - [docs/fix_pairs.md](docs/fix_pairs.md) — 이슈–패치 쌍 데이터 정리
  - [docs/gemma4_작업총정리.md](docs/gemma4_작업총정리.md) — 작업 기록 전체(날짜순)
  - [docs/gold_traj.md](docs/gold_traj.md) — 정답 패치 기반 합성 궤적 생성기
  - [docs/harness_api.md](docs/harness_api.md) — 하네스 공식 함수 위치
  - [docs/indeprepro_analysis.md](docs/indeprepro_analysis.md) — 독립 재현 테스트 사전 분석
  - [docs/l1_harness_check.md](docs/l1_harness_check.md) — 서브에이전트 구조의 하네스 동작 조사
  - [docs/lora_p1.md](docs/lora_p1.md) — 시범 LoRA(P1) 준비 기록
  - [docs/lora_v3_data_survey.md](docs/lora_v3_data_survey.md) — LoRA v3용 공개 데이터 조사
  - [docs/lora_v3_s1_prep.md](docs/lora_v3_s1_prep.md) — LoRA v3 1단계 준비(중단)
  - [docs/lora_v4_prep.md](docs/lora_v4_prep.md) — LoRA v4 데이터 준비
  - [docs/lora_v5_prep.md](docs/lora_v5_prep.md) — LoRA v5 데이터 0~1단계(D0 미달로 중단)
  - [docs/lora_v6_prep.md](docs/lora_v6_prep.md) — LoRA v6 데이터 빌드
  - [docs/pub_ideas.md](docs/pub_ideas.md) — 공개 아이디어 조사와 실패 유형 재분석
  - [docs/public_notebooks.md](docs/public_notebooks.md) — 공개 노트북·번들 조사(Phase 0)
  - [docs/root_nosubmit_analysis.md](docs/root_nosubmit_analysis.md) — submit_patch가 없을 때 루트 행동 분석
  - [docs/sft_pipeline.md](docs/sft_pipeline.md) — 궤적을 SFT 대화로 바꾸는 변환 파이프라인
  - [docs/sibling_check.md](docs/sibling_check.md) — 형제 위치 누락 전제 확인
  - [docs/submission_mechanics.md](docs/submission_mechanics.md) — 제출 방식과 채점 비용 조사
  - [docs/v28_reviewtool_check.md](docs/v28_reviewtool_check.md) — v28 준비 확인(P1~P7)
  - [docs/valset_v1.md](docs/valset_v1.md) — 검증 세트 V1(대조군 채점 39과제)
  - [docs/valset_v2.md](docs/valset_v2.md) — 검증 세트 V2(47과제, 휠 보충)
  - [docs/valset_v3.md](docs/valset_v3.md) — 검증 세트 V3a·V3b(53·98과제)와 패치 채점기
  - [docs/valset_v4.md](docs/valset_v4.md) — 검증 세트 V4(108과제, 과제별 버전 고정)
  - [docs/wrongfix_analysis.md](docs/wrongfix_analysis.md) — 정답 파일을 건드렸는데 틀린 수정 29건의 유형
  - [docs/실험후보.md](docs/실험후보.md) — 초기 프롬프트·설정 실험 후보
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
