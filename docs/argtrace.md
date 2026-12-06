# Gemma 4 도구 인수 깨짐 역추적 (t_741d8903, 2026-10-29, CPU만·GPU 0·제출/푸시 없음)

## 0. 결론 한 줄

**M(모델이 문자열 닫는 문자를 틀림)이 원인으로 일관되게 설명되고, P(파서가 정상 원문을 잘못 자름)를 지지하는 증거는 0건이다. 단 모델 원문을 직접 본 것은 아니다(trace에는 파서가 해석한 뒤의 인수만 있다). "그 원문이면 정확히 그 결과가 나온다"까지는 확인했고 "그 원문이었다"는 GPU 원문 재생(§7)으로만 확정된다.** 파서는 틀린 닫는 문자를 오류로 알리지 않고 뒤따르는 텍스트를 쪼개 엉뚱한 키로 만들기 때문에, 모델의 한 글자 실수가 "필수 인수 누락"으로 증폭된다.

- 판정 표기: **M (원문 미관찰, 재생 전 잠정)**.
- 포럼 MRE(thought 채널 안의 도구 호출 소실)는 우리 사례와 **겹치지 않는다**(§6).

## 1. 파서·템플릿 확보

| 항목 | 값 |
|---|---|
| vLLM | 0.19.1 sdist (`pip download vllm==0.19.1 --no-deps`, 압축만 풂, 프로젝트 venv 무관). `vllm-0.19.1.tar.gz` sha256 `9fb88ce6b50991eba41d183584f65f51d7f6015d86a42cdabf79c1c8bd5d66fa` |
| 도구 파서 | `vllm/tool_parsers/gemma4_tool_parser.py` sha256 `682b2152b76c031df9c58c3ffbb5b243945be5d8957ebdce00faef1b9de6b889` |
| 추론 파서 | `vllm/reasoning/gemma4_reasoning_parser.py` sha256 `64a1d3f05e22cee893ebc1f2507a150eaadf4d06e3efac5035c6ab94480a739e` (+ `basic_parsers.py` `48238f17…bf2e1b38`) |
| 보조 | `gemma4_utils.py`(도구) `be0bd960…a014392d`, `gemma4_utils.py`(추론) `04de3d31…c63843df`. 전부 `analysis/argtrace/vendor/`에 원본 그대로 복사(`SHA256SUMS`, Apache-2.0) |
| 실행 방법 | **(a) 성공**: linux/amd64 `python:3.12-slim`에서 `pip install vllm==0.19.1`(CPU torch 인덱스) → 이미지 `argtrace_vllm:0.19.1`(10.5 GB, 로컬). 컨테이너 안 설치 파일의 sha256이 위 vendor 해시와 **3개 모두 일치**(`data/argtrace/real_run/installed_sha256.txt`). `ARGTRACE_REAL=1`로 같은 `reproduce.py`를 실제 클래스로 실행 → 결과 jsonl이 **바이트 동일**(`cmp`), 요약 json은 H3 통계(경로가 컨테이너 안과 달라 매칭 불가)만 다름. |
| (b) 스텁 | 같은 코드를 호스트에서도 돌리기 위해 `vllm_shim.py`에서 파서 3개 파일을 **수정 없이** exec. 스텁은 `regex→re`(없을 때), `vllm.logger`, `make_tool_call_id`, 프로토콜 dataclass, `ToolParser`/`ReasoningParser` 기본 클래스(생성자·vocab만), `find_common_prefix`, 가짜 토크나이저(특수 토큰 id만). (a)와 (b) 결과가 같음을 위에서 확인했으므로 이후 재실행은 (b)로 충분하다. |
| 템플릿 | ① Kaggle 모델 토크나이저 폴더 사본 `data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja` sha256 `94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413` ② HF 공개 `google/gemma-4-31B-it` `chat_template.jinja` `ae53464b…8c6d4`(받은 날 2026-10-29) ③ vLLM 예시 `tool_chat_template_gemma4.jinja` `729e3b84…972361d`. 도구 호출 부분은 ①②에서 같다: `<|tool_call>call:이름{키:값,…}<tool_call|>`, 인수는 **키 알파벳순(`dictsort`)**, 문자열은 `<|"|>값<|"|>`로 감싸고 **이스케이프 없음**. |

