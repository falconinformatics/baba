"""Quality dimensions: which aspect of quality each check belongs to."""

from __future__ import annotations

COMPLETENESS = "Completeness"
UNIQUENESS = "Uniqueness"
VALIDITY = "Validity"
CONSISTENCY = "Consistency"
INTEGRITY = "Integrity"
ACCURACY = "Accuracy (your rules)"
STATISTICAL = "Statistical"

#: Dimensions that make up the quality score, with their weights. Statistical findings
#: describe the data (skewness, outliers, dominance); they are not defects, so they never
#: lower the score.
WEIGHTS: dict[str, float] = {
    COMPLETENESS: 0.25,
    VALIDITY: 0.25,
    UNIQUENESS: 0.15,
    CONSISTENCY: 0.15,
    INTEGRITY: 0.10,
    ACCURACY: 0.10,
}

DESCRIPTIONS: dict[str, str] = {
    COMPLETENESS: "Share of cells that hold a value. Blank text counts as missing.",
    VALIDITY: "Share of present values that can be used as what the column holds: not a "
    "placeholder ('?', -999), not infinite, and readable as the number or date the rest of "
    "the column is.",
    UNIQUENESS: "Share of non-empty rows that do not exactly repeat an earlier row.",
    CONSISTENCY: "Share of present values written the way the rest of the column is: no "
    "surrounding spaces or invisible characters, one spelling per category, one unit, one "
    "type.",
    INTEGRITY: "Share of distinct records whose identifier is present and not used by another "
    "record. Not assessed without an identifier column.",
    ACCURACY: "Share of records that satisfy the validation rules you defined. Not assessed "
    "without rules: the data alone cannot show whether a value is true.",
}

CHECK_DIMENSIONS: dict[str, str] = {
    "empty_rows": COMPLETENESS,
    "empty_columns": COMPLETENESS,
    "sparse_rows": COMPLETENESS,
    "whitespace_only": COMPLETENESS,
    "high_missingness": COMPLETENESS,
    "moderate_missingness": COMPLETENESS,
    "single_value_with_missing": COMPLETENESS,
    "duplicate_rows": UNIQUENESS,
    "duplicate_columns": UNIQUENESS,
    "numeric_as_text": VALIDITY,
    "dates_as_text": VALIDITY,
    "invalid_dates": VALIDITY,
    "ambiguous_dates": VALIDITY,
    "unusual_dates": VALIDITY,
    "placeholder_values": VALIDITY,
    "sentinel_values": VALIDITY,
    "infinite_values": VALIDITY,
    "leading_trailing_whitespace": CONSISTENCY,
    "invisible_characters": CONSISTENCY,
    "inconsistent_casing": CONSISTENCY,
    "inconsistent_representation": CONSISTENCY,
    "inconsistent_boolean": CONSISTENCY,
    "mixed_types": CONSISTENCY,
    "mixed_units": CONSISTENCY,
    "mixed_date_formats": CONSISTENCY,
    "potential_identifiers": INTEGRITY,
    "repeated_identifiers": INTEGRITY,
    "missing_identifiers": INTEGRITY,
}


def dimension_of(check: str) -> str:
    """The dimension a check belongs to (``Statistical`` for descriptive findings)."""
    return CHECK_DIMENSIONS.get(check, STATISTICAL)
