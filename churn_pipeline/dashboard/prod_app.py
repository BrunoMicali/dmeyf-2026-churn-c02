"""Panel de seguimiento del pipeline productivo (reporte acumulativo).

    streamlit run dashboard/prod_app.py -- --config config/prod.yaml

Se actualiza solo: cada vez que el pipeline procesa un mes, escribe en state/ y el panel lo lee al recargar.
Lee: state/history.parquet (una fila por mes procesado), state/results.parquet (resultado real de cada
modelo cuando llega la BAJA+2 de ese mes), state/drift.parquet, state/quality_stats.parquet,
state/broken.json, state/scores/<modelo>/fold_<mes>.parquet y output/churn_<mes>.csv.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import yaml

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config/prod.yaml")
args, _ = ap.parse_known_args(sys.argv[1:])
cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
root = Path(cfg["root"])
S = root / "state"
B = cfg["business"]
CHAMP = cfg["champion"]
NOMBRES = {CHAMP: f"{CHAMP} (entregado)"}

st.set_page_config(page_title="Churn · seguimiento en producción", layout="wide")
st.title("Seguimiento del pipeline de churn (BAJA+2)")


def rd(name):
    f = S / name
    return pd.read_parquet(f) if f.exists() else pd.DataFrame()


def mes(s):
    return pd.to_datetime(s.astype(int).astype(str), format="%Y%m")


H, R, D, Q = rd("history.parquet"), rd("results.parquet"), rd("drift.parquet"), rd("quality_stats.parquet")
if H.empty:
    st.warning("Todavía no hay meses procesados. Correr `python -m churn.prod init` y luego `run`.")
    st.stop()
H = H.sort_values("foto_mes")
H["mes"] = mes(H["foto_mes"])
prod = H[H["fase"] == "produccion"]
last = H.iloc[-1]

# --------------------------------------------------------------------- encabezado
c = st.columns(5)
c[0].metric("Último mes procesado", int(last["foto_mes"]), help=f"fase: {last['fase']}")
c[1].metric("Clientes a contactar (K)", f"{int(last['K']):,}" if pd.notna(last.get("K")) else "—",
            help=(f"K = {cfg['business']['k_frac']:.1%} de la cartera" if cfg['business'].get('k_frac') else f"K = {cfg['business']['k0_mult']} × K0") + ", K0 = clientes con probabilidad > 2,5 % (equilibrio costo/ganancia)")
c[2].metric("Tiempo del ciclo", f"{last['segundos_total']:.0f} s", help="límite de la consigna: 900 s")
if not R.empty:
    rc = R[R["modelo"] == CHAMP].sort_values("foto_mes")
    if len(rc):
        x = rc.iloc[-1]
        c[3].metric(f"Ganancia real {int(x['foto_mes'])}", f"{x['ganancia']:.0f} M",
                    help="se conoce 2 meses después, cuando llega la BAJA+2")
        c[4].metric("Eficiencia (real / óptima)", f"{x['ganancia'] / x['ganancia_optima']:.0%}")
al = str(last.get("alertas") or "")
if al:
    st.error("**Alertas del último mes**\n\n- " + al.replace(" | ", "\n- "))
else:
    st.success("Sin alertas en el último mes")

(t0, t1, t_err, t2, t2b, t_ens, t_deg, t_var, t_cal, t7, t3, t_sim, t_seg, t_seg2, t_tem, t4, t5, t6) = st.tabs([
    "Resumen y decisiones", "Resultados reales", "Errores", "Campeón vs retadores", "Contra un modelo simple", "Ensamble",
    "Degradación", "Variables", "Calibración", "Políticas en sombra", "Puntajes y K", "Simulador de K",
    "Segmentos y perfiles", "Seguimiento de clientes", "Señales tempranas", "Datos: calidad y drift", "Operación",
    "Salida del mes"])

# --------------------------------------------------------------------- políticas en sombra
with t7:
    st.caption("Reglas alternativas de envío medidas con los puntajes del campeón, sin aplicarlas. "
               "k100/k125/k150: K = mult × K0 · prior: probabilidad corregida por la tasa de BAJA+1 observada en M-1 · "
               "segmento: umbral por sueldo × actividad aprendido sólo con meses anteriores.")
    sc = [x for x in ["ganancia", "sombra_frac30", "sombra_frac35", "sombra_frac40", "sombra_k100", "sombra_k125",
                      "sombra_k150", "sombra_prior", "sombra_segmento", "ganancia_optima"] if x in R.columns]
    rc = R[R["modelo"] == CHAMP].copy() if not R.empty else pd.DataFrame()
    if rc.empty or len(sc) <= 2:
        st.info("Todavía no hay meses evaluados con políticas en sombra.")
    else:
        rc["mes"] = mes(rc["foto_mes"])
        st.plotly_chart(px.line(rc, x="mes", y=sc, markers=True, title="Ganancia real por política (millones)"),
                        width="stretch")
        tab = rc[["foto_mes"] + sc].round(1)
        st.dataframe(tab, width="stretch", hide_index=True)
        tot = rc[sc].sum().round(1).rename("total").to_frame().T
        tot["meses_evaluados"] = len(rc)
        st.markdown("**Total de los meses evaluados** (una política conviene si gana de forma sostenida, no por un mes)")
        st.dataframe(tot, width="stretch", hide_index=True)

# --------------------------------------------------------------------- 1. resultados reales
with t1:
    st.caption("Cada mes M se evalúa cuando se procesa M+2: recién ahí se sabe quién fue BAJA+2. "
               "Ganancia real = con el K que se usó; óptima = la mejor posible con ese ranking (mide al modelo, no a la regla de K).")
    if R.empty:
        st.info("Todavía no hay meses con resultado real.")
    else:
        R["mes"] = mes(R["foto_mes"])
        rc = R[R["modelo"] == CHAMP].copy()
        fig = go.Figure()
        fig.add_bar(x=rc["mes"], y=rc["ganancia"], name="ganancia real (K usado)")
        fig.add_scatter(x=rc["mes"], y=rc["ganancia_optima"], name="ganancia óptima", mode="lines+markers")
        fig.update_layout(title=f"Campeón: ganancia real vs óptima (millones)", yaxis_title="M")
        st.plotly_chart(fig, width="stretch")
        rc["eficiencia"] = rc["ganancia"] / rc["ganancia_optima"]
        rc["K usado / K óptimo"] = rc["K"] / rc["K_optimo"]
        a, b = st.columns(2)
        a.plotly_chart(px.line(rc, x="mes", y=["precision", "recall"], markers=True,
                               title="Precisión y cobertura de BAJA+2 en los enviados"), width="stretch")
        b.plotly_chart(px.bar(rc, x="mes", y=["bajas2_enviadas", "bajas1_enviadas"], barmode="group",
                              title="BAJA+2 (paga) y BAJA+1 (llega tarde) entre los enviados"), width="stretch")
        st.dataframe(rc[["foto_mes", "clientes", "bajas2", "K", "K_optimo", "ganancia", "ganancia_optima", "eficiencia",
                         "ganancia_meseta", "precision", "recall", "bajas2_enviadas", "bajas1_enviadas", "auc"]]
                     .round(3), width="stretch", hide_index=True)

# --------------------------------------------------------------------- 2. campeón vs retadores
with t2:
    st.caption("Los retadores se puntúan igual que el campeón pero no se entregan (los del catálogo están congelados; "
               "'reentrena' se reentrena cada mes). "
               "Si un retador le gana al campeón de forma sostenida, es candidato a reemplazarlo.")
    if R.empty:
        st.info("Todavía no hay resultados reales.")
    else:
        R["modelo_"] = R["modelo"].map(lambda m: NOMBRES.get(m, m))
        met = st.radio("Métrica", ["ganancia", "ganancia_optima", "ganancia_meseta", "auc"], horizontal=True,
                       help="ganancia: con su propio K · óptima: mejor K posible · meseta: media con K en el rango de referencia")
        st.plotly_chart(px.line(R, x="mes", y=met, color="modelo_", markers=True, title=f"{met} por modelo"), width="stretch")
        piv = R.pivot_table(index="foto_mes", columns="modelo", values=met)
        if CHAMP in piv:
            dif = piv.sub(piv[CHAMP], axis=0).drop(columns=CHAMP)
            st.markdown("**Diferencia contra el campeón** (positivo = el retador fue mejor)")
            st.dataframe(dif.round(2), width="stretch")
            tot = R.groupby("modelo")[["ganancia", "ganancia_optima", "ganancia_meseta", "auc"]].mean().round(3)
            tot["meses ganados al campeón"] = [(dif[m] > 0).sum() if m in dif else None for m in tot.index]
            st.markdown("**Promedio en todos los meses evaluados**")
            st.dataframe(tot, width="stretch")
        # curva de ganancia del último mes evaluado
        m_last = int(R["foto_mes"].max())
        fig = go.Figure()
        ff = S / "frames" / f"{m_last}.parquet"
        fr = pd.read_parquet(ff, columns=["numero_de_cliente", "clase_ternaria"]) if ff.exists() else None
        for name in (cfg["models"] if fr is not None else []):
            f = S / "scores" / name / f"fold_{m_last}.parquet"
            if not f.exists():
                continue
            df = pd.read_parquet(f).drop(columns="y").merge(fr, on="numero_de_cliente", how="left")
            sc = df[[c for c in df.columns if c.startswith("r_")]].mean(axis=1).to_numpy()
            y = (df["clase_ternaria"] == "BAJA+2").to_numpy()
            cv = np.cumsum(np.where(y[np.argsort(-sc, kind="stable")], B["gain"], -B["cost"])) / 1e6
            fig.add_scatter(x=np.arange(1, 20001), y=cv[:20000], name=NOMBRES.get(name, name), mode="lines")
        fig.update_layout(title=f"Curva de ganancia en {m_last} (último mes con resultado)", xaxis_title="K (envíos)",
                          yaxis_title="M")
        st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------------------- 3. puntajes y K
with t3:
    a, b = st.columns(2)
    a.plotly_chart(px.line(H, x="mes", y=["K0", "K"], markers=True, title="K0 y K elegidos por mes"), width="stretch")
    if "psi_puntaje" in H:
        b.plotly_chart(px.bar(H, x="mes", y="psi_puntaje", title="Cambio en la distribución de probabilidades (PSI vs mes anterior)"),
                       width="stretch")
    ms = sorted(int(p.stem.split("_")[1]) for p in (S / "scores" / CHAMP).glob("fold_*.parquet"))
    if ms:
        sel = st.multiselect("Distribución de probabilidades del campeón", ms, ms[-3:])
        beta = cfg["train"]["undersample"]
        rows = []
        for m in sel:
            p = pd.read_parquet(S / "scores" / CHAMP / f"fold_{m}.parquet", columns=["p_base"])["p_base"].to_numpy()
            pc = p / (p + (1 - p) / beta)
            rows.append(pd.DataFrame({"mes": str(m), "probabilidad": pc}))
        if rows:
            d = pd.concat(rows)
            fig = px.histogram(d[d["probabilidad"] > 0.005], x="probabilidad", color="mes", nbins=80, barmode="overlay",
                               log_y=True, title="Probabilidad calibrada (> 0,5 %)")
            fig.add_vline(x=B["prob_threshold"], line_dash="dot", annotation_text="equilibrio")
            st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------------------- 4. datos
with t4:
    a, b = st.columns(2)
    a.plotly_chart(px.bar(H, x="mes", y="filas", title="Clientes por mes"), width="stretch")
    if "rotas" in H:
        b.plotly_chart(px.bar(H, x="mes", y=["rotas", "vars_drift"], barmode="group",
                              title="Variables rotas/apagadas (se anulan) y con drift (PSI > umbral)"), width="stretch")
    br = json.loads((S / "broken.json").read_text()) if (S / "broken.json").exists() else {}
    if br:
        with st.expander("Variables rotas o apagadas por mes"):
            st.dataframe(pd.DataFrame([(k, len(v), ", ".join(v)) for k, v in br.items()], columns=["mes", "cantidad", "variables"]),
                         width="stretch", hide_index=True)
    if not D.empty:
        m_sel = st.selectbox("Drift del mes (PSI contra los 3 meses de entrenamiento)", sorted(D["foto_mes"].unique())[::-1])
        d = D[D["foto_mes"] == m_sel].sort_values("psi", ascending=False).head(25)
        fig = px.bar(d, x="psi", y="var", orientation="h", title=f"Variables con más drift en {m_sel}")
        fig.add_vline(x=cfg["quality"]["psi_alert"], line_dash="dot")
        st.plotly_chart(fig.update_yaxes(autorange="reversed"), width="stretch")
    if not Q.empty:
        var = st.selectbox("Evolución de una variable", sorted(Q["var"].unique()))
        q = Q[Q["var"] == var].copy()
        q["mes"] = mes(q["foto_mes"])
        st.plotly_chart(px.line(q.melt("mes", ["mean", "median", "zero_pct", "null_pct"]), x="mes", y="value",
                                facet_row="variable", height=550).update_yaxes(matches=None), width="stretch")

# --------------------------------------------------------------------- 5. operación
with t5:
    tcols = [c for c in H.columns if c.startswith("t_") and not c.startswith("t_modelo_")]
    mcols = [c for c in H.columns if c.startswith("t_modelo_")]
    a, b = st.columns(2)
    fig = px.bar(H.melt("mes", tcols), x="mes", y="value", color="variable", title="Tiempo por etapa (s)")
    fig.add_hline(y=900, line_dash="dot", annotation_text="límite 15 min")
    a.plotly_chart(fig, width="stretch")
    if mcols:
        b.plotly_chart(px.bar(H.melt("mes", mcols), x="mes", y="value", color="variable", barmode="group",
                              title="Tiempo de entrenamiento por modelo (s)"), width="stretch")
    st.markdown("**Bitácora de meses procesados**")
    st.dataframe(H[["foto_mes", "fase", "procesado", "segundos_total", "filas", "K", "evaluado", "alertas"]],
                 width="stretch", hide_index=True)

# --------------------------------------------------------------------- 6. salida
with t6:
    outs = sorted((root / "output").glob("churn_*.csv"))
    if not outs:
        st.info("Todavía no hay archivos en output/.")
    else:
        f = st.selectbox("Archivo", [o.name for o in outs][::-1])
        o = pd.read_csv(root / "output" / f)
        c = st.columns(4)
        c[0].metric("Clientes", f"{len(o):,}")
        c[1].metric("A contactar", f"{int(o['enviar'].sum()):,}")
        c[2].metric("Ganancia esperada", f"{o.loc[o['enviar'] == 1, 'ganancia_esperada'].sum() / 1e6:.0f} M",
                    help="suma de p·ganancia − (1−p)·costo de los contactados, con la probabilidad calibrada")
        if "urgencia" in o:
            c[3].metric("Urgencia inminente", f"{(o['urgencia'] == 'inminente').sum():,}",
                        help="contactados con riesgo alto de irse el mes que viene (el estímulo puede llegar tarde)")
        if "perfil" in o:
            pp = o.groupby(["perfil", "perfil_desc"]).agg(clientes=("enviar", "size"), enviados=("enviar", "sum"),
                                                          tasa_b2_hist=("perfil_tasa_b2", "first")).reset_index()
            st.markdown("**Perfiles del mes** (k-means sobre 7 dimensiones, ajustado en M-4..M-2)")
            st.dataframe(pp.sort_values("tasa_b2_hist", ascending=False), width="stretch", hide_index=True)
        st.dataframe(o.head(500), width="stretch", hide_index=True)
    with st.expander("Cómo leerlo"):
        st.markdown("""
