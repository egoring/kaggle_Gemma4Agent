import sys
sys.path.insert(0,'~/kaggle/gemma4-agent/src/sft')
from pathlib import Path
import gold_traj as gt
d=Path(sys.argv[1])
s=gt.aggregate(d,'single_v10')
print({k:s[k] for k in ('n_tasks','n_success','n_fail','fail_by_reason')})