파서의 인수 해석 규칙(`_parse_gemma4_args`, 비스트리밍): 키는 다음 `:`까지, 값이 `<|"|>`로 시작하면 **다음 `<|"|>`까지**가 문자열, 그 외는 "맨 값"으로 `,` `}` `]` 중 먼저 나오는 곳까지. 정규식은 `call:이름\{(.*?)\}<tool_call\|>`(non-greedy).

## 2. 사례 수 (`analysis/argtrace/collect.py` → `data/argtrace/cases.jsonl`, gitignore)

기준은 `analysis/malformed_args.py`와 같다: 인수 키가 식별자가 아니거나(bad_key), 한 step에 호출이 하나일 때 관찰이 INVALID_ARGUMENTS / mandatory / missing required.

| 데이터 | 기대 | 수집 | 도구별 | 같은 호출 반복 제거(에피소드) |
|---|---|---|---|---|
| v16 스모크 | 17 | **17** | run_skill_script 9, edit_file 7, read_file 1 | 4 |
| v17 스모크 | 6 | **6** | run_skill_script 5, write_file 1 | 2 |
| abv2 | 126 | **139** | edit_file 113, write_file 13 → 필수 인수 누락 거부 **126**(= `abv2_failure_v2.csv` edit 113 + write 13, 일치) + read_file 13 | 37 (126 중 26) |

abv2 139 = 126 + 13의 차이: 13건은 거부되지 않고 **그대로 실행된** read_file 호출로, 키가 `start_line"`처럼 따옴표가 낀 모양(`bad_key`)이다. 인식 못 한 키가 무시돼 줄 범위 없이 읽힌다(관찰 status ok). 126만 비교하면 일치한다.

abv2 번들별: v9_budgetfit 84건(에피소드 14), v10_temp10 55건(에피소드 23).

**같은 호출이 반복된다**: v16/v17은 23건이 6개 에피소드(평균 3.8회)다. 하네스가 파서가 해석한 인수를 히스토리에 되먹이고 템플릿이 그대로 다시 렌더하므로, 모델이 깨진 모양을 따라 반복하는 것으로 추정한다(미검증 — 재생 시 확인).

## 3. 모양 분류 (배타적, 우선순위 a>b>c>d; 합계 = 전체)

(a) 값 끝에 `<닫는문자>,<다음키>:` 꼬리 / (b) 비식별자 키만(꼬리 없음) / (c) 필수 키 누락만(키는 정상) / (d) 기타.

| 데이터 | n | (a) | (b) | (c) | (d) | (a)의 닫는 문자 |
|---|---|---|---|---|---|---|
| v16 | 17 | 16 (fastapi 9, rich 7; run_skill_script 9, edit_file 7) | 1 (rich read_file) | 0 | 0 | 백틱 16 |
| v17 | 6 | 6 (rich; run_skill_script 5, write_file 1) | 0 | 0 | 0 | 백틱 6 |
| **v16+v17** | **23** | **22** | **1** | 0 | 0 | **백틱 22** |
| abv2 전체 | 139 | 125 (rich 121, fastapi 4; edit_file 113, write_file 12) | 13 (rich read_file) | 1 (rich write_file) | 0 | 백틱 118, 큰따옴표 6, 작은따옴표 1 |
| abv2 126(필수 누락) | 126 | 125 | 0 | 1 | 0 | 위와 같음 |
| abv2 시드0 30건 | 30 | 30 | 0 | 0 | 0 | 백틱 27, 큰따옴표 2, 작은따옴표 1 |

합계 일치: 17=16+1, 6=6, 23=22+1, 139=125+13+1, 126=125+1, 30=30. (a)가 압도적이고, 닫는 문자는 항상 `` ` `` `"` `'` 중 하나이며 **그 바로 뒤에 `,키:`가 이어진다**.

