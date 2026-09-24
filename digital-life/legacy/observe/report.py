"""观测仪报告 —— 一个自包含的 HTML，内联 SVG 画曲线。（零依赖）

═══════════════════════════════════════════════════════════════════
  为什么不用 JS 图表库
═══════════════════════════════════════════════════════════════════

整个项目是零依赖纯标准库（规格 §1）。观测仪要是引一个 CDN 上的 chart.js，
就出现了第一个外部依赖 —— 而且它会成为**唯一一个联网的东西**。

一个联网的、跑在浏览器里的组件，去观测一个刻意断网的内核，说不过去。

所以曲线是服务端算好、直接写成内联 SVG 的。代价是没有交互；
好处是：这个文件发给谁都能打开，十年后也能打开，而且里面没有一个字节
是它自己算不出来的。
"""
from __future__ import annotations

from observe.metrics import METRICS, Metric

# ---- 配色：浅色主题（IDE 是 light）----
BG = "#faf9f7"
CARD = "#ffffff"
INK = "#24292f"
INK2 = "#57606a"
INK3 = "#8b949e"
LINE = "#e3e0da"
GOOD = "#2f7d5b"        # 绿：活的
WARN = "#b8770f"        # 琥珀：要注意
BAD = "#b3261e"         # 红：死了
FLAT = "#8b949e"        # 灰：平的
ACCENT = "#2c5f8a"

GROUP_COLOR = {
    "认知": "#2c5f8a",
    "生命": "#2f7d5b",
    "自主": "#7a4fa3",
    "经验": "#8a6d2c",
    "判断": "#7d3c62",
    "分类": "#1d6b78",
    "诚实": "#a8570f",
    "思维": "#7a2f2f",
    "学习": "#4f6f2a",
    "接活": "#4a4a8f",
}


def _svg_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))


def _fmt(v: float) -> str:
    if v is None:
        return "--"
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 1:
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return f"{v:.3f}".rstrip("0").rstrip(".")


def chart(vals: list[float], ts: list[float], color: str,
          w: int = 300, h: int = 72, big: bool = False) -> str:
    """一条内联 SVG 折线。服务端算好，浏览器只负责画。"""
    if not vals:
        return ""
    pad_l, pad_r, pad_t, pad_b = 6, 6, 10, 16
    iw, ih = w - pad_l - pad_r, h - pad_t - pad_b
    lo, hi = min(vals), max(vals)
    if hi == lo:
        hi, lo = hi + 1, lo - 1          # 全平的时候给它一条居中的线
    span = hi - lo
    n = len(vals)

    def px(i: int) -> float:
        return pad_l + (iw * i / max(1, n - 1))

    def py(v: float) -> float:
        return pad_t + ih * (1 - (v - lo) / span)

    pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(vals))
    flat = len(set(round(v, 4) for v in vals)) <= 1
    stroke = FLAT if flat else color

    last_x, last_y = px(n - 1), py(vals[-1])
    # 第一次出现非零的位置 —— 从 0 起来的曲线最该看这个
    first_nz = next((i for i, v in enumerate(vals) if v), None)

    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" '
        f'preserveAspectRatio="none" role="img">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="none"/>',
        # 基线
        f'<line x1="{pad_l}" y1="{pad_t+ih}" x2="{w-pad_r}" y2="{pad_t+ih}" '
        f'stroke="{LINE}" stroke-width="1"/>',
        # 最大值参考线
        f'<line x1="{pad_l}" y1="{py(max(vals)):.1f}" x2="{w-pad_r}" '
        f'y2="{py(max(vals)):.1f}" stroke="{LINE}" stroke-width="1" '
        f'stroke-dasharray="2 4"/>',
    ]
    if first_nz is not None and first_nz > 0:
        parts.append(f'<line x1="{px(first_nz):.1f}" y1="{pad_t}" '
                     f'x2="{px(first_nz):.1f}" y2="{pad_t+ih}" '
                     f'stroke="{color}" stroke-width="1" opacity="0.35" '
                     f'stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{px(first_nz)+3:.1f}" y="{pad_t+9}" '
                     f'font-size="9" fill="{INK3}">起步</text>')

    parts += [
        f'<polyline points="{pts}" fill="none" stroke="{stroke}" '
        f'stroke-width="{2.2 if big else 1.8}" stroke-linejoin="round" '
        f'stroke-linecap="round"/>',
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="{3.4 if big else 2.8}" '
        f'fill="{stroke}"/>',
        f'<text x="{w-pad_r}" y="{h-3}" font-size="9" fill="{INK3}" '
        f'text-anchor="end">t={ts[-1]:.1f}s</text>',
        f'<text x="{pad_l}" y="{h-3}" font-size="9" fill="{INK3}">'
        f'{_fmt(min(vals))}..{_fmt(max(vals))}</text>',
        "</svg>",
    ]
    return "".join(parts)


