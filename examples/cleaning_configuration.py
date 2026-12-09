"""4. Review, configure and approve cleaning operations explicitly."""

from sample_data import customers

from baba import BABA, CleaningPlan

baba = BABA(data=customers())
plan = baba.suggest_cleaning()

print("Safe (pre-approved):")
for op in plan.safe_operations:
    print("  ", op.op_id, op.describe())
print("Need approval:")
for op in plan.approval_operations:
    print("  ", op.op_id, op.describe(), "|", op.risks)

# Approve selected recommendations ...
for op in plan.approval_operations:
    if op.operation in ("map_categories", "convert_type"):
        op.approve()
    if op.operation == "replace_with_missing" and op.columns == ["age"]:
        op.approve()

# ... and add operations of your own.
plan.add("impute_median", ["age"]).approve()
plan.add("fill_missing_category", ["segment"], label="Unknown").approve()
plan.add("treat_outliers", ["annual_income"], method="iqr", action="clip")  # left unapproved

result = baba.clean(plan)
print(result.to_frame()[["operation", "status", "affected_rows", "affected_cells"]])
print("Skipped (not approved):", [op.describe() for op in result.skipped])

# Plans are JSON-serialisable for reproducibility.
saved = plan.to_json()
assert len(CleaningPlan.from_json(saved)) == len(plan)

report = baba.validate()
print("Validation passed:", report.passed)
for warning in report.warnings:
    print(" -", warning)
