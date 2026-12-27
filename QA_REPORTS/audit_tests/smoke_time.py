import subprocess, sys, time, pathlib, json
exe = pathlib.Path(sys.executable).with_name("baba.exe")
ts = []
for i in range(3):
    t = time.perf_counter(); r = subprocess.run([str(exe), "--smoke-test"], capture_output=True, text=True); ts.append(time.perf_counter() - t)
print("smoke rc", r.returncode, "stdout", repr(r.stdout.strip()[:150]), "stderr", repr(r.stderr.strip()[:200]), "seconds", [round(x, 2) for x in ts])
import pandas as pd, baba, tempfile
d = pathlib.Path(tempfile.mkdtemp(dir=sys.argv[1]))
pd.DataFrame({"a": [1, 2, None, 4, 4], "b": ["x", " y", "y", "z", "z"]}).to_csv(d / "s.csv", index=False)
b = baba.BABA(d / "s.csv"); b.analyze(); q = b.check_quality(); r2 = b.clean(); b.validate()
b.export(d / "o.xlsx"); b.generate_report(d / "r.html")
print("api ok", b.shape, len(q.issues) if hasattr(q, "issues") else "?", "ops", len(baba.available_operations()))
