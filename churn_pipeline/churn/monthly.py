"""Pipeline 2 — ciclo mensual (< 15 min).

    python -m churn.monthly data/raw/mes_202209.csv --config config/monthly.yaml

Cuando llega el mes M:
  1. Se agrega M al dataset Parquet (una partición nueva).
  2. Se recalcula clase_ternaria de M-2 y M-1: ahora se sabe si esos clientes siguieron.
  3. Se mide la ganancia REAL de la predicción que hicimos para M-2 (monitoreo).
  4. Se corre el perfil mensual (calidad + features + recalibración + predicción de M).
     - evaluate: modelo entrenado hasta M-4, medido en M-2 → recalibra el k de envíos.
     - final   : modelo entrenado hasta M-2 → envíos para M.
  5. Se guardan métricas en el historial y se disparan alertas.
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
import polars as pl

from . import features, quality, train  # noqa: F401  (registra pasos)
from .core import load_config, run
from .ingest import append_month, relabel
from .utils import add_months, ganancia_curve

log = logging.getLogger("churn")


# --------------------------------------------------------------------------- #
# Monitoreo
# --------------------------------------------------------------------------- #
def real_performance(cfg: dict, month: int) -> dict:
    """Ganancia real de los envíos que se hicieron para `month` (ahora con etiqueta)."""
    d, b = cfg["data"], cfg["business"]
    pred_f = Path(cfg["monitoring"]["dir"]) / "predictions" / f"{month}.parquet"
    if not pred_f.exists():
        return {}
    pred = pl.read_parquet(pred_f)
    lab = pl.read_parquet(Path(d["parquet_path"]) / f"{d['month_col']}={month}" / "*.parquet",
                          columns=[d["id_col"], d["target_col"]])
    j = pred.join(lab, on=d["id_col"], how="left")
    y = (j[d["target_col"]] == "BAJA+2").fill_null(False).to_numpy().astype(int)
    sent = j["Predicted"].to_numpy() == 1
    real = float(np.sum(np.where(y[sent] == 1, b["gain"], -b["cost"])))
    best = float(ganancia_curve(y, j["score"].to_numpy(), b["gain"], b["cost"]).max())
    return {"real_month": month, "real_ganancia": real, "real_ganancia_optima": best,
            "real_eficiencia": real / best if best > 0 else None, "real_envios": int(sent.sum())}


def check_alerts(row: dict, hist: pl.DataFrame, rules: dict) -> list[str]:
    alerts = []
    if row.get("total_secs", 0) > rules.get("max_secs", 720):
        alerts.append(f"Ciclo lento: {row['total_secs']:.0f}s > {rules['max_secs']}s")
    if row.get("drifted_vars", 0) > rules.get("max_drifted_vars", 5):
        alerts.append(f"Drift: {row['drifted_vars']} variables con PSI alto")
    if row.get("broken_vars_new", 0) > 0 and rules.get("alert_broken", True):
        alerts.append(f"Variables rotas en el mes nuevo: {row['broken_vars_list']}")
    if row.get("null_jumps", 0) > 0:
        alerts.append(f"Saltos de nulos: {row['null_jumps']} variable-mes")
    col = "test_ganancia"
    if hist.height >= 3 and col in hist.columns and row.get(col) is not None:
        ref = hist[col].tail(rules.get("window", 6)).mean()
        if ref and row[col] < (1 - rules.get("max_ganancia_drop", 0.2)) * ref:
            alerts.append(f"Ganancia en test cayó: {row[col]:,.0f} vs media {ref:,.0f}")
    if row.get("real_eficiencia") is not None and row["real_eficiencia"] < rules.get("min_eficiencia", 0.7):
        alerts.append(f"Eficiencia real baja en {row['real_month']}: {row['real_eficiencia']:.0%}")
    return alerts


def notify(alerts: list[str], cfg: dict) -> None:
    for a in alerts:
        log.warning(f"[ALERTA] {a}")
    # Enganchar acá el canal real (mail / Telegram / Slack) leyendo cfg["monitoring"]["notify"].


# --------------------------------------------------------------------------- #
# Ciclo
# --------------------------------------------------------------------------- #
def cycle(new_file: str, config: str, overrides: list[str] | None = None) -> dict:
    t0 = time.perf_counter()
    cfg = load_config(config, overrides)
    d, mon = cfg["data"], cfg["monitoring"]
    pq = Path(d["parquet_path"])

    new_months = append_month(new_file, pq, d["month_col"], d["target_col"])
    M = max(new_months)
    relabel(pq, [add_months(M, -2), add_months(M, -1)], cfg)
    perf = real_performance(cfg, add_months(M, -2))

    # Split automático (ventana móvil de `train_window` meses)
    w = mon.get("train_window", 12)
    test = add_months(M, -2)
    eval_train = [add_months(M, -4 - i) for i in range(w)][::-1]
    final_train = [add_months(M, -2 - i) for i in range(w)][::-1]
    lookback = max(cfg["features"].get("lags", {}).get("n", [0]) + [6])
    inter_eval, inter_final = add_months(M, -3), add_months(M, -1)   # mes intermedio: sólo BAJA+1 conocida
    needed = sorted({add_months(eval_train[0], -i) for i in range(lookback + 1)}
                    | set(eval_train) | set(final_train) | {M, test, inter_eval, inter_final})
    cfg["data"]["months"] = needed
    cfg["train"]["split"].update(train=eval_train, valid=[], test=[test],
                                 final_train=final_train, predict=[M],
                                 inter_eval=[inter_eval], inter_final=[inter_final])

    ctx = run(cfg)

    # Guardar la predicción de M para medirla dentro de 2 meses
    pdir = Path(mon["dir"]) / "predictions"
    pdir.mkdir(parents=True, exist_ok=True)
    pl.read_parquet(ctx.run_dir / "scores.parquet").write_parquet(pdir / f"{M}.parquet")

    broken_now = [v for m_, v in ctx.artifacts.get("broken_vars", []) if m_ == M]
    row = {"foto_mes": M, "run_dir": str(ctx.run_dir), **ctx.metrics, **perf,
           "broken_vars_new": len(broken_now), "broken_vars_list": ",".join(broken_now),
           **{f"t_{k}": v for k, v in ctx.timings.items()},
           "total_secs": round(time.perf_counter() - t0, 1)}
    hist_f = Path(mon["dir"]) / "history.parquet"
    hist = pl.read_parquet(hist_f) if hist_f.exists() else pl.DataFrame()
    alerts = check_alerts(row, hist, mon.get("alerts", {}))
    row["alerts"] = " | ".join(alerts)
    new = pl.DataFrame([row])
    hist = pl.concat([hist, new], how="diagonal_relaxed") if hist.height else new
    hist = hist.unique("foto_mes", keep="last", maintain_order=True)   # reprocesar un mes lo pisa
    hist.write_parquet(hist_f)
    notify(alerts, cfg)
    (ctx.run_dir / "cycle.json").write_text(json.dumps(row, indent=2, default=str))
    log.info(f"[cycle] mes {M} listo en {row['total_secs']}s · {len(alerts)} alertas")
    return row


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    ap.add_argument("new_file")
    ap.add_argument("--config", default="config/monthly.yaml")
    ap.add_argument("overrides", nargs="*")
    a = ap.parse_args()
    print(json.dumps(cycle(a.new_file, a.config, a.overrides), indent=2, default=str))
