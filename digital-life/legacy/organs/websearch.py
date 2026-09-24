"""网络搜索器官 —— 把"外网上怎么说"接成一个可拔掉的能力。（公理 7）

纯标准库：urllib + re + html.parser 的正则用法，零第三方依赖。
⚠️ 拔掉测试在这里的形态：**断网 = 这个器官哑了**，内核照活 ——
   失败记进 fails 账，§18.2 会自动把失手器官排到队尾，不需要任何特殊分支。

═══════════════════════════════════════════════════════════════════
  它和 llm 器官的本质区别：**报得出出处**
═══════════════════════════════════════════════════════════════════

    llm  → "一个来源给的一个说法"，来源是个黑盒
    web  → "网上某处是这么说的"，**带 URL**（§19 报出处的加分项）

但两者同为 `exact=False`：网上说的也只是"一个说法"，不是事实。
要不要信，照旧走可靠度账本 + §22 判断那套现成的机器 —— 本章不新增任何信任机制。

═══════════════════════════════════════════════════════════════════
  搜索源与配置（key 绝不写死在代码里）
═══════════════════════════════════════════════════════════════════

    bing     默认。免费、无 key，解析 cn.bing.com 结果页（实测 ~0.3s）。
    tavily   Tavily API。key 来源：配置文件 → 环境变量 TAVILY_API_KEY。
    bocha    博查 API。key 来源：配置文件 → 环境变量 BOCHA_API_KEY。

配置文件：organs/websearch.json，形如 {"provider": "tavily", "api_key": "..."}
"""
from __future__ import annotations

import html as _html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

# 问句尾巴 —— 剥掉再拿去搜，搜索质量天差地别
#   「光合作用是什么」→ 搜"光合作用"；整句丢给 Bing 会只搜出"光"
_TAILS = ("是什么意思", "是怎么回事", "是怎么回事?", "是什么", "为什么", "是多少",
          "怎么办", "怎么算", "是多少?", "什么意思", "有哪些", "怎么", "多少",
          "为什么呀", "吗", "呢", "？", "?")


def clean_query(q: str) -> str:
    """剥掉问句尾巴，留下实词。搜索引擎不认识问号，只认识关键词。"""
    t = (q or "").strip()
    for tail in _TAILS:
        if t.endswith(tail) and len(t) > len(tail) + 1:
            t = t[:-len(tail)].strip()
            break
    return t


