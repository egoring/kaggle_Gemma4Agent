# P1 시범 LoRA — 준비 기록 (카드 t_9540641e, CPU 준비 단계, push·GPU 없음)

목적: coder 단계의 "정확한 수정 형식"을 학습한 LoRA를 Kaggle L4×4에서 학습 → 같은 커널에서 vLLM(w4a16-ct)에 부착 → 오프라인 평가(S6) + 12과제 하네스(S7). 제출 1회 전에 효과 가능성을 본다.
이 문서는 **준비(CPU)까지의 사실**만 적는다. GPU 결과는 아직 없다.

## 1. 버전표와 근거 (2-1)

| 패키지 | 고른 값 | 근거 |
|---|---|---|
| vllm | 0.19.1 (대회 wheelhouse, 건드리지 않음) | 3차 traj12 로그 `A_env versions` = swegemma 0.2.7, adk-submission 0.2.12, vllm 0.19.1, torch 2.10.0+cu128, google-adk 1.36.1, litellm 1.82.4, safetensors 0.8.0 |
| torch | 2.10.0+cu128 (이미지 것, 건드리지 않음) | vllm 0.19.1 이 `torch==2.10.0` 을 요구(PyPI requires_dist). 학습 커널에서 torch 를 바꾸지 않는다 |
| transformers | 5.13.1 (wheelhouse) | wheelhouse 에 있고 vllm 이 `!=5.0~5.5.0,>=4.56` 을 요구(범위 안). Gemma 4(`transformers/models/gemma4`)를 포함. 로컬 사전검증도 5.13.1 |
| tokenizers | 0.22.2 (wheelhouse) | transformers 5.13.1 와 한 묶음 |
| safetensors | 0.8.0 (wheelhouse) | traj12 와 같음 |
| bitsandbytes | 0.46.1 (wheelhouse) 우선 | 카드 원칙: wheelhouse 와 충돌하지 않는다. 노트북 S1 에서 GPU 4bit 자체시험(`BNB_OK`)을 하고 **실패할 때만** 인터넷으로 최신(`-U`)을 설치해 재시험, 근거는 run_meta 에 남긴다 |
| peft | 0.21.2 (인터넷, `--no-deps`) | wheelhouse 에 없음. 로컬 사전검증과 같은 버전. torch/transformers 를 끌어오지 않게 `--no-deps` |
| accelerate | 1.15.0 (인터넷, `--no-deps`) | `device_map="auto"`·`max_memory` 에 필요. 로컬 .venv 와 같은 버전 |

- 이미지(docker_image 37c64f7d…, py3.12)에 peft/accelerate 가 이미 있는지는 **GPU 없이는 확인 못 했다**(traj12 로그에 pip list 가 없다). 그래서 S1 이 설치 후 `pip list --format=freeze` 를 `pip_freeze.txt` 로 남긴다.
- 로컬 재현 환경: `.cache/venv_p1`(py3.12) = torch 2.14.1·transformers 5.13.1·tokenizers 0.22.2·safetensors 0.8.0·peft 0.21.2·accelerate 1.15.0 + 대회 하네스 5개 wheel. **torch 만 이미지(2.10.0)와 다르다**(로컬 mac CPU 휠 설치 제한). 모듈 이름·키 형식·PEFT 동작은 torch 버전에 의존하지 않는다고 보지만 **미확인**이다(2-3 이 확인한 것은 transformers 5.13.1 + peft 0.21.2 조합).
- 한계: 이미지의 torch 2.10.0 에서 bnb 0.46.1 4bit 가 Gemma4 를 실제로 로드하는지는 S2 가 처음 확인한다(CPU 불가).

## 2. 학습 데이터 변환 (2-2) — `src/sft/build_lora_train.py`

