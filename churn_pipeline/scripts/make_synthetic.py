"""Genera un dataset sintético con la forma del de DMEyF para probar el pipeline.
    python scripts/make_synthetic.py data/raw/sintetico.csv.gz --clients 20000
"""
import argparse
from pathlib import Path

import numpy as np
import polars as pl

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--clients", type=int, default=20_000)
a = ap.parse_args()
rng = np.random.default_rng(0)

months = [y * 100 + m for y in (2021, 2022) for m in range(1, 13)][:20]   # 202101..202208
n = a.clients
leave_at = np.where(rng.random(n) < 0.35, rng.integers(3, len(months) + 3, n), 10**6)  # índice del mes en que se va
base_saldo = rng.lognormal(10, 1, n)
rows = []
for t, fm in enumerate(months):
    alive = leave_at > t
    ids = np.arange(n)[alive]
    left = leave_at[alive] - t                       # meses que le quedan
    risk = np.clip(3 - left, 0, 3) / 3               # 0 lejos de la baja, 1 en el mes previo
    infl = 1.04 ** t                                 # inflación mensual 4 %
    saldo = base_saldo[alive] * infl * (1 - 0.6 * risk) * rng.lognormal(0, 0.2, len(ids))
    consumo = saldo * rng.uniform(0.05, 0.4, len(ids)) * (1 - 0.5 * risk)
    clase = np.where(left == 1, "BAJA+1", np.where(left == 2, "BAJA+2", "CONTINUA"))
    d = {
        "numero_de_cliente": ids, "foto_mes": np.full(len(ids), fm),
        "cliente_antiguedad": t + rng.integers(1, 200, len(ids)),
        "mcuentas_saldo": saldo,
        "mpayroll": np.where(rng.random(len(ids)) < 0.6 * (1 - 0.7 * risk), saldo * 0.3, 0.0),
        "mtarjeta_visa_consumo": consumo,
        "Visa_mlimitecompra": base_saldo[alive] * infl * 2,
        "ctrx_quarter": rng.poisson(30 * (1 - 0.8 * risk)),
        "cproductos": rng.integers(1, 10, len(ids)),
        "mcomisiones": rng.gamma(2, 500, len(ids)) * infl,
        "Master_mconsumospesos": consumo * rng.uniform(0, 1, len(ids)),
        "chomebanking_transacciones": rng.poisson(10 * (1 - 0.5 * risk)),
        "clase_ternaria": clase,
    }
    for j in range(15):
        d[f"ruido_{j}"] = rng.normal(0, 1, len(ids))
    if fm == 202106:
        d["ctrx_quarter"] = np.zeros(len(ids), dtype=int)   # variable "rota" ese mes
    rows.append(pl.DataFrame(d))
df = pl.concat(rows)
# Como en los datos reales: el último mes no tiene clase y el penúltimo (mes intermedio)
# sólo tiene BAJA+1 (la BAJA+2 necesita un mes más).
cl = pl.col("clase_ternaria")
df = df.with_columns(
    pl.when(pl.col("foto_mes") == months[-1]).then(None)
      .when(pl.col("foto_mes") == months[-2]).then(pl.when(cl == "BAJA+1").then(cl))
      .otherwise(cl).alias("clase_ternaria"))
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
df.write_csv(a.out) if not a.out.endswith(".gz") else df.write_csv(a.out.removesuffix(".gz")) 
if a.out.endswith(".gz"):
    import gzip, shutil
    with open(a.out.removesuffix(".gz"), "rb") as fi, gzip.open(a.out, "wb") as fo:
        shutil.copyfileobj(fi, fo)
    Path(a.out.removesuffix(".gz")).unlink()
print(df.shape, df.group_by("clase_ternaria").len())
