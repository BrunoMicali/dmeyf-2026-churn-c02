"""Consistencia de la base: reglas lógicas por fila y por cliente a lo largo del tiempo (totalidad de la base).

Uso: python scripts/consistency.py PARQUET_DIR OUT_DIR

Por fila (cada mes): cantidad vs monto del mismo producto, totales vs sus partes, rangos imposibles.
Por cliente: antigüedad que no avanza de a 1, edad que baja o salta, clientes duplicados,
clientes que "se van" y vuelven (su BAJA+1/BAJA+2 es una etiqueta falsa).
Salidas: reglas_por_mes.csv, reglas_resumen.csv, temporal.csv, consistencia.md
"""
import sys
import time
from pathlib import Path

import polars as pl

ID, MONTH, TARGET = "numero_de_cliente", "foto_mes", "clase_ternaria"
c, lit = pl.col, pl.lit

# (cantidad, [montos]) del mismo producto
PAIRS = [
    ("ctarjeta_debito_transacciones", ["mautoservicio"]), ("ctarjeta_visa_transacciones", ["mtarjeta_visa_consumo"]),
    ("ctarjeta_master_transacciones", ["mtarjeta_master_consumo"]), ("cprestamos_personales", ["mprestamos_personales"]),
    ("cprestamos_prendarios", ["mprestamos_prendarios"]), ("cprestamos_hipotecarios", ["mprestamos_hipotecarios"]),
    ("cplazo_fijo", ["mplazo_fijo_pesos", "mplazo_fijo_dolares"]), ("cinversion1", ["minversion1_pesos", "minversion1_dolares"]),
    ("cinversion2", ["minversion2"]), ("cpayroll_trx", ["mpayroll"]), ("cpayroll2_trx", ["mpayroll2"]),
    ("ccuenta_debitos_automaticos", ["mcuenta_debitos_automaticos"]),
    ("ctarjeta_visa_debitos_automaticos", ["mttarjeta_visa_debitos_automaticos"]),
    ("ctarjeta_master_debitos_automaticos", ["mttarjeta_master_debitos_automaticos"]),
    ("cpagodeservicios", ["mpagodeservicios"]), ("cpagomiscuentas", ["mpagomiscuentas"]),
    ("ccajeros_propios_descuentos", ["mcajeros_propios_descuentos"]), ("ctarjeta_visa_descuentos", ["mtarjeta_visa_descuentos"]),
    ("ctarjeta_master_descuentos", ["mtarjeta_master_descuentos"]), ("ccomisiones_mantenimiento", ["mcomisiones_mantenimiento"]),
    ("ccomisiones_otras", ["mcomisiones_otras"]), ("cforex_buy", ["mforex_buy"]), ("cforex_sell", ["mforex_sell"]),
    ("ctransferencias_recibidas", ["mtransferencias_recibidas"]), ("ctransferencias_emitidas", ["mtransferencias_emitidas"]),
    ("cextraccion_autoservicio", ["mextraccion_autoservicio"]), ("ccheques_depositados", ["mcheques_depositados"]),
    ("ccheques_emitidos", ["mcheques_emitidos"]), ("ccheques_depositados_rechazados", ["mcheques_depositados_rechazados"]),
    ("ccheques_emitidos_rechazados", ["mcheques_emitidos_rechazados"]), ("catm_trx", ["matm"]), ("catm_trx_other", ["matm_other"]),
    ("ccuenta_corriente", ["mcuenta_corriente"]), ("ccaja_ahorro", ["mcaja_ahorro"]),
]


