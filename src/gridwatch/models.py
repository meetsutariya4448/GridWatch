"""Classical forecasting models behind a common interface.

All models output absolute demand (MWh per hour) for feature rows (origin, step 1..48).
Trainable models predict y - level and add the available level back.
"""
from __future__ import annotations

import time
import warnings

import numpy as np
import pandas as pd

from .config import canonical_hash
from .features import CALENDAR_COLS, feature_columns

RIDGE_CATEGORICAL = ["lead", "local_start_hour", "local_weekday", "local_month"]


class BaseModel:
    family = "base"
    trainable = False

    def __init__(self, **config):
        self.config = config
        self.fit_info: dict = {}

    @property
    def config_id(self) -> str:
        return f"{self.family}-{canonical_hash({'family': self.family, **self.config})[:8]}"

    def fit(self, X: pd.DataFrame, y: np.ndarray, ctx: dict) -> dict:
        return {}

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        raise NotImplementedError


# ----------------------------------------------------------------------------- baselines
class LastValue(BaseModel):
    family = "last_value"

    def predict(self, X):
        return (X["level"] + X["lag_0"]).to_numpy()


class DailySeasonalRecursive(BaseModel):
    """Repeats the latest available 24 h pattern; scored steps 25-48 equal y[target-48h]."""
    family = "daily_seasonal"

    def predict(self, X):
        return (X["level"] + X["seas_daily"]).to_numpy()


class WeeklySeasonal(BaseModel):
    family = "weekly_seasonal"

    def predict(self, X):
        return (X["level"] + X["seas_weekly"]).to_numpy()


# ----------------------------------------------------------------------------- ridge
class RidgeDirect(BaseModel):
    family = "ridge"
    trainable = True

    def __init__(self, alpha: float, variant: str = "ctx504"):
        super().__init__(alpha=float(alpha), variant=variant)

    def _cols(self):
        cols = feature_columns(self.config["variant"], calendar=True)
        cat = [c for c in RIDGE_CATEGORICAL if c in cols]
        num = [c for c in cols if c not in cat]
        return num, cat

    def fit(self, X, y, ctx):
        from sklearn.compose import ColumnTransformer
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler

        num, cat = self._cols()
        pre = ColumnTransformer([("num", StandardScaler(), num),
                                 ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat)])
        self.pipe = Pipeline([("pre", pre), ("ridge", Ridge(alpha=self.config["alpha"]))])
        t0 = time.perf_counter()
        self.pipe.fit(X[num + cat], y)
        return {"fit_seconds": time.perf_counter() - t0}

    def predict(self, X):
        num, cat = self._cols()
        return X["level"].to_numpy() + self.pipe.predict(X[num + cat])


# ----------------------------------------------------------------------------- harmonic AR(1)
def harmonic_exog(cal: pd.DataFrame, k_daily: int, k_weekly: int) -> np.ndarray:
    """Constant, local-time daily/weekly Fourier terms and holiday dummy (known calendar)."""
    h = cal["local_start_hour"].to_numpy() + 0.5
    w = cal["local_weekday"].to_numpy() * 24 + h
    cols = [np.ones(len(cal))]
    for k in range(1, k_daily + 1):
        cols += [np.sin(2 * np.pi * k * h / 24), np.cos(2 * np.pi * k * h / 24)]
    for k in range(1, k_weekly + 1):
        if k % 7 == 0:  # weekly harmonic 7j duplicates daily harmonic j; impossible for k <= 3
            continue
        cols += [np.sin(2 * np.pi * k * w / 168), np.cos(2 * np.pi * k * w / 168)]
    cols.append(cal["holiday"].to_numpy().astype(float))
    return np.column_stack(cols)