## 4. 거꾸로 재현 (`analysis/argtrace/reproduce.py`)

방법: 사례마다 관찰된 인수에서 "파서에 넣으면 정확히 그 인수가 나오는 원문"을 역으로 구성(흡수 항목은 닫는 문자 자리에 X, 이후 찌꺼기 키·값은 텍스트로 이어 붙임, 모호한 구분 문자 `,`/없음과 끝처리는 모두 시도)하고 **실제 파서**에 넣어 dict가 완전히 같은지 비교한다. 이 방법은 관찰값에서 역구성하므로 "다른 원문도 같은 결과를 낼 수 있음"을 배제하지 못한다(아래 H2 대조로 보강). 이 파일에는 대회 본문을 하드코딩하지 않고, 케이스는 실행 때 읽는다.

### 결과: 정확 일치

| 데이터 | n | 정확 일치 | H1(닫는 문자 오류) | H1k(키에 낀 따옴표) | 닫는 문자만 `<|"|>`로 고친 대조 → 깨끗 |
|---|---|---|---|---|---|
| v16 | 17 | 17 (100%) | 16 | 1 | 16/16 |
| v17 | 6 | 6 (100%) | 6 | 0 | 6/6 |
| **v16+v17** | **23** | **23 (100%, 기준 80% 충족)** | 22 | 1 | 22/22 |
| abv2 전체 | 139 | 139 | 125 | 13 | 125/125 |
| abv2 시드0 30건 | 30 | 30 | 30 | 0 | 30/30 |

- (c) 1건(abv2 write_file, 키 하나 없음): 표준 직렬화로 그대로 재현 = 모델이 키를 안 쓴 호출로 설명 가능. 가설 라벨 없음(`?`).
- 재현 안 된 건 0이므로 "가장 가까운 결과" 표는 없다. (개발 중 abv2 9건이 처음에 불일치했는데, 값에 `,`가 낀 구분 모호성을 시도하지 않은 내 구현 문제였고 구분 변형을 추가해 해결. 로직 손질이 아니라 후보 생성 확대.)
- "대조"는 틀린 닫는 문자 하나만 정상 `<|"|>`로 바꾼 같은 원문이 찌꺼기 키 없이 정상 인수 2개를 내는지 본다(지어낸 값 사용).

### 최소 재현 (직접 지어낸 문자열; 실제 파서 결과)

```
# A1 run_skill_script형 (실제 사례와 같은 모양)
원문:  args:[<|"|>a.py:1-5<|"|>],file_path:<|"|>scripts/tool.py`,skill_name:<|"|>my_skill<|"|>
파싱:  {"args": ["a.py:1-5"], "file_path": "scripts/tool.py`,skill_name:"}      # skill_name 누락 → INVALID_ARGUMENTS

# A2 edit_file형
원문:  filepath:<|"|>pkg/mod.py<|"|>,new_string:<|"|>class Foo:\n    a: int\n    b: List[int] = []`,old_string:<|"|>class Foo:\n    a: int\n<|"|>
파싱:  {"filepath": "pkg/mod.py",
        "new_string": "class Foo:\n    a: int\n    b: List[int] = []`,old_string:",
        "class Foo": "a: int\n<|\"|>"}                                           # old_string 누락 + 코드 조각이 키 자리에

