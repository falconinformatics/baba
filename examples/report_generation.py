"""5. Generate the HTML report and the cleaning log."""

from sample_data import customers, output_dir

from baba import BABA, BABAConfig

out = output_dir()
config = BABAConfig(max_plot_columns=10, top_categories=15)
baba = BABA(data=customers(), config=config)
baba.clean()

report_path = baba.generate_report(out / "eda_report.html", title="Customer data quality")
log = baba.export_cleaning_log(out / "cleaning_log.csv")
print("Report:", report_path)
print("Log:", log.path, f"({log.rows} operations)")

fig = baba.plot("histogram", "annual_income")
fig.savefig(out / "income_histogram.png")
