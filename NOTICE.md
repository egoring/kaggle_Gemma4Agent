Copyright 2026 egoring

# NOTICE.md — 외부 자료 출처·라이선스

이 저장소는 Apache License 2.0이다(`LICENSE`). 아래는 이 저장소의 코드·번들이 쓴 외부 자료의 출처와 라이선스다.
절 번호는 작업 저장소의 번호를 그대로 둔다. 본문의 일부 경로는 작업 저장소 기준이라 이 저장소에 없다. 그런 경로 뒤에는 "(공개 저장소에 없음)"을 붙였다.
`data/`, `results/`, `outputs/` 같은 경로는 이 저장소에 없다(대회 데이터·실행 결과·학습 산출물). 비공개 데이터셋은 비공개이며 이 저장소에 없다.

## 1. 보충 휠 `data/raw/wheels_extra/` (공개 PyPI, V2 대조군 채점용)

모두 공개 PyPI에서 `pip download --only-binary=:all: --platform manylinux2014_x86_64 --platform any --python-version 3.13 --implementation cp --no-deps <pkg>==<ver>`로 받았다(ujson만 PyPI에 manylinux2014 휠이 없어 `--platform manylinux_2_28_x86_64`를 추가). 소스 코드·패키지 내용은 수정하지 않았다. 대회 데이터가 아닌 공개 오픈소스 패키지이며 비용 없음.
버전 선택 규칙: (1) 과제 스냅샷의 요구사항 파일(requirements*.txt, pyproject, lock)에 고정 버전이 있으면 그 버전, (2) 없으면 PyPI에서 해당 저장소 가장 이른 과제 created_at 이전에 나온 최신 버전(fastapi 2025-09-16, requests 2023-12-16, rich 2023-07-29 기준), (3) 의존성은 그 패키지 METADATA의 필수 의존성을 하나씩 명시 추가.

| 패키지 | 버전 | 라이선스 | 선택 근거 | 필요 이유(V1 로그 근거) |
|---|---|---|---|---|
| typing_inspection | 0.4.2 | MIT | fastapi uv.lock 24/24가 0.4.2 고정, pydantic 2.13.4 휠이 `>=0.4.2` 요구(0.4.2 업로드 2025-10-01 — 규칙 (2)의 날짜 기준보다 늦지만 요구사항 하한 때문에 규칙 (1)로 선택) | fastapi 66개 `ModuleNotFoundError: typing_inspection` |
| dirty_equals | 0.9.0 | MIT | fastapi requirements-tests.txt/pyproject `==0.9.0` 고정 | fastapi 9개 `dirty_equals` 누락 |
| attrs | 21.4.0 | MIT | rich poetry.lock `attrs 21.4.0` 48/48 | rich_3472 `ModuleNotFoundError: attr` |
| pytest_httpbin | 2.1.0 | MIT | requests requirements-dev.txt `==2.1.0`(8개, 구 2.0.0 5개; 한 버전만 넣음) | requests 8개 `recursive dependency involving fixture 'httpbin'` |
| httpbin | 0.10.1 | MIT or ISC | requests 요구 `~=0.10.0` → 규칙 (2) 최신(2023-08-28) | pytest_httpbin 의존성 |
| decorator | 5.1.1 | BSD | httpbin 의존성, 규칙 (2) 최신 | 의존성 |
| six | 1.16.0 | MIT | httpbin 의존성, 규칙 (2) 최신 | 의존성 |
| brotlicffi | 1.1.0.0 | MIT | httpbin 의존성, 규칙 (2) 최신(2023-09-14) | 의존성 |
| cffi | 1.17.0 | MIT | brotlicffi 의존성. 규칙 (2) 시점에는 cp313 휠이 없어 첫 cp313 manylinux 휠 | 의존성 |
| pycparser | 2.21 | BSD-3-Clause | cffi 의존성, 규칙 (2) 최신 | 의존성 |
| greenlet | 3.1.0 | MIT | httpbin의 `greenlet>=3.0.0a1` 의존성(py3.13). 규칙 (2) 시점에는 cp313 휠이 없어 첫 cp313 manylinux 휠 | 의존성 |
| python_multipart | 0.0.20 | Apache-2.0 | fastapi pyproject `>=0.0.18` → 규칙 (2) 최신(2024-12-16) | V2 1회차 gold: fastapi_14953 `Form data requires "python-multipart"` |
| ujson | 5.11.0 | BSD-3-Clause (wheel 내 dist-info/licenses/LICENSE.txt 본문이 BSD 3-clause 조항이며 첫 줄은 "Developed by ESN, an Electronic Arts Inc. studio."; METADATA에는 License 필드·License :: Classifier 없이 License-File: LICENSE.txt만 있음) | fastapi pyproject `ujson>=5.8.0` → 규칙 (2) 최신(2025-08-20) | V2 1회차 gold: fastapi_14962 `ujson must be installed` |
| orjson | 3.11.3 | Apache-2.0 OR MIT | fastapi pyproject `orjson>=3.9.3` → 규칙 (2) 최신(2025-08-26) | V2 1회차 gold: fastapi_14964 `orjson must be installed` |