- El archivo está ordenado por **posición** (riesgo). `enviar = 1` son los K primeros.
- `probabilidad` es la chance estimada de BAJA+2; `ganancia_esperada` = probabilidad × ganancia − (1 − probabilidad) × costo.
- `segmento`: *enviar* (top K), *vigilar* (K a 2K: candidatos si hay presupuesto) y *resto*.
- `urgencia = inminente`: alto riesgo de irse el mes que viene; usar el canal más rápido.
- Las columnas de historia (`meses_en_top_6m`, `cambio_riesgo_pct`) muestran si el riesgo es persistente o nuevo, y las de
  perfil orientan la acción comercial (qué le falta a ese cliente).
""")
        st.download_button("Descargar CSV", (root / "output" / f).read_bytes(), file_name=f)

# ===================================================================== vistas nuevas (tablas de state/panel/)
P = {p.stem: pd.read_parquet(p) for p in (S / "panel").glob("*.parquet")} if (S / "panel").exists() else {}


def tabla(name):
    d = P.get(name, pd.DataFrame())
    if not d.empty and "foto_mes" in d:
        d = d.copy()
        d["mes"] = mes(d["foto_mes"])
    return d


def guia(texto):
    with st.expander("Cómo leerlo"):
        st.markdown(texto)


# --------------------------------------------------------------------- resumen y decisiones
with t0:
    E = tabla("entregas")
    st.markdown("**Bitácora de decisiones**: qué se entregó cada mes, con qué regla de K y si hubo contingencia.")
    if E.empty:
        st.info("Correr `python -m churn.prod panel <config>` para generar las tablas del panel.")
    else:
        st.dataframe(E.drop(columns="mes"), width="stretch", hide_index=True)
        dist = E[E["entregado"] != CHAMP]
        if len(dist):
            st.warning(f"En {len(dist)} mes(es) se entregó un modelo distinto del campeón: "
                       + ", ".join(f"{int(r.foto_mes)} → {r.entregado}" for r in dist.itertuples()))
    reps = sorted((S / "reportes").glob("reporte_*.md")) if (S / "reportes").exists() else []
    if reps:
        r = st.selectbox("Reporte del mes", [x.name for x in reps][::-1])
        txt = (S / "reportes" / r).read_text(encoding="utf-8")
        st.download_button("Descargar reporte (.md)", txt, file_name=r)
        with st.expander("Ver reporte", expanded=True):
            st.markdown(txt)
    guia("""
