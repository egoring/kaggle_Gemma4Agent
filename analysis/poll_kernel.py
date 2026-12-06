"""poll_kernel.py <kernel_id> [max_min] : kernels status 반복 확인 (COMPLETE/ERROR/CANCEL에서 종료)."""
import subprocess, sys, time
kid = sys.argv[1]
end = time.time() + 60 * float(sys.argv[2] if len(sys.argv) > 2 else 30)
while time.time() < end:
    out = subprocess.run(["/opt/anaconda3/bin/kaggle", "kernels", "status", kid], capture_output=True, text=True)
    s = (out.stdout + out.stderr).strip()
    print(time.strftime("%H:%M:%S"), s, flush=True)
    if any(x in s for x in ("COMPLETE", "ERROR", "CANCEL")):
        break
    time.sleep(15)
