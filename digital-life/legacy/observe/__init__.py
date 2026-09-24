"""观测仪（规格 §14.5 / §15.3）—— 见 metrics.py 和 report.py 的文档头。

    from observe import Instrument

    ins = Instrument(life, demo="demo_autonomy")
    ...
    ins.sample(t)
    ...
    ins.write("store/observe.html")
"""
from observe.metrics import METRICS, Instrument, Metric
from observe.report import render

__all__ = ["METRICS", "Instrument", "Metric", "render"]