- **Entregado** debería ser siempre el campeón. Si aparece otro modelo, actuó una regla de contingencia
  (por ejemplo, muchas variables rotas) y conviene revisar la columna *contingencia*.
- El **reporte** resume el mes para el registro: decisión, alertas, último resultado real y señales tempranas.
""")

# --------------------------------------------------------------------- degradación
with t_deg:
    G_ = tabla("degradacion")
    if G_.empty:
        st.info("Hace falta un retador que reentrene (`reentrena: true`) y meses evaluados.")
    else:
        mods = sorted(G_["modelo"].unique())
        sel = st.multiselect("Modelos", mods, [m for m in mods if m in (CHAMP, "campeon", "base_simple")] or mods[:2])
        g = G_[G_["modelo"].isin(sel)]
        a, b = st.columns(2)
        fig = px.line(g, x="meses_desde_entrenamiento", y="d_meseta", color="modelo", markers=True,
                      title="Ganancia (meseta) contra el modelo que reentrena cada mes (M)")
        fig.add_hline(y=0, line_dash="dot")
        fig.add_hline(y=-5, line_dash="dash", line_color="red", annotation_text="umbral de reentrenamiento")
        a.plotly_chart(fig, width="stretch")
        b.plotly_chart(px.line(g, x="meses_desde_entrenamiento", y="d_auc", color="modelo", markers=True,
                               title="AUC contra el modelo que reentrena"), width="stretch")
        a, b = st.columns(2)
        a.plotly_chart(px.line(g, x="mes", y="auc", color="modelo", markers=True, title="AUC por mes"), width="stretch")
        b.plotly_chart(px.line(g, x="mes", y="cobertura", color="modelo", markers=True, title="Cobertura de BAJA+2 con el K usado"),
                       width="stretch")
        ch = G_[G_["modelo"] == CHAMP].sort_values("foto_mes")
        if len(ch) >= 2 and (ch["d_meseta"].tail(2) < -5).all():
            st.error("El modelo entregado perdió más de 5 M contra el que reentrena dos meses seguidos: evaluar reentrenar el catálogo.")
    guia("""
