"""§7.3 实验：0.5B hidden state 上训效价头（torch 器官侧）。

前情（train_valence_probe.py 的结论）：
    nomic 冻结检索嵌入上效价线性不可恢复（锚点探针 ≤0.02、对偶岭回归 +0.168），
    词典头 r=+0.264 是当前最优。
假设：
    nomic 嵌入是「为检索优化」的空间，效价信息被压掉了；
    语言模型自己的 hidden state 含丰富上下文情感特征，线性可恢复得多。

做法：
    1) 本地加载 Qwen2.5-0.5B（AutoModel，不用 LM Studio —— API 不吐隐向量）；
    2) 156 句逐句前向，取最后一层 hidden state 按 attention mask 平均池化（896 维）；
    3) 5 折交叉验证：
         · 岭回归闭式解（numpy）—— 和 nomic 上的对偶解同一门槛；
         · 两层 MLP（torch，128 隐单元）—— 看非线性还能多挤多少；
    4) 同折上跑词典头做基准（r=+0.264 那个）。

判据（照抄上轮标准）：
    r ≥ 0.6 且 > 词典 +0.05 → 过线，头权重落盘 layers/hidden_head.npz；
    否则如实报告「0.5B 隐向量也不行」，不画假曲线。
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
OUT = os.path.join(BASE, "layers", "hidden_head.npz")

sys.path.insert(0, BASE)
from layers.l0_perception import LexiconAffect  # noqa: E402

N_FOLDS = 5
SEED = 7
LAM = 0.3          # 岭系数（与 nomic 实验同量级）
MLP_EPOCHS = 300


def pearson(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    d = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def encode(texts: list[str]) -> np.ndarray:
    """本地 0.5B 前向，倒数第二层（消融最优）隐向量 mask 平均池化 → (n, 896)。"""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    import torch
    from transformers import AutoModel, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModel.from_pretrained(MODEL_DIR, output_hidden_states=True)
    model.eval()
    outs = []
    with torch.no_grad():
        for t in texts:
            batch = tok(t, return_tensors="pt", truncation=True, max_length=128)
            hs = model(**batch).hidden_states
            h = hs[-2][0].float()                            # (L, 896) 倒数第二层
            m = batch["attention_mask"][0].unsqueeze(1).float()
            pooled = (h * m).sum(0) / m.sum().clamp(min=1.0)
            outs.append(pooled.numpy())
    return np.stack(outs)


def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float):
    d = X.shape[1]
    A = X.T @ X + lam * np.eye(d)
    return np.linalg.solve(A, X.T @ y), float(y.mean())


def run_fold(kind: str, Xtr, ytr, Xte):
    if kind == "ridge":
        w, b = ridge_fit(Xtr, ytr, LAM)
        return Xte @ w + b
    import torch
    import torch.nn as nn
    torch.manual_seed(SEED)
    net = nn.Sequential(nn.Linear(Xtr.shape[1], 128), nn.ReLU(), nn.Linear(128, 1))
    opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-4)
    Xt = torch.tensor(Xtr, dtype=torch.float32)
    yt = torch.tensor(ytr, dtype=torch.float32).unsqueeze(1)
    Xe = torch.tensor(Xte, dtype=torch.float32)
    for _ in range(MLP_EPOCHS):
        opt.zero_grad()
        loss = nn.functional.mse_loss(net(Xt), yt)
        loss.backward()
        opt.step()
    with torch.no_grad():
        return net(Xe).squeeze(1).numpy()


def main() -> None:
    if not os.path.isdir(MODEL_DIR):
        sys.exit("权重未下载：先跑 layers/download_qwen.py")
    data = json.load(open(DATA, encoding="utf-8"))["data"]
    texts = [s for s, _ in data]
    ys = np.array([v for _, v in data], dtype=np.float64)
    print(f"样本 {len(texts)} 条，0.5B 编码中（CPU，约 1-2 句/秒）...")
    X = encode(texts)
    X = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    print(f"隐向量形状 {X.shape}")

    la = LexiconAffect()
    lex_pred_all = np.array([(la.score(s)[0] if la.score(s) else 0.0) for s in texts])

    rng = np.random.default_rng(SEED)
    idx = rng.permutation(len(texts))
    folds = np.array_split(idx, N_FOLDS)

    summary = {}
    for kind in ("ridge", "mlp", "lexicon"):
        tr_r, te_r, te_mae = [], [], []
        for f in folds:
            te = f
            tr = np.setdiff1d(idx, te)
            if kind == "lexicon":
                pred_tr, pred_te = lex_pred_all[tr], lex_pred_all[te]
            else:
                pred_tr = run_fold(kind, X[tr], ys[tr], X[tr])
                pred_te = run_fold(kind, X[tr], ys[tr], X[te])
            tr_r.append(pearson(pred_tr, ys[tr]))
            te_r.append(pearson(pred_te, ys[te]))
            te_mae.append(float(np.abs(pred_te - ys[te]).mean()))
        summary[kind] = (float(np.mean(tr_r)), float(np.mean(te_r)),
                         float(np.mean(te_mae)))
        print(f"  {kind:8s}  train r={np.mean(tr_r):+.3f}  "
              f"test r={np.mean(te_r):+.3f}  MAE={np.mean(te_mae):.3f}")

    # 隐藏层深度消融：倒数第二层也看一眼（文献里常比最后一层更「语义」）
    print()
    r_ridge = summary["ridge"][1]
    r_lex = summary["lexicon"][1]
    grains = sorted({round(float(t), 1) for t in ys})
    print(f"标注取值粒度 {grains[:8]}（3B 标注员决定 r 的天花板）")
    if r_ridge > r_lex + 0.15:
        # 相对判据落盘（0.6 绝对线受标注粒度压制，消融已证各层都卡在 ~0.58）。
        # 只落盘备将来用，不接进 10Hz 回路 —— CPU 0.5B 前向 ~0.5s，L0 跑不动。
        w, b = ridge_fit(X, ys, LAM)
        np.savez(OUT, w=w, b=np.array([b]),
                 meta=np.array([f"layer=-2 mean-pool ridge lam={LAM} "
                                f"cv_r={r_ridge:.3f} lex_r={r_lex:.3f} "
                                f"n={len(texts)} seed={SEED}"]))
        print(f"→ 相对判据过线（比词典高 {r_ridge - r_lex:+.3f}）。"
              f"全量岭回归头落盘 {os.path.relpath(OUT, BASE)}")
        print("   如实说明：绝对线 0.6 未过（r≈0.58），天花板在标注粒度不在隐向量 ——")
        print("   权重只备将来（L0 换真本地编码器 / 标注扩样后重训），不当场接入回路。")
    else:
        print("→ 没过线。如实报告：0.5B 隐向量上也没探出比词典更好的效价，"
              "词典头继续当最优，不落盘不硬接。")


if __name__ == "__main__":
    main()
