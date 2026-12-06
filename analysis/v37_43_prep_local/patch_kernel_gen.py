# make_submit_kernel.py 에 v37~v43 번들 목록 + 헤더 분기 추가 (일회성, kanban t_ce17846a)
p = '~/kaggle/gemma4-agent/src/make_submit_kernel.py'
s = open(p, encoding='utf-8').read()
new = ["v37_penalty", "v38_contract", "v39_donestop", "v40_edit9", "v41_gitstatus", "v42_testsel", "v43_altcause"]
old = '"v35_hygiene", "v36_nograph"):'
assert s.count(old) == 1
s = s.replace(old, '"v35_hygiene", "v36_nograph", ' + ", ".join('"%s"' % n for n in new) + '):')
desc = {
    "v37_penalty": "v10_temp10 + configs/sampling.yaml presence_penalty 0.3 only",
    "v38_contract": "v10_temp10 + one prompt line (exact names contract) in prompts/system.md only",
    "v39_donestop": "v10_temp10 + prompts/system.md line 30 replaced (Done. and stop after submit_patch) only",
    "v40_edit9": "v10_temp10 + prompts/system.md lines 34-35 replaced (7 reads / edit by 9th call) only",
    "v41_gitstatus": "v10_temp10 + prompts/system.md line 28 replaced (git status/diff before submit_patch) only",
    "v42_testsel": "v10_temp10 + one prompt line (targeted test selection via git grep) in prompts/system.md only",
    "v43_altcause": "v10_temp10 + one prompt line (name a different cause after a failing test) in prompts/system.md only",
}
anchor = 'if BUNDLE == "v13_pub022":'
assert s.count(anchor) == 1
blk = ''.join('if BUNDLE == "%s":  # 헤더 문구만, 다른 번들 결과 불변\n    src = src.replace("public Budget-Fit single agent bundle, 4 files byte-for-byte",\n                      "%s")\n' % (n, d) for n, d in desc.items())
s = s.replace(anchor, blk + anchor)
open(p, 'w', encoding='utf-8').write(s)
print('patched')