- Cada mes es más fácil o más difícil (por ejemplo, con menos bajas), así que la ganancia sola no muestra si el modelo
  envejece. La referencia justa es el **retador que reentrena cada mes**: tiene datos frescos y enfrenta el mismo mes.
- **Por encima de 0**, el modelo congelado sigue siendo mejor que reentrenar. **Si cae** mes a mes, está envejeciendo.
- **Implicancia:** si el entregado queda por debajo del umbral (−5 M) **dos meses seguidos**, conviene volver al pipeline de
  entrenamiento. Un solo mes malo suele ser ruido (cada BAJA+2 vale 1,07 M).
- El AUC mide si el **orden** se degrada aunque cambie la cantidad de bajas.
""")

# --------------------------------------------------------------------- variables
with t_var:
    I = tabla("importancia")
    if I.empty:
        st.info("Sin importancias (falta state/modelos/<modelo>/variables.json: correr `panel`).")
    else:
        mo = st.selectbox("Modelo", sorted(I["modelo"].unique()), index=sorted(I["modelo"].unique()).index("campeon")
                          if "campeon" in I["modelo"].unique() else 0)
        d = I[I["modelo"] == mo].head(25).copy()
        d["estado"] = np.where(d["rota_ultimo_mes"], "rota en el último mes",
                               np.where(d["psi_ultimo_mes"].fillna(0) > cfg["quality"]["psi_alert"], "con drift", "estable"))
        fig = px.bar(d, x="importancia", y="variable", color="estado", orientation="h",
                     color_discrete_map={"estable": "#4c78a8", "con drift": "#f58518", "rota en el último mes": "#e45756"},
                     category_orders={"variable": list(d["variable"])},
                     title=f"Variables más importantes de '{mo}' (gain, suma de miembros y semillas)")
        fig.update_layout(height=720)
        st.plotly_chart(fig.update_yaxes(dtick=1, type="category"), width="stretch")
        riesgo = d[d["estado"] != "estable"]["importancia"].sum()
        st.metric("Importancia en variables rotas o con drift (top 25)", f"{riesgo:.0%}")
    guia("""
