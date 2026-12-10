"""Tablas derivadas para el panel (state/panel/*.parquet) y reporte mensual (state/reportes/reporte_<M>.md).

Se reconstruyen al final de cada mes (etapa monitoreo) y con `python -m churn.prod panel <config>`.
Son tablas chicas: el panel sólo lee esto, no los puntajes ni los frames completos.

  entregas       qué modelo se entregó cada mes, K, regla y contingencias
  calibracion    probabilidad prometida vs tasa real de BAJA+2 por decil, y ganancia esperada vs real
  segmentos      resultado real por segmento (sueldo x actividad) y por perfil
  ensamble       aporte de cada modelo: meseta sola, meseta del ensamble sin él, correlación de rankings
  trayectoria    tasa real de BAJA+2 entre los enviados según meses en el top y meses contactado
  degradacion    congelado vs reentrenado por meses desde el entrenamiento
  temprana       evaluación temprana: BAJA+1 entre los enviados (se conoce un mes después)
  estabilidad    rotación de los enviados y correlación del riesgo contra el mes anterior
  importancia    importancia (gain) de las variables por modelo, con su drift y si está rota en el último mes
  errores        clasificación de los errores del mes evaluado
  curvas         ganancia, cobertura y precisión para cada K (simulador)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl

from .fe_month import ID, MONTH, TARGET
from .utils import add_months

SEGN = {0: "sin sueldo, ≤10 trx", 1: "sin sueldo, 11-50 trx", 2: "sin sueldo, >50 trx",
        3: "con sueldo, ≤10 trx", 4: "con sueldo, 11-50 trx", 5: "con sueldo, >50 trx"}


def _months_diff(a: int, b: int) -> int:
    return (a // 100 - b // 100) * 12 + (a % 100 - b % 100)


def _rank01(x: np.ndarray) -> np.ndarray:
    return pl.Series(x).rank("average").to_numpy() / len(x)


def _mes(ctx, m: int, model: str) -> dict | None:
    """Puntajes de `model` en m con las etiquetas actuales. None si no hay puntaje o el mes no tiene BAJA+2 aún."""
    from .prod import score_of, calibrate
    f = ctx.scores / model / f"fold_{m}.parquet"
    if not f.exists() or not (ctx.frames / f"{m}.parquet").exists():
        return None
    d = pl.read_parquet(f).drop("y", strict=False).sort(ID)
    lab = pl.read_parquet(ctx.frames / f"{m}.parquet", columns=[ID, TARGET])
    d = d.join(lab, on=ID, how="left")
    s = score_of(d)
    o = np.argsort(-s, kind="stable")
    pc = calibrate(d["p_base"].to_numpy(), ctx.cfg["train"]["undersample"])
    prob = np.empty(len(s))
    prob[o] = np.sort(pc)[::-1]
    pos = np.empty(len(s), dtype=np.int64)
    pos[o] = np.arange(1, len(s) + 1)
    t = d[TARGET]
    return dict(ids=d[ID], s=s, o=o, prob=prob, pos=pos, n=len(s),
                y2=(t == "BAJA+2").fill_null(False).to_numpy(), y1=(t == "BAJA+1").fill_null(False).to_numpy(),
                labeled=t.null_count() < len(t) and (t == "BAJA+2").any())


def _hist(ctx) -> pl.DataFrame:
    f = ctx.state / "history.parquet"
    return pl.read_parquet(f).sort(MONTH) if f.exists() else pl.DataFrame()


def entregado(ctx, m: int, H: pl.DataFrame) -> str:
    if H.height and "entregado" in H.columns:
        r = H.filter(pl.col(MONTH) == m)
        if r.height and r["entregado"][0]:
            return r["entregado"][0]
    return ctx.cfg["champion"]


def _k(H: pl.DataFrame, m: int, n: int) -> int | None:
    r = H.filter(pl.col(MONTH) == m) if H.height else H
    return int(r["K"][0]) if r.height and r["K"][0] is not None else None



def _ic(ctx, R: pl.DataFrame, G: float, C: float, spec, B: int = 300, nivel: float = 0.90) -> pl.DataFrame:
    """Intervalos de confianza por bootstrap de CLIENTES (pesos Poisson(1), los mismos para todos los modelos del mes):
    cuánto podría variar la ganancia, la meseta y el AUC de cada modelo si el mes hubiera tenido otros clientes con el
    mismo comportamiento. Con los mismos pesos sale también el IC pareado de la diferencia contra el modelo que
    reentrena (deterioro). No es la variación entre semillas: producción no guarda las semillas por separado."""
    from .utils import meseta_bounds
    ref = next((n for n, v in ctx.cfg["models"].items() if v.get("reentrena")), None)
    a = (1 - nivel) / 2
    rows = []
    for m in sorted(R[MONTH].unique().to_list()):
        Rm = R.filter(pl.col(MONTH) == m)
        rng = np.random.default_rng(m)
        W = None
        mes_vals = {}
        for r in Rm.iter_rows(named=True):
            d = _mes(ctx, m, r["modelo"])
            if d is None or not d["labeled"]:
                continue
            n, y, o = d["n"], d["y2"], d["o"]
            if W is None:
                W = rng.poisson(1.0, size=(B, n)).astype(np.float32)
            lo, hi = meseta_bounds(n, spec)
            k = int(r["K"])
            top = o[:max(hi, k)]
            v = np.where(y[top], G, -C).astype(np.float64)
            cv = np.cumsum(W[:, top] * v, axis=1) / 1e6
            gan, mes = cv[:, k - 1], cv[:, lo - 1:hi].mean(axis=1)
            # AUC ponderado (Mann-Whitney): en orden creciente de puntaje, negativos acumulados antes de cada positivo
            asc = o[::-1]
            ya = y[asc]
            aucs = np.empty(B)
            for i in range(0, B, 50):
                w = W[i:i + 50][:, asc].astype(np.float64)
                neg = np.cumsum(w * ~ya, axis=1) - w * ~ya
                wp = (w * ya).sum(axis=1)
                aucs[i:i + 50] = (w * ya * neg).sum(axis=1) / (wp * (w * ~ya).sum(axis=1))
            mes_vals[r["modelo"]] = mes
            q = lambda x: (float(np.quantile(x, a)), float(np.quantile(x, 1 - a)))
            (g0, g1), (m0, m1), (a0, a1) = q(gan), q(mes), q(aucs)
            rows.append({MONTH: m, "modelo": r["modelo"], "ganancia_lo": g0, "ganancia_hi": g1, "meseta_lo": m0,
                         "meseta_hi": m1, "auc_lo": a0, "auc_hi": a1, "d_meseta_lo": None, "d_meseta_hi": None})
        if ref in mes_vals:
            for row in rows:
                if row[MONTH] == m and row["modelo"] in mes_vals and row["modelo"] != ref:
                    dif = mes_vals[row["modelo"]] - mes_vals[ref]
                    row["d_meseta_lo"], row["d_meseta_hi"] = float(np.quantile(dif, a)), float(np.quantile(dif, 1 - a))
    return pl.DataFrame(rows, schema_overrides={"d_meseta_lo": pl.Float64, "d_meseta_hi": pl.Float64}) if rows else pl.DataFrame()


def build_all(ctx, verbose: bool = False) -> dict:
    from .prod import segment_of, read_broken, catalog_models
    out = ctx.state / "panel"
    out.mkdir(parents=True, exist_ok=True)
    b = ctx.cfg["business"]
    G, C = b["gain"], b["cost"]
    H = _hist(ctx)
    R = pl.read_parquet(ctx.state / "results.parquet") if (ctx.state / "results.parquet").exists() else pl.DataFrame()
    eval_months = sorted(R[MONTH].unique().to_list()) if R.height else []
    T = {}

    # ---------------- entregas (bitácora de decisiones)
    rows = []
    for r in H.iter_rows(named=True):
        al = r.get("alertas") or ""
        rows.append({MONTH: r[MONTH], "fase": r.get("fase"), "entregado": entregado(ctx, r[MONTH], H), "K": r.get("K"),
                     "regla_K": (f"{b['k_frac']:.1%} de la cartera" if b.get("k_frac") else f"{b['k0_mult']}·K0"),
                     "contingencia": " | ".join(x for x in al.split(" | ") if "contingencia" in x or "respaldo" in x),
                     "n_alertas": len([x for x in al.split(" | ") if x])})
    T["entregas"] = pl.DataFrame(rows) if rows else pl.DataFrame()

    cal, seg, ens, tray, err, curv = [], [], [], [], [], []
    ens_models = (ctx.cfg.get("ensamble") or {}).get("modelos", [])
    for m in eval_months:
        model = entregado(ctx, m, H)
        d = _mes(ctx, m, model)
        if d is None or not d["labeled"]:
            continue
        k = _k(H, m, d["n"]) or int(round(0.035 * d["n"]))
        send = d["pos"] <= k
        y2, prob = d["y2"], d["prob"]
        # ---------------- calibración por decil de probabilidad (entre los 20 % de mayor riesgo, donde se decide)
        top = d["pos"] <= int(0.2 * d["n"])
        q = pl.Series(prob[top]).qcut(10, labels=[str(i) for i in range(10)], allow_duplicates=True).cast(pl.Utf8).to_numpy()
        for j in sorted(set(q), key=int):
            msk = q == j
            cal.append({MONTH: m, "tramo": int(j) + 1, "clientes": int(msk.sum()), "p_prometida": float(prob[top][msk].mean()),
                        "tasa_real": float(y2[top][msk].mean())})
        esp = float((prob[send] * G - (1 - prob[send]) * C).sum() / 1e6)
        real = float((y2[send].sum() * G - (~y2[send]).sum() * C) / 1e6)
        cal.append({MONTH: m, "tramo": 0, "clientes": int(send.sum()), "p_prometida": float(prob[send].mean()),
                    "tasa_real": float(y2[send].mean()), "ganancia_esperada": esp, "ganancia_real": real,
                    "bajas2_esperadas": float(prob[send].sum()), "bajas2_reales": int(y2[send].sum())})
        # ---------------- segmentos
        sg = segment_of(ctx, m, d["ids"])
        of = ctx.output / f"churn_{m}.csv"
        per = None
        if of.exists():
            try:
                po = pl.read_csv(of, columns=[ID, "perfil", "perfil_desc"])
                per = pl.DataFrame({ID: d["ids"]}).join(po, on=ID, how="left")
            except Exception:
                per = None
        groups = [("segmento", SEGN[g], sg == g) for g in SEGN]
        if per is not None:
            for p_ in sorted(per["perfil"].drop_nulls().unique().to_list()):
                desc = per.filter(pl.col("perfil") == p_)["perfil_desc"][0]
                groups.append(("perfil", f"{p_}: {desc}", (per["perfil"] == p_).fill_null(False).to_numpy()))
        for kind, name, msk in groups:
            n1 = int(y2[msk].sum())
            se = send & msk
            seg.append({MONTH: m, "tipo": kind, "grupo": name, "clientes": int(msk.sum()), "bajas2": n1,
                        "enviados": int(se.sum()), "bajas2_enviadas": int(y2[se].sum()),
                        "cobertura": float(y2[se].sum() / n1) if n1 else None,
                        "precision": float(y2[se].mean()) if se.any() else None,
                        "ganancia": float((y2[se].sum() * G - (~y2[se]).sum() * C) / 1e6)})
        # ---------------- aporte de cada modelo al ensamble
        if ens_models:
            parts = {x: _mes(ctx, m, x) for x in ens_models}
            if all(v is not None for v in parts.values()):
                def meseta(sc):
                    o = np.argsort(-sc, kind="stable")
                    cv = np.cumsum(np.where(y2[o], G, -C))
                    from .utils import meseta_value
                    return meseta_value(cv, b.get("meseta"))
                rk = {x: _rank01(v["s"]) for x, v in parts.items()}
                full = meseta(np.mean(list(rk.values()), 0))
                for x in ens_models:
                    others = [rk[z] for z in ens_models if z != x]
                    corr = np.mean([np.corrcoef(rk[x], rk[z])[0, 1] for z in ens_models if z != x])
                    ens.append({MONTH: m, "modelo": x, "meseta_solo": meseta(rk[x]), "meseta_ensamble": full,
                                "meseta_sin_el": meseta(np.mean(others, 0)) if others else None,
                                "aporte": full - meseta(np.mean(others, 0)) if others else None, "corr_media": float(corr)})
        # ---------------- trayectoria / seguimiento de contactados
        hf = ctx.state / "puntajes_historicos.parquet"
        if hf.exists():
            from .prod import score_history_cols
            hc = score_history_cols(ctx, m)
            if hc is not None:
                j = pl.DataFrame({ID: d["ids"], "env": send, "y2": y2}).join(hc, on=ID, how="left").with_columns(
                    pl.col("meses_en_top_6m").fill_null(0), pl.col("meses_contactado_6m").fill_null(0))
                for col, lab in (("meses_en_top_6m", "meses en el top (6 m previos)"),
                                 ("meses_contactado_6m", "meses contactado (6 m previos)")):
                    g = j.filter(pl.col("env")).with_columns(pl.col(col).clip(0, 4).alias("b")).group_by("b").agg(
                        pl.len().alias("enviados"), pl.col("y2").mean().alias("tasa_b2"))
                    for r in g.iter_rows(named=True):
                        tray.append({MONTH: m, "medida": lab, "valor": int(r["b"]), "enviados": r["enviados"],
                                     "tasa_b2": r["tasa_b2"]})
        # ---------------- errores del mes evaluado
        latest = max(ctx.months())
        pres = pl.scan_parquet(ctx.data / f"{MONTH}={latest}" / "*.parquet").select(ID).collect()[ID]
        still = pl.DataFrame({ID: d["ids"]}).with_columns(pl.col(ID).is_in(pres.implode()).alias("p"))["p"].to_numpy()
        fa = send & ~y2
        n1 = int(y2.sum())
        miss = y2 & ~send
        cats = {"aciertos (BAJA+2 contactadas)": int((send & y2).sum()),
                "falsa alarma: BAJA+1 (se fue antes; llega tarde)": int((fa & d["y1"]).sum()),
                f"falsa alarma: se fue después (ya no está en {latest})": int((fa & ~d["y1"] & ~still).sum()),
                "falsa alarma: sigue siendo cliente": int((fa & ~d["y1"] & still).sum()),
                "BAJA+2 no contactada: justo debajo del corte (K a 2K)": int((miss & (d["pos"] <= 2 * k)).sum()),
                "BAJA+2 no contactada: en la mitad (2K a 20 %)": int((miss & (d["pos"] > 2 * k) & (d["pos"] <= 0.2 * d["n"])).sum()),
                "BAJA+2 no contactada: silenciosa (debajo del 20 %)": int((miss & (d["pos"] > 0.2 * d["n"])).sum())}
        for c_, v_ in cats.items():
            err.append({MONTH: m, "categoria": c_, "clientes": v_, "bajas2_mes": n1, "K": k})
        # ---------------- curvas para el simulador de K
        o = d["o"]
        cs = np.cumsum(y2[o])
        cv = np.cumsum(np.where(y2[o], G, -C))
        grid = np.unique(np.r_[np.arange(250, min(30000, d["n"]), 250), k])
        for kk in grid:
            curv.append({MONTH: m, "K": int(kk), "ganancia": float(cv[kk - 1] / 1e6), "cobertura": float(cs[kk - 1] / max(n1, 1)),
                         "precision": float(cs[kk - 1] / kk), "pct_cartera": float(kk / d["n"]), "K_usado": int(kk == k)})
    T["calibracion"], T["segmentos"], T["ensamble"] = pl.DataFrame(cal), pl.DataFrame(seg), pl.DataFrame(ens)
    T["trayectoria"], T["errores"], T["curvas"] = pl.DataFrame(tray), pl.DataFrame(err), pl.DataFrame(curv)

    # ---------------- degradación: catálogo congelado vs retador que reentrena
    deg = []
    ref = next((n for n, v in ctx.cfg["models"].items() if v.get("reentrena")), None)
    cat = ctx.cfg.get("catalogo", {})
    last_train = max((cat.get("inter") or []) + (cat.get("train") or [0]))
    if R.height and ref:
        base = R.filter(pl.col("modelo") == ref).select(MONTH, pl.col("auc").alias("auc_ref"),
                                                        pl.col("ganancia_meseta").alias("meseta_ref"),
                                                        pl.col("ganancia_optima").alias("optima_ref"))
        for r in R.join(base, on=MONTH).iter_rows(named=True):
            if r["modelo"] == ref:
                continue
            deg.append({MONTH: r[MONTH], "modelo": r["modelo"], "meses_desde_entrenamiento": _months_diff(r[MONTH], last_train),
                        "d_meseta": r["ganancia_meseta"] - r["meseta_ref"], "d_auc": (r["auc"] or 0) - (r["auc_ref"] or 0),
                        "d_optima": r["ganancia_optima"] - r["optima_ref"], "auc": r["auc"],
                        "eficiencia": r["ganancia"] / r["ganancia_optima"] if r["ganancia_optima"] else None,
                        "cobertura": r["recall"]})
    T["degradacion"] = pl.DataFrame(deg)
    try:   # intervalos de confianza (bootstrap de clientes) para las gráficas de los tableros
        T["ic"] = _ic(ctx, R, G, C, b.get("meseta")) if R.height else pl.DataFrame()
    except Exception as e:   # informativo: nunca frena el panel
        T["ic"] = pl.DataFrame()
        if verbose:
            print(f"IC no disponible: {e}")

    # ---------------- evaluación temprana (BAJA+1 entre los enviados) y estabilidad
    tem, est = [], []
    hf = ctx.state / "puntajes_historicos.parquet"
    if hf.exists():
        PH = pl.read_parquet(hf)
        lab = pl.read_parquet(ctx.state / "labels.parquet") if (ctx.state / "labels.parquet").exists() else None
        ms = sorted(PH[MONTH].unique().to_list())
        for m in ms:
            cur = PH.filter(pl.col(MONTH) == m)
            if lab is not None and add_months(m, 1) <= max(ctx.months()):
                j = cur.join(lab.filter(pl.col(MONTH) == m).select(ID, TARGET), on=ID, how="left").with_columns(
                    (pl.col(TARGET) == "BAJA+1").fill_null(False).alias("b1"))
                n1 = int(j["b1"].sum())
                e = j.filter(pl.col("enviar") == 1)
                tem.append({MONTH: m, "bajas1": n1, "enviados": e.height, "bajas1_enviadas": int(e["b1"].sum()),
                            "cobertura_b1": e["b1"].sum() / n1 if n1 else None,
                            "lift_b1": (e["b1"].mean() / (n1 / j.height)) if n1 and e.height else None})
            pm = add_months(m, -1)
            prev = PH.filter(pl.col(MONTH) == pm)
            if prev.height:
                a_ = set(cur.filter(pl.col("enviar") == 1)[ID].to_list())
                b_ = set(prev.filter(pl.col("enviar") == 1)[ID].to_list())
                jj = cur.select(ID, "riesgo_pct").join(prev.select(ID, pl.col("riesgo_pct").alias("r0")), on=ID)
                est.append({MONTH: m, "enviados": len(a_), "repetidos": len(a_ & b_), "pct_repetidos": len(a_ & b_) / max(len(a_), 1),
                            "corr_riesgo": float(np.corrcoef(jj["riesgo_pct"].to_numpy(), jj["r0"].to_numpy())[0, 1])})
    T["temprana"], T["estabilidad"] = pl.DataFrame(tem), pl.DataFrame(est)

    # ---------------- importancia de variables (catálogo congelado)
    imp = []
    import lightgbm as lgb
    D = pl.read_parquet(ctx.state / "drift.parquet") if (ctx.state / "drift.parquet").exists() else None
    lastm = max(ctx.months())
    rotas = set(read_broken(ctx).get(lastm, []))
    psi_last = dict(D.filter(pl.col(MONTH) == lastm).select("var", "psi").iter_rows()) if D is not None else {}
    for name in catalog_models(ctx):
        d_ = ctx.modelos / name
        vf = d_ / "variables.json"
        if not vf.exists():
            continue
        names = json.loads(vf.read_text())
        tot = np.zeros(len(names))
        for f in sorted(d_.glob("*_*.txt")):
            g = lgb.Booster(model_file=str(f)).feature_importance("gain")
            tot[:len(g)] += g[:len(names)]
        tot = tot / tot.sum() if tot.sum() else tot
        for i in np.argsort(-tot)[:40]:
            v = names[i]
            basev = v.split("_lag")[0].split("_delta")[0]
            if basev.startswith("h6_"):
                basev = basev[3:].rsplit("_", 1)[0]
                for st_ in ("ult_menos", "meses"):
                    basev = basev.split("_" + st_)[0]
            imp.append({"modelo": name, "variable": v, "base": basev, "importancia": float(tot[i]),
                        "psi_ultimo_mes": psi_last.get(basev), "rota_ultimo_mes": basev in rotas})
    T["importancia"] = pl.DataFrame(imp)
    for k_, v_ in T.items():
        v_.write_parquet(out / f"{k_}.parquet")
    if verbose:
        print({k_: v_.shape for k_, v_ in T.items()})
    return T


def build_report(ctx, m: int, T: dict | None = None) -> Path:
    """Reporte del mes en Markdown: decisión, métricas sin clase, último resultado real, alertas."""
    T = T or {p.stem: pl.read_parquet(p) for p in (ctx.state / "panel").glob("*.parquet")}
    H = _hist(ctx)
    h = H.filter(pl.col(MONTH) == m).row(0, named=True) if H.filter(pl.col(MONTH) == m).height else {}
    R = pl.read_parquet(ctx.state / "results.parquet") if (ctx.state / "results.parquet").exists() else pl.DataFrame()
    noms = ctx.cfg.get("nombres", {}) or {}
    nm = lambda x: f"{noms[x]} ({x})" if x in noms else x
    L = [f"# Reporte del mes {m}", "",
         f"- Modelo entregado: **{nm(entregado(ctx, m, H))}** · clientes a contactar: **{h.get('K', 0):,}** de {h.get('clientes', 0):,}",
         f"- Tiempo del ciclo: {h.get('segundos_total', 0):.0f} s · variables rotas: {h.get('rotas', 0)} · con drift: {h.get('vars_drift', 0)}"
         f" · cambio en la distribución del puntaje (PSI): {h.get('psi_puntaje', float('nan')):.3f}", ""]
    al = [x for x in str(h.get("alertas") or "").split(" | ") if x]
    L += ["## Alertas", ""] + ([f"- {x}" for x in al] or ["- Sin alertas"]) + [""]
    evaluables = R.filter(pl.col(MONTH) <= add_months(m, -2)) if R.height else R
    if evaluables.height:   # el resultado real que se conoce al procesar m: el de m-2 (o el último anterior)
        me = evaluables[MONTH].max()
        ent_me = entregado(ctx, me, H)
        rr = R.filter(pl.col(MONTH) == me).sort("ganancia", descending=True)
        L += [f"## Último resultado real ({me}, conocido ahora)", "",
              "| modelo | ganancia (M) | óptima (M) | eficiencia | cobertura | precisión | AUC |", "|---|---|---|---|---|---|---|"]
        for r in rr.iter_rows(named=True):
            mk = " · entregado" if r["modelo"] == ent_me else ""
            L.append(f"| {nm(r['modelo'])}{mk} | {r['ganancia']:.1f} | {r['ganancia_optima']:.1f} | "
                     f"{r['ganancia'] / r['ganancia_optima']:.0%} | {r['recall']:.0%} | {r['precision']:.1%} | {r['auc']:.3f} |")
        L.append("")
    te = T.get("temprana")
    te = te.filter(pl.col(MONTH) <= add_months(m, -1)) if te is not None and te.height else te
    if te is not None and te.height:
        t = te.sort(MONTH).tail(1).row(0, named=True)
        L += [f"## Evaluación temprana ({t[MONTH]})", "",
              f"- BAJA+1 entre los enviados: {t['bajas1_enviadas']} de {t['bajas1']} ({(t['cobertura_b1'] or 0):.0%}), lift {(t['lift_b1'] or 0):.1f}", ""]
    es = T.get("estabilidad")
    if es is not None and es.height and es.filter(pl.col(MONTH) == m).height:
        t = es.filter(pl.col(MONTH) == m).row(0, named=True)
        L += ["## Estabilidad", "", f"- {t['pct_repetidos']:.0%} de los enviados ya lo había sido el mes anterior; "
              f"correlación del riesgo con el mes anterior {t['corr_riesgo']:.2f}", ""]
    f = ctx.state / "reportes" / f"reporte_{m}.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("\n".join(L), encoding="utf-8")
    return f
