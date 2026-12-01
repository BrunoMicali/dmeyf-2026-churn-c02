"""Corre el modelo de punta a punta. Reanudable: cada paso saltea lo que ya está hecho en la carpeta de salida.

  python correr.py                      # entrega: puntúa el último mes del CSV (o DMEYF_MES_PRED)
  python correr.py --validar 202106     # validación: corta los datos en ese mes, lo puntúa y mide con la clase real
  python correr.py --rapido             # prueba de humo: 2 semillas del ensamble, 1 de Emanuel, 60 rondas
  python correr.py --pasos datos,diagnostico   # solo algunos pasos
  python correr.py --validar 202106 --semillas-ensamble 10 --semillas-emanuel 3   # validación más liviana
Pasos: datos, diagnostico, variables, ensamble, emanuel, mezcla (y evaluar, solo en --validar).
"""
import argparse
import json
import time
from pathlib import Path

import config as C
from pipeline import datos, diagnostico, emanuel, ensamble, mezcla, variables
from pipeline.datos import mes_mas

PASOS = ["datos", "diagnostico", "variables", "ensamble", "emanuel", "mezcla"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validar", type=int, help="mes AAAAMM con clase conocida para medir el pipeline completo")
    ap.add_argument("--pasos", default=",".join(PASOS))
    ap.add_argument("--rapido", action="store_true")
    ap.add_argument("--csv", default=str(C.CSV))
    ap.add_argument("--semillas-ensamble", type=int, help=f"por defecto {C.SEMILLAS_ENSAMBLE}")
    ap.add_argument("--semillas-emanuel", type=int, help=f"por defecto {len(C.SEMILLAS_EMANUEL)}")
    a = ap.parse_args()
    t0 = time.time()
    csv = Path(a.csv)
    assert csv.exists(), f"No encuentro el CSV crudo: {csv} (ponelo al lado de esta carpeta o usá --csv / DMEYF_CSV)"
    con = datos.duck()
    meses = datos.meses_csv(con, csv)
    mes_pred = a.validar or C.MES_PRED or meses[-1]
    assert mes_pred in meses, f"{mes_pred} no está en el CSV ({meses[0]}-{meses[-1]})"
    salida = C.SALIDA_BASE / (f"validacion_{mes_pred}" if a.validar else f"{mes_pred}")
    if a.rapido:
        salida = salida.parent / (salida.name + "_rapido")
    salida.mkdir(parents=True, exist_ok=True)
    base_pq = salida / "base.parquet"
    pasos = a.pasos.split(",")
    L, extra = mes_mas(mes_pred, -2), mes_mas(mes_pred, -1)
    disponibles = [m for m in meses if m <= mes_pred]
    # meses de entrenamiento: los N últimos con BAJA+2 conocida que tengan al menos un mes de historia antes
    candidatos = [mes_mas(L, -k) for k in range(C.N_MESES_ENTRENA - 1, -1, -1)]
    meses_entrena = [m for m in candidatos if m in disponibles and mes_mas(m, -1) in disponibles]
    descartados = [m for m in candidatos if m not in meses_entrena]
    plan = dict(csv=str(csv), meses_csv=f"{meses[0]}-{meses[-1]}", mes_pred=mes_pred, validacion=bool(a.validar),
                meses_entrena=meses_entrena, descartados_sin_historia=descartados, mes_intermedio=extra, salida=str(salida))
    print("[plan] " + json.dumps(plan), flush=True)
    assert meses_entrena, "no hay meses con clase e historia para entrenar"
    (salida / "plan.json").write_text(json.dumps(plan, indent=1))
    sem_e = a.semillas_ensamble or (2 if a.rapido else C.SEMILLAS_ENSAMBLE)
    sem_m = C.SEMILLAS_EMANUEL[:a.semillas_emanuel or (1 if a.rapido else len(C.SEMILLAS_EMANUEL))]
    rondas = 60 if a.rapido else None

    if "datos" in pasos and not base_pq.exists():
        datos.preparar_base(con, csv, base_pq, mes_pred)
    if "diagnostico" in pasos and not (salida / "diagnostico_regimen.csv").exists():
        diagnostico.regimen(base_pq, salida, mes_pred)
        diagnostico.deriva(base_pq, salida, mes_pred)
    if "variables" in pasos:
        variables.construir(con, base_pq, salida / "fe", sorted(set(meses_entrena + [extra, mes_pred])))
    if "ensamble" in pasos and not (salida / "ensamble.npz").exists():
        ensamble.entrenar_y_puntuar(con, salida / "fe", salida, meses_entrena, extra, mes_pred, sem_e, rondas)
    if "emanuel" in pasos and not (salida / "emanuel.npz").exists():
        emanuel.puntuar(base_pq, salida, mes_pred, sem_m)
    if "mezcla" in pasos:
        r, puntaje, ids = mezcla.combinar(base_pq, salida, mes_pred)
        if a.validar:
            v = datos.verdad(con, csv, mes_pred)
            diagnostico.evaluar(salida, v, puntaje, ids, r["K"], base_pq, mes_pred)
    print(f"[fin] {time.time()-t0:.0f}s -> {salida}", flush=True)


if __name__ == "__main__":
    main()
