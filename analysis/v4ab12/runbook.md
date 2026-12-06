# 같은 커널 A/B 절차서: v12_noscratch 대 v10_temp10, V4 108과제 (카드 t_149d4ef8)

두 팔(v10, v12)을 **같은 커널에서 번갈아** 돌려 날짜·호스트 차이를 상쇄한다(v4full_v78 판정 때와 같은 방식). 단독 팔 설계(`analysis/v4one/`)는 11/26 v10 기록 하나를 재사용하지만 이 설계는 v10 도 같이 다시 돌린다.
모든 명령은 저장소 루트(`~/kaggle/gemma4-agent`)에서, Kaggle CLI 는 `/opt/anaconda3/bin/kaggle`.
**이 카드(준비)는 push 0·GPU 0·제출 0이다. 아래 push 는 사용자가 2026-11-28 09:00 KST 이후 승인한 뒤에만 한다.**

## 0. 무엇이 만들어졌나

| 항목 | 값 |
|---|---|
| 커널 | `kernels/v4ab12_k1` (`weense/gemma4-v4ab12-k1`, 과제 순서 0~53, 팔 순서 v10 → v12), `kernels/v4ab12_k2` (`weense/gemma4-v4ab12-k2`, 54~107, v12 → v10) |
| 과제 | V4 108개 전부, `src/v4full_pick.py` 순서, k1 54 + k2 54, 겹침 0. 과제·팔 순서 교차는 `v4full_v78` 커널과 같다 |
| 팔 | `base` = `submissions/v10_temp10.zip` sha256 `b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08`, `v12` = `submissions/v12_noscratch.zip` sha256 `f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597`. 두 번들 텍스트를 커널에 내장하고 **서버를 띄우기 전에** 결정적 zip 을 다시 만들어 sha 를 확인한다(틀리면 `ABORT B`) |
| 한도(사전 등록, `full` 과 같고 바꾸지 않는다) | 과제 13분(`TASK_WALL_CAP`), 하네스 팔당 315분, TOTAL 690분. 단계 한도 합 670분(setup 6 + 서버 15×2 + 하네스 315×2 + 마감 4) |
| LoRA | 없음. 어댑터 부착 확인·`--enable-lora` 단계는 없고, 대신 **두 서버 모두** 서버 명령에 LoRA 플래그가 없고(있으면 `ABORT C`) `/models` 의 served ids 에 어댑터(`main_lora`, 이름에 `lora`)가 없는지 확인한다(있거나 못 읽으면 그 팔의 하네스 전에 `STOPPED: served ids check failed …`) |
| metadata | 비공개, 인터넷 꺼짐, GPU, `NvidiaL4`, 모델·wheelhouse·docker 이미지는 `v4full_v78` 커널과 같다. `kernel_sources` 는 비어 있다(v78 zip 이 필요 없다) |

생성 sha (push 직전 파일과 같아야 한다):

| 커널 | py sha256 | metadata sha256 |
|---|---|---|
| v4ab12_k1 | `e917b8ed851340049e55bb3d64270fd825158770cb6465e45cf0387ad8662fbb` | `9cdb3a892e1a76ce26580b75c9f917b8c81d1ce07a94e03ebace7172d90892ee` |
| v4ab12_k2 | `3837120a62fa620d00c179df687182bca24f2d06dbbc8fc7e0de13230dc791a6` | `0a7a4dddfde190afd66ac86f35fa0ff04c7fb21e3a22fce48761d9cc07433a7e` |

## 1. push 전 확인 (한 번)