- 입력(sha 일치 assert): C1 학습 790(`c0c7b648…`), B coder_only 63(`9129e67f…`), 평가 206(`d8d4deb6…`, 학습 제외).
- **렌더링이 학습 입력 그대로가 되도록 한 것(서빙 경로와 같게)**
  1. 템플릿 = **서빙 모델(w4a16-ct v2)이 실제로 싣고 있는 `chat_template.jinja`**(`src/sft/gemma4_serve_chat_template.jinja`, sha `94899c0f…`). 기존 vendored 템플릿(`gemma4_chat_template.jinja`, HF 공개본 18,683 B)과 **문자열이 다르다**(16,934 B). 두 템플릿으로 1,059개 전부 렌더해 보니 이 데이터에서는 출력이 같았다(`render_serve_vs_vendored_hf_differs` 0/853).
  2. `tools` = coder 가 하네스에서 실제로 받는 도구 선언 **9개**: read_file, edit_file, run_command, get_status, submit_patch + SkillToolset 도구 4개(list_skills, load_skill, load_skill_resource, run_skill_script). `src/sft/extract_coder_tools.py` 가 v5 번들을 `compile_submission` 으로 컴파일하고 ADK Runner 를 스텁 모델로 돌려 coder 에게 **실제 도착한 `LlmRequest`** 에서 `_function_declaration_to_tool_param`(LiteLLM→vLLM 으로 나가는 형식)으로 뽑는다. `data/lora_p1/coder_tools.json`.
  3. system = 데이터의 system 지시문 + **ADK 가 붙이는 꼬리**(`You are an agent. Your internal name is "swe_agent"…` + 스킬 지시문, 1,484자). 같은 `LlmRequest` 에서 캡처해 `coder_system_wrap.json` 에 저장(`pre`="" / `post`). 캡처한 system_instruction 이 `pre + 렌더된 system.md + post` 와 **정확히 일치**하는 것을 assert.
  4. `enable_thinking=False`(v5 coder 는 include_thoughts false). 서빙 시 첫 생성 위치는 `<|turn>model\n<|channel>thought\n<channel|>` 뒤이므로 학습 텍스트의 첫 model 턴 앞에 같은 접두를 넣고 **손실 0**. 검사: 첫 assistant 직전까지 `add_generation_prompt=True` 렌더 == 학습 텍스트 접두사 853/853.
- 손실 마스크: assistant 가 생성하는 구간만 1 — 도구 호출 블록(`<|tool_call>…<tool_call|>`) + 이어지는 `<|tool_response>` 여는 토큰(vLLM 이 이 토큰=eos 50 에서 생성을 멈춘다), 마지막 문장 + `<turn|>`. `response:NAME{…}<tool_response|>`(도구 결과)·system·user 는 0.
- 토크나이저 = 서빙 모델 `tokenizer.json`(Kaggle 모델 v2 에서 파일만 받음, 학습 베이스와 sha 동일 `cc8d3a0c…`).

### 측정 결과(`data/lora_p1/manifest.json`, `results/lora_p1_cpu/build_lora_train.log`)
| 항목 | 값 |
|---|---|
| 후보 | 853 (C1 790 + B 63) |
| 포함 | **802** (C1 746 + B 56) |
| 제외(길이 > 8192) | **51** (C1 44 + B 7). 자르지 않고 제외 |
| 토큰 분포, 전체 후보 853 | 최소 2,893 / 중앙값 5,042 / p95 8,398 / 최대 20,347 / 평균 5,387 (소스별 중앙값/p95/최대: C1 4,959/8,359/20,347, B 6,370/9,577/12,673) |
| 토큰 분포, 포함 802 | 최소 2,893 / 중앙값 4,945 / p95 7,264 / 최대 8,147 / 평균 5,083 |
| 학습 토큰 합 / 손실 토큰 합 | 4,076,740 / 294,545 (7.2%) |
| 도구 선언이 들어간 샘플 | 853/853 (100%) |
| 마스크 구조 | 실패 0 (마스크 구간 수 = 도구 호출 수 + 1, 마지막 구간 = 최종 문장 + `<turn|>`, 첫 model 턴 앞 마스크 0, 토큰이 마스크 경계에 걸침 0) |
| 마스크 1 토큰만 디코드 → 파서 왕복 | 4,059/4,059 |
| 렌더 → gemma4 파서 왕복(k/k) | 4,059/4,059 (파서는 transformers 의 gemma4 `response_template`; **실제 vLLM gemma4 파서는 로컬에 없다**) |
| V2 겹침 | 0 (학습 853 + 평가 206 = 1,059 모두; `trace_to_sft.v2_overlap_reason`(B 의 공개 id 형식) + `c1_contamination_check` 규칙(C1: 저장소 이름 끝·id 접두·저장소+번호) + `## Hints:` 0; 학습↔평가 instance 겹침 0, C1 저장소 겹침 0) |
| train.jsonl sha256 | `1290d1eda588069630f7268024d38b0a077cafa1649fb985d772f8dec610ef7e` (802줄, 42.7 MB) |
| eval.jsonl sha256 | `1a4f6742a219f31ce92e91b01ea9c3f523d00ded6afc6fbfe3d16ccf92205fe0` (206줄, 17.7 MB) |

