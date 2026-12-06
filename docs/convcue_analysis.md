# 저장소 관례 단서 사전 분석: D-wrong의 정답 동작이 저장소에 있었나 (t_4544cc43, 2026-11-04, CPU만·GPU 0·push 없음·제출 없음)

수치와 정의만 적는다(GO/NO-GO 판단은 reviewer). 스크립트 `analysis/convcue.py`(`run` → `results/convcue/*.json`, `render` → `tables.md`), 테스트 `tests/convcue/test_convcue.py`.
원자료: `results/convcue/{tokens,hits,runs,summary}.json`(git 제외 디렉터리; 요약 json 만 `-f` 로 추적, 정답 패치·테스트 본문은 넣지 않음).

## 1. 정의

**대상 실행**: `results/indeprepro/summary_runs.json` 에서 `cls == 'R'`, `group ∈ {abv2, cmp_v10}`(= indeprepro headline), `D == 'D-wrong'` 15실행(7과제) / `D == 'D-weak'` 21실행(14과제). 실행 라벨 D 는 indeprepro 의 값을 그대로 쓴다(재계산 없음). trace·패치 경로는 `results/indeprepro/runs.json`.

**정답 동작 토큰** (규칙 기반; 정답 `test_patch` 만 읽는다)
- 새 쪽(문맥+추가) 줄에서 `assert …`, `with pytest.raises(…)`, `pytest.raises(…)`, `self.assertXxx(…)` 문장을 괄호 균형까지 이어 붙여 뽑고, 그 문장에 추가된 줄이 하나라도 있으면 "바뀐 단언"으로 본다. 속한 함수 이름이 `test` 로 시작하지 않으면 제외(이름을 모르면 테스트 파일일 때만 허용).
- 문장을 `ast` 로 파싱(실패하면 정규식)해 세 종류를 뽑는다.
  - `exc`: `pytest.raises(X)`·`assertRaises(X)`·`warns` 의 예외 이름(튜플이면 각각, `a.b.X` 면 `X`).
  - `lit`: `assert` 의 비교(`==`, `!=`, `in`, `is` …) 피연산자가 리터럴인 값(문자열·바이트·숫자·True/False/None; list/tuple/set/dict 안쪽 포함), `assertEqual/assertIn/assertIs …` 인자의 리터럴. 호출 인자·첨자·산술 안의 상수는 세지 않는다.
  - `attr`: 단언 안의 속성·메서드 이름(`x.attr` 의 `attr`). 일반 함수 이름(`foo(…)`)은 세지 않는다.
- **일반 토큰 칸**: `True False None 0 1 ''`, 길이 2 이하, 기계 이름(`raises value match args getvalue call_args return_value called call_count excinfo exc_info assert_called*`). 이 칸의 토큰은 적중률 분모·분자에 넣지 않는다.

**범위** (정답 패치가 base 에 만드는 줄은 base 스냅샷에 없으므로 자동 제외)
- (a) 정답 패치가 고치는 소스 `.py`. 새로 만드는 파일(`new file mode`, `--- /dev/null`, 첫 hunk `@@ -0,0`)은 base 에 없어 (a)에서 뺀다. 소스 = tests/docs 가 아닌 `.py`.
- (b) 짝 테스트 파일 규칙: 소스 모듈 stem `s`(앞 `_` 제거; `__init__` 은 짝 없음)와 끝의 `s` 를 뗀 변형 `s'`(길이 > 3일 때) 각각에 대해 이름이 `test_<s>.py` 또는 `<s>_test.py` 인 스냅샷 안의 테스트 파일(`tests?/` 경로 또는 `test_` 접두). 같은 이름이 하위 디렉터리에 여러 개면 모두.
- (c) 같은 패키지 = 소스 파일과 **같은 디렉터리**의 다른 소스 `.py`(자신·(a)·테스트·하위 패키지 제외). 정답이 새로 만드는 파일의 디렉터리도 (c)를 정한다.
- (b2) 부가(라벨에 쓰지 않음): 정답 `test_patch` 가 건드리는 기존 테스트 파일의 base 판.
- 스냅샷은 `data/raw/snapshots/<iid>.tgz` 를 스트림으로 한 번 훑어 필요한 `.py` 만 메모리로 읽는다(풀어 쌓지 않음).

**적중**: 토큰이 줄 하나에 나오면 그 (파일, 줄)이 적중 위치. `exc`·`attr` 은 단어 경계 일치, 숫자 리터럴은 숫자 경계 일치, 문자열 리터럴은 부분 문자열 일치(이스케이프된 형태 `\x1b` 도 함께). `strict` 변형: `exc` 는 `raise X`·`raises(X`·`assertRaises(X` 문맥만, `attr` 은 `.이름`·`def 이름` 만.
적중률 = (범위 안에서 한 번이라도 적중한 동작 토큰 수) / (동작 토큰 수). 과제 단위로 낸 뒤 그룹 평균(과제 평균)과 실행 가중 평균을 둘 다 낸다. 동작 토큰이 0개인 과제는 평균에서 뺀다.

**control (우연 수준 대조)**: 같은 저장소의 다른 과제(과제 이름 정렬 순서로 다음 과제)의 동작 토큰을 이 과제의 범위에서 같은 규칙으로 찾는다. 같은 저장소 과제가 하나뿐인 경우는 없다(fastapi 3, rich 14).

