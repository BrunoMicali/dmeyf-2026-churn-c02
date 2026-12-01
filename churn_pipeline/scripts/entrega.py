"""Archivos de entrega a partir de un fold ya puntuado (por defecto el modelo final E6 + R2b sobre 202108).

Uso: python scripts/entrega.py config/c02_ladder.yaml --variant R2b --mes 202108 [--extra 9000,10000,12000,13500]

K principal = clip(1,5 · K0, k_range), K0 = clientes con probabilidad calibrada del miembro base > umbral
(p calibrada = p / (p + (1 - p) / β), β = fracción de submuestreo). Escribe, en ../entregas_c02/:
  entrega_<mes>_K<K>.csv     numero_de_cliente,Predicted (1 = estímulo) para TODOS los clientes del mes
  entrega_<mes>_K<k>.csv     una por cada K de --extra (para comparar en el leaderboard)
  ranking_<mes>.csv          numero_de_cliente, posición y puntaje (para elegir otro K sin recalcular)
  resumen_<mes>.md
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn import backtest as bt  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--variant", default="R2b")
ap.add_argument("--mes", type=int, default=202108)
ap.add_argument("--extra", default="9000,10000,12000,13500")
ap.add_argument("--out", default="../entregas_c02")
a = ap.parse_args()
cfg = bt.load_cfg(a.config)
b = cfg["business"]
df = pl.read_parquet(Path(cfg["out"]) / a.variant / f"fold_{a.mes}.parquet")
cols = [c for c in df.columns if c.startswith("r_") and c != "r_timing"]
df = df.with_columns(pl.mean_horizontal(cols).alias("puntaje")).sort("puntaje", descending=True) \
       .with_row_index("posicion", offset=1)
p = df["p_base"].to_numpy()
beta = cfg["undersample"]
k0 = int((p / (p + (1 - p) / beta) > b["prob_threshold"]).sum())
lo, hi = b["k_range"]
K = int(min(max(round(b["k0_mult"] * k0), lo), hi))
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
ks = [K] + [int(x) for x in a.extra.split(",") if x and int(x) != K]
for k in ks:
    df.select(pl.col("numero_de_cliente"), (pl.col("posicion") <= k).cast(pl.Int8).alias("Predicted")) \
      .write_csv(out / f"entrega_{a.mes}_K{k}.csv")
df.select("numero_de_cliente", "posicion", "puntaje").write_csv(out / f"ranking_{a.mes}.csv")
txt = f"""# Entrega {a.mes}

- Modelo: {a.variant} (E6: ensamble base + baja12 + baja1, 3 semillas, entrenado con los 3 meses previos con BAJA+2 conocida,
  + especialista de margen R2b en los puestos 5.000–20.000).
- Clientes en el mes: {df.height:,}.
- K0 (prob. calibrada > {b['prob_threshold']}): {k0:,} → **K = {K:,}** (regla 1,5·K0, rango {lo:,}–{hi:,}).
- Archivos: {', '.join(f'entrega_{a.mes}_K{k}.csv' for k in ks)} (columnas numero_de_cliente, Predicted).
- Ganancia y costo usados: {b['gain']:,} / {b['cost']:,} (valores de C01: confirmar en el reglamento de C02).
"""
(out / f"resumen_{a.mes}.md").write_text(txt, encoding="utf-8")
print(txt)
