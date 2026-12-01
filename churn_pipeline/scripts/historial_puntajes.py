"""Reconstruye state/puntajes_historicos.parquet de un estado ya procesado (desde ahí lo mantiene churn.prod)."""
import sys
import polars as pl
from churn import prod

ctx = prod.Ctx(sys.argv[1] if len(sys.argv) > 1 else "config/prod.yaml")
h = pl.read_parquet(ctx.state / "history.parquet")
f = ctx.state / prod.HIST_F
for m, k in h.select("foto_mes", "K").sort("foto_mes").iter_rows():
    out = ctx.output / f"churn_{m}.csv"
    rows = prod.score_history_rows(ctx, m, int(k))
    if out.exists():   # en producción, lo que realmente se envió
        env = rows.select(prod.ID).join(pl.read_csv(out, columns=[prod.ID, "enviar"]), on=prod.ID, how="left")["enviar"]
        rows = rows.with_columns(env.fill_null(0).cast(pl.Int8).alias("enviar"))
    prod.append_parquet(f, rows, [prod.MONTH, prod.ID])
d = pl.read_parquet(f)
print(d.group_by(prod.MONTH).agg(pl.len(), pl.col("enviar").sum()).sort(prod.MONTH))
print(prod.score_history_cols(ctx, 202007).describe())