- Muestra **de qué depende** cada modelo y si esas variables están sanas en el último mes.
- **Implicancia:** una alerta de drift sobre una variable importante (barra naranja o roja arriba) pesa mucho más que sobre una
  variable marginal. Si la importancia en variables rotas o con drift supera ~20 %, el ranking del mes es menos confiable:
  mirar la estabilidad y, si hay muchas rotas, actúa la contingencia.
""")

# --------------------------------------------------------------------- ensamble
with t_ens:
    En = tabla("ensamble")
    if En.empty:
        st.info("Sin ensamble configurado o sin meses evaluados.")
    else:
        a, b = st.columns(2)
        a.plotly_chart(px.bar(En, x="mes", y="aporte", color="modelo", barmode="group",
                              title="Aporte al ensamble: meseta con el modelo − meseta sin él (M)"), width="stretch")
        b.plotly_chart(px.line(En, x="mes", y="meseta_solo", color="modelo", markers=True,
                               title="Meseta de cada modelo solo vs ensamble").add_scatter(
            x=En.groupby("mes")["meseta_ensamble"].first().index, y=En.groupby("mes")["meseta_ensamble"].first().values,
            name="ensamble", mode="lines+markers", line=dict(width=4, color="black")), width="stretch")
        st.dataframe(En.groupby("modelo")[["meseta_solo", "aporte", "corr_media"]].mean().round(3), width="stretch")
    guia("""
