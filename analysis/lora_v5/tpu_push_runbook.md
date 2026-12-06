# LoRA v5 TPU push 절차서 (카드 t_c991d176에서 준비, **이 문서는 실행하지 않았다**)

- 쓰는 곳: 최종점검(t_4a836684, fable-bot)에서 필수 결함이 0이면 reviewer가 만드는 **push 카드**. 이 카드(준비)에서는 업로드·push를 하지 않았다.
- 모든 명령은 저장소 루트 `~/kaggle/gemma4-agent`에서 실행한다. Kaggle CLI는 `K=/opt/anaconda3/bin/kaggle`(2.2.4).
- 근거 파일(모두 `analysis/lora_v5/`): `tpu_dataset_files.txt`(파일 sha·크기), `tpu_dataset_check.json`, `tpu_kernel_diff.txt`, `tpu_kernel_check.json`(스텝·시간·체크포인트·출력 크기), `tpu_static_grep.txt`, `tpu_syntax_check.txt`, `tpu_verify_download_selftest.txt`, `tpu_mountcheck_check.txt`(mount-check 커널 정적 점검 + 로컬 통과/변조 실패 시험). 전부 `bash src/lora_v5/tpu_prep_checks.sh`(약 50초, 네트워크 없음)로 다시 만든다.
- 이 문서의 명령 중 **쓰기 명령**(`datasets create`, `datasets version`, `kernels push`)은 준비 카드에서 실행하지 않았다. 플래그는 `-h`로만 확인했다. **읽기 명령**(`datasets status/files/metadata`, `kernels status/list`)은 v4 자원에 대해 2026-11-21에 실제로 돌려 출력 형식을 확인했다(§8).
- 이 절차서가 따르는 한 가지 원칙: **업로드가 됐는지는 서버 파일 목록(§4 4a)으로 판정한다. 전체 zip이 0B·404인 것은 데이터 문제가 아니라 아카이브 쪽 문제일 수 있고, 재업로드로는 안 고쳐진다(§4, §7-Z).**

## 1. 고정값 (push 직전에 같은지 다시 확인한다)

| 대상 | 크기(B) | sha256 |
|---|---:|---|
| `data/lora_v5_ds/manifest.json` | 28,711 | `31ed027387d0721d2a691025a47867177b693a514ce37a692fbb2b9691caf5ff` |
| `data/lora_v5_ds/think8k_train.jsonl` (6,993줄) | 197,315,773 | `b0f04382c7bde07070513dd53a0e76884f7240a15f628eda3b91f8f72e879670` |
| `data/lora_v5_ds/think8k_valid.jsonl` (232줄) | 5,860,224 | `043f1632d81873f9c5cf400d9c44ceeb31bca8aacaffd7693cd6ad6c87b06a37` |
| `data/lora_v5_ds/dataset-metadata.json` (메타, 데이터 파일 아님) | 467 | `edecaecf1f9a660d92b0fad3f844698c34a5da72ebe3cd357c7638ab74aabd76` |
| `kernels/lora_v5_tpu_train/kernel.py` | 87,560 | `903f8672e111d2c7a5c97db931ce4934ed6c9689d3aaf538c759ec13eff64ebd` |
| `kernels/lora_v5_tpu_train/kernel-metadata.json` | 536 | `cd86a90dff9681c757ed3f7262615c18f9179d168eb89b869ea30ae4f5437fef` |
| `kernels/lora_v5_ds_mountcheck/lora_v5_ds_mountcheck.py` (§7-M 전용, 안 쓰면 push 안 함) | 4,409 | `aac3d561f7f23a92b3236e61834d033fb8e0331754686a91f6fe027cae2cee6e` |
| `kernels/lora_v5_ds_mountcheck/kernel-metadata.json` (§7-M 전용) | 420 | `95949ff9cfe34b2e0977ccb411c3097494f07bd3dfb6a26b842dc3e5bd5e6c96` |