### 넣지 않은 후보 (기록)
- inline_snapshot 0.29.0 (+ 의존성 asttokens 3.0.0, executing 2.2.1): V1에서 fastapi 1개(`inline_snapshot` 누락)의 원인이라 한 번 넣고 129개 전체를 채점했으나(`results/controls_v2_attempt1_inline_snapshot/`) **rich 38개 중 32개의 빈 패치가 PASS로 뒤집혔다**(rich_3006 등). 분리 ablation(rich_3006·rich_3180 × empty, 휠 폴더만 바꿈): 원본 124개 → FAIL, 124+보충(inline_snapshot 포함) → PASS, 124+보충(inline_snapshot만 제외, asttokens·executing는 포함) → FAIL. inline_snapshot의 pytest 플러그인(`pytest11` 엔트리)이 기본 휠 주입으로 모든 컨테이너 site-packages에 들어가 rich 테스트 결과를 바꾸는 것으로 보인다(원인 메커니즘은 미확인, 효과는 ablation으로 확인). 이 부작용 때문에 V2 휠 묶음에서 제외했다.

## 4. SWE-rebench 이슈–패치 쌍 (카드 C1, `data/external/swe_rebench/`, git 제외)
- 출처: https://huggingface.co/datasets/nebius/SWE-rebench (test 분할, parquet 2개). 데이터셋 라이선스 **CC-BY-4.0**(출처 표기 필수): Badertdinov et al., "SWE-rebench: An Automated Pipeline for Task Collection and Decontaminated Evaluation of Software Engineering Agents", Nebius.
- 받은 날: 2026-10-06. sha256: test_0.parquet `39d4791f12cf5ee2a2e56d47eeef559642a800534ff053e1ae3acab0a0c87067`, test_1.parquet `c50af8bffbfe70fc3a89b2e47825f299bc04c1058318fe2263b7e4857f8193d7`.
- 쓴 것: 사람이 쓴 이슈 본문(problem_statement)과 사람이 쓴 PR 패치(patch). 모델이 만든 텍스트는 쓰지 않았다(assistant 본문은 고정 문장 한 줄).
- 저장소 라이선스: 데이터셋 카드는 각 저장소의 라이선스를 존중하라고 요구한다. 허용 목록(MIT / Apache-2.0 / BSD-2-Clause / BSD-3-Clause / ISC와 그 표기 변형)만 썼다. 매핑표는 `analysis/c1_fix_pairs/license_map.json` (공개 저장소에 없음), 쌍별 라이선스는 `analysis/c1_fix_pairs/selection.json` (공개 저장소에 없음)의 `repo_license`, 매니페스트 `results/c1/sft_*/c1_manifest.jsonl`의 `repo_license`.
- 패치가 건드린 파일의 수정 전 내용은 GitHub raw(`raw.githubusercontent.com/<repo>/<base_commit>/<path>`)에서 파일 단위로만 받았다(저장소 clone 없음).
- 대회 저장소(fastapi, rich, requests, httpx, 옛 소유자명 포함) 전체 제외.

## 5. P1 시범 LoRA (카드 t_9540641e) — 학습 데이터·외부 파일 출처
- 학습 데이터: §4 SWE-rebench 이슈–패치 쌍 중 C1 학습 790개 가운데 길이 ≤8192 토큰 746개(CC-BY-4.0, 출처 표기: Badertdinov et al., SWE-rebench, Nebius) + 공개 129과제 중 V2 를 뺀 과제의 **정답 패치로 만든 합성 궤적** B coder_only 56개(모델이 만든 텍스트 없음). V2 47과제와 겹침 0(instance·저장소+번호·`## Hints:`)을 `data/lora_p1/manifest.json` 에 기록.
- 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.
- 토크나이저·채팅 템플릿·config 파일: Kaggle 모델 `google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2` 와 `google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2` 의 작은 파일만(tokenizer.json 32 MB, tokenizer_config.json, chat_template.jinja, config.json, generation_config.json, processor_config.json; 가중치 받지 않음). 라이선스 Apache-2.0(`kaggle models instances get` 확인). 받은 날 2026-10-07. sha256: 서빙·학습 tokenizer.json 동일 `cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f`, 서빙 chat_template.jinja `94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413`(`src/sft/gemma4_serve_chat_template.jinja`).
- 학습 라이브러리: peft 0.21.2(Apache-2.0), accelerate 1.15.0(Apache-2.0), bitsandbytes(MIT), transformers 5.13.1(Apache-2.0) — 모두 상업적 사용 제한 없는 OSI 라이선스(Foundational 6.c). 학습 코드(`src/lora_p1/`, `src/sft/build_lora_train.py`)는 이 저장소에 있다(수상 시 공개 제출 대상, Specific 5·8).
- `peft-0.21.2-py3-none-any.whl`(Apache-2.0): 학습 커널 오프라인 설치용 PyPI 공개 휠(무수정). 이 저장소에는 없다.
- `accelerate-1.15.0-py3-none-any.whl`(Apache-2.0): 학습 커널 오프라인 설치용 PyPI 공개 휠(무수정). 이 저장소에는 없다.

