# LoRA v5 데이터 0~1단계 (카드 t_5b7289de, CPU만·TPU/GPU push 0·제출 0)

설계: `~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v5/design_user_1121.md` §3-1. 이 문서는 구현과 실측 숫자만 적는다.

## 상태: **D0 미달(둘째 기준)로 여기서 멈췄다. 1단계(학습 파일)는 하지 않았다.**
카드 지시: "D0 미달이면 여기서 멈추고 request-review로 보고한다. 1단계는 하지 않는다." `src/lora_v5/kit_build.py`(v3 복사본)도 만들지 않았다.
**→ 2026-11-21 20시 사용자 결정(override)으로 규칙을 고쳐 1단계를 했다(카드 t_5400271f). 이 문서 맨 아래 "1단계" 절을 본다.** 위쪽 0단계 숫자와 표는 그때 상태 그대로 둔다.

| D0 기준 | 값 | 판정 |
|---|---|---|
| 줄이 맞은 궤적 ≥ 534 (90%) | **593/593 (100%)** | 충족 |
| 학습 대상 단계 중 생각이 있는 단계 ≥ 80% | **14,634/20,234 = 72.32%** | **미달** |

## 만든 것
| 파일 | 역할 |
|---|---|
| `src/lora_v5/restore_thoughts.py` | 후보 593 선정, 키트 행·원본 행 찾기, 줄 맞추기, 단계별 교사 글 복원 → `data/lora_v5_src/restored.jsonl`(git 제외, sha256 `eb313b16…f6539`, 두 번 실행해 같음) |
| `src/lora_v5/d0_stats.py` | D0 수치·대조·참고 분포 → `analysis/lora_v5/d0_report.json` |
| `analysis/lora_v5/d0_crosscheck.py` (+`_out.txt`) | 줄 맞추기 코드를 쓰지 않고 원본 parquet에서 곧바로 센 독립 재계산 |
| `tests/lora_v5/test_restore.py` (+`run_tests.sh`) | 12개: 후보 593·6저장소, 포장 왕복, 실제 행 정렬·합계 일치, 변이(명령 문자열·파일 경로·편집 문자열·도구 이름·호출 삭제/중복·다른 행·think 삭제)가 모두 거부되는지 |
| `NOTICE.md` §17 | 원본 데이터셋·생성 모델·sha256·라이선스 |
| `analysis/lora_v5/src_sha256.txt` | 받은 파일 sha256 |

## 원본 받기
- `nebius/SWE-rebench-openhands-trajectories` 리비전 `35455389ab51bf5e2306bfd436ef72d0f98bf882`(키트 행의 `source_revision`과 같음), CC BY 4.0, 67,074행. 위치 `data/lora_v5_src/`(git 제외).
- `trajectories.parquet` 2,079,503,354 B, sha256 `14048dd1fcd22ce094b6e85f8a38f223a9ef1327031aaaad052804870212efa1` = HF LFS oid와 일치. LICENSE·README·config.toml·tools.json은 `analysis/lora_v5/src_sha256.txt`.
- `hf download`가 732 KB에서 더 진행하지 않아(2분 이상 같은 크기) 중단하고 `curl -C -`로 같은 리비전 URL에서 받았다. 디스크는 받기 전 47 GiB 여유.
- 줄 맞추기 규칙을 만들려고 키트의 `lora_build_external_A.py`·`_B.py`도 받았다(sha256이 키트 manifest 값과 일치). 키트가 원본을 어떻게 바꿨는지(셸 포장, 경로 치환, 편집기 호출 번역, 계획 호출 삭제, 비밀 치환)를 그 코드에서 읽었다.

## 줄 맞추기: 어느 열과 맞는가
- **키트 `id` = 원본 `trajectory_id`**(`chatcmpl-…`). 키트 `lora_build_external_B.py`가 `ident=row['trajectory_id']`(123행)를 레코드 `'id'`(135행)에 쓴다. 593/593에서 `instance_id`, `repo`도 같다.
- 신원 확인: 7개 열(`trajectory_id, instance_id, repo, trajectory, model_patch, resolved, exit_status`)을 키트와 같은 방식(`json.dumps(ensure_ascii=False, separators=(',',':'))`)으로 직렬화한 sha256이 키트의 `source_row_sha256`과 **593/593 일치**.
- 후보 593 = v3 교사 612(`analysis/lora_v3_kit/instances_train.txt`의 B) − native 검증 저장소 6곳(`analysis/lora_v4/instances_valid.txt`에서 읽음: asfhyp3/hyp3-sdk, astanin/python-tabulate, codesankalp/dsalgo, pre-commit/pre-commit-hooks, tern-tools/tern, ucfopen/canvasapi)의 19.

