"""Evalúa la prueba de estrés de variables rotas (exp19e). Ganancia real con K = 3,5 % de la cartera y meseta 2,5-4,5 % (exp19e, histórico)."""
from pathlib import Path
import numpy as np, polars as pl
import sys as _sys; _sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from churn.utils import meseta_value  # banda relativa 2,5-4,5 % de la cartera
G, C = 1_072_500, 27_500
E, FR = Path("../exp19e"), Path("../prod_val/state/frames")
def met(v, T):
    f = E / v / f"fold_{T}.parquet"
    if not f.exists():
        return None
    d = pl.read_parquet(f).drop("y").join(pl.read_parquet(FR / f"{T}.parquet", columns=["numero_de_cliente", "clase_ternaria"]), on="numero_de_cliente")
    y = (d["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()
    s = np.mean([d[c].to_numpy() for c in d.columns if c.startswith("r_")], 0)
    cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
    k = round(0.035 * len(y))
    return cv[k - 1] / 1e6, meseta_value(cv)
rows = []
for T in (201909, 201910):
    b = {mo: met(f"{mo}_{T}", T) for mo in ("CONG", "ROB")}
    rows.append(dict(T=T, escenario="sin romper", CONG=b["CONG"][0], ROB=b["ROB"][0], RE=None))
    for sc in ("imp15", "azar15", "imp30", "azar30", "imp50", "azar50"):
        r = {mo: met(f"{mo}_{sc}_{T}", T) for mo in ("CONG", "ROB", "RE")}
        rows.append(dict(T=T, escenario=sc, **{mo: (x[0] if x else None) for mo, x in r.items()}))
D = pl.DataFrame(rows)
print(D.with_columns([pl.col(c).round(1) for c in ("CONG", "ROB", "RE")]))
s = D.filter(pl.col("escenario") != "sin romper").group_by("escenario").agg([pl.col(c).mean().round(1) for c in ("CONG", "ROB", "RE")]).sort("escenario")
print(s)
print(D.group_by("escenario").agg([pl.col(c).sum().round(1) for c in ("CONG","ROB","RE")]).sort("escenario"))
