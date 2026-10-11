"""M10: six local figures built only from stored predictions and score tables.

Palette: reference data-viz palette (validated light-mode slots blue/orange/aqua; sequential blue;
diverging blue<->red with gray midpoint). Identity is never color-alone: direct labels + line styles.
"""
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

from gridwatch import data
from gridwatch.calendar_features import interval_calendar
from gridwatch.config import ARTIFACTS, EVIDENCE, REPORTS, protocol
from gridwatch.timeline import HOUR, Timeline

FIG = REPORTS / "figures"
TAB = REPORTS / "tables"
SURF, INK, INK2, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#8a8984", "#e4e3df"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
DIV = LinearSegmentedColormap.from_list("div", ["#1c5cab", "#86b6ef", "#f0efec", "#ef9a99", "#c23b3a"])
NAMES = {"last_value": "Last value", "daily_seasonal": "Daily seasonal (y[t−48h])", "weekly_seasonal": "Weekly naive (reference)",
         "ridge": "Ridge", "harmonic_ar1": "Harmonic AR(1)", "lightgbm": "LightGBM (champion)",
         "lightgbm_demand_only": "LightGBM demand-only", "chronos2": "Chronos-2 (pinned)"}

plt.rcParams.update({"figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                     "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
                     "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "legend.frameon": False, "lines.linewidth": 1.6})
P = protocol()
TL = Timeline(P)


def save(fig, name):
    for ext in ("png", "svg"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig1_history():
    s = data.load_series()
    src = pd.read_parquet(next((ARTIFACTS.parent / "data" / "processed").glob("source_demand_ERCO_*.parquet")))
    loc = s.index.tz_convert(data.tz())
    m = s.groupby(loc.to_period("M").to_timestamp()).agg(["mean", "min", "max"])
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.fill_between(m.index, m["min"], m["max"], color="#b7d3f6", lw=0, label="Monthly min–max of hourly values")
    ax.plot(m.index, m["mean"], color=BLUE, lw=2, label="Monthly mean")
    spans = [("Train origins", "2022-01-01", "2024-01-01"), ("Validation", "2024-01-01", "2025-01-01"),
             ("Interval dev.", "2025-01-01", "2026-01-01"), ("Final test", "2026-01-01", "2026-10-01")]
    for i, (lab, a, b) in enumerate(spans):
        ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color=["#f4f3f0", "#ebeae6"][i % 2], zorder=0, lw=0)
        ax.text(pd.Timestamp(a) + pd.Timedelta(days=12), 94000, lab, color=INK2, fontsize=9, va="top")
    ax.set_ylim(25000, 96000)
    ax.set_ylabel("Demand, MWh per hour (EIA label; = avg MW)")
    ax.set_title("ERCOT hourly demand, Dec 2021 – Sep 2026 (EIA-930 snapshot 2026-10-11)")
    bad = int((src["status"] != "valid").sum())
    ax.text(0.995, 0.03, f"42,361 / 42,361 UTC hour-end slots valid · invalid hours: {bad} · excluded origins: 0 of 1,734\n"
            "Region gate: ISNE failed (3 null h), NYIS failed (11 zero h), ERCO passed — chosen before any forecast",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5, color=INK2)
    ax.legend(loc="lower left", fontsize=8.5)
    save(fig, "fig1_demand_history_quality")


def _interval_rows(stage, model, variant):
    iv = pd.read_parquet(ARTIFACTS / "intervals" / f"intervals_{stage}.parquet")
    return iv[(iv["model"] == model) & (iv["variant"] == variant)]


def fig2_alignment():
    # Prespecified illustration rule (fixed before viewing forecasts): origins on the 15th of
    # April and August 2025 (ordinary interval-development windows) and 15 July 2026 (test).
    s = data.load_series()
    picks = [("pretest", "calibration2025", "2025-04-15"), ("pretest", "calibration2025", "2025-08-15"),
             ("test", "test2026", "2026-07-15")]
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), sharey=False)
    for ax, (stage, istage, day) in zip(axes, picks):
        o = pd.Timestamp(day, tz="UTC")
        c = TL.anchor(o)
        led = {m: pd.read_parquet(ARTIFACTS / "forecasts" / stage / f"{f}.parquet")
               for m, f in [("lightgbm", "lightgbm"), ("chronos2", "chronos2-e19c427c"), ("weekly_seasonal", "weekly_seasonal")]}
        hist = s[c - 72 * HOUR: o + 24 * HOUR]
        ax.axvspan(c, o, color="#f0efec", lw=0, zorder=0)
        ax.axvspan(o, o + 24 * HOUR, color="#e6eefa", lw=0, zorder=0)
        iv = _interval_rows(istage, "lightgbm_quantile", "native_adj90")
        iv = iv[iv["origin_utc"] == o].sort_values("step")
        ax.fill_between(iv["target_end_utc"], iv["l80"], iv["u80"], color="#b7d3f6", lw=0, label="LightGBM 80% interval (locked)")
        ax.plot(hist.index[hist.index <= c], hist[hist.index <= c], color=INK, lw=1.6, label="Observed (available)")
        ax.plot(hist.index[hist.index > c], hist[hist.index > c], color=INK, lw=1.2, ls=(0, (1, 1.5)),
                label="Observed later (not available at origin)")
        for m, col, ls in [("lightgbm", BLUE, "-"), ("chronos2", ORANGE, "-"), ("weekly_seasonal", AQUA, "--")]:
            f = led[m][led[m]["origin_utc"] == o].sort_values("step")
            br, sc = f[f["step"] <= 24], f[f["step"] >= 24]
            ax.plot(br["target_end_utc"], br["point"], color=col, lw=1.1, ls=":", alpha=0.9)
            ax.plot(sc["target_end_utc"], sc["point"], color=col, lw=1.8, ls=ls, label=NAMES[m] + " (scored steps 25–48)")
        ax.axvline(c, color=INK2, lw=0.8)
        ax.axvline(o, color=INK2, lw=0.8)
        lo_, hi_ = ax.get_ylim()
        ax.set_ylim(lo_, hi_ + (hi_ - lo_) * 0.16)
        top = ax.get_ylim()[1]
        ax.text(c + 12 * HOUR, top, "bridge\n(unscored)", fontsize=7.5, color=INK2, ha="center", va="top")
        ax.text(o + 12 * HOUR, top, "next-24h\ntarget", fontsize=7.5, color=INK2, ha="center", va="top")
        ax.set_title(f"Origin {day} 00:00 UTC" + (" (test)" if stage == "test" else " (interval dev.)"), fontsize=11)
        ax.tick_params(axis="x", labelsize=8)
        ax.set_xticks([c - 48 * HOUR, c, o + 24 * HOUR])
        ax.set_xticklabels([(c - 48 * HOUR).strftime("%m-%d"), "c = o−24h\n" + c.strftime("%m-%d %H:%M"),
                            "o+24h\n" + (o + 24 * HOUR).strftime("%m-%d %H:%M")])
    axes[0].set_ylabel("Demand, MWh per hour")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, fontsize=8.5, bbox_to_anchor=(0.5, -0.16))
    fig.text(0.01, -0.2, "Shaded gray: bridge (c, o]; shaded blue: scored next 24 h (o, o+24h]. Thin dotted colored lines are "
             "unscored bridge steps 1–24. Origin o is the boundary between the shaded regions.", fontsize=8.5, color=INK2)
    fig.suptitle("Forecasts are issued from the latest available hour and must bridge 24 h before the scored day "
                 "(assumed 24 h demand delay; times UTC; pre-selected dates)", x=0.01, ha="left", fontsize=11)
    save(fig, "fig2_actual_vs_forecast_alignment")


