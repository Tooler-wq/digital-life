# -*- coding: utf-8 -*-
"""只追加日志 —— 不可逆的物理保证。

铁律：账本只增不改。
之所以不写"请勿修改"的注释，而是**连修改接口都不提供**：
约定会被绕过，接口不会。

    journal.append(kind, **fields)   # 唯一的写入口
    journal.dump()                   # 只读快照

没有 update，没有 delete，没有 pop。
"""

from __future__ import annotations

import json
from pathlib import Path


class Journal:
    def __init__(self) -> None:
        self._rows: list[dict] = []

    def append(self, kind: str, **fields) -> dict:
        row = {"seq": len(self._rows), "kind": kind}
        row.update(fields)
        self._rows.append(row)
        return row

    def of_kind(self, kind: str) -> list[dict]:
        return [r for r in self._rows if r["kind"] == kind]

    def dump(self) -> list[dict]:
        return list(self._rows)

    def __len__(self) -> int:
        return len(self._rows)

    def write_jsonl(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for row in self._rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return p
