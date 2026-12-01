"""Panel de control del pipeline de churn.

    streamlit run dashboard/app.py -- --root ..            # carpeta con monitoring/, quality_c02/, etc.

Lee (si existen): monitoring/history.parquet (Pipeline 2), quality_*/ (perfil de meses),
backtest_*/ (folds), seasonality_*/ y regimen_*.md. Nada se calcula acá: sólo se muestra.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ap = argparse.ArgumentParser()
ap.add_argument("--root", default="..")
args, _ = ap.parse_known_args(sys.argv[1:])

st.set_page_config(page_title="Churn · panel", layout="wide")
root = Path(st.sidebar.text_input("Carpeta raíz", args.root)).expanduser()
st.sidebar.caption("Pipeline 2 escribe en monitoring/. Los análisis salen de quality_*, backtest_*, seasonality_*.")


@st.cache_data(show_spinner=False)
def read_pq(p: str) -> pd.DataFrame:
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def read_csv(p: str) -> pd.DataFrame:
    return pd.read_csv(p)


def dirs(prefix: str) -> list[Path]:
    return sorted(p for p in root.glob(f"{prefix}*") if p.is_dir())


def mes_label(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.astype(int).astype(str), format="%Y%m")


def md(path: Path):
    if path.exists():
        st.markdown(path.read_text())
    else:
        st.info(f"No existe {path.name}")


PANDEMIA = (pd.Timestamp("2020-03-01"), pd.Timestamp("2020-09-30"))


def shade(fig):
    fig.add_vrect(x0=PANDEMIA[0], x1=PANDEMIA[1], fillcolor="grey", opacity=0.15, line_width=0,
                  annotation_text="pandemia", annotation_position="top left")
    return fig


t0, t1, t2, t3, t4, t5 = st.tabs(["EDA", "Ciclo mensual", "Calidad de datos", "Modelo (backtest)", "Estacionalidad", "Régimen"])

# ------------------------------------------------------------------ 0. EDA
with t0:
    ed = dirs("eda")
    if not ed:
        st.info("No hay carpetas eda_*. Corré scripts/eda.py.")
    else:
        e = ed[0]
        f = e / "auc_univariado.csv"
        if f.exists():
            A = read_csv(str(f)).dropna(subset=["fuerza"]).head(40)
            long = A.melt("var", ["auc_pre", "auc_pandemia", "auc_post"], var_name="periodo", value_name="AUC")
            fig = px.scatter(long, x="AUC", y="var", color="periodo", height=900, title="AUC univariado para BAJA+2 (40 más predictivas)")
            fig.add_vline(x=0.5, line_dash="dot")
            st.plotly_chart(fig.update_yaxes(categoryorder="array", categoryarray=A["var"][::-1].tolist()), width="stretch")
        md(e / "eda.md")


# ------------------------------------------------------------------ 1. Ciclo mensual (Pipeline 2)
with t1:
    hf = root / "monitoring" / "history.parquet"
    if not hf.exists():
        st.info("Todavía no hay ciclos mensuales (monitoring/history.parquet). Se crea al correr churn.monthly.")
    else:
        h = read_pq(str(hf)).sort_values("foto_mes")
        last = h.iloc[-1]
        c = st.columns(4)
        c[0].metric("Último mes procesado", int(last["foto_mes"]))
        c[1].metric("Tiempo del ciclo (s)", f"{last.get('total_secs', float('nan')):.0f}",
                    help="Objetivo: menos de 900 s")
        n_al = int(h["alerts"].fillna("").ne("").sum()) if "alerts" in h else 0
        c[2].metric("Ciclos con alertas", n_al)
        if "real_eficiencia" in h and pd.notna(last.get("real_eficiencia")):
            c[3].metric("Eficiencia real (M-2)", f"{last['real_eficiencia']:.0%}")
        if "alerts" in h and last.get("alerts"):
            st.error("Alertas del último ciclo:\n\n- " + str(last["alerts"]).replace(" | ", "\n- "))
        num = [c_ for c_ in h.select_dtypes("number").columns if c_ != "foto_mes"]
        default = [c_ for c_ in ("real_ganancia", "real_ganancia_max", "total_secs", "drifted_vars") if c_ in num] or num[:3]
        sel = st.multiselect("Métricas", num, default)
        h["mes"] = mes_label(h["foto_mes"])
        for col in sel:
            st.plotly_chart(shade(px.line(h, x="mes", y=col, markers=True, title=col)), width="stretch")
        tcols = [c_ for c_ in h.columns if c_.startswith("t_")]
        if tcols:
            st.plotly_chart(px.bar(h.melt("mes", tcols), x="mes", y="value", color="variable",
                                   title="Tiempo por etapa (s)"), width="stretch")
        st.dataframe(h.drop(columns=["mes"]).tail(24), width="stretch")

# ------------------------------------------------------------------ 2. Calidad
with t2:
    qd = dirs("quality")
    if not qd:
        st.info("No hay carpetas quality_*. Corré scripts/profile_months.py.")
    else:
        q = qd[0] if len(qd) == 1 else Path(st.selectbox("Carpeta de calidad", [str(x) for x in qd]))
        ms = read_csv(str(q / "month_summary.csv"))
        ms["mes"] = mes_label(ms["foto_mes"])
        a, b = st.columns(2)
        a.plotly_chart(shade(px.line(ms, x="mes", y="filas", title="Clientes por mes", markers=True)), width="stretch")
        long = ms.melt("mes", ["tasa_baja1", "tasa_baja2"], var_name="tasa", value_name="valor").dropna()
        b.plotly_chart(shade(px.line(long, x="mes", y="valor", color="tasa", title="Tasa de BAJA+1 y BAJA+2", markers=True)),
                       width="stretch")
        for name, label in [("broken_vars.csv", "Variables rotas (constantes en un mes)"),
                            ("zero_jumps.csv", "Saltos de ceros"), ("null_jumps.csv", "Saltos de nulos"),
                            ("late_start_vars.csv", "Variables que arrancan tarde"), ("constant_vars.csv", "Constantes")]:
            f = q / name
            if f.exists():
                d = read_csv(str(f))
                with st.expander(f"{label} ({len(d)})"):
                    if "foto_mes" in d and len(d):
                        cnt = d.groupby("foto_mes").size().reset_index(name="variables")
                        cnt["mes"] = mes_label(cnt["foto_mes"])
                        st.plotly_chart(px.bar(cnt, x="mes", y="variables"), width="stretch")
                    st.dataframe(d, width="stretch")
        if (q / "psi_prev.csv").exists():
            p = read_csv(str(q / "psi_prev.csv"))
            with st.expander("PSI contra el mes anterior"):
                st.dataframe(p.head(200), width="stretch")
        with st.expander("Resumen de calidad"):
            md(q / "quality_summary.md")
        vf = q / "var_month_stats.parquet"
        if vf.exists():
            vs = read_pq(str(vf))
            var = st.selectbox("Evolución de una variable", sorted(vs["var"].unique()))
            d = vs[vs["var"] == var].sort_values("foto_mes")
            d["mes"] = mes_label(d["foto_mes"])
            st.plotly_chart(shade(px.line(d.melt("mes", ["mean", "median", "zero_pct", "null_pct"]), x="mes", y="value",
                                          facet_row="variable", height=600).update_yaxes(matches=None)), width="stretch")

# ------------------------------------------------------------------ 3. Backtest
GAIN, COST = 1_072_500, 27_500


def fold_gain(df: pd.DataFrame, score: str, k_mult: float, thr: float, beta: float, kr: tuple[int, int]):
    y, s = df["y"].to_numpy(), df[score].to_numpy()
    o = np.argsort(-s, kind="stable")
    cum = np.cumsum(np.where(y[o] == 1, GAIN, -COST))
    k0 = int((df["p_base"] / (df["p_base"] + (1 - df["p_base"]) / beta) > thr).sum())
    k = int(min(np.clip(round(k_mult * k0), *kr), len(cum)))
    return cum, k


with t3:
    bd = dirs("backtest")
    if not bd:
        st.info("No hay carpetas backtest_*.")
    else:
        b_dir = bd[0] if len(bd) == 1 else Path(st.selectbox("Carpeta de backtest", [str(x) for x in bd]))
        variants = sorted(p.name for p in b_dir.iterdir() if p.is_dir())
        v = st.selectbox("Variante", variants)
        files = sorted((b_dir / v).glob("fold_*.parquet"))
        c1, c2, c3 = st.columns(3)
        mult = c1.number_input("K = mult × K0", 0.5, 3.0, 1.5, 0.1)
        beta = c2.number_input("β (undersampling)", 0.01, 1.0, 0.1, 0.01)
        kr = (c3.number_input("K mínimo", 1, 100000, 8000, 500), c3.number_input("K máximo", 1, 100000, 15000, 500))
        rows, curves = [], {}
        for f in files:
            T = int(f.stem.split("_")[1])
            df = pd.read_parquet(f)
            rcols = [c_ for c_ in df.columns if c_.startswith("r_")]
            df["ens"] = df[rcols].mean(axis=1)
            for sc in ("r_base", "ens"):
                cum, k = fold_gain(df, sc, mult, 0.025, beta, kr)
                rows.append(dict(fold=T, puntaje=sc.replace("r_", ""), positivos=int(df["y"].sum()), K=k,
                                 ganancia_M=cum[k - 1] / 1e6, optimo_M=cum.max() / 1e6, K_optimo=int(cum.argmax() + 1)))
                if sc == "ens":
                    curves[T] = cum
        r = pd.DataFrame(rows)
        if r.empty:
            st.info("Sin folds.")
        else:
            r["mes"] = mes_label(r["fold"])
            st.plotly_chart(shade(px.line(r.melt(["mes", "puntaje"], ["ganancia_M", "optimo_M"]), x="mes", y="value",
                                          color="puntaje", line_dash="variable", markers=True,
                                          title="Ganancia por fold (millones)")), width="stretch")
            st.dataframe(r.drop(columns="mes").round(2), width="stretch")
            T = st.selectbox("Curva de ganancia del fold", list(curves))
            cum = curves[T]
            fig = go.Figure(go.Scatter(x=np.arange(1, len(cum) + 1)[:30000], y=cum[:30000] / 1e6, name="ganancia"))
            fig.update_layout(xaxis_title="K (envíos)", yaxis_title="M")
            st.plotly_chart(fig, width="stretch")
        for rep in sorted(b_dir.glob("report_*.md")):
            with st.expander(rep.name):
                st.markdown(rep.read_text())

# ------------------------------------------------------------------ 4. Estacionalidad
with t4:
    sd = dirs("seasonality")
    if not sd:
        st.info("No hay carpetas seasonality_*. Corré scripts/seasonality.py.")
    else:
        s = sd[0]
        md(s / "estacionalidad_resumen.md")
        f = s / "antiguedad_tasa.csv"
        if f.exists():
            d = read_csv(str(f))
            xcol, ycol = d.columns[0], [c_ for c_ in d.columns if "tasa" in c_][:1]
            if ycol:
                st.plotly_chart(px.line(d, x=xcol, y=ycol[0], title="BAJA+2 por antigüedad"), width="stretch")
        f = s / "agregado_acf.csv"
        if f.exists():
            with st.expander("Autocorrelación"):
                st.dataframe(read_csv(str(f)), width="stretch")

# ------------------------------------------------------------------ 5. Régimen
with t5:
    rm = sorted(root.glob("regimen*.md"))
    if rm:
        for f in rm:
            st.markdown(f.read_text())
    else:
        st.info("Corré scripts/regimen.py.")
