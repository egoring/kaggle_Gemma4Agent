#!/usr/bin/env python3
"""호출당 초(서버 속도) 비교: compare_v71late(12분 테스트) 대 과거 compare GPU 실행.

정의
- 대상 과제 T = rich_3063, 3480, 3521, 3772, 3777 (대조 rich_3718 은 뺀다)
- v71: results/compare_v71late/raw/compare/v71_nog_time12/runs/* 중 디렉터리 이름에 T 가 들어간 run 의 traces/*.json
- 과거: data/compare_*_gpu/compare/*/traces/trace_<T>.json
- trace 마다 steps[].extra.elapsed_s 의 (마지막 - 처음) 을 합하고, steps[].llm_call_count 의 합으로 나눈다.
  둘 중 하나라도 없는 trace 는 건너뛰고 개수를 출력한다.
주의: 과거 trace 에는 설정이 다른 번들(think2048, tools34 등)이 섞여 있다.
"""
import glob, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = ['rich_3063', 'rich_3480', 'rich_3521', 'rich_3772', 'rich_3777']


def one(path):
    """(elapsed 합, 호출 수) 또는 None"""
    try:
        steps = json.load(open(path)).get('steps') or []
    except Exception:
        return None
    el = [s['extra']['elapsed_s'] for s in steps if isinstance(s.get('extra'), dict) and s['extra'].get('elapsed_s') is not None]
    n = [s['llm_call_count'] for s in steps if s.get('llm_call_count') is not None]
    if not el or not n:
        return None
    return el[-1] - el[0], sum(n)


def agg(name, paths, label_of):
    tot_s = tot_n = used = skipped = 0
    by = {}
    for p in sorted(paths):
        r = one(p)
        if r is None:
            skipped += 1; continue
        tot_s += r[0]; tot_n += r[1]; used += 1
        by[label_of(p)] = by.get(label_of(p), 0) + 1
    print('%s: %.2f 초/호출 (%d 호출, %d trace, 건너뜀 %d)' % (name, tot_s / tot_n if tot_n else float('nan'), tot_n, used, skipped))
    for k in sorted(by): print('   %-60s %d trace' % (k, by[k]))


def main():
    v71 = []
    for d in sorted(glob.glob(os.path.join(ROOT, 'results/compare_v71late/raw/compare/v71_nog_time12/runs/*'))):
        if any(t in os.path.basename(d) for t in T):
            v71 += glob.glob(os.path.join(d, 'traces', '*.json'))
    old = []
    for t in T:
        old += glob.glob(os.path.join(ROOT, 'data/compare_*_gpu/compare/*/traces/trace_%s.json' % t))
    print('대상 과제 T:', ', '.join(T))
    agg('v71 (compare_v71late / v71_nog_time12)', v71, lambda p: 'compare_v71late/v71_nog_time12')
    agg('과거 (data/compare_*_gpu)', old, lambda p: '/'.join(os.path.relpath(p, ROOT).split('/')[1::2][:2]))


if __name__ == '__main__':
    main()
