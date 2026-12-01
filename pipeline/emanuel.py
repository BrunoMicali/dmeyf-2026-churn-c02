"""Paso 4: modelo de Emanuel Valdez ("Tips Ale Bolaño" con el FE histórico de la cátedra), completo y sin especialista.

Usa su código sin cambios (emanuel_codigo/modelo_emanuel_original.py): variables (make_features), modelo general
multiclase, especialista de deudores con canaritos y segunda etapa sobre la franja dudosa (train_and_predict).
Lo único que agrega este módulo:
  - carga solo los meses necesarios (ventana) y pasa los montos a float32 para que entre en ~16 GB de RAM;
  - corre dos veces: completo y con el especialista apagado. La diferencia de rangos entre ambos, en los deudores,
    es el "efecto del especialista" que usa la mezcla final.
Meses: L = mes_pred - 2 (último con BAJA+2 conocida). Su modelo general entrena con L-2..L; la segunda etapa necesita
L-1 y L puntuados por un modelo entrenado con L-4..L-2. Por eso se cargan crudos desde L-EMANUEL_MESES_ATRAS.
"""
import gc
import importlib.util
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import config as C
from pipeline.datos import mes_mas

_RUTA = Path(__file__).resolve().parent / "emanuel_codigo" / "modelo_emanuel_original.py"


def _modulo():
    spec = importlib.util.spec_from_file_location("modelo_emanuel_original", _RUTA)
    M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
    M.PARAMS["num_threads"] = C.HILOS
    return M


def _ventana(base_pq, desde, hasta, con_clase):
    t = pq.read_table(base_pq, filters=[(C.MES, ">=", desde), (C.MES, "<=", hasta)]).to_pandas()
    num = [c for c in t.columns if c not in (C.ID, C.MES, C.CLASE) and t[c].dtype.kind == "f"]
    t[num] = t[num].astype("float32")
    if not con_clase:
        t = t.drop(columns=[C.CLASE])
    return t.sort_values([C.ID, C.MES]).reset_index(drop=True)


def rango(p):
    return pd.Series(p).rank(method="average").to_numpy() / len(p)


def puntuar(base_pq, salida, mes_pred, semillas):
    """Escribe emanuel.npz con ids y el promedio de rangos (sobre semillas) del modelo completo y sin especialista."""
    salida = Path(salida); parc = salida / "emanuel_parcial"; parc.mkdir(parents=True, exist_ok=True)
    M = _modulo(); t0 = time.time()
    L = mes_mas(mes_pred, -2)
    a = _ventana(base_pq, mes_mas(L, -C.EMANUEL_MESES_ATRAS), L, con_clase=True)
    tr = M.make_features(a.drop(columns=[C.CLASE]).copy()).reset_index(drop=True)
    tr[C.CLASE] = a[C.CLASE].to_numpy()
    tr = tr[(tr[C.MES] >= mes_mas(L, -4)).to_numpy() & tr[C.CLASE].notna().to_numpy()].reset_index(drop=True)
    del a; gc.collect()
    b = _ventana(base_pq, mes_mas(mes_pred, -2), mes_pred, con_clase=False)
    fb = M.make_features(b).reset_index(drop=True)
    sc = fb[(fb[C.MES] == mes_pred).to_numpy()].reset_index(drop=True); del b, fb; gc.collect()
    ids = sc[C.ID].to_numpy().astype(np.int64)
    print(f"[emanuel] entrenamiento {tr.shape} (meses {sorted(tr[C.MES].unique())}), puntuación {sc.shape} ({time.time()-t0:.0f}s)", flush=True)
    original = M.especialista
    sin_esp = lambda train, score, cols, seed: ((score.internet >= M.SEGMENTO_INTERNET).to_numpy(), None)
    res = {}
    for modo, fn in (("completo", original), ("sin_especialista", sin_esp)):
        M.especialista = fn; M._FUERA.clear(); M._ELEGIDAS.clear()
        R = []
        for s in semillas:
            f = parc / f"{modo}_{s}.npy"
            if not f.exists():
                t1 = time.time()
                p = np.asarray(M.train_and_predict(tr, sc, s), dtype=np.float64)
                np.save(parc / f"{modo}_{s}.tmp.npy", p); (parc / f"{modo}_{s}.tmp.npy").replace(f)
                print(f"[emanuel] {modo} semilla {s}: {time.time()-t1:.0f}s", flush=True)
            R.append(rango(np.load(f)))
        res[modo] = np.mean(R, axis=0)
    M.especialista = original
    np.savez(salida / "emanuel.npz", ids=ids, completo=res["completo"], sin_especialista=res["sin_especialista"])
    (salida / "emanuel.json").write_text(json.dumps(dict(mes_pred=int(mes_pred), ultimo_con_clase=int(L), semillas=list(semillas),
                                                         meses_entrenamiento=sorted(map(int, tr[C.MES].unique()))), indent=1))
    print(f"[emanuel] listo ({time.time()-t0:.0f}s)", flush=True)
