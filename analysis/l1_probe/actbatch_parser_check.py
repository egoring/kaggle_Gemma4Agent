"""actbatch_parser_check.py : 실제 vLLM 0.19.1 gemma4 파서 코드(analysis/argtrace/vendor, vllm_shim 으로 수정 없이 실행)에 한 응답 안의 호출 2~3개를 넣어 본다 (비스트리밍 = 하네스 경로).
사용: python3 analysis/l1_probe/actbatch_parser_check.py   (CPU만)"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "argtrace"))
import vllm_shim as shim  # noqa: E402

Q = '<|"|>'
CASES = {
    "2호출 (read_file + run_command)": f"<|channel>thought\nplan<channel|>I will read and list.<|tool_call>call:read_file{{filepath:{Q}pkg/foo.py{Q},start_line:1,end_line:40}}<tool_call|><|tool_call>call:run_command{{command:{Q}git grep -n bar{Q}}}<tool_call|>",
    "3호출": f"<|tool_call>call:read_file{{filepath:{Q}a.py{Q}}}<tool_call|><|tool_call>call:read_file{{filepath:{Q}b.py{Q}}}<tool_call|><|tool_call>call:run_command{{command:{Q}ls{Q}}}<tool_call|>",
    "첫 호출의 닫는 문자 오류(백틱) — argtrace 의 알려진 실패 모양": f"<|tool_call>call:read_file{{filepath:{Q}a.py`,start_line:3<tool_call|><|tool_call>call:run_command{{command:{Q}ls{Q}}}<tool_call|>",
    "둘째 호출의 닫는 문자 오류": f"<|tool_call>call:read_file{{filepath:{Q}a.py{Q}}}<tool_call|><|tool_call>call:run_command{{command:{Q}ls`,x:1<tool_call|>",
    "호출 사이 텍스트": f"<|tool_call>call:read_file{{filepath:{Q}a.py{Q}}}<tool_call|> and also <|tool_call>call:run_command{{command:{Q}ls{Q}}}<tool_call|>",
}
for name, raw in CASES.items():
    reasoning, content, calls = shim.serve_pipeline(raw)
    print(f"[{name}] 호출 {len(calls)}개: {json.dumps(calls, ensure_ascii=False)} | content={content!r}")