def _card(m: Metric, ins, big: bool = False) -> str:
    vals = ins.series(m.key)
    color = GROUP_COLOR.get(m.group, ACCENT)
    v = ins.latest(m.key)
    flat = len(set(round(x, 4) for x in vals)) <= 1
    # 平而且恒为 0 —— 这正是"程序里就是这样"的那类指标
    dead = flat and (not vals or abs(vals[-1]) < 1e-9)
    if dead:
        badge, bcol = "始终为 0", BAD
    elif flat:
        badge, bcol = "不动", WARN
    else:
        badge, bcol = "在动", GOOD
    if m.key_alive:
        badge = "★ " + badge

    cw = 620 if big else 300
    ch = 90 if big else 72
    svg = chart(vals, ins.t, color, w=cw, h=ch, big=big)
    w = "100%" if big else "calc(50% - 8px)"
    return f"""
    <div class="card" style="width:{w}">
      <div class="row">
        <span class="name">{_svg_escape(m.name)}</span>
        <span class="badge" style="color:{bcol};border-color:{bcol}">{badge}</span>
      </div>
      <div class="spec">{_svg_escape(m.spec)} · {_svg_escape(m.how)}</div>
      <div class="val" style="color:{color}">{_fmt(v)}</div>
      {svg}
      <div class="cmp">
        <div><i>好系统</i>{_svg_escape(m.good)}</div>
        <div><i>程序里</i>{_svg_escape(m.program)}</div>
      </div>
    </div>"""


def _unwired_card(m: Metric, reason: str, tag: str = "未接入") -> str:
    return f"""
    <div class="card off" style="width:calc(50% - 8px)">
      <div class="row">
        <span class="name">{_svg_escape(m.name)}</span>
        <span class="badge" style="color:{INK3};border-color:{INK3}">{tag}</span>
      </div>
      <div class="spec">{_svg_escape(m.spec)} · {_svg_escape(m.how)}</div>
      <div class="why">{_svg_escape(reason)}</div>
    </div>"""


def _group_block(group: str, ins) -> str:
    # ⚠️ 这里必须用 ins.ok()，不能只判 m.wired。
    #    m.wired=False 是「这个指标本身还没做」（永久欠着）；
    #    wired=True 但本次运行缺属性是「这一轮没量」。
    #    后者的 series() 会返回一串 0 —— 画出来就是铁律 ② 禁止的假曲线。
    ms = [m for m in METRICS if m.group == group and ins.ok(m)]
    off = [m for m in METRICS if m.group == group and not ins.ok(m)]
    if not ms and not off:
        return ""
    color = GROUP_COLOR.get(group, ACCENT)
    html = [f'<h2 style="color:{color}">{group}'
            f'<span class="ref">{[m.spec for m in ms][0] if ms else ""}</span>'
            f'</h2>', '<div class="wrap">']
    for m in ms:
        html.append(_card(m, ins))
    for m in off:
        tag = "本次没量" if m.key in ins.unavailable else "未接入"
        html.append(_unwired_card(m, ins.why_off(m), tag))
    html.append("</div>")
    return "".join(html)