def rules(cols: set[str]) -> dict[str, pl.Expr]:
    r = {}
    for cnt, ms in PAIRS:
        if cnt in cols and all(m in cols for m in ms):
            tot = pl.sum_horizontal([c(m).abs() for m in ms])
            r[f"monto sin cantidad: {cnt}"] = (c(cnt) == 0) & (tot > 0)
            r[f"cantidad sin monto: {cnt}"] = (c(cnt) > 0) & (tot == 0)
    for t in ("Visa", "Master"):
        if {f"{t}_msaldototal", f"{t}_msaldopesos", f"{t}_msaldodolares"} <= cols:
            r[f"{t}: saldo total ≠ pesos + dólares"] = (c(f"{t}_msaldototal") - c(f"{t}_msaldopesos") - c(f"{t}_msaldodolares")).abs() > 1
        if {f"{t}_mconsumototal", f"{t}_mconsumospesos"} <= cols:
            r[f"{t}: consumo total < consumo en pesos"] = c(f"{t}_mconsumototal") < c(f"{t}_mconsumospesos") - 1
        if {f"{t}_mlimitecompra", f"{t}_msaldototal"} <= cols:
            r[f"{t}: saldo > 2 x límite"] = c(f"{t}_msaldototal") > 2 * c(f"{t}_mlimitecompra").abs() + 1
        tarj = "ctarjeta_visa" if t == "Visa" else "ctarjeta_master"
        if {tarj, f"{t}_msaldototal"} <= cols:
            r[f"{t}: resumen de tarjeta sin tener tarjeta"] = (c(tarj) == 0) & c(f"{t}_msaldototal").is_not_null() & (c(f"{t}_msaldototal") != 0)
    if {"cforex", "cforex_buy", "cforex_sell"} <= cols:
        r["cforex ≠ compras + ventas"] = c("cforex") != c("cforex_buy") + c("cforex_sell")
    parts = ["ccajas_consultas", "ccajas_depositos", "ccajas_extracciones", "ccajas_otras"]
    if {"ccajas_transacciones", *parts} <= cols:
        r["ccajas_transacciones ≠ suma de tipos"] = c("ccajas_transacciones") != pl.sum_horizontal([c(p) for p in parts])
    if "cliente_edad" in cols:
        r["edad fuera de 18–100"] = (c("cliente_edad") < 18) | (c("cliente_edad") > 100)
    if "cliente_antiguedad" in cols:
        r["antigüedad < 0"] = c("cliente_antiguedad") < 0
    if "cproductos" in cols:
        r["cproductos <= 0"] = c("cproductos") <= 0
    if {"ctrx_quarter", "ctarjeta_debito_transacciones"} <= cols:
        r["ctrx_quarter < transacciones de débito del mes"] = c("ctrx_quarter") < c("ctarjeta_debito_transacciones")
    neg = [x for x in cols if x.startswith("c") and not x.startswith("cliente") and x != TARGET]
    r["alguna cantidad negativa"] = pl.any_horizontal([c(x) < 0 for x in neg])
    return r


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    months = sorted(int(p.name.split("=")[1]) for p in root.glob(f"{MONTH}=*"))
    rows = []
    for m in months:
        df = pl.read_parquet(root / f"{MONTH}={m}" / "*.parquet")
        R = rules(set(df.columns))
        y2 = (c(TARGET) == "BAJA+2").fill_null(False)
        agg = df.select([e.fill_null(False).sum().alias(k) for k, e in R.items()] +
                        [(e.fill_null(False) & y2).sum().alias("B2|" + k) for k, e in R.items()] +
                        [pl.len().alias("_n"), y2.sum().alias("_b2"), c(ID).is_duplicated().sum().alias("_dup")])
        d = agg.row(0, named=True)
        for k in R:
            rows.append(dict(foto_mes=m, regla=k, filas=d[k], pct=d[k] / d["_n"], b2=d["B2|" + k],
                             tasa_b2_si=d["B2|" + k] / d[k] if d[k] else None, tasa_b2_mes=d["_b2"] / d["_n"]))
        rows.append(dict(foto_mes=m, regla="cliente duplicado en el mes", filas=d["_dup"], pct=d["_dup"] / d["_n"], b2=None,
                         tasa_b2_si=None, tasa_b2_mes=d["_b2"] / d["_n"]))
    P = pl.DataFrame(rows)
    P.write_csv(out / "reglas_por_mes.csv")
    S = P.group_by("regla").agg(c("filas").sum(), c("pct").mean().alias("pct_medio"), c("pct").max().alias("pct_max"),
                                (c("pct") > 0).sum().alias("meses_con_casos"), c("b2").sum(),
                                (c("b2").sum() / c("filas").sum()).alias("tasa_b2_si"),
                                c("tasa_b2_mes").mean().alias("tasa_b2_media")) \
        .with_columns((c("tasa_b2_si") / c("tasa_b2_media")).alias("lift_b2")).sort("filas", descending=True)
    S.write_csv(out / "reglas_resumen.csv")
    print(f"  reglas por fila listas ({time.perf_counter() - t0:.0f}s)", flush=True)

    # ---- consistencia temporal por cliente
    idx = {m: i for i, m in enumerate(months)}
    lz = pl.scan_parquet(str(root / "**" / "*.parquet"), hive_partitioning=True)
    have = set(lz.collect_schema().names())
    K = lz.select(ID, MONTH, TARGET, *[(c(x) if x in have else lit(None, pl.Float32).alias(x))
                                        for x in ("cliente_edad", "cliente_antiguedad")]).collect() \
        .with_columns(c(MONTH).replace_strict(idx, return_dtype=pl.Int32).alias("t")).sort(ID, "t")
    K = K.with_columns(
        (c("t") - c("t").shift(1).over(ID)).alias("dt"),
        (c("cliente_antiguedad") - c("cliente_antiguedad").shift(1).over(ID)).alias("da"),
        (c("cliente_edad") - c("cliente_edad").shift(1).over(ID)).alias("de"),
        c("t").max().over(ID).alias("t_ult"))
    consec = K.filter(c("dt") == 1)
    gaps = K.filter(c("dt") > 1)
    vuelve_b1 = K.filter((c(TARGET) == "BAJA+1") & (c("t_ult") > c("t") + 1))
    vuelve_b2 = K.filter((c(TARGET) == "BAJA+2") & (c("t_ult") > c("t") + 2))
    n_b1, n_b2 = int((K[TARGET] == "BAJA+1").sum()), int((K[TARGET] == "BAJA+2").sum())
    T = pl.DataFrame([
        ("meses consecutivos analizados", consec.height, None),
        ("antigüedad no avanza 1 entre meses consecutivos", int((consec["da"] != 1).sum()), (consec["da"] != 1).mean()),
        ("antigüedad retrocede", int((consec["da"] < 0).sum()), (consec["da"] < 0).mean()),
        ("edad baja", int((consec["de"] < 0).sum()), (consec["de"] < 0).mean()),
        ("edad sube más de 1 en un mes", int((consec["de"] > 1).sum()), (consec["de"] > 1).mean()),
        ("clientes con huecos (faltan meses y vuelven)", gaps[ID].n_unique(), gaps[ID].n_unique() / K[ID].n_unique()),
        ("BAJA+1 que vuelven a la base", vuelve_b1.height, vuelve_b1.height / max(n_b1, 1)),
        ("BAJA+2 que vuelven a la base", vuelve_b2.height, vuelve_b2.height / max(n_b2, 1)),
    ], schema=["control", "casos", "proporcion"], orient="row")
    T.write_csv(out / "temporal.csv")
    vb2_mes = vuelve_b2.group_by(MONTH).len().sort(MONTH).rename({"len": "BAJA+2 que vuelven"})
    dist_gap = gaps.group_by("dt").len().sort("dt").rename({"dt": "meses hasta volver", "len": "casos"})
    vb2_mes.write_csv(out / "bajas2_que_vuelven_por_mes.csv")

    def md(df, n=None):
        d = df if n is None else df.head(n)
        f = lambda k, v: "" if v is None else (f"{v:.3%}" if k in ("pct_medio", "pct_max", "proporcion", "tasa_b2_si", "tasa_b2_media") else  # noqa: E731
                                                (f"{v:.2f}" if isinstance(v, float) else (f"{v:,}" if isinstance(v, int) and k != MONTH else str(v))))
        return "\n".join(["| " + " | ".join(d.columns) + " |", "|" + "---|" * len(d.columns)] +
                         ["| " + " | ".join(f(k, v) for k, v in zip(d.columns, r)) + " |" for r in d.iter_rows()])

    viol = S.filter(c("filas") > 0)
    lines = ["# Consistencia de la base (totalidad)", "",
             f"{len(months)} meses. {len(S)} reglas por fila; {viol.height} con casos. "
             "`lift_b2` = tasa de BAJA+2 entre las filas que violan la regla / tasa media (si es alto, la inconsistencia es señal, no ruido).", "",
             "## Reglas por fila", "", md(viol.select("regla", "filas", "pct_medio", "pct_max", "meses_con_casos", "tasa_b2_si", "lift_b2")), "",
             "## Consistencia en el tiempo (por cliente)", "", md(T), "",
             "Meses que tarda en volver un cliente con hueco:", "", md(dist_gap, 12), "",
             "BAJA+2 falsas (el cliente vuelve) por mes:", "", md(vb2_mes), "",
             f"_Tiempo: {time.perf_counter() - t0:.0f}s_"]
    (out / "consistencia.md").write_text("\n".join(lines))
    print("\n".join(lines[:4]))
    print(f"listo ({time.perf_counter() - t0:.0f}s)")


if __name__ == "__main__":
    main()