- 데이터셋 `weense/gemma4-lora-v5-data`: 비공개, license CC-BY-4.0, 설명에 출처(키트 CC BY 4.0, Nebius SWE-rebench-openhands-trajectories CC BY 4.0, 교사 Qwen3-Coder-480B-A35B-Instruct 생성 Apache-2.0) 포함.
- 올라가는 파일은 **3개**(manifest.json, think8k_train.jsonl, think8k_valid.jsonl). `dataset-metadata.json`은 CLI가 읽는 메타라서 목록에 안 나온다(v4 데이터셋 목록 3개로 확인).
- 커널 `weense/gemma4-lora-v5-tpu-train`: TpuV5E8, 비공개, `enable_internet` true, 세션 29,400초(8.17h) = 가드 8h(28,800) + 600초(v4 규칙), 모델 `google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2`.
- v4와 다른 곳은 6줄뿐이다(`tpu_kernel_diff.txt`): ① slug = metadata `id`·`title`, ② 데이터셋 소스 = metadata `dataset_sources` + kernel.py `DATA_SLUG`, ③ 시간 가드 = kernel.py `GUARD_S` 3.0→8.0 h + metadata `session_timeout_seconds` 11,400→29,400.
- 기대값(로컬 계산, 실제 TPU 값 아님): 계획 6,994스텝(에폭당 3,497, 스텝당 2창), 어댑터 14개(ckpt_01000, 02000, 03000, 04000, 05000, 06000, 07001, 08001, 09001, 10001, 11001, 12001, 13001, final), 총 약 5.89h, 출력 약 2.18GB.
- mount-check 커널 `weense/gemma4-lora-v5-ds-mountcheck`(§7-M): CPU 스크립트 커널, `enable_gpu`·`enable_tpu`·`enable_internet` 모두 false, 비공개, `dataset_sources`는 v5 데이터셋 하나뿐. TPU 커널과 **같은 glob**(`/kaggle/input/**/gemma4-lora-v5-data/**/manifest.json`)으로 폴더를 찾아 위 표의 3개 파일 크기·sha256을 비교하고 `/kaggle/working/mountcheck.json`을 쓴다. 하나라도 다르면 exit 1.

## 2. push 전 점검 (전부 통과해야 다음으로)

```bash
cd ~/kaggle/gemma4-agent; K=/opt/anaconda3/bin/kaggle
# P1 로컬 전체 점검 (네트워크 없음, 약 1분). 마지막 줄이 ALL LOCAL CHECKS PASS여야 한다.
bash src/lora_v5/tpu_prep_checks.sh | tail -3
# P2 고정값 대조: 위 표와 같아야 한다.
shasum -a 256 data/lora_v5_ds/* kernels/lora_v5_tpu_train/* kernels/lora_v5_ds_mountcheck/*
git status --short kernels/lora_v5_tpu_train kernels/lora_v5_ds_mountcheck src/lora_v5 analysis/lora_v5     # 비어 있어야 한다(커밋된 상태)
# P3 데이터셋 id가 아직 없어야 한다(있으면 create 대신 §7-D 판단). 없는 id는 "403 Client Error: Forbidden"으로 나온다.
$K datasets status weense/gemma4-lora-v5-data
# P4 같은 계정의 TPU 세션이 돌고 있지 않아야 한다(v3 push는 "Maximum batch TPU session count of 1"로 거부된 적이 있다). QUEUED·RUNNING이 하나라도 있으면 기다린다.
for s in gemma4-lora-v3-tpu-smoke gemma4-lora-v3-tpu-train gemma4-lora-v4-tpu-train; do $K kernels status weense/$s; done
$K kernels list --mine --page-size 100 | grep -i tpu      # 이름에 tpu가 든 다른 커널도 상태 확인(이 계정에는 다른 프로젝트 커널이 있다: 건드리지 않는다)
# P5 TPU 주간 쿼터: CLI로 못 읽는다. Kaggle 웹 계정 화면에서 남은 TPU 시간이 8.2h 이상인지 사람이 확인한다.
#    근거: 예상은 5.89h지만 세션 상한이 29,400초(8.17h)다. 실행 중 쿼터가 바닥나면 ckpt_final 전에 세션이 끊긴다. 8.2h 미만이면 push하지 않고 block.
# P6 커널 id가 아직 없어야 한다("Cannot access kernel ... Permission 'kernels.get' was denied"로 나온다). mount-check 커널 id도 같다.
$K kernels status weense/gemma4-lora-v5-tpu-train
$K kernels status weense/gemma4-lora-v5-ds-mountcheck
```