```bash
python3 src/make_v4sub_v78_kernel.py --set ab12 --out-root $TMPDIR/again          # 확인: wrote 2줄(v4ab12_k1, v4ab12_k2)
for k in k1 k2; do n=v4ab12_$k; cmp kernels/$n/$n.py $TMPDIR/again/$n/$n.py && cmp kernels/$n/kernel-metadata.json $TMPDIR/again/$n/kernel-metadata.json; done   # 확인: 출력 없음(바이트 동일)
for k in k1 k2; do n=v4ab12_$k; shasum -a 256 kernels/$n/$n.py kernels/$n/kernel-metadata.json; done                      # 확인: 위 표와 같음
shasum -a 256 submissions/v10_temp10.zip submissions/v12_noscratch.zip                                                    # 확인: b217467b… / f027ff6e…
/opt/anaconda3/bin/kaggle kernels list --mine --page-size 10                                                              # 확인: RUNNING/QUEUED GPU 커널 0 (있으면 끝난 뒤)
python3 analysis/v4ab12/quota_estimate_ab12.py                                                                            # 쿼터 추정(§6)
```
metadata 에서 `is_private true`, `enable_internet false`, `enable_gpu true`, `machine_shape NvidiaL4`, `kernel_sources []` 를 한 번 더 눈으로 본다.

## 2. push 와 상태 확인 (k1·k2 동시)

한 번에 도는 GPU 세션은 2개까지이므로 k1·k2 를 이어서 push 하면 둘 다 선다.

```bash
date
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4ab12_k1     # 확인: "Kernel version 1 successfully pushed."
/opt/anaconda3/bin/kaggle kernels push -p kernels/v4ab12_k2     # 같은 확인
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4ab12-k1   # 확인: QUEUED → RUNNING (1~2분 안에)
/opt/anaconda3/bin/kaggle kernels status weense/gemma4-v4ab12-k2
```
- **시작이 거부되면**("Maximum batch GPU session count", 예상 사용량 초과 등): 버전이 만들어지지 않았으니 1회로 세지 않는다. 세션 한도면 **앞 커널이 끝난 뒤**(`kernels status` 가 COMPLETE) 같은 명령을 다시 시도한다. 쿼터 부족이면 멈추고 사용자에게 알린다(스태프 답변에 따르면 이미 시작한 세션은 끝까지 돈다). 한쪽만 시작되면 나머지 한쪽은 앞 커널이 끝난 뒤 시작한다 — 두 커널의 날짜·호스트가 달라져도 각 커널 안에서는 두 팔이 같은 실행이라 판정은 유효하다.
- 커널이 `STOPPED`/`ABORT` 로 끝나면 스스로 다시 push 하지 않는다. 받아서 `run_meta.json` 의 `final` 과 `KERNEL_STATUS.txt` 를 reviewer 에게 보고한다.
- 커널 하나는 전형 8.2~9.3 h(§6). 대기가 10분을 넘으면 세션에서 기다리지 않는다: 상태 코멘트를 남기고 예상 완료 시각 뒤로 깨우기를 건다.

## 3. 받기와 확인 (커널마다)

```bash
for k in k1 k2; do /opt/anaconda3/bin/kaggle kernels output weense/gemma4-v4ab12-$k -p data/v4ab12/$k; done      # data/ 는 git 제외
for k in k1 k2; do d=data/v4ab12/$k; echo "== $k"; cat $d/KERNEL_STATUS.txt; wc -l < $d/harness_records.jsonl; grep -E '"(stop_why|adapter_free|within_total_limit|total_elapsed_s)"' $d/v4ab12_kernel_summary.json; done
cat data/v4ab12/k*/harness_records.jsonl | wc -l                                                                    # 확인: 216
cat data/v4ab12/k*/harness_records.jsonl | grep -c '"bundle": "base"'; cat data/v4ab12/k*/harness_records.jsonl | grep -c '"bundle": "v12"'     # 확인: 각각 108
```
커널마다 확인할 출력(하나라도 다르면 그 실행은 **미검증**이고 판정하지 않는다):
- `KERNEL_STATUS.txt` = `OK` (아니면 `STOPPED: …` / `ABORT …`)
- `harness_records.jsonl` 행 수 = **108** (팔당 54; 건너뛴 과제도 `status=skipped_time_guard` 행으로 남는다). 두 커널 합 **216**, 팔별 합 **108**
- `v4ab12_kernel_summary.json`: `"stop_why": null`, `"adapter_free": true`(두 팔 모두 served ids 에 어댑터 없음), `"within_total_limit": true`, `bundle_sha256` = `{"base": b217467b…, "v12": f027ff6e…}`
- `run_meta.json` 의 `final` = `completed`, `stages.B_integrity.ok` = true, `stages.S_served_ids_base.ok` 와 `stages.S_served_ids_v12.ok` = true, `stages.C_plan.problems` = `[]`