**모델이 봤는가** (trace, 호출 번호는 `indeprepro.extract_run` 과 같은 방식으로 tool_call 마다 1씩 센다)
- `read_file`: 반환 `content` 줄 수로 (start_line … start_line+n−1) 범위를 본 것으로 센다(`start_line` 없으면 1부터).
- `run_command` 출력: `경로:줄:` 형식 줄(= `grep -n`/`git grep -n`), 단일 `.py` 인자 `grep -n` 의 `줄:` 형식, `sed -n 'a,bp' 경로`, `cat 경로`(리다이렉트·heredoc 없음), `head -n N 경로`. 번호 없는 `경로:내용` 줄(번호 없는 grep)은 적중 줄 내용(공백 제거, 길이 ≥ 6)이 같은 경로의 출력 줄에 들어 있으면 본 것으로 센다.
- 실행 라벨: `C-seen`(적중 위치 하나 이상을 봄) / `C-unseen`(적중 있으나 못 봄) / `C-absent`((a)(b)(c)에 적중 없음; 동작 토큰이 0개인 과제도 여기에 들어간다).
- 변형: `primary`(전체 trace, 위치 기반) / `pre_edit`(첫 소스 편집 호출 **앞**의 관찰만; `first_src_edit_call` 은 indeprepro 값) / `content_fb`(위치 외에 적중 줄 내용이 어떤 읽기 출력에든 나오면 봄) / `strict`(strict 일치) / `bc_only`(범위 (b)(c)만으로 라벨) / `no_attr`(exc·lit 토큰만으로 라벨; 속성 이름 토큰 제외) / `control`(다른 과제 토큰).
- 사전 규칙에 쓰이는 양만 계산해 표에 둔다: `cue_rate = (C-seen + C-unseen)/전체`, `unseen_among_cue = C-unseen/(C-seen + C-unseen)`, `seen_among_cue`, `absent_rate`. 과제 단위 = 과제별 라벨 비율을 구한 뒤 과제 평균. 판정 문장은 쓰지 않는다.

## 2. 결과 (`python3 analysis/convcue.py run && python3 analysis/convcue.py render` 의 출력 그대로)

대상: D-wrong 15실행·7과제 (fastapi_14258 2, fastapi_14986 1, rich_3052 4, rich_3471 1, rich_3675 4, rich_3930 2, rich_3934 1), D-weak 21실행·14과제. 두 그룹의 과제 겹침: fastapi_14986, rich_3052, rich_3675, rich_3934(같은 과제의 다른 실행).

### 1. 과제별 정답 동작 토큰 (일반 토큰은 별도 칸; 긴 리터럴은 40자까지만 표시)

| 과제 | 저장소 | 그룹(D-wrong 실행/D-weak 실행) | 동작 토큰 수 (exc/lit/attr) | 동작 토큰 | 일반 토큰 수 | 일반 토큰(사유) |
|---|---|---|---|---|---|---|
| fastapi_14258 | fastapi | 2/0 | 1 (1/0/0) | exc:`AssertionError` | 0 | (없음) |
| fastapi_14986 | fastapi | 1/1 | 12 (0/11/1) | attr:`get`; lit:`"appName": "My App"`; lit:`"clientId": "my-client"`; lit:`/api/v1`; lit:`/evil-api`; lit:`</script><script>`; lit:`<img src=x onerror=alert(1)>`; lit:`\u003c/script\u003e\u003cscript\u003e`; lit:`\u003cimg`; lit:`https://prod.example.com`; lit:`ui.initOAuth`; lit:`url` | 0 | (없음) |
| fastapi_15661 | fastapi | 0/1 | 14 (1/10/3) | attr:`exit_code`; attr:`output`; attr:`read_text`; exc:`RuntimeError`; lit:`"""FastAPI framework, high performance, …`; lit:`## 0.136.4 (2026-05-30)`; lit:`## 0.137.0 (2026-05-30)`; lit:`## Highlights\n\n* Fix something.\n`; lit:`### Fixes\n\n* Fix something.\n`; lit:`0.136.3\n`; lit:`Prepared release 0.136.4 (2026-05-30)`; lit:`Prepared release 0.137.0 (2026-05-30)`; lit:`__version__ = "0.136.4"\n`; lit:`__version__ = "0.137.0"\n` | 1 | `0`(generic_literal) |
| rich_3052 | rich | 4/2 | 1 (0/1/0) | lit:`foo` | 0 | (없음) |
| rich_3180 | rich | 0/1 | 6 (0/4/2) | attr:`_lines`; attr:`get`; lit:`123あり\nがとうご\nざいまし\nた\n`; lit:`abc`; lit:`def`; lit:`ghi` | 13 | `34`(len<=2); `8`(len<=2); `jk`(len<=2); `あ`(len<=2); `あ1`(len<=2); `う`(len<=2); `う7`(len<=2); `が`(len<=2); `が5`(len<=2); `と`(len<=2); `と6`(len<=2); `り`(len<=2); `り2`(len<=2) |
| rich_3468 | rich | 0/2 | 1 (0/0/1) | attr:`returncode` | 2 | `0`(generic_literal); `1`(generic_literal) |
| rich_3471 | rich | 1/0 | 1 (0/1/0) | lit:`long text that will be wrapped with a \nc…` | 0 | (없음) |
| rich_3480 | rich | 0/1 | 3 (0/2/1) | attr:`plain`; lit:`oneone`; lit:`twotwo` | 0 | (없음) |
| rich_3521 | rich | 0/1 | 2 (0/0/2) | attr:`cell_length`; attr:`text` | 1 | `0`(generic_literal) |
| rich_3535 | rich | 0/3 | 0 (0/0/0) | (없음) | 0 | (없음) |
| rich_3675 | rich | 4/2 | 5 (0/2/3) | attr:`called_isatty`; attr:`file`; attr:`is_terminal`; lit:`\x1b[1mfoo\x1b[0m\n`; lit:`\x1b[1mfoo\x1b[0m bar baz\n` | 1 | `getvalue`(machinery) |
| rich_3772 | rich | 0/1 | 1 (0/0/1) | attr:`__cause__` | 0 | (없음) |
| rich_3930 | rich | 2/0 | 3 (0/1/2) | attr:`_lines`; attr:`unicode_version`; lit:`17.0.0` | 1 | `3`(len<=2) |
| rich_3934 | rich | 1/2 | 1 (0/1/0) | lit:`\x1b[?25l\r\x1b[2K\x1b[?25h\r` | 1 | `\n`(len<=2) |
| rich_3938 | rich | 0/1 | 1 (0/0/1) | attr:`split_lines_terminator` | 2 | `False`(generic_literal); `True`(generic_literal) |
| rich_4006 | rich | 0/2 | 0 (0/0/0) | (없음) | 0 | (없음) |
| rich_4077 | rich | 0/1 | 1 (0/0/1) | attr:`isatty` | 0 | (없음) |

