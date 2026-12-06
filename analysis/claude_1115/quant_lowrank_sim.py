"""How much of a 4-bit rounding error can a rank-r adapter put back?  A simulation on random matrices, not on the real weights.
Written 2026-11-19.
A weight matrix is drawn at random (Gaussian, or heavier-tailed Student-t with 5 degrees of freedom) and quantized to 4-bit
integers with one scale per group of 32 weights along a row (4 bits and group size 32 follow the public description of the
served checkpoint; the symmetric scheme, scale = largest absolute weight of the group / 7, is my assumption).  The rounding
error E = W - Q(W) is split by singular values.  The best rank-r correction removes the top r singular directions of E;
the share of the error energy it removes is sum(top r sigma^2) / sum(all sigma^2).
Shapes: 5376 x 5376 (hidden size of the 31B model) and 21504 x 5376 (its MLP width), from data/gemma4_31b_config.json.
Run:  python3 quant_lowrank_sim.py
"""
import sys, time
import numpy as np
def quant_err(W, group=32, levels=7):
    m, n = W.shape
    G = W.reshape(m, n // group, group)
    scale = np.abs(G).max(axis=2, keepdims=True) / levels
    Q = np.clip(np.round(G / scale), -levels - 1, levels) * scale
    return (G - Q).reshape(m, n)
def shares(E, ranks):
    m, n = E.shape
    if m > n: ev = np.linalg.eigvalsh((E.T @ E).astype(np.float64))[::-1]      # squared singular values
    else: ev = np.linalg.svd(E, compute_uv=False).astype(np.float64) ** 2
    ev = np.clip(ev, 0, None); tot = ev.sum()
    return [ev[:r].sum() / tot for r in ranks]
rng = np.random.default_rng(20261119)
RANKS = (16, 64, 128, 256)
print("share of the rounding-error energy removed by the best rank-r correction")
print("   shape            weights      error / weight energy    r=16     r=64     r=128    r=256    (r / smaller side: " + ", ".join(f"{r / 5376:.1%}" for r in RANKS) + ")")
for shape in ((5376, 5376), (21504, 5376)):
    for kind in ("gaussian", "student-t5"):
        t0 = time.time()
        if kind == "gaussian": W = rng.standard_normal(shape, dtype=np.float32)
        else: W = rng.standard_t(5, size=shape).astype(np.float32)
        E = quant_err(W)
        rel = float((E.astype(np.float64) ** 2).sum() / (W.astype(np.float64) ** 2).sum())
        s = shares(E, RANKS)
        print(f"   {shape[0]:5d} x {shape[1]:4d}   {kind:10s}   {rel:8.4f}                 " + "   ".join(f"{v:5.1%}" for v in s) + f"     ({time.time() - t0:.0f} s)")
        sys.stdout.flush(); del W, E