## 4. 채점과 판정 (로컬 Docker linux/amd64, AGENTS §1-3)

```bash
mkdir -p results/v4ab12
.venv/bin/python analysis/v4sub_v78_summary.py --ab-arm v12 --k1 data/v4ab12/k1 --k2 data/v4ab12/k2 --n-tasks 108 \
   --run-grade --json results/v4ab12/summary.json | tee results/v4ab12/summary_stdout.txt     # expect: 0
```
- `--run-grade` 는 두 팔 패치(팔당 108개)를 `results/v4ab12/patches_base`, `patches_v12` 로 모아 `grade_patches_v3.py` 로 채점한다 → `results/v4ab12/v4_grade_base.jsonl`, `v4_grade_v12.jsonl`. 이미 채점했으면 `--run-grade` 를 빼면 그 파일을 읽는다(경로를 바꾸려면 `--grade-base`, `--grade-cand`). 채점은 이어하기를 지원한다. 108+108 채점은 실측한 적 없고 `grade_time_estimate` 부록의 추정(분)이 보고서에 나온다.
- 종료 코드 0(검정력 부록이 재현되지 않으면 3, 과제 목록·인자가 맞지 않으면 2).
- 확인할 출력: 첫 줄 `# v12 대 v10 — V4 108과제 전부 같은 커널 A/B (한 커널 쌍이 두 팔을 번갈아 실행) (표기: V4 n=<완료된 짝> 완료된 짝 / 108과제)`; `조작 확인 (커널별)` 의 `커널 1: OK`, `커널 2: OK`; `팔별 해결 수`(저장소별); `완료된 짝: <n>`; `W(v12만 해결) a / L(v10만 해결) b`; `하네스 오류(두 팔 합계…)`; `판정: **…**`; 실패 분류 표(AGENTS §4); `[참고·판정 무관]` 두 줄(팔별 생성 속도 완성 토큰/초 중앙값과 비, 과제당 평균 에이전트 시간과 비); `쿼터 추정 = 2 × 커널 경과시간 합`.
- **판정 규칙(사전 등록, v4full_v78 과 같다)**: **PASS** Δ(= W − L) ≥ +3 이고 단측 정확 부호검정 p(W, L) < 0.10 / **HARM** L − W ≥ 3 이고 p(L, W) < 0.10 / 그 사이 **차이 없음**(검출 한계 밖 = 미검증이지 효과 없음이 아니다) / 완료된 짝 < 81(108 의 75%) 이거나 **하네스 오류(두 팔 합계: `status=exception` + 채점기 `harness_error`/채점 행 없음) ≥ 10** 이거나 조작 확인(음성 확인·번들 sha·정상 종료) 실패면 **미검증**. W=4, L=0 이 PASS 가 되는 최소 모양이다(p 0.0625).
- **결과별 결정**(최종 선택은 사용자): v12 가 **HARM** → 최종 2번째 자리(v12 57138844)를 바꿀지 사용자와 상의한다(대안 후보는 그때 근거를 다시 계산). 그 밖(PASS · 차이 없음 · 미검증) → v10 + v12 를 유지한다.
- 런타임 관문(AGENTS §1-6, 같은 GPU 실행에서 잰 평균 에이전트 시간이 1.10 × v10 이하): 이 설계는 같은 커널에 v10 팔이 있으므로 `과제당 평균 에이전트 시간` 비(v12/v10)가 관문 값이다. 다만 판정(PASS/HARM)에는 쓰지 않는다. 생성 속도 비도 참고값이다(trace 의 completion_tokens 합 ÷ `agent_wall_s`, 도구 실행 시간이 분모에 포함되므로 순수 토큰 생성 속도가 아니다).
- 이 판정은 새 LB 제출을 쓰지 않는다. 결과를 보고 reviewer 가 사용자에게 올린다.