## 줄 맞추기 방법과 결과
원본의 `think`·`task_tracker` 호출(과 그 도구 결과)을 건너뛰고 나머지를 키트 호출과 순서대로 비교했다. 키트와 같은 변환을 기대값으로 만들어 비교한다.
- `execute_bash` → `run_command`: 키트 포장(`__public_sft_output=… cd <cwd> && (…)`)에 원본 명령(작업공간 루트를 `/workspace`로 치환)을 넣고 키트의 비밀 치환 규칙(`lora_sanitize.py`)을 거친 문자열이 키트 명령과 **전체 문자열 일치**. cwd는 각 셸 결과의 `[Current working directory: …]`를 따라간다.
- `str_replace_editor` → 디렉터리 보기 `find … -maxdepth N`(전체 문자열), 파일 보기 `read_file`(파일 경로), `create` → `write_file`(경로+내용), `str_replace` → `edit_file`(경로+old+new). `finish` → `submit_patch {}`.
- 호출 수, 도구, 인수가 하나라도 다르면 그 궤적을 버린다(이유를 `d0_align_fail.tsv`에 기록).
- **결과: 593/593 일치, 버린 궤적 0.** 예산 호출 수(submit_patch·get_status 제외)도 키트 `tool_calls`와 593/593 같다. 실패가 없다는 말이 헐거운 검사라서가 아님을 12개 테스트의 변이 거부로 확인했다.

## 대조 (궤적별 → 합계)
| 항목 | 원본에서 센 값 | 키트 값 | 차이 |
|---|---|---|---|
| think 호출 수 | 1,477 | `planning_calls_dropped.think` 1,477 | 0 (593/593 궤적 일치) |
| task_tracker 호출 수 | 282 | 282 | 0 |
| 글자 수: 모든 어시스턴트 메시지 `content` + `finish`의 `message` | 4,971,408 | `source_visible_prose_characters_omitted` 4,971,408 | **0.00%** (593/593 궤적에서 글자 단위로 같음) |

5% 기준에는 걸리지 않는다. 다만 **"복원할 글 497만 자"의 내용이 설계 문서의 가정과 다르다**(사실):
- 키트가 센 497만 자 = 단계에 붙는 `content` 3,947,123(호출을 낸 메시지 3,570,284 + think·task_tracker를 낸 메시지 376,839) + **`finish`의 최종 요약 1,024,285(20.6%)**. 최종 요약은 단계의 생각이 아니다(`submit_patch` 단계에 붙이지 않았다).
- **`think` 호출의 `thought` 2,205,313자는 키트 숫자에 들어 있지 않다**(키트는 think 호출을 `pending`에 넣기 전에 지웠다). 이것까지 합친 7,176,721자는 키트 숫자보다 44.4% 많다.
- 단계에 붙는 글(think + 모든 content, 시간순) 6,152,436자. 단계별 글자 수: 글이 있는 단계 14,827개, 중앙값 108자, p10 52, p90 1,590(평균 415).

## 생각 채우기 규칙(구현)
단계 k의 생각 = 직전 kept 호출 뒤에 나온 모든 어시스턴트 글을 **시간순**으로(각 메시지의 `content`, `think` 호출의 `thought`), 마지막이 k번째 호출을 낸 메시지의 `content`. 설계 문구("직전 think 글 + 그 호출을 낸 메시지의 content")를 문자 그대로 읽으면 think·task_tracker를 낸 메시지의 `content`(376,839자)가 빠진다. 시간순 쪽이 글을 덜 버리는 읽기라 택했고, 문자 그대로 읽은 값도 같이 적는다(둘 다 D0 미달).

