# Feature engineering

BABA can derive new columns from existing ones, for analysis or as input for a model. It does not train models.

- **Steps only add columns.** An existing column is never changed or replaced, and a name that is already in use is refused.
- **Preview first.** `preview_feature()` returns the new columns without adding them. `undo()` takes back the last step.
- **Learned parameters are recorded.** Means, limits, categories and similar values are stored with the step, so a saved pipeline repeats exactly the same transformation on other data.
- **Leakage is flagged.** Tell BABA which column is the target and which rows are for training: parameters are then learned from the training rows only, and a feature that uses the target is reported.

```python
import pandas as pd

from baba import BABA
from baba.features import FeatureStep, pipeline_from_json

orders = pd.DataFrame(
    {
        "price": [10.0, 12.5, 8.0, 30.0],
        "units": [3, 1, 7, 2],
        "region": ["North", "South", "North", "East"],
        "ordered": ["2024-01-05", "2024-02-11", "2024-02-20", "2024-03-02"],
        "part": ["train", "train", "train", "test"],
    }
)
b = BABA(data=orders)
b.set_modeling(split_column="part", train_values=["train"])

outcome = b.preview_feature(FeatureStep("standard_scale", ["price"]))
print(outcome.data, outcome.warnings)

b.add_feature("standard_scale", ["price"])
b.add_feature("expression", formula="price * units", name="revenue")
b.add_feature("one_hot", ["region"])
b.add_feature("date_parts", ["ordered"], parts="month, weekday")
print(b.data.columns.tolist())
print(b.feature_log())

pipeline = b.feature_pipeline()  # JSON text
later = BABA(data=orders)
later.apply_features(pipeline_from_json(pipeline))
```

## Operations

Every operation also accepts `name` for the new column, unless it creates several.

| Group | Operation | Parameters | New column |
|---|---|---|---|
| Numerical | `standard_scale` | none | (x − mean) / standard deviation |
| | `minmax_scale` | none | Scaled to 0–1 |
| | `robust_scale` | none | (x − median) / IQR |
| | `log_transform` | `base` (`"natural log"`, `"log10"`, `"log2"`, `"log(1 + x)"`) | Logarithm; undefined values become missing and are counted |
| | `sqrt_transform`, `power` | `exponent` (`2`) | Square root, power |
| | `yeo_johnson` | none | Power transformation towards a normal shape |
| | `bin_width`, `bin_quantile`, `bin_custom` | `bins` (`5`) or `edges`; `labels` (`"range"` or `"number"`) | Intervals of equal width, of equal size, or your own |
| Categorical | `one_hot` | `max_categories` (`20`), `drop_first` | One 0/1 column per category; categories beyond `max_categories` share the column `<column>_Other` (`<column>_Other categories` when the data has a category called Other) |
| | `ordinal_encode`, `label_encode` | `order` | Numbers in your order, or in sorted order |
| | `frequency_encode` | `as` (`"share"` or `"count"`) | How common the category is |
| | `group_rare`, `consolidate` | `min_percent` (`1`), `label`; `mapping` | Fewer categories |
| Date and time | `date_parts` | `parts` (`"year, month, weekday"`) | Parts of the date |
| | `cyclical` | `part` | Sine and cosine, so that December is next to January |
| | `time_since`, `date_difference` | `reference`, `unit` | Time between two dates |
| Text | `text_counts` | `measures` | Characters, words and similar counts |
| | `text_normalize`, `text_extract`, `text_contains` | `case`; `pattern` | Normalised text, extracted text, 0/1 |
| Derived | `arithmetic`, `row_statistic` | `operation`; `statistic` | Calculations across columns |
| | `group_statistic` | `group_by`, `statistic` | Statistic of the group of the record (`count`: its records that have a value) |
| | `conditional`, `expression` | `condition`, `then`, `otherwise`; `formula` | A condition or a formula over columns |
| Missing values | `missing_indicator` | none | 0/1 for a missing value |
| | `fill_statistic`, `fill_constant`, `fill_group` | `statistic`; `value`; `group_by` | A filled copy of the column (`value` is `true` or `false` for a true/false column) |

Formulas use the same expression language as [validation rules](cleaning-and-validation.md#validation-rules): column names with spaces go in backticks, and Python code cannot be run.

## Choosing columns

`suggest_feature_selection()` advises which columns to keep, review or leave out for a model (constant columns, identifiers, many missing values, strongly correlated pairs) and gives the reason. With a target set, it also measures the relation of each column to the target. It never removes a column.

```python
from baba import BABA

b = BABA("customers.csv")
print(b.suggest_feature_selection().to_frame())
```

`export_feature_log()` and `export_feature_pipeline()` save the history and the pipeline, and the HTML report has a section on the new columns.
