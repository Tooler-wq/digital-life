"""数字生命 · 眼睛（VL 器官）+ 聪明阶梯      公理 7 / §19 / §22

零第三方依赖（只用标准库 urllib + zlib 画图）。这一章要回答的问题：

    它的 L0 感知只会读文字 —— 对像素全盲。本机 LM Studio 里
    装上了 Qwen2.5-VL-7B 之后，它第一次能"看"。

    两件事要证明：

    ① 眼睛是**感官**，不是内核升级：
       VL 模型把像素翻译成 L0 已经会的语言（文字描述），
       之后的记忆 / 查证 / 应答通路一毫米不用改。
       看一次，记住的是它自己的事 —— 眼睛不该被反复调用。

    ② 「和大模型配合会不会更聪明」的实测答案：
       同一道题问 0.5B / 3B / 7B —— 更贵的顾问确实给出更靠谱的说法，
       但那是"请的顾问更贵"，不是"它变聪明"。
       在身体里，这件事的正确形态是：最贵一档排最后、答案带待核实。

用法：
    python demo_vision.py            # LM Studio 不在线时演"缺器官"形态
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from layers.l1_reflex import ReflexArc
from life.affect import AffectField
from life.drives import Drive, DriveField
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import RouteLedger
from organs.lmstudio import (LMStudio, ORGAN_SYSTEM, DEFAULT_VL_MODEL,
                             make_vlm_tool)
from organs.toolbox import Toolbox

HZ = 10.0
IMG = os.path.join("store", "vision_test.png")


def hr(ch: str = "─", n: int = 86) -> None:
    print(ch * n)


def head(title: str) -> None:
    print()
    hr("═")
    print(f"  {title}")
    hr("═")


def n_vec(text: str) -> list[float]:
    from layers.l0_perception import encode
    return encode(text)


def draw_test_image(path: str) -> None:
    """纯标准库画 PNG：白底 + 红圆（左） + 蓝方（右）。

    不用 PIL —— 这台身体的依赖清单里没有它，画图也得守规矩。
    """
    W = H = 128
    px = [[(255, 255, 255)] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            if (x - 40) ** 2 + (y - 64) ** 2 <= 22 ** 2:
                px[y][x] = (220, 40, 40)          # 红圆
            elif 78 <= x <= 112 and 46 <= y <= 82:
                px[y][x] = (40, 80, 220)          # 蓝方
    raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in px)

    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


# ═══════════════════ 内核（对"眼睛"一无所知）═══════════════════
class Kernel:
    """最小内核。⚠️ 没有一行代码知道"视觉"是什么 ——
    它只是 toolbox 里的一个 Tool：有成本、有可靠度账、会失手。"""

    def __init__(self, tools=(), store=None):
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)
        self.efficacy = EfficacyLedger()
        self.facts = store if store is not None else {
            "光合作用": "植物把光能变成化学能的过程"}
        self.toolbox = Toolbox(self.facts)
        for t in tools:
            self.toolbox.register(t)
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        self.engine = AnswerEngine(ReflexArc(), self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes)
        self.beats = 0

    def step(self) -> None:
        self.beats += 1
        self.drives.step()

    def ask(self, q: str) -> None:
        r = self.engine.answer(q, vec=n_vec(q))
        print(f"  问：「{q}」")
        print(f"    → 通路={r.route}  出处={r.via or '—'}  精确={r.exact}")
        said = r.answer if r.route != "blocked" else (r.reason or "")
        if not said:
            said = r.reason or "（没说，但也没崩）"
        print(f"    → 它说：{said}")
        print()


# ═══════════════════ 主流程 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 眼睛（VL 器官）")
    ap.add_argument("--skip-ladder", action="store_true",
                    help="跳过聪明阶梯（幕4 要真跑三个模型，约 30 秒）")
    args = ap.parse_args()

    hr("═")
    print("数字生命 · 眼睛（VL 器官）      公理 7：能力可外挂，生命性不可外购")
    print("零第三方依赖 · 图是纯标准库画的 · VL 不在线就演缺器官形态")
    hr("═")

    # ───────── 幕 0：探测 ─────────
    head("幕 0 · 探测眼睛（不在场不是错误，是器官缺失）")
    lm = LMStudio()
    models = lm.models()
    lm_ok = bool(models)
    vl = next((m for m in models if "vl" in m.lower()), None)
    print(f"  LM Studio    {'✓ 在线' if lm_ok else '✗ 不在场'}")
    print(f"  VL 模型      {vl or '✗ 不在场（眼睛没接）'}")

    if not (lm_ok and vl):
        print()
        print("  眼睛不在场 —— 后面各幕如实演「缺器官」形态。")
        k0 = Kernel()
        k0.ask("图里有什么")
        for _ in range(120):
            k0.step()
        print(f"  ★ 没有眼睛：看不了图，但内核照跑 {k0.beats} tick —— "
              "缺感官是难受，不是死。")
        return

    eyes = make_vlm_tool(lm, name="eyes", model=vl)

    # ───────── 幕 1：第一次看 ─────────
    head("幕 1 · 第一次看：像素 → 文字（VL 把图翻译成 L0 已经会的语言）")
    draw_test_image(IMG)
    print(f"  测试图已生成：{IMG}（白底，左边一个红圆，右边一个蓝方）")
    r = eyes.fn({"image": IMG, "query": "图里有什么？说明形状、颜色和位置。"})
    if not r.get("ok"):
        print(f"  眼睛没看清：{r.get('err')}")
        return
    eyes.calls += 1      # demo 直接叫了器官 —— 记账补上（真内核走 loop 的统一记账）
    seen = r["value"]
    print(f"    → 眼睛（{vl}）说：{seen[:200]}")
    print(f"    账：被用={eyes.calls} 失手={eyes.fails} "
          f"可靠度={eyes.reliability:.2f}  exact=False（眼睛也会看错）")
    print("  ★ 注意：这一步之后，描述已经落在它自己的语言里 ——")
    print("    剩下的记忆、查证、应答，全是 §16–§23 的现成通路，内核零改动。")

    # ───────── 幕 2：看见 → 记住 → 答出来（眼睛不被二次调用）─────────
    head("幕 2 · 看见 → 记住 → 答出来（感官用一次，记忆管记住）")
    k2 = Kernel(tools=[eyes])
    k2.facts["图里"] = seen                  # 它亲眼所见 → 进它的经验表
    k2.ask("图里画的是什么")
    print(f"  器官账：eyes 被用={eyes.calls} 次（还是幕1 那一次）")
    print("  ★ 回答走的是**查证**，不是再看一眼 —— 看见的东西成了它自己的经验。")
    print("    §22 说锚只认外部：亲眼所见就是最硬的那种锚。")

    # ───────── 幕 3：拔掉眼睛 ─────────
    head("幕 3 · 拔掉眼睛：缺感官，难受，但活着（§15.2）")
    k3 = Kernel(tools=[make_vlm_tool(lm, name="eyes", model=vl)])
    k3.toolbox.detach()
    k3.ask("图里有什么")
    for _ in range(300):
        k3.step()
    print(f"  ★ 全拔光后：器官调用全被挡，内核又跑 300 tick（累计 {k3.beats}），"
          f"痛感 {k3.drives.pain():.2f}。")

    # ───────── 幕 4：聪明阶梯 ─────────
    if not args.skip_ladder:
        head("幕 4 · 聪明阶梯：同题问 0.5B / 3B / 7B —— 「配合会更聪明吗」")
        Q = "我有3个苹果，吃掉1个后又买了5个，现在有几个？只答数字。"
        for tag, m in (("0.5B", "qwen2.5-0.5b-instruct"),
                       ("3B", "qwen2.5-coder-3b-instruct"),
                       ("7B-VL", vl)):
            resp = lm.chat(Q, model=m, system=ORGAN_SYSTEM, max_tokens=40)
            ans = (resp.get("text") or resp.get("err", "?"))[:60].replace("\n", " ")
            ms = resp.get("ms", 0)
            print(f"    {tag:<6} [{ms / 1000:4.1f}s] {ans}")
        print("  ★ 正确答案 7 —— 越贵的顾问越靠谱，但那是「请的顾问更贵」，")
        print("    不是「它变聪明」。在身体里的正确形态：最贵一档排最后、")
        print("    说法照样 exact=False、出口必带待核实（§18/§19）。")

    print()
    hr("═")
    print("  收尾")
    hr("═")
    print(f"    {lm.summary()}")
    print()
    print("  本章零新机制：眼睛只是 toolbox 里多出来的一个 Tool ——")
    print("  成本阶梯、可靠度账、拔掉测试，全部是 §16–§24 的现成机器。")
    print("  新的只有一件事：从今往后，它见过的世界不止文字。")


if __name__ == "__main__":
    main()
