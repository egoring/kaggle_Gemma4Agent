# LoRA v8 절차서 (카드 t_3ade79a2) — 업로드·push·제출은 이 카드에서 하지 않았다

v8 = v7 학습과 같고 **학습 궤적만 `calls_total ≤ 28` 로 거른 것** 하나가 다르다. 모든 명령은 저장소 루트(`~/kaggle/gemma4-agent`)에서, Kaggle CLI는 `/opt/anaconda3/bin/kaggle`.
**쓰이지 않을 수 있다.** 사전 확인 카드 t_582015dc 결과 G2(p 0.792)·G3(편집 단계 39/672 < 300)가 미달이라 사전 등록상 진행 조건이 불충족이다. 중단 여부는 사용자가 정한다(reviewer 알림). 단계 0 이 PASS 가 아니면 아래를 실행하지 않는다.

## 마감선 (대회 마감 2026-12-02 23:59 UTC = 12/03 08:59 KST 에서 거꾸로)
| 선 | 시각(KST) | 넘기면 |
|---|---|---|
| TPU 학습 COMPLETE | 12/01 12:00 | v8 중단 |
| GPU push (커널 2개) | 12/01 15:00 | v8 중단 |
| LB 제출 | 12/01 23:00 | v8 중단 |
각 단계 앞에서 `date` 로 시각을 확인하고 선을 넘었으면 멈춘다. 대기열(TPU QUEUED)이 길어 12/01 12:00 까지 COMPLETE 가 안 될 것 같으면 그 시점에 취소하고 사용자에게 알린다(72시간 기한은 push 시각 + 72h).

## 이미 준비된 것 (이 카드, push 0)
| 무엇 | 위치 | 확인 |
|---|---|---|
| 데이터 빌드 | `src/lora_v8/kit_build.py` (v7 + `--max-calls 28` 필터) | 2회 빌드 9/9 sha 동일 `analysis/lora_v8/twice_build_sha.txt` |
| 데이터셋 폴더(비공개) | `data/lora_v8_ds/` → `weense/gemma4-lora-v8-data` | 고정값 `analysis/lora_v8/tpu_sha_table.txt` |
| TPU 커널 | `kernels/lora_v8_tpu_train/` (v7 대비 diff 는 이름·dataset 줄뿐) | `analysis/lora_v8/tpu_kernel_diff.txt`, `tpu_kernel_check.json` |
| 제출 번들(텍스트 부분) | `submissions/v79_lora_v8/` (+ `.CHANGES.md`) | v10_temp10 대비 diff 1줄 |
| 제출 노트북 생성기 | `src/make_submit_v79_kernel.py` (어댑터 sha 인자) | `tests/lora_v8/test_submit_v79.py` |
| GPU 108 커널 생성기 | `src/make_v4sub_v78_kernel.py --set v8full --v8-sha <sha>` | `tests/v4sub_v78/test_v4full_v8.py` |
| 집계 | `analysis/v4sub_v78_summary.py --base-from-grade` | 같은 시험 파일 |

## 0. 확인 PASS + 사용자 승인
- 입력: t_582015dc 의 G1·G2·G3 판정(reviewer)과 사용자의 "v8 진행" 승인. 하나라도 없으면 여기서 멈춘다.
- GPU 쿼터: 토요일 30h 를 v69 대 v10 비교(약 19h)와 나눠 쓴다. v8 두 커널의 상한 추정은 단계 7 에 있다. **어디에 쓸지는 사용자가 정한다.**

