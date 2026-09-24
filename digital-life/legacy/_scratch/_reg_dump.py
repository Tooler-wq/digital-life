import subprocess, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
PY = r"C:/Users/Administrator/.workbuddy/binaries/python/versions/3.13.12/python.exe"
out = []
for f in ["demo_honesty.py", "demo_learn.py", "demo_judgment.py"]:
    p = subprocess.run([PY, "-X", "utf8", f], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out.append("=" * 30 + f" EXIT={p.returncode}")
    msg = (p.stderr or p.stdout).strip()
    # 只留报错相关行
    lines = [l for l in msg.splitlines() if "Traceback" in l or "Error" in l or "line " in l or "File \"" in l or "raise" in l or "assert" in l]
    out.extend(lines[-30:])
    out.append("")
open("store/_reg_err.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
