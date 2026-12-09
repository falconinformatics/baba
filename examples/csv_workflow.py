"""1. Complete workflow on a CSV file with the Python API."""

from sample_data import output_dir, write_samples

from baba import BABA

csv_path, _ = write_samples()
out = output_dir()

baba = BABA(csv_path)

overview = baba.overview()
print(overview.summary_frame().to_string(index=False))

profile = baba.profile()
print(profile.to_frame()[["column", "type", "missing_%", "distinct", "flags"]].to_string())

eda = baba.analyze()
print("Strong correlations:", eda.correlations["pearson"].strong_pairs)

missing = baba.missing_values()
print(f"{missing.total_missing} missing cells in {missing.affected_columns} columns")

quality = baba.check_quality()
print(quality.to_frame()[["issue_id", "severity", "title", "columns"]].to_string(index=False))

plan = baba.suggest_cleaning()
print(plan.to_frame()[["op_id", "operation", "category", "approved"]].to_string(index=False))

result = baba.clean()  # safe operations only
print(result.summary())

validation = baba.validate()
print("Validation passed:", validation.passed)

print(baba.export(out / "cleaned_dataset.csv"))
print(baba.export_cleaning_log(out / "cleaning_log.csv"))
print(baba.generate_report(out / "eda_report.html"))
