"""Carga común de los tableros (comercial y técnico). Sólo lee: state/ y output/ del pipeline."""
import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config/prod.yaml")
args, _ = ap.parse_known_args(sys.argv[1:])
cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
root = Path(cfg["root"])
S = root / "state"
OUT = root / "output"
B = cfg["business"]
CHAMP = cfg["champion"]
REF = next((n for n, v in cfg["models"].items() if v.get("reentrena")), None)
Q = cfg["quality"]


def rd(rel: str) -> pd.DataFrame:
    f = S / rel
    return pd.read_parquet(f) if f.exists() else pd.DataFrame()


def mes(s):
    return pd.to_datetime(s.astype(int).astype(str), format="%Y%m")


def nombre_mes(m: int) -> str:
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    return f"{meses[int(m) % 100 - 1]} {int(m) // 100}"


def cargar():
    H = rd("history.parquet")
    R = rd("results.parquet")
    P = {p.stem: pd.read_parquet(p) for p in (S / "panel").glob("*.parquet")} if (S / "panel").exists() else {}
    for d in [H, R, *P.values()]:
        if not d.empty and "foto_mes" in d:
            d["mes"] = mes(d["foto_mes"])
    if not H.empty:
        H = H.sort_values("foto_mes")
    return H, R, P


def entregado(R: pd.DataFrame, P: dict) -> pd.DataFrame:
    """Resultado real del modelo efectivamente entregado cada mes."""
    E = P.get("entregas", pd.DataFrame())
    if R.empty:
        return R
    if E.empty:
        return R[R["modelo"] == CHAMP].copy()
    m = E.set_index("foto_mes")["entregado"].to_dict()
    r = R[R.apply(lambda x: x["modelo"] == m.get(x["foto_mes"], CHAMP), axis=1)].copy()
    return r.sort_values("foto_mes")
