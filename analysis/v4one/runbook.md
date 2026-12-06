# 단독 팔 V4 108 커널 절차서: v69 · v46 · v12 (카드 t_83f4519f)

이미 LB 에 낸 후보 3개를 **그 후보의 팔만** V4 108과제로 돌려, 기존 v10 기록(`results/v4full_v78/v4_grade_base.jsonl`, 커밋 56502b2, 44/108)과 과제별로 짝짓는다.
서로 다른 실행끼리 짝을 짓는 근거: v10 대 v10 을 따로 돌려도 결과가 갈린 비율이 4.9%(206쌍 중 10쌍).
모든 명령은 저장소 루트(`~/kaggle/gemma4-agent`)에서, Kaggle CLI 는 `/opt/anaconda3/bin/kaggle`. **이 카드(준비)는 push 0·GPU 0·제출 0이다. 아래 push 는 토요일(2026-11-28) 09:00 에 사용자가 승인한 뒤에만 한다.**

## 0. 무엇이 만들어졌나

| 후보 | 번들 zip (sha256) | LB | 번들 시간 | 과제 상한 | 하네스 | TOTAL | 커널 id |
|---|---|---|---|---|---|---|---|
| v69 | `v69_nog_time10` `238f83bc7c9c44f4d05937034c714fc75495c54e2f2ac45f0834caf8b8f4af01` | 4회 10/11/9/10, 최종 후보 제출 58487052(1회차) | 10분 | 15분 | 360분 | 400분 | `weense/gemma4-v4one-v69-k1`, `-k2` |
| v46 | `v46_argguard` `bc0237f3675090288de0ee01b06c0bdf5bd51e6fad5cef8e2209f350500fb311` | 11 (58109935) | 8분 | 13분 | 315분 | 350분 | `weense/gemma4-v4one-v46-k1`, `-k2` |
| v12 | `v12_noscratch` `f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597` | 지금 최종 2번째 자리(57138844) | 8분 | 13분 | 315분 | 350분 | `weense/gemma4-v4one-v12-k1`, `-k2` |

- 커널 6개: `kernels/v4one_<v69|v46|v12>_<k1|k2>/`. k1 = 순서 0~53, k2 = 54~107(`src/v4full_pick.py` 순서, 겹침 0).
- 한도(사전 등록)는 **바꾸거나 더 엄하게 하지 않는다**: 단계 한도 setup 6 + 서버 15 + 하네스 H + 마감 4 (v46·v12 340분, v69 385분), 나머지는 TOTAL 안의 여유.
- 팔은 후보 하나뿐. 번들 텍스트를 커널 안에 내장하고 **서버를 띄우기 전에** 결정적 zip 을 다시 만들어 sha 를 확인한다(틀리면 `ABORT B`, GPU 단계 0). 어댑터 파일이 번들에 있어도 ABORT.
- LoRA 가 없으므로 어댑터 조작 확인은 없다. 대신 서버가 뜬 뒤 `/models` 의 `served ids` 에 어댑터(`main_lora`, 이름에 `lora`)가 **없는지** 확인한다(음성 확인). 있거나 읽지 못하면 하네스 전에 멈추고 `STOPPED: served ids check failed …`.
- metadata: 비공개, 인터넷 꺼짐, GPU, `NvidiaL4`, 모델·wheelhouse·docker 이미지는 `v4full_v78` 커널과 같다. `kernel_sources` 는 비어 있다(v78 zip 이 필요 없다).

생성 sha (이 값이 push 직전 파일과 같아야 한다):

| 커널 | py sha256 | metadata sha256 |
|---|---|---|
| v4one_v69_k1 | `838635d2edccc8f004f323fbebe29263eca1bbc7f95a0850ceb56cd761228aa5` | `37d0e59528ced463e790ca85fb791a3a1ecf4ffbac065d31f2f2f23da0e3c89d` |
| v4one_v69_k2 | `a7c981057ab1f8a75883c03b1900882290a2598b8239f6d8ded96762794afcbe` | `1a48add237eb51788981d6ea6c33200f42a110955dc4c3258e9876ab3242dfd6` |
| v4one_v46_k1 | `fa3b007959962bbaa5dd255100b3d0e24802e3c55f67a4cd79a8d20f3e953de8` | `612d2d53d998cc4b18d46420b71ee4529142964d6c727ffca0611e88be283321` |
| v4one_v46_k2 | `08ccb72bc863a9547014e9b3e1014fd121b2382c218aca27da04dbf98d48bf7c` | `9fa9520e61a9bd3673bb550c717520458e1f052433399fe20f7ab5806618669d` |
| v4one_v12_k1 | `ddb1419bedf082928b052b384977ab56a8c135df50f65d2eb5a73a973756e518` | `70843445c39696e891656556273ed61d66814c7108bfbc6287ddd155e1d02a57` |
| v4one_v12_k2 | `ab79cda925ec01c892831951c32ceae052d22c2a09e3b90f7e97918362f52f29` | `20570189ae0410525c9220e59640440fe73b9a32a24cc452d92a2829a6c461ab` |