## 1. 데이터셋 업로드 (비공개, `-u`·`--public` 없음) — 선: TPU 12/01 12:00 COMPLETE 에서 거꾸로, 학습 약 1.3h + 대기열
```bash
date; bash src/lora_v8/build_twice_check.sh | tail -1                     # 확인: "== ALL SAME (9/9)"   (이미 만든 폴더가 그대로인지: shasum 이 tpu_sha_table.txt 와 같아야 함)
shasum -a 256 data/lora_v8_ds/think8k_train.jsonl data/lora_v8_ds/manifest.json   # 확인: 7529edcb72f31acb3e9517adab6f6be5046b2364ca93dbba34e1abac35f4a5b6 / 24f0fd1f4ee4a943464a4d4fa30cb0cd0ef46e49e90c621eb8091ddca5d2a6ed (표와 한 글자라도 다르면 중단)
/opt/anaconda3/bin/kaggle datasets create -p data/lora_v8_ds              # 확인: "Your private Dataset is being created"
/opt/anaconda3/bin/kaggle datasets status weense/gemma4-lora-v8-data     # 확인: ready (403 이면 30초 뒤 다시; v7 은 30초 걸림)
/opt/anaconda3/bin/kaggle datasets files -v weense/gemma4-lora-v8-data    # 확인: manifest.json 30343 / think8k_train.jsonl 34348365 / think8k_valid.jsonl 5860224 (0 B 없음)
D=$TMPDIR/v8_dl; mkdir -p $D && /opt/anaconda3/bin/kaggle datasets download weense/gemma4-lora-v8-data -p $D --unzip
bash src/lora_v8/verify_download.sh $D                                    # 확인: "VERIFY PASS: all 3 files present, non-empty, size and sha256 as expected"
.venv_h0211/bin/python src/lora_v8/check_dataset.py $D                    # 확인: exit 0, "ok": true, n_train 1338, n_valid 232, train_tokens 8916890
/opt/anaconda3/bin/kaggle datasets metadata weense/gemma4-lora-v8-data -p $D/meta   # 확인: isPrivate true
```
기록은 `analysis/lora_v8_train/tpu_push_log.md` 에 시각·출력과 함께 남긴다(v7 의 같은 파일 형식).

## 2. TPU push (1회)
```bash
.venv_h0211/bin/python src/lora_v8/check_tpu_kernel.py > /dev/null; echo $?        # 확인: 0 (diff 는 DATA_SLUG 한 줄 + metadata id/title/dataset_sources)
/opt/anaconda3/bin/kaggle kernels push -p kernels/lora_v8_tpu_train               # 확인: "Kernel version 1 successfully pushed."
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-lora-v8-tpu-train          # 확인: QUEUED → RUNNING → COMPLETE
```
- 예상 시간: 계획 1338 스텝. `check_tpu_kernel.py` 모델 4583 s = 1.27 h, v7 실측(9899 s, 3162 스텝) 단순 비례 1.16 h. 상한 `session_timeout_seconds` 29400 s(8.2 h).
- 실패(기술 오류)면 사용자에게 알리고 재push 여부를 묻는다. 선(12/01 12:00 COMPLETE)을 넘기면 중단.

## 3. 학습 완료 확인 + 어댑터 sha 고정
```bash
O=$TMPDIR/v8_out; mkdir -p $O && /opt/anaconda3/bin/kaggle kernels output weense/gemma4-lora-v8-tpu-train -p $O
ls $O/ckpt_final                                                                  # 확인: adapter_config.json adapter_model.safetensors
shasum -a 256 $O/ckpt_final/adapter_model.safetensors $O/ckpt_final/adapter_config.json    # ← 이 두 값이 이후 모든 명령의 --adapter-sha / --config-sha (reviewer 가 따로 받아 다시 계산해 고정)
python3 analysis/lora_v7_train/check_adapter_keys.py $O/ckpt_final                # 확인: 180 키·형상 일치 (v7 검사기를 읽기만)
python3 analysis/lora_v7_train/analyze_v7.py $O/train_out | grep -E "ckpt_final|final="          # (v7 분석기를 읽기만; train_out/ 에 launcher.json·metrics.json) 확인: ckpt_final 의 native 검증 손실 ≤ 0.2398 (체크포인트 규칙 final 우선, manifest 에 기록)
```
- final 의 검증 손실이 0.2398 을 넘으면 규칙(manifest `checkpoint_rule`)에 따라 한계 이내의 마지막 체크포인트를 쓴다 — 그 경우 노트북의 `SUBDIR`(= `ckpt_final`)이 달라지므로 `src/make_submit_v79_kernel.py` 를 고치는 대신 **멈추고 reviewer 에게 묻는다**.
- 어댑터 sha 를 고정하는 순간부터 번들·노트북·GPU 커널이 모두 이 값을 쓴다. 값은 이 절차서나 카드에 적고 이후 바꾸지 않는다.

