"""Compute wheels_key for the V3 env folders (uses control_grade.wheels_key as-is)."""
import sys
sys.path.insert(0, 'src')
from pathlib import Path
from control_grade import wheels_key
for d in sys.argv[1:]:
    k, n = wheels_key(Path(d))
    print(d, k, n)
