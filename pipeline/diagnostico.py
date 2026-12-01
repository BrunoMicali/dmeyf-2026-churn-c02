"""Herramientas de control que en la competencia 01 faltaron (ver README, "Lecciones").

  regimen()  tasa de BAJA+2 por segmento y mes: detecta segmentos cuyo último mes con clase se aparta de los anteriores
             (en C01: clientes con 6+ préstamos personales pasaron de ~0,3 % a 2,9 % en 202106).
  deriva()   PSI de cada variable del mes a puntuar (y del intermedio) contra los meses de entrenamiento.
  evaluar()  en una validación (backtest), ganancia real de la lista, meseta, curva por K y aciertos por segmento.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import config as C
from pipeline.datos import mes_mas


def _columnas(base_pq):
    return [c for c in pq.read_schema(base_pq).names if c not in (C.ID, C.MES, C.CLASE)]


def regimen(base_pq, salida, mes_pred, n_previos=3, min_n=None):
    """CSV con, por variable x segmento, la tasa de BAJA+2 en los meses con clase y el z del último contra los previos."""
    L = mes_mas(mes_pred, -2)
    presentes = set(pq.read_table(base_pq, columns=[C.MES]).column(0).unique().to_pylist())
    meses = [m for m in (mes_mas(L, -k) for k in range(n_previos, -1, -1)) if m in presentes]
    if len(meses) < 2:
        print("[diagnostico] hacen falta al menos dos meses con clase para comparar regímenes", flush=True)
        return pd.DataFrame()
    base = pq.read_table(base_pq, columns=[C.ID, C.MES, C.CLASE], filters=[(C.MES, ">=", meses[0]), (C.MES, "<=", L)]).to_pandas()
    y, mes = (base[C.CLASE] == "BAJA+2").to_numpy(), base[C.MES].to_numpy()
    min_n = min_n or max(200, int(0.009 * (mes == L).sum()))   # ~1 % de los clientes del mes (1.500 en C01)
    filas = []
    cols = _columnas(base_pq)
    for i in range(0, len(cols), 30):
        ch = cols[i:i + 30]
        t = pq.read_table(base_pq, columns=[C.ID, C.MES] + ch, filters=[(C.MES, ">=", meses[0]), (C.MES, "<=", L)]).to_pandas()
        assert np.array_equal(t[C.ID].to_numpy(), base[C.ID].to_numpy())
        for c in ch:
            v = t[c].to_numpy(dtype=float); segs = {}
            if t[c].nunique() <= 6:
                for u in np.unique(v[~np.isnan(v)]): segs[f"= {u:g}"] = v == u
            else:
                nz = (v != 0) & ~np.isnan(v); segs["= 0"] = v == 0; segs["NA"] = np.isnan(v)
                if nz.sum():
                    q = np.nanquantile(v[nz], [.25, .5, .75])
                    segs["<= q25"] = nz & (v <= q[0]); segs["q25-q50"] = nz & (v > q[0]) & (v <= q[1])
                    segs["q50-q75"] = nz & (v > q[1]) & (v <= q[2]); segs["> q75"] = nz & (v > q[2])
            for s, mk in segs.items():
                n = [int((mk & (mes == m)).sum()) for m in meses]
                if min(n) < min_n:
                    continue
                x = [int(y[mk & (mes == m)].sum()) for m in meses]
                r = [100 * xi / ni for xi, ni in zip(x, n)]
                x0, n0, x1, n1 = sum(x[:-1]), sum(n[:-1]), x[-1], n[-1]
                pp = (x0 + x1) / (n0 + n1)                                 # z de dos proporciones con varianza conjunta
                z = (x1 / n1 - x0 / n0) / np.sqrt(max(pp * (1 - pp), 1e-12) * (1 / n1 + 1 / n0))
                filas.append(dict(variable=c, segmento=s, n_ultimo=n1, **{f"tasa_{m}": round(v, 3) for m, v in zip(meses, r)},
                                  veces=round(((x1 + 0.5) / n1) / ((x0 + 0.5) / n0), 2), z=round(z, 1)))
        del t
    out = pd.DataFrame(filas, columns=["variable", "segmento", "n_ultimo"] + [f"tasa_{m}" for m in meses] + ["veces", "z"])
    out = out.sort_values("z", key=np.abs, ascending=False)
    out.to_csv(Path(salida) / "diagnostico_regimen.csv", index=False)
    print("[diagnostico] segmentos con mayor cambio en el último mes con clase:\n" + out.head(15).to_string(index=False), flush=True)
    return out


def _psi(ref, x):
    ref = ref[~np.isnan(ref)]; x = x[~np.isnan(x)]
    if len(ref) == 0 or len(x) == 0:
        return np.nan
    qs = np.unique(np.quantile(ref, np.linspace(0, 1, 11)))
    b = np.concatenate([[-np.inf], qs[1:-1], [np.inf]]) if len(qs) > 2 else np.array([-np.inf, np.median(ref), np.inf])
    pr = np.histogram(ref, b)[0] / len(ref) + 1e-4; px = np.histogram(x, b)[0] / len(x) + 1e-4
    return float(((px - pr) * np.log(px / pr)).sum())


def deriva(base_pq, salida, mes_pred, n_ref=3):
    """CSV con el PSI de cada variable en el mes intermedio y el mes a puntuar contra los n_ref últimos meses con clase."""
    L = mes_mas(mes_pred, -2); ref = [mes_mas(L, -k) for k in range(n_ref - 1, -1, -1)]
    filas = []; cols = _columnas(base_pq)
    for i in range(0, len(cols), 30):
        ch = cols[i:i + 30]
        t = pq.read_table(base_pq, columns=[C.MES] + ch, filters=[(C.MES, ">=", ref[0])]).to_pandas()
        m = t[C.MES].to_numpy()
        for c in ch:
            v = t[c].to_numpy(dtype=float); r = v[np.isin(m, ref)]
            filas.append(dict(variable=c, psi_intermedio=round(_psi(r, v[m == mes_mas(mes_pred, -1)]), 3),
                              psi_mes_pred=round(_psi(r, v[m == mes_pred]), 3)))
        del t
    out = pd.DataFrame(filas).sort_values("psi_mes_pred", ascending=False)
    out.to_csv(Path(salida) / "diagnostico_deriva.csv", index=False)
    print("[diagnostico] variables con más deriva (PSI > 0,25 = fuerte):\n" + out.head(15).to_string(index=False), flush=True)
    return out


def evaluar(salida, verdad_df, puntaje, ids, K, base_pq, mes_pred):
    """Ganancia real en una validación: lista elegida, meseta, curva por K y aciertos por segmento deudor/resto."""
    salida = Path(salida)
    v = verdad_df.set_index(C.ID)[C.CLASE].reindex(ids)
    y = (v == "BAJA+2").to_numpy()
    val = np.where(y, C.GAN_TP, C.GAN_FP) / 1e6
    e = np.load(salida / "ensamble.npz"); m = np.load(salida / "emanuel.npz")
    pos = {int(i): j for j, i in enumerate(m["ids"])}; idx = np.array([pos[int(i)] for i in ids])
    from pipeline.mezcla import deudores
    d = deudores(base_pq, mes_pred, ids)
    comps = {"final": puntaje, "solo_ensamble": e["puntaje"], "solo_emanuel": m["completo"][idx],
             "ensamble+emanuel_sin_delta": (1 - C.PESO_EMANUEL) * e["puntaje"] + C.PESO_EMANUEL * m["completo"][idx]}
    ks = np.arange(C.K_MESETA[0], C.K_MESETA[1] + 1, 250)
    res = {"positivos": int(y.sum()), "K_elegido": int(K)}
    for k, s in comps.items():
        o = np.argsort(-s, kind="stable"); g = np.cumsum(val[o])
        res[k] = dict(ganancia_K_elegido=round(float(g[K - 1]), 2), meseta=round(float(g[ks - 1].mean()), 2),
                      ganancia_por_K={int(kk): round(float(g[kk - 1]), 1) for kk in range(8000, min(16001, len(g)), 1000)},
                      aciertos_K=int(y[o[:K]].sum()), deudores_K=int(d[o[:K]].sum()), aciertos_deudores_K=int((y & d)[o[:K]].sum()))
    (salida / "validacion.json").write_text(json.dumps(res, indent=1))
    print("[validacion] " + json.dumps({k: (v["ganancia_K_elegido"], v["meseta"]) if isinstance(v, dict) else v for k, v in res.items()}), flush=True)
    return res
