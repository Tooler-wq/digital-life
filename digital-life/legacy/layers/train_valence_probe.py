"""B 实验 · 第 2 步：在 nomic 嵌入上训练效价线性探针，并和词典头对比。

问题（承接 build_valence_data.py）：锚点质心探针失败（分辨力 ≤0.02），
那**训练出来的**线性探针能行吗？
    · 行   → 把权重存进 `layers/valence_probe.json`，效价 head 升级为真探针
    · 不行 → 实锤「nomic 嵌入空间里效价不是线性可恢复的」，
             真路只剩 §7.3 可训练 head 挂 hidden state（需要 torch，器官侧）

纯标准库：梯度下降线性回归（768 维 × ~200 样本，几十秒）。
"""
from __future__ import annotations

import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from layers.l0_perception import LexiconAffect
from organs.lmstudio import LMStudio

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "store", "valence_data.json")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "layers", "valence_probe.json")

EPOCHS = 600
LR = 0.08
L2 = 1e-4
SEED = 7


def pearson(a: list[float], b: list[float]) -> float:
    n = len(a)
    if n < 2:
        return 0.0
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = math.sqrt(sum((x - ma) ** 2 for x in a)) or 1.0
    vb = math.sqrt(sum((y - mb) ** 2 for y in b)) or 1.0
    return cov / (va * vb)


def main() -> None:
    data = json.load(open(DATA, encoding="utf-8"))["data"]
    lm = LMStudio()
    print(f"样本 {len(data)} 条，编码中...")
    xs = [lm.embed(s)["vectors"] for s, _ in data]
    ys = [v for _, v in data]
    # 防御：确保归一化
    xs = [x and [t / (math.sqrt(sum(z * z for z in x)) or 1.0) for t in x]
          for x in xs]

    random.seed(SEED)
    idx = list(range(len(xs)))
    random.shuffle(idx)
    cut = int(len(idx) * 0.8)
    tr, te = idx[:cut], idx[cut:]
    print(f"训练 {len(tr)} / 测试 {len(te)}")

    dim = len(xs[0])

    # ── 对偶岭回归：n×n 闭式解，不受"768 维 >> 样本数"的欠采样拖累 ──
    # (K + λI) a = y，pred(x) = Σ a_i K(x, x_i) + b；纯标准库高斯消元。
    LAM = 0.3
    n = len(tr)
    K = [[sum(xs[i][j] * xs[k][j] for j in range(dim)) for k in tr]
         for i in tr]
    A = [[K[r][c] + (LAM if r == c else 0.0) for c in range(n)]
         for r in range(n)]
    yv = [ys[i] for i in tr]
    # 高斯消元（带部分主元）
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[piv] = A[piv], A[c]
        yv[c], yv[piv] = yv[piv], yv[c]
        d = A[c][c] or 1e-9
        for r in range(c + 1, n):
            f = A[r][c] / d
            if f:
                for cc in range(c, n):
                    A[r][cc] -= f * A[c][cc]
                yv[r] -= f * yv[c]
    alpha = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = yv[r] - sum(A[r][c] * alpha[c] for c in range(r + 1, n))
        alpha[r] = s / (A[r][r] or 1e-9)
    ybar = sum(yv) / n

    def predict(i: int) -> float:
        return ybar + sum(alpha[k] * sum(xs[i][j] * xs[tr[k]][j]
                                         for j in range(dim))
                          for k in range(n))

    tr_pred = [predict(i) for i in tr]
    print(f"  对偶岭回归：train r={pearson(tr_pred, [ys[i] for i in tr]):.3f}")

    # ── 测试集：探针 vs 词典头 ──
    la = LexiconAffect()
    pred_probe, pred_lex, truth = [], [], []
    for i in te:
        pred_probe.append(max(-1.0, min(1.0, predict(i))))
        aff = la.score(data[i][0])
        pred_lex.append(aff[0] if aff else 0.0)
        truth.append(ys[i])

    # 标注粒度（决定 r 的天花板，必须如实报告）
    grains = sorted({round(t, 1) for t in truth})

    r_probe = pearson(pred_probe, truth)
    r_lex = pearson(pred_lex, truth)
    mae_probe = sum(abs(p - t) for p, t in zip(pred_probe, truth)) / len(te)
    mae_lex = sum(abs(p - t) for p, t in zip(pred_lex, truth)) / len(te)
    print()
    print(f"测试集（{len(te)} 句，基准 = 3B 标注；标注取值粒度 {grains[:8]}）")
    print(f"  线性探针（对偶岭回归 λ={LAM}）：r={r_probe:+.3f}  MAE={mae_probe:.3f}")
    print(f"  词典头　　　　　　　　　　　：r={r_lex:+.3f}  MAE={mae_lex:.3f}")
    print()

    if r_probe >= 0.6 and r_probe > r_lex + 0.05:
        print("→ 探针过线。（本实现不落盘 —— 主成分法才有可存权重，"
              "对偶解存 α 向量也行，但当前词典头够用，先不接。）")
    else:
        print("→ 探针没过线。结论（两条都要说）：")
        print(f"   ① 样本量 {len(tr)}，对偶解已消除'维度>>样本'的欠采样借口 ——")
        print("      nomic 嵌入空间里效价信息**线性不可恢复**（或信号弱到没用）；")
        print("   ② 3B 标注员输出粒度粗（多为整数档），r 的天花板本来就低 ——")
        print("      所以更准的说法是：**便宜路径都探不出比词典更好的效价**，")
        print("      真路只剩 §7.3 可训练 head 挂 hidden state（torch，器官侧）。")


if __name__ == "__main__":
    main()