2026-11-21 기준 읽기 전용으로 확인한 값: v5 데이터셋·커널은 아직 없음(P3 403, P6 접근 거부), v3-tpu-smoke `CANCEL_ACKNOWLEDGED`, v3-tpu-train `COMPLETE`, v4-tpu-train `COMPLETE`. push 시점에 다시 본다.

## 3. 데이터셋 생성 (비공개, 1회)

```bash
$K datasets create -p data/lora_v5_ds          # -u/--public 금지. -t(표 변환 유지)도 쓰지 않는다. jsonl은 변환 대상이 아니다.
$K datasets status weense/gemma4-lora-v5-data  # "ready"가 될 때까지 30초 간격, 최대 10분. 그 전에는 §4로 가지 않는다.
```

- 기록할 것: 실행 시각(UTC), CLI 출력 전문, 버전 번호.
- `ready`가 안 되거나 오류면 §7-D.

## 4. 올라간 데이터 확인 (0B 아카이브 사고 대응, 필수)

**알려진 사고**(reviewer 스킬 `kaggle-competition-lifecycle/references/dataset-upload-0b-archive.md`, rsna-knee 10/07): `datasets create/version` 뒤 **파일 목록과 파일별 크기는 정상인데 전체 zip 다운로드가 0B 또는 404**로 나왔다. 약 2시간 동안, 재버전·새 slug·4회 업로드에서도 계속됐고 데이터는 멀쩡했다(mount-check 커널로 7/7 마운트, md5 5/5). **재업로드로는 고쳐지지 않는다.** 이 사고의 경위는 저장소 문서에 없어서 reviewer 스킬 기록을 옮겨 적었다.

**그래서 판정 순서는 이렇다.**
1. **업로드 판정 = 4a 서버 목록.** §1 표와 같으면 업로드는 성공이다. 틀릴 때만 §7-D(재업로드).
2. 4b·4c의 전체 zip은 **보조 확인**이다. zip이 0B·404이거나 `unzip -t`가 실패하면 업로드 실패가 아니라 **아카이브 쪽 문제**다: 재업로드하지 말고 §7-Z로 간다.
3. §7-Z(파일별 받기)나 §7-M(CPU mount-check 커널)으로 데이터가 정상임이 확인되면 커널 push로 진행한다.

```bash
DL=~/.hermes/profiles/coder-bot/cache/scratch/v5_dl; mkdir -p $DL     # 저장소 밖(git·데이터 커밋 금지)
# 4a 서버 쪽 파일 목록과 크기 = 업로드 판정: 3개 파일, size가 §1 표와 같고 0이 없어야 한다.
$K datasets files weense/gemma4-lora-v5-data -v
#   기대: manifest.json,28711 / think8k_train.jsonl,197315773 / think8k_valid.jsonl,5860224
#   불일치(파일 수·0B·크기·빈 목록) → §7-D.   목록 조회 자체가 오류이면 5분 간격으로 3회까지 다시 본 뒤에도 안 되면 block.
# 4b 전체 zip 받기. --unzip을 쓰지 않는다: zip 자체의 크기를 봐야 0B를 잡는다.
$K datasets download weense/gemma4-lora-v5-data -p $DL -o
ls -l $DL                                                    # gemma4-lora-v5-data.zip이 0B가 아니어야 한다. 0B·404·오류이면 → §7-Z (재업로드 금지)
# 4c zip 크기 + unzip -t + 풀린 파일의 크기·sha256을 한 번에(스크립트, 실패 시 exit 1)
mkdir -p $DL/unz && unzip -q -o $DL/gemma4-lora-v5-data.zip -d $DL/unz      # unzip이 실패하면 → §7-Z
bash src/lora_v5/verify_download.sh $DL/unz $DL/gemma4-lora-v5-data.zip     # VERIFY PASS여야 한다. FAIL이면 → §7-Z
# 4d 받은 폴더로 학습기와 같은 코드(토큰·마스크 해시, 검증 행 규칙)를 다시 돌린다(약 35초). ok true여야 한다.
.venv_h0211/bin/python src/lora_v5/check_dataset.py $DL/unz | tail -4
# 4e 비공개 확인: "isPrivate": true
$K datasets metadata weense/gemma4-lora-v5-data -p $DL && grep -o '"isPrivate": [a-z]*' $DL/dataset-metadata.json
```

