import pandas as pd, numpy as np, baba, pathlib, tempfile
d = pathlib.Path(tempfile.mkdtemp(dir="."))
b = baba.BABA(data=pd.DataFrame({"a": [np.nan, np.nan], "b": [None, None]}))
r = b.clean(); print("after safe clean shape:", b.shape, "ok:", r.ok)
b.export(d / "out.csv"); print("exported bytes:", (d / "out.csv").read_bytes())
try:
    baba.BABA(d / "out.csv"); print("reopen: OK")
except Exception as e:
    print("reopen:", type(e).__name__, str(e)[:120])
try:
    p = b.suggest_cleaning()
    print("drop_columns all on a 2-col frame:")
    c = baba.BABA(data=pd.DataFrame({"a": [1], "b": [2]}))
    from baba import CleaningOperation
except Exception as e:
    print(type(e).__name__, e)
