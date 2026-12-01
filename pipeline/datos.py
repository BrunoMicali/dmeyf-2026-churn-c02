"""Paso 1: CSV crudo -> base.parquet con clase_ternaria.

La clase se calcula SOLO con los meses <= mes de corte (el mes a puntuar), así que en una validación (backtest)
no hay fuga: un mes queda sin BAJA+2 si el futuro necesario no está antes del corte.
  BAJA+1: el cliente no está en m+1.   BAJA+2: está en m+1 pero no en m+2.   CONTINUA: está en m+1 y m+2.
"""
import os
import tempfile
import time
from pathlib import Path

import duckdb

import config as C


def mes_mas(m, k):
    """AAAAMM + k meses."""
    t = (m // 100) * 12 + (m % 100 - 1) + k
    return (t // 12) * 100 + t % 12 + 1


def _ram():
    try:
        import psutil
        return psutil.virtual_memory().total
    except Exception:
        pass
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        try:
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            s = _MS(); s.dwLength = ctypes.sizeof(s)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return int(s.ullTotalPhys)
        except Exception:
            return None


def duck():
    """Conexión DuckDB con límite de memoria (mitad de la RAM o DMEYF_MEM) y disco de desborde."""
    con = duckdb.connect(":memory:")
    ram = _ram()
    lim = os.environ.get("DMEYF_MEM") or (f"{max(1500, int(ram * 0.5 / 2**20))}MB" if ram else "2200MB")
    con.execute(f"SET memory_limit='{lim}'")
    tmp = Path(tempfile.gettempdir()) / "dmeyf_duckdb"
    tmp.mkdir(parents=True, exist_ok=True)
    con.execute(f"SET temp_directory='{tmp.as_posix()}'")
    con.execute(f"SET threads={C.HILOS}")
    con.execute("SET preserve_insertion_order=false")
    return con


def meses_csv(con, csv):
    return [r[0] for r in con.execute(
        f"SELECT DISTINCT {C.MES} FROM read_csv('{Path(csv).as_posix()}', sample_size=-1) ORDER BY 1").fetchall()]


def _sql_clase(origen):
    m = f"(r.{C.MES}//100)*12 + r.{C.MES}%100"
    return f"""
      WITH raw AS (SELECT * REPLACE (CAST({C.ID} AS BIGINT) AS {C.ID}) FROM {origen}),
      pres AS (SELECT DISTINCT {C.ID} AS id, ({C.MES}//100)*12 + {C.MES}%100 AS mi FROM raw),
      lim  AS (SELECT max(mi) AS mx FROM pres)
      SELECT r.*,
        CASE
          WHEN {m} + 1 <= lim.mx AND p1.id IS NULL THEN 'BAJA+1'
          WHEN {m} + 2 <= lim.mx AND p2.id IS NULL THEN 'BAJA+2'
          WHEN {m} + 2 <= lim.mx THEN 'CONTINUA'
        END AS {C.CLASE}
      FROM raw r CROSS JOIN lim
      LEFT JOIN pres p1 ON p1.id = r.{C.ID} AND p1.mi = {m} + 1
      LEFT JOIN pres p2 ON p2.id = r.{C.ID} AND p2.mi = {m} + 2"""


def preparar_base(con, csv, destino, mes_corte):
    """Escribe destino (parquet) con las filas <= mes_corte y su clase_ternaria calculada solo con esos meses."""
    t0 = time.time()
    origen = f"(SELECT * FROM read_csv('{Path(csv).as_posix()}', sample_size=-1) WHERE {C.MES} <= {mes_corte})"
    con.execute(f"COPY ({_sql_clase(origen)}) TO '{Path(destino).as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    tab = con.execute(f"""SELECT {C.MES}, coalesce({C.CLASE},'(sin clase)') AS clase, count(*) AS n
                          FROM read_parquet('{Path(destino).as_posix()}') GROUP BY 1,2 ORDER BY 1,2""").df()
    print(tab.pivot(index=C.MES, columns="clase", values="n").fillna(0).astype(int).to_string(), flush=True)
    print(f"[datos] base lista en {time.time()-t0:.0f}s -> {destino}", flush=True)


def verdad(con, csv, mes):
    """Clase real de `mes` calculada con TODO el CSV (para medir una validación). Devuelve DataFrame id, clase."""
    origen = f"(SELECT {C.ID}, {C.MES} FROM read_csv('{Path(csv).as_posix()}', sample_size=-1) WHERE {C.MES} <= {mes_mas(mes, 2)})"
    df = con.execute(f"SELECT {C.ID}, {C.CLASE} FROM ({_sql_clase(origen)}) WHERE {C.MES} = {mes}").df()
    if df[C.CLASE].isna().all():
        raise ValueError(f"El CSV no tiene {mes_mas(mes, 2)}: no se puede saber la clase real de {mes}")
    return df
