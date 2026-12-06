# v37~v43 번들 생성: v10_temp10 복사 후 명세 문구를 문자 그대로 삽입/교체 (kanban t_ce17846a)
import shutil, pathlib, sys
root = pathlib.Path('~/kaggle/gemma4-agent/submissions')
src = root/'v10_temp10'
L11 = "- Before your first edit, write one line listing the exact names the fix must use: functions, classes, parameters, error messages, exception types and status codes quoted in the problem statement. Make your code use exactly those names and strings."
L30 = "  3. Then reply with the single word `Done.` and no tool call. Do not run any more commands after `submit_patch`."
L34 = "- Use at most about 7 tool calls to find and read the code."
L35 = "- By your 9th tool call you must have edited a source file. If you have not, stop exploring and make your best-guess edit in the most likely place now. Runs that are still only reading after 9 calls almost never succeed; more reading does not help."
L28 = "  1. Run `git status --short && git diff` once to confirm that only the intended source files changed (no scratch files, no test files), then call `submit_patch`."
L24 = "- To pick the targeted test, search the existing tests for the function or class you changed: `git grep -ln \"<name>\" -- 'tests/*.py' | head -5`, then run the most relevant file with `-k <name>`. Pipe test output through `| tail -30` so the pass/fail summary is visible."
L22 = "- If your targeted test still fails after your edit for a reason related to the issue, do not retry the same idea. Re-read the failing assertion and the problem statement once, name one different cause in a single sentence, and change your edit accordingly."
# (이름, [(op, 행, 문구)])  op: after=행 뒤 삽입, rep=행 교체 (v10 행 번호 기준, 큰 행부터 처리)
SPEC = {
 'v38_contract': [('after', 11, L11)],
 'v39_donestop': [('rep', 30, L30)],
 'v40_edit9':    [('rep', 34, L34), ('rep', 35, L35)],
 'v41_gitstatus':[('rep', 28, L28)],
 'v42_testsel':  [('after', 24, L24)],
 'v43_altcause': [('after', 22, L22)],
}
def copy(dst):
    assert not dst.exists(), dst
    for p in sorted(src.rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc' and p.name != '.DS_Store':
            q = dst/p.relative_to(src); q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, q)
# v37
d = root/'v37_penalty'; copy(d)
f = d/'configs/sampling.yaml'; b = f.read_bytes()
assert b.count(b'top_p: 0.95\n') == 1
f.write_bytes(b.replace(b'top_p: 0.95\n', b'top_p: 0.95\npresence_penalty: 0.3\n'))
for name, ops in SPEC.items():
    d = root/name; copy(d)
    f = d/'prompts/system.md'; lines = f.read_bytes().decode('utf-8').split('\n')
    for op, n, text in sorted(ops, key=lambda o: -o[1]):
        if op == 'after': lines.insert(n, text)       # 인덱스 n = n행(1-based) 바로 다음
        else: lines[n-1] = text
    f.write_bytes('\n'.join(lines).encode('utf-8'))
print('ok')