### 2. 과제별 범위 파일 수와 동작 토큰 적중률 (적중한 토큰 수 / 동작 토큰 수; 위치 수는 괄호)

primary = 단어 경계/부분 문자열 일치, strict = 예외는 raise·raises 문맥만 / 속성은 `.이름`·def 만, control = 같은 저장소의 다른 과제 토큰을 이 과제 범위에서 찾은 값(우연 수준 대조).

| 과제 | 파일 수 a/b/c/b2 | primary a | b | c | abc | strict abc | control a | b | c |
|---|---|---|---|---|---|---|---|---|---|
| fastapi_14258 | 1/0/21/0 | 0.000 (0) | 0.000 (0) | 0.000 (0) | 0.000 | 0.000 | 0.083 | 0.000 | 0.333 |
| fastapi_14986 | 2/1/25/0 | 0.417 (83) | 0.167 (45) | 0.167 (36) | 0.417 | 0.417 | 0.071 | 0.000 | 0.143 |
| fastapi_15661 | 0/0/12/0 | 0.000 (0) | 0.000 (0) | 0.214 (40) | 0.214 | 0.214 | 0.000 | 0.000 | 0.000 |
| rich_3052 | 1/1/77/1 | 0.000 (0) | 1.000 (8) | 1.000 (99) | 1.000 | 1.000 | 0.333 | 0.167 | 0.833 |
| rich_3180 | 2/1/76/2 | 0.500 (10) | 0.333 (6) | 0.833 (1284) | 0.833 | 0.833 | 0.000 | 0.000 | 0.000 |
| rich_3468 | 1/1/77/1 | 0.000 (0) | 0.000 (0) | 0.000 (0) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| rich_3471 | 1/1/77/1 | 0.000 (0) | 0.000 (0) | 0.000 (0) | 0.000 | 0.000 | 0.333 | 0.333 | 0.333 |
| rich_3480 | 1/1/77/1 | 0.333 (55) | 0.333 (23) | 0.333 (29) | 0.333 | 0.333 | 0.500 | 0.500 | 1.000 |
| rich_3521 | 1/1/77/1 | 1.000 (65) | 1.000 (15) | 1.000 (572) | 1.000 | 1.000 | - | - | - |
| rich_3535 | 2/2/76/1 | - (0) | - (0) | - (0) | - | - | 0.000 | 0.200 | 0.400 |
| rich_3675 | 2/1/76/1 | 0.400 (38) | 0.600 (85) | 0.400 (87) | 0.600 | 0.600 | 0.000 | 0.000 | 1.000 |
| rich_3772 | 1/1/77/1 | 1.000 (1) | 0.000 (0) | 0.000 (0) | 1.000 | 0.000 | 0.000 | 0.000 | 0.333 |
| rich_3930 | 3/1/75/2 | 0.000 (0) | 0.000 (0) | 0.333 (19) | 0.333 | 0.333 | 0.000 | 0.000 | 0.000 |
| rich_3934 | 2/2/75/1 | 0.000 (0) | 0.000 (0) | 0.000 (0) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| rich_3938 | 2/2/75/2 | 0.000 (0) | 0.000 (0) | 0.000 (0) | 0.000 | 0.000 | - | - | - |
| rich_4006 | 1/1/76/1 | - (0) | - (0) | - (0) | - | - | 0.000 | 0.000 | 1.000 |
| rich_4077 | 1/1/76/1 | 0.000 (0) | 0.000 (0) | 1.000 (6) | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 |

### 3. 그룹별 범위 적중률 (동작 토큰이 0개인 과제는 제외하고 평균)

