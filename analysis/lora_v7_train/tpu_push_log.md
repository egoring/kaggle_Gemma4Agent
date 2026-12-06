# LoRA v7 TPU push 기록 (카드 t_d3916b4f)

| 시각(UTC) | 일 | 결과 |
|---|---|---|
| 2026-11-24 15:12Z경 | `kaggle datasets create -p data/lora_v7_ds` (비공개, `-u` 없음) | train 86MB·manifest·valid Upload successful, 15:13:20Z "Your private Dataset is being created" |
| 15:13:21Z | `datasets status weense/gemma4-lora-v7-data` | 403 (반영 전) |
| 15:13:52Z | 같은 명령 | `ready` |
| 15:13Z | 4a `datasets files -v` | manifest.json 29869 / think8k_train.jsonl 90200798 / think8k_valid.jsonl 5860224 (표와 같음, 0B 없음) |
| 15:13Z | 4b 전체 zip | `gemma4-lora-v7-data.zip` 9,636,578 B |
| 15:13Z | 4c unzip + `src/lora_v7/verify_download.sh` | `VERIFY PASS` (zip unzip -t 통과, 3파일 크기·sha256 일치) |
| 15:14Z | 4d `src/lora_v7/check_dataset.py <받은 폴더>` | ok true (n_train 3162, n_valid 232, train_tokens 22,779,264, loss1 981,018, max_len 8192) |
| 15:14Z | 4e `datasets metadata` | `isPrivate: true`, CC BY 4.0 |
| 15:14:46Z | `kaggle kernels push -p kernels/lora_v7_tpu_train` | `Kernel version 1 successfully pushed.` rc=0 |
| 15:14:57Z | `kernels status weense/gemma4-lora-v7-tpu-train` | QUEUED |

- 거부된 시도 0, 데이터셋 재업로드 0, TPU 재push 0.
- 72시간 기한: 2026-11-27 15:14Z(= 11-28 00:14 KST)까지 RUNNING이 안 되면 취소 + block.
- 고정값 표: `tpu_sha_table.txt`, 커널 diff: `tpu_kernel_diff.txt`, 커널 점검: `tpu_kernel_check.json`.
- 받은 파일(저장소 밖): `~/.hermes/profiles/coder-bot/cache/scratch/v7_dl`.