## 7. 공개 번들 v9_budgetfit (`submissions/v9_budgetfit/` (공개 저장소에 없음), 공개 Budget-Fit 0.18 노트북 번들 원본 그대로)
- 출처: https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent (노트북 "Gemma 4 Agent: Budget-Fit Single Agent", 공개 페이지 Public Score 0.18, Best Score 0.18 V5, Version 5 of 5, 2026-10-08 확인)
- 작성자: verracodeguacas (Kaggle)
- 라이선스: Apache-2.0 — 노트북 페이지 License 항목 "This Notebook has been released under the Apache 2.0 open source license."(2026-10-08 확인). `kaggle kernels pull` 메타데이터에는 라이선스 필드가 없다.
- 4파일(agent.yaml, configs/sampling.yaml, eval_config.yaml, prompts/system.md)은 노트북 code 셀의 `FILES` dict를 `ast.literal_eval`로 추출해 한 글자도 바꾸지 않고 풀었다(파일별 sha256은 `submissions/v9_budgetfit.CHANGES.md` (공개 저장소에 없음)). 같은 4파일이 lavinwins·matterhorn3838 공개 노트북에도 있다(바이트 동일).

## 8. v10_temp10 (`submissions/v10_temp10/`)
- v9_budgetfit(위 §7)의 출처·라이선스(verracodeguacas, Apache-2.0)를 그대로 따른다. configs/sampling.yaml의 temperature 한 줄만 0.2 -> 1.0으로 바꿨다. 새 외부 자료 없음.

## 9. v11_tool40 (`submissions/v11_tool40/`)
- v9_budgetfit(위 §7)의 출처·라이선스(verracodeguacas, Apache-2.0)를 그대로 따른다. 도구 호출 예산 28 -> 40 한 종류만 바꿨다(eval_config.yaml max_tool_calls, prompts/system.md 예산 문구 2줄). 새 외부 자료 없음.

## 10. v12_noscratch (`submissions/v12_noscratch/`)
- v10_temp10(위 §8)의 출처·라이선스를 그대로 따른다. prompts/system.md에 "임시 스크립트 파일 금지" 1줄만 추가했다. 규칙의 출처: 공개 SuperAgent 프롬프트(matterhorn3838), Apache-2.0 — https://www.kaggle.com/code/matterhorn3838/gemma-4-superagent (규칙 "재현 코드는 `python -c`로 한 번만 실행하고 파일은 만들지 않는다"를 가져옴). 새 외부 데이터 없음.

## V3 채점 환경 휠 (t_f205c658, 2026-10-23)
- E_fastapi 전용(`data/raw/wheels_fastapi_extra/`, `wheels_v3_fastapi`에만 포함, 다른 저장소 환경에는 넣지 않음): inline_snapshot 0.29.0 (MIT), asttokens 3.0.0 (Apache-2.0), executing 2.2.1 (MIT). V2 3차 실행과 같은 버전을 PyPI에서 다시 받음(`pip download --only-binary=:all: --no-deps`). sha256: inline_snapshot aaea04480f1b5ec741b9025da45c00cb166d8791f01bed0f5ea7eabd1f9784cd, asttokens e3078351a059199dd5138cb1c706e6430c05eff2ff136af5eb4790f9d28932e2, executing 760643d3452b4d777d295bb167ccc74c64a81df23fb5e08eff250c425a4b2017.
- E_fastapi_old: 대회 `data/raw/wheels`의 starlette 휠만 사용(외부 다운로드 없음).

