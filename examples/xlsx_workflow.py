"""2. Workflow on an Excel workbook: list sheets, pick one, clean, export XLSX."""

from sample_data import output_dir, write_samples

from baba import BABA, list_sheets

_, xlsx_path = write_samples()
out = output_dir()

print("Sheets:", list_sheets(xlsx_path))
baba = BABA(xlsx_path, sheet="customers")
print(baba)
baba.clean()
print(baba.validate().comparison.to_string(index=False))
print(baba.export(out / "cleaned_customers.xlsx"))