## 생각이 있는 단계 (D0 둘째 기준)
"학습 대상 단계" = 오류 관찰로 끝난 호출(v3·v4와 같은 `error_turns`, 256단계)을 뺀 20,234단계.

| 읽기 | 생각 있는 단계 | 비율 |
|---|---|---|
| 시간순(채택) | 14,634/20,234 | **72.32%** |
| 문자 그대로(think + 호출을 낸 메시지 content) | 14,594/20,234 | 72.13% |
| 오류 단계를 안 빼고 전체 20,490 | 14,827 | 72.36% (독립 재계산 `d0_crosscheck`도 14,827/20,490 = 72.36%, 일치) |

- 단계의 글 종류: content만 13,350, think만 5, 둘 다 1,472, 없음 5,663.
- 궤적별 비율: 최소 0.429, p10 0.622, 중앙 0.725.
- 도구별(학습 대상 단계): write_file 99.76% · edit_file 89.5% · submit_patch 84.15% · run_command(find) 72.73% · read_file 71.46% · **run_command(bash) 65.28%**(10,946단계로 가장 많음).
- 직전 단계에 글이 있었는지: 있었을 때 70.0%, 없었을 때 75.3%, 첫 단계 100%. 연속 호출 중 첫 호출에만 글이 붙는 패턴은 아니다(해석: 교사가 단계의 약 28%에서 설명 없이 호출한다).
- 마지막 `submit_patch` 단계 593 중 글이 있는 것 499. `finish`의 요약을 붙여도(글 없는 마지막 단계 중 `finish` 메시지가 있는 것 94개, `d0_crosscheck`로 센 값) +94단계(+0.5%p)라 80%에 닿지 않는다(붙이지 않았다).
- 이 비율은 **정리 전**이다. 1단계의 정리(경로 치환, 도구 이름 문장 삭제, 한중일 글자 삭제, 비밀 치환)는 글을 더 비우므로 비율은 더 낮아진다.

## 1단계에 미치는 영향 (참고, 판정 아님)
설계 §3-1 "생각이 빈 단계가 20%를 넘는 궤적은 뺀다"를 정리 전 글에 적용하면 남는 궤적은 **110/593(3,719단계)**이다.

| 빈 단계 비율 상한 | 남는 궤적 | 단계 | 그 안에서 글 있는 단계 |
|---|---|---|---|
| ≤ 20% | 110 | 3,719 | 83.87% |
| ≤ 25% | 232 | 7,920 | 80.24% |
| ≤ 30% | 372 | 12,781 | 77.21% |
| ≤ 35% | 492 | 16,947 | 74.80% |
| ≤ 40% | 563 | 19,421 | 73.25% |
| 제한 없음 | 593 | 20,490 | 72.36% |

## 판단은 reviewer·사용자 몫
D0는 결과를 보기 전에 정한 기준이고 둘째 기준이 72.32% < 80%다. 선택지(봇의 추천 아님):
1. 설계대로 여기서 끝낸다.
2. 사용자가 D0 기준과 1단계의 "20% 초과 궤적 제거" 규칙을 바꿔서 진행한다(`사용자 결정(override)`로 기록). 예: 593궤적을 모두 쓰고 글이 있는 단계만 학습(14,634단계)하거나, 위 표의 상한을 고른다. 이때 학습 창 수·TPU 시간 추정은 설계의 4,256창 가정(497만 자 기준)이 아니라 위 6.15M자 기준으로 다시 잡아야 한다.
3. 설계를 바꾼다(예: 교사 글이 없는 단계의 처리).

재현: `.venv_h0211/bin/python src/lora_v5/restore_thoughts.py && .venv_h0211/bin/python src/lora_v5/d0_stats.py && .venv_h0211/bin/python analysis/lora_v5/d0_crosscheck.py && tests/lora_v5/run_tests.sh -q`

---

# 1단계: 학습 파일 (카드 t_5400271f, CPU만·TPU/GPU push 0·Kaggle 업로드 0·제출 0·git push 없음)

