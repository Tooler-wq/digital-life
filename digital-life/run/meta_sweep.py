# -*- coding: utf-8 -*-
"""种子扫描 —— 把「元认知成立」从两个种子钉成比例。

S83 只在 seed 42 和 7 上验过三条判据全过。两点的样本证明不了任何事：
任何机制在两个种子上都能碰巧过关。要说出「元认知成立了」，得回答：

    换 30 个世界，它还能成立几次？失败的那几次，是缺了哪一条？

这才是「训练出元认知的 AI」里「训练」真正该做的事 —— 不是把某个机制调强，
是把一条法则跑满一百个世界，看它在哪儿塌。

用法：
    python run/meta_sweep.py --seeds 1-30 --ticks 120000 --hidden --phase stock_only --jobs 8
    python run/meta_sweep.py --seeds 1-30 --ticks 120000 --hidden --phase stock_only --no-sniff
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBE = ROOT / "run" / "meta_probe.py"
OUTDIR = ROOT / "store" / "sweep"
PY = sys.executable

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def parse_seeds(s: str) -> list[int]:
    out: list[int] = []
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def build_cmd(seed: int, args, outp: Path) -> list[str]:
    cmd = [PY, str(PROBE), "--seed", str(seed), "--ticks", str(args.ticks),
           "--bench", args.bench, "--json-out", str(outp)]
    if args.hidden:
        cmd.append("--hidden")
    if args.hidden_k != 2:
        cmd += ["--hidden-k", str(args.hidden_k)]
    if args.pool:
        cmd += ["--pool", str(args.pool)]
    if args.sniff_budget >= 0:
        cmd += ["--sniff-budget", str(args.sniff_budget)]
    if args.hidden_rule != "hash":
        cmd += ["--hidden-rule", args.hidden_rule]
    if args.phase:
        cmd += ["--phase", args.phase]
    if args.no_sniff:
        cmd.append("--no-sniff")
    if args.revalue:
        cmd.append("--revalue")
    if args.inconsistent:
        cmd.append("--inconsistent")
    if args.broken:
        cmd += ["--broken", str(args.broken)]
    if args.scope:
        cmd += ["--scope", str(args.scope)]
    if args.organs:
        cmd.append("--organs")
    if args.infer:
        cmd.append("--infer")
    if args.infer_rand:
        cmd.append("--infer-rand")
    return cmd


def run_one(seed: int, args) -> tuple[int, dict | None, str]:
    outp = OUTDIR / f"{args.tag}_s{seed}.json"
    cmd = build_cmd(seed, args, outp)
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(ROOT))
    if r.returncode != 0:
        return seed, None, (r.stderr or r.stdout or "")[-400:]
    if not outp.exists():
        return seed, None, "没写出 json"
    try:
        return seed, json.loads(outp.read_text(encoding="utf-8")), ""
    except Exception as e:
        return seed, None, f"json 解析失败：{e}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-30")
    ap.add_argument("--ticks", type=int, default=120_000)
    ap.add_argument("--bench", choices=("live", "school"), default="school")
    ap.add_argument("--hidden", action="store_true")
    ap.add_argument("--hidden-k", type=int, default=2)
    ap.add_argument("--pool", type=int, default=0)
    ap.add_argument("--sniff-budget", type=int, default=-1)
    ap.add_argument("--hidden-rule", choices=("hash", "char1", "char2"), default="hash")
    ap.add_argument("--phase", default=None)
    ap.add_argument("--no-sniff", action="store_true")
    ap.add_argument("--revalue", action="store_true")
    ap.add_argument("--inconsistent", action="store_true")
    ap.add_argument("--broken", type=float, default=0.0)
    ap.add_argument("--scope", type=int, default=0)
    ap.add_argument("--organs", action="store_true")
    ap.add_argument("--infer", action="store_true", help="★ S85：同首字推断")
    ap.add_argument("--infer-rand", action="store_true", help="★ S85 对照：假推断")
    ap.add_argument("--jobs", type=int, default=max(2, (0 or 8)))
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    seeds = parse_seeds(args.seeds)
    if not args.tag:
        bits = ["bench-school"]
        if args.hidden:
            bits.append("hidden")
        if args.hidden_k != 2:
            bits.append(f"k{args.hidden_k}")
        if args.pool:
            bits.append(f"pool{args.pool}")
        if args.sniff_budget >= 0:
            bits.append(f"budget{args.sniff_budget}")
        if args.hidden_rule != "hash":
            bits.append(args.hidden_rule)
        if args.phase:
            bits.append(args.phase)
        if args.no_sniff:
            bits.append("nosniff")
        if args.broken:
            bits.append(f"broken{args.broken}")
        if args.infer:
            bits.append("infer_rand" if args.infer_rand else "infer")
        args.tag = "_".join(bits)

    OUTDIR.mkdir(parents=True, exist_ok=True)

    print("=" * 96)
    print(f"  元认知种子扫描　{len(seeds)} 个世界 × {args.ticks:,} 拍"
          f"　配置：hidden={args.hidden} phase={args.phase or '循环'} "
          f"sniff={'关' if args.no_sniff else '开'}")
    print(f"  并行 {args.jobs}　输出 store/sweep/{args.tag}_s*.json")
    print("=" * 96)

    results: list[tuple[int, dict | None, str]] = []
    done = 0
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for res in ex.map(lambda s: run_one(s, args), seeds):
            done += 1
            seed, d, err = res
            if d is None:
                print(f"  [{done:>3}/{len(seeds)}] seed={seed:<4}  ERROR  {err[:120]}")
            else:
                p = d["pass"]
                mark = "".join("✓" if p[k] else "✗" for k in ("m1", "m2", "m3"))
                print(f"  [{done:>3}/{len(seeds)}] seed={seed:<4}  "
                      f"M1M2M3={mark}  命中 {d['hit']*100:5.1f}%  拍数 {d['records']:,}")
            results.append(res)

    good = [(s, d) for s, d, _ in results if d is not None]
    errs = [(s, e) for s, d, e in results if d is None]

    print("\n" + "=" * 96)
    print("汇总")
    print("=" * 96)
    n = len(good)
    if n == 0:
        print("  一个都没跑成")
        return 1

    cnt = {k: sum(1 for _s, d in good if d["pass"][k]) for k in ("m1", "m2", "m3")}
    all3 = sum(1 for _s, d in good if all(d["pass"].values()))
    hits = [d["hit"] for _s, d in good]

    print(f"  有效世界 {n}　失败 {len(errs)}")
    print(f"  M1 校准通过  {cnt['m1']:>3}/{n} = {cnt['m1']/n*100:5.1f}%")
    print(f"  M2 自知通过  {cnt['m2']:>3}/{n} = {cnt['m2']/n*100:5.1f}%")
    print(f"  M3 自调通过  {cnt['m3']:>3}/{n} = {cnt['m3']/n*100:5.1f}%")
    print(f"  三条全过     {all3:>3}/{n} = {all3/n*100:5.1f}%")
    print(f"  命中率　最小 {min(hits)*100:.1f}%　中位 {sorted(hits)[n//2]*100:.1f}%"
          f"　最大 {max(hits)*100:.1f}%　均值 {sum(hits)/n*100:.1f}%")

    if all3 == n:
        print("\n  → 全部成立：不是种子运气，是机制")
    elif all3 >= 0.8 * n:
        print(f"\n  → 主体成立（{all3/n*100:.0f}%），少数世界缺腿，需查那几条")
    elif all3 > 0:
        print(f"\n  → 只是偶发（{all3/n*100:.0f}%）：S83 的结论是挑出来的，得重来")
    else:
        print("\n  → 一个都没过：机制本身不成立")

    if errs:
        print(f"\n  失败种子：{', '.join(str(s) for s, _e in errs)}")

    summary = OUTDIR / f"{args.tag}_summary.json"
    summary.write_text(json.dumps({
        "tag": args.tag, "ticks": args.ticks, "n": n,
        "pass_count": cnt, "all3": all3, "all3_rate": all3 / n,
        "hit": {"min": min(hits), "median": sorted(hits)[n // 2],
                "max": max(hits), "mean": sum(hits) / n},
        "per_seed": {str(s): d["pass"] for s, d in good},
        "errors": [s for s, _e in errs],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  汇总 → {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())