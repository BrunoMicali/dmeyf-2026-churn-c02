"""Evalúa la prueba de estrés v2 con divf (exp19e2): CONG (congelado, sin respaldo) vs REL (opción a: ventana larga sin
las variables rotas) vs RE3 (opción b: divf móvil de 3 meses sin las variables rotas). Ganancia real (millones) con
K = 3,5 % de la cartera y banda relativa 2,5-4,5 %; peso = importancia (gain) del divf congelado que dependía de las rotas."""
from pathlib import Path
import json
import numpy as np, polars as pl, yaml, lightgbm as lgb
G, C = 1_072_500, 27_500
E, FR = Path("../exp19e2"), Path("../prod_val/state/frames")
CFG = yaml.safe_load(open("config/c19_estres2.yaml"))["variants"]
def met(v, T):
    f = E / v / f"fold_{T}.parquet"
    if not f.exists():
        return None
    d = pl.read_parquet(f).drop("y").join(pl.read_parquet(FR / f"{T}.parquet", columns=["numero_de_cliente", "clase_ternaria"]), on="numero_de_cliente")
    y = (d["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()
    s = np.mean([d[c].to_numpy() for c in d.columns if c.startswith("r_")], 0)
    cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
    n = len(y)
    return cv[round(0.035 * n) - 1] / 1e6, cv[round(0.025 * n) - 1:round(0.045 * n)].mean() / 1e6
def base(nme):
    if nme.startswith("h6_"):
        nme = nme[3:]
        for st in ("_media", "_desvio", "_pendiente", "_ult_menos_max", "_meses_cero"):
            if nme.endswith(st):
                nme = nme[:-len(st)]
    return nme.split("_lag")[0].split("_delta")[0]
IMP = {}
def peso(T, vs):
    if T not in IMP:
        imp, nm = {}, 0
        names = json.loads((E / "modelos" / f"DIVF_{T}" / "variables.json").read_text())
        for f in (E / "modelos" / f"DIVF_{T}").glob("*_*.txt"):
            b = lgb.Booster(model_file=str(f)); g = b.feature_importance("gain"); g = g / g.sum(); nm += 1
            for n_, x in zip(names, g):
                imp[base(n_)] = imp.get(base(n_), 0) + x
        IMP[T] = {k: x / nm for k, x in imp.items()}
    return sum(IMP[T].get(v, 0) for v in vs)
rows = []
for T in (201909, 201910):
    c0, r0 = met(f"CONG_{T}", T), met(f"RE3_{T}", T)
    rows.append(dict(T=T, esc="sin romper", peso=0.0, CONG=c0[0], REL=None, RE3=r0[0], CONGb=c0[1], RELb=None, RE3b=r0[1]))
    for sc in ("azar15", "azar30", "imp15", "imp30", "imp50", "prev15", "prev30", "driftctrx", "drifttop5"):
        v = CFG[f"CONG_{sc}_{T}"]
        vs = (v.get("romper") or v.get("escalar"))["vars"]
        r = {mo: met(f"{mo}_{sc}_{T}", T) for mo in ("CONG", "REL", "RE3")}
        rows.append(dict(T=T, esc=sc, peso=peso(T, vs), **{mo: (x[0] if x else None) for mo, x in r.items()},
                         **{mo + "b": (x[1] if x else None) for mo, x in r.items()}))
D = pl.DataFrame(rows)
cols = ["CONG", "REL", "RE3", "CONGb", "RELb", "RE3b"]
pl.Config.set_tbl_rows(40); pl.Config.set_tbl_cols(12)
print(D.with_columns([pl.col(c).round(1) for c in cols] + [(pl.col("peso") * 100).round(1)]))
print(D.group_by("esc", maintain_order=True).agg([(pl.col("peso").mean() * 100).round(1)] + [pl.col(c).mean().round(1) for c in cols]))
D.write_csv(E / "estres2.csv")
