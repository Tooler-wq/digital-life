"""一次性消融：hidden state 取哪一层、怎么池化对效价探针最好。

承接 hidden_state_head.py 的结果（最后一层+mean池化：ridge r=+0.573 / MLP +0.592，
词典 +0.248，差 0.008 过 0.6 线）。文献常说倒数第二层比最后一层更「语义」，
last-token 池化对因果模型也常优于 mean。一次性把所有层缓存下来逐组合评估。
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "store", "valence_data.json")
MODEL_DIR = os.path.join(BASE, "organs", "models", "qwen2.5-0.5b")

sys.path.insert(0, BASE)

N_FOLDS = 5
SEED = 7
LAM = 0.3


def pearson(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    d = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def main() -> None:
    import torch
    from transformers import AutoModel, AutoTokenizer

    data = json.load(open(DATA, encoding="utf-8"))["data"]
    texts = [s for s, _ in data]
    ys = np.array([v for _, v in data], dtype=np.float64)

    tok = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModel.from_pretrained(MODEL_DIR, output_hidden_states=True)
    model.eval()

    print("前向并缓存全部 29 层隐向量...")
    all_hs, all_last = [], []
    with torch.no_grad():
        for t in texts:
            b = tok(t, return_tensors="pt", truncation=True, max_length=128)
            hs = [h.float() for h in model(**b).hidden_states]   # tuple(29) 各 (1, L, 896)
            m = b["attention_mask"][0].float()
            L = int(m.sum())
            mean = [h[0, :L].mean(0).numpy() for h in hs]
            last = [h[0, L - 1].numpy() for h in hs]
            all_hs.append((np.stack(mean), np.stack(last)))   # (29, 896) ×2
            all_last.append(L)

    def cv_r(X: np.ndarray) -> float:
        rng = np.random.default_rng(SEED)
        idx = rng.permutation(len(texts))
        folds = np.array_split(idx, N_FOLDS)
        rs = []
        for f in folds:
            tr = np.setdiff1d(idx, f)
            A = X[tr].T @ X[tr] + LAM * np.eye(X.shape[1])
            w = np.linalg.solve(A, X[tr].T @ ys[tr])
            pred = X[f] @ w + ys[tr].mean()
            rs.append(pearson(pred, ys[f]))
        return float(np.mean(rs))

    n_layers = len(all_hs[0][0])
    print(f"{'层':>6} {'mean池化 r':>12} {'last池化 r':>12}")
    best = (None, -1.0)
    for li in [n_layers - 1, n_layers - 2, n_layers - 3, n_layers - 4, 0]:
        row = {}
        for mode in (0, 1):
            X = np.stack([p[mode][li] for p in all_hs])
            X = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
            row[mode] = cv_r(X)
            if row[mode] > best[1]:
                best = ((li, mode), row[mode])
        print(f"{li:>6} {row[0]:>+12.3f} {row[1]:>+12.3f}")

    print()
    print(f"最优组合：层 {best[0][0]} + {'mean' if best[0][1] == 0 else 'last'}池化，"
          f"5折 CV r={best[1]:+.3f}（词典基准 +0.248，上轮最后一层+mean = +0.573）")


if __name__ == "__main__":
    main()
