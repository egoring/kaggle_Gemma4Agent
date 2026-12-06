기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08).
**제출 금지(사용자가 "제출해줘"라고 하기 전까지). 카드 t_364ba353 = 11/26 08:59 KST 마감 대비 2(미리 올려 두기)이고, GPU 점검(t_d166296b)이 FAIL이면 이 번들은 쓰지 않는다(사용자 결정).**

바뀐 것 한 줄 (종류: LoRA): `agent.yaml` 3행에 `adapter: main_lora` 한 줄 + `adapters/main_lora/{adapter_config.json, adapter_model.safetensors}`(LoRA v7 ckpt_final, rank 32 alpha 32, 층 30~59, q/o/down). 프롬프트·sampling·eval_config는 v10_temp10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v78_lora_v7:
  Only in submissions/v78_lora_v7: adapters
  agent.yaml: 3행에 `adapter: main_lora` 추가

어댑터 출처: 커널 weense/gemma4-lora-v7-tpu-train v1 출력(카드 t_d3916b4f, 2026-11-25 COMPLETE, 리뷰 r1 승인, T1 PASS)의 `ckpt_final/`. 선택 규칙은 v7 사전 등록(final native 검증 손실 0.202779 ≤ 0.2398 = 기준 0.19183 × 1.25 이면 final; 1.05배 규칙은 쓰지 않음). 값은 부모 카드 리뷰어 코멘트가 Kaggle 출력을 따로 받아 다시 계산해 고정한 것이다.
어댑터 파일은 git 제외(.gitignore `submissions/v78_lora_v7/adapters/`), sha256만 기록:
- adapter_config.json 9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837 (916 B, v6 어댑터와 바이트 같음)
- adapter_model.safetensors 2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478 (108,980,640 B)

생성: `python3 -B src/make_v78_bundle.py`(폴더), `python3 -B src/build_zip.py submissions/v78_lora_v7 submissions/v78_lora_v7.zip`(zip).
zip: submissions/v78_lora_v7.zip 86,316,969 B, sha256 c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e, md5 50db7df09e2162a12d66ae11d313b499 (압축 해제 108,986,785 B, 6파일). 세 번 만들어 sha 같음(anaconda Python 3.13.9 두 번 + Homebrew Python 3.13.18 한 번).

v8_lora_c1과 다른 점(이유):
1. v8은 SequentialAgent(explore + coder)이고 어댑터는 `sub_agents/coder.yaml`(이름 `coder_lora`)에 붙었다. v78은 v10의 단일 에이전트라 루트 `agent.yaml`에 붙는다(이름 `main_lora`). 삽입 위치는 v77_lora_v6·v21_loradummy·GPU 점검 어댑터 팔(`src/lora_v7/verify_template.py`)과 같다.
2. 어댑터가 rank 32, 108,980,640 B다(v8: rank 16, 90,099,408 B).
3. 어댑터 출처 커널이 `weense/gemma4-lora-v7-tpu-train`이고 경로가 `ckpt_final/`다(v8: `weense/gemma4-lora-p1`, `adapters/coder_lora/`).
4. v8의 eval_config(60초/60회/5분/100턴) 대신 v10의 것(240초/28회/8분/80턴)을 쓴다. 기준 번들이 다르다.
(v77_lora_v6과의 차이는 체크포인트(ckpt_01000 → ckpt_final)와 출처 커널(v6 → v7)뿐이다. 번들 본문은 v10_temp10 그대로.)

한계:
- 이 번들은 V4 채점도 GPU 실행도 하지 않았다. 성능·속도 주장 없음. 어댑터가 vLLM에서 실제로 붙는지, 행동·시간이 어떤지는 GPU 점검 카드(t_d166296b)가 확인한다.
- 런타임 게이트(§1-6): 같은 GPU 실행에서 잰 과제당 평균 에이전트 시간 ≤ 1.10 × v10은 아직 측정되지 않았다(빈 어댑터만 붙여도 1.12배 느려졌다는 G-1 측정이 있다). 이 게이트를 통과하기 전에는 제출 후보가 아니다.
- 제출 여부는 사용자가 정한다.