## V4 검증 세트 (t_4c0a5201, 2026-10-28)
- **참고한 공개 노트북 3개** (`kaggle kernels pull`로 `analysis/pub_valset/` (공개 저장소에 없음)에 보관, 노트북 페이지 License 항목 확인 2026-10-28: 셋 다 "Apache 2.0"; `kernel-metadata.json`에는 라이선스 필드가 없다):
  - zbigniewkirchner/gemma-4-agent-do-gold-patches-pass-locally (Zbigniew Kirchner, Apache-2.0) — 정답 패치 127/129 통과 보고. **방법만 참고**(저장소별 깨끗한 환경, pyproject가 허용하는 최신 버전, rich는 과제 시점 Pygments, requests는 자기 패키지 휠 제외). 코드는 복사하지 않았다. 그 노트북의 CALIBRATION 표(과제별 Pygments·werkzeug·python 버전)는 "정답 패치 실패 로그를 보고 찾은 값"이라 **쓰지 않았다**; V4 규칙은 pyproject·created_at·릴리스 날짜만 쓴다.
  - busyaprime/119-of-129-sound-the-gemma-4-grader-rebuilt (Akmal Xodarev, Apache-2.0), dmitriigluzdov/gemma-4-task-soundness-serving-and-evaluation (Dmitrii Gluzdov, Apache-2.0) — 비교용으로만 읽음(공개 결과 비교).
  - 두 노트북이 쓴 데이터셋(Local Eval Wheels/Pythons 등)은 받지 않았다.
- **새로 받은 휠 5개** (모두 PyPI 공개 휠, 무수정, 라이선스 BSD-2-Clause, 받은 날 2026-10-28, 위치 `data/raw/wheels_v4/_downloads/`, git 제외). 받은 이유: rich 과제마다 "과제 생성 시점(`tasks.jsonl` created_at) 이전의 마지막 Pygments 릴리스"를 쓰는 규칙(V4 규칙 P3)에 대회 휠(2.20.0, 2.21.0)로는 부족해서. sha256은 PyPI JSON의 digest와 일치함을 받을 때 검사했다. 한 번 받은 파일은 고정.
- Pygments 2.15.1 (`Pygments-2.15.1-py3-none-any.whl`, PyPI 업로드 2023-04-18), sha256 `db2db3deb4b4179f399a09054b023b6a586b76499d36965813c71aa8ed7b5fd1`; rich 과제: rich_3006, 3043, 3061, 3063, 3064, 3067
- Pygments 2.16.1 (`Pygments-2.16.1-py3-none-any.whl`, 2023-08-06), sha256 `13fc09fa63bc8d8671a6d247e1eb303c4b343eaee81d861f3404db2935653692`; rich_3105, 3130, 3180
- Pygments 2.18.0 (`pygments-2.18.0-py3-none-any.whl`, 2024-05-04), sha256 `b8e6aca0523f3ab76fee51799c488e38782ac06eafcf95e7ba832985c8e7b13a`; rich_2725, 2943, 3052, 3278, 3296, 3454, 3468, 3469, 3470, 3471, 3472, 3480, 3486, 3506, 3518, 3521, 3535
- Pygments 2.19.1 (`pygments-2.19.1-py3-none-any.whl`, 2025-01-06), sha256 `9ea1544ad55cecf4b8242fab6dd35a93bbce657034b0611ee383099054ab6d8c`; rich_3675, 3676, 3772
- Pygments 2.19.2 (`pygments-2.19.2-py3-none-any.whl`, 2025-06-21), sha256 `86540386c03d588bb81d44bc3928634ff26449851e99741617ecb9037ee5ec0b`; rich_3718, 3777, 3782, 3882, 3894, 3905, 3930, 3934, 3935, 3938, 3942, 3944, 3953, 4006
- (rich_4070·4075·4076·4077·4079는 대회 휠의 Pygments 2.20.0을 쓴다 — 다운로드 없음.) 그 외 모든 휠은 대회 `data/raw/wheels_v2`/`wheels_v3_fastapi`(= 대회 휠 + V2/V3 보충)에서 하드링크로 구성. 릴리스 날짜는 PyPI JSON에서 읽어 `configs/valset_v4_pypi_dates.json`에 고정.
- **requests 과제 전용 추가 휠 9개** (규칙 P5, 2026-10-28, 위치 `data/raw/wheels_v4/_downloads/`, git 제외, 받은 뒤 고정). 받은 이유: 하네스는 이름이 `pytest_httpbin`인 휠을 주입하지 않아(`skip_base_pkgs`) requests 테스트가 fixture 재귀로 실패하므로 같은 내용의 휠을 `zz_pytest_httpbin-…` 이름으로 폴더에 넣었다(내용 바이트 동일). 그러자 r1에서 `ModuleNotFoundError: No module named 'blinker'`가 나서(flask→blinker) 플러그인 체인(pytest_httpbin→httpbin→flask/flasgger→…)의 빠진 의존을 채웠다. 버전은 요구사항을 만족하는 PyPI 최신(시간 고정 없음). 이 휠들은 requests 환경 폴더에만 들어간다(다른 저장소 폴더 불변: wheels_key 동일 확인). 정확한 파일명·sha256·요구 관계는 `configs/valset_v4_envs.json` (공개 저장소에 없음)의 `_meta.downloaded_wheels_p5`.
  - blinker 1.9.0 (MIT), flasgger 0.9.7.1 (MIT; PyPI에 sdist만 있어 sdist `flasgger-0.9.7.1.tar.gz` sha256 `ca098e10bfbb12f047acc6299cc70a33851943a746e550d86e65e60d4df245fb`를 `pip wheel --no-deps`로 순수 파이썬 휠로 한 번 빌드해 고정), jsonschema 4.26.0 (MIT), jsonschema_specifications 2025.9.1 (MIT), referencing 0.37.0 (MIT), rpds_py 2026.9.1 (cp313 manylinux, MIT), mistune 3.4.0 (BSD-3-Clause), PyYAML 6.0.3 (cp313 manylinux, MIT), attrs 26.1.0 (MIT; 풀의 attrs 21.4.0이 jsonschema 요구를 못 채워 requests 폴더에서만 교체).
  - 이 requests 환경은 하네스 기본 샌드박스와 다르다(플러그인·의존 휠 추가). 공개 노트북 방식(Zbigniew)과 같은 "다시 지은 샌드박스"이며, 호스트 채점기가 requests 공개 과제를 어떻게 채점하는지는 확인되지 않았다.
