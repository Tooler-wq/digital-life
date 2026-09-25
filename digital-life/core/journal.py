# -*- coding: utf-8 -*-
"""只追加日志 —— 不可逆的物理保证。

铁律：账本只增不改。
之所以不写"请勿修改"的注释，而是**连修改接口都不提供**：
约定会被绕过，接口不会。

    journal.append(kind, **fields)   # 唯一的写入口
    journal.dump()                   # 只读快照（内存版）
    Journal.read_jsonl(path)         # 只读快照（落盘版读回来）

没有 update，没有 delete，没有 pop。

★★ 两种落法（S16）—— 因为它是**观测者的记录**（不属于个体，S4 拍板）：

    内存版（默认）        `Journal()`          留一份 list：短跑、要反复看近况的台子用
    落盘版               `Journal(path=…)`     **顺手写进文件，内存不留**

    为什么长跑（千万拍级）必须用落盘版：

        · 内存：一千万拍 ≈ 7.8 GB 的 Python 对象（同样的内容写成 JSON 文本才 2.35 GB）
        · 而"只增不改"这条保证，从**接口层面**（不提供 update/delete）
          升级成**文件系统层面**（追加写落盘之后就是不可逆的）

    实测（20 万拍）：229,197 行 / 46.9 MB，其中 `tick` 一行占 **92.1%**
    （每拍一条归因链：情境 / 规则 / 判断 / 后果 / 疼 / 说不说得清）。

⚠️ 落盘模式下**不提供** `dump()` / `of_kind()` —— 内存里根本没有那些行，
   与其给一个"看着能用其实不对"的接口，不如当场报错（接口不会骗人）。
"""

from __future__ import annotations

import json
from pathlib import Path


class Journal:
    def __init__(self, path: str | Path | None = None, buffer: int = 1024) -> None:
        self._rows: list[dict] = []              # 只在内存版里长
        self._count = 0                          # 一共写了几行（两种模式都只增）
        self._path = Path(path) if path is not None else None
        self._pending: list[str] = []            # 攒着待写（摊平 I/O）
        self._buffer = max(1, int(buffer))
        self._fh = None
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = self._path.open("w", encoding="utf-8")

    # -- 写（唯一入口，只追加）-------------------------------------------
    def append(self, kind: str, **fields) -> dict:
        row = {"seq": self._count, "kind": kind}
        row.update(fields)
        self._count += 1
        if self._fh is None:
            self._rows.append(row)
        else:
            self._pending.append(json.dumps(row, ensure_ascii=False))
            if len(self._pending) >= self._buffer:
                self._flush()
        return row

    def _flush(self) -> None:
        if self._fh is not None and self._pending:
            self._fh.write("\n".join(self._pending))
            self._fh.write("\n")
            self._pending.clear()

    def close(self) -> None:
        """把攒着的行落下去、关文件（落盘版跑完必须喊一声，或用 `with`）。"""
        if self._fh is not None:
            self._flush()
            self._fh.close()
            self._fh = None

    def flush(self) -> None:
        self._flush()

    # -- 读 --------------------------------------------------------------
    @property
    def landed(self) -> bool:
        """是不是落盘版（内存里没有行）。"""
        return self._fh is not None or self._path is not None

    def of_kind(self, kind: str) -> list[dict]:
        if self.landed:
            raise RuntimeError(
                f"落盘版的 journal 内存里没有行 —— 用 Journal.read_jsonl({self._path}) 读回来")
        return [r for r in self._rows if r["kind"] == kind]

    def dump(self) -> list[dict]:
        if self.landed:
            raise RuntimeError(
                f"落盘版的 journal 内存里没有行 —— 用 Journal.read_jsonl({self._path}) 读回来")
        return list(self._rows)

    def __len__(self) -> int:
        return self._count

    def write_jsonl(self, path: str | Path) -> Path:
        """内存版导出成 JSONL（落盘版不用导 —— 它本来就是文件）。"""
        if self.landed:
            raise RuntimeError("落盘版的 journal 已经在文件里了，不必再导一次")
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for row in self._rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return p

    # -- 观测者的口：把落盘的流水读回来 ----------------------------------
    @staticmethod
    def read_jsonl(path: str | Path) -> list[dict]:
        p = Path(path)
        if not p.exists():
            return []
        out: list[dict] = []
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    # -- 收尾 ------------------------------------------------------------
    def __enter__(self) -> "Journal":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