# A3/A4 큰따옴표·작은따옴표 닫는 문자도 같은 결과 (reproduce.py synth_examples)
# B1 키에 따옴표:  filepath:<|"|>pkg/mod.py<|"|>,start_line":10,end_line":20  → 키가 'start_line"' 'end_line"'
# 대조(정상):      …new_string:<|"|>x = 1\n<|"|>,old_string:<|"|>x = 0\n<|"|>  → 정상 3개 키
```

(b) "키 자리에 코드 조각"은 별개 현상이 아니라 (a)의 부산물이다: 닫는 `<|"|>`가 틀려서 **다음 키 값의 여는 `<|"|>`가 닫는 구분자로 소비**되고, 새 값 본문(코드)이 키 영역으로 밀려나 `:`·`,`·`]`에서 쪼개진다.

### 가설별 결과

| 가설 | 검증 | 결과 |
|---|---|---|
| **H1** 모델이 문자열 구분자 대신 백틱/따옴표 (M) | 사례 역구성 + 실제 파서 | **재현**: v16+v17 22/23 (+ H1k 1/23), abv2 시드0 30/30, abv2 전체 139건 중 H1 125 + H1k 13 + 라벨 없음 1 = 139 정확 일치 |
| **H2** 정상 구분자로 감싼 값 안의 특정 문자열을 파서가 경계로 오인 (P) | 쉼표·콜론·중괄호·따옴표·백틱·개행·`<`·세로선·`[]`·JSON·꼬리 모양·펜스 등 21개 문자열 × 위치 4곳 = 84개를 정상 구분자로 감싸 왕복(`parse(serialize(x)) == x`) | 76/84 왕복 성공. 실패는 값 안에 **글자 그대로 `<|"|>`** 또는 `}<tool_call|>` 텍스트가 있는 경우뿐(둘 다 특수 토큰 문자열; 모델이 일반 토큰으로 이 글자열을 쓸 때만 가능). 관찰 사례에서 이 경로로 설명되는 건 **0건** — 특히 `` `,키: `` 꼬리도 정상 구분자 안에서는 값으로 잘 보존된다. **P 지지 없음** |
| **H3** 여러 줄·긴 값에서만 | 합성 왕복(길이 10~20000자 × 단일/여러 줄 10개) + 실제 호출 분포 | 합성은 10/10 정상 → 길이·개행 자체는 파서 결함이 아님. 실제 분포(문자열 인수 ≥2개인 edit/write/run_skill_script 호출 중 깨진 비율): abv2 **단일 줄 <200자 49/83(59%)**, 여러 줄 <200자 10/52(19%), 여러 줄 <1000자 52/165(32%), **≥1000자 0/34**; v16 7/22, v17 0/17(v17의 깨진 호출은 문자열이 흡수돼 1개로 보여 이 집계에서 빠짐 — 과소계상). 짧은 단일 줄에서도 발생하므로 "여러 줄/긴 값에서만"은 **기각**. 반대로 ≥1000자에서 0건인 것은 관찰이지 원인 설명이 아니다 |
| **H4** thinking과 도구 호출이 섞일 때 | 서빙 경로(reasoning parser → tool parser) 재현 | 채널을 닫고(`<channel|>`) 호출하면 인수 그대로. 채널 안에서 호출(`<|tool_call>`이 `<channel|>` 전)하면 **호출이 통째로 사라진다**(reasoning으로 흡수). 인수가 깨져 도달하는 모양은 만들어지지 않는다 → 우리 사례(호출은 도달, 인수만 깨짐)와 **겹치지 않음** |
| **H5** (대조) skip_special_tokens=True라 구분자가 사라짐 | 구분자 없는 원문 파싱 | 정상 인수가 나온다(백틱 꼬리 없음) → 관찰된 백틱 꼬리를 설명하지 못함. 이 경로 기각 |