- 4a~4e가 모두 통과하면 §5로 간다. 4a~4e 출력은 카드 코멘트에 붙인다.
- `verify_download.sh`는 0B 파일·빠진 파일·1바이트 변조·0B zip을 모두 실패로 잡는다(`tpu_verify_download_selftest.txt`: 통과 3 / 실패 4, 로컬 사본으로 실험). ZIP 인자는 선택이라 §7-Z에서는 폴더만 준다.
- **이동 규칙 요약**: 4a 불일치 → §7-D. 4a 일치 + zip 0B·404·unzip 실패·zip 내용 어긋남 → §7-Z. 4e가 `false`(공개 상태)이면 → 즉시 block(공개로 바뀐 것이므로 사람이 본다).

## 5. 커널 push (1회)

§4 통과(또는 §7-Z 통과, 또는 §7-M `ok: true`) 뒤에만 한다.

```bash
shasum -a 256 kernels/lora_v5_tpu_train/kernel.py kernels/lora_v5_tpu_train/kernel-metadata.json     # §1 표와 같아야 한다
$K kernels push -p kernels/lora_v5_tpu_train      # -t, --accelerator 없이(v4와 같은 방식). TpuV5E8은 metadata의 machine_shape가 정한다.
```

- 성공: `Kernel version 1 successfully pushed`. 기록: 시각(UTC), 버전, 거부된 시도 횟수(§7-P), 재push 횟수.
- 대기 규칙(11/28 03:00Z까지 시작 안 되면 취소 등)은 push 카드 본문을 따른다. v4는 QUEUED에서 실행까지 약 62h 걸렸다.

## 6. 상태 확인과 판독

```bash
$K kernels status weense/gemma4-lora-v5-tpu-train     # QUEUED → RUNNING → COMPLETE | ERROR | CANCEL_*. 대기 중에는 1시간 간격이면 충분하다.
```

- **COMPLETE는 학습 성공이 아니다.** 런처는 TPU 8개가 아니거나 설치가 실패하면 `exit(0)`으로 끝나서 상태가 COMPLETE로 보인다. 끝난 뒤 반드시 받아서 본다.

```bash
OUT=~/kaggle/gemma4-agent/outputs/lora_v5; mkdir -p $OUT      # outputs/lora_v5/는 .gitignore에 넣었다(준비 카드). scratch는 24h 뒤 지워지므로 쓰지 않는다.
$K kernels output weense/gemma4-lora-v5-tpu-train -p $OUT --file-pattern 'train_out'      # 로그·metrics만 먼저(v4는 --file-pattern ckpt_final로 어댑터만 받았다)
grep -E '"result"|"inner_rc"' $OUT/train_out/launcher.json         # "result": "trainer finished", "inner_rc": 0
```

- 정상일 때 `train_out/metrics.json`에서 볼 것(전부 §1 기대값과 대조): `done` true, `errors` 빈 목록, `stopped_by_guard` false, `plan.steps` 6994(`steps_per_epoch` [3497, 3497]), `data.train_windows` 6993, `data.hash_mismatches` 빈 목록, `data.valid_rows_match_random0_rule` true, `checkpoints` 어댑터 14개 + `ckpt_00000_base`, `summary.final_verify_pass` true, `summary.steps_done` 6994, `summary.epochs_done` 2.0.
- 참고 기대값(어긋나면 원인 조사, 자동 실패 아님): 검증 64창은 v4와 같은 행·같은 파일이라 `ckpt_00000_base` 검증 손실이 v4의 0.19183과 거의 같아야 한다. 스텝 시간 중앙값은 2.80초 안팎(v4 2.803). 한계 3.82초/스텝(v4의 1.36배)을 넘으면 `horizon`이 줄어 코사인이 일찍 끝난다.
- T1 판정(키 180개, 검증 손실 ≤ 0.2398)과 체크포인트 선택은 push 카드 본문과 v4 카드 t_dc9b832b 규칙을 따른다. 이 문서의 범위가 아니다.

## 7. 거부·실패 처리 (TPU 커널 재push는 최대 2회)