사용자 결정(override) 2026-11-21 20시의 기록은 `docs/gemma4_작업총정리.md` "LoRA v5 1단계: 사용자 결정(override)" 절이다. 바꾼 규칙: 593궤적 모두 사용 / 글이 남는 단계만 학습(없는 단계는 손실 0, 이력에는 서빙 템플릿이 빈 reasoning을 그리는 방식 그대로) / finish 최종 요약 안 씀 / 정리 규칙 / 나머지는 설계 그대로.

## 판정 (결과를 보기 전에 카드에 고정한 기준)
| 기준 | 값 | 판정 |
|---|---|---|
| 7번 멈춤: 학습되는 교사 단계 ≥ 13,171 | **14,295**(학습 대상 14,296 중 1개는 창에 안 들어감) | 해당 없음(계속) |
| 7번 멈춤: 학습 단계 0인 궤적 | **0** (궤적별 학습 단계 최소 14, 중앙 24, 최대 36) | 해당 없음 |
| 7번 멈춤: TPU 시간 추정 ≤ 7.5 h | **6.19 h** (보수) / 5.94 h (설계 0.5h) / 5.75 h (v4 실측 여유 0.306h) | 해당 없음 |
| D1 테스트: 마스크 불변식 | 글 없는 5,663 / 한중일 3 / 정리로 빈 345 / 오류 관찰 183 단계의 손실 토큰 **모두 0**, 학습 단계 14,296은 창 안에서 정확히 1번(1개는 창에 안 들어감), 손실 1 구간 14,295 = 학습된 단계 14,295, 구간마다 `<|channel>`…`<channel|>`…호출 1개…`<|tool_response>` | 통과 |
| D1 테스트: 두 번 빌드 sha | train `b0f04382…9670`, valid `043f1632…6a37`, manifest `31ed0273…f5ff`, build_report·instances_train.txt·render 로그도 두 번 모두 바이트 동일 | 통과 |
| D1 manifest | `check_dataset.py` ok(토크나이저 sha, 파일 sha·줄 수, 검증 행 규칙, 앞 64창 토큰·마스크 해시) | 통과 |
| D1 오염 0 | 아래 표, 총 겹침 0 (창 7,225개의 전체 텍스트 검사 포함) | 통과 |
| D1 `__public_sft` 0 | 출하 파일 전체 텍스트에서 0, 교사 창 4,257개 0 | 통과 |
| D1 학습 비율 ≥ 99% (분모 = 글이 남는 단계) | **14,295/14,296 = 99.993%** | 통과 (아래 "분모 해석" 참조) |
| D1 TPU 시간 추정 ≤ 7.5 h | 6.19 h | 통과 |

## 만든 것
| 파일 | 역할 |
|---|---|
| `src/lora_v5/kit_build.py` | v3 `kit_build.py`를 복사해 고친 것(v3·v4 코드는 그대로). 복원 글 정리 → 단계별 분류 → 렌더(R10 손실) → windows2 8,192 → native(v4) 두 번 → 검증 v4 232창 → 보고서(오염·마스크·시간) |
| `src/lora_v5/make_tpu_dataset.sh`, `check_dataset.py` | v4 것을 복사. vendor `prep_data.py` 그대로(variant `think8k`, id `weense/gemma4-lora-v5-data`, **업로드 없음**) → `data/lora_v5_ds/`(git 제외). manifest를 트레이너 방식으로 다시 계산 |
| `src/lora_v5/d1_summary.py` | 출하 파일(`data/lora_v5_ds/`)과 인스턴스 목록에서 D1 숫자를 다시 센다(빌드 장부를 쓰지 않음) → `analysis/lora_v5/d1_report.txt` |
| `tests/lora_v5/test_kit_build.py` (+`run_tests.sh`) | 14개(정리 규칙 단위, 포장 벗기기, 예산 줄 40/28, 합성 궤적의 6개 범주 마스크, 오염 검사가 글까지 읽는지, 변이, 실제 궤적 4개, 작은 빌드 두 번 sha·native 바이트 복사, 시간 모형). 0단계 12개와 함께 26개 통과 |
| `tests/lora_v5/mutants.py` | 한 줄씩 바꾼 복사본 15개로 테스트가 실제로 실패하는지 본다: **15/15 검출**(오류 단계 학습, 한중일 미검출·이력 노출, 포장 안 벗김, 머리줄·경로·sanitize 건너뜀, 빈 글 단계 학습, 글 손실 끔, 멈춤 토큰 손실 끔, 문맥 단위 재학습, 교사 예산 28, native 한 번, 오염 검사가 글을 안 읽음) |
| `analysis/lora_v5/build_report.json`, `instances_train.txt`, `d1_report.txt` | 빌드 보고서 전체, 교사 593 인스턴스 목록(학습 단계 수·창 수 포함), D1 재계산 출력 |