| 그룹 | 변형 | 범위 | 과제 평균 | 실행 평균(실행 가중) | 적중이 있는 과제 수 |
|---|---|---|---|---|---|
| D-wrong (실행 15, 과제 7) | primary | a | 0.117 | 0.134 | 2 |
| D-wrong (실행 15, 과제 7) | primary | b | 0.252 | 0.438 | 3 |
| D-wrong (실행 15, 과제 7) | primary | c | 0.271 | 0.429 | 4 |
| D-wrong (실행 15, 과제 7) | primary | b2 | 0.276 | 0.471 | 3 |
| D-wrong (실행 15, 과제 7) | primary | abc | 0.336 | 0.499 | 4 |
| D-wrong (실행 15, 과제 7) | strict | a | 0.117 | 0.134 | 2 |
| D-wrong (실행 15, 과제 7) | strict | b | 0.252 | 0.438 | 3 |
| D-wrong (실행 15, 과제 7) | strict | c | 0.271 | 0.429 | 4 |
| D-wrong (실행 15, 과제 7) | strict | b2 | 0.276 | 0.471 | 3 |
| D-wrong (실행 15, 과제 7) | strict | abc | 0.336 | 0.499 | 4 |
| D-wrong (실행 15, 과제 7) | no_attr | a | 0.052 | 0.024 | 1 |
| D-wrong (실행 15, 과제 7) | no_attr | b | 0.227 | 0.406 | 3 |
| D-wrong (실행 15, 과제 7) | no_attr | c | 0.156 | 0.273 | 2 |
| D-wrong (실행 15, 과제 7) | no_attr | b2 | 0.214 | 0.400 | 2 |
| D-wrong (실행 15, 과제 7) | no_attr | abc | 0.266 | 0.424 | 3 |
| D-wrong (실행 15, 과제 7) | control | a | 0.117 | 0.127 | 4 |
| D-wrong (실행 15, 과제 7) | control | b | 0.071 | 0.067 | 2 |
| D-wrong (실행 15, 과제 7) | control | c | 0.378 | 0.565 | 5 |
| D-wrong (실행 15, 과제 7) | control | b2 | 0.071 | 0.067 | 2 |
| D-wrong (실행 15, 과제 7) | control | abc | - | - | - |
| D-weak (실행 21, 과제 14) | primary | a | 0.304 | 0.253 | 6 |
| D-weak (실행 21, 과제 14) | primary | b | 0.286 | 0.315 | 6 |
| D-weak (실행 21, 과제 14) | primary | c | 0.412 | 0.397 | 8 |
| D-weak (실행 21, 과제 14) | primary | b2 | 0.286 | 0.315 | 5 |
| D-weak (실행 21, 과제 14) | primary | abc | 0.533 | 0.500 | 9 |
| D-weak (실행 21, 과제 14) | strict | a | 0.221 | 0.191 | 5 |
| D-weak (실행 21, 과제 14) | strict | b | 0.286 | 0.315 | 6 |
| D-weak (실행 21, 과제 14) | strict | c | 0.412 | 0.397 | 8 |
| D-weak (실행 21, 과제 14) | strict | b2 | 0.286 | 0.315 | 5 |
| D-weak (실행 21, 과제 14) | strict | abc | 0.450 | 0.437 | 8 |
| D-weak (실행 21, 과제 14) | no_attr | a | 0.159 | 0.111 | 2 |
| D-weak (실행 21, 과제 14) | no_attr | b | 0.299 | 0.359 | 4 |
| D-weak (실행 21, 과제 14) | no_attr | c | 0.276 | 0.293 | 4 |
| D-weak (실행 21, 과제 14) | no_attr | b2 | 0.286 | 0.350 | 3 |
| D-weak (실행 21, 과제 14) | no_attr | abc | 0.386 | 0.420 | 5 |
| D-weak (실행 21, 과제 14) | control | a | 0.075 | 0.065 | 3 |
| D-weak (실행 21, 과제 14) | control | b | 0.156 | 0.128 | 4 |
| D-weak (실행 21, 과제 14) | control | c | 0.476 | 0.492 | 8 |
| D-weak (실행 21, 과제 14) | control | b2 | 0.139 | 0.097 | 3 |
| D-weak (실행 21, 과제 14) | control | abc | - | - | - |

### 4. C 라벨 분포 (실행 단위 / 과제 단위)

과제 단위 = 과제별 라벨 비율을 구한 뒤 과제 평균. 사전 규칙의 두 양: cue_rate=(C-seen+C-unseen)/전체, unseen_among_cue=C-unseen/(C-seen+C-unseen), seen_among_cue, absent_rate.