세는 법: 커널 **버전이 만들어진 push**만 센다. 첫 성공 push는 "push 1회", 그 뒤 버전을 또 만들면 "재push 1회, 2회". 세 번째 재push는 하지 않는다. mount-check 커널 push(§7-M)는 이 횟수에 넣지 않는다(GPU·TPU 쿼터를 안 쓴다).

| 상황 | 보이는 것 | 처리 | 횟수 |
|---|---|---|---|
| **P 거부**: 세션·쿼터 한도 | `Maximum batch TPU session count of 1 reached`, 쿼터 메시지, 버전 안 생김 | `kernels status`로 버전이 안 생겼는지 확인(없으면 거부). 메시지와 시각을 코멘트에 남기고 **+1h 뒤** 같은 명령으로 다시 | 세지 않음 |
| **P 오류**: 400 등 | `400 Bad Request(SaveKernel)` 등, 버전 안 생김 | 맹목적으로 되풀이하지 않는다. 메시지로 원인(메타데이터 키, 데이터셋 접근, 모델 소스)을 찾아 코멘트로 남기고, 고칠 수 있으면 고친 뒤 1회 시도. 원인을 모르면 block | 버전이 안 생기면 세지 않음, 생기면 재push로 센다 |
| **E 커널 ERROR/CANCEL** | status ERROR 또는 CANCEL_* | §6 방법으로 로그를 받아 `train_out/inner.log` 끝·`metrics.json errors`로 원인을 찾는다. 원인·수정을 코멘트로 남기고 고친 뒤 재push. 고치는 범위는 kernel.py·metadata의 환경·경로 오류까지. **학습 설정(q·o·down, 층 30~59, r32, α32, lr 2e-4, 2 epoch, sweep off)은 바꾸지 않는다.** 바꿔야 한다고 판단되면 block | 재push 1, 2회 |
| **T COMPLETE인데 학습 안 됨** | `launcher.json`의 `result`가 `trainer finished`가 아님(`no 8-chip TPU attached: exit`, `install failed: ...`) | 학습 실패로 본다. 원인(TPU 배정, 설치)을 코멘트로 남기고 E와 같은 규칙으로 재push | 재push로 센다 |
| **Q 가드 종료** | `stopped_by_guard` true 또는 `summary.steps_done` < 6994 | 시간 부족(스텝 시간 > 3.82초). 재push하지 않고 결과와 `horizon_updates`를 그대로 보고(가드를 더 늘리는 것은 설계 변경이라 reviewer 결정) | 0 |
| **D 데이터셋 문제 (진짜 불일치)** | ① §4 4a 서버 목록이 §1 표와 다름(파일 수·0B 파일·크기·빈 목록), ② `datasets status`가 ready가 안 됨, ③ §7-M `mountcheck.json`이 `ok: false` | 커널은 push하지 않는다. 같은 id로 새 버전을 올린다: `$K datasets version -p data/lora_v5_ds -m "reupload: <원인>"`(-d 쓰지 않는다) → §4를 처음부터 다시. 로컬 파일 sha가 §1 표와 다르면 올리지 말고 block. **전체 zip이 0B·404인 것만으로는 D가 아니다(→ Z)** | 데이터셋 재업로드 최대 2회(reviewer 승인, 4a 불일치·ready 실패·M ok:false에만 적용) |
| **Z 아카이브 쪽 문제** | 4a는 §1 표와 같은데 전체 zip이 0B·404·다운로드 오류, `unzip -t` 실패, 또는 zip 안 파일이 어긋남 | **재업로드 금지.** §7-Z(파일별 받기) → 안 되면 §7-M(CPU mount-check) | 업로드 횟수에 안 넣음. zip 0B는 코멘트에 기록만 하고 실패로 세지 않음 |
| **M mount-check 커널** | §7-Z에서 데이터를 못 받거나 불일치 | §7-M | push 1회 + 재push 최대 1회, TPU 재push 횟수에 안 넣음 |
| **R 2회 소진** | 재push 2회 뒤에도 E·T | 3번째를 하지 않는다. 라운드별 원인·수정·로그 경로를 표로 `kanban_block` | — |