재현: `.venv_h0211/bin/python src/lora_v5/kit_build.py all && bash src/lora_v5/make_tpu_dataset.sh && .venv_h0211/bin/python src/lora_v5/check_dataset.py && .venv_h0211/bin/python src/lora_v5/d1_summary.py > analysis/lora_v5/d1_report.txt && tests/lora_v5/run_tests.sh -q && .venv_h0211/bin/python tests/lora_v5/mutants.py` (빌드 약 1.5분).

## 구현한 규칙 (카드 1~5)
- 손실(v4 R10): 학습 단계 하나 = `<|channel>thought\n` + 글 + `\n<channel|>` + 호출 + `<|tool_response>` 한 덩어리가 손실 1. 나머지(헤더, 문맥, 도구 응답, 글 없는 단계)는 0. v3의 "글 0, 호출 1, 멈춤 0"과 다르다.
- 글 없는 단계는 서빙 템플릿이 빈 reasoning을 그리는 대로(채널 없이 `<tool_response|><|tool_call>…`) 이력에만 둔다(테스트가 확인).
- 정리 순서: 경로(`/workspace/<원본폴더>` → `/workspace`) → `lora_sanitize.py` Scanner → `^#+ *Phase <숫자>` 머리줄 삭제 → 앞뒤 공백 제거. 한중일 문자 판정은 정리 전 원문에서 한다. 여러 조각(think 호출 글, 메시지 content)은 시간순으로 각각 공백 제거 뒤 빈 줄 하나로 잇는다.
- 호출: 11,070개 `run_command`의 `__public_sft_output` 포장을 벗겨 안쪽 명령만 둔다(이력의 모든 호출). 렌더 결과에 `__public_sft` 0.
- 예산: 교사 창의 첫 user "Tool calls allowance"만 40(하네스 프롬프트 빌더를 그 값으로 호출), native 창은 v4 것 그대로 28. v10 system 프롬프트는 그대로.
- native: v4 `render_8192/train.jsonl` 1,368창을 두 번 바이트 그대로 붙이고, valid는 v4 232창 파일을 바이트 그대로 복사(sha `043f1632…`, 입력 sha를 코드가 검사).

## 정리 규칙별 적용 건수 (20,490단계, 원본 글이 있는 단계 14,827)
| 규칙 | 건수 |
|---|---|
| 경로를 `/workspace`로 | 글 1,002개, 치환 1,392곳 (정리 뒤 원본 폴더 모양 경로 0) |
| `lora_sanitize.py` Scanner | 글 0개 (일치 0, `[REDACTED_`가 든 글 0) |
| `# … Phase <n>` 머리줄 삭제 | 글 3,763개, 줄 4,769개 (정리 뒤 남은 `Phase <n>` 머리줄 0) |
| 앞뒤 공백 제거 | 글 2,271개 (규칙 아님, 보고용) |
| 한중일 문자가 든 글 → 학습 안 함 | 3단계 (이력에도 글을 보이지 않음) |
| 정리 뒤 글이 비어 → 학습 안 함 | 345단계 |
| OpenHands 도구 이름 문장 삭제 | 하지 않음. 정리 뒤 글에서 `execute_bash`·`str_replace_editor`·`task_tracker` 0건 |
| 오류 관찰로 끝난 호출 → 손실 0 | 243단계(그중 글이 남은 183단계는 이력에만) |

단계 퍼널: 20,490 → 글 없음 5,663 → 한중일 3 → 정리로 빔 345 → 글 남음 14,479 → 오류 관찰 183 → **학습 대상 14,296** → 창에 들어감 **14,295**(`nickw444__nessclient-29` 12번째 `write_file`은 8,192토큰에 혼자서도 안 들어감).