| 그룹 | 변형 | 단위 | n | C-seen | C-unseen | C-absent | cue_rate | unseen_among_cue | seen_among_cue | absent_rate | 과제 다수결 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| D-wrong | primary | 실행 | 15 | 7 | 4 | 4 | 0.733 | 0.364 | 0.636 | 0.267 | |
| D-wrong | primary | 과제 | 7 | 0.357 | 0.214 | 0.429 | 0.571 | 0.375 | 0.625 | 0.429 | {'C-absent': 3, 'C-seen/C-unseen': 1, 'C-seen': 2, 'C-unseen': 1} |
| D-wrong | pre_edit | 실행 | 15 | 5 | 6 | 4 | 0.733 | 0.545 | 0.455 | 0.267 | |
| D-wrong | pre_edit | 과제 | 7 | 0.286 | 0.286 | 0.429 | 0.571 | 0.500 | 0.500 | 0.429 | {'C-absent': 3, 'C-unseen': 2, 'C-seen': 2} |
| D-wrong | content_fb | 실행 | 15 | 7 | 4 | 4 | 0.733 | 0.364 | 0.636 | 0.267 | |
| D-wrong | content_fb | 과제 | 7 | 0.357 | 0.214 | 0.429 | 0.571 | 0.375 | 0.625 | 0.429 | {'C-absent': 3, 'C-seen/C-unseen': 1, 'C-seen': 2, 'C-unseen': 1} |
| D-wrong | strict | 실행 | 15 | 7 | 4 | 4 | 0.733 | 0.364 | 0.636 | 0.267 | |
| D-wrong | strict | 과제 | 7 | 0.357 | 0.214 | 0.429 | 0.571 | 0.375 | 0.625 | 0.429 | {'C-absent': 3, 'C-seen/C-unseen': 1, 'C-seen': 2, 'C-unseen': 1} |
| D-wrong | bc_only | 실행 | 15 | 7 | 4 | 4 | 0.733 | 0.364 | 0.636 | 0.267 | |
| D-wrong | bc_only | 과제 | 7 | 0.357 | 0.214 | 0.429 | 0.571 | 0.375 | 0.625 | 0.429 | {'C-absent': 3, 'C-seen/C-unseen': 1, 'C-seen': 2, 'C-unseen': 1} |
| D-wrong | no_attr | 실행 | 15 | 3 | 6 | 6 | 0.600 | 0.667 | 0.333 | 0.400 | |
| D-wrong | no_attr | 과제 | 7 | 0.214 | 0.214 | 0.571 | 0.429 | 0.500 | 0.500 | 0.571 | {'C-absent': 4, 'C-seen/C-unseen': 1, 'C-unseen': 1, 'C-seen': 1} |
| D-wrong | control | 실행 | 15 | 7 | 5 | 3 | 0.800 | 0.417 | 0.583 | 0.200 | |
| D-wrong | control | 과제 | 7 | 0.429 | 0.286 | 0.286 | 0.714 | 0.400 | 0.600 | 0.286 | {'C-seen': 3, 'C-unseen': 2, 'C-absent': 2} |
| D-weak | primary | 실행 | 21 | 7 | 4 | 10 | 0.524 | 0.364 | 0.636 | 0.476 | |
| D-weak | primary | 과제 | 14 | 0.429 | 0.214 | 0.357 | 0.643 | 0.333 | 0.667 | 0.357 | {'C-seen': 6, 'C-absent': 5, 'C-unseen': 3} |
| D-weak | pre_edit | 실행 | 21 | 7 | 4 | 10 | 0.524 | 0.364 | 0.636 | 0.476 | |
| D-weak | pre_edit | 과제 | 14 | 0.429 | 0.214 | 0.357 | 0.643 | 0.333 | 0.667 | 0.357 | {'C-seen': 6, 'C-absent': 5, 'C-unseen': 3} |
| D-weak | content_fb | 실행 | 21 | 7 | 4 | 10 | 0.524 | 0.364 | 0.636 | 0.476 | |
| D-weak | content_fb | 과제 | 14 | 0.429 | 0.214 | 0.357 | 0.643 | 0.333 | 0.667 | 0.357 | {'C-seen': 6, 'C-absent': 5, 'C-unseen': 3} |
| D-weak | strict | 실행 | 21 | 7 | 3 | 11 | 0.476 | 0.300 | 0.700 | 0.524 | |
| D-weak | strict | 과제 | 14 | 0.429 | 0.143 | 0.429 | 0.571 | 0.250 | 0.750 | 0.429 | {'C-seen': 6, 'C-absent': 6, 'C-unseen': 2} |
| D-weak | bc_only | 실행 | 21 | 5 | 5 | 11 | 0.476 | 0.500 | 0.500 | 0.524 | |
| D-weak | bc_only | 과제 | 14 | 0.286 | 0.286 | 0.429 | 0.571 | 0.500 | 0.500 | 0.429 | {'C-unseen': 4, 'C-seen': 4, 'C-absent': 6} |
| D-weak | no_attr | 실행 | 21 | 2 | 5 | 14 | 0.333 | 0.714 | 0.286 | 0.667 | |
| D-weak | no_attr | 과제 | 14 | 0.143 | 0.214 | 0.643 | 0.357 | 0.600 | 0.400 | 0.643 | {'C-seen': 2, 'C-absent': 9, 'C-unseen': 3} |
| D-weak | control | 실행 | 21 | 4 | 9 | 8 | 0.619 | 0.692 | 0.308 | 0.381 | |
| D-weak | control | 과제 | 14 | 0.214 | 0.357 | 0.429 | 0.571 | 0.625 | 0.375 | 0.429 | {'C-unseen': 5, 'C-absent': 6, 'C-seen': 3} |

변형: primary=전체 trace·위치 기반 / pre_edit=첫 소스 편집 호출 전의 관찰만 / content_fb=위치 외에 적중 줄 내용이 어떤 읽기 출력에든 나오면 봄 / strict=strict 일치 규칙 / bc_only=범위 (b)(c)만 / no_attr=exc·lit 토큰만(속성 이름 제외) / control=다른 과제 토큰(우연 수준 대조).

동작 토큰이 0개인 과제(C-absent 가 자동으로 됨)를 뺀 분포 (primary):

| 그룹 | 단위 | n(실행/과제) | C-seen | C-unseen | C-absent | cue_rate | unseen_among_cue | seen_among_cue | absent_rate |
|---|---|---|---|---|---|---|---|---|---|
| D-wrong | 실행 | 15 | 7 | 4 | 4 | 0.733 | 0.364 | 0.636 | 0.267 |
| D-wrong | 과제 | 7 | 0.357 | 0.214 | 0.429 | 0.571 | 0.375 | 0.625 | 0.429 |
| D-weak | 실행 | 16 | 7 | 4 | 5 | 0.688 | 0.364 | 0.636 | 0.312 |
| D-weak | 과제 | 12 | 0.500 | 0.250 | 0.250 | 0.750 | 0.333 | 0.667 | 0.250 |

### 5. 과제별 실행 라벨 (primary)

