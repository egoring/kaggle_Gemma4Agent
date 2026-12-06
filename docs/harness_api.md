# 하네스 공식 함수 위치 (로컬 설치본 .venv, Python 3.12.15)

Python 버전 근거: `swegemma-0.2.7` METADATA `Requires-Python: >=3.12` (adk_submission/adk_eval_core는 >=3.11, google_adk >=3.10, google_genai >=3.10 → 가장 높은 하한이 3.12). `/opt/anaconda3`의 기본 python은 3.13.9라 `conda create -p .venv python=3.12`로 3.12.15를 만들었다.

설치: `.venv/bin/python -m pip install data/wheelhouse/*.whl` (5개 휠 + PyPI 의존성; torch 2.14.1/torchvision/transformers는 swegemma 의존성으로 딸려왔다. vLLM은 설치되지 않음).
설치 결과: swegemma-0.2.7, adk-submission-0.2.12, adk-eval-core-0.1.0, google-adk-1.36.1, google-genai-2.11.0.

경로는 `.venv/lib/python3.12/site-packages/` 기준 (`grep -n` 출력):

| 심볼 | 모듈 : 라인 | 시그니처 |
|---|---|---|
| `validate_directory` | `adk_submission/discovery.py:60` | `(submission_dir: str\|Path, limits: SubmissionLimits\|None=None) -> SubmissionDirectory` (심링크·확장자·크기·파일수·루트 agent.yaml 검사) |
| `compile_submission` | `adk_submission/compiler.py:59` | `(submission_dir, tool_registry, model_registry, callback_registry=None, limits=None, generation_constraints=None, code_executor=None, script_timeout=300, skill_registry=None, adapter_manifest=None, adapter_resolver_fn=None, agent_factory=None) -> BaseAgent` |
| `build_submission_limits` | `swegemma/config.py:34` | `(max_loop_iterations: int=500) -> tuple[SubmissionLimits, GenerationConstraints]` |
| `ALLOWED_SUBMISSION_EXTENSIONS` | `swegemma/config.py:20` | frozenset: `.yaml .yml .md .txt .py .json .safetensors` |
| `MAX_SUBMISSION_SIZE_BYTES` | `swegemma/config.py:19` | `3*1024**3 = 3,221,225,472` |
| `validate_single_declared_model` | `swegemma/models/discovery.py:93` | `(agent_dir) -> str` (모델 0개/2개 이상이면 `ParticipantVisibleError`) |
| `discover_adapters` | `adk_submission/discovery.py:384` | `(submission_dir, adapter_extensions=None) -> AdapterManifest` |
| `setup_gemma_model_registry` | `swegemma/models/registry.py:69` | `(api_base=None, api_key=None, num_retries=5, models_yaml_path=None, served_model=None, adapter_manifest=None, backend='vllm') -> ModelRegistry` (LiteLlm 객체만 만들고 서버를 접속하지 않음) |
| `create_tools` | `swegemma/tools/__init__.py:34` | `(ctx) -> dict[str, Callable]` (9개 도구; 컴파일 시 ctx는 호출되지 않아 빈 SimpleNamespace로 충분) |
| `VllmConfig`, `VllmServer` | `adk_submission/server.py:104`, `:674` | vLLM 서버 기동(로컬 Mac에서는 사용 안 함) |

`build_submission_limits()`가 주는 제한(config.py:34-): max_total 3 GiB, max_file_count 10,000, max_yaml_files 1,000, max_agents 500, max_output_tokens 1~32768, thinking_budget 0~32768.

컴파일은 모델 서버를 요구하지 않는다: `src/check_bundle.py`가 `setup_gemma_model_registry()`(오프라인 LiteLlm 객체)와 `create_tools(SimpleNamespace())`로 세 번들 모두 `compile_submission`을 통과했다(`docs/gemma4_작업총정리.md` 참조).

참고: HARNESS_README.md는 `--concurrency <N>` 옵션이 있다고 적는다(L629-636, 로컬 CLI). 채점의 동시 실행 수는 문서화돼 있지 않고, 공개 노트북 zhukovoleksiy가 "hosts have since confirmed that tasks run one after another"라고 적었다(해당 노트북 L175) → 런타임 게이트는 동시 실행 1로 계산.
