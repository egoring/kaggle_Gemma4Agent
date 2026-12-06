기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08).
**제출 금지(사용자가 "제출해줘"라고 하기 전까지). 카드 t_5b944d9c = 11/26 08:59 KST 마감 대비 2(미리 올려 두기)이고, GPU 점검(t_c660c85f)이 FAIL이면 이 번들은 쓰지 않는다(사용자 결정).**

바뀐 것 한 줄 (종류: LoRA): `agent.yaml` 3행에 `adapter: main_lora` 한 줄 + `adapters/main_lora/{adapter_config.json, adapter_model.safetensors}`(LoRA v6 ckpt_01000, rank 32 alpha 32, 층 30~59, q/o/down). 프롬프트·sampling·eval_config는 v10_temp10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v77_lora_v6:
  Only in submissions/v77_lora_v6: adapters
  agent.yaml: 3행에 `adapter: main_lora` 추가

어댑터 출처: 커널 weense/gemma4-lora-v6-tpu-train 출력(카드 t_7134c333, 2026-11-24 COMPLETE, 리뷰 승인)의 `ckpt_01000/`. 선택 규칙은 v4 사전 등록(final 검증손실 0.211347 > 체크포인트 최소 0.196949 × 1.05 = 0.206796 이면 최소 체크포인트). 사용자가 final로 override하지 않는 한 final(`b71da250…`)은 쓰지 않는다.
어댑터 파일은 git 제외(.gitignore `submissions/v77_lora_v6/adapters/`), sha256만 기록:
- adapter_config.json 9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837 (916 B)
- adapter_model.safetensors 8156ed9fab786d05a0b6d5c282aec74858203ea665508a8325cf2adb3b479a9c (108,980,640 B)

생성: `python3 -B src/make_v77_bundle.py`(폴더), `python3 -B src/build_zip.py submissions/v77_lora_v6 submissions/v77_lora_v6.zip`(zip).
zip: submissions/v77_lora_v6.zip 86,342,962 B, sha256 ff364d9ce4e7dd4ac3d7ae5db1e20ab31cc7e230ed2e600e0e3d9b18558ed32b, md5 965cf2b417a224ef7de28dd27fccba23 (압축 해제 108,986,785 B, 6파일). 두 번 만들어 sha 같음(Python 3.13.9/zlib 1.2.13 2회 + Python 3.12.15/zlib 1.3.2 1회).

v8_lora_c1과 다른 점(이유):
1. v8은 SequentialAgent(explore + coder)이고 어댑터는 `sub_agents/coder.yaml`(이름 `coder_lora`)에 붙었다. v77은 v10의 단일 에이전트라 루트 `agent.yaml`에 붙는다(이름 `main_lora`). 삽입 위치는 v21_loradummy·GPU 점검 어댑터 팔(`src/lora_v5/verify_template.py`)과 같다.
2. 어댑터가 rank 32, 108,980,640 B다(v8: rank 16, 90,099,408 B).
3. 어댑터 출처 커널이 `weense/gemma4-lora-v6-tpu-train`이고 경로가 `ckpt_01000/`다(v8: `weense/gemma4-lora-p1`, `adapters/coder_lora/`).
4. v8의 eval_config(60초/60회/5분/100턴) 대신 v10의 것(240초/28회/8분/80턴)을 쓴다. 기준 번들이 다르다.

한계:
- 이 번들은 V4 채점도 GPU 실행도 하지 않았다. 성능·속도 주장 없음. 어댑터가 vLLM에서 실제로 붙는지, 행동·시간이 어떤지는 GPU 점검 카드(t_c660c85f)가 확인한다.
- 런타임 게이트(§1-6): 같은 GPU 실행에서 잰 과제당 평균 에이전트 시간 ≤ 1.10 × v10은 아직 측정되지 않았다(빈 어댑터만 붙여도 1.12배 느려졌다는 G-1 측정이 있다). 이 게이트를 통과하기 전에는 제출 후보가 아니다.
- 제출 여부는 사용자가 정한다.
