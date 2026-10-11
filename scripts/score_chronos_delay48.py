"""Score the Chronos-2 48 h delay sensitivity ledger (steps 49-72) into reports/tables."""
import copy
import json

import pandas as pd

from gridwatch import data
from gridwatch.backtest import score_ledger
from gridwatch.config import ARTIFACTS, REPORTS, protocol
from gridwatch.metrics import aggregate_point, daily_point_scores, mase_scale
from gridwatch.timeline import Timeline

p = copy.deepcopy(protocol())
p["timeline"].update({"delay_hours": 48, "horizon_steps": 72, "scored_steps": [49, 72]})
tl = Timeline(p)
s = data.load_series()
led = pd.read_parquet(ARTIFACTS / "forecasts" / "sensitivity_delay48" / "chronos2-e19c427c.parquet")
assert led["step"].max() == 72
sc = score_ledger(led, s, tl)
assert (sc["target_end_utc"] == sc["origin_utc"] + (sc["step"] - 48) * pd.Timedelta(hours=1)).all()
agg = aggregate_point(daily_point_scores(sc), mase_scale(s, "2022-01-01T00:00Z", "2024-01-01T00:00Z")["scale"])
(REPORTS / "tables" / "sensitivity_delay48_chronos2.json").write_text(json.dumps(agg, indent=1))
print("chronos2 delay48 MAE", round(agg["mae"], 1))
