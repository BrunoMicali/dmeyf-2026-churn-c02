"""Conversión del archivo recibido (CSV / CSV.GZ / Parquet) a Parquet particionado por mes.

    python -m churn.ingest data/raw/competencia.csv.gz data/parquet

Pensado para PCs con poca RAM: el CSV se lee por tandas de filas (nunca entero en memoria).
  Pasada 1: lee sólo (cliente, mes) y calcula `clase_ternaria` con las reglas de la cátedra:
            BAJA+1 = no está en m+1 · BAJA+2 = está en m+1 y no en m+2 · CONTINUA = está en ambos
            · vacía donde el futuro necesario no está en el archivo.
            Si el archivo ya trae la columna, se respeta y no se recalcula.
  Pasada 2: parsea todo con tipos chicos (Float32; Int32 en el mes) y escribe
            `dst/foto_mes=YYYYMM/part-NNNNN.parquet` (zstd).
Agregar un mes nuevo (Pipeline 2) es escribir una partición más, sin tocar la historia.
"""
from __future__ import annotations

import argparse
import gzip
import io
import itertools
import logging
import shutil
import time
from pathlib import Path

import polars as pl

log = logging.getLogger("churn")
NULLS = ["", "NA", "NaN"]


# --------------------------------------------------------------------------- #
# lectura por tandas
# --------------------------------------------------------------------------- #
def _open(src: Path):
    return gzip.open(src, "rb") if src.suffix == ".gz" else open(src, "rb")


def _chunks(src: Path, rows: int):
    """Genera (encabezado, cuerpo) con `rows` filas por tanda."""
    with _open(src) as f:
        header = f.readline()
        while True:
            lines = list(itertools.islice(f, rows))
            if not lines:
                return
            yield header, b"".join(lines)


def _schema(header: bytes, id_col: str, month_col: str, target_col: str) -> dict:
    """Tipos explícitos para no depender de la inferencia: hay variables vacías en los
    primeros meses (aparecen después) y ids escritos como 4.8e+07."""
    names = header.decode().strip().split(",")
    sch = {c: pl.Float32 for c in names}
    sch[id_col], sch[month_col] = pl.Float64, pl.Int32
    if target_col in names:
        sch[target_col] = pl.String
    return sch


def _parse(header: bytes, body: bytes, sch: dict, id_col: str, target_col: str,
           columns: list[str] | None = None, add_target: bool = True) -> pl.DataFrame:
    df = pl.read_csv(io.BytesIO(header + body), schema_overrides=sch, null_values=NULLS, columns=columns)
    df = df.with_columns(pl.col(id_col).round(0).cast(pl.Int64))
    if add_target and columns is None and target_col not in df.columns:
        df = df.with_columns(pl.lit(None, dtype=pl.String).alias(target_col))
    return df