def fig3_comparison():
    pm = pd.read_csv(TAB / "test2026_point_metrics.csv").set_index("model")
    ct = pd.read_csv(TAB / "test2026_contrasts.csv")
    ct = ct[(ct["block_days"] == 7) & (ct["metric"] == "daily_path_MAE")]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, 5.2), gridspec_kw={"width_ratios": [1, 1.15], "wspace": 0.75})
    order = pm["mae"].sort_values(ascending=False).index
    y = np.arange(len(order))
    cols = [BLUE if m == "lightgbm" else ORANGE if m == "chronos2" else AQUA if m == "weekly_seasonal" else "#9a9994" for m in order]
    a1.hlines(y, 0, pm.loc[order, "mae"], color=GRID, lw=1)
    a1.scatter(pm.loc[order, "mae"], y, color=cols, s=60, zorder=3, edgecolor=SURF, linewidth=2)
    for yi, m in zip(y, order):
        a1.text(pm.loc[m, "mae"] + 200, yi, f"{pm.loc[m, 'mae']:,.0f}", va="center", fontsize=9, color=INK)
    a1.set_yticks(y, [NAMES[m] for m in order])
    a1.set_xlim(0, 12000)
    a1.set_xlabel("Daily-path MAE, MWh per hour (lower is better)")
    a1.set_title("Final test, Jan 1 – Sep 30 2026 origins")
    a1.grid(axis="y", visible=False)
    fig.text(0.01, -0.05, "273 of 273 scheduled origins eligible · 6,552 targets per model · 0 model failures. "
             "Right: dashed lines = ±2% illustrative practical threshold; intervals approximate under dependence and drift.",
             fontsize=8.5, color=INK2)
    rows = ct.copy()
    rows["label"] = rows["contrast"].str.replace("_", " ")
    prim = rows[rows["kind"] == "primary"]
    sec = rows[rows["kind"] == "secondary"]
    show = pd.concat([prim, sec]).reset_index(drop=True)
    yy = np.arange(len(show))[::-1]
    for yi, (_, r) in zip(yy, show.iterrows()):
        col = INK if r["kind"] == "primary" else MUTED
        a2.plot([r["ci_rel_low"] * 100, r["ci_rel_high"] * 100], [yi, yi], color=col, lw=2.2, solid_capstyle="round")
        a2.scatter([r["estimate_rel"] * 100], [yi], color=col, s=36, zorder=3, edgecolor=SURF, linewidth=1.5)
        a2.text(r["ci_rel_high"] * 100 + 1.2, yi, f"{r['estimate_rel'] * 100:+.1f}%  [{r['ci_rel_low'] * 100:+.1f}, {r['ci_rel_high'] * 100:+.1f}]",
                va="center", fontsize=8.3, color=INK2)
    nice = {"lightgbm - weekly_seasonal": "LightGBM − weekly naive (primary)", "chronos2 - lightgbm": "Chronos-2 − LightGBM (primary)"}
    a2.set_yticks(yy, [nice.get(c, c.replace("_seasonal", "").replace("_", " ")) for c in show["contrast"]], fontsize=8.5)
    a2.axvline(0, color=INK2, lw=0.9)
    for th in (-2, 2):
        a2.axvline(th, color=MUTED, lw=0.7, ls="--")
    a2.set_xlim(-55, 45)
    a2.set_xlabel("Relative MAE change, first − second model (%)\n97.5% paired 7-day block bootstrap")
    a2.set_title("Paired differences (negative favours the first model)")
    a2.grid(axis="y", visible=False)

    save(fig, "fig3_model_comparison")