## 6번 보고 숫자
- 학습되는 교사 단계(도구별, 창에 들어간 수): run_command 7,858 · read_file 3,050 · write_file 2,011 · edit_file 877 · submit_patch 499 = **14,295**.
- 글 길이(학습 단계 14,296): 글자 중앙값 **102**, 평균 **406.3**(p10 50, p90 1,557); 토큰 중앙값 22, 평균 99.9. **첫 단계**(592개)는 중앙값 2,070자(489토큰), 평균 1,778.5자. 첫 단계를 뺀 13,704개는 중앙값 99자(21토큰), 평균 347.0자.
- 궤적별 학습 단계 수: 최소 **14**, 중앙 24, 최대 36 (0인 궤적 없음).
- 창: 교사 **4,257**, native 1,368×2 = 2,736 → 에폭당 **6,993**, 검증 232. 교사 창 토큰 30,901,842(중앙 7,623, 최대 8,192, 초과 0), 손실 1 토큰 교사 4,119,644 + native 2×352,377 = 4,824,398(`check_dataset.py`가 트레이너 방식으로 센 값과 같음). 교사 창 헤더 토큰 중앙 3,206 최대 5,676.
- TPU 시간 추정: 스텝 = 2 에폭 × ceil(6,993/2) = **6,994**. 근거: v3 실측 중앙 2.801 s/스텝(4,513창 → 4,514스텝, 작업총정리 "LoRA v3 TPU 학습 완료"), v4 실측 2.80 s/스텝(1,368창 → 1,368스텝); 모든 창이 8,192 버킷으로 채워지므로 글 길이와 무관하게 스텝 비용이 같다(v3의 거의 가득 찬 교사 창과 v4의 짧은 native 창이 같은 값). 6,994 × 2.80 s = **5.44 h** + 고정 시간 0.75 h(`docs/lora_v4_prep.md` C12 규칙, 보수) = **6.19 h**. 설계의 0.5 h면 5.94 h, v4 실측(launcher 4,932 s − 1,368×2.80 s = 0.306 h)이면 5.75 h. 설계의 추정 6,992창·5.94 h와 거의 같다(교사 4,256창 가정이 맞았다).

## 오염 0 출력 (AGENTS §1-5, `analysis/lora_v5/d1_report.txt`)
교사 593(저장소 430), native 55(학습 저장소 46, 검증 저장소 6), 평가 50 저장소, V4∪V2∪V3b id 109.
| 겹침 대상 | 건수 |
|---|---|
| 교사 인스턴스 ∩ valset id | 0 |
| native 인스턴스 ∩ valset id | 0 |
| 교사 저장소 중 대회 저장소·포크(fastapi/rich/requests/httpx, owner/name 또는 이름) | 0 |
| native 저장소 중 대회 저장소·포크 | 0 |
| 교사 저장소 ∩ 평가 50 저장소 / native 저장소 ∩ 평가 50 | 0 / 0 |
| 교사 저장소 ∩ native 검증 저장소, 교사 인스턴스 ∩ native 검증 인스턴스 | 0 / 0 |
| native 학습 저장소 ∩ native 검증 저장소 | 0 |
| 출하 train+valid 창 7,225개의 전체 텍스트에 든 valset id 또는 대회 저장소 PR·이슈 번호(글 포함) | 0 |
| **합계** | **0** |
참고(게이트 아님): 대회 저장소 PR·이슈 URL은 출하 텍스트에 한 건도 없다. 저장소 이름에 대회 이름이 든 제3자 라이브러리 4개(colin-b/requests_auth, genericclient/genericclient-requests, mushroommaula/fastapi_login, tedder/requests-aws4auth)가 교사 궤적 1개씩 있다(포크 아님, 이름 규칙에는 안 걸림). 교사 인스턴스 25개는 native 학습 인스턴스와 같은 과제다(두 풀이자; 둘 다 학습 데이터, native 검증 과제는 아님).