- 입력 out.jsonl 의 `tools` 필드는 1,059줄 전부 None 이었다(카드 경고 확인). 변환 후 학습 텍스트에는 9개 선언이 모두 들어 있다.
- 평가 레코드: 첫 `edit_file` 직전까지의 대화(마지막 메시지는 read_file 결과) + 정답 편집 + **파일 원문(243개 파일 전부 확보)**. 정답 편집을 하네스 `edit_file` 함수로 원문에 적용하면 206/206 성공. 프롬프트 토큰 중앙값 4,135 / p95 6,859 / 최대 13,893(서빙 `max-model-len` 32768 안).
- 알려진 한계: B 56개는 공개 129과제 중 V2 를 뺀 과제의 **정답 패치로 만든 합성 궤적**이다. C1 은 사람이 쓴 이슈·PR 패치에서 만든 합성 궤적(시행착오 없음, 작은 트리 7~12줄)이라 실제 입력 분포(트리 큼, 도구 결과가 길다)와 다르다 — S6 이 이것을 서빙 모델에서 잰다.

## 3. 학습 경로 사전 검증 (2-3) — `src/lora_p1/cpu_precheck.py`

실제 Gemma 4 31B config(Kaggle 학습 베이스 사본, 학습 베이스·서빙 모델 config 둘 다 받아 비교)에서 `num_hidden_layers=2`, `layer_types=[sliding, full]`, 나머지(vision tower 27층 `Gemma4ClippableLinear` 189개, `attention_k_eq_v=True` 등) 유지한 무작위 초기화 `Gemma4ForConditionalGeneration`(3.0B 파라미터)을 만들고 **커널과 같은 함수**(`src/lora_p1/train.py`)로 실행. 결과: `results/lora_p1_cpu/precheck.json`(`ALL_OK: true`).

| 확인 | 결과 |
|---|---|
| PEFT 가 잡은 모듈 | **7개**: layer0 q/k/v/o + layer1 q/k/o. 기대값 = config 로 계산(2층 × 4 − full 층의 v_proj 없음 1) = 7, **이름까지 정확히 일치**. 전부 `Linear`. vision `Gemma4ClippableLinear` 189개는 **0개** 잡힘(정규식 `.*language_model.*\.self_attn\.(q\|k\|v\|o)_proj`) |
| 31B 실제 config 기준 기대 모듈 수 | 230 = 60×4 − 10(full 층 v_proj 없음). 3차 traj12 에서 vLLM 이 받은 어댑터와 같은 수(테스트 고정) |
| 손실 동등성 | 마스크 위치만 `lm_head`+softcap+CE 를 계산하는 `masked_lm_loss`(8192×262144 전체 로짓을 만들지 않으려고) == HF 표준 전체 로짓 손실: 28.9636 vs 28.9636, 차이 0.0 |
| 3스텝 loss | 29.1883 → 29.1779 → 29.1026 (fp32, 2샘플/스텝, lr 1e-4, 무작위 가중치라 값 자체에 의미 없음 — **유한값**과 변화를 본 것). 모든 grad_norm 유한(3.22/2.39/2.50) |
| grad 위치 | 학습 가능 텐서 14개 전부 `lora_*`, 비-LoRA grad **0**, 비-LoRA 파라미터 변화 **0**, LoRA 텐서 14/14 갱신. (첫 backward 에서 lora_A grad 는 0: B 가 0 으로 초기화돼서 정상) |
| 저장 키 패턴 일치 | **14/14 = 100%** (`^base_model\.model\.model\.language_model\.layers\.(\d+)\.self_attn\.(q\|k\|v\|o)_proj\.lora_(A\|B)\.weight$`). `save_pretrained` 원본 키가 이미 이 형식이라 변환 불필요(그래도 `.default` 가 끼는 경우의 `convert_key` 와 테스트를 둠) |
| adapter_config | r 16, alpha 32, dropout 0.05, target_modules [k,o,q,v]_proj, base_model_name_or_path `gemma-4-31b-it-qat-w4a16-ct`, 나머지는 vLLM 이 이미 받은 traj12 어댑터 형식으로 정리 |
| 저장 dtype | bfloat16 (export 가 변환). 로컬 fp32 검증은 이 변환 경로를 지난다 |
| `discover_adapters` + `VllmServer.build_cmd()` | 어댑터 이름 `coder_lora`, rank 16 인식. 명령 끝: `--enable-lora --max-loras 1 --max-lora-rank 16 --lora-modules coder_lora=<경로>` (기본 서버 인자 위에 붙음; 전문은 `precheck.json` → `build_cmd.cmd`) |