def fig4_heatmap():
    s = data.load_series()
    led = pd.read_parquet(ARTIFACTS / "forecasts" / "test" / "lightgbm.parquet")
    led = led[(led["step"] >= 25) & (led["step"] <= 48)].copy()
    led["actual"] = s.reindex(pd.DatetimeIndex(led["target_end_utc"])).to_numpy()
    cal = interval_calendar(pd.DatetimeIndex(led["target_end_utc"]), data.tz())
    led["hour"] = cal["local_start_hour"].to_numpy()
    led["month"] = led["origin_utc"].dt.month
    led["err"] = led["point"] - led["actual"]
    mae = led.assign(a=led["err"].abs()).pivot_table(index="hour", columns="month", values="a", aggfunc="mean")
    bias = led.pivot_table(index="hour", columns="month", values="err", aggfunc="mean")
    n = led.pivot_table(index="hour", columns="month", values="origin_utc", aggfunc="nunique")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.6))
    im1 = a1.imshow(mae.to_numpy(), aspect="auto", cmap=SEQ, origin="lower")
    lim = np.nanmax(np.abs(bias.to_numpy()))
    im2 = a2.imshow(bias.to_numpy(), aspect="auto", cmap=DIV, norm=TwoSlopeNorm(0, -lim, lim), origin="lower")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep"]
    for ax, title in [(a1, "LightGBM absolute error (MAE)"), (a2, "LightGBM signed error, forecast − observed")]:
        ax.set_xticks(range(9), months)
        ax.set_yticks(range(0, 24, 3), [f"{h:02d}:00" for h in range(0, 24, 3)])
        ax.set_xlabel("Origin month (2026)")
        ax.set_ylabel("Local interval-start hour (America/Chicago)")
        ax.set_title(title, fontsize=11)
        ax.grid(False)
    c1 = fig.colorbar(im1, ax=a1, shrink=0.85)
    c1.set_label("MWh per hour")
    c2 = fig.colorbar(im2, ax=a2, shrink=0.85)
    c2.set_label("MWh per hour (blue = under-forecast)")
    fig.suptitle("Where the champion's next-24h errors concentrate (2026 test; each cell = one month × hour, "
                 f"{int(n.min().min())}–{int(n.max().max())} distinct origins)", x=0.01, ha="left", fontsize=11)
    sl = pd.read_csv(TAB / "test2026_slices.csv")
    x = sl[(sl["model"] == "lightgbm") & sl["slice_type"].isin(["high_demand_ex_post", "large_ramp_ex_post"]) & (sl["slice_value"] == "True")]
    txt = " · ".join(f"{r.slice_type.replace('_ex_post', '').replace('_', ' ')} (ex-post): MAE {r.mae:,.0f}, bias {r.bias:+,.0f}, "
                     f"80% cov {r.coverage80 * 100:.0f}% ({r.targets} targets)" for r in x.itertuples())
    fig.text(0.01, -0.02, txt + "\nRealized high-load/ramp labels are known only after the fact; they are diagnostics, not origin-time alerts.",
             fontsize=8.5, color=INK2)
    save(fig, "fig4_error_reliability_heatmap")


