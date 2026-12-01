"""Decisiones entre etapas de nube/correr_todo.sh (reglas fijadas ANTES de ver resultados).
- etapa1: una variable nueva se adopta si gana a DIVF por >= 1,5 M de meseta media Y en >= 3 de 4 folds; si varias
  cumplen, la de mayor Δ. Si ninguna, la base sigue siendo DIVF.
- confirmacion: arma config/c19_nube_conf.yaml con REF (la base con N semillas) y OPT1-3 (Optuna) con N semillas.
- ganador: OPTi se adopta si gana a REF por >= 1 M y en >= 3 de 4 folds (la mayor Δ); si no, REF.
- config2020: arma config/c20_nube.yaml (frames 2019-2020) con REF = DIVF y GAN = ganador, 10 semillas."""
import copy, re, sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def tabla(md: Path) -> dict:
    out = {}
    for ln in md.read_text().splitlines():
        m = re.match(r"\| (\S+) \| [\d,]+ \| ([+-][\d.]+) \| [^|]+\| [^|]+\| (\d+)/(\d+) \|", ln)
        if m:
            out[m[1]] = (float(m[2]), int(m[3]), int(m[4]))
    return out


def regla(t: dict, dmin: float, defecto: str) -> str:
    ok = {k: d for k, (d, w, n) in t.items() if d >= dmin and w >= 3}
    return max(ok, key=ok.get) if ok else defecto


cmd = sys.argv[1]
c19 = yaml.safe_load((ROOT / "config/c19_nube.yaml").read_text())
if cmd == "etapa1":   # combina lo que gane de cada familia (variables nuevas · BAJA+1 descartadas · BAJA+3 descartadas)
    t = tabla(ROOT.parent / "exp_nube/etapa1_variables.md")
    var = regla({k: x for k, x in t.items() if not k.startswith(("B1X", "B3X", "BFX", "B3M", "CAL_")) and k not in ("DIVF_EXP", "DIVF_FIJO", "DIVF3", "TIMING") and not k.startswith(("NORM_", "FIJO_"))}, 1.5, "DIVF")   # ventanas: decisión aparte (política de actualización)
    b1 = regla({k: x for k, x in t.items() if k.startswith("B1X")}, 1.5, None)
    b3 = regla({k: x for k, x in t.items() if k.startswith("B3X")}, 1.5, None)
    cal = [k for k, (dd, w, n) in t.items() if k.startswith("CAL_") and dd >= 1.0 and w >= 3]
    bfx = "BFX" in t and t["BFX"][0] >= 1.5 and t["BFX"][1] >= 3
    b3m = "B3M" in t and t["B3M"][0] >= 1.5 and t["B3M"][1] >= 3   # correcciones: se suman todas las que ganen
    if b1 is None and b3 is None and not cal and not bfx and not b3m:
        print(var)
    else:   # la combinación no se mide acá: la confirman la etapa 3 (30 semillas) y la 4 (2020)
        base = dict(c19["variants"][var])
        if b1:
            base["b1_descartar"] = c19["variants"][b1]["b1_descartar"]
        if b3:
            base["b3_descartar"] = True
        if bfx:
            base["sin_bajas_falsas"] = True
        if b3m:
            base["baja3"] = {"n_train": 3}
        for k in cal:
            cv = c19["variants"][k]
            if "rank_vars" in cv:
                base["rank_vars"] = sorted(set(base.get("rank_vars", [])) | set(cv["rank_vars"]))
            if cv.get("interpolar"):
                base["interpolar"] = True
            if "drop" in cv:
                base["drop"] = sorted(set(base.get("drop", [])) | set(cv["drop"]))
            if "romper" in cv:   # varias correcciones "romper": se combinan como lista de reglas
                base.setdefault("corregir", []).append(cv["romper"])
        c19["variants"]["BASE1"] = base
        (ROOT / "config/c19_nube.yaml").write_text(yaml.safe_dump(c19, allow_unicode=True, sort_keys=False))
        print("BASE1")
elif cmd == "confirmacion":
    base, n = sys.argv[2], int(sys.argv[3])
    top = yaml.safe_load((ROOT.parent / f"exp_nube/optuna_{base}_top.yaml").read_text())
    ref = {**copy.deepcopy(c19["variants"][base]), "seeds": n}
    cfg = {k: v for k, v in c19.items() if k not in ("variants", "divf")}
    cfg.update(out="../exp_nube_conf", variants={"REF": ref, **{k: {**v, "seeds": n} for k, v in top.items()}})
    (ROOT / "config/c19_nube_conf.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
elif cmd == "ganador":
    print(regla(tabla(ROOT.parent / "exp_nube_conf/etapa3_confirmacion.md"), 1.0, "REF"))
elif cmd == "config2020":
    conf = yaml.safe_load((ROOT / "config/c19_nube_conf.yaml").read_text())
    gan = {**conf["variants"][sys.argv[2]], "seeds": 20}
    cfg = {**{k: v for k, v in c19.items() if k not in ("variants", "divf")},
           "frames": "../prod2/state/frames", "eda": "../prod2/state/eda", "broken_json": "../prod2/state/broken.json",
           "out": "../exp_nube20", "dev_folds": [201911, 201912, 202001, 202002, 202003, 202004],
           "variants": {"REF": {**copy.deepcopy(c19["variants"]["DIVF"]), "seeds": 20}, "GAN": gan}}
    (ROOT / "config/c20_nube.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
elif cmd == "distribucion":   # etapa 5: distribución de ganancias por semilla (N semillas), folds 2019 y 2020
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    conf = yaml.safe_load((ROOT / "config/c19_nube_conf.yaml").read_text())
    base = {"n_train": 3, "members": ["base", "baja12"], "lags": [1, 2], "dominio": False}
    mods = {"BASE_SIMPLE": {"n_train": 3, "members": ["base"], "lags": [], "dominio": False},
            "H1": {**base, "hist6": {"n": 6, "vars": 30}},
            "DIVF": copy.deepcopy(c19["variants"]["DIVF"]),
            "GANADOR": copy.deepcopy(conf["variants"][sys.argv[2]])}
    cfg = {**{k: v for k, v in c19.items() if k not in ("variants", "divf")},
           "frames": "../prod2/state/frames", "eda": "../prod2/state/eda", "broken_json": "../prod2/state/broken.json",
           "out": "../exp_dist", "dev_folds": [201907, 201908, 201909, 201910, 201911, 201912, 202001, 202002, 202003, 202004],
           "variants": {k: {**v, "seeds": n} for k, v in mods.items()}}
    (ROOT / "config/c_dist.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))

