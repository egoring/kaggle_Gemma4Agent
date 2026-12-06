# 제출 방식·채점 비용 (Phase 0, 2026-10-02 조사)

각 항목: 근거(URL + 문장) 또는 "미확인". 로그인하지 않은 상태에서 읽은 공개 페이지 + 공개 노트북 코드만 근거로 썼다.

## 1. submission.zip을 어떻게 내는가 (파일 직접 업로드 vs 노트북 출력)

**결론(2026-10-02 갱신, Kaggle staff 확인): 노트북 출력 방식.** 대회에 연결된 노트북이 /kaggle/working/submission.zip을 만들고, 그 노트북 버전을 제출한다.

근거:
- https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743683 (staff Ryan Holbrook): "Your notebook needs to generate a submission file (submission.zip) before that submission can be scored." 참가자 보고: 노트북을 'save version'으로 성공 실행한 뒤 submit해야 채점된다.
- https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743063 (staff 답변): 숨은 과제는 **순차 실행**. 채점기는 eval_config.yaml의 네 필드(timeout_seconds, max_tool_calls, max_time_minutes, max_turns)만 읽고 **생략 시 제한 없음**. 12시간을 넘기면 제출 전체가 오류(수정 예정이라고만 함).
- Overview > Evaluation: "You must provide a zip archive (submission.zip) ... An agent.yaml file must be located at the root of the archive." / "Your agent has a limit of 12 hours to submit patches for all tasks, inclusive of sandbox setup time, but excluding time for patch validation."
- Rules 2.2a "You may submit a maximum of one (1) Submission per day." 2.2b "You may select up to two (2) Final Submissions for judging."
- 공개 노트북 설정: Black Cat(lucifer19)은 machine_shape None(CPU), romanrozen은 T4. 제출 노트북은 zip만 만들면 되고, 채점은 Kaggle 쪽 4xL4에서 따로 돈다.
- Kaggle CLI 2.2.4 `kaggle competitions submit --help`: `-k KERNEL` 코드 대회용 노트북 이름, `-v VERSION` 노트북 버전, `-f FILE_NAME` 노트북이 만든 출력 파일명(코드 대회) 또는 업로드 파일 경로, `-m` 메시지 필수.
- 제출 노트북: weense/gemma4-agent-submit-v1-public-top (Phase 0b 카드 t_d37219f1, docs/gemma4_작업총정리.md §2).

## 2. 제출 채점이 사용자 GPU 쿼터를 쓰는가
|- **확인됨: 제출 채점은 사용자 GPU 쿼터를 쓰지 않는다.** 첫 제출 56765653(2026-10-02, 공개 0.10) 전후로 사용자가 Kaggle 쿼터 화면을 직접 확인함. 쿼터를 쓰는 것은 우리가 직접 돌리는 L4×4 노트북(검증 세트 생성 등)뿐이다.
- 참고(직접 근거 아님): Overview "Quota usage - ... notebooks with L4x4s consume GPU quota at twice the rate of the older T4x2 and P100 machines." 노트북 세션 이야기.

## 3. 하루 1회 제한의 리셋 시각
- 제한 자체(확인됨): Rules 2.2a "You may submit a maximum of one (1) Submission per day." 2.2b "You may select up to two (2) Final Submissions for judging."
- **리셋 시각(UTC 00:00 여부): 미확인.** 규정·공개 노트북 어디에도 리셋 시각 문장이 없다. Kaggle 일반 관행은 UTC 자정이지만 이 대회 근거는 아님(추측).
- Timeline의 "All deadlines are at 11:59 PM UTC" 는 마감 시각이며 일일 리셋과 무관.

## 4. 기타 확인된 사실 (제출 설계에 영향)
- 참가자 수/제출 수 (Overview 표시, 2026-10-02): 7,262 Entrants, 1,324 Participants, 1,241 Teams, 3,980 Submissions.
- 공개 노트북이 보고하는 점수 규모: 공개 LB는 과제 약 60개 (zhukov: "about 60 tasks"), dariushafshar 노트북은 58로 추정, noise ±0.03 (lucifer19 Cell 8: "Public-leaderboard noise is about ±0.03 for an identical bundle").