## 5. 시험 (이 카드가 한 것)

```bash
bash tests/run_tests.sh tests/v4ab12 tests/v4one tests/v4sub_v78 tests/v4full -q
```
- 새 커널 2개 생성 2회 sha 동일, 기존 커널 10개(v4sub_v78 2, v4full_v78 2, v4one 6) 재생성 바이트 동일(py + metadata 20파일).
- DRYRUN(가상 시계, CPU): 2개 모두 exit 0·records 108행(팔당 54)·served ids `["fake-base"]`; 가드 시험(agent ×1.9)에서 `skipped_time_guard` 가 생기고 TOTAL 안에서 끝남; 과제 상한 컷 780 s; 번들 1바이트 변조(v10 텍스트·v12 텍스트 × k1·k2) **ABORT B 4/4**(서버·출력 폴더 없음); 서버 명령에 LoRA 플래그를 넣으면 **ABORT C 2/2**; served ids 에 어댑터가 보이면(두 서버, v10 서버만, v12 서버만 × k1·k2) 그 팔 하네스 전에 멈춤.
- 집계(가짜 채점): v12만 푼 4·v10만 푼 0 → PASS, 반대 → HARM, 짝 80 → 미검증(81 → PASS), 하네스 오류 10 → 미검증(9 → PASS), 번들 sha 틀림·어댑터 id·요약 없음 → 미검증, 다른 후보 요약·64과제·커널 1개·`--candidate` 동시·모르는 팔 이름 → 종료 코드 2.

## 6. 쿼터 추정 (추정이다; L4×4 는 2배 차감, `python3 analysis/v4ab12/quota_estimate_ab12.py`)

근거: v10 팔 실측(`data/v4full_v78_gpu/k1,k2`): 과제 시간 합 k1 255.3분·k2 238.6분, 서버 기동 6.4·3.3분, v4full_v78 실제 경과 9.57 h·9.04 h(v78 팔 포함). 전형 = setup 6 + 서버 2회 + v10 과제 합 × (1 + 배율) + 마감 4, 배율 = v12/v10 팔 시간 1.0 또는 1.10(관문 한도). 상한 = 단계 한도 합 670분/커널.

| 커널 | 벽시계 전형 ×1.0 (분) | 전형 ×1.10 (분) | 상한 (분) | 쿼터 전형 ×1.0 (h, ×2) | 쿼터 상한 (h, ×2) |
|---|---|---|---|---|---|
| v4ab12_k1 | 533.5 | 559.1 | 670 | 17.8 | 22.3 |
| v4ab12_k2 | 493.8 | 517.7 | 670 | 16.5 | 22.3 |
| **합계 2개** | **1027분 = 17.1 h** (×1.10: 1077분 = 17.9 h) | | 1340분 = 22.3 h | **34.2 h** (×1.10: 35.9 h) | **44.7 h** |

참고: v4full_v78 실제 경과 합 1117분(18.6 h) → 쿼터 37.2 h. 주간 쿼터 30 h(11/28 09:00 KST 초기화)는 어느 추정으로도 초과한다. 사용자는 초과를 감수하기로 했다(11/26). 남은 양은 사용자가 화면에서 확인한다.

## 7. 되돌리기·금지
- push 를 잘못했거나 커널을 지우려면 사용자 승인 없이 `kaggle kernels delete` 같은 파괴 명령을 쓰지 않는다.
- `kernels/v4ab12_k1`, `k2` 와 `submissions/{v10_temp10,v12_noscratch}` 는 GPU 에서 한 번이라도 돌렸으면(채점·제출 포함) 수정하지 않는다(AGENTS §3.5). 고치려면 새 이름.
- 대회 제출은 사용자가 "제출해줘" 라고 할 때만.