def fig5_coverage():
    sm = pd.read_csv(TAB / "test2026_interval_summary_all_variants.csv")
    sm = sm[~sm["variant"].str.endswith("180")]
    by = pd.read_csv(TAB / "test2026_interval_by_step.csv")
    fig, axes = plt.subplots(1, 3, figsize=(17, 5), gridspec_kw={"wspace": 0.3})
    for ax, lvl in zip(axes[:2], (80, 90)):
        for _, r in sm.iterrows():
            fam = "lightgbm" if r["model"].startswith("lightgbm") and r["model"] != "lightgbm_demand_only" else r["model"]
            col = BLUE if fam == "lightgbm" else ORANGE if fam == "chronos2" else "#9a9994"
            mk = "o" if "adj" in r["variant"] else ("s" if "raw" in r["variant"] else "D")
            ax.scatter(r[f"mean_width{lvl}"], r[f"coverage{lvl}"] * 100, color=col, marker=mk, s=46, zorder=3,
                       edgecolor=SURF, linewidth=1.5)
            key = (r["model"], r["variant"])
            name = {"lightgbm_quantile": "LGBM quantile", "lightgbm": "LGBM", "chronos2": "Chronos-2",
                    "weekly_seasonal": "Weekly"}.get(r["model"], "")
            lab = {"native_raw": "raw native", "native_adj90": "native + adj. (locked)", "resid90": "residual"}[r["variant"]]
            xy = (r[f"mean_width{lvl}"], r[f"coverage{lvl}"] * 100)
            callout = {("lightgbm", "resid90"): 0.84, ("lightgbm_quantile", "native_adj90"): 0.76,
                       ("chronos2", "native_adj90"): 0.68, ("chronos2", "resid90"): 0.60}
            if key in callout:
                ax.annotate(f"{name} {lab}", xy, xytext=(0.48, callout[key]), textcoords="axes fraction", fontsize=7.5,
                            color=INK2, va="center", arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.6))
            elif key in (("lightgbm_quantile", "native_raw"), ("chronos2", "native_raw")):
                ax.annotate(f"{name} {lab}", xy, xytext=(6, -3), textcoords="offset points", fontsize=7.5, color=INK2)
            elif key == ("weekly_seasonal", "resid90"):
                ax.annotate(f"{name} {lab}", xy, xytext=(-4, 8), textcoords="offset points", fontsize=7.5, color=INK2, ha="right")
        ax.axhline(lvl, color=INK2, lw=0.9, ls="--")
        ax.set_xlabel(f"Mean {lvl}% interval width, MWh per hour")
        ax.set_ylabel(f"Empirical coverage of nominal {lvl}% (%)")
        ax.set_title(f"{lvl}% intervals: coverage vs width", fontsize=11)
    ax = axes[2]
    for (m, v), col, ls in [(("lightgbm_quantile", "native_adj90"), BLUE, "-"), (("lightgbm_quantile", "native_raw"), BLUE, ":"),
                            (("chronos2", "native_adj90"), ORANGE, "-"), (("chronos2", "native_raw"), ORANGE, ":")]:
        d = by[(by["model"] == m) & (by["variant"] == v)].sort_values("step")
        ax.plot(d["step"] - 24, d["coverage80"] * 100, color=col, ls=ls, lw=1.8)
        yoff = {("lightgbm_quantile", "native_adj90"): -1.2, ("chronos2", "native_adj90"): 1.2,
                ("lightgbm_quantile", "native_raw"): -1.2, ("chronos2", "native_raw"): 1.2}[(m, v)]
        ax.text(24.4, d["coverage80"].iloc[-1] * 100 + yoff, ("LGBM q " if m.startswith("light") else "Chronos-2 ") +
                ("adj." if "adj" in v else "raw"), fontsize=7.5, color=INK2, va="center")
    ax.axhline(80, color=INK2, lw=0.9, ls="--")
    ax.set_xlim(1, 30)
    ax.set_xlabel("Hours after origin (scored step − 24)")
    ax.set_ylabel("Empirical 80% coverage (%)")
    ax.set_title("80% coverage by lead (raw vs locked adjusted)", fontsize=11)
    fig.suptitle("Uncertainty on the 2026 test: raw native quantiles under-cover; past-only adjustment restores marginal "
                 "coverage at the cost of width (circle = adjusted, square = raw, diamond = residual)", x=0.01, ha="left", fontsize=11)
    fig.text(0.01, -0.03, "Marginal hourly coverage only; whole-day (all 24 h) coverage of the locked LightGBM 80% interval was 42%. "
             "Blue = LightGBM family, orange = Chronos-2, gray = other point models with residual intervals.", fontsize=8.5, color=INK2)
    save(fig, "fig5_coverage_vs_width")