class WebSearch:
    """一个**可拔掉**的搜索接口。契约与 LMStudio 一致：
    失败不抛异常，返回 {ok: False, err: ...}；成功带 ms 记账。"""

    def __init__(self, provider: str | None = None, api_key: str | None = None,
                 timeout: float = 8.0):
        cfg = self._config()
        self.provider = provider or cfg.get("provider") or "bing"
        self.api_key = (api_key or cfg.get("api_key")
                        or os.environ.get("TAVILY_API_KEY")
                        or os.environ.get("BOCHA_API_KEY"))
        self.timeout = timeout
        self.calls = 0
        self.fails = 0
        self.total_ms = 0
        self._probe_cache: tuple[float, bool] = (0.0, False)

    @staticmethod
    def _config() -> dict:
        p = Path(__file__).parent / "websearch.json"
        try:
            if p.exists():
                return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    # ---------------- 探测 ----------------
    def available(self, timeout: float | None = None) -> bool:
        """搜一个最便宜的词探路。结果缓存 5 分钟 —— 别每 tick 都打网络。"""
        now = time.time()
        ts, ok = self._probe_cache
        if now - ts < 300.0:
            return ok
        r = self.search("天气", timeout=timeout or 6.0)
        ok = bool(r.get("ok"))
        self._probe_cache = (now, ok)
        return ok

    # ---------------- 主入口 ----------------
    def search(self, query: str, timeout: float | None = None) -> dict:
        q = clean_query(query) or (query or "").strip()
        if not q:
            return {"ok": False, "err": "空问题"}
        to = timeout or self.timeout
        self.calls += 1
        t0 = time.perf_counter()
        try:
            if self.provider == "bing":
                results = self._bing(q, to)
            elif self.provider == "tavily":
                results = self._tavily(q, to)
            elif self.provider == "bocha":
                results = self._bocha(q, to)
            else:
                results = []
        except Exception as exc:                     # 断网/超时/反爬 —— 都不抛
            self.fails += 1
            ms = self._ms(t0)
            return {"ok": False, "err": f"{type(exc).__name__}: {exc}", "ms": ms}
        ms = self._ms(t0)
        if not results:
            self.fails += 1
            return {"ok": False, "err": f"{self.provider} 没搜到结果", "ms": ms}
        return {"ok": True, "results": results, "provider": self.provider,
                "query": q, "ms": ms}

    # ---------------- 各源 ----------------
    def _bing(self, q: str, timeout: float) -> list[dict]:
        url = ("https://cn.bing.com/search?q="
               + urllib.parse.quote(q) + "&count=10&setlang=zh-hans")
        req = urllib.request.Request(url, headers=_UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            page = r.read().decode("utf-8", "replace")
        out = []
        for b in re.findall(r'<li class="b_algo".*?</li>', page, re.S):
            m = re.search(r'<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a></h2>',
                          b, re.S)
            if not m:
                continue
            s = re.search(r'<p[^>]*>(.*?)</p>', b, re.S)
            out.append({
                "title": _html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(),
                "url": m.group(1),
                "snippet": _html.unescape(
                    re.sub(r"<[^>]+>", "", s.group(1))).strip() if s else "",
            })
            if len(out) >= 5:
                break
        return out

    def _tavily(self, q: str, timeout: float) -> list[dict]:
        if not self.api_key:
            raise RuntimeError("tavily 需要 api_key（websearch.json 或 TAVILY_API_KEY）")
        req = urllib.request.Request(
            "https://api.tavily.com/search",
            data=json.dumps({"api_key": self.api_key, "query": q,
                             "max_results": 5}).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        return [{"title": d.get("title", ""), "url": d.get("url", ""),
                 "snippet": d.get("content", "")[:200]}
                for d in data.get("results", [])]

    def _bocha(self, q: str, timeout: float) -> list[dict]:
        if not self.api_key:
            raise RuntimeError("bocha 需要 api_key（websearch.json 或 BOCHA_API_KEY）")
        req = urllib.request.Request(
            "https://api.bochaai.com/v1/web-search",
            data=json.dumps({"query": q, "count": 5, "summary": True}).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        pages = (data.get("data") or {}).get("webPages") or {}
        return [{"title": d.get("name", ""), "url": d.get("url", ""),
                 "snippet": (d.get("summary") or d.get("snippet", ""))[:200]}
                for d in pages.get("value", [])]

    def _ms(self, t0: float) -> int:
        ms = int((time.perf_counter() - t0) * 1000)
        self.total_ms += ms
        return ms

    def summary(self) -> str:
        return (f"WebSearch [{self.provider}] 被问={self.calls} "
                f"失败={self.fails} 共耗时={self.total_ms}ms")


# ═══════════════════ 把搜索接成器官 ═══════════════════

def make_search_tool(ws: WebSearch, name: str = "web",
                     triggers: tuple[str, ...] = ("泛泛交谈", "纪年事件"),
                     cost_ms: int = 2000):
    """把 `WebSearch` 包成可注册的 `Tool`。

    ⚠️ `exact=False`：网上说的也只是"一个来源的一个说法"（§19）。
    但答案**带出处** —— 这是它和 llm 器官唯一的一句差别，
    也是 §19 三档清晰度里"引经据典"那一档的原料。

    `cost_ms=2000` 刻意排在本地 llm（800ms）后面：
    本地能给的先说本地的，本地给不了才上网 —— 成本阶梯是真的。
    """
    from organs.toolbox import Tool

    def fn(args: dict) -> dict:
        q = str(args.get("query", "")).strip()
        if not q:
            return {"ok": False, "err": "空问题"}
        r = ws.search(q)
        if not r.get("ok"):
            return {"ok": False, "err": r.get("err", "搜索没回来")}
        rows = r["results"][:3]
        if not rows:
            return {"ok": False, "err": "没有可说的结果"}
        host = urllib.parse.urlparse(rows[0]["url"]).netloc or "未知站点"
        body = "；".join(
            f"{row['title']}——{row['snippet'][:60]}" for row in rows if row["snippet"])
        value = f"{body}（来源：{host}）"
        return {"ok": True, "value": value,
                "shown": f"网上说：{value[:100]}…"}

    return Tool(name=name, capability="上网查大家都怎么说（带出处）",
                triggers=triggers, cost_ms=cost_ms, fn=fn, exact=False)