- **bf16 + gradient checkpointing 경로**(GPU 에서 쓰는 dtype 구성): CPU 에서 262k 어휘·21504 MLP 폭 bf16 행렬곱이 너무 느려(13분 무출력) 어휘 4096·MLP 폭 512 로 줄여 따로 확인(`src/lora_p1/cpu_precheck_bf16.py`, `results/lora_p1_cpu/precheck_bf16.json`·`.log`; attention q/k/v/o 크기·모듈 이름·구조·`use_reentrant=False` gradient checkpointing 은 그대로). 결과 `ALL_OK: true`: 베이스 bf16 + **PEFT 가 LoRA 파라미터를 fp32 로 올림**, 2스텝 loss 29.54/29.91(유한) grad_norm 12.9/15.0, 비-LoRA grad 0, PEFT 7모듈(기대 7), 저장 dtype **bfloat16**, 키 14/14. 이 확인은 어휘·MLP 폭을 줄인 모델이라 메모리·속도는 아무것도 말해 주지 않는다.
- 미확인: 4bit(bnb) 로드, `device_map="auto"` 4장 분할, CUDA OOM — 커널 S2 가 처음 확인한다.

## 4. 커널 `kernels/lora_p1/` (2-4) — 생성기 `src/make_lora_p1_kernel.py`

- 메타(`kernel-metadata.json`): id `weense/gemma4-lora-p1` private, enable_gpu, **enable_internet true**, docker_image `…37c64f7d…`(traj12 와 같음), machine_shape NvidiaL4, competition `gemma-4-developer-agent`, dataset_sources `metric/gemma-4-developer-agent-wheelhouse` + `weense/gemma4-lora-p1-data`, model_sources `google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2`(학습 베이스; `kaggle models instances get` 으로 존재·v2·Apache 2.0·62.6 GB 확인) + `google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2`(서빙; traj12 와 같은 문자열).
- 서버·하네스 코드(make_vllm_cfg, build_eval_config, applied_settings, run_one, 진단 헬퍼)는 `make_traj12_kernel.py`(315fe51)에서 가져왔다. 학습·평가 함수 소스(`src/lora_p1/{train,run_train,offline_eval}.py`)와 v8 번들 파일은 노트북에 **그대로 내장**(테스트가 바이트 일치 확인).
- 단계 상한(모두 `run_meta.json` 에 시작·끝 시각과 결과를 바로 기록):

