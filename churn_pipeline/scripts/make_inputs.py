"""Arma los archivos mensuales de prueba en el formato de la consigna: <yyyymm>.csv, separador ",",
con encabezado y SIN clase. Se escriben en una carpeta aparte (por defecto ../prod/input_simulado/)
para copiarlos de a uno a input/, igual que en la clase.

Uso: python scripts/make_inputs.py PARQUET_DIR 202001 202006 [--out ../prod/input_simulado]
"""
import argparse
from pathlib import Path

import polars as pl

ap = argparse.ArgumentParser()
ap.add_argument("parquet")
ap.add_argument("desde", type=int)
ap.add_argument("hasta", type=int)
ap.add_argument("--out", default="../prod/input_simulado")
a = ap.parse_args()
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
for p in sorted(Path(a.parquet).glob("foto_mes=*")):
    m = int(p.name.split("=")[1])
    if not a.desde <= m <= a.hasta:
        continue
    df = pl.read_parquet(p / "*.parquet")
    df = df.drop([c for c in ("clase_ternaria",) if c in df.columns])
    df = df.with_columns(pl.lit(m, pl.Int32).alias("foto_mes")) if "foto_mes" not in df.columns else df
    cols = ["numero_de_cliente", "foto_mes"] + [c for c in df.columns if c not in ("numero_de_cliente", "foto_mes")]
    df.select(cols).write_csv(out / f"{m}.csv")
    print(f"{m}.csv: {df.height:,} filas, {len(cols)} columnas")
