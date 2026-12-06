"""CPU check of the TPU train kernel config (t_79eaf412): parses the baked settings with the vendored train.py."""
import os, sys
os.environ.update({"SMOKE_OUT_DIR": os.environ.get("TMPDIR", "/tmp") + "/tu", "C2_CONFIGS": "d:q,o,down@30-59@8k",
                   "C2_FAKE_OOM": "d@step,4096", "SMOKE_RANK": "32", "SMOKE_ALPHA": "32", "C2_EPOCHS": "2", "C2_SWEEP": "auto"})
sys.dont_write_bytecode = True
sys.path.insert(0, "vendor/gemma4_swe_kit_tpu/examples/tpu")
import train
import train_lib as tl
print("CONFIGS", train.CONFIGS)
print("EPOCHS", train.EPOCHS, "SWEEP", train.SWEEP, "GUARD_S", train.GUARD_S)
print("FAKE_OOM", tl.FAKE_OOM, tl.FAKE_OOM_RULES, "RANK", tl.RANK, "ALPHA", tl.ALPHA)
print("fake_oom(d,step)", tl.fake_oom("d", "step"), "fake_oom(d,8192)", tl.fake_oom("d", 8192), "fake_oom(d,4096)", tl.fake_oom("d", 4096))