- **Aporte** = cuánto pierde el ensamble si se saca ese modelo. Positivo: suma; negativo: resta.
- **Correlación** entre rankings: cerca de 1, los modelos ordenan casi igual y combinarlos aporta poco; más baja, más
  diversidad.
- **Implicancia:** un modelo con aporte negativo de forma sostenida (no un mes) es candidato a salir del ensamble en el
  próximo entrenamiento. Con aportes de ±1 M por mes, la decisión necesita varios meses.
""")

# --------------------------------------------------------------------- calibración
with t_cal:
    Ca = tabla("calibracion")
    if Ca.empty:
        st.info("Sin meses evaluados.")
    else:
        ms_ = sorted(Ca["foto_mes"].unique())
        m_ = st.selectbox("Mes evaluado", ms_[::-1], key="cal_mes")
        c = Ca[(Ca["foto_mes"] == m_) & (Ca["tramo"] > 0)]
        fig = go.Figure()
        fig.add_scatter(x=c["p_prometida"], y=c["tasa_real"], mode="markers+lines", name="real")
        mx = float(max(c["p_prometida"].max(), c["tasa_real"].max()))
        fig.add_scatter(x=[0, mx], y=[0, mx], mode="lines", name="calibración perfecta", line=dict(dash="dot"))
        fig.update_layout(title=f"Probabilidad prometida vs tasa real de BAJA+2 ({m_}, 20 % de mayor riesgo en 10 tramos)",
                          xaxis_title="probabilidad prometida", yaxis_title="tasa real")
        st.plotly_chart(fig, width="stretch")
        t0_ = Ca[Ca["tramo"] == 0]
        a, b = st.columns(2)
        a.plotly_chart(px.bar(t0_.melt("mes", ["ganancia_esperada", "ganancia_real"]), x="mes", y="value", color="variable",
                              barmode="group", title="Ganancia esperada al enviar vs real (M)"), width="stretch")
        b.plotly_chart(px.bar(t0_.melt("mes", ["bajas2_esperadas", "bajas2_reales"]), x="mes", y="value", color="variable",
                              barmode="group", title="BAJA+2 esperadas vs reales entre los enviados"), width="stretch")
    guia("""
- Si los puntos caen **sobre la diagonal**, la probabilidad que informa el archivo de salida es creíble: de cada 100 clientes
  con probabilidad 7 %, se van unos 7.
- **Por debajo** de la diagonal el modelo **promete de más** (en la cuarentena se fueron menos de los esperados).
- **Implicancia:** la ganancia esperada que ve el área comercial al enviar sólo es confiable si la calibración se sostiene.
  El orden (a quién contactar) puede seguir siendo bueno aunque la escala se corra; por eso K se decide como % de la cartera.
