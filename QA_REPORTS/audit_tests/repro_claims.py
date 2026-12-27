import pandas as pd, baba, pathlib, tempfile
from openpyxl import Workbook
d = pathlib.Path(tempfile.mkdtemp(dir="."))
(d/"c.csv").write_text("zip,phone,ver,flag\n00123,+441234,1.10,TRUE\n04567,+449999,2.00,FALSE\n")
b = baba.BABA(d/"c.csv"); print("BUG-001 loaded:", b.data.to_dict("list"), "dtypes", dict(b.data.dtypes.astype(str)))
print("BUG-001 warnings:", b.source_info.warnings, "quality checks:", sorted({i.check for i in b.check_quality().issues}))
b.export(d/"o.csv"); print("BUG-001 export:", (d/"o.csv").read_text(encoding="utf-8-sig").splitlines())
wb = Workbook(); ws = wb.active; ws.append(["a","b"]); [ws.append([i, f"=A{i+1}*2"]) for i in range(1,5)]; wb.save(d/"f.xlsx")
x = baba.BABA(d/"f.xlsx"); print("BUG-003 b column:", x.data["b"].tolist(), "warnings:", x.source_info.warnings)
r = x.clean(); print("BUG-003 after safe clean columns:", x.columns)
y = baba.BABA(data=pd.DataFrame({"k": ["a", "a ", "a"], "v": [1, 1, 1]}))
iss = [i for i in y.check_quality().issues if i.check == "duplicate_rows"]
print("BUG-008 quality duplicate desc:", [i.description[:80] for i in iss]); y.clean(); print("BUG-008 rows after:", y.shape)
