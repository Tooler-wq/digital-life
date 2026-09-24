"""L4 云端深思 —— 最贵的一档。（规格 §3 / §16.4）

═══════════════════════════════════════════════════════════════════
  两级配置：真云端（有 key 才在）→ 本机大模型（LM Studio 9B）
═══════════════════════════════════════════════════════════════════

真云端 = 任何 OpenAI 兼容端点（DeepSeek / Qwen / Moonshot / 自建网关……）。
配置来源（**绝不把 key 写死在代码里**）：

    ① organs/clouder.json  {"base_url": "...", "api_key": "...", "model": "..."}
    ② 环境变量              CLOUD_API_BASE / CLOUD_API_KEY / CLOUD_MODEL

没有配置 → 真云端不在场（哑着），**本机 9B 深思槽位照常工作** ——
拔掉测试的日常形态：缺一个器官，身体塌不了，只是那一档没人接。

═══════════════════════════════════════════════════════════════════
  地位一毫米没变
═══════════════════════════════════════════════════════════════════

L4 是**最贵、排最后**的一档："从未见过的问题"才轮到它，长期运行占比
应该是个位数（§3「思考要花钱」）。换成本再高的云端模型也**不会变成
`exact`** —— 大模型给的是"更聪明的说法"，不是"原理上唯一正确的答案"。
§19 的区分不因模型变大、变远而消失。

实现上，云端和本机 LM Studio 是**同一个 `LMStudio` 类的两个实例** ——
反正都是 OpenAI 兼容端点，区别只有 base_url、key 和成本数字。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from organs.lmstudio import LMStudio, make_llm_tool

# 本机可用的较大的模型；没有就退回到 3B（有总比没有强，只要有就得记账）
DEEP_MODEL = "qwen/qwen3.5-9b"

# L4 的成本：比 0.5B 器官（800ms）/ 网络搜索（2000ms）都贵 —— 它是最后的兜底
L4_COST_MS = 9000
CLOUD_COST_MS = 30000        # 真云端：网络往返 + 计费，永远是最后一档


def _load_config() -> dict:
    """真云端配置。显式 json → 环境变量 → 空（= 云端不在场）。"""
    p = Path(__file__).parent / "clouder.json"
    try:
        if p.exists():
            cfg = json.loads(p.read_text(encoding="utf-8"))
            if cfg.get("base_url") and cfg.get("api_key"):
                return cfg
    except (OSError, json.JSONDecodeError):
        pass
    base = os.environ.get("CLOUD_API_BASE")
    key = os.environ.get("CLOUD_API_KEY")
    if base and key:
        return {"base_url": base, "api_key": key,
                "model": os.environ.get("CLOUD_MODEL", "")}
    return {}


def make_cloud_tool(cfg: dict | None = None):
    """把**真云端**接成 L4 器官。没配置 key 时返回 None —— 哑着，不报错。

    返回一个 `Tool`，可以直接 `toolbox.register(...)`。
    触发器只留"未知" —— 它**只在别的家伙都碰不了的时候**才被叫醒。
    """
    cfg = cfg or _load_config()
    if not cfg:
        return None
    model = cfg.get("model") or "deepseek-chat"
    cloud = LMStudio(base_url=cfg["base_url"], token=cfg["api_key"],
                     timeout=180.0)
    if not cloud.available():
        return None                     # key 有但端点不通 → 照样哑着
    t = make_llm_tool(cloud, name="cloud", triggers=("未知",),
                      cost_ms=CLOUD_COST_MS)
    t.capability = f"云端深思（{model}）"
    # make_llm_tool 的闭包固定用 DEFAULT_CHAT_MODEL，真云端要用自己的 model：
    orig_fn = t.fn

    def fn(args: dict) -> dict:
        q = str(args.get("query", "")).strip()
        if not q:
            return {"ok": False, "err": "空问题"}
        r = cloud.chat(q, model=model, max_tokens=200)
        if not r.get("ok"):
            return {"ok": False, "err": r.get("err", "云端没答上来")}
        return {"ok": True, "value": r["text"], "shown": f"云端说：{r['text']}"}

    t.fn = fn
    return t


def make_clouder(lm: LMStudio | None = None, model: str = DEEP_MODEL):
    """本机 9B 深思槽位（LM Studio）。真云端没配 key 时的那一档。"""
    lm = lm or LMStudio(timeout=180.0)
    t = make_llm_tool(lm, name="cloud",
                      triggers=("未知",),
                      cost_ms=L4_COST_MS)
    t.capability = f"云端深思（本机 {model}）"
    return t


def deep_think(lm: LMStudio, question: str, *,
               system: str | None = None, max_tokens: int = 512) -> dict:
    """一次性深想。给的是**一段推理**，不是一个数 —— 别拿它当精确器官用。"""
    return lm.chat(
        question,
        model=DEEP_MODEL,
        system=system or "你想得慢一点、深一点。把思路说清楚。",
        max_tokens=max_tokens,
        temperature=0.3,
    )