| 그룹 | 과제 | 실행 수 | C 라벨 | 적중 위치 수 | 실행당 본 위치 평균 | 범위 파일을 읽은 실행 비율 a/b/c/b2 |
|---|---|---|---|---|---|---|
| D-wrong | fastapi_14258 | 2 | {'C-absent': 2} | 0 | 0.0 | 1.0/0.0/0.5/0.0 |
| D-wrong | fastapi_14986 | 1 | {'C-seen': 1} | 164 | 31.0 | 1.0/0.0/1.0/0.0 |
| D-wrong | rich_3052 | 4 | {'C-seen': 2, 'C-unseen': 2} | 107 | 4.0 | 1.0/0.5/0.0/0.5 |
| D-wrong | rich_3471 | 1 | {'C-absent': 1} | 0 | 0.0 | 1.0/0.0/1.0/0.0 |
| D-wrong | rich_3675 | 4 | {'C-seen': 4} | 210 | 16.0 | 1.0/1.0/1.0/1.0 |
| D-wrong | rich_3930 | 2 | {'C-unseen': 2} | 19 | 0.0 | 1.0/0.5/1.0/0.5 |
| D-wrong | rich_3934 | 1 | {'C-absent': 1} | 0 | 0.0 | 1.0/0.0/1.0/0.0 |
| D-weak | fastapi_14986 | 1 | {'C-seen': 1} | 164 | 36.0 | 1.0/0.0/1.0/0.0 |
| D-weak | fastapi_15661 | 1 | {'C-unseen': 1} | 40 | 0.0 | 0.0/0.0/1.0/0.0 |
| D-weak | rich_3052 | 2 | {'C-unseen': 2} | 107 | 0.0 | 1.0/0.0/0.0/0.0 |
| D-weak | rich_3180 | 1 | {'C-seen': 1} | 1300 | 16.0 | 1.0/0.0/1.0/0.0 |
| D-weak | rich_3468 | 2 | {'C-absent': 2} | 0 | 0.0 | 1.0/0.0/0.5/0.0 |
| D-weak | rich_3480 | 1 | {'C-seen': 1} | 107 | 14.0 | 1.0/0.0/1.0/0.0 |
| D-weak | rich_3521 | 1 | {'C-seen': 1} | 652 | 47.0 | 1.0/1.0/0.0/1.0 |
| D-weak | rich_3535 | 3 | {'C-absent': 3} | 0 | 0.0 | 1.0/0.33/1.0/0.33 |
| D-weak | rich_3675 | 2 | {'C-seen': 2} | 210 | 15.0 | 1.0/0.5/1.0/0.5 |
| D-weak | rich_3772 | 1 | {'C-unseen': 1} | 1 | 0.0 | 1.0/0.0/0.0/0.0 |
| D-weak | rich_3934 | 2 | {'C-absent': 2} | 0 | 0.0 | 1.0/0.5/0.0/0.5 |
| D-weak | rich_3938 | 1 | {'C-absent': 1} | 0 | 0.0 | 1.0/1.0/1.0/1.0 |
| D-weak | rich_4006 | 2 | {'C-absent': 2} | 0 | 0.0 | 1.0/0.5/0.0/0.5 |
| D-weak | rich_4077 | 1 | {'C-seen': 1} | 6 | 6.0 | 1.0/1.0/1.0/1.0 |

### 6. 실행별 라벨 (전 변형)

| 그룹 | 출처 | 과제 | primary | pre_edit | content_fb | strict | bc_only | no_attr | control | 적중 위치 | 본 위치 | 본 범위 | 본 적중 토큰 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D-weak | abv2/v9_budgetfit | fastapi_14986 | C-seen | C-seen | C-seen | C-seen | C-unseen | C-seen | C-unseen | 164 | 36 | a | attr:get; lit:/api/v1; lit:ui.initOAuth; lit:url |
| D-weak | compare_v20/v10_temp10 | fastapi_15661 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-absent | 40 | 0 | - | - |
| D-weak | abv2/v10_temp10 | rich_3052 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-seen | 107 | 0 | - | - |
| D-weak | compare_v28/v10_temp10 | rich_3052 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-seen | 107 | 0 | - | - |
| D-weak | abv2/v9_budgetfit | rich_3180 | C-seen | C-seen | C-seen | C-seen | C-seen | C-seen | C-absent | 1300 | 16 | a,c | attr:_lines; lit:abc; lit:def; lit:ghi |
| D-weak | compare_v23/v10_temp10 | rich_3468 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | 0 | 0 | - | - |
| D-weak | compare_v28/v10_temp10 | rich_3468 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | 0 | 0 | - | - |
| D-weak | compare_budget/v10_temp10 | rich_3480 | C-seen | C-seen | C-seen | C-seen | C-unseen | C-absent | C-seen | 107 | 14 | a | attr:plain |
| D-weak | compare_budget/v10_temp10 | rich_3521 | C-seen | C-seen | C-seen | C-seen | C-seen | C-absent | C-absent | 652 | 47 | a,b | attr:cell_length; attr:text |
| D-weak | abv2/v10_temp10 | rich_3535 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-unseen | 0 | 0 | - | - |
| D-weak | abv2/v9_budgetfit | rich_3535 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-unseen | 0 | 0 | - | - |
| D-weak | compare_v20/v10_temp10 | rich_3535 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-unseen | 0 | 0 | - | - |
| D-weak | compare_v20/v10_temp10 | rich_3675 | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | C-unseen | 210 | 15 | a,c | attr:file; attr:is_terminal |
| D-weak | compare_v23/v10_temp10 | rich_3675 | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | C-unseen | 210 | 15 | a,b | attr:file; attr:is_terminal |
| D-weak | compare_v28/v10_temp10 | rich_3772 | C-unseen | C-unseen | C-unseen | C-absent | C-absent | C-absent | C-unseen | 1 | 0 | - | - |
| D-weak | abv2/v10_temp10 | rich_3934 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | 0 | 0 | - | - |
| D-weak | compare_editpath/v10_temp10 | rich_3934 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | 0 | 0 | - | - |
| D-weak | abv2/v9_budgetfit | rich_3938 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | 0 | 0 | - | - |
| D-weak | abv2/v10_temp10 | rich_4006 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-unseen | 0 | 0 | - | - |
| D-weak | abv2/v9_budgetfit | rich_4006 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-unseen | 0 | 0 | - | - |
| D-weak | abv2/v10_temp10 | rich_4077 | C-seen | C-seen | C-seen | C-seen | C-seen | C-absent | C-seen | 6 | 6 | c | attr:isatty |
| D-wrong | abv2/v10_temp10 | fastapi_14258 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-seen | 0 | 0 | - | - |
| D-wrong | abv2/v9_budgetfit | fastapi_14258 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-seen | 0 | 0 | - | - |
| D-wrong | compare_v28/v10_temp10 | fastapi_14986 | C-seen | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | 164 | 31 | a,c | attr:get; lit:/api/v1; lit:ui.initOAuth; lit:url |
| D-wrong | abv2/v9_budgetfit | rich_3052 | C-seen | C-unseen | C-seen | C-seen | C-seen | C-seen | C-seen | 107 | 8 | b | lit:foo |
| D-wrong | compare_v20/v10_temp10 | rich_3052 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-seen | 107 | 0 | - | - |
| D-wrong | compare_v23/v10_temp10 | rich_3052 | C-seen | C-unseen | C-seen | C-seen | C-seen | C-seen | C-seen | 107 | 8 | b | lit:foo |
| D-wrong | compare_v24/v10_temp10 | rich_3052 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-seen | 107 | 0 | - | - |
| D-wrong | compare_budget/v10_temp10 | rich_3471 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-seen | 0 | 0 | - | - |
| D-wrong | abv2/v10_temp10 | rich_3675 | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | C-unseen | 210 | 16 | a,b | attr:file; attr:is_terminal |
| D-wrong | abv2/v9_budgetfit | rich_3675 | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | C-unseen | 210 | 14 | a,b | attr:file; attr:is_terminal |
| D-wrong | compare_v24/v10_temp10 | rich_3675 | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | C-unseen | 210 | 20 | a,b | attr:file; attr:is_terminal |
| D-wrong | compare_v28/v10_temp10 | rich_3675 | C-seen | C-seen | C-seen | C-seen | C-seen | C-unseen | C-unseen | 210 | 14 | a,b | attr:file; attr:is_terminal |
| D-wrong | abv2/v10_temp10 | rich_3930 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-absent | C-absent | 19 | 0 | - | - |
| D-wrong | abv2/v9_budgetfit | rich_3930 | C-unseen | C-unseen | C-unseen | C-unseen | C-unseen | C-absent | C-absent | 19 | 0 | - | - |
| D-wrong | compare_budget/v10_temp10 | rich_3934 | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | C-absent | 0 | 0 | - | - |