## 4. 번들·노트북 생성 + 제출 노트북 push
```bash
A=<adapter_model.safetensors sha256>; C=<adapter_config.json sha256>
python3 -B src/make_v79_bundle.py --adapter-dir $O/ckpt_final --adapter-sha $A --config-sha $C     # 확인: adapters/main_lora 두 파일이 인자 sha 와 같음(다르면 종료 코드 1, 아무것도 복사 안 함)
python3 -B src/build_zip.py submissions/v79_lora_v8 submissions/v79_lora_v8.zip                    # 출력의 sha256 = ZIP_SHA (CHANGES.md 에 적는다; 두 번 만들어 같은지 확인)
python3 -B src/make_submit_v79_kernel.py --adapter-sha $A --config-sha $C                          # 확인: "wrote kernels/submit_v79_lora_v8 ... expected zip sha256 <ZIP_SHA>" (같은 값)
bash tests/lora_v8/run_tests.sh -q                                                                 # 확인: 전부 통과 (노트북 DRYRUN 포함)
/opt/anaconda3/bin/kaggle kernels push -p kernels/submit_v79_lora_v8                               # 확인: "Kernel version 1 successfully pushed."
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-agent-submit-v79-lora-v8                    # 확인: COMPLETE
/opt/anaconda3/bin/kaggle kernels output weense/gemma4-agent-submit-v79-lora-v8 -p $TMPDIR/v79_out ; shasum -a 256 $TMPDIR/v79_out/submission.zip   # 확인: == ZIP_SHA
```
이 노트북 push 는 대회 제출이 아니다(출력 zip 만 만든다; 제출은 단계 9). 선: GPU push 12/01 15:00 이전.

## 5. GPU 커널 생성 (sha 넣기)
```bash
python3 src/make_v4sub_v78_kernel.py --set v8full --v8-sha $ZIP_SHA     # 확인: "wrote kernels/v4full_v8_k1 …", "…_k2" (54과제씩, arm_order ['v78'], limits_sum_min 670, total_limit_min 690)
python3 src/make_v4sub_v78_kernel.py --set v8full --v8-sha $ZIP_SHA --out-root $TMPDIR/again; for k in v4full_v8_k1 v4full_v8_k2; do cmp kernels/$k/$k.py $TMPDIR/again/$k/$k.py && cmp kernels/$k/kernel-metadata.json $TMPDIR/again/$k/kernel-metadata.json; done   # 확인: 출력 없음(바이트 동일)
python3 src/make_v4sub_v78_kernel.py --set v8full                       # 확인: 종료 코드 2 + "--v8-sha …" 오류 (자리표시자로는 아무것도 쓰지 않음)
bash tests/v4sub_v78/run_dryrun.sh 2>&1 | tail -1                       # (선택) 기본 커널의 DRYRUN; v8 커널은 tests/v4sub_v78/test_v4full_v8.py 가 DRYRUN(팔마다 54행·변조 ABORT)을 돈다
```
- base 팔은 돌리지 않는다. 비교 기준은 이미 채점한 `results/v4full_v78/v4_grade_base.jsonl`(커밋 56502b2, 44/108). 서로 다른 실행끼리 짝을 짓는 근거: v10 대 v10 따로 돌려도 갈린 비율 4.9%(206쌍 중 10쌍).

