측정 전용, 제출 금지, 기준 v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08).
이 번들은 대회에 제출하지 않는다. 제출 노트북도 만들지 않는다. V4 채점도 하지 않는다. 용도: G-1 커널(kernels/lorabench)의 부착 확인에서 하네스 Evaluator 가 어댑터 이름으로 요청하는지 보는 것뿐이다.

바뀐 것 한 줄 (종류: 어댑터 측정 전용): `agent.yaml` 에 `adapter: attnmlp` 한 줄 + `adapters/attnmlp/{adapter_config.json, adapter_model.safetensors}`(가짜 어댑터: rank 16, alpha 32, lora_A=작은 난수, lora_B=0, q/k/v/o + gate/up/down 410모듈, 244,982,384 B). 프롬프트·sampling·eval_config 는 v10_temp10 과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v21_loradummy:
  Only in submissions/v21_loradummy: adapters
  agent.yaml: 3행에 `adapter: attnmlp` 추가

어댑터 파일은 git 제외(.gitignore). 생성: `.venv_h0211/bin/python src/lora_dummy/make_dummy_adapter.py` (고정 seed 20261101, numpy PCG64).
- adapter_model.safetensors sha256 0848e4edea56dab9ea3e6c7b55404ee63c4e5e08f668d7161fadad9e83c6c062 (244,982,384 B), 구조 digest 6e0b4bee2361274bd71f55f335a6b22773945186f002910ddab71b0d067758c7
- adapter_config.json: r 16, alpha 32, target_modules [down,gate,k,o,q,up,v]_proj
검증: check_bundle.py(.venv) PASS, check_bundle_h0211.py(.venv_h0211, swegemma 0.2.11 / adk_submission 0.2.13) PASS, discover_adapters -> {'attnmlp': rank 16}.
zip: submissions/v21_loradummy.zip 87,516,603 B, sha256 50bcc66403524fb841f62a77817f46399fa56cf39590b87e3eaaaa687130ef8f, md5 5a727830aaa685ae3cb980582fb821ab (압축 해제 244,988,003 B, 6파일).
