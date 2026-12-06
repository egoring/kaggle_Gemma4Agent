"""v68late run 15(rich_3777) 반사실 재구성 (카드 t_85af39b4, 감사 ⑦ (j)).

v72never 반사실(카드 t_ce94029d 첨부 recon.py)과 같은 방식: 해결된 실행의 최종 패치를 기준 스냅샷에 적용한 뒤,
과금 호출 28번째보다 뒤의 성공 소스 편집을 역순으로 되돌려 "28번째까지의 상태" 패치를 만든다.
첨부 recon.py 는 수정하지 않고(번들·첨부 불변), 경로·과제 id 만 인자로 받게 새 파일로 옮겼다. 로직은 같다.
사용: .venv/bin/python analysis/v68late_recon28.py <run_idx> <iid> <snapdir(압축 푼 기준 스냅샷, git)> <outdir> [--list]
  --list: 28번째 이후 되돌릴 편집 목록만 출력(스냅샷 변경 없음).
"""
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'analysis'))
from v72never_verdict import billed_calls  # noqa: E402

CUT = 28
B = os.path.join(ROOT, 'results/compare_v68late/raw/compare/v68_nog_tools34/runs/')


def unesc(s):
    return s.replace('\\n', '\n').replace('\\t', '\t').replace('\\"', '"')


def main():
    run, iid, snap, out = sys.argv[1:5]
    list_only = '--list' in sys.argv
    rd = glob.glob(B + '%02d_%s' % (int(run), iid))[0]
    patch = glob.glob(rd + '/patches/*.patch')[0]
    d = json.load(open(glob.glob(rd + '/traces/*.json')[0]))
    rows = billed_calls(d)
    tcs = [tc for st in d['steps'] for tc in (st.get('tool_calls') or [])]
    assert len(rows) == len(tcs), (len(rows), len(tcs))
    late = [(r, tc) for r, tc in zip(rows, tcs) if r['src_edit'] and r['n'] is not None and r['n'] > CUT]
    early = [(r, tc) for r, tc in zip(rows, tcs) if r['src_edit'] and r['n'] is not None and r['n'] <= CUT]
    print('성공 소스 편집(과금 호출 번호): <=%d: %s / >%d: %s' % (CUT, [r['n'] for r, _ in early], CUT, [r['n'] for r, _ in late]))
    print('최대 과금 호출 번호', max(r['n'] for r in rows if r['n'] is not None))
    if list_only:
        for r, tc in late:
            a = tc['arguments']
            print('  late #%d %s %s' % (r['n'], tc.get('function_name'), a.get('filepath')))
        return
    subprocess.run(['git', 'apply', '--whitespace=nowarn', patch], cwd=snap, check=True)
    for r, tc in reversed(late):
        a = tc['arguments']
        fp = os.path.join(snap, a['filepath'])
        txt = open(fp).read()
        new, old = a['new_string'], a['old_string']
        mode = None
        for cand_new, cand_old, m in ((new, old, 'raw'), (unesc(new), unesc(old), 'unesc')):
            if txt.count(cand_new) == 1:
                txt = txt.replace(cand_new, cand_old)
                mode = m
                break
        print('reverse #%d %s mode=%s' % (r['n'], a['filepath'], mode))
        if mode is None:
            print('  FAIL count raw=%d unesc=%d' % (txt.count(new), txt.count(unesc(new))))
            sys.exit(2)
        open(fp, 'w').write(txt)
    os.makedirs(out + '/patches', exist_ok=True)
    subprocess.run(['git', 'add', '-A'], cwd=snap, check=True)
    diff = subprocess.run(['git', 'diff', '--cached'], cwd=snap, capture_output=True, text=True).stdout
    open(out + '/patches/%s.patch' % iid, 'w').write(diff)
    print('patch chars final=%d recon%d=%d' % (len(open(patch).read()), CUT, len(diff)))


if __name__ == '__main__':
    main()
