"""Paso 3: nuestro ensamble de tres miembros LightGBM binarios (port de 18_entrega_prop.py de la competencia 01).

  base      positivo BAJA+2                      entrena con los N_MESES_ENTRENA últimos meses con BAJA+2 conocida
  baja12_r  positivo BAJA+1 o BAJA+2             mismos meses + el mes intermedio (mes_pred - 1), donde solo se conoce BAJA+1
  baja1_r   positivo BAJA+1                      ídem
Cada miembro conserva todos sus positivos y una fracción SUBMUESTREO del resto (muestreo determinístico por semilla).
Puntaje del ensamble = promedio, sobre semillas, del promedio de los rangos de los tres miembros.
También guarda la probabilidad calibrada del miembro base (para K0 = clientes con probabilidad > UMBRAL).
"""
import json
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

import config as C
from pipeline import variables

FAMILIAS = {"base": ("BAJA+2",), "baja12_r": ("BAJA+2", "BAJA+1"), "baja1_r": ("BAJA+1",)}


def rango(p):
    return pd.Series(p).rank(method="average").to_numpy() / len(p)


def corregir(p, s):
    """Probabilidad real cuando los negativos se muestrearon con tasa s."""
    return p / (p + (1.0 - p) / s)


def cargar(con, fe_dir, meses, feats, sub=None, seed=0, conservar=("BAJA+2",), mes_sin_b2=None):
    glob = (Path(fe_dir) / "fe_*.parquet").as_posix()
    sel = ", ".join([f'"{c}"' for c in feats] + [f"({x})::FLOAT AS \"{n}\"" for n, x in C.PROP.items()])
    where = f"{C.MES} IN ({','.join(map(str, meses))})"
    if sub is not None:
        lista = ", ".join(f"'{c}'" for c in conservar)
        b2 = f" AND NOT ({C.CLASE}='BAJA+2' AND {C.MES}={mes_sin_b2})" if mes_sin_b2 else ""
        where += (f" AND (({C.CLASE} IN ({lista}){b2}) OR "
                  f"hash({C.ID}*1000 + {C.MES} + {seed}) % 10000 < {int(sub * 10000)})")
    df = con.execute(f"SELECT {C.ID}, {C.MES}, {C.CLASE}, {sel} FROM read_parquet('{glob}') "
                     f"WHERE {where} ORDER BY {C.ID}, {C.MES}").df()
    nombres = feats + list(C.PROP)
    X = np.empty((len(df), len(nombres)), dtype=np.float32)
    for j, c in enumerate(nombres):
        X[:, j] = df[c].to_numpy(dtype=np.float32, na_value=np.nan)
    out = X, df[C.CLASE].to_numpy(), df[C.ID].to_numpy(), df[C.MES].to_numpy(), nombres
    del df
    return out


def entrenar_y_puntuar(con, fe_dir, salida, meses_entrena, mes_extra, mes_pred, semillas, rondas=None):
    """Entrena 3 miembros x semillas (reanudable: guarda cada modelo) y puntúa mes_pred. Escribe ensamble.npz."""
    salida = Path(salida); mod_dir = salida / "modelos_ensamble"; mod_dir.mkdir(parents=True, exist_ok=True)
    rondas = rondas or C.RONDAS
    feats = variables.lista(con, fe_dir)
    t0 = time.time()
    for i in range(semillas):
        for fam, cons in FAMILIAS.items():
            f = mod_dir / f"{fam}_seed{i}.txt"
            if f.exists():
                continue
            s = C.SEED + i
            meses = list(meses_entrena) if fam == "base" else list(meses_entrena) + [mes_extra]
            Xt, ct, _, mt, nom = cargar(con, fe_dir, meses, feats, C.SUBMUESTREO, s, cons, None if fam == "base" else mes_extra)
            if fam == "base":
                y = (ct == "BAJA+2").astype(np.int8)
            elif fam == "baja12_r":
                y = np.isin(ct, ["BAJA+1", "BAJA+2"]).astype(np.int8); y[(mt == mes_extra) & (ct == "BAJA+2")] = 0
            else:
                y = (ct == "BAJA+1").astype(np.int8)
            m = lgb.train({**C.LGB_BASE, **C.PARAMS, "seed": s, "num_threads": C.HILOS},
                          lgb.Dataset(Xt, label=y, feature_name=nom), num_boost_round=rondas)
            m.save_model(str(f.with_suffix(".tmp"))); f.with_suffix(".tmp").replace(f)
            print(f"[ensamble] {fam} semilla {i}: {len(y):,} filas, {int(y.sum())} positivos ({time.time()-t0:.0f}s)", flush=True)
            del Xt
    Xv, _, ids, _, _ = cargar(con, fe_dir, [mes_pred], feats)
    rangos, pbase = [], []
    for i in range(semillas):
        p = {fam: lgb.Booster(model_file=str(mod_dir / f"{fam}_seed{i}.txt")).predict(Xv) for fam in FAMILIAS}
        rangos.append(np.mean([rango(p[fam]) for fam in FAMILIAS], axis=0))
        pbase.append(corregir(p["base"], C.SUBMUESTREO))
    puntaje, pb = np.mean(rangos, axis=0), np.mean(pbase, axis=0)
    np.savez(salida / "ensamble.npz", ids=ids.astype(np.int64), puntaje=puntaje, prob_base=pb)
    r = dict(meses_entrena=list(map(int, meses_entrena)), mes_extra=int(mes_extra), mes_pred=int(mes_pred), semillas=semillas,
             n_variables=len(feats) + len(C.PROP), K0=int((pb > C.UMBRAL).sum()), bajas_esperadas=float(pb.sum()))
    (salida / "ensamble.json").write_text(json.dumps(r, indent=1))
    print(f"[ensamble] listo: {json.dumps(r)}", flush=True)
    return r