## 1. push 전 확인 (한 번)

```bash
python3 src/make_v4sub_v78_kernel.py --set one --out-root $TMPDIR/again          # 확인: wrote 6줄(v4one_v69_k1 … v4one_v12_k2)
for c in v69 v46 v12; do for k in k1 k2; do n=v4one_${c}_$k; cmp kernels/$n/$n.py $TMPDIR/again/$n/$n.py && cmp kernels/$n/kernel-metadata.json $TMPDIR/again/$n/kernel-metadata.json; done; done   # 확인: 출력 없음(바이트 동일)
for c in v69 v46 v12; do for k in k1 k2; do n=v4one_${c}_$k; shasum -a 256 kernels/$n/$n.py kernels/$n/kernel-metadata.json; done; done        # 확인: 위 표와 같음
shasum -a 256 submissions/v69_nog_time10.zip submissions/v46_argguard.zip submissions/v12_noscratch.zip                                           # 확인: 238f83bc… / bc0237f3… / f027ff6e…
/opt/anaconda3/bin/kaggle kernels list --mine --page-size 10                                                                                       # 확인: RUNNING/QUEUED GPU 커널 0 (있으면 끝난 뒤)
python3 analysis/v4one/quota_estimate.py                                                                                                           # 쿼터 추정(§6)
```
- metadata 에서 `is_private true`, `enable_internet false`, `enable_gpu true`, `machine_shape NvidiaL4`, `kernel_sources []` 를 눈으로 한 번 더 본다.

## 2. push 순서와 상태 확인 (커널 6개, 하나 push 할 때마다 상태 확인)

순서: **v69 k1 → v69 k2 → v46 k1 → v46 k2 → v12 k1 → v12 k2**. 한 번에 push 해서 도는 GPU 세션은 2개까지다(세 번째는 "Maximum batch GPU session count of 2 reached").

```bash
date; /opt/anaconda3/bin/kaggle kernels push -p kernels/v4one_v69_k1        # 확인: "Kernel version 1 successfully pushed."
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4one-v69-k1          # 확인: QUEUED → RUNNING (1~2분 안에)
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4one_v69_k2
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4one-v69-k2
# v69 두 개가 끝난 뒤(또는 사용자가 정한 시점에) 같은 방식으로: v4one_v46_k1, v4one_v46_k2, v4one_v12_k1, v4one_v12_k2
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4one_v46_k1 ; /opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4one-v46-k1
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4one_v46_k2 ; /opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4one-v46-k2
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4one_v12_k1 ; /opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4one-v12-k1
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4one_v12_k2 ; /opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4one-v12-k2
```
- **거부되면**("예상 사용량 초과", 세션 한도 등): 버전이 만들어지지 않았으니 1회로 세지 않는다. 앞 커널이 끝난 뒤(`kernels status` 가 COMPLETE) 같은 명령을 다시 시도한다. 쿼터 부족이면 멈추고 사용자에게 알린다(다른 후보로 건너뛰지 않는다: 순서는 사용자 결정).
- 커널이 `STOPPED`/`ABORT` 로 끝나면 스스로 다시 push 하지 않는다. 받아서 `run_meta.json` 의 `final` 과 `KERNEL_STATUS.txt` 를 reviewer 에게 보고한다.
- 대기가 10분을 넘으면 세션에서 기다리지 않는다(공통 C9): 상태 코멘트를 남기고 예상 완료 시각 뒤로 깨우기를 건다. 커널 하나는 전형 4.2~5.6 h(§6).

## 3. 받기와 확인 (커널마다)

