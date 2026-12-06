기준 v78_lora_v7(zip c3e67d79), 바뀐 것 = eval_config max_tool_calls 28→30 한 줄. 근거 t_582015dc
기준: v78_lora_v7 (zip sha256 c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e). 이 번들 zip: submissions/v79_lora_v7_tools30.zip 86,316,970 B, sha256 fb22712fc36ab93a27693e5ee2f4cf753123c2eb5a42b3cfba080f3e5a07a21b, md5 17a67c136be532d44ecc2696f9da2a25 (세 번 빌드 중 2회 + 노트북 모의 실행 2회 sha 같음).
**제출 금지(사용자가 "제출해줘"라고 하기 전까지). 카드 t_9cc044d6는 준비만 한다. 제출 여부는 v78 1회차 LB(58940288)를 본 뒤 사용자가 정한다.**

종류: eval_config (v78 기준). 탐색용. AGENTS §3.5 이탈: v10 기준으로는 LoRA와 eval_config 두 가지가 바뀐다 — 사용자 override는 제출할 때 기록한다.

diff -r submissions/v78_lora_v7 submissions/v79_lora_v7_tools30:
  eval_config.yaml 3행: `max_tool_calls: 28` → `max_tool_calls: 30`
(어댑터 `adapters/main_lora/*`는 v78과 바이트 같음: adapter_model.safetensors 2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478, adapter_config.json 9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837. git 제외: .gitignore `submissions/v79_lora_v7_tools30/adapters/`)

가설: 도구 상한을 2회 늘리면 도구 상한 손실이 일부 줄어든다(V4 108: v78 도구 상한에 걸린 실행 36→42, v10만 푼 8과제 중 3과제가 도구 상한).
한계: V4 채점·GPU 실행 없음. 성능·속도 주장 없음. 런타임 게이트(§1-6, ≤1.10×v10)는 미측정(v78 V4 108 시간비 1.114).
생성: `cp -Rp submissions/v78_lora_v7 submissions/v79_lora_v7_tools30` 후 eval_config 한 줄, zip은 `python3 -B src/build_zip.py submissions/v79_lora_v7_tools30 submissions/v79_lora_v7_tools30.zip`.
