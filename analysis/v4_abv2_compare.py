"""Compare abv2 patch grading: V4 envs (results/v4_abv2) vs V3/V3b envs (results/v3_abv2) vs Kaggle records.jsonl."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = Path.home() / '.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2'
recs = [json.loads(l) for l in (SRC / 'records.jsonl').read_text().splitlines() if l.strip()]
v4 = set((ROOT / 'data/valset/valset_v4.txt').read_text().split())
v3b = set((ROOT / 'data/valset/valset_v3b.txt').read_text().split())
load = lambda p: {json.loads(l)['instance_id']: json.loads(l) for l in p.read_text().splitlines() if l.strip()}
tot = diff = 0
kv3 = kv4 = 0
out = []
for b in ('v9_budgetfit', 'v10_temp10'):
    L3, L4 = load(ROOT / f'results/v3_abv2/{b}.jsonl'), load(ROOT / f'results/v4_abv2/{b}.jsonl')
    K = {r['instance_id']: r for r in recs if r['bundle'] == b}
    assert set(L3) == set(L4) == set(K), b
    for i in sorted(K):
        tot += 1
        kv3 += K[i]['resolved'] == L3[i]['resolved']
        kv4 += K[i]['resolved'] == L4[i]['resolved']
        if L3[i]['resolved'] != L4[i]['resolved']:
            diff += 1
            out.append(f"  DIFF {b} {i}: V3={L3[i]['resolved']}(exit {L3[i]['test_exit_code']}) V4={L4[i]['resolved']}(exit {L4[i]['test_exit_code']}) Kaggle={K[i]['resolved']} patch_chars={K[i]['agent_patch_chars']} inV3b={i in v3b} inV4={i in v4} env_v4={L4[i]['env']}")
    s3, s4, sk = sum(L3[i]['resolved'] for i in K), sum(L4[i]['resolved'] for i in K), sum(K[i]['resolved'] for i in K)
    print(f'{b}: n={len(K)} resolved Kaggle={sk} V3={s3} V4={s4}; agree with Kaggle V3={sum(K[i]["resolved"]==L3[i]["resolved"] for i in K)}/{len(K)} V4={sum(K[i]["resolved"]==L4[i]["resolved"] for i in K)}/{len(K)}; '
          f'harness errors V4={sum(L4[i]["harness_error"] for i in K)}')
print(f'total {tot}: V3 vs V4 verdict differences = {diff}; Kaggle agreement V3 {kv3}/{tot} V4 {kv4}/{tot}')
print('\n'.join(out))
print('abv2 tasks not in V4 membership:', sorted({r['instance_id'] for r in recs} - v4))
