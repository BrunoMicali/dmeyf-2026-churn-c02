"""Paso 2: variables de nuestro ensamble (SQL en DuckDB) -> <salida>/fe/fe_<mes>.parquet, un archivo por mes.

Port del 03_features.py de la competencia 01, con los bloques que usó la entrega (crudas + dominio + deltas a 1 y 2 meses).
Un mes por vez, leyendo solo m, m-1 y m-2: el pico de memoria no depende de cuántos meses tenga la base.
Los lags se resuelven por JOIN con el mes anterior / anteúltimo: un hueco en la historia da NULL (sin fuga).
"""
import time
from pathlib import Path

import config as C
from pipeline.datos import mes_mas

ESTATICAS = {"cliente_edad", "cliente_antiguedad"}
FECHA_SUF = ("Fvencimiento", "Finiciomora", "fultimo_cierre", "fechaalta")   # días: sin deltas
TRX = ["ctarjeta_debito_transacciones", "ctarjeta_visa_transacciones", "ctarjeta_master_transacciones",
       "chomebanking_transacciones", "cmobile_app_trx", "ccallcenter_transacciones",
       "ccajas_transacciones", "catm_trx", "catm_trx_other"]
DOM = {
    "tiene_visa": "(Visa_status IS NOT NULL)::int",
    "tiene_master": "(Master_status IS NOT NULL)::int",
    "tarjetas_en_cierre": "((ifnull(Visa_status,0) IN (6,7,9))::int + (ifnull(Master_status,0) IN (6,7,9))::int)",
    "sin_payroll": "(ifnull(cpayroll_trx,0)=0)::int",
    "consumo_total_tc": "ifnull(Visa_mconsumototal,0) + ifnull(Master_mconsumototal,0)",
    "saldo_total_tc": "ifnull(Visa_msaldototal,0) + ifnull(Master_msaldototal,0)",
    "limite_total_tc": "ifnull(Visa_mlimitecompra,0) + ifnull(Master_mlimitecompra,0)",
    "uso_limite_tc": "(ifnull(Visa_mconsumototal,0) + ifnull(Master_mconsumototal,0)) / "
                     "nullif(ifnull(Visa_mlimitecompra,0) + ifnull(Master_mlimitecompra,0),0)",
    "trx_total": " + ".join(f"ifnull({c},0)" for c in TRX),
    "transf_neto": "ifnull(mtransferencias_recibidas,0) - ifnull(mtransferencias_emitidas,0)",
    "rentab_por_producto": "mrentabilidad / nullif(cproductos,0)",
    "antiguedad_sobre_edad": "cliente_antiguedad / 12.0 / nullif(cliente_edad,0)",
}
DV_DOM = ["consumo_total_tc", "saldo_total_tc", "uso_limite_tc", "trx_total", "transf_neto",
          "rentab_por_producto", "tarjetas_en_cierre"]
NUMERICOS = ("BIGINT", "DOUBLE", "INTEGER", "FLOAT", "HUGEINT", "SMALLINT", "TINYINT")


def construir(con, base_pq, fe_dir, meses):
    """Escribe fe_<mes>.parquet para cada mes de `meses` (saltea los que ya existen)."""
    t0 = time.time()
    base = Path(base_pq).as_posix(); fe_dir = Path(fe_dir); fe_dir.mkdir(parents=True, exist_ok=True)
    tipos = {r[0]: r[1].upper() for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{base}')").fetchall()}
    num = [c for c, t in tipos.items() if c not in (C.ID, C.MES, C.CLASE) and (t in NUMERICOS or t.startswith("DECIMAL"))]
    dv = [c for c in num if c not in ESTATICAS and not c.endswith(FECHA_SUF)] + DV_DOM
    dom_sql = ", ".join(f"{e} AS {n}" for n, e in DOM.items())

    def fuente_lag(suf):
        return ", ".join(f'{DOM[c] if c in DV_DOM else chr(34) + c + chr(34)} AS "{c}__{suf}"' for c in dv)

    din = []
    for c in dv:
        x, a, b = f'cur."{c}"', f'l1."{c}__l1"', f'l2."{c}__l2"'
        din += [f'{x} - {a} AS "{c}_d1"', f'{x} - {b} AS "{c}_d2"']
    din.append('(l1."cpayroll_trx__l1" > 0 AND ifnull(cur."cpayroll_trx",0) = 0)::int AS payroll_perdido')
    feats_din = [d.rsplit(" AS ", 1)[1].strip('"') for d in din]
    existentes = {r[0] for r in con.execute(f"SELECT DISTINCT {C.MES} FROM read_parquet('{base}')").fetchall()}
    base_cols = [c for c in tipos if c not in (C.ID, C.MES, C.CLASE)]
    todas = base_cols + ["n_meses_visto"] + list(DOM) + feats_din
    sel = [C.ID, C.MES, C.CLASE] + [f'CAST("{c}" AS FLOAT) AS "{c}"' for c in todas]
    for mes in meses:
        dest = fe_dir / f"fe_{mes}.parquet"
        if dest.exists():
            continue
        p1, p2 = mes_mas(mes, -1), mes_mas(mes, -2)
        p1 = p1 if p1 in existentes else -1     # -1: mes inexistente -> lag vacío (NULL)
        p2 = p2 if p2 in existentes else -1
        tmp = fe_dir / f"fe_{mes}.parquet.tmp"
        con.execute(f"""COPY (
          WITH cur AS (SELECT *, {dom_sql} FROM read_parquet('{base}') WHERE {C.MES} = {mes}),
               nmv AS (SELECT {C.ID}, n_meses_visto FROM (
                         SELECT {C.ID}, {C.MES}, count(*) OVER (PARTITION BY {C.ID} ORDER BY {C.MES}
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS n_meses_visto
                         FROM (SELECT {C.ID}, {C.MES} FROM read_parquet('{base}') WHERE {C.MES} <= {mes}))
                       WHERE {C.MES} = {mes}),
               l1 AS (SELECT {C.ID}, {fuente_lag("l1")} FROM read_parquet('{base}') WHERE {C.MES} = {p1}),
               l2 AS (SELECT {C.ID}, {fuente_lag("l2")} FROM read_parquet('{base}') WHERE {C.MES} = {p2}),
               db AS (SELECT cur.*, nmv.n_meses_visto, {", ".join(din)}
                      FROM cur LEFT JOIN nmv USING ({C.ID}) LEFT JOIN l1 USING ({C.ID}) LEFT JOIN l2 USING ({C.ID}))
          SELECT {", ".join(sel)} FROM db ORDER BY {C.ID}) TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION zstd)""")
        tmp.replace(dest)
        print(f"[variables] {mes}: {len(todas)} columnas ({time.time()-t0:.0f}s)", flush=True)


def lista(con, fe_dir):
    """Variables que usa el ensamble: todas las construidas menos id/mes/clase y config.EXCLUIR."""
    glob = (Path(fe_dir) / "fe_*.parquet").as_posix()
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{glob}')").fetchall()]
    return [c for c in cols if c not in (C.ID, C.MES, C.CLASE) and c not in C.EXCLUIR]