""")

# --------------------------------------------------------------------- simulador de K
with t_sim:
    Cu = tabla("curvas")
    if Cu.empty:
        st.info("Sin meses evaluados.")
    else:
        m_ = st.selectbox("Mes evaluado", sorted(Cu["foto_mes"].unique())[::-1], key="sim_mes")
        c = Cu[Cu["foto_mes"] == m_].sort_values("K")
        k_used = int(c.loc[c["K_usado"] == 1, "K"].iloc[0]) if (c["K_usado"] == 1).any() else int(c["K"].iloc[0])
        k_sel = st.slider("Clientes a contactar (K)", int(c["K"].min()), int(c["K"].max()), k_used, step=250)
        r = c.iloc[(c["K"] - k_sel).abs().argmin()]
        best = c.loc[c["ganancia"].idxmax()]
        x = st.columns(5)
        x[0].metric("Ganancia", f"{r['ganancia']:.0f} M", f"{r['ganancia'] - c.loc[c['K_usado'] == 1, 'ganancia'].iloc[0]:+.0f} vs K usado"
                    if (c["K_usado"] == 1).any() else None)
        x[1].metric("Cobertura de BAJA+2", f"{r['cobertura']:.0%}")
        x[2].metric("Precisión", f"{r['precision']:.1%}")
        x[3].metric("% de la cartera", f"{r['pct_cartera']:.1%}")
        x[4].metric("K óptimo del mes", f"{int(best['K']):,}", f"{best['ganancia']:.0f} M")
        fig = go.Figure()
        fig.add_scatter(x=c["K"], y=c["ganancia"], name="ganancia (M)")
        fig.add_vline(x=k_used, line_dash="dot", annotation_text="K usado")
        fig.add_vline(x=k_sel, line_color="red", annotation_text="K elegido")
        fig.update_layout(title=f"Ganancia según K en {m_}", xaxis_title="K", yaxis_title="M")
        st.plotly_chart(fig, width="stretch")
        st.plotly_chart(px.line(c, x="K", y=["cobertura", "precision"], title="Cobertura y precisión según K"), width="stretch")
    guia("""
- Recalcula, con el resultado real de un mes ya evaluado, qué habría pasado contactando a más o menos clientes.
- **Implicancia:** sirve para conversar con el área comercial: si el costo del contacto baja o hay presupuesto para más
  envíos, se ve cuánta cobertura se gana y a qué costo. Más allá del K óptimo, cada contacto extra cuesta más de lo que recupera.
- El K óptimo de un mes pasado no se conoce al decidir; para cambiar la regla, mirar la pestaña *Políticas en sombra*.
""")

# --------------------------------------------------------------------- segmentos y perfiles
with t_seg:
    Sg = tabla("segmentos")
    if Sg.empty:
        st.info("Sin meses evaluados.")
    else:
        tipo = st.radio("Agrupar por", sorted(Sg["tipo"].unique())[::-1], horizontal=True)
        m_ = st.selectbox("Mes evaluado", ["todos"] + [str(x) for x in sorted(Sg["foto_mes"].unique())[::-1]], key="seg_mes")
        d = Sg[Sg["tipo"] == tipo]
        if m_ != "todos":
            d = d[d["foto_mes"] == int(m_)]
        g = d.groupby("grupo")[["clientes", "bajas2", "enviados", "bajas2_enviadas", "ganancia"]].sum()
        g["cobertura"] = g["bajas2_enviadas"] / g["bajas2"].where(g["bajas2"] > 0)
        g["precision"] = g["bajas2_enviadas"] / g["enviados"].where(g["enviados"] > 0)
        g["% de las bajas"] = g["bajas2"] / g["bajas2"].sum()
        a, b = st.columns(2)
        a.plotly_chart(px.bar(g.reset_index(), x="grupo", y="cobertura", title="Cobertura de BAJA+2 por grupo"), width="stretch")
        b.plotly_chart(px.bar(g.reset_index(), x="grupo", y="ganancia", title="Ganancia por grupo (M)"), width="stretch")
        st.dataframe(g.round(3), width="stretch")
    guia("""
- Dónde acierta y dónde falla el modelo. La **cobertura** por grupo dice qué parte de las bajas de ese grupo se alcanzó.
- **Implicancia:** un grupo con muchas bajas y **baja cobertura** (por ejemplo, clientes con sueldo o muy activos) es un punto
  ciego: candidato a un modelo o una acción específica. Un grupo con **ganancia negativa** recibe envíos que no pagan.
- Los perfiles salen de k-means sobre 7 dimensiones del cliente; su descripción dice en qué son más bajos.
""")

# --------------------------------------------------------------------- seguimiento de clientes
with t_seg2:
    Tr = tabla("trayectoria")
    if Tr.empty:
        st.info("Sin historial de puntajes suficiente.")
    else:
        med = st.radio("Medida", sorted(Tr["medida"].unique()), horizontal=True)
        d = Tr[Tr["medida"] == med]
        g = d.groupby("valor").apply(lambda x: pd.Series({"enviados": x["enviados"].sum(),
                                                          "tasa_b2": np.average(x["tasa_b2"], weights=x["enviados"])}))
        g.index = [f"{i}{'+' if i == 4 else ''}" for i in g.index]
        fig = px.bar(g.reset_index(names="meses"), x="meses", y="tasa_b2", text="enviados",
                     title=f"Tasa real de BAJA+2 entre los enviados según {med}")
        fig.add_hline(y=B["prob_threshold"], line_dash="dot", annotation_text="equilibrio")
        st.plotly_chart(fig.update_xaxes(type="category", title="meses en los 6 meses previos"), width="stretch")
    guia("""