공통: 거부·재시도·오류는 시각(UTC)·원문 메시지·버전 번호와 함께 카드 코멘트에 남긴다. v3·v4 커널·데이터셋은 수정하지 않는다. 공개로 바꾸지 않는다. 대회 제출·git push 없음.

### 7-Z 아카이브 쪽 문제: 파일별로 받아 확인 (재업로드 금지)

전제: 4a 서버 목록이 §1 표와 같다. 전체 zip이 0B·404인 상태에서도 파일별 다운로드는 될 수 있다는 것이 알려진 양상이다(`kaggle datasets download -f`, `-h`로 플래그 확인).

```bash
mkdir -p $DL/files
for n in manifest.json think8k_valid.jsonl think8k_train.jsonl; do
  $K datasets download weense/gemma4-lora-v5-data -f $n -p $DL/files -o
  # 저장 이름은 서버 응답 URL의 마지막 조각이다(kaggle_api_extended.py dataset_download_file). 큰 파일이 <name>.zip으로 오면 풀고 zip은 지운다.
  if [ -f $DL/files/$n.zip ]; then unzip -q -o $DL/files/$n.zip -d $DL/files && rm $DL/files/$n.zip; fi
done
ls -l $DL/files
bash src/lora_v5/verify_download.sh $DL/files                                  # ZIP 인자 없음. VERIFY PASS여야 한다
.venv_h0211/bin/python src/lora_v5/check_dataset.py $DL/files | tail -4       # ok true여야 한다
$K datasets metadata weense/gemma4-lora-v5-data -p $DL && grep -o '"isPrivate": [a-z]*' $DL/dataset-metadata.json     # true
```

- **Z-통과**: `VERIFY PASS`와 `check_dataset` `ok: true`(그리고 isPrivate true). 데이터는 정상이다. 전체 zip의 0B·404는 "아카이브 이상"으로 시각·원문 메시지와 함께 코멘트에만 남기고 **§5 커널 push로 진행**한다. 재업로드하지 않는다.
- **Z-실패, 받기가 안 됨**(파일 0B·빠짐·404·다운로드 오류): 시간이 지나면 바뀔 수 있는 쪽이다. **30분 간격으로 위 명령을 최대 4번 더**(= 2시간) 한다. 그 사이 TPU push는 하지 않는다. 그래도 안 되면 §7-M.
- **Z-실패, 내용이 다름**(0B가 아닌 파일의 크기·sha가 다르다고 `verify_download.sh`가 말함): 기다려도 안 바뀐다. 기다리지 말고 바로 §7-M으로 마운트된 데이터를 직접 본다.

### 7-M CPU mount-check 커널 (마운트된 데이터를 직접 확인)

파일별로도 못 받거나(Z 4회 소진) 받은 내용이 다를 때, **커널이 실제로 마운트하는 파일**을 본다. 이 커널은 CPU, 인터넷 끔, GPU·TPU 쿼터 0이고 보통 몇 분이면 끝난다(미확인: Kaggle CPU 대기 시간).

```bash
shasum -a 256 kernels/lora_v5_ds_mountcheck/*          # §1 표와 같아야 한다
$K kernels push -p kernels/lora_v5_ds_mountcheck       # push 1회
$K kernels status weense/gemma4-lora-v5-ds-mountcheck  # QUEUED → RUNNING → COMPLETE(ok) | ERROR(불일치 또는 커널 오류). 5분 간격
mkdir -p $DL/mc && $K kernels output weense/gemma4-lora-v5-ds-mountcheck -p $DL/mc -o
grep -E '"ok"|"match"|"glob_hits"|"errors"' $DL/mc/mountcheck.json
```

