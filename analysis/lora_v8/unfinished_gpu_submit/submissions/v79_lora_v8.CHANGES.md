기준: v78_lora_v7 (zip sha256 c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e; 번들 본문은 v10_temp10 zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08 그대로).
**제출 금지(사용자가 "제출해줘"라고 하기 전까지). 이 번들은 LoRA v8 학습이 끝나야 완성된다(어댑터 없음). 사전 확인 카드 t_582015dc 의 G2·G3 가 미달이라 쓰이지 않을 가능성이 높다 — 사용자 결정 대기.**

바뀐 것 한 줄 (종류: LoRA): 어댑터(학습 궤적을 calls_total ≤ 28 로 거름; 레시피·하이퍼파라미터·손실 영역은 v7 그대로).
- 텍스트 부분(지금 있음): `agent.yaml` 3행에 `adapter: main_lora` 한 줄(v10_temp10 대비 diff 1줄). 프롬프트·sampling·eval_config 는 v10_temp10 과 바이트 동일.
- 어댑터(학습 뒤): `adapters/main_lora/{adapter_config.json, adapter_model.safetensors}` = 커널 weense/gemma4-lora-v8-tpu-train 출력 `ckpt_final/`. 인자로 받은 sha256 과 대조한 뒤에만 복사한다(`src/make_v79_bundle.py --adapter-dir ... --adapter-sha ... --config-sha ...`). 어댑터 파일은 git 제외(.gitignore).
- zip 은 학습 뒤에 만든다: `python3 -B src/build_zip.py submissions/v79_lora_v8 submissions/v79_lora_v8.zip` (sha 는 이 파일에 그때 적는다).

학습 데이터: data/lora_v8_ds (weense/gemma4-lora-v8-data, 비공개; 업로드 전). 교사 49/593 + native 82/87 궤적, 편집 단계 39/672, 창 1338. 근거·수치는 analysis/lora_v8/ 와 docs/gemma4_작업총정리.md 의 LoRA v8 준비 절.
노트북: kernels/submit_v79_lora_v8 (`src/make_submit_v79_kernel.py`, 어댑터 sha 를 인자로 받음). GPU 108과제 커널: `src/make_v4sub_v78_kernel.py --set v8full --v8-sha <zip sha>` (v8 팔만; base 비교 = results/v4full_v78/v4_grade_base.jsonl).

한계:
- 학습도 GPU 실행도 V4 채점도 하지 않았다. 성능·속도 주장 없음. 런타임 게이트(§1-6): 같은 GPU 실행에서 과제당 평균 에이전트 시간 ≤ 1.10 × v10 은 미측정(빈 어댑터만으로도 1.12배 느려졌다는 G-1 측정이 있다).
- 제출 여부는 사용자가 정한다.
