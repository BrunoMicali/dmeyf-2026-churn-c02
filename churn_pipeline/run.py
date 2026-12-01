"""CLI del Pipeline 1.

Ejemplos:
    python run.py --config config/exp.yaml
    python run.py --config config/exp.yaml features.rolling.enabled=true train.optuna.trials=20
    python run.py --config config/exp.yaml --stages quality          # sólo calidad/EDA
    python run.py --config config/exp.yaml --list                    # ver switches
"""
import argparse
import json
import logging

from churn import load_config, run
from churn.core import STAGES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/exp.yaml")
    ap.add_argument("--stages", nargs="*", choices=STAGES)
    ap.add_argument("--list", action="store_true", help="muestra el estado de los switches")
    ap.add_argument("overrides", nargs="*", help="clave.sub=valor")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    cfg = load_config(a.config, a.overrides)
    if a.list:
        for s in STAGES:
            for name, p in (cfg.get(s) or {}).items():
                print(f"{'ON ' if p.get('enabled') else 'off'}  {s}.{name}")
        return
    ctx = run(cfg, a.stages)
    print(json.dumps({"run_dir": str(ctx.run_dir), "metrics": ctx.metrics,
                      "timings": ctx.timings}, indent=2, default=str))


if __name__ == "__main__":
    main()