| 단계 | 상한 | 내용 |
|---|---|---|
| S1 환경 | 20분 | wheelhouse 설치, peft/accelerate 설치, 버전·GPU 4개·bnb 자체시험·경로 확인. 문제 있으면 ABORT |
| S2 스모크 | 45분(로드 포함) | 4bit nf4+double quant+bf16 compute, device_map auto 4장(GPU당 19 GiB 상한), gradient checkpointing, 가장 긴 4개 + 무작위 16개로 **10 optimizer step**(accum 2). 통과 = 10 step 모두 loss/grad 유한, OOM 0, 비-LoRA grad 0. 실패 → `ABORT`, 이후 전부 건너뜀(로그·run_meta 보존) |
| S3 본 학습 | 5시간 | 같은 프로세스에서 이어서(31B 를 두 번 읽지 않음). LoRA 재초기화 후 1 epoch(802샘플=51 optimizer step), lr 1e-4 cosine, warmup 3%, accum 16, max_len 8192, seed 0. **상한에 닿으면 데이터를 줄이지 않고 그 시점에서 멈추고** 체크포인트 사용(`partial` 기록). 50 step 마다 + 30분마다 어댑터 저장(최신 2개 유지). 스모크 샘플당 시간으로 예상 완료 시각 계산 후 `run_meta` 기록 |
| S4 어댑터 | 10분 | 키 100%·config·rank 16·230모듈·lora_B 비영·NaN 없음·번들 3 GiB 미만·`validate_directory`·`discover_adapters` |
| S5 서빙 | 30분 | 학습 프로세스 종료 후 GPU 메모리 해제 대기 → 채점기와 같은 `VllmServer`(w4a16-ct, LoRA 1개 rank 16) → `served_model_ids` 에 `coder_lora`, KV 토큰 수, 진단 3줄, base vs lora 출력 차이 |
| S6 오프라인 평가 | 45분 | 206개, base vs `coder_lora`, temperature 0, top_p 0.95(v5 sampling), thinking 끔, **같은 서버**에서 `model` 이름만 바꿔 호출. 지표 a/b/c/d + 쌍 비교. `offline_eval.json`, `offline_eval_per_task.jsonl` |
| S7 12과제 | 50분 | S5 통과 시에만. traj12 와 같은 12과제·같은 예산·같은 subprocess 샌드박스, 번들 = v5 + coder `adapter: coder_lora`. 해결 수·빈 패치·형식 오류를 기준(4/12, 빈 패치 2)과 나란히 기록 |
| S8 산출물 | — | 어댑터(`adapters/coder_lora/`), run_meta, loss_curve, offline_eval, traj12 결과, 서버 로그 |

- **상한 합 계산**: S1 20 + S2 45 + S3 300 + S4 10 + S5 30 + S6 45 + S7 50 = **500분 = 8.33시간 ≤ TOTAL_LIMIT 9시간**(Kaggle 12시간 한도 안). 학습 감시 루프는 전체 경과가 `TOTAL_LIMIT − 3시간`(6h)을 넘으면 학습 프로세스를 끊어 후속 단계 몫을 남긴다. 테스트(`test_stage_limits_fit_total_limit`)가 합을 고정.
- **DRYRUN 통과 로그**(로컬 CPU, 2-layer 무작위 모델·학습 샘플 6개·서버 없음, `results/lora_p1_cpu/dryrun.log`, 최종 소스로 재실행): `S1_env END ok → S2_smoke ok(91s) → S3_train ok(257s) → S4_adapter ok(260s) → S5_serve(skip, 서버 cmd 검사 ok) → S6_offline ok → S7_harness ok(Evaluator 생성만) → DONE 259.9s`. S4 가 학습이 쓴 어댑터를 다시 읽어 키 100%·rank 16·`validate_directory`·`discover_adapters` 를 통과했고, S6 은 가짜 응답(base=텍스트만, lora=정답 첫 편집)으로 a/b/c/d/d2·쌍 비교·판정 규칙 경로를 끝까지 탔다(값 자체에는 의미 없음). S5 DRYRUN 서버 명령: `--enable-lora --max-loras 1 --max-lora-rank 16 --lora-modules coder_lora=…`. **실제 서버 기동·4bit 로드·device_map·학습 속도·S7 과제 실행은 DRYRUN 이 확인하지 못한다.**
- 쿼터 예상(카드 §3-3 그대로): 실제 3.5~6.5h → L4×4 2배 차감 7~13h, 상한 시 최대 18h. **S3 이 실제로 상한에 닿을 가능성이 있다**(아래 §7 위험).