## 리뷰어가 볼 곳 (내가 정한 세부와 설계와 어긋난 것)
1. **system 프롬프트 28 대 user 40.** v10 `system.md`에 `## Budget: 28 tool calls, 8 minutes`가 있고 설계는 "첫 user의 Tool calls allowance만 40"이라 했다. 그대로 해서 교사 창 4,257개 모두 system 28, user 40이다. 추론 때는 둘 다 28이다. system 줄도 40으로 바꾸려면 설계 변경이다(내가 정하지 않음).
2. **오류 관찰 규칙을 포장 벗긴 명령에 적용.** 키트 `tool_error`는 명령을 읽는데 포장 상태에서는 프로그램이 `workspace`로 읽혀(`main_program` 출력으로 확인) 실제 프로그램별 판정이 거의 무력해진다. 그래서 포장을 벗긴 뒤 적용했다: 243단계(0단계의 포장 상태 값 256, 겹침 237). 0단계 재계산의 학습 대상 14,288과 이번 14,296의 차이 8개에는 이 규칙 차이와 정리 건수 차이(345 대 346)가 섞여 있고 따로 세지 않았다.
3. **분모 해석.** 학습 비율의 분모를 "글이 남는 단계 중 오류 관찰도 한중일도 아닌 단계"(14,296)로 읽었다(0단계의 "학습 대상 = 오류 관찰을 뺀 단계"와 같은 정의). 오류 관찰 단계 183개(글이 남음)까지 분모에 넣으면 14,295/14,479 = 98.73%로 99% 미달이다. 이 183개는 v3·v4 규칙과 카드의 마스크 불변식("오류 관찰 단계의 손실 토큰 0") 때문에 손실 0이어야 하므로 그 읽기로는 99%가 구조적으로 불가능하다.
4. **포장을 벗긴 명령 23개의 `cd`.** 포장의 작업 폴더가 `/workspace`가 아닌 호출이 23개(4개 인스턴스: python-phonenumbers-182 13개 `/workspace/python`, ocs-269 6개 `/workspace/tests`, com2ann-58 2개, ocs-206 2개; 11,070개 중 0.2%)다. 설계대로 안쪽 명령만 두었다(`cd`는 사라짐).
5. **한중일 3단계는 이력에서도 글을 뺐다**(CJK 글이 문맥에 남지 않게). 지시는 "그 단계를 학습하지 않는다"까지다.
6. **남은 틀 문구.** `Phase <n>` 머리줄만 지웠으므로 글에 번호 소제목(`### 1.1 Problem Restatement`, `## Summary` 등, 교사가 따라 쓴 틀로 보임)이 남아 있다(규칙 밖, 손대지 않음; 학습 글에서 가장 많이 남은 소제목 줄은 `### N.N Problem Analysis` 344, `### N.N Problem Statement` 338, `## Summary` 334, `### N.N Steps to Reproduce` 300줄. `Phase <n>`으로 시작하는 줄은 0).
7. 검증 파일에는 교사 창이 없다(v4 232창만, 설계대로). 교사 쪽 검증 손실은 볼 수 없다.
8. 이 카드는 9번(생각 길이 첫 응답 대 이후, 과제당 호출 수)과 10번(예산 28 대 40 오프라인 생성)을 하지 않았다(GPU 점검 카드 몫).

## TPU push 준비 (카드 t_c991d176, 2026-11-21, 업로드 0·push 0)
데이터셋 메타·파일 sha 표(`analysis/lora_v5/tpu_dataset_files.txt`), v4 대비 커널 diff(`tpu_kernel_diff.txt`: slug·데이터셋 소스·가드 8h, 6줄), 스텝·시간 계산(6,994스텝, 약 5.89h, 가드 8h 여유 1.97h, `tpu_kernel_check.json`), push 절차서(`tpu_push_runbook.md`)를 만들었다. 리뷰 r1에서 0B 아카이브 대응을 고쳤다: 업로드 판정은 서버 파일 목록, zip 0B·404는 재업로드 없이 파일별 받기 → 안 되면 CPU mount-check 커널(`kernels/lora_v5_ds_mountcheck/`, push 안 함, 로컬 통과 1·변조 실패 4 시험 `tpu_mountcheck_check.txt`)로 확인한다. 요약·리뷰어가 볼 곳은 `docs/gemma4_작업총정리.md`의 "LoRA v5 TPU push 준비" 절. 재현: `bash src/lora_v5/tpu_prep_checks.sh`.