## 3. 측정 주의 (사실)

- **표본**: D-wrong 은 7과제(실행 15)이고 rich_3052·rich_3675 가 각 4실행이다. 실행은 독립 표본이 아니다(과제 반복). D-weak 21실행에는 indeprepro 검토에서 "종료 코드 0에 `Test failed:` 만 출력"을 실패로 세면 D-wrong 이 되는 rich_3521(compare_budget)이 D-weak 로 들어 있다(라벨은 summary_runs 그대로 사용; 그 실행의 C 라벨은 C-seen).
- **동작 토큰이 없는 과제**: D-weak 의 rich_3535·rich_4006 은 동작 토큰이 0개(단언이 변수끼리 비교이거나 일반 토큰뿐)라 C-absent 로 자동 분류된다. 이 과제들을 뺀 분포를 표 4 아래에 따로 냈다(D-weak 16실행·12과제). D-wrong 7과제는 모두 동작 토큰이 1개 이상이다(rich_3052 는 `foo` 한 개, rich_3471 은 긴 문자열 한 개, fastapi_14258 은 `AssertionError` 한 개).
- **토큰이 가벼운 과제가 많다**: rich_3052 의 토큰은 리터럴 `foo` 하나이고, 이 문자열은 (b) 짝 테스트 파일 8곳과 (c) 99곳에서 적중한다. 그래서 적중 위치 수는 "의미 있는 단서 수"가 아니다. `rich_3180` 등 `attr` 토큰(`get`, `text`, `file`, `plain`)도 흔한 이름이라 적중 위치가 수백~천 개가 된다.
- **긴 리터럴·이스케이프 시퀀스**: 문자열 리터럴 전체가 한 줄에 그대로 들어 있어야 적중한다(소스에서는 `\x1b…` 이스케이프나 여러 줄 문자열이 흔해서 잘 적중하지 않는다). rich_3471·rich_3934 의 토큰이 이런 경우다.
- **예외 단서**: fastapi_14258 의 동작 토큰 `AssertionError` 는 범위 (a)(b)(c) 어느 파일에도 이름으로 나오지 않는다. 적중 0은 "`AssertionError` 라는 이름이 없다"는 뜻이다. `assert` 문 자체의 사용은 이 지표가 보지 못한다.
- **primary 와 strict 의 적중률은 같다**: strict 는 위치 수만 줄이고 "한 번이라도 적중한 토큰 수"는 이 17과제에서 바꾸지 않았다. content_fb 도 primary 와 라벨이 같다(위치로 못 본 적중 줄이 읽기 출력 내용에도 없었다).
- **control**: 다른 과제 토큰을 같은 범위에서 찾은 적중률(표 3, 과제 평균 primary / no_attr / control): D-wrong (a) 0.117 / 0.052 / 0.117, (b) 0.252 / 0.227 / 0.071, (c) 0.271 / 0.156 / 0.378; D-weak (a) 0.304 / 0.159 / 0.075, (b) 0.286 / 0.299 / 0.156, (c) 0.412 / 0.276 / 0.476. control 의 C 라벨 분포도 표 4 에 있다.
- **(a) 범위**: 정답 패치가 고치는 파일은 모델이 거의 항상 읽는다(표 5 의 a 열: 정답이 고치는 파일이 있는 과제는 모두 1.0). (a) 안의 적중은 이슈가 가리키는 함수 주변이라 "저장소 관례"가 아닌 이슈 대상 코드일 수 있다. 그래서 `bc_only` 변형(범위 (b)(c)만)을 함께 냈다. `primary` 는 편집 뒤의 `read_file` 줄 번호를 base 줄 번호와 그대로 비교하므로 (a) 파일에서는 어긋날 수 있고, `pre_edit` 변형이 이 부분을 보완한다.
- **trace 해석 한계**: 한 단계에 도구 호출이 둘 이상인 경우는 이 36실행에서 0건. `python3 -c`·스크립트·`tail`·`nl`·`awk` 출력은 위치로 해석하지 않는다(위치 해석이 안 되는 출력은 `content_fb` 변형만 반영). `edit_file` 의 결과는 읽기로 세지 않는다. 도구 출력이 잘렸다면(출력 상한) 잘린 뒤의 줄은 못 본 것으로 센다 — 잘림 여부는 따로 확인하지 않았다.
- **줄 번호**: 소스 (a) 파일은 편집 뒤 줄 번호가 밀린다. `pre_edit` 변형이 편집 전 관찰만 쓰는 이유다. base 줄 번호와 비교하므로 편집 뒤 `grep -n` 출력은 어긋날 수 있다.
- **속성 이름 토큰(`no_attr`)**: 속성·메서드 이름은 모델이 고치는 파일 안에 거의 항상 있다(primary 에서 C-seen 이 된 D-wrong 7실행 중 rich_3675 의 4실행은 `attr:file`·`attr:is_terminal` 속성 토큰만으로 seen 이 됐고(no_attr 에서는 C-unseen), rich_3052 의 2실행은 `lit:foo` 하나로 seen 이 됐으며, fastapi_14986 1실행은 lit 토큰으로도 seen 이다). 그래서 exc·lit 토큰만으로 라벨을 낸 `no_attr` 변형을 표 4·6 에 함께 둔다. 표 6 의 '본 적중 토큰' 칸이 실행마다 seen 을 만든 토큰이다.
- **우연 수준**: 적중률·C 라벨은 "토큰 이름이 저장소에 나온다"만 센다. 그 줄이 정답 동작과 같은 의미의 관례(같은 예외 타입을 던지는 줄 등)인지는 사람 판정이 금지라 보지 않았다.
- **재현**: 입력은 indeprepro 의 `summary_runs.json`·`runs.json`(trace 경로 포함, 리뷰어 캐시 `~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/`·`data/compare_*_gpu/`)과 `data/raw/{tasks.jsonl,snapshots/}` 다. 실행 시간은 약 4초.

