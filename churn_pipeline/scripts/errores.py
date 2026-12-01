"""¿Dónde falla el modelo? Análisis de errores del campeón en producción.

Uso: python scripts/errores.py config/prod.yaml [--modelo campeon]

Para cada mes M con BAJA+2 conocida (puntajes fuera de muestra en state/scores/<modelo>/fold_M.parquet,
K usado en state/history.parquet) clasifica a cada cliente en:
  acierto      enviado y BAJA+2 (paga)
  tarde        enviado y BAJA+1 (se va antes de que el estímulo sirva)
  falsa_alarma enviado y CONTINUA
  perdida      BAJA+2 no enviada
  resto        no enviado y no BAJA+2
y describe cada grupo: perfil (medianas y proporciones), qué les pasó después (¿las falsas alarmas se van
más tarde?), a qué distancia del corte quedaron las bajas perdidas, y en qué segmentos se concentran los errores.
Escribe state/errores.md y state/errores_por_cliente.parquet.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import polars as pl
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.utils import add_months  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--modelo")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
cfg = yaml.safe_load(open(a.config, encoding="utf-8"))
S = Path(cfg["root"]) / "state"
model = a.modelo or cfg["champion"]
ID, T = "numero_de_cliente", "clase_ternaria"
H = pl.read_parquet(S / "history.parquet")
Kmes = dict(zip(H["foto_mes"].to_list(), H["K"].to_list()))
data_months = sorted(int(p.name.split("=")[1]) for p in (S / "data").glob("foto_mes=*"))
ids = {}


def present(m):
    if m not in ids:
        ids[m] = set(pl.read_parquet(S / "data" / f"foto_mes={m}" / "*.parquet", columns=[ID])[ID].to_list())
    return ids[m]


VARS = ["cliente_antiguedad", "cliente_edad", "cproductos", "ctrx_quarter", "mcuentas_saldo", "mcaja_ahorro",
        "mpayroll", "ctarjeta_visa_transacciones", "mtarjeta_visa_consumo", "Visa_msaldototal", "Visa_status",
        "Visa_delinquency", "chomebanking_transacciones", "mprestamos_personales", "mactivos_margen"]

rows = []
for f in sorted((S / "scores" / model).glob("fold_*.parquet")):
    m = int(f.stem.split("_")[1])
    if add_months(m, 2) > max(data_months) or m not in Kmes:
        continue
    fr = pl.read_parquet(S / "frames" / f"{m}.parquet")
    if fr[T].drop_nulls().is_in(["BAJA+2"]).sum() == 0:
        continue
    prev = pl.read_parquet(S / "frames" / f"{add_months(m, -1)}.parquet", columns=[ID, "ctrx_quarter", "mcuentas_saldo"]) \
        .rename({"ctrx_quarter": "ctrx_prev", "mcuentas_saldo": "saldo_prev"}) if (S / "frames" / f"{add_months(m, -1)}.parquet").exists() else None
    sc = pl.read_parquet(f)
    cols = [c for c in sc.columns if c.startswith("r_")]
    sc = sc.with_columns(pl.mean_horizontal(cols).alias("s")).sort("s", descending=True).with_row_index("pos", offset=1)
    keep = [ID, T] + [v for v in VARS if v in fr.columns]
    d = sc.select(ID, "pos", *[c for c in ("r_base", "r_baja12", "r_baja1") if c in sc.columns]).join(fr.select(keep), on=ID, how="left")
    if prev is not None:
        d = d.join(prev, on=ID, how="left")
    K = int(Kmes[m])
    d = d.with_columns(pl.lit(m).alias("foto_mes"), pl.lit(K).alias("K"),
                       pl.when((pl.col("pos") <= K) & (pl.col(T) == "BAJA+2")).then(pl.lit("acierto"))
                       .when((pl.col("pos") <= K) & (pl.col(T) == "BAJA+1")).then(pl.lit("tarde"))
                       .when(pl.col("pos") <= K).then(pl.lit("falsa_alarma"))
                       .when(pl.col(T) == "BAJA+2").then(pl.lit("perdida")).otherwise(pl.lit("resto")).alias("grupo"))
    # qué pasó después: ¿se fue en M+3..M+5? (sólo con meses disponibles)
    later = [add_months(m, k) for k in (3, 4, 5) if add_months(m, k) in data_months]
    if later:
        gone = set().union(*[present(add_months(m, 2)) - present(x) for x in later])
        d = d.with_columns(pl.col(ID).is_in(list(gone)).alias("se_va_3a5m"), pl.lit(len(later)).alias("meses_vistos"))
    rows.append(d)
D = pl.concat(rows, how="diagonal_relaxed")
D.write_parquet(S / "errores_por_cliente.parquet")
months = sorted(D["foto_mes"].unique().to_list())
pand = [202002]                       # mes de la cuarentena (bajas anómalas): se informa aparte


def md(df):
    f = lambda v: "" if v is None else (f"{v:,.2f}" if isinstance(v, float) else (f"{v:,}" if isinstance(v, int) else str(v)))  # noqa: E731
    return "\n".join(["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)] +
                     ["| " + " | ".join(f(x) for x in r) + " |" for r in df.iter_rows()])


L = [f"# ¿Dónde falla el modelo? ({model})", "",
     f"Meses con resultado conocido: {months[0]}–{months[-1]} ({len(months)} meses). Enviado = posición ≤ K usado ese mes.", ""]

# 1. composición mes a mes
comp = D.group_by("foto_mes", "grupo").len().pivot(on="grupo", index="foto_mes", values="len").fill_null(0).sort("foto_mes")
comp = comp.with_columns((pl.col("acierto") / (pl.col("acierto") + pl.col("perdida"))).round(3).alias("cobertura_b2"),
                         (pl.col("acierto") / (pl.col("acierto") + pl.col("tarde") + pl.col("falsa_alarma"))).round(4).alias("precision"))
L += ["## 1. Composición de los envíos y de las BAJA+2", "",
      md(comp.select("foto_mes", "acierto", "tarde", "falsa_alarma", "perdida", "cobertura_b2", "precision")), ""]
tot = comp.filter(~pl.col("foto_mes").is_in(pand)).select(pl.col("acierto", "tarde", "falsa_alarma", "perdida").sum()).row(0, named=True)
env = tot["acierto"] + tot["tarde"] + tot["falsa_alarma"]
L += [f"Sin {pand[0]}: de cada 1.000 envíos, {1000 * tot['acierto'] / env:.0f} son BAJA+2, {1000 * tot['tarde'] / env:.0f} BAJA+1 y "
      f"{1000 * tot['falsa_alarma'] / env:.0f} CONTINUA. Se captura el {tot['acierto'] / (tot['acierto'] + tot['perdida']):.0%} de las BAJA+2.", ""]

# 2. costo de cada error
G, C = cfg["business"]["gain"], cfg["business"]["cost"]
cost_fa, cost_t, cost_p = tot["falsa_alarma"] * C / 1e6, tot["tarde"] * C / 1e6, tot["perdida"] * G / 1e6
L += ["## 2. Cuánto cuesta cada error (sin el mes de cuarentena, acumulado)", "",
      f"- Falsas alarmas: {tot['falsa_alarma']:,} envíos × 27.500 = **{cost_fa:,.0f} M** de costo.",
      f"- Envíos tarde (BAJA+1): {tot['tarde']:,} × 27.500 = **{cost_t:,.0f} M**.",
      f"- Bajas perdidas: {tot['perdida']:,} × 1.072.500 = **{cost_p:,.0f} M** de ganancia no capturada "
      "(no todas son alcanzables: capturarlas exige mandar muchos más envíos).", ""]

# 3. ¿qué pasa después con las falsas alarmas?
if "se_va_3a5m" in D.columns:
    fa = D.filter(pl.col("meses_vistos") == 3).group_by("grupo").agg(pl.col("se_va_3a5m").mean().alias("se_va_en_3_a_5_meses"),
                                                                       pl.len().alias("clientes")).sort("grupo")
    L += ["## 3. ¿Las falsas alarmas eran bajas tempranas?", "",
          "Proporción que deja el banco entre M+3 y M+5 (meses con los 3 meses posteriores disponibles):", "", md(fa), ""]

# 4. bajas perdidas: ¿cerca o lejos del corte?
pp = D.filter((pl.col("grupo") == "perdida") & ~pl.col("foto_mes").is_in(pand)).with_columns((pl.col("pos") / pl.col("K")).alias("x"))
bins = pp.select(cerca_K_a_2K=(pl.col("x") <= 2).sum(), media_2K_a_5K=((pl.col("x") > 2) & (pl.col("x") <= 5)).sum(),
                 lejos_mas_de_5K=(pl.col("x") > 5).sum(), total=pl.len())
L += ["## 4. Bajas perdidas: ¿a qué distancia del corte quedaron?", "", md(bins), "",
      "Las cercanas al corte se recuperan con un mejor orden en el margen; las lejanas son bajas 'silenciosas': "
      "el modelo no vio ninguna señal.", ""]

# 5. perfiles
num = [v for v in VARS if v in D.columns and v not in ("Visa_status", "Visa_delinquency")]
prof = D.filter(~pl.col("foto_mes").is_in(pand)).with_columns(
    pl.when(pl.col("grupo") == "perdida").then(pl.when(pl.col("pos") / pl.col("K") > 5).then(pl.lit("perdida_lejos"))
                                               .otherwise(pl.lit("perdida_cerca"))).otherwise(pl.col("grupo")).alias("grupo"))
agg = prof.group_by("grupo").agg(pl.len().alias("n"), *[pl.col(v).median().round(1).alias(v) for v in num],
                                 (pl.col("mpayroll") > 0).mean().round(3).alias("cobra_sueldo"),
                                 (pl.col("ctrx_quarter") - pl.col("ctrx_prev")).median().alias("delta_ctrx"),
                                 ((pl.col("Visa_delinquency") > 0).mean().round(3).alias("visa_mora")) if "Visa_delinquency" in D.columns else pl.lit(None).alias("visa_mora"),
                                 pl.col("r_baja1").median().round(3).alias("rango_modelo_baja1") if "r_baja1" in D.columns else pl.lit(None).alias("rango_modelo_baja1"))
order = ["acierto", "tarde", "falsa_alarma", "perdida_cerca", "perdida_lejos", "resto"]
agg = agg.with_columns(pl.col("grupo").replace_strict({g: i for i, g in enumerate(order)}, default=9).alias("_o")).sort("_o").drop("_o")
L += ["## 5. Perfil de cada grupo (medianas; sin el mes de cuarentena)", "",
      "`perdida_cerca` = BAJA+2 no enviada a menos de 5K del corte; `perdida_lejos` = más allá.", "",
      md(agg.select("grupo", "n", "cliente_antiguedad", "cliente_edad", "cproductos", "ctrx_quarter", "delta_ctrx",
                    "mcuentas_saldo", "mcaja_ahorro", "cobra_sueldo", "mpayroll", "mtarjeta_visa_consumo", "visa_mora",
                    "rango_modelo_baja1")), ""]

# 6. segmentos: cobertura y precisión
seg = prof.with_columns(
    pl.when(pl.col("cliente_antiguedad") < 12).then(pl.lit("1. < 1 año")).when(pl.col("cliente_antiguedad") < 36)
      .then(pl.lit("2. 1-3 años")).when(pl.col("cliente_antiguedad") < 120).then(pl.lit("3. 3-10 años")).otherwise(pl.lit("4. > 10 años")).alias("antiguedad"),
    pl.when(pl.col("mpayroll") > 0).then(pl.lit("con sueldo")).otherwise(pl.lit("sin sueldo")).alias("sueldo"),
    pl.when(pl.col("ctrx_quarter") <= 10).then(pl.lit("1. ≤ 10 trx")).when(pl.col("ctrx_quarter") <= 50)
      .then(pl.lit("2. 11-50 trx")).otherwise(pl.lit("3. > 50 trx")).alias("actividad"))


def segt(col):
    g = seg.group_by(col).agg(
        (pl.col("grupo") == "acierto").sum().alias("aciertos"),
        ((pl.col("grupo") == "acierto") | pl.col("grupo").str.starts_with("perdida")).sum().alias("bajas2"),
        pl.col("grupo").is_in(["acierto", "tarde", "falsa_alarma"]).sum().alias("enviados"),
        (pl.col("grupo") == "tarde").sum().alias("tarde"), pl.len().alias("clientes")).sort(col)
    return g.with_columns((pl.col("aciertos") / pl.col("bajas2")).round(3).alias("cobertura"),
                          (pl.col("aciertos") / pl.col("enviados")).round(4).alias("precision"),
                          (pl.col("bajas2") / pl.col("clientes")).round(4).alias("tasa_b2"))


L += ["## 6. ¿En qué segmentos se concentran los errores?", ""]
for col in ("antiguedad", "sueldo", "actividad"):
    L += [f"### Por {col}", "", md(segt(col)), ""]
txt = "\n".join(L)
(S / "errores.md").write_text(txt, encoding="utf-8")
print(txt)
