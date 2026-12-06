기준: v36_nograph (LB 0.17, 58039502, zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7), 바뀐 것 (종류: 프롬프트): 시스템 지시 끝에 작업 흐름 시범(worked example) 블록 1개 추가(prompts/system.md 45행 뒤 +25줄, 270단어, Gemma 토큰 518). 근거: zero-shot 지시 변경 약 15종이 모두 9~11/58이어서, 지시가 아니라 "보여 주기"가 다르게 작동하는지 시험(미측정, 효과 주장 없음).

diff -r submissions/v36_nograph submissions/v59_fewshot_demo: prompts/system.md 45a46,70 (+25줄)만. agent.yaml·eval_config.yaml·configs/sampling.yaml sha256은 v36과 같음. 블록에 중괄호 0개.
zip: submissions/v59_fewshot_demo.zip 3,704 B, sha256 c603181614b44755671bde10ba492d6e69bca2ebce959797890b98a1723f425d md5 754d88cbc615131581a4f3d385d7995f (2회 빌드 동일).
시범 출처: 키트 dmitriigluzdov/gemma-4-serving-and-lora-verification-kit lora_native_resolved.jsonl(CC BY 4.0, sha256 2a477164…c3ca)의 궤적 id e48c90408828598261fe0d08f (task ASFHyP3__hyp3-sdk-53, 저장소 asfhyp3/hyp3-sdk, counted_actions 10). 선택은 analysis/v59_demo_select.py(스펙 수정 r1 규칙 4′·5′)가 했고 블록 sha256 a8cb16c865f5c5d8a8c5cfb79a3110f1948b2cf44d962b9936cc94c2aec71b69. 필터 103→43→43→6→5→4.
제출 노트북: weense/gemma4-agent-submit-v59-fewshot-demo version 1 (CPU, push 1회, COMPLETE, 출력 sha256 = 로컬 zip). GPU 0, 대회 제출 0.