# --------------------------------------------------------------------------- #
# clase_ternaria
# --------------------------------------------------------------------------- #
def month_index(col: str) -> pl.Expr:
    return (pl.col(col) // 100) * 12 + (pl.col(col) % 100 - 1)


def build_labels(keys: pl.DataFrame, id_col: str, month_col: str) -> pl.DataFrame:
    """keys = (cliente, mes) de todo el archivo → (cliente, mes, clase_ternaria)."""
    k = keys.with_columns(_mi=month_index(month_col).cast(pl.Int64))
    mi_min, mi_max = k["_mi"].min(), k["_mi"].max()
    k = k.with_columns(_key=pl.col(id_col) * 256 + (pl.col("_mi") - mi_min))   # ≤ 255 meses
    present = k["_key"]
    k = k.with_columns(_h1=(pl.col("_key") + 1).is_in(present), _h2=(pl.col("_key") + 2).is_in(present))
    lab = (pl.when(pl.col("_mi") + 1 > mi_max).then(None)
             .when(~pl.col("_h1")).then(pl.lit("BAJA+1"))
             .when(pl.col("_mi") + 2 > mi_max).then(None)
             .when(~pl.col("_h2")).then(pl.lit("BAJA+2"))
             .otherwise(pl.lit("CONTINUA")))
    return k.select(id_col, month_col, lab.alias("clase_ternaria"))


def relabel(parquet_dir: Path, months: list[int], cfg: dict) -> None:
    """Recalcula clase_ternaria de `months` sobre un dataset ya particionado
    (Pipeline 2: al llegar un mes nuevo se completan las clases de M-2 y M-1)."""
    d = cfg["data"]
    idc, mc, tc = d["id_col"], d["month_col"], d["target_col"]
    available = {int(p.name.split("=")[1]) for p in parquet_dir.glob(f"{mc}=*")}
    mx = max(available)

    def ids(month):
        return pl.scan_parquet(parquet_dir / f"{mc}={month}" / "*.parquet").select(idc).collect()[idc]

    for t in months:
        if t not in available:
            continue
        t1, t2 = _add(t, 1), _add(t, 2)
        part = parquet_dir / f"{mc}={t}"
        df = pl.read_parquet(part / "*.parquet")
        if t1 > mx:
            continue                                    # sin futuro: queda vacía
        lab = pl.when(~df[idc].is_in(ids(t1))).then(pl.lit("BAJA+1"))
        lab = (lab.when(~df[idc].is_in(ids(t2))).then(pl.lit("BAJA+2")).otherwise(pl.lit("CONTINUA"))
               if t2 <= mx else lab.otherwise(pl.lit(None, dtype=pl.String)))
        df = df.with_columns(lab.alias(tc))
        for f in part.glob("*.parquet"):
            f.unlink()
        df.write_parquet(part / "00000000.parquet", compression="zstd")
        log.info(f"[labels] {t}: {df[tc].value_counts().sort(tc).rows()}")


def _add(yyyymm: int, k: int) -> int:
    y, m = divmod(yyyymm, 100)
    t = y * 12 + (m - 1) + k
    return (t // 12) * 100 + t % 12 + 1


# --------------------------------------------------------------------------- #
# ingesta
# --------------------------------------------------------------------------- #
def ingest(src: str | Path, dst: str | Path, id_col: str = "numero_de_cliente",
           month_col: str = "foto_mes", target_col: str = "clase_ternaria",
           rows: int = 250_000, overwrite: bool = False) -> Path:
    src, dst = Path(src), Path(dst)
    t0 = time.perf_counter()
    if overwrite and dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    if src.suffix == ".parquet":
        _from_parquet(src, dst, month_col)
        return dst

    first_header = next(_chunks(src, 1))[0]
    sch = _schema(first_header, id_col, month_col, target_col)
    has_target = target_col in sch

    labels = None
    if not has_target:                                   # pasada 1: sólo (cliente, mes)
        keys = pl.concat([_parse(h, b, sch, id_col, target_col, columns=[id_col, month_col])
                          for h, b in _chunks(src, rows)])
        labels = build_labels(keys, id_col, month_col).rename({"clase_ternaria": target_col})
        log.info(f"[ingest] pasada 1: {keys.height:,} filas, {keys[month_col].n_unique()} meses "
                 f"({time.perf_counter() - t0:.0f}s)")
        del keys

    n = 0
    for i, (h, b) in enumerate(_chunks(src, rows)):      # pasada 2: todo, por tandas
        df = _parse(h, b, sch, id_col, target_col, add_target=labels is None)
        if labels is not None:
            df = df.join(labels, on=[id_col, month_col], how="left")
        for (m,), part in df.partition_by(month_col, as_dict=True, maintain_order=True).items():
            out = dst / f"{month_col}={m}"
            out.mkdir(exist_ok=True)
            part.write_parquet(out / f"part-{i:05d}.parquet", compression="zstd")
        n += df.height
        log.info(f"[ingest] tanda {i + 1}: {n:,} filas escritas ({time.perf_counter() - t0:.0f}s)")
    return dst


def _from_parquet(src: Path, dst: Path, month_col: str) -> None:
    pl.scan_parquet(src).collect().write_parquet(dst, partition_by=month_col, compression="zstd")


def append_month(src: str | Path, dst: str | Path, month_col: str = "foto_mes",
                 target_col: str = "clase_ternaria", id_col: str = "numero_de_cliente") -> list[int]:
    """Agrega (o reemplaza) los meses contenidos en `src` al dataset particionado."""
    src, dst = Path(src), Path(dst)
    if src.suffix == ".parquet":
        df = pl.read_parquet(src)
        if target_col not in df.columns:
            df = df.with_columns(pl.lit(None, dtype=pl.String).alias(target_col))
    else:
        h, b = next(_chunks(src, 10**9))
        df = _parse(h, b, _schema(h, id_col, month_col, target_col), id_col, target_col)
    months = sorted(df[month_col].unique().to_list())
    for m in months:
        part = dst / f"{month_col}={m}"
        if part.exists():
            shutil.rmtree(part)
    df.write_parquet(dst, partition_by=month_col, compression="zstd")
    return months


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--rows", type=int, default=250_000, help="filas por tanda (bajar si falta RAM)")
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    ingest(a.src, a.dst, rows=a.rows, overwrite=a.overwrite)