- **로컬 스모크 확인용 소형 모델** (t_f3235437, 2026-10-29): Ollama 라이브러리 `gemma4:e4b`(9.5 GB, 공개 무료 가중치, https://ollama.com/library/gemma4). 번들 동작 확인(도구 호출 파싱·`run_skill_script` 경로)에만 쓰고 제출물·학습 데이터에는 들어가지 않는다. 결과는 §1-2에 따라 "비교 불가". 가중치 라이선스는 ollama 페이지 본문에서 확인하지 못했다(미확인; 제출물·학습에 쓰지 않으므로 대회 규칙 6.c와 무관).

## t_741d8903 (2026-10-29) 도구 인수 깨짐 역추적 — 외부 코드·자료
- vLLM 0.19.1 (Apache-2.0, https://github.com/vllm-project/vllm): gemma4 도구/추론 파서 소스를 `analysis/argtrace/vendor/` (공개 저장소에 없음)에 **수정 없이** 복사해 분석에만 쓴다(제출물에 들어가지 않음). sdist `vllm-0.19.1.tar.gz` sha256 `9fb88ce6b50991eba41d183584f65f51d7f6015d86a42cdabf79c1c8bd5d66fa`, 파일별 sha256은 `analysis/argtrace/vendor/SHA256SUMS` (공개 저장소에 없음). 라이선스는 각 파일 머리의 `SPDX-License-Identifier: Apache-2.0` 표기로 확인(sdist 루트에 LICENSE 파일은 없었음).
- vLLM 예시 템플릿 `tool_chat_template_gemma4.jinja`(vendor/), HF `google/gemma-4-31B-it` `chat_template.jinja`(내려받아 `data/argtrace/`, git 제외): 도구 호출 형식 확인용.
- 대회 토론 753521(Smart Manoj, MRE) 내용을 요약만 인용.

## 12. LoRA v3 1단계 준비 (카드 t_101c783c, 2026-11-06)
- 데이터 후보: §4와 같은 nebius/SWE-rebench (CC-BY-4.0, Badertdinov et al., Nebius). 저장소 라이선스 화이트리스트 = MIT / Apache-2.0 / BSD-2-Clause / BSD-3-Clause / ISC(`analysis/c1_fix_pairs/license_map.json` (공개 저장소에 없음), 후보별 `analysis/lora_v3_s1/selection.json` (공개 저장소에 없음)의 `repo_license`). 대회 저장소 4개와 옛 소유자명 전체 제외. 모델이 만든 텍스트 없음(자리표시 사고 문장은 행동에서 기계적으로 만든 고정 문장).
- 이 카드에서는 학습 데이터를 최종 확정하지 않았다(범위 변경: 키트 dmitriigluzdov/gemma-4-serving-and-lora-verification-kit [CC BY 4.0] 사용 예정, gemma4-swe-kit [Apache-2.0] 형식 참고 예정 — 받는 시점에 해시와 함께 이 절에 추가).
- 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.

## 13. LoRA v3 키트 데이터 + 점검 커널 (카드 t_b082510f, 2026-11-06)
- **키트 데이터**: Kaggle 데이터셋 `dmitriigluzdov/gemma-4-serving-and-lora-verification-kit` (**CC BY 4.0**, 코드는 Apache-2.0; 저자 Dmitrii Gluzdov). 받은 파일만 사용: `lora_native_resolved.jsonl`(Gemma 4 native 궤적 103) sha256 `2a477164…c3ca`, `lora_external_B.part000–003.jsonl`(729) sha256 `b0b52726…6864`, `c0c33edc…d7`, `82c33399…2e3`, `3fbfbced…72ea`, `lora_manifest.json` `ecef9c45…c40f`(전체 값은 `data/lora_v3_kit/`에서 `shasum -a 256`). 데이터는 git에서 제외(`data/`).
- **external B의 원 출처**: Nebius **SWE-rebench-openhands-trajectories** (CC-BY-4.0, Badertdinov et al., Nebius), 궤적 생성 모델 **Qwen3-Coder-480B-A35B-Instruct (Apache-2.0)**. 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.
- **우리가 한 변환**: 시스템·첫 user 메시지를 v10 번들 렌더(single_v10)로 교체, 어시스턴트 호출·도구 응답은 키트 그대로, 사고는 native의 실제 reasoning 유지(손실 0) 아니면 기계적 한 문장(손실 0), 손실 1은 `<|tool_call>…<tool_call|>`만. httpx 포함 행(6)과 valset 텍스트 적중 행(0)은 제외, 도구 호출(예산 기준: submit_patch·get_status 제외, 키트 `tool_calls` 필드와 729/729 일치) ≤ 28이 91개뿐이라 ≤ 40까지 넓혔고 상한 초과는 0이다. 모델이 새로 만든 텍스트는 없다.
- **gemma4-swe-kit** (https://github.com/damsolanke/gemma4-swe-kit, 커밋 a9270ed, **Apache-2.0**): `examples/tpu/*` + 필요한 `src/gemma4_swe_kit/*` (공개 저장소에 없음) 19개 파일을 `vendor/gemma4_swe_kit_tpu/` (공개 저장소에 없음)에 그대로 복사(원본 대비 diff 0, `src/lora_v3/check_vendor.py`). 라이선스·NOTICE 동봉.
- **토크나이저**: Kaggle 모델 `gemma-4-31b-it-qat-q4_0-unquantized/2`의 `tokenizer.json`(= `data/lora_p1/tok/train_q4_0_unq/tokenizer.json`), sha256 `cc8d3a0c…`(manifest의 `tokenizer_json_sha256`와 같음).
- 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.

### 13-v4. LoRA v4 데이터 준비 (카드 t_cce6e649, 2026-11-08)
- 사용 데이터: 위 키트의 **native resolved 103만** (`lora_native_resolved.jsonl`, sha256 `2a477164…c3ca`, CC BY 4.0). external B(Nebius SWE-rebench-openhands, Qwen3-Coder-480B)는 v4에 쓰지 않았다.
- 변환(`src/lora_v4/build_native_rft.py`): 턴마다 키트의 서빙 프롬프트(prefix) 꼬리와 실제 생성 출력(completion)으로 창을 만들고 손실은 생성 출력 전체(k>0 창은 서빙 때 모델이 직접 내는 `<|channel>thought\n` 3토큰 포함)에 둔다. 사고 텍스트·호출·종료 토큰은 키트 그대로이며 자리표시 사고나 합성 텍스트는 없다. 첫 user는 원래 과제 턴에서 single_v10 렌더로 바꿨고 압축 이후 턴은 키트가 서빙한 머리를 그대로 썼다. 오류 관찰 턴과 `[REDACTED_` 턴은 손실 0(창 없음).
- 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다. 토크나이저는 위 `serve_w4a16_ct`(sha256 `cc8d3a0c…fe0f`).

## 14. v48_idris24 (Idris v24 공개 번들 그대로) / v49_topk64 (카드 t_39ac01b5, 2026-11-09)
- **출처**: Kaggle 데이터셋 `muhammedidris28/gemma4-agent-runs` (https://www.kaggle.com/datasets/muhammedidris28/gemma4-agent-runs, datasetId 12724543, 제목 "Gemma 4 agent runs"), 경로 `agents/v24/`의 4개 파일(agent.yaml, eval_config.yaml, configs/sampling.yaml, prompts/system.md). 2026-11-09 02:3x UTC에 `kaggle datasets download`로 받았다(목록 API lastUpdated 2026-10-20 17:10:55 UTC, 버전 번호는 API로 얻지 못함).
- **라이선스**: Apache License 2.0 (데이터셋 README "License: Apache License 2.0", 메타데이터 licenses = apache-2.0).
- **저작자**: MUHAMMED IDRIS BIN YACOOB (Kaggle: muhammedidris28).
- **사용 방법**: `submissions/v48_idris24/` (공개 저장소에 없음)에 4파일을 내용 수정 없이 복사했다(원본과 `diff -r` 0, 파일별 sha256은 `submissions/v48_idris24.CHANGES.md` (공개 저장소에 없음)). 원본의 라이선스·고지 파일은 데이터셋에 별도로 없고 README에 라이선스 문구만 있다. 번들 안에는 `AGENTS.md`나 다른 파일을 넣지 않았다.
- **v49_topk64**: v10_temp10(§7·§8의 출처·라이선스를 그대로 따름)에 `top_k: 64` 한 줄만 추가했다. 값은 Idris v24의 sampling.yaml과 같다. 새 외부 자료 없음.
- 같은 데이터셋의 `leaderboard.json`(v24 0.24, v19 0.18)은 작성자 자기 보고이며 우리가 측정한 값이 아니다. 데이터셋의 다른 파일(runs.jsonl, training/ 등)은 이 카드에서 사용하지 않았다. 대회 저장소의 실제 이슈·PR 텍스트는 가져오지 않았다(데이터셋 README: 이슈·패치·스냅샷 미포함).

## 15. v59_fewshot_demo 시범 블록 (카드 t_24b8d3c9, 2026-11-14)
- **출처**: Kaggle 데이터셋 `dmitriigluzdov/gemma-4-serving-and-lora-verification-kit` (**CC BY 4.0**, 코드는 Apache-2.0; 저자 Dmitrii Gluzdov)의 `lora_native_resolved.jsonl` (sha256 `2a4771640ed867adf273945f75e7392707d62427c6c3468c8ad46db8a19fc3ca`, §13과 같은 파일). 파일에서 궤적 **1개**만 썼다: id `e48c90408828598261fe0d08f` (task `ASFHyP3__hyp3-sdk-53`, 저장소 asfhyp3/hyp3-sdk, seed 43, counted_actions 10).
- **쓴 내용**: 그 궤적의 도구 호출 순서·인수 요약·관찰 한 줄(실패한 `pytest` 명령 없음 1단계 제외), 이슈 첫 2문장 요약, 고친 diff 4줄. 궤적 생성 모델은 gemma-4-31b-it-qat-w4a16-ct(키트 설명). 이슈 문장은 hyp3-sdk 저장소 이슈 텍스트의 일부다(저장소 라이선스는 확인하지 않았다 — 두 문장 인용 수준). 대회 저장소(fastapi, rich, requests, httpx)의 이슈·PR 텍스트는 없다.
- **선택**: 사람이 고르지 않고 `analysis/v59_demo_select.py`(규칙: 설계 스펙 + r1 수정)가 정했다. 결과 `analysis/v59_demo_select.json` (공개 저장소에 없음)(후보 4개, 블록 sha256 `a8cb16c865f5c5d8a8c5cfb79a3110f1948b2cf44d962b9936cc94c2aec71b69`). 오염 검사: V4∪V2∪V3b 109개·공개 129개 id 0건(`analysis/v59_local/check_v59.txt` (공개 저장소에 없음)).
- 번들 `submissions/v59_fewshot_demo/`: v36_nograph + 이 블록만(출처·라이선스는 v36의 §들을 따름). 블록의 CC BY 4.0 표기는 이 절과 `submissions/v59_fewshot_demo.CHANGES.md`에 둔다(번들 안에는 NOTICE 파일 없음).

## 16. 5070 Ti 로컬 선별용 외부 모델·서버 (카드 t_15c8405d, 2026-11-17) — 선별용, 제출물 아님
- **모델**: Hugging Face `unsloth/gemma-4-31B-it-GGUF`의 `gemma-4-31B-it-UD-IQ3_XXS.gguf`(11,837,782,976 B, sha256 `beb8b6e69da5d3778d781664d376f94962528c84982e1bf5aa7453d9b2d739b8`; 원 모델 google/gemma-4-31B-it의 양자화). 라이선스 Apache-2.0(HF 메타데이터 `license:apache-2.0`). knee-gpu `~/local5070/models/`에만 두며 저장소에 넣지 않았다.
- **서버**: llama.cpp b12441 `llama-b12441-bin-ubuntu-cuda-12.8-x64` 프리빌드(+cudart 12.8) (https://github.com/ggml-org/llama.cpp, MIT). `libgomp1`(GCC 런타임 예외 포함 GPL-3.0) 우리 쪽에서는 `apt download`로 받아 `~/local5070/libs`에 풀어 쓰기만 했다.
- **용도**: 후보 번들이 새 지시를 따르는지 보는 선별에만 쓴다. 판정·LB·개선 주장에는 쓰지 않는다(§1-2 비교 불가). 대회 데이터는 로컬 서버로만 보냈다. 제출물에 들어가지 않는다.

## 17. LoRA v5 데이터 0~1단계: 교사 생각 복원 (카드 t_5b7289de, 2026-11-21, CPU만·push 없음)
- **원본 데이터셋**: Hugging Face `nebius/SWE-rebench-openhands-trajectories` (https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories), **CC BY 4.0**(출처 표기: Badertdinov et al., SWE-rebench, Nebius; Nebius, "OpenHands trajectories with Qwen3 Coder 480B"). 리비전 `35455389ab51bf5e2306bfd436ef72d0f98bf882`(키트 B 행의 `source_revision`과 같음, 2025-12-27). 67,074궤적. 받은 날 2026-11-21, 위치 `data/lora_v5_src/`(git 제외).
- **생성 모델**: `Qwen/Qwen3-Coder-480B-A35B-Instruct` (Apache-2.0), 스캐폴드 OpenHands v0.54.0. 데이터셋 카드가 밝힌 값이며 행마다 독립 확인한 것은 아니다(§13과 같음).
- **받은 파일(sha256)**: `trajectories.parquet` 2,079,503,354 B `14048dd1fcd22ce094b6e85f8a38f223a9ef1327031aaaad052804870212efa1`(HF LFS oid와 일치), `LICENSE` `9e5f1b3c…cd94`, `README.md` `90fa586c…7b32`, `config.toml` `d77ab008…2191`, `tools.json` `d13c473d…ae9d`. 전체 값은 `data/lora_v5_src/SHA256SUMS.txt`와 `analysis/lora_v5/src_sha256.txt` (공개 저장소에 없음).
- **같이 받은 키트 코드**: Kaggle 데이터셋 `dmitriigluzdov/gemma-4-serving-and-lora-verification-kit`(§13과 같은 키트, CC BY 4.0·코드 Apache-2.0)의 `lora_build_external_A.py`(`ed493528…7fa8`)와 `lora_build_external_B.py`(`7824d86c…dc05`, manifest의 값과 일치). 키트가 원본을 어떻게 바꿨는지 읽어 줄 맞추기 규칙을 만드는 데만 썼다(`data/lora_v5_src/kit_extra/`, 제출물·저장소에 넣지 않음).
- **쓰는 것**: 키트 B 행 가운데 v3가 고른 교사 612개에서 native 검증 저장소 6곳의 19개를 뺀 593개에 해당하는 원본 행의 교사 글(think 호출의 `thought`, 어시스턴트 메시지 `content`)을 키트 호출에 다시 붙인다. 모델이 만든 글은 교사(Qwen3-Coder) 것뿐이고 우리가 새로 만든 모델 텍스트는 없다. 대회 저장소(fastapi, rich, requests, httpx)와 V4∪V2∪V3b id·PR 번호가 든 행은 제외(검사 출력은 `docs/lora_v5_prep.md`).
- 학습 데이터셋은 이 카드에서 만들기만 하고 업로드하지 않는다. 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.
- **1단계 학습 파일(카드 t_5400271f, 2026-11-21)**: `src/lora_v5/kit_build.py`가 위 593개 궤적의 키트 호출·도구 결과에 교사 글(정리 뒤)을 붙여 학습 창 4,257개를 만든다. 새 출처 없음(원본 = 위 Nebius 데이터셋 CC BY 4.0, 키트 CC BY 4.0, 생성 모델 Qwen3-Coder Apache-2.0). native 창은 §13 키트 native 103에서 v4가 만든 창(`data/lora_v4_build/`)을 그대로 두 번 쓴다. 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.
- **TPU push 준비(카드 t_c991d176, 2026-11-21)**: 새 출처 없음. 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다. 커널 `weense/gemma4-lora-v5-tpu-train`은 v4 커널(vendor `gemma4-swe-kit` 빌드, §13) 복사본이다. **업로드·push는 이 카드에서 하지 않았다.**
- **LoRA v6 데이터 빌드(카드 t_48660de7, 2026-11-23~24)**: `src/lora_v6/kit_build.py`가 v5와 같은 593개 궤적·같은 교사 글(정리 뒤)로, 최종 `model_patch`에서 상태가 modified인 중첩 소스 파일(테스트 경로·최상위 파일 제외)에 대한 edit_file 단계만 손실을 걸어 교사 학습 창 598개를 만든다(write_file·submit_patch는 학습 안 함, 예산 문구 28). `model_patch`는 위 Nebius 데이터셋 원본 행(CC BY 4.0)의 열이다. 새 출처 없음, native 창은 v4 창 그대로. 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.
- **LoRA v7 데이터 빌드(카드 t_1a5485f5, 2026-11-24~25)**: `src/lora_v7/kit_build.py`가 v6와 같은 593개 궤적·같은 교사 글·같은 672 edit_file 학습 단계로, 손실을 edit_file 호출 인자 영역(`<|tool_call>call:edit_file{` 다음 토큰부터 닫는 `}`까지)에만 걸어 교사 학습 창 598개를 만들고 학습 파일에 3번 쓴다(native 창은 v4 창 그대로 1번). 새 출처 없음(원본 = 위 Nebius 데이터셋 CC BY 4.0, 키트 CC BY 4.0, 교사 생성 모델 Qwen3-Coder Apache-2.0). 우리가 만든 학습·평가 데이터셋은 비공개이며 이 저장소에 없다.