def fig6_compute():
    pm = pd.read_csv(TAB / "test2026_point_metrics.csv").set_index("model")
    preq = json.loads((TAB / "test_prequential_summary.json").read_text())
    rt = json.loads((EVIDENCE / "m7" / "runtime_test.json").read_text())
    rows = []
    for m in ["weekly_seasonal", "daily_seasonal", "ridge", "harmonic_ar1", "lightgbm", "lightgbm_demand_only"]:
        rows.append((m, preq[m]["wall_seconds"]))
    rows.append(("chronos2", rt["total_inference_seconds"] + rt["load_seconds"]))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(14, 4.8), gridspec_kw={"width_ratios": [1.4, 1], "wspace": 0.55})
    for m, sec in rows:
        col = BLUE if m == "lightgbm" else ORANGE if m == "chronos2" else AQUA if m == "weekly_seasonal" else "#9a9994"
        x = max(sec, 0.05)
        a1.scatter(x, pm.loc[m, "mae"], color=col, s=60, zorder=3, edgecolor=SURF, linewidth=2)
        dy = {"chronos2": -12, "lightgbm_demand_only": 6, "lightgbm": -12}.get(m, 4)
        dx = -6 if m in ("chronos2",) else 6
        a1.annotate(f"{NAMES[m]}  ({sec:.1f} s)", (x, pm.loc[m, "mae"]), xytext=(dx, dy), textcoords="offset points",
                    fontsize=8, color=INK2, ha="right" if dx < 0 else "left")
    a1.set_xscale("log")
    a1.set_xlim(0.03, 1500)
    a1.set_xlabel("Wall time for all 273 test origins incl. 9 monthly refits, seconds (log; CPU, 4 threads)")
    a1.set_ylabel("Test MAE, MWh per hour")
    a1.set_title("Accuracy vs compute (M1 Pro CPU)", fontsize=11)
    rss = [("Classical pipeline\n(one process, all models)", None), ("Chronos-2 inference\nprocess", rt["ru_maxrss_bytes"] / 2**30)]
    import mlflow
    from gridwatch.tracking import tracking_uri
    mlflow.set_tracking_uri(tracking_uri())
    runs = mlflow.search_runs(search_all_experiments=True, filter_string="tags.stage = 'test'")
    runs = runs[runs["tags.model_family"].notna() & (runs["tags.model_family"] != "chronos2")]
    classical_peak = runs["metrics.peak_rss_bytes"].max() / 2**30
    vals = [classical_peak, rt["ru_maxrss_bytes"] / 2**30]
    a2.barh([0, 1], vals, color=["#9a9994", ORANGE], height=0.5)
    for i, v in enumerate(vals):
        a2.text(v + 0.03, i, f"{v:.2f} GiB", va="center", fontsize=9)
    a2.set_yticks([0, 1], [r[0] for r in rss], fontsize=8.5)
    a2.set_xlabel("Peak resident memory, GiB")
    a2.set_title("Peak process memory", fontsize=11)
    a2.grid(axis="y", visible=False)
    a2.set_xlim(0, max(vals) * 1.35)
    fig.text(0.01, -0.06, f"Chronos-2 one-time costs, not in wall time above: weight download 13.7 s (478 MB, network-dependent); "
             f"model load {rt['load_seconds']:.1f} s is included; warm inference {rt['warm_mean_seconds'] * 1000:.0f} ms per origin.\n"
             "LightGBM time includes early-stopping fit + refit each month; quantile models (5 more fits per month) are not included.",
             fontsize=8.5, color=INK2)
    save(fig, "fig6_runtime_memory_vs_accuracy")


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    for f in (fig1_history, fig2_alignment, fig3_comparison, fig4_heatmap, fig5_coverage, fig6_compute):
        f()
        print("done", f.__name__)
