"""Simula la llegada mes a mes para probar el Pipeline 2 con los datos sintéticos.
    python scripts/simulate_months.py            # historia hasta 202204; 202205..202208 en data/sim/new
"""
import shutil
from pathlib import Path

import polars as pl

LAST_HIST = 202204
df = pl.scan_parquet("data/parquet/**/*.parquet", hive_partitioning=True).collect()
sim = Path("data/sim")
shutil.rmtree(sim, ignore_errors=True)
(sim / "new").mkdir(parents=True)
# historia: las etiquetas de los últimos 2 meses todavía no se conocen
hist = df.filter(pl.col("foto_mes") <= LAST_HIST).with_columns(
    pl.when(pl.col("foto_mes") >= LAST_HIST - 1).then(None).otherwise(pl.col("clase_ternaria")).alias("clase_ternaria"))
hist.write_parquet(sim / "parquet", partition_by="foto_mes")
for m in sorted(df["foto_mes"].unique().to_list()):
    if m > LAST_HIST:   # los meses nuevos llegan sin clase
        df.filter(pl.col("foto_mes") == m).with_columns(pl.lit(None, pl.String).alias("clase_ternaria")) \
          .write_parquet(sim / "new" / f"{m}.parquet")
print(sorted(p.name for p in (sim / "new").iterdir()))
