"""Pre vs post pandemia: tasas de baja y variables que cambiaron de nivel.
Uso: python scripts/regimen.py QUALITY_DIR OUT_MD"""
import sys
from pathlib import Path
import polars as pl

q, out = Path(sys.argv[1]), Path(sys.argv[2])
ms = pl.read_csv(q / "month_summary.csv")
vs = pl.read_parquet(q / "var_month_stats.parquet")
broken = set(pl.read_csv(q / "broken_vars.csv")["var"].to_list()) if (q / "broken_vars.csv").exists() else set()
PRE, PAN, POST = (201901, 202002), (202003, 202009), (202010, 999999)
reg = lambda c: pl.when(c <= PRE[1]).then(pl.lit("pre")).when(c >= POST[0]).then(pl.lit("post")).otherwise(pl.lit("pandemia"))
ms = ms.with_columns(reg(pl.col("foto_mes")).alias("regimen"))
res = ms.filter(pl.col("tasa_baja2").is_not_null()).group_by("regimen").agg(
    pl.len().alias("meses"), pl.col("filas").mean().round(0).alias("clientes_prom"),
    (pl.col("tasa_baja1").mean() * 100).round(3).alias("baja1_%"), (pl.col("tasa_baja2").mean() * 100).round(3).alias("baja2_%"),
    (pl.col("altas").mean()).round(0).alias("altas_prom")).sort("regimen")
v = vs.filter(~pl.col("var").is_in(broken)).with_columns(reg(pl.col("foto_mes")).alias("regimen")).filter(pl.col("regimen") != "pandemia")
g = v.group_by(["var", "regimen"]).agg(pl.col("mean").mean().alias("m"), pl.col("std").mean().alias("s"),
                                       pl.col("zero_pct").mean().alias("z"), pl.col("null_pct").mean().alias("nl"))
pre, post = g.filter(pl.col("regimen") == "pre"), g.filter(pl.col("regimen") == "post")
d = pre.join(post, on="var", suffix="_post").with_columns(
    ((pl.col("m_post") - pl.col("m")) / pl.col("s").clip(1e-9)).alias("d_est"),
    ((pl.col("m_post") / pl.col("m").abs().clip(1e-9)) - 1).alias("var_rel"),
    (pl.col("z_post") - pl.col("z")).alias("d_zero")).filter(pl.col("s") > 0)
top = d.with_columns(pl.col("d_est").abs().alias("a")).sort("a", descending=True).head(25)
tz = d.with_columns(pl.col("d_zero").abs().alias("a")).sort("a", descending=True).head(10)
md = ["# Prepandemia vs pospandemia (C02)", "", "Regímenes: pre = 201901–202002, pandemia = 202003–202009 (se excluye de la comparación de variables), post = 202010 en adelante.", "",
      "## Tasas", "", res.to_pandas().to_markdown(index=False), "",
      "## Variables que más cambiaron de nivel (diferencia de medias / desvío dentro del mes)", "",
      top.select("var", pl.col("m").round(3).alias("media_pre"), pl.col("m_post").round(3).alias("media_post"), pl.col("d_est").round(2).alias("d_est"), (pl.col("var_rel") * 100).round(1).alias("cambio_%")).to_pandas().to_markdown(index=False), "",
      "## Variables cuyo % de ceros cambió más (puntos porcentuales)", "",
      tz.select("var", pl.col("z").round(1).alias("ceros_pre_%"), pl.col("z_post").round(1).alias("ceros_post_%"), pl.col("d_zero").round(1).alias("dif_pp")).to_pandas().to_markdown(index=False), "",
      f"Variables con |d| > 0,2: {d.filter(pl.col('d_est').abs() > 0.2).height} de {d.height}; con |d| > 0,5: {d.filter(pl.col('d_est').abs() > 0.5).height}."]
out.write_text("\n".join(md))
print("\n".join(md[:30]))