## 4. 작업 기록 (t_4544cc43, 2026-11-04, CPU만·GPU 0·push 없음·제출 없음)

수치와 정의만 적는다(해석은 reviewer). 정의·전체 표: 이 문서. 스크립트 `analysis/convcue.py`(run/render), 테스트 `tests/convcue/test_convcue.py`(13개).
- 구현 이력: (1) 처음 `_consts` 가 `ast.walk` 로 비교 안쪽 모든 상수를 모아 `lines[0] == Text(x * 2)` 의 `0`, `2` 같은 인덱스·인자를 리터럴로 센 것을 "비교 피연산자 자체가 리터럴" 규칙으로 바꿨다. (2) 정답 패치의 새 파일을 (a)로 읽으려다 스냅샷에 없어 빠지는 문제(rich_3930 의 `_unicode_data/*`)를 새 파일 판정(`new file mode`, `--- /dev/null`, 첫 hunk `@@ -0,0`)으로 고쳤다. 새 파일의 디렉터리는 (c) 계산에만 쓴다.
 (3) `new_side_statements` 가 테스트 함수 안의 중첩 `def`(라우트 핸들러, 헬퍼 클래스 메서드)에서 현재 함수를 바꿔 그 뒤 단언을 버리던 것을, `def` 가 현재 함수의 `def` 와 같거나 얕게 들여쓰일 때만 함수를 바꾸도록 고쳤다(hunk 헤더의 `def` 는 헤더 텍스트의 들여쓰기 사용). 동작 토큰 수 변화: fastapi_14986 7→12, rich_3675 3→5, rich_3772 0→1, rich_4077 0→1(다른 과제는 변화 없음). D-wrong primary 는 7/4/4 로 그대로, D-weak primary 는 6/3/12 → 7/4/10, D-wrong bc_only 는 6/4/5 → 7/4/4. (4) 변형 `no_attr`(exc·lit 토큰만)과 표 6 의 '본 적중 토큰' 칸을 추가했다.
- 결과 요약(primary, seen/unseen/absent): D-wrong 실행 7/4/4 (cue_rate 0.733, unseen_among_cue 0.364), 과제 단위 0.357/0.214/0.429 (cue 0.571, unseen_among_cue 0.375); D-weak 실행 7/4/10 (cue 0.524, unseen_among_cue 0.364), 과제 단위 0.429/0.214/0.357.
- `no_attr`: D-wrong 실행 3/6/6 (cue 0.600, unseen_among_cue 0.667), 과제 단위 0.214/0.214/0.571 (cue 0.429, unseen_among_cue 0.500); D-weak 실행 2/5/14, 과제 단위 0.143/0.214/0.643.