### 왜 하필 백틱·따옴표인가 — 병합 토큰 가설 (미검증, 재생으로 확인)
Kaggle 모델 토크나이저(`data/lora_p1/tok/serve_w4a16_ct/tokenizer.json`)에 `` `, `` (id 8347), `",` (827), `',` (963)이 **단일 토큰**으로 있다. 관찰된 닫는 문자 3종(백틱 118+22, 큰따옴표 6, 작은따옴표 1)이 정확히 이 셋이고, (a) 사례는 예외 없이 닫는 문자 **바로 뒤에 쉼표(다음 키)**가 온다. 모델이 `<|"|>`(52)+`,` 두 토큰 대신 병합 토큰 하나를 고르는 실수일 가능성이 높다. 마지막 키(뒤에 쉼표 없음)에서 같은 실수가 나면 값 끝에 문자 하나가 붙을 뿐 거부되지 않아 이 집계에 안 잡힌다(빈도 미상).

## 5. v14·v18 설계에 주는 함의와 회피 후보

제출물(프롬프트·스킬·sampling·서브에이전트·eval_config·LoRA)은 서버 파서·하네스에 닿지 못한다. 아래는 번들 쪽에서 가능한 것만 근거 강도와 함께 적는다. **전부 미검증이다. 효과 판정은 V2 기준(AGENTS §1)을 따른다.**

| 후보 | 근거 | 약점/비용 |
|---|---|---|
| A. 문자열 인수가 **둘 이상인 도구 호출을 줄이는** 설계(스킬 스크립트가 받는 문자열 인수를 1개로: 예 `file_path`를 스크립트 이름으로 고정하고 `skill_name`을 없앰, edit_file 대신 값 하나짜리 호출 조합) | 깨짐 125/125 (a)가 "문자열 값 뒤에 `,키:`가 이어지는" 위치에서만 발생. 문자열이 하나뿐이면 이 실수 자리가 없다 | run_skill_script/edit_file 시그니처는 하네스 소유라 못 바꾼다. 번들이 바꿀 수 있는 것은 스킬 스크립트 인터페이스(예: `args`에 모두 담기)와 프롬프트뿐 |
| B. 거부 후 **같은 형식 반복 금지** 지시 (INVALID_ARGUMENTS를 받으면 문자열 인수를 따로 나눠 호출/다른 도구로) | 23건이 6개 에피소드(최대 9회 연속 반복). 반복은 거의 낭비(툴 예산 28 중 소진) | 지시 효과는 모델이 따를 때만. v17에서 "문구 수정"은 백틱 경계 깨짐을 없애지 못했다(작업기록 v17 절) — 문구는 원인(토큰 선택)을 못 건드릴 수 있음 |
| C. sampling 조정(온도) | abv2는 v9(temperature 0.2)와 v10(1.0, `v10_temp10.CHANGES.md`: 이 한 줄만 다름) 둘 다 발생: 건수 84→55, 에피소드 14→23. 방향이 엇갈려(반복 길이 차) 온도 효과는 **판단 불가**. 병합 토큰 선택이 확률 문제라면 영향 가능 | 같은 과제 집합·시드가 아닌 비교라 인과 아님. 새 번들로 한 변수만 바꿔 V2 비교 필요 |
| D. 값 끝이 `,`로 이어지지 않게 키 순서를 모델이 마지막 키를 문자열로 두도록 유도 | (a)는 마지막 키에서는 거부로 이어지지 않음(집계상). 템플릿이 키를 알파벳순으로 다시 렌더하는 것은 우리가 바꿀 수 없음 | 모델이 키 순서를 안정적으로 따르는지 미상. 마지막 키에서의 조용한 오염(값 끝 문자)은 새 위험 |
| E. 대회 측에 파서 개선 요청/업그레이드(포럼 MRE가 가리킨 vLLM 0.24.0 파서 재작성) | 파서가 틀린 닫는 문자를 오류로 알리지 않고 조용히 쪼개는 것이 증폭 원인 | 우리 통제 밖. 0.24가 이 모양을 복구하는지는 확인 안 함 |

v14(editfallback)·v18에 주는 함의: ① 실패율은 도구·저장소와 무관하게 "문자열 인수 ≥2 + 짧은 호출"에서 높아 보이므로, **edit_file의 old/new 두 문자열을 한 호출에 쓰는 구조 자체가 위험 지점**이다. ② v17의 스킬 문구 수정은 이 실수와 직접 관련 없으니 **스킬 방향의 판정(작업기록)을 이 결과로 뒤집지 않는다** — 다만 `run_skill_script` 14건(v16 9 + v17 5) 전부가 `file_path`→`skill_name` 접합부의 같은 실수라는 점은 스킬 실패의 구체적 원인으로 새로 확인된 사실이다. ③ 어떤 후보도 GPU 재생(§7)으로 "M, 병합 토큰"이 확정되기 전에는 번들에 넣을 근거로 약하다(C2: 한 번에 한 변수).

## 6. 포럼 MRE 대조

토론 "Scorer's vLLM 0.19.1 drops Gemma 4 tool calls emitted before the thought channel closes (MRE)"(Smart Manoj, kaggle.com/competitions/gemma-4-developer-agent/discussion/753521, 2026-10-29 확인; 추천 -1, 댓글 0)은 채점 서버가 비스트리밍으로 `--reasoning-parser gemma4 --tool-call-parser gemma4`를 쓸 때, 모델이 `<|channel>thought … <|tool_call>…`처럼 **`<channel|>`을 닫기 전에 도구 호출을 내면** 추론 파서가 `content=None`을 돌려 호출이 reasoning으로 통째로 흡수되고(실행 안 됨, 에이전트가 재촉 한 번 소비), 스트리밍 경로는 정상이라고 주장한다. 영향은 자기 로컬 실행의 약 1%(전부 31B)이고 vLLM 0.24.0(PR #45588)에서 고쳐졌다고 한다. 우리 쪽 재현(§4 H4)은 그 증상을 **확인**했다(같은 vLLM 0.19.1 파서 코드: 채널 안 호출은 소실, 닫은 뒤 호출은 정상). 그러나 우리 사례는 도구 호출이 **도달했고 인수만 깨진** 것이고 그 모양은 채널 처리로 만들어지지 않으므로 **겹치지 않는다**(MRE는 "호출 소실", 우리는 "인수 오염"). 두 현상은 독립이며, MRE의 영향 크기는 우리 trace로는 측정할 수 없다(소실된 호출은 도구 호출 없는 step으로만 남아 사유를 구분하지 못함) — 재생 단계에서 `mre_dropped` 판정으로 함께 셀 수 있다.

## 7. GPU 원문 재생 계획 (실행하지 않음; `analysis/argtrace/replay_plan.py` 함수 초안)

다음 GPU 실행(v10/v14/v18 비교)의 **끝에, 이미 떠 있는 vLLM 서버로** 붙인다(서버 재기동 불필요, 번들·하네스 변경 없음).

1. `select_sites(cases.jsonl, 10)`: 에피소드(첫 발생)만 후보, 데이터셋·도구·닫는 문자·저장소로 층화. 현재 선택(10곳): v16 rich_3676 step14 edit_file(백틱) / v16 rich_3772 step4 read_file(키 따옴표) / v16 fastapi_14306 step10 run_skill_script(백틱) / v17 rich_3772 step5 run_skill_script(백틱) / v17 rich_3772 step29 write_file(백틱) / v9_budgetfit rich_3052 step4 edit_file(큰따옴표) / v9_budgetfit fastapi_14258 step22 edit_file(백틱) / v10_temp10 rich_3454 step7 edit_file(백틱) / v10_temp10 rich_2725 step4 read_file(키 따옴표) / v9_budgetfit rich_4077 step5 write_file(큰따옴표).
2. `restore_messages(trace, step)`: 그 step 직전까지의 system/user/assistant(tool_calls=파싱된 인수)/tool 메시지 복원. 이전 thought는 넣지 않는다(실제 하네스도 못 넣음: 대회 토론 `reasoning_content` 문제).
3. `render_prompt_ids`: 서버 `/tokenize`(자신의 템플릿, `enable_thinking=True`). 도구 스키마는 trace에 없으므로 **하네스 실행 때 덤프한 `tools` JSON이 필요**(`load_tool_schemas`, 실행 전 확인 항목 1: 렌더 프롬프트 길이가 trace의 `prompt_tokens`와 ±5% 이내인지).
4. `generate_raw`: `/v1/completions`(파서 미적용), `skip_special_tokens=False`, `n=8`, 번들 sampling 그대로, `logprobs=1`로 생성 토큰을 받는다.
5. `classify_raw`: `clean / M_wrong_closer / P_suspect / mre_dropped / no_call`. `count_merged_closers`: 병합 토큰(8347·827·963) 등장 횟수 = §4 병합 토큰 가설의 직접 검정.
6. 해석: 10곳 × 8 = 80 원문 중 `M_wrong_closer`가 있고 `P_suspect`가 0이면 M 확정. `P_suspect`가 하나라도 있으면 그 원문을 사람이 확인(대회 코드 조각이 포함되므로 `data/` 아래에만 저장).

예상 시간: 서버가 이미 떠 있으므로 추가 기동 0. 호출당 prefill 중앙 9.0k 토큰(최대 16.5k), 디코딩 중앙 34 tok/s(스모크 306 호출 기준). 한 지점당 prefill ~4 s + 생성 ~1500 토큰(thinking 포함)을 n=8 배치로 보수적 2배 → 약 90 s, **10곳 약 15분(최악 max_tokens 4096이면 41분)**. L4×4 쿼터 2배 차감 반영 약 0.5~1.4 h.

AGENTS GPU 필수 3항목 요약(이 계획을 GPU 태스크로 만들 때): ① CPU·LB로 안 되는 이유 — 모델 원문은 서버에서만 나온다(trace·vLLM 로그에 없음) ② 결과별 결정 — M 확정(병합 토큰 관찰)이면 회피 후보 A/B를 번들 설계에 반영, `P_suspect`가 나오면 파서 우회 설계 재검토, 원문이 모두 clean이면(재생이 재현 못함) 히스토리 되먹임(반복)이 원인인지 재검토 ③ 예상 0.5~1.4 h / 남은 주간 쿼터는 실행 시점에 확인.

## 8. 한계

- 모델 원문 미관찰: 결론은 "그 원문이면 정확히 그 결과가 나옴 + 정상 구분자 안에서는 파서가 값을 보존함(H2 fuzz)"에 근거한 **잠정 M**이다.
- 정확 일치는 관찰값에서 역구성한 것이므로 "다른 원문도 같은 결과일 수 있다"를 배제하지 못한다(예: 닫는 문자 뒤 텍스트의 정확한 모양). 분류(M/P) 결론은 닫는 문자가 `<|"|>`이 아니라는 점에 의존하며, 이는 값에 글자 그대로 백틱+`,키:`가 들어 있어야만 P로 해석되는데 H2 fuzz에서 그 경로가 깨지지 않았다.
- 사례 다수가 같은 호출의 반복이다(에피소드 기준: v16+v17 6, abv2 37). 건수가 아니라 에피소드로 세면 "빈도"가 작다. 빈도 자체는 이 카드의 질문이 아니다.
- 재현은 비스트리밍 경로(`extract_tool_calls`) 기준. 하네스가 비스트리밍이라는 것은 토론(MRE)의 진술이며 이 카드에서 독립 확인하지 않았다. 스트리밍 경로는 최종 JSON을 같은 `_parse_gemma4_args`로 만들어 동일하다고 보지만 실행 확인은 안 했다.
- H3 실데이터 비율은 반복 호출을 포함한 호출 단위이고 번들·저장소가 섞여 있다. 비교 가능한 인과 추정이 아니다.

## 9. 파일

`analysis/argtrace/`: `collect.py`, `reproduce.py`, `replay_plan.py`, `vllm_shim.py`, `vendor/`(원본 파서+SHA256SUMS), `docker_check.sh`, `docker_real.sh`, `selftest_shim.py`, `selftest_replay.py`. 데이터(gitignore): `data/argtrace/{cases.jsonl, repro_results.jsonl, repro_summary.json, real_run/, dl/, dockerpip/, hf_chat_template.jinja}`. 도커 이미지 `argtrace_vllm:0.19.1`(10.5 GB)은 로컬에 남아 있다(`docker rmi argtrace_vllm:0.19.1`로 삭제 가능).