```bash
for c in v69 v46 v12; do for k in k1 k2; do /opt/anaconda3/bin/kaggle kernels output weense/gemma4-v4one-$c-$k -p data/v4one_$c/$k; done; done      # data/ 는 git 제외
for c in v69 v46 v12; do for k in k1 k2; do d=data/v4one_$c/$k; echo "== $c $k"; cat $d/KERNEL_STATUS.txt; wc -l < $d/harness_records.jsonl; grep -E '"(stop_why|adapter_free|within_total_limit|total_elapsed_s)"' $d/v4one_kernel_summary.json; done; done
```
커널마다 확인할 출력(이 중 하나라도 다르면 그 후보는 **미검증**이고 판정하지 않는다):
- `KERNEL_STATUS.txt` = `OK` (아니면 `STOPPED: …` / `ABORT …`)
- `harness_records.jsonl` 행 수 = **54** (건너뛴 과제도 `status=skipped_time_guard` 행으로 남는다)
- `v4one_kernel_summary.json`: `"stop_why": null`, `"adapter_free": true`(served ids 에 어댑터 없음), `"within_total_limit": true`, `bundle_sha256` = 위 표의 zip sha
- `run_meta.json` 의 `final` = `completed`, `stages.B_integrity.ok` = true, `stages.S_served_ids.ok` = true

## 4. 채점과 판정 (후보마다; 로컬 Docker linux/amd64)

```bash
mkdir -p results/v4one_v69
.venv/bin/python analysis/v4sub_v78_summary.py --candidate v69 --k1 data/v4one_v69/k1 --k2 data/v4one_v69/k2 --n-tasks 108 \
   --grade-base results/v4full_v78/v4_grade_base.jsonl --run-grade --json results/v4one_v69/summary.json | tee results/v4one_v69/summary_stdout.txt
# v46, v12 도 --candidate v46 / v12 와 results/v4one_v46, results/v4one_v12 로 같은 방식
```
- `--run-grade` 는 **후보 패치만** 채점한다(`results/v4one_<후보>/patches_<후보>/` 로 모아 `grade_patches_v3.py` → `results/v4one_<후보>/v4_grade_<후보>.jsonl`). v10 쪽은 기존 `v4_grade_base.jsonl` 을 그대로 읽고 **다시 채점하지 않는다**. v10 의 시간·상태 기록은 `data/v4full_v78_gpu/k1,k2`(기본값; `--base-kernels` 로 바꿀 수 있음).
- 이미 채점했으면 `--run-grade` 를 빼고 `--grade-cand results/v4one_<후보>/v4_grade_<후보>.jsonl` 을 준다.
- 종료 코드 0(검정력 부록이 재현되지 않으면 3, 과제 목록이 맞지 않으면 2).
- 확인할 출력: 첫 줄 `# <후보> 대 v10 — V4 108과제 전부 후보 단독 팔 … (표기: V4 n=<완료된 짝> 완료된 짝 / 108과제)`; `조작 확인 (커널별)` 의 `커널 1~4: OK`(1·2 = 후보 커널의 served ids·sha·정상 종료, 3·4 = v10 기록 커널의 v10 번들 sha); `팔별 해결 수`; `W(<후보>만 해결) a / L(v10만 해결) b`; `하네스 오류(두 팔 합계…)`; `판정: **…**`; `쿼터 추정 = 2 × 커널 경과시간 합`.
- 판정 규칙(사전 등록, 후보마다 v10 기록 대비): **PASS** Δ ≥ +3 이고 단측 정확 부호검정 p < 0.10 / **HARM** L − W ≥ 3 이고 p < 0.10 / 그 밖 **차이 없음(미검증)** / 완료된 짝 < 81 이거나 **하네스 오류 ≥ 10** 이면 **미검증**. 하네스 오류 = 두 팔 합계(하네스 예외 `status=exception` + 채점기 `harness_error`/채점 행 없음). W=4,L=0 이 PASS 가 되는 최소 모양이다(p 0.0625). 1회 측정이고 검정력은 낮다(부록 B).
- 결정 연결(결과를 보고 reviewer 가 사용자에게 올린다; 최종 선택은 사용자): v69 또는 v46 이 PASS → v12 자리(57138844)를 그 제출 id 로 바꿀지 상의하고 `analysis/claude_1115/final_pick_check.py` 로 다시 계산 / v12 가 HARM → v12 자리를 v69 1회차(58487052) 또는 v9 로 바꿀지 상의 / 그 밖 → v10 + v12 유지.
- 런타임 관문(AGENTS §1-6: 같은 GPU 실행에서 잰 평균 에이전트 시간 ≤ 1.10 × v10): 이 커널에는 같은 실행의 v10 팔이 없다. 보고서의 `짝별 에이전트 시간 비율` 은 **다른 실행(이전 v10 기록) 대비 참고값**으로만 적고 관문 판정에는 "미측정"으로 쓴다.
- 이 판정은 새 LB 제출을 쓰지 않는다. 후보는 모두 이미 낸 제출 id 가 있어서, 좋으면 그 id 를 최종 2개로 고를 수 있다(선택은 사용자).