- Entre los clientes contactados, **cuántos meses venían en el top** (o siendo contactados) y cuántos se fueron de verdad.
- **Implicancia:** si los persistentes se van más que los nuevos, priorizarlos en el canal más caro o efectivo. Si los
  contactados muchos meses seguidos **no** se van más, el estímulo repetido podría estar reteniendo (o sobrando): es la base
  para medir el efecto del estímulo con un grupo de control.
- Por debajo de la línea de equilibrio (2,5 %), contactar a ese grupo pierde plata.
""")

# --------------------------------------------------------------------- señales tempranas
with t_tem:
    Te, Es = tabla("temprana"), tabla("estabilidad")
    a, b = st.columns(2)
    if not Te.empty:
        a.plotly_chart(px.line(Te, x="mes", y="cobertura_b1", markers=True,
                               title="Evaluación temprana: BAJA+1 entre los enviados (se conoce 1 mes después)"), width="stretch")
    if not Es.empty:
        b.plotly_chart(px.line(Es, x="mes", y=["pct_repetidos", "corr_riesgo"], markers=True,
                               title="Estabilidad: enviados repetidos y correlación del riesgo con el mes anterior"), width="stretch")
    if not Te.empty:
        st.dataframe(Te.drop(columns="mes").round(3), width="stretch", hide_index=True)
    guia("""
- La BAJA+2 de un mes recién se conoce dos meses después. La **BAJA+1** (se fue al mes siguiente) se conoce uno después y se
  mueve parecido: si el modelo deja de capturarla, probablemente también falle con la BAJA+2. Ganás un mes de aviso.
- **Estabilidad:** normalmente ~70 % de los enviados se repite y el riesgo correlaciona ~0,9 con el mes anterior. Una caída
  brusca **sin** cambio real en la cartera indica que el modelo está viendo datos distintos (variables rotas, cambio de
  definición).
- **Implicancia:** una caída de la cobertura de BAJA+1 o de la estabilidad, junto con alertas de drift, es motivo para revisar
  los datos del mes antes de confiar en la salida.
""")

# --------------------------------------------------------------------- errores
with t_err:
    Er = tabla("errores")
    if Er.empty:
        st.info("Sin meses evaluados.")
    else:
        m_ = st.selectbox("Mes evaluado", sorted(Er["foto_mes"].unique())[::-1], key="err_mes")
        d = Er[Er["foto_mes"] == m_]
        st.plotly_chart(px.bar(d, x="clientes", y="categoria", orientation="h", text="clientes",
                               title=f"Dónde están los aciertos y los errores en {m_} (K = {int(d['K'].iloc[0]):,})")
                        .update_yaxes(autorange="reversed"), width="stretch")
    guia("""
- **Falsa alarma BAJA+1:** se fue antes de que llegue el estímulo; el modelo acertó el riesgo pero tarde. Si son muchas, priorizar
  la urgencia (columna `urgencia` del archivo de salida).
- **Falsa alarma que se fue después:** el modelo detectó el riesgo antes de tiempo; no es un error de negocio grave. Esta
  categoría se completa con el tiempo: para el último mes evaluado todavía no hay meses posteriores para verlo.
- **BAJA+2 justo debajo del corte:** con un K un poco mayor se habrían alcanzado (ver simulador).
- **Silenciosas:** se fueron sin señales; ningún K razonable las alcanza. Su cantidad fija el techo de la cobertura.
""")

# --------------------------------------------------------------------- referencia simple
with t2b:
    if not R.empty and "base_simple" in set(R["modelo"]):
        d = R.pivot_table(index="foto_mes", columns="modelo", values="ganancia_meseta")
        if CHAMP in d:
            v = (d[CHAMP] - d["base_simple"]).rename("valor agregado (M)")
            st.plotly_chart(px.bar(v.reset_index(), x="foto_mes", y="valor agregado (M)",
                                   title="Cuánto le gana lo entregado a un LightGBM sólo con las variables del mes (meseta)"),
                            width="stretch")
            st.metric("Promedio por mes", f"{v.mean():+.1f} M")
    else:
        st.info("Agregar el modelo `base_simple` al catálogo para tener la referencia.")
    guia("""
- **Valor agregado** de todo lo construido (historia, lags, ensamble) sobre un modelo simple.
- **Implicancia:** si se achica hasta cero, las variables de historia dejaron de servir (o se rompieron) y conviene revisar el
  feature engineering en el pipeline de entrenamiento.
""")
