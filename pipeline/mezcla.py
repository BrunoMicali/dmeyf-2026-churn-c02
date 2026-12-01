"""Paso 5: mezcla final, corte K y archivo de entrega.

  puntaje = (1 - PESO_EMANUEL) x ensamble + PESO_EMANUEL x Emanuel + LAMBDA_ESPECIALISTA x (Emanuel - Emanuel sin especialista) x deudor
  (todos son promedios de rangos en [0, 1]; "deudor" = internet >= 1 en el mes a puntuar)
  K = FACTOR_K0 x K0, con K0 = clientes cuya probabilidad calibrada del miembro base supera UMBRAL; acotado a K_RANGO.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import config as C


def deudores(base_pq, mes, ids):
    var, umbral = C.SEGMENTO_DEUDORES
    t = pq.read_table(base_pq, columns=[C.ID, C.MES, var], filters=[(C.MES, "=", mes)]).to_pandas().set_index(C.ID)
    return (t[var].reindex(ids).fillna(0) >= umbral).to_numpy()


def combinar(base_pq, salida, mes_pred, peso=None, lam=None, factor=None):
    salida = Path(salida)
    peso = C.PESO_EMANUEL if peso is None else peso
    lam = C.LAMBDA_ESPECIALISTA if lam is None else lam
    factor = C.FACTOR_K0 if factor is None else factor
    e = np.load(salida / "ensamble.npz"); m = np.load(salida / "emanuel.npz")
    ids = e["ids"]
    pos = {int(i): j for j, i in enumerate(m["ids"])}
    falta = [int(i) for i in ids if int(i) not in pos]
    assert not falta and len(m["ids"]) == len(ids), f"los modelos no puntuaron los mismos clientes ({len(falta)} faltan)"
    idx = np.array([pos[int(i)] for i in ids])
    em, ne = m["completo"][idx], m["sin_especialista"][idx]
    d = deudores(base_pq, mes_pred, ids)
    puntaje = (1 - peso) * e["puntaje"] + peso * em + lam * np.where(d, em - ne, 0.0)
    K0 = int((e["prob_base"] > C.UMBRAL).sum())
    K = int(round(factor * K0))
    aviso = None
    if C.K_RANGO:
        lo, hi = C.K_RANGO
        if not lo <= K <= hi:
            aviso = f"K = {K} queda fuera de {C.K_RANGO}; se acota"
            K = min(max(K, lo), hi)
    orden = np.argsort(-puntaje, kind="stable")
    lista = ids[orden[:K]]
    assert len(set(lista.tolist())) == K
    ruta = salida / f"entrega_{mes_pred}_k{K}.csv"
    ruta.write_text("\n".join(str(int(x)) for x in lista) + "\n")
    pd.DataFrame({C.ID: ids[orden], "posicion": np.arange(1, len(ids) + 1), "puntaje": puntaje[orden],
                  "ensamble": e["puntaje"][orden], "emanuel": em[orden], "emanuel_sin_especialista": ne[orden],
                  "deudor": d[orden].astype(int), "prob_base": e["prob_base"][orden], "en_lista": (np.arange(len(ids)) < K).astype(int)}
                 ).to_csv(salida / f"ranking_{mes_pred}.csv", index=False)
    r = dict(mes_pred=int(mes_pred), K0=K0, factor=factor, K=K, aviso=aviso, peso_emanuel=peso, lambda_especialista=lam,
             deudores_en_lista=int(d[orden[:K]].sum()), deudores_total=int(d.sum()), archivo=ruta.name)
    (salida / "mezcla.json").write_text(json.dumps(r, indent=1))
    print(f"[mezcla] {json.dumps(r)}", flush=True)
    return r, puntaje, ids
