"""EDA sobre la TOTALIDAD de la base, columna por columna (memoria acotada, reanudable).

Uso: python scripts/eda.py PARQUET_DIR OUT_DIR [--max-seconds 150]
     (si imprime [pausa], volver a correr el mismo comando)

Cada variable se lee completa (todas las filas de todos los meses) junto con la clase:
AUC exacto para BAJA+2 vs resto (total / pre / pandemia / post), nulos, ceros y medianas por clase.
Después, correlación de Spearman exacta entre las 60 variables más predictivas (rangos en disco).
Salidas: panel.csv, tipos.csv, auc_univariado.csv, perfil_clase.csv, correlaciones.csv, eda.md
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import rankdata

ID, MONTH, TARGET = "numero_de_cliente", "foto_mes", "clase_ternaria"
DATES = ["Visa_fultimo_cierre", "Master_fultimo_cierre", "Visa_Fvencimiento", "Master_Fvencimiento",
         "Visa_fechaalta", "Master_fechaalta", "Visa_Finiciomora", "Master_Finiciomora"]
PRE_END, POST_START = 202002, 202010
CLASSES = ["BAJA+1", "BAJA+2", "CONTINUA"]
NTOP = 60


def familia(c: str) -> str:
    if c.startswith(("Visa_", "Master_")):
        return "tarjeta (resumen Visa/Master)"
    if c.startswith("cliente_") or c in ("active_quarter", "cliente_vip", "internet"):
        return "perfil del cliente"
    if c.startswith("m"):
        return "monto ($)"
    if c.startswith("c"):
        return "cantidad"
    if c.startswith("t"):
        return "tenencia (flag)"
    return "otra"


def auc(x: np.ndarray, y: np.ndarray) -> float:
    ok = ~np.isnan(x)
    x, y = x[ok], y[ok]
    npos = int(y.sum())
    nneg = len(y) - npos
    if npos < 20 or nneg < 20:
        return float("nan")
    r = rankdata(x)
    return float((r[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def md_table(df: pl.DataFrame, n: int | None = None) -> str:
    d = df if n is None else df.head(n)
    plain = {MONTH, "desde", "hasta", "meses"}
    fmt = lambda c, v: "" if v is None else (f"{v:,.3f}" if isinstance(v, float) else  # noqa: E731
                                              (f"{v:,}" if isinstance(v, int) and c not in plain else str(v)))
    return "\n".join(["| " + " | ".join(d.columns) + " |", "|" + "---|" * len(d.columns)] +
                     ["| " + " | ".join(fmt(c, v) for c, v in zip(d.columns, row)) + " |" for row in d.iter_rows()])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parquet")
    ap.add_argument("out")
    ap.add_argument("--max-seconds", type=float, default=150)
    a = ap.parse_args()
    t0 = time.perf_counter()
    out = Path(a.out)
    cache = out / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    src = pl.scan_parquet(str(Path(a.parquet) / "**" / "*.parquet"), hive_partitioning=True)
    late = lambda: time.perf_counter() - t0 > a.max_seconds  # noqa: E731

    # ---------- 1. base: clase y mes de todas las filas
    bf = cache / "base.npz"
    if not bf.exists():
        b = src.select(ID, MONTH, TARGET).collect()
        cls = b[TARGET].fill_null("SIN_CLASE").to_numpy().astype("<U9")
        np.savez(bf, mes=b[MONTH].to_numpy(), cls=cls)
        per = b.group_by(ID).agg(pl.len().alias("meses"))
        months = sorted(b[MONTH].unique().to_list())
        pl.DataFrame({"filas": [b.height], "clientes_unicos": [per.height], "meses": [len(months)],
                      "desde": [months[0]], "hasta": [months[-1]],
                      "meses_por_cliente_media": [round(per["meses"].mean(), 1)],
                      "clientes_todos_los_meses": [int((per["meses"] == len(months)).sum())],
                      "clientes_un_solo_mes": [int((per["meses"] == 1).sum())]}).write_csv(out / "panel.csv")
        per.group_by("meses").len().sort("meses").rename({"len": "clientes"}).write_csv(out / "meses_por_cliente.csv")
        b.with_columns(pl.col(TARGET).fill_null("sin_clase")).group_by(MONTH, TARGET).len().pivot(on=TARGET, index=MONTH, values="len").sort(MONTH).select(MONTH, *[c for c in ["BAJA+1", "BAJA+2", "CONTINUA", "sin_clase"] if c in b[TARGET].fill_null("sin_clase").unique().to_list()]).write_csv(out / "clases_por_mes.csv")
        del b, per
        print(f"  base lista ({time.perf_counter() - t0:.0f}s)", flush=True)
    z = np.load(bf)
    mes, cls = z["mes"], z["cls"]
    lab = cls != "SIN_CLASE"
    y = (cls == "BAJA+2").astype(np.int8)
    win = {"total": lab, "pre": lab & (mes <= PRE_END), "pandemia": lab & (mes > PRE_END) & (mes < POST_START),
           "post": lab & (mes >= POST_START)}
    feats = [c for c, t in src.collect_schema().items() if c not in (ID, MONTH, TARGET) and c not in DATES and t.is_numeric()]

    # ---------- 2. una variable por vez, todas las filas
    for c in feats:
        f = cache / f"v_{c}.json"
        if f.exists():
            continue
        if late():
            print("[pausa] volvé a correr el mismo comando para continuar")
            return
        x = src.select(pl.col(c).cast(pl.Float64)).collect().to_series().to_numpy()
        r = dict(var=c, familia=familia(c), nulos_total=float(np.isnan(x).mean()),
                 ceros_total=float((x == 0).mean()), n_unicos=int(len(np.unique(x[~np.isnan(x)]))))
        for w, m in win.items():
            r[f"auc_{w}"] = auc(x[m], y[m])
        for k in CLASSES:
            xm = x[cls == k]
            r[f"mediana_{k}"] = float(np.nanmedian(xm)) if (~np.isnan(xm)).any() else None
            r[f"nulos_{k}"] = float(np.isnan(xm).mean())
            r[f"ceros_{k}"] = float((xm == 0).mean())
        f.write_text(json.dumps(r))
    A = pl.DataFrame([json.loads((cache / f"v_{c}.json").read_text()) for c in feats]).with_columns(
        (pl.col("auc_total") - 0.5).abs().alias("fuerza"),
        (pl.col("auc_post") - pl.col("auc_pre")).alias("cambio_pre_post")).sort("fuerza", descending=True, nulls_last=True)
    A.write_csv(out / "auc_univariado.csv")
    print(f"  variables listas: {len(feats)} ({time.perf_counter() - t0:.0f}s)", flush=True)

    # ---------- 3. Spearman exacto entre las NTOP más predictivas (rangos en disco)
    top = A.filter(pl.col("fuerza").is_not_null())["var"].head(NTOP).to_list()
    n = len(mes)
    rk = np.lib.format.open_memmap(cache / "ranks.npy", mode="r+" if (cache / "ranks.npy").exists() else "w+",
                                   dtype=np.float32, shape=(n, len(top)))
    done_f = cache / "ranks_done.json"
    done = json.loads(done_f.read_text()) if done_f.exists() else []
    for j, c in enumerate(top):
        if c in done:
            continue
        if late():
            rk.flush()
            print("[pausa] volvé a correr el mismo comando para continuar")
            return
        x = src.select(pl.col(c).cast(pl.Float64)).collect().to_series().to_numpy()
        r = np.full(n, np.nan)
        ok = ~np.isnan(x)
        r[ok] = rankdata(x[ok]) / ok.sum()
        r[~ok] = np.nanmean(r) if ok.any() else 0.5
        rk[:, j] = r.astype(np.float32)
        done.append(c)
        rk.flush()
        done_f.write_text(json.dumps(done))
    cf = cache / "corr.npy"
    if not cf.exists():
        k = len(top)
        s, ss, xy = np.zeros(k), np.zeros(k), np.zeros((k, k))
        for i in range(0, n, 500_000):
            blk = np.asarray(rk[i:i + 500_000], dtype=np.float64)
            s += blk.sum(0)
            xy += blk.T @ blk
        mu = s / n
        cov = xy / n - np.outer(mu, mu)
        sd = np.sqrt(np.diag(cov))
        np.save(cf, cov / np.outer(sd, sd))
    C = np.load(cf)
    pairs = [(top[i], top[j], float(C[i, j])) for i in range(len(top)) for j in range(i + 1, len(top)) if abs(C[i, j]) >= 0.9]
    corr = pl.DataFrame(pairs, schema=["var_a", "var_b", "spearman"], orient="row").sort("spearman", descending=True)
    corr.write_csv(out / "correlaciones.csv")

    # ---------- 4. informe
    panel = pl.read_csv(out / "panel.csv")
    mpc = pl.read_csv(out / "meses_por_cliente.csv")
    cpm = pl.read_csv(out / "clases_por_mes.csv")
    tot = {k: int((cls == k).sum()) for k in CLASSES + ["SIN_CLASE"]}
    fam = A.group_by("familia").agg(pl.len().alias("variables"), pl.col("fuerza").mean().round(3).alias("fuerza_media"),
                                    (pl.col("fuerza") > 0.1).sum().alias("con_fuerza_>0,10")).sort("variables", descending=True)
    flips = A.filter(((pl.col("auc_pre") - 0.5) * (pl.col("auc_post") - 0.5) < 0) & (pl.col("fuerza") > 0.03))
    moved = A.filter(pl.col("cambio_pre_post").abs() > 0.05).sort(pl.col("cambio_pre_post").abs(), descending=True)
    prof = A.select("var", *[pl.col(f"mediana_{k}").round(1).alias(k) for k in CLASSES],
                    *[(pl.col(f"ceros_{k}") * 100).round(1).alias(f"ceros_{k}_%") for k in CLASSES])
    prof.write_csv(out / "perfil_clase.csv")
    lab_n = sum(tot[k] for k in CLASSES)
    lines = [
        "# EDA · base de la segunda competencia (totalidad de la base)", "",
        md_table(panel), "",
        f"{len(feats)} variables numéricas analizadas (se excluyen las 8 fechas de tarjetas).", "",
        "## Clases", "",
        f"Filas con clase: {lab_n:,}. BAJA+2 {tot['BAJA+2']:,} ({tot['BAJA+2'] / lab_n:.3%}), BAJA+1 {tot['BAJA+1']:,} "
        f"({tot['BAJA+1'] / lab_n:.3%}), CONTINUA {tot['CONTINUA']:,}. Sin clase (últimos 2 meses): {tot['SIN_CLASE']:,}.", "",
        "Por mes:", "", md_table(cpm), "",
        "## Permanencia de los clientes en la base", "", md_table(mpc), "",
        "## Familias de variables", "", md_table(fam), "",
        "## Variables más predictivas por sí solas (AUC para BAJA+2, todas las filas)", "",
        "AUC < 0,5 = valores bajos se asocian a baja. `cambio` = AUC post − AUC pre.", "",
        md_table(A.select("var", "familia", *[pl.col(f"auc_{w}").round(3) for w in win],
                          pl.col("cambio_pre_post").round(3).alias("cambio"),
                          (pl.col("nulos_total") * 100).round(1).alias("nulos_%"),
                          (pl.col("ceros_total") * 100).round(1).alias("ceros_%")), 40), "",
        f"Fuerza (|AUC − 0,5|) > 0,10: {A.filter(pl.col('fuerza') > 0.10).height} variables; 0,05–0,10: "
        f"{A.filter((pl.col('fuerza') > 0.05) & (pl.col('fuerza') <= 0.10)).height}; < 0,02 (casi sin señal): "
        f"{A.filter(pl.col('fuerza') < 0.02).height}; sin AUC (constantes o vacías): {A.filter(pl.col('fuerza').is_null()).height}.", "",
        "## Variables cuya relación con la baja cambió con la pandemia (|cambio| > 0,05)", "",
        md_table(moved.select("var", pl.col("auc_pre").round(3), pl.col("auc_pandemia").round(3), pl.col("auc_post").round(3),
                              pl.col("cambio_pre_post").round(3).alias("cambio"))) if moved.height else "Ninguna.", "",
        "Invierten el signo de la relación (fuerza > 0,03): " + (", ".join(flips["var"].to_list()) or "ninguna") + ".", "",
        "## Perfil por clase (medianas y % de ceros, 20 variables más predictivas)", "",
        md_table(prof.head(20)), "",
        f"## Redundancia: pares con |Spearman| ≥ 0,9 entre las {len(top)} más predictivas ({corr.height})", "",
        md_table(corr.with_columns(pl.col("spearman").round(3)), 30) if corr.height else "Ninguno.", "",
    ]
    (out / "eda.md").write_text("\n".join(lines))
    print(f"eda.md listo ({time.perf_counter() - t0:.0f}s)")


if __name__ == "__main__":
    main()