### 지표 정의(`src/lora_p1/offline_eval.py`, 분모 = 평가 레코드 206, 실패는 0 으로 센다)
- (a) 파싱 성공: 도구 호출 ≥1개, 전부 알려진 도구 이름 + JSON 객체 인자, 본문에 닫히지 않은 `<|tool_call>` 없음.
- (b) 첫 호출이 edit_file.
- (c) old_string 이 파일 원문에 `str.count == 1`(하네스 `edit_file` exact 단계와 같음). 조건부 값(첫 호출이 edit_file 인 것 중)도 같이 기록.
- (d) 모델 편집을 하네스 `edit_file` 과 같은 함수로 적용한 결과와 정답 편집 전부를 적용한 파일의 `difflib` 줄 유사도 평균. 편집 없음/적용 실패는 원본 그대로로 계산. 비교 파일 = 모델이 편집한 파일이 정답이 건드린 파일이면 그 파일, 아니면 정답의 첫 파일.
- ⚠️ **(d)는 포화된다**(전체 206개, `results/lora_p1_cpu/eval_reference_values.json`): "아무 편집도 안 함"(noop)의 (d) 평균이 이미 **0.9645**, 정답의 **첫 편집만** 적용하면 **0.9854**(= 한 턴 생성의 이론적 최대; 116/206 과제는 정답이 편집 2회 이상이라 한 턴으로는 1.0 이 못 된다). 즉 noop 대비 최대 이득이 **+0.021** 이다. 카드 판정 규칙의 "(d) +0.05 이상"은 **base 가 noop 보다 0.03 이상 나쁠 때(= base 가 파일을 망가뜨릴 때)만** 도달할 수 있어 사실상 도달 불가다. 카드 규칙(d)는 그대로 두고, 보조 (d2) = **바뀐 줄만** 비교한 유사도(원본→모델 결과 vs 원본→정답; noop 0.0, 정답 첫 편집 0.7704)를 함께 기록해 판단 재료로 쓴다(판정 규칙에는 넣지 않음). 지표 기준값: (a)(b)(c) 정답 첫 편집 = 1.0 / noop = 0.0, gold 첫 편집의 old_string 이 원문에 정확히 한 번 나오는 비율 206/206. → reviewer-bot 판단 요청 항목.

## 5. 데이터셋 업로드 준비 (2-5)

`src/lora_p1/make_dataset_stage.py` 가 `data/lora_p1_upload/` 를 만들었다(**업로드 안 함**, fable 점검 후 push 와 같은 단계):

| 파일 | 크기(B) | sha256 |
|---|---|---|
| train.jsonl | 42,664,375 | `1290d1ed…10ef7e` |
| eval.jsonl | 17,728,716 | `1a4f6742…205fe0` |
| coder_tools.json | 6,825 | `4b8bcf91…2b64c` |
| manifest.json | 12,337 | `28a8ad23…e93a7f` |
| dataset-metadata.json | 658 | (`weense/gemma4-lora-p1-data`, **비공개**, license other) |
| 합계 | 60,412,911 (57.6 MiB) | |

- 파일 원문은 별도 파일이 아니라 eval.jsonl 의 `original_files` 필드에 들어 있다(243개).
- **재배포 판단**: B 56개(포함분)는 대회 데이터(공개 과제 정답 패치로 만든 궤적)에서 나왔다. 데이터셋을 **비공개**로 두고 대회 참가자인 우리 계정의 커널에서만 읽으므로 비참가자에게 제공·재배포하는 것이 아니다(Specific 4.b). C1(CC-BY-4.0, 허용 라이선스 저장소)은 `NOTICE.md` §4 에 출처 표기. 만약 데이터셋을 공개로 바꾸면 B 분을 빼야 한다. 사용자 판단 필요 항목은 없다고 보지만 **최종 판단은 사용자/리뷰어**.

## 6. 번들 초안 `submissions/v8_lora_c1/` (2-6)

- v5 사본(`diff -r` 로 v5 와 동일 확인 후)에서 바꾼 것은 `sub_agents/coder.yaml` 의 `adapter: coder_lora` **한 줄**뿐. `adapters/coder_lora/` 는 학습 후에 만든다(zip 없음). `.CHANGES.md`: "v5 + coder LoRA(P1)".
- eval_config 는 v5 와 같다(max_time_minutes 5 포함).
- `check_bundle.py` 결과: **어댑터가 없으면 (b) compile 이 `AdapterNotFoundError` 로 실패**한다 — 하네스가 `adapter:` 를 쓰는 번들에 어댑터 파일이 없는 것을 컴파일 오류로 본다. 카드의 "어댑터를 붙이지 않은 상태로 check_bundle 구조 검사를 통과해야 한다"는 (a) validate_directory(PASS: 10 파일, adapter_files=0)·(c) 크기(5,891 B)·(d) 확장자(0건)·(b0) 단일 모델 선언은 통과하지만 **(b) compile 은 구조상 불가능**하다. 대신 CPU 사전검증이 만든 작은 어댑터(`results/lora_p1_cpu/adapter_small/`, 7모듈 3.1 MB)를 `adapters/coder_lora/` 에 넣은 임시 사본으로 check_bundle 을 돌리면 (a)~(d) 전부 **PASS**(compile_submission OK, `adapters discovered: ['coder_lora']`, 압축해제 3,118,393 B / 한도 3,221,225,472 B). → 카드 문구와 실제 하네스 동작이 어긋나 reviewer-bot 판단 요청.