- **`"ok": true`**(3개 파일 모두 `"match": true`, `glob_hits` 1건, status COMPLETE): 마운트된 데이터가 §1 표와 바이트 단위로 같다. 아카이브 쪽 문제로 기록하고 **§5 TPU push로 진행**한다. 재업로드하지 않는다.
- **`"ok": false`**(어느 파일이 `"match": false`이거나 `glob_hits` 0): 마운트되는 데이터가 다르다. 진짜 불일치이므로 **§7-D 재업로드**(최대 2회) 후 §4부터 다시.
- **`mountcheck.json`이 안 받아짐**(status ERROR이고 `kernels output`에 파일이 없음, 로그가 `[]`로 빔): 커널 실행 자체가 실패한 것이다. **재push 1회**: 같은 명령으로 한 번 더. 로그가 비어 있는 ERROR이면 reviewer 스킬 기록(첫 실행 slug에서 1분 안에 `[]` 로그 ERROR → 같은 바이트를 새 slug로 push)에 따라 scratch에 복사한 폴더에서 `id`·`title`만 새 slug(예: `gemma4-lora-v5-ds-mountcheck-b`, 스킬의 `-b`를 접미사로 읽은 것)로 바꿔 push한다(이 복사본은 저장소에 넣지 않는다). 이 규칙은 스킬 기록을 옮긴 것이고 이 카드에서는 실행하지 않았다. 재push도 실패하면 block.
- push가 400·403(데이터셋 접근 거부)으로 거부되면 데이터셋이 아직 안 보이는 것일 수 있다: `datasets status`가 `ready`인지 보고 §7-P 오류 규칙으로 처리한다.
- 이 커널의 push는 **1회 + 재push 최대 1회**이고, GPU·TPU 쿼터를 쓰지 않으므로 TPU 재push 횟수 2회에 넣지 않는다.

## 8. 이 문서 명령의 검증 상태

| 명령 | 상태 |
|---|---|
| `datasets create/version`, `kernels push`(TPU 커널·mount-check 커널 둘 다) | **실행 안 함**. `-h`로 플래그만 확인(`-p`, `-m`, `-u` 공개 플래그 존재, 기본은 비공개) |
| `datasets status` | v4 데이터셋 `ready` 확인. 없는 id는 `403 Client Error: Forbidden`(관찰) |
| `datasets files -v` | v4 목록 확인: `name,size,creationDate` CSV, 3개 파일, 크기가 로컬 v4 파일과 같음(28,430 / 34,729,364 / 5,860,224) |
| `datasets metadata -p` | v4로 `isPrivate: true`가 나오는 것 확인 |
| `datasets download`(전체·`-f` 파일별), `kernels output` | **v5에는 실행 안 함**(v3·v4 카드 기록과 `-h`로 형식 확인). `-f FILE_NAME` 플래그는 `-h`로 확인, 저장 이름이 응답 URL 마지막 조각이라는 것은 CLI 소스(`dataset_download_file`)를 읽어 확인. 큰 파일이 `.zip`으로 온다는 것은 reviewer 지시를 따른 가정이라 §7-Z 루프가 두 경우를 다 처리하게 썼다. `--file-pattern 'train_out'`은 v4의 `ckpt_final` 사용 기록과 같은 방식이라는 추정 |
| `kernels status` | v3 smoke·train, v4 train 확인. 없는 커널은 `Cannot access kernel ... Permission 'kernels.get' was denied` |
| `verify_download.sh` | 로컬 사본으로 통과 3·실패 4 확인(§4) — 이번 수정 뒤에도 같음(`tpu_verify_download_selftest.txt`) |
| mount-check 커널 | **로컬에서만** 시험: 가짜 `/kaggle/input/datasets/weense/gemma4-lora-v5-data/` 모양 폴더에서 정상 복사본 통과 1(exit 0, ok true, 3/3 일치), 실패 4(1바이트 변조·0B 학습 파일·빠진 valid·다른 slug에 마운트: 모두 exit 1, ok false)(`tpu_mountcheck_check.txt`). 정적 점검: 메타 CPU·인터넷 끔·비공개·데이터셋 소스 1개, 기대값 = 로컬 파일, glob = TPU 커널 glob. **Kaggle에서 실제 실행은 미확인**(기본 이미지에서 stdlib만 쓰고, 도커 이미지는 지정하지 않음) |
| 로컬 점검 전체 | `tpu_prep_checks.sh` ALL LOCAL CHECKS PASS |

미확인: 실제 TPU 실행(Tunix/Qwix 경로는 로컬에서 못 돌린다), 주간 TPU 쿼터 잔량, Kaggle 서버 쪽 데이터셋 처리 시간, 대기 시간, 0B 아카이브가 v5 업로드에서 실제로 재현될지, mount-check 커널의 Kaggle 실행.