class HarmonicAR1(BaseModel):
    """y_t = X_t b + u_t, u_t = phi u_{t-1} + e_t, fitted by MLE on a trailing window ending at the
    fit cutoff; forecast X_{c+k} b + phi^k (y_c - X_c b) through the whole 48-step bridge."""
    family = "harmonic_ar1"
    trainable = True
    uses_series = True

    def __init__(self, k_daily: int, k_weekly: int, fit_window_days: int = 56, calendar: pd.DataFrame | None = None):
        super().__init__(k_daily=int(k_daily), k_weekly=int(k_weekly), fit_window_days=int(fit_window_days))
        self.calendar = calendar

    def fit(self, X, y, ctx):
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        cutoff = ctx["cutoff"]
        s = ctx["series"]
        win = s[(s.index > cutoff - pd.Timedelta(days=self.config["fit_window_days"])) & (s.index <= cutoff)]
        ex = harmonic_exog(self.calendar.loc[win.index], self.config["k_daily"], self.config["k_weekly"])
        t0 = time.perf_counter()
        info = {"window_start": str(win.index[0]), "window_end": str(win.index[-1]), "nobs": int(win.notna().sum())}
        failure = None
        try:
            with warnings.catch_warnings(record=True) as wlist:
                warnings.simplefilter("always")
                res = SARIMAX(win.to_numpy(), exog=ex, order=(1, 0, 0), trend="n").fit(disp=False, maxiter=200)
            params = res.params
            beta, phi = params[: ex.shape[1]], params[ex.shape[1]]
            conv = bool(res.mle_retvals.get("converged", False))
            info.update({"converged": conv, "phi": float(phi), "phi_mle": float(phi), "llf": float(res.llf),
                         "warnings": sorted({str(w.category.__name__) for w in wlist})})
            if not conv or not np.isfinite(params).all():
                failure = "numerical_gate_failed:not_converged_or_nonfinite"
            elif abs(phi) >= 0.999:
                failure = "numerical_gate_failed:near_unit_root"
            else:
                from statsmodels.stats.diagnostic import acorr_ljungbox
                lb = acorr_ljungbox(res.resid[1:], lags=[24], return_df=True)
                info["ljungbox_lag24_stat"] = float(lb["lb_stat"].iloc[0])
                info["resid_acf1"] = float(pd.Series(res.resid[1:]).autocorr(1))
        except Exception as exc:  # recorded, never hidden
            failure = f"exception:{type(exc).__name__}"
        if failure:
            # prespecified fallback: OLS regression + lag-1 residual autocorrelation
            mask = np.isfinite(win.to_numpy())
            beta, *_ = np.linalg.lstsq(ex[mask], win.to_numpy()[mask], rcond=None)
            r = win.to_numpy() - ex @ beta
            phi = float(pd.Series(r).autocorr(1))
            info.update({"fallback": "ols_ar1", "phi": phi})
        info["failure"] = failure
        info["fit_seconds"] = time.perf_counter() - t0
        self.beta, self.phi = np.asarray(beta, float), float(phi)
        return info

    def predict(self, X):
        cal_c = self.calendar.loc[pd.DatetimeIndex(X["anchor_utc"])]
        cal_t = self.calendar.loc[pd.DatetimeIndex(X["target_end_utc"])]
        kd, kw = self.config["k_daily"], self.config["k_weekly"]
        xc = harmonic_exog(cal_c, kd, kw) @ self.beta
        xt = harmonic_exog(cal_t, kd, kw) @ self.beta
        y_c = (X["level"] + X["lag_0"]).to_numpy()
        return xt + self.phi ** X["step"].to_numpy() * (y_c - xc)


# ----------------------------------------------------------------------------- LightGBM
class LightGBMDirect(BaseModel):
    family = "lightgbm"
    trainable = True

    def __init__(self, num_leaves: int, min_data_in_leaf: int, learning_rate: float, variant: str = "ctx504",
                 calendar: bool = True, objective: str = "regression_l1", alpha: float | None = None,
                 max_trees: int = 1000, early_stopping_rounds: int = 100, es_window_origins: int = 56,
                 fixed: dict | None = None, seed: int = 20261011, threads: int = 4):
        cfg = dict(num_leaves=int(num_leaves), min_data_in_leaf=int(min_data_in_leaf),
                   learning_rate=float(learning_rate), variant=variant, calendar=bool(calendar),
                   objective=objective, max_trees=int(max_trees), early_stopping_rounds=int(early_stopping_rounds),
                   es_window_origins=int(es_window_origins), fixed=fixed or {}, seed=int(seed))
        if alpha is not None:
            cfg["alpha"] = float(alpha)
        super().__init__(**cfg)
        self.threads = threads
        if not calendar:
            self.family = "lightgbm_demand_only"
        if objective == "quantile":
            self.family = f"lightgbm_q{alpha:.2f}"

    def cols(self):
        return feature_columns(self.config["variant"], calendar=self.config["calendar"])

    def params(self):
        p = {"objective": self.config["objective"], "num_leaves": self.config["num_leaves"],
             "min_data_in_leaf": self.config["min_data_in_leaf"], "learning_rate": self.config["learning_rate"],
             "num_threads": self.threads, "seed": self.config["seed"], "verbose": -1, **self.config["fixed"]}
        if self.config["objective"] == "quantile":
            p["alpha"] = self.config["alpha"]
        return p

    def fit(self, X, y, ctx):
        import lightgbm as lgb

        cols = self.cols()
        origins = X["origin_utc"].to_numpy()
        uniq = np.unique(origins)
        es_origins = uniq[-self.config["es_window_origins"]:]
        is_es = np.isin(origins, es_origins)
        t0 = time.perf_counter()
        dtr = lgb.Dataset(X.loc[~is_es, cols], y[~is_es], free_raw_data=False)
        dva = lgb.Dataset(X.loc[is_es, cols], y[is_es], reference=dtr, free_raw_data=False)
        es = lgb.train(self.params(), dtr, num_boost_round=self.config["max_trees"], valid_sets=[dva],
                       callbacks=[lgb.early_stopping(self.config["early_stopping_rounds"], verbose=False)])
        best = int(es.best_iteration or self.config["max_trees"])
        self.booster = lgb.train(self.params(), lgb.Dataset(X[cols], y), num_boost_round=best)
        return {"best_iteration": best, "es_window_first_origin": str(pd.Timestamp(es_origins[0])),
                "es_window_last_origin": str(pd.Timestamp(es_origins[-1])),
                "hit_tree_cap": best >= self.config["max_trees"], "fit_seconds": time.perf_counter() - t0}

    def predict(self, X):
        return X["level"].to_numpy() + self.booster.predict(X[self.cols()], num_threads=self.threads)


def lightgbm_grid(proto: dict) -> list[dict]:
    g = proto["models"]["lightgbm"]["grid"]
    out = []
    for nl in g["num_leaves"]:
        for md in g["min_data_in_leaf"]:
            for lr in g["learning_rate"]:
                out.append({"num_leaves": nl, "min_data_in_leaf": md, "learning_rate": lr})
    assert len(out) <= 12
    return out