## 7. 위험·미확인

- **S3 이 5시간 상한에 닿을 수 있다**: 4×L4 에서 `device_map="auto"` 는 레이어를 순서대로 나눠 GPU 를 하나씩 돌린다(병렬 아님). 로컬에서 시간을 잴 수 없다. S2 가 샘플당 시간을 재서 예상 완료 시각을 `run_meta` 에 쓰고, 상한에서 멈추면 `partial` 로 기록한다. 중간에 멈추면 cosine 이 끝까지 가지 않은 어댑터가 된다(`--sched-fit-to-limit` 옵션은 있으나 기본 끔 = 카드 규칙대로 스케줄은 전체 epoch 기준).
- 4bit 로드·메모리(GPU당 19 GiB 상한 설정, 8192 토큰, gradient checkpointing)·bnb 0.46.1 호환은 GPU 에서만 확인된다 → S2 가 ABORT 조건으로 잡는다.
- 학습 베이스(q4_0-unquantized, bf16 원본 → bnb nf4 로 다시 양자화)와 서빙 모델(w4a16-ct)은 양자화가 다르다. 어댑터 효과가 줄 수 있고 S6 이 서빙 모델에서 잰다.
- 데이터 편향: 쉬운 과제, 작은 트리, 시행착오 없음. 효과가 있어도 "형식"에 한정될 수 있다.
- 로컬 torch(2.14.1)와 이미지 torch(2.10.0)가 다르다(§1).

## 8. fable 🟡 4건 반영 (카드 t_5bc556fb, 2026-10-07, CPU·push 안 함·GPU 0)

근거: fable 최종점검 t_39c5c4b0. 기준점 afcda47. 원본(`src/`)만 고치고 커널은 `src/make_lora_p1_kernel.py` 로 재생성(손편집 없음).

| # | 바꾼 것 | 파일 |
|---|---|---|
| 🟡-1 | 커널이 `run_train.py` 에 `--sched-fit-to-limit 1` 을 넘김. 기존 동작(스모크 샘플당 초 → 상한 안 step 수 = planned, cosine 길이만 줄임)은 유지하되 `plan_schedule()` 로 분리하고, planned < 전체 step 이면 `max_steps=planned` 도 걸어 cosine 이 끝난 뒤(lr≈0) 헛도는 step 이 없게 함. **데이터는 줄이지 않는다**(seed 고정 셔플 앞에서부터 처리). 처리 샘플 수·비율을 `samples_processed`·`samples_processed_ratio`·`planned_steps`·`sched_fit_applied` 로 run_meta 에 기록 | `src/lora_p1/run_train.py`, `src/make_lora_p1_kernel.py` |
| 🟡-2 | 학습 감시 강제 종료 `TOTAL_LIMIT - 3*3600` → `TOTAL_LIMIT - 2.5*3600` (= 23,400s). 수치: S1 20분+S2 45분+S3 5h = 21,900s(365분)에 S3 가 끝나는 최대 시점, 킬은 그보다 1,500s(25분) 뒤라 자연 종료가 킬보다 먼저다. 테스트가 고정. run_meta `limits_s` 에 `train_kill_at_s`·`s3_natural_end_max_s` 기록 | `src/make_lora_p1_kernel.py` |
| 🟡-3 | `offline_eval.compare()` verdict 를 reviewer 규칙으로: DO_NOT_SUBMIT = (a) 또는 (b) 가 base 대비 −5%p 보다 나쁨(정확히 −5%p 는 HOLD), PROPOSE_V8 = ((c) ≥ +10%p 또는 **(d2) ≥ +0.10**) 이고 (a) 하락 없음, 그 밖 HOLD. (d)는 `diff.d_abs` 에 기록만. d2 가 입력에 없으면 d2 조건은 불성립 | `src/lora_p1/offline_eval.py` |
| 🟡-4 | S2 통과 조건에서 `time.time() < smoke_deadline + 5` 제거. 시간 초과는 `smoke_overtime: true`·`smoke_overtime_s`·`warning` 으로 남기고 S3 진행. loss·grad 유한/OOM/비-LoRA grad 중단 조건은 그대로. 대신 로드+스모크 합이 `--smoke-hard-limit-s`(기본 75분)를 넘으면 중단 | `src/lora_p1/run_train.py` |

