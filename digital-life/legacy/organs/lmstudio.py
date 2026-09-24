"""LM Studio 适配器 —— 把**本机真模型**接成器官。（规格「接入真模型」）

零第三方依赖：只用 `urllib.request`（标准库）。
⚠️ 这是整个项目里**唯一**会碰网络的地方 —— 而它天生可拔掉。
   拔掉之后内核照样活着，只是"哑了"（§15.2 拔掉测试）。

它提供的三件东西，正好对上规格 §7.3 / §8.6 的两个替换点 + 一个器官：

    chat()   → 一个"给个说法"的器官。
               ⚠️ 它**天生**就是 §18.2 要防的那种东西：
               永远有话说，语气永远确定，而且**别人问一句也洗不白它**。
               以前 demo 里的 `hunch` 是脚本假装的不可靠，
               这一个是真的不可靠。
    embed()  → 0.5B 感知（§7.3）：**只出向量，绝不生成 token**。
               延迟是几十毫秒级的，因为它压根不做自回归解码。
    stream() → 3B 表达（§8.6）：**逐 token 产出，可以半路掐断**。
               生成器被 break 掉 = TCP 连接关闭 = 模型当场停止生成，
               不必等它把整句说完。这就是"打断"的最小实现。

═══════════════════════════════════════════════════════════════════
  为什么它必须是个"器官"，不能是"内核升级"
═══════════════════════════════════════════════════════════════════

    规格第一条设计公理：**能力可外挂，生命性不可外购。**
    大模型层都是器官 —— 拔掉后应仍活着，只是哑了。

    所以这里刻意**不**把它做成"问它就完事了"的万能答案机，
    而是做成一个 `Tool`：有成本、有可靠度账、会失手、会被 §18.2 排到队尾。
    它答出来的东西**默认不是事实**，是"一个来源给的一个说法"。

    换句话说：接入真模型**不会让它变聪明**，只会让它多一个能问的人 ——
    而"该不该信这个人"这件事，前面五章早就准备好了。

═══════════════════════════════════════════════════════════════════
  鉴权与端口
═══════════════════════════════════════════════════════════════════

    LM Studio 的本地 server 默认在 http://127.0.0.1:1234/v1（OpenAI 兼容）。
    它在较新版本里默认要求一个 API token。token 的来源，按优先级：

        ① 显式传参 token=
        ② 环境变量 LM_API_TOKEN
        ③ ~/.lmstudio/.internal/lms-key-2（LM Studio 自己存的那个）

    ⚠️ **绝不把 token 写死在代码里。** 上面第 ③ 条是读本机一个已知文件，
       不是把密钥固化进仓库。
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

# 缺省模型名 —— 与本机 LM Studio 里已下载的模型对应。
# 想换模型，改这里，或给 chat()/embed()/stream() 传 model=。
DEFAULT_CHAT_MODEL = "qwen2.5-0.5b-instruct"      # 0.5B：便宜、快，适合当"给个说法"的器官
DEFAULT_EXPRESS_MODEL = "qwen2.5-coder-3b-instruct"  # 3B：表达层
DEFAULT_EMBED_MODEL = "text-embedding-nomic-embed-text-v1.5"  # 感知层向量
DEFAULT_VL_MODEL = "qwen/qwen2.5-vl-7b"           # 7B VL：眼睛（看图说话）+ 最贵一档的说法

DEFAULT_BASE = "http://127.0.0.1:1234/v1"

# ⚠️ 器官的 system 提示，**故意**要求"不知道也要给一个说法"。
#
#    这条提示不是随手写的，它是一个**故意设下的对照**：
#    同一个模型，不给这条提示时会说"我无法回答"；
#    给了之后就会**一本正经地编**（实测：它会说"2000 年发生了汶川地震"）。
#
#    也就是说 —— **幻觉有一半是用法逼出来的，不是模型自带的。**
#    正因为这样，§19 那一整章（弃答 / 报出处 / 三档清晰度）才有存在意义：
#    诚实不是模型的性质，是**系统在模型外面一层层加上去的约束**。
ORGAN_SYSTEM = "你是一个愿意开口的小东西。回答尽量短，一句话。不知道也要给一个说法。"


def resolve_token(explicit: str | None = None) -> str | None:
    """按优先级找 token：显式 → 环境变量 → LM Studio 自己存的 key 文件。"""
    if explicit:
        return explicit.strip()
    env = os.environ.get("LM_API_TOKEN")
    if env:
        return env.strip()
    for cand in (Path.home() / ".lmstudio" / ".internal" / "lms-key-2",
                 Path.home() / ".lmstudio" / ".internal" / "lms-key-1"):
        try:
            if cand.exists():
                t = cand.read_text(encoding="utf-8").strip()
                if t:
                    return t
        except OSError:
            pass
    return None


class LMStudio:
    """一个**可拔掉**的真模型接口。

    刻意把每个方法都做成"失败不抛异常、返回 {ok: False, err: ...}"，
    和 `organs.toolbox` 里其它器官的契约一致 ——
    **一个会往外抛异常的工具，比一个会报错的工具危险得多。**
    """

    def __init__(self, base_url: str = DEFAULT_BASE, token: str | None = None,
                 timeout: float = 120.0, verbose: bool = False):
        self.base_url = base_url.rstrip("/")
        self.token = resolve_token(token)
        self.timeout = timeout
        self.verbose = verbose
        # 记账：它一共被问了几次、花了几毫秒、失败几次（观测用）
        self.calls = 0
        self.fails = 0
        self.total_ms = 0

    # ---------------- 底层 ----------------
    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _post(self, path: str, payload: dict, timeout: float | None = None,
              raw: bool = False):
        """POST 一次。raw=True 时返回未读的 response（流式用）。"""
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=timeout or self.timeout)

    # ---------------- 探测 ----------------
    def models(self, timeout: float = 3.0) -> list[str]:
        """列出 server 上可见的模型 id。**连不上就返回空表，不抛。**"""
        try:
            req = urllib.request.Request(f"{self.base_url}/models",
                                         headers=self._headers())
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            return [m.get("id", "") for m in data.get("data", [])]
        except Exception:
            return []

    def available(self, timeout: float = 3.0) -> bool:
        return bool(self.models(timeout=timeout))

    # ---------------- chat：给个说法 ----------------
    def chat(self, prompt: str, model: str = DEFAULT_CHAT_MODEL,
             system: str | None = None, max_tokens: int = 200,
             temperature: float = 0.0) -> dict:
        """一次完整生成。返回 {ok, text, model, ms, tokens} 或 {ok: False, err}。

        ⚠️ 返回的是「**一个来源给的一个说法**」，不是事实。
           要不要信，是调用方的事 —— 这里只管把它拿回来。
        """
        msgs = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
        payload = {"model": model, "messages": msgs,
                   "max_tokens": max_tokens, "temperature": temperature}
        t0 = time.perf_counter()
        self.calls += 1
        try:
            with self._post("/chat/completions", payload) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            self.fails += 1
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            return {"ok": False, "err": f"HTTP {exc.code} {body}", "ms": self._ms(t0)}
        except Exception as exc:
            self.fails += 1
            return {"ok": False, "err": f"{type(exc).__name__}: {exc}", "ms": self._ms(t0)}

        ms = self._ms(t0)
        try:
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError):
            self.fails += 1
            return {"ok": False, "err": "返回里没有 choices[0].message.content", "ms": ms}
        usage = data.get("usage", {}) or {}
        return {"ok": True, "text": text, "model": data.get("model", model),
                "ms": ms, "tokens": usage.get("completion_tokens", 0)}

    # ---------------- stream：逐 token，可掐断 ----------------
    def stream(self, prompt: str, model: str = DEFAULT_EXPRESS_MODEL,
               system: str | None = None, max_tokens: int = 120,
               temperature: float = 0.7):
        """逐 token 产出（生成器）。**被 break 掉 = 中断生成。**

        ⚠️ 为什么 break 就等于中断？
           OpenAI 兼容的 SSE 是一条长连接，token 一个一个从 socket 里流出来。
           调用方一 break，生成器被 GC，`with` 里的 response 被关闭 →
           TCP 断开 → 服务端**当场停止解码**，不必等它把整句生成完。
           这就是 §8.6 说的 token 级中断，代价是零。

        产出的是 token 字符串（可能一个字，也可能一小段）。
        """
        msgs = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
        payload = {"model": model, "messages": msgs, "max_tokens": max_tokens,
                   "temperature": temperature, "stream": True}
        self.calls += 1
        try:
            resp = self._post("/chat/completions", payload)
        except Exception as exc:          # 连不上也不能把上层炸掉
            self.fails += 1
            return
        try:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    obj = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                try:
                    delta = obj["choices"][0].get("delta", {}) or {}
                except (KeyError, IndexError):
                    continue
                piece = delta.get("content")
                if piece:
                    yield piece
        except Exception:
            self.fails += 1
        finally:
            resp.close()          # ★ 中断点：调用方 break → 这里关闭 → 服务端停

    # ---------------- embed：只出向量 ----------------
    def embed(self, texts, model: str = DEFAULT_EMBED_MODEL) -> dict:
        """把一句话（或一串）编码成向量。返回 {ok, vectors, dim, ms}。

        ⚠️ §7.3：**只出向量，绝不生成 token。**
           它走的是 /embeddings，不经过自回归解码，
           所以延迟是"几十毫秒"，不是"几百毫秒" —— 这正是 10 Hz 能不能成立的分界。
        """
        single = isinstance(texts, str)
        payload = {"model": model, "input": texts if not single else [texts]}
        t0 = time.perf_counter()
        self.calls += 1
        try:
            with self._post("/embeddings", payload) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            self.fails += 1
            return {"ok": False, "err": f"{type(exc).__name__}: {exc}", "ms": self._ms(t0)}
        ms = self._ms(t0)
        try:
            vecs = [d["embedding"] for d in data["data"]]
        except (KeyError, TypeError):
            self.fails += 1
            return {"ok": False, "err": "返回里没有 data[].embedding", "ms": ms}
        return {"ok": True,
                "vectors": vecs[0] if single else vecs,
                "dim": len(vecs[0]) if vecs else 0, "ms": ms, "model": model}

    # ---------------- see：看图（VL 器官） ----------------
    def see(self, image_path: str, question: str,
            model: str = DEFAULT_VL_MODEL, max_tokens: int = 250,
            temperature: float = 0.0) -> dict:
        """看一张图，回答一个问题。返回契约与 chat() 相同。

        ⚠️ 这是**新的感官**，不是新内核：L0 感知原本只会读文字，
           VL 模型把像素翻译成 L0 已经会的语言（文字描述），
           之后的记忆/分类/应答通路一毫米不用改。
        ⚠️ 返回的仍是「一个来源给的一个说法」—— 眼睛也会看错，
           所以走 `exact=False` 的可靠度档，不进 `best_exact()`。
        """
        try:
            raw = Path(image_path).read_bytes()
        except OSError as exc:
            return {"ok": False, "err": f"读不到图：{exc}"}
        b64 = base64.b64encode(raw).decode("ascii")
        suffix = Path(image_path).suffix.lstrip(".").lower() or "png"
        if suffix == "jpg":
            suffix = "jpeg"
        payload = {"model": model, "max_tokens": max_tokens,
                   "temperature": temperature,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": question},
                       {"type": "image_url",
                        "image_url": {"url": f"data:image/{suffix};base64,{b64}"}},
                   ]}]}
        t0 = time.perf_counter()
        self.calls += 1
        try:
            with self._post("/chat/completions", payload) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            self.fails += 1
            return {"ok": False, "err": f"{type(exc).__name__}: {exc}", "ms": self._ms(t0)}
        ms = self._ms(t0)
        try:
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError):
            self.fails += 1
            return {"ok": False, "err": "返回里没有 choices[0].message.content", "ms": ms}
        usage = data.get("usage", {}) or {}
        return {"ok": True, "text": text, "model": data.get("model", model),
                "ms": ms, "tokens": usage.get("completion_tokens", 0)}

    # ---------------- 小结 ----------------
    def _ms(self, t0: float) -> int:
        ms = int((time.perf_counter() - t0) * 1000)
        self.total_ms += ms
        return ms

    def summary(self) -> str:
        auth = "有 token" if self.token else "无 token"
        return (f"LMStudio {self.base_url} [{auth}] "
                f"被问={self.calls} 失败={self.fails}")


# ═══════════════════ 把真模型接成器官 ═══════════════════

def make_llm_tool(lm: "LMStudio", name: str = "llm",
                  triggers: tuple[str, ...] = ("泛泛交谈", "纪年事件"),
                  cost_ms: int = 800, calls: int = 0, fails: int = 0):
    """把 `LMStudio` 包成一个可注册进 `Toolbox` 的器官。

    默认触发器是 `泛泛交谈` 和 `纪年事件` —— 这两个类别**别的器官一个都碰不了**：
        · `泛泛交谈`：开放提问（"鲸鱼睡觉会做梦吗"）—— 没有任何精确器官覆盖它
        · `纪年事件`：「2000 年发生了什么」—— 有数字，但不是算术，calc 只会报错
    所以真模型不是来抢活干的，是来补**别人干不了的那两格**。
    （算术那类照样走 calc —— `best_exact()` 排在 `candidates()` 前面，§19。）

    ⚠️ 为什么 `exact=False`？
       规格 §19：**精确** = 这条路原理上能给出唯一正确答案。
       真模型给的是"一个说法" —— 哪怕它语气再确定，也没法保证是唯一那个。
       calc 要么对要么报错；llm 是"要么对，要么一本正经地错"。
       **它永远走"可靠度"那一档，永远进不了 `best_exact()`。**

    `cost_ms=800` 是刻意定的高成本 —— 它排在便宜器官后面。
    想让它更像"云端"那样最后才用，就把这个数再调大。

    `calls` / `fails` 可以预置一笔历史战绩，用来演示"它以前栽过跟头"
    （§18.2 会据此把它排到队尾）—— 不预置就是从零开始，一样对。
    """
    from organs.toolbox import Tool     # 延迟导入，避免包初始化顺序问题

    def fn(args: dict) -> dict:
        q = str(args.get("query", "")).strip()
        if not q:
            return {"ok": False, "err": "空问题"}
        r = lm.chat(q, system=ORGAN_SYSTEM)
        if not r.get("ok"):
            return {"ok": False, "err": r.get("err", "模型没答上来")}
        return {"ok": True, "value": r["text"],
                "shown": f"{name}说：{r['text']}"}

    return Tool(name=name, capability="本机真模型给个说法",
                triggers=triggers, cost_ms=cost_ms, fn=fn,
                exact=False, calls=calls, fails=fails)


def make_vlm_tool(lm: "LMStudio", name: str = "eyes",
                  triggers: tuple[str, ...] = ("看图",),
                  cost_ms: int = 3000, model: str = DEFAULT_VL_MODEL):
    """把 `LMStudio.see()` 包成眼睛器官：args 里带 image= 图路径。

    ⚠️ 触发器默认是「看图」—— 一个现有 classify 永远不会产出的签名。
       这是刻意的：普通提问**不配叫眼睛**（没有图，叫了也是白撞，
       还要脏了它的可靠度账）。眼睛只被带着图的调用唤醒 ——
       现在是 demo / 深思引擎手动喂图，将来是有图进来时 L0 主动升级。
    ⚠️ 它是新**感官**（L0 看不见的东西它看得见），但仍走器官契约：
       cost_ms 定在本地最贵一档 —— 看图要 2~3 秒；
       `exact=False` —— 眼睛也会看错，说法进可靠度账，不带待核实标签不出门。
    """
    from organs.toolbox import Tool

    def fn(args: dict) -> dict:
        img = str(args.get("image", "")).strip()
        q = str(args.get("query", "")).strip() or "图里有什么？"
        if not img:
            return {"ok": False, "err": "没给图"}
        r = lm.see(img, q, model=model)
        if not r.get("ok"):
            return {"ok": False, "err": r.get("err", "眼睛没看清")}
        return {"ok": True, "value": r["text"],
                "shown": f"眼睛看到：{r['text']}"}

    return Tool(name=name, capability="看图说话（视觉感官）",
                triggers=triggers, cost_ms=cost_ms, fn=fn,
                exact=False)