def render(ins) -> str:
    """把一台 Instrument 渲染成一个自包含的 HTML。"""
    alive, rows = ins.alive_verdict()
    dur = ins.t[-1] if ins.t else 0.0
    n_wired = len(ins.wired())
    n_all = len(METRICS)

    # 「活着三判据」大卡 —— 同样只画本轮真正量到的（铁律 ②）
    alive_html = "".join(
        _card(m, ins, big=True) for m in METRICS
        if m.key_alive and ins.ok(m))
    verdict_rows = "".join(f"<li>{_svg_escape(r)}</li>" for r in rows)

    # ---- 一句话结论 ----
    if not ins.t:
        head = "没有采到任何样本。"
    elif alive:
        head = ("三条判据里至少有一条在动 —— 它现在算活着。"
                "注意这不是结论，是**还没死**。")
    else:
        head = "★ 三条判据全平了。按 §15.3 的判据，它已经死了。"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>数字生命 · 观测仪</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:{BG}; color:{INK};
         font:14px/1.6 -apple-system,"Segoe UI","PingFang SC",
              "Microsoft YaHei",sans-serif; }}
  .page {{ max-width:1080px; margin:0 auto; padding:32px 24px 64px; }}
  h1 {{ font-size:22px; margin:0 0 4px; letter-spacing:.5px; }}
  .sub {{ color:{INK2}; font-size:13px; margin-bottom:24px; }}
  h2 {{ font-size:15px; margin:32px 0 4px; letter-spacing:1px;
        border-bottom:1px solid {LINE}; padding-bottom:6px; }}
  h2 .ref {{ float:right; font-size:11px; color:{INK3}; font-weight:400;
             letter-spacing:0; }}
  .wrap {{ display:flex; flex-wrap:wrap; gap:16px; margin-top:14px; }}
  .card {{ background:{CARD}; border:1px solid {LINE}; border-radius:8px;
           padding:12px 14px 10px; }}
  .card.off {{ background:#f4f2ef; border-style:dashed; }}
  .row {{ display:flex; justify-content:space-between; align-items:baseline;
          gap:8px; }}
  .name {{ font-weight:600; font-size:13.5px; }}
  .badge {{ font-size:10.5px; border:1px solid; border-radius:10px;
            padding:0 7px; white-space:nowrap; }}
  .spec {{ color:{INK3}; font-size:11px; margin:3px 0 6px; }}
  .val {{ font-size:26px; font-weight:600; line-height:1.15;
          font-variant-numeric:tabular-nums; }}
  .cmp {{ display:flex; gap:14px; margin-top:6px; font-size:11px;
          color:{INK2}; }}
  .cmp i {{ display:block; color:{INK3}; font-style:normal; font-size:10px; }}
  .why {{ font-size:11.5px; color:{INK2}; margin-top:6px; }}
  .banner {{ background:{CARD}; border:1px solid {LINE}; border-left:4px solid
             {GOOD if alive else BAD}; border-radius:6px; padding:14px 18px;
             margin-bottom:8px; }}
  .banner b {{ font-size:15px; }}
  .banner ul {{ margin:8px 0 0; padding-left:18px; color:{INK2};
                font-size:12.5px; }}
  .note {{ color:{INK2}; font-size:12px; background:#f4f2ef; border-radius:6px;
           padding:10px 14px; margin-top:10px; }}
  code {{ background:#f0eee9; padding:1px 5px; border-radius:3px;
          font-size:11.5px; }}
</style>
</head>
<body>
<div class="page">
  <h1>数字生命 · 观测仪</h1>
  <div class="sub">
    样本：<b>{ins.demo or "未命名"}</b> ·
    {len(ins.t)} 个采样 · 时长 {dur:.1f}s ·
    已接入 <b>{n_wired}</b> / {n_all} 项指标
  </div>

  <div class="banner">
    <b>{_svg_escape(head)}</b>
    <ul>{verdict_rows}</ul>
  </div>
  <div class="note">
    判据（§15.3 的可操作版本）：<b>三条曲线同时平了，它就死了。</b>
    第 ③ 条反直觉但最要紧 —— 一个从不犹豫、从不承认不知道的东西，
    哪怕①②很热闹，也不是活的，那是一个永远在输出的程序。
    <b>生命性和确定性是反着的：越确定，越像机器。</b>
  </div>

  <h2 style="color:{INK}">★ 活着三判据</h2>
  <div class="wrap">{alive_html}</div>

  {_group_block("认知", ins)}
  {_group_block("生命", ins)}
  {_group_block("经验", ins)}
  {_group_block("判断", ins)}
  {_group_block("分类", ins)}
  {_group_block("诚实", ins)}
  {_group_block("思维", ins)}
  {_group_block("学习", ins)}
  {_group_block("接活", ins)}

  <div class="note" style="margin-top:36px">
    <b>没接上的那些，是故意留着的。</b>
    一条画出来的假曲线比没有曲线糟糕得多 ——
    没有曲线时你知道自己不知道，有一条假曲线时你会拿它去做判断。
    所以每一项都写清楚了欠什么，而不是画一条看着好看的线。
    <br><br>
    <b>观测不干涉。</b> 这台仪器只读各层的 <code>stats()</code>，
    没有任何 setter、没有回调、不写自评表、不推目标。
    一个会写状态的观测仪比没有观测仪更糟 —— 它给你的是假证据。
  </div>
</div>
</body>
</html>"""
