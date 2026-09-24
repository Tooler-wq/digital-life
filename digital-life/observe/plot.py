# -*- coding: utf-8 -*-
"""画它 —— 自包含 HTML + 内联 SVG。

总纲 §20 两条纪律，都在这里落地：

    **不画假曲线**   值 0 ≠ 没数据源。**没数据的系列画一句灰字，不出线。**
    自包含          单文件 HTML，内联 SVG 与 CSS，**不引任何外部脚本**

★ 只读：它只吃 `observe/read.py` 给的数，不碰个体的账，也不改它的轨迹。

⚠️ 为什么不用 chart.js（或者任何画图库）：
    一个观测仪如果把"没有数据"画成"值等于 0"，它就在**编造事实**。
    自包含的内联 SVG 让这条纪律可以直接看出来 —— 图上要么有线，要么写着「无数据源」。
"""

from __future__ import annotations

W, H = 560, 96

# (键, 标题, 颜色)
SERIES = [
    ("pain", "累计疼", "#c1121f"),
    ("drive", "驱力水平", "#2a9d8f"),
    ("grudge", "过程疼（改没改）", "#9d0208"),
    ("reflex", "反射条数（熟了的规则）", "#6a4c93"),
    ("live", "活跃个案", "#457b9d"),
    ("archived", "归档个案", "#8d99ae"),
    ("meta", "元经验（它的话）", "#e07a5f"),
    ("digested", "消化掉的", "#5f0f40"),
    ("fast", "直出占比（没想就做）", "#3a5a40"),
    ("think", "想过（累计）", "#bc6c25"),
    ("punches", "被打脸", "#a4133c"),
    ("chars", "字池（世界在长）", "#9c6644"),
    ("words_space", "词空间", "#7f5539"),
    ("said", "开过几次口", "#0077b6"),
    ("asked", "问过几次器官", "#023e8a"),
    ("blocked", "锚拦下的脏数据", "#e63946"),
    ("used", "信过的说法", "#2b9348"),
    ("mouth", "嘴被调用", "#d00000"),
]


def _points(rows: list[dict], key: str):
    pts = [(r["t"], r.get(key)) for r in rows if r.get(key) is not None]
    return pts or None


def sparkline(rows: list[dict], key: str, title: str, color: str) -> str:
    pts = _points(rows, key)
    if pts is None:
        # ★★ 这就是「不画假曲线」：没数据源就明说，绝不出线
        return (f'<div class="nodata"><b>{title}</b>：无数据源'
                f'<span>（这一格不存在，不是 0）</span></div>')

    ts = [p[0] for p in pts]
    vs = [float(p[1]) for p in pts]
    t0, t1 = min(ts), max(ts)
    v0, v1 = min(vs), max(vs)
    span_t = max(1, t1 - t0)
    span_v = (v1 - v0) or 1.0

    def X(t: float) -> float:
        return 46 + (t - t0) / span_t * (W - 66)

    def Y(v: float) -> float:
        return H - 20 - (v - v0) / span_v * (H - 40)

    d = " ".join(f"{'M' if i == 0 else 'L'}{X(t):.1f},{Y(v):.1f}"
                 for i, (t, v) in enumerate(pts))
    last = f"{vs[-1]:,.4g}"
    return (
        f'<div class="chart"><div class="cap"><b style="color:{color}">{title}</b>'
        f'<span>{first_label(pts[0])} → {last}（末值）</span></div>'
        f'<svg viewBox="0 0 {W} {H}" width="100%" height="{H}" role="img">'
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#fbfbfb"/>'
        f'<line x1="46" y1="{H - 20}" x2="{W - 20}" y2="{H - 20}" stroke="#ddd"/>'
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"/>'
        f'<text x="44" y="14" font-size="10" fill="#888" text-anchor="end">{v1:,.3g}</text>'
        f'<text x="44" y="{H - 18}" font-size="10" fill="#888" text-anchor="end">{v0:,.3g}</text>'
        f'</svg></div>'
    )


def first_label(pair) -> str:
    return f"起点 {pair[1]:,.3g}"


def html_report(rows: list[dict], summary: dict, meta: dict, title: str) -> str:
    charts = "".join(sparkline(rows, k, t, c) for k, t, c in SERIES)
    nodata = sum(1 for k, _t, _c in SERIES if _points(rows, k) is None)

    def block(name: str, d: dict | None) -> str:
        if not d:
            return (f'<div class="nodata"><b>{name}</b>：无数据源'
                    f'<span>（这一格不存在，不是 0）</span></div>')
        items = "　".join(f"{k}: <b>{v}</b>" for k, v in d.items())
        return f'<div class="kv"><b>{name}</b>　{items}</div>'

    blocks = [
        block("活着", summary.get("life")),
        block("规则", summary.get("rules")),
        block("账本", summary.get("ledger")),
        block("说法", summary.get("claims")),
        block("器官", summary.get("organs")),
        block("世界", summary.get("word_pool")),
    ]

    return f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<title>{title}</title>
<style>
 body{{font:13px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
      margin:0;padding:22px;color:#222;background:#fff;max-width:640px}}
 h1{{font-size:17px;margin:0 0 4px}} .sub{{color:#777;margin-bottom:14px}}
 .chart{{margin:8px 0 2px}} .cap{{display:flex;justify-content:space-between;
        font-size:12px;color:#555;margin-bottom:2px}}
 .nodata{{color:#b0b0b0;background:#f7f7f7;border-left:3px solid #ddd;
          padding:6px 10px;margin:8px 0;font-size:12px}}
 .nodata span{{color:#bbb}} .kv{{padding:5px 0;border-bottom:1px dashed #eee}}
 hr{{border:0;border-top:1px solid #eee;margin:16px 0}}
</style></head><body>
<h1>{title}</h1>
<div class="sub">{meta.get('note','')}</div>
{''.join(blocks)}
<hr>
<h1>曲线（{len(rows)} 个采样点）</h1>
<div class="sub">★ {nodata} 项显示「无数据源」—— 那是**这一格不存在**，不是 0。
观测仪只读、不干涉；曲线逐点采，不是收尾挂终值。</div>
{charts}
</body></html>"""