## 6. GPU push (커널 2개, 사용자가 쿼터 배분을 정한 뒤) — 선: 12/01 15:00 KST
```bash
date; /opt/anaconda3/bin/kaggle kernels push -p kernels/v4full_v8_k1      # 확인: "Kernel version 1 successfully pushed."
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4full_v8_k2
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4full-v8-k1; /opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4full-v8-k2     # 확인: RUNNING → COMPLETE
```
- 한도(사전 등록, 108과제 커널과 같음): 하네스 315분, TOTAL 690분, 과제 13분. 커널은 시작 전에 zip sha·번들 sha 를 확인하고 틀리면 ABORT(서버 시작 전).
- 쿼터 상한 추정 [추정]: 커널당 setup 6 + 서버 15 + 하네스 315 + 마감 4 = 340분 = 5.7 h 이하(팔 하나), 2개 합 11.3 h 상한 × L4×4 2배 차감 = 약 22.7 h. 실제 경과는 v10 팔 기록(과제당 에이전트 시간)에서 추정하되 v8 은 짧은 기록만 학습했어도 서빙 1.12배 이상 느릴 수 있다. v69 대 v10 비교(약 19h)와 합치면 토요일 30h 를 넘을 수 있다 → 사용자 결정.

## 7. 채점·판정
```bash
for k in k1 k2; do /opt/anaconda3/bin/kaggle kernels output weense/gemma4-v4full-v8-$k -p $TMPDIR/v8_gpu/$k; done
.venv/bin/python analysis/v4sub_v78_summary.py --k1 $TMPDIR/v8_gpu/k1 --k2 $TMPDIR/v8_gpu/k2 --n-tasks 108 --base-from-grade --v8-sha $ZIP_SHA \
   --grade-base results/v4full_v78/v4_grade_base.jsonl --grade-v78 results/v4full_v8/v4_grade_v8.jsonl --run-grade --json results/v4full_v8/summary.json | tee results/v4full_v8/summary_stdout.txt
```
- 확인: 첫 줄에 "V4 n=<짝>", 조작 확인 "커널 1: OK / 커널 2: OK", 판정 한 줄. 채점은 로컬 Docker(linux/amd64), `--run-grade` 는 v8 팔만 채점하고 base 파일은 건드리지 않는다.
- 규칙(사전 등록, 그대로): **PASS** Δ ≥ +3 이고 단측 정확 부호검정 p < 0.10 / **HARM** L − W ≥ 3 이고 p < 0.10 / **미검증** 짝 < 81 또는 조작 확인 실패 / 그 외 차이 없음(= 검출 한계 밖). Kaggle 커널의 `resolved` 는 판정에 쓰지 않는다(AGENTS §1-3).
- 런타임 게이트(AGENTS §1-6): 같은 GPU 실행에서 과제당 평균 에이전트 시간 ≤ 1.10 × v10 이어야 제출 후보다. v8 실행에는 같은 실행의 v10 팔이 없으므로 이 게이트는 **측정할 수 없다**(비교 기준은 이전 실행의 v10 시간뿐, 같은 GPU 실행 조건이 아님) → 판정 보고에 "미측정"으로 적고 사용자가 정한다.

## 8. LB 제출 — 사용자가 "제출해줘" 라고 할 때만, 선: 12/01 23:00 KST
- 이 단계는 자동으로 하지 않는다. 제출 전에 제출 목록을 다시 조회해 중복을 확인한다(AGENTS §5). 어떤 번들을 낼지는 사용자가 정한다.
- 대회에 연결된 노트북 출력 `/kaggle/working/submission.zip` = 단계 4 의 노트북 출력(sha = ZIP_SHA)을 제출한다.

## 되돌리기
- 단계 1~2 에서 문제: `kaggle datasets delete`·`kernels delete` 는 사용자 승인 없이 하지 않는다. 선을 넘기거나 PASS 가 아니면 v8 을 중단하고 사용자에게 알린다.
- `submissions/v79_lora_v8` 을 GPU 에서 한 번이라도 돌렸으면(채점·제출 포함) 수정하지 않는다(AGENTS §3.5); 고치려면 새 번호.
