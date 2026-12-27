"""Chart library: Matplotlib figures in the Baba look, drawn from the actual data.

Every function returns a :class:`matplotlib.figure.Figure` and neither changes the data nor
uses global Matplotlib state, so it can run in a worker thread. The simple charts of
:meth:`baba.BABA.plot` live in :mod:`baba.eda.visualization`; this package adds shapes of
distributions, relationships, composition, quality, time, before/after and 3-D views.
"""

from baba.charts.comparison import (
    counts_change,
    distribution_change,
    feature_change,
    issue_change,
    missing_change,
    score_change,
)
from baba.charts.composition import (
    completeness_by_column,
    data_shares,
    treemap,
    type_composition,
)
from baba.charts.distribution import (
    density,
    density_by_group,
    ecdf,
    grouped_box,
    qq_plot,
    violin,
)
from baba.charts.quality import (
    column_heatmap,
    completeness_validity,
    issues_by_dimension,
    issues_by_severity,
    score_breakdown,
)
from baba.charts.radar import calendar_radar, group_radar, score_radar
from baba.charts.relationship import (
    bubble,
    group_means,
    pair_plot,
    parallel_coordinates,
    stacked_bars,
)
from baba.charts.temporal import calendar_bars, period_area, trend_line
from baba.charts.three_d import density_3d, projection_3d, scatter_3d

__all__ = [
    "bubble",
    "calendar_bars",
    "calendar_radar",
    "column_heatmap",
    "completeness_by_column",
    "completeness_validity",
    "counts_change",
    "data_shares",
    "density",
    "density_3d",
    "density_by_group",
    "distribution_change",
    "ecdf",
    "feature_change",
    "group_means",
    "group_radar",
    "grouped_box",
    "issue_change",
    "issues_by_dimension",
    "issues_by_severity",
    "missing_change",
    "pair_plot",
    "parallel_coordinates",
    "period_area",
    "projection_3d",
    "qq_plot",
    "scatter_3d",
    "score_breakdown",
    "score_change",
    "score_radar",
    "stacked_bars",
    "treemap",
    "trend_line",
    "type_composition",
    "violin",
]