테스트: `tests/lora_p1/test_lora_p1.py` 기존 `test_compare_decision_rules` 를 새 규칙으로 수정, 신규 5개(`test_sched_fit_*` 2, `test_kernel_passes_sched_fit_flag_and_kill_margin`, `test_smoke_overtime_*`, `test_compare_boundaries_reviewer_rule`). 전체 72 passed(기존 67 + 신규 5).
- sched-fit 동작 테스트: 샘플당 60s 로 주면 planned 51 → 18 step, 마지막 step lr < 기준 lr 의 2%. 최소 모델로 `T.train` 을 돌리면 planned 10 step 에서 멈춰 처리 40/100 샘플, `cosine_completed=True`, 마지막 lr < 5%.
- 경계값: d2 정확히 +0.10 → PROPOSE, +0.0999 → HOLD; a/b 정확히 −5%p → HOLD, −5.01%p → DO_NOT.
- DRYRUN(로컬 CPU, 위 §4 방법 그대로, `results/lora_p1_cpu/dryrun4.log`): S1~S7 모두 ok, DONE 276.0s. run_meta: `sched_fit_to_limit=true`, `train_kill_at_s=23400`, `s3_natural_end_max_s=21900`, `smoke_overtime=false`. (6샘플 DRYRUN 은 상한에 안 닿아 `sched_fit_applied=false`, 비율 1.0 — 상한에 닿는 경로는 위 단위 테스트가 검증.)
- **미확인**: 실제 GPU 에서 스모크 샘플당 시간이 대표성이 있는지(스모크는 가장 긴 4개 포함이라 샘플당 시간을 과대 추정 → planned 가 보수적으로 짧아질 수 있음). 이 경우 1 epoch 완주 대신 일찍 끝난 어댑터가 된다.

### 8-1. 리뷰 round 1 🔴 반영: S2 초과분만큼 S3 단축 (카드 t_5bc556fb)

- 문제: 🟡-4 로 S2(로드+스모크)가 최대 75분까지 허용되는데 S3 는 `train_limit_s`(5h) 고정이라 S3 최악 종료 = 20분+75분+300분 = 395분 = 23,700s > 킬 23,400s, > hard_deadline(s2_start+6h05m = 22,200+S1).
- 수정: `run_train.py` 에 `effective_train_limit(smoke_limit_s, train_limit_s, elapsed_before_train_s) = max(60, min(train_limit_s, smoke_limit_s + train_limit_s - elapsed))`. S3 의 `train_deadline`·`plan_schedule(sched-fit)`·`est_steps_within_limit`·`will_hit_limit_est` 모두 이 값을 쓰고 `run_meta` 에 `effective_train_limit_s` 기록. 스모크 75분 → S3 4.5h, 스모크 ≤45분 → 5h 그대로.
- 수치(S1 상한까지 썼다고 가정): 스모크 0/30/45/60/75분 모두 S3 종료 ≤ min(킬 23,400s, hard_deadline) − 5분. 스모크 75분 최악 = 1,200+4,500+16,200 = 21,900s = `s3_natural_end_max_s`(킬보다 1,500s 앞).
- 🟡 반영: 샘플당 시간을 스모크 `seconds_per_1k_tokens` × 학습 데이터 평균 토큰으로 추정(스모크의 최장 4개 때문에 샘플 평균이 과대추정되는 문제 완화; 없으면 기존 샘플 평균). `smoke_seconds_per_sample`(기존 값)과 `est_seconds_per_sample`(사용한 값)을 둘 다 기록.
- 테스트: `test_effective_train_limit_keeps_s3_end_before_kill_and_hard_deadline`, `test_run_train_uses_effective_limit_for_deadline_and_plan` 신규. 전체 74 passed. DRYRUN(`results/lora_p1_cpu/dryrun5.log`): S1~S7 ok, DONE 259.8s, sched_fit_to_limit=true, train_kill_at_s=23400, s3_natural_end_max_s=21900, effective_train_limit_s=900(DRYRUN 인자). **미확인**: GPU 에서 토큰 비례 추정이 실제 속도와 맞는지.