## 5. 시험 (이 카드가 한 것)

```bash
bash tests/run_tests.sh tests/v4one tests/v4sub_v78 tests/v4full -q          # 확인: 128 passed (새 48 + 기존 80)
```
- 새 커널 6개 생성 2회 sha 동일, 기존 커널 4개(v4sub_v78_k1/k2, v4full_v78_k1/k2) 재생성 바이트 동일(py + metadata 8파일).
- DRYRUN(가상 시계, CPU): 6개 모두 exit 0·records 54·served ids `["fake-base"]`; 가드 시험(agent ×1.9)에서 `skipped_time_guard` 가 생기고 TOTAL 안에서 끝남; 과제 상한 컷(v46·v12 780 s, v69 900 s); 번들 1바이트 변조 **ABORT B 6/6**(서버·출력 폴더 없음); served ids 에 어댑터가 보이면 6/6 에서 하네스 전에 멈춤.
- 집계(가짜 채점): 후보만 푼 4·v10만 푼 0 → PASS(3후보 모두), 반대 → HARM, 완료된 짝 80 → 미검증, 하네스 오류 10 → 미검증(9 → PASS), 번들 sha 틀림·어댑터 id 있음 → 미검증, 다른 후보 출력·64과제·커널 1개 → 종료 코드 2.

## 6. 쿼터 추정 (추정이다; L4×4 는 2배 차감, `python3 analysis/v4one/quota_estimate.py`)

근거: v10 팔 실측(`data/v4full_v78_gpu/k1,k2`): 과제 시간 합 k1 255.3분·k2 238.6분(완료 53/54), 평균 289 s·270 s, 서버 기동 6.4분·3.3분. 전형 = setup 6 + 서버 + 과제 합 × 배율 + 마감 4 (v46·v12 배율 1.0, v69 배율 1.25 = 10/8분, 상한 쪽 가정). 상한 = 단계 한도 합.

| 커널 | 벽시계 전형(분) | 벽시계 상한(분) | 쿼터 전형(h, ×2) | 쿼터 상한(h, ×2) |
|---|---|---|---|---|
| v4one_v69_k1 | 335.6 | 385 | 11.2 | 12.8 |
| v4one_v69_k2 | 311.6 | 385 | 10.4 | 12.8 |
| v4one_v46_k1 | 271.8 | 340 | 9.1 | 11.3 |
| v4one_v46_k2 | 251.9 | 340 | 8.4 | 11.3 |
| v4one_v12_k1 | 271.8 | 340 | 9.1 | 11.3 |
| v4one_v12_k2 | 251.9 | 340 | 8.4 | 11.3 |
| **합계 6개** | **1695분 = 28.2 h** | **2130분 = 35.5 h** | **56.5 h** | **71.0 h** |

후보별: v69 쿼터 전형 21.6 h·상한 25.7 h, v46 17.5 h·22.7 h, v12 17.5 h·22.7 h. **세 후보를 모두 돌리면 한 주 쿼터를 크게 넘을 수 있다**: 남은 주간 쿼터는 이 절차서가 모른다(사용자가 Kaggle 화면에서 본 값을 카드에 적는다). 쿼터가 모자라면 §2 의 순서(v69 → v46 → v12)에서 어디까지 돌릴지는 사용자가 정한다. v69 는 하네스 한도 360분에 전형 약 319분을 쓰므로 v10 보다 1.4배 이상 느리면 뒤쪽 과제가 `skipped_time_guard` 가 된다(그만큼 짝이 줄어 81 미만이면 미검증).

## 7. 되돌리기·금지
- push 를 잘못했거나 커널을 지우려면 사용자 승인 없이 `kaggle kernels delete` 같은 파괴 명령을 쓰지 않는다.
- 위 6개 커널과 `submissions/{v69_nog_time10,v46_argguard,v12_noscratch}` 는 GPU 에서 한 번이라도 돌렸으면(채점·제출 포함) 수정하지 않는다(AGENTS §3.5). 고치려면 새 번호.
- 대회 제출은 사용자가 "제출해줘" 라고 할 때만.
