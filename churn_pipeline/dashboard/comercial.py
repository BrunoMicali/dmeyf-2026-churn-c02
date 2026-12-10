"""Tablero COMERCIAL: a quién contactar este mes, cómo nos fue y dónde rinde la campaña.

    streamlit run dashboard/comercial.py -- --config config/prod.yaml
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from _comun import B, CHAMP, OUT, cargar, entregado, nombre_mes  # noqa: E402

st.set_page_config(page_title="Retención · tablero comercial", layout="wide")
H, R, P = cargar()
RE = entregado(R, P)
outs = sorted(OUT.glob("churn_*.csv"))
if not outs:
    st.warning("Todavía no hay meses procesados.")
    st.stop()

st.title("Campaña de retención")
meses_out = [int(f.stem.split("_")[1]) for f in outs]
m = st.selectbox("Mes de la campaña", meses_out[::-1], format_func=nombre_mes)


@st.cache_data
def lista(m: int) -> pd.DataFrame:
    return pd.read_csv(OUT / f"churn_{m}.csv")


o = lista(m)
env = o[o["enviar"] == 1]

# ------------------------------------------------------------------ avisos en lenguaje simple
E = P.get("entregas", pd.DataFrame())
row = H[H["foto_mes"] == m]
al = str(row["alertas"].iloc[0]) if len(row) and row["alertas"].iloc[0] else ""
if len(E) and len(E[(E["foto_mes"] == m) & (E["contingencia"].fillna("") != "")]):
    st.warning("Este mes los datos del banco llegaron con problemas y se usó el modelo de respaldo. La lista es válida, "
               "pero conviene tomar los resultados esperados con cautela.")
if "salidas de clientes cayeron" in al:
    st.warning("Las bajas de clientes cayeron mucho el último mes (algo externo las está frenando). "
               "Los resultados de los próximos meses pueden verse peores sin que la campaña haya fallado.")

# ------------------------------------------------------------------ 1. este mes
st.header(f"1. A quién contactar en {nombre_mes(m)}")
Ca = P.get("calibracion", pd.DataFrame())
t0 = Ca[Ca["tramo"] == 0].sort_values("foto_mes").tail(3) if len(Ca) else pd.DataFrame()
realiza = float(t0["ganancia_real"].sum() / t0["ganancia_esperada"].sum()) if len(t0) and t0["ganancia_esperada"].sum() else None
esperada = env["ganancia_esperada"].sum() / 1e6
urg = int((env.get("urgencia", pd.Series(dtype=str)) == "inminente").sum())
pers = int((env.get("meses_en_top_6m", pd.Series(0, index=env.index)).fillna(0) >= 3).sum())
c = st.columns(4)
c[0].metric("Clientes a contactar", f"{len(env):,}".replace(",", "."), help=f"{len(env) / len(o):.1%} de la cartera")
c[1].metric("Urgentes", f"{urg:,}".replace(",", "."), help="Alto riesgo de irse el mes que viene: usar el canal más rápido")
c[2].metric("En riesgo hace 3+ meses", f"{pers:,}".replace(",", "."),
            help="Venían en la lista en al menos 3 de los últimos 6 meses: son los que más se van")
if realiza is not None:
    c[3].metric("Resultado estimado", f"{esperada * realiza:,.0f} M",
                help=f"Lo que el modelo espera ganar ({esperada:,.0f} M) ajustado por lo que realmente se concretó en los "
                     f"últimos meses ({realiza:.0%})")
else:
    c[3].metric("Resultado estimado", f"{esperada:,.0f} M", help="Lo que el modelo espera ganar con esta lista")

a, b = st.columns([3, 2])
if "perfil_desc" in env:
    g = env.groupby("perfil_desc").agg(clientes=("enviar", "size"), riesgo=("probabilidad", "mean")).reset_index()
    g["perfil"] = g["perfil_desc"].str.replace("bajo en ", "poco ", regex=False)
    fig = px.bar(g.sort_values("clientes"), x="clientes", y="perfil", orientation="h", text="clientes",
                 title="Quiénes son: perfil de los clientes a contactar")
    fig.update_layout(yaxis_title="", xaxis_title="clientes", height=380)
    a.plotly_chart(fig, width="stretch")
u_ = (env["urgencia"] == "inminente") if "urgencia" in env else pd.Series(False, index=env.index)
p_ = (env["meses_en_top_6m"].fillna(0) >= 3) if "meses_en_top_6m" in env else pd.Series(False, index=env.index)
prior = pd.DataFrame({"prioridad": ["1. Urgentes", "2. En riesgo hace 3+ meses", "3. Resto de la lista"],
                      "clientes": [int(u_.sum()), int((p_ & ~u_).sum()), int((~u_ & ~p_).sum())]})
prior["lista"] = f"Lista de {nombre_mes(m)}"
fig = px.bar(prior, x="lista", y="clientes", color="prioridad", text="clientes", title="Cómo priorizar la lista",
             color_discrete_sequence=["#c0392b", "#e67e22", "#95a5a6"],
             category_orders={"prioridad": prior["prioridad"].tolist()})
fig.update_traces(texttemplate="%{y:,}", textposition="inside")
fig.update_layout(barmode="stack", xaxis_title="", yaxis_title="clientes", legend_title="", height=380,
                  legend=dict(orientation="h", y=-0.15), separators=",.")
b.plotly_chart(fig, width="stretch")
cols = [x for x in ["numero_de_cliente", "posicion", "probabilidad", "urgencia", "meses_en_top_6m", "perfil_desc",
                    "cliente_antiguedad", "cliente_edad"] if x in env]
st.download_button(f"Descargar la lista de {nombre_mes(m)} ({len(env):,}".replace(",", ".") + " clientes, ordenada por riesgo)",
                   env[cols].to_csv(index=False).encode(), file_name=f"contactar_{m}.csv", type="primary")

# ------------------------------------------------------------------ 2. cómo nos fue
st.header("2. Cómo nos fue")
st.caption("El resultado de una campaña se conoce dos meses después, cuando se sabe quién se fue.")
if RE.empty:
    st.info("Todavía no hay campañas con resultado.")
else:
    u = RE.iloc[-1]
    n_por = u["K"] / max(u["bajas2_enviadas"], 1)
    c = st.columns(4)
    c[0].metric(f"Ganancia de {nombre_mes(u['foto_mes'])}", f"{u['ganancia']:,.0f} M")
    c[1].metric("Clientes que se iban y contactamos", f"{int(u['bajas2_enviadas'])} de {int(u['bajas2'])}",
                help="De todos los que se fueron ese mes, cuántos estaban en la lista")
    c[2].metric("Acierto de la lista", f"1 de cada {n_por:.0f}", help="De cada tantos contactados, uno se iba")
    c[3].metric("Ganancia acumulada", f"{RE['ganancia'].sum():,.0f} M", help=f"{len(RE)} campañas con resultado")
    d = RE.copy()
    d["Mes"] = d["foto_mes"].map(nombre_mes)
    d["% de las bajas alcanzado"] = d["recall"]
    a, b = st.columns(2)
    a.plotly_chart(px.bar(d, x="Mes", y="ganancia", text_auto=".0f", title="Ganancia por campaña (millones)")
                   .update_layout(yaxis_title="M", xaxis_title=""), width="stretch")
    b.plotly_chart(px.line(d, x="Mes", y="% de las bajas alcanzado", markers=True,
                           title="Qué parte de los clientes que se fueron estaba en la lista")
                   .update_layout(yaxis_tickformat=".0%", yaxis_range=[0, 1], xaxis_title=""), width="stretch")
    if (d["ganancia"] < 0.3 * d["ganancia"].median()).any():
        bad = d[d["ganancia"] < 0.3 * d["ganancia"].median()]["Mes"].tolist()
        st.caption(f"Meses atípicos: {', '.join(bad)} (se fueron muchos menos clientes de lo normal; ninguna lista "
                   "podía rendir ese mes).")

# ------------------------------------------------------------------ 3. dónde rinde
st.header("3. Dónde rinde la campaña y dónde no")
Sg = P.get("segmentos", pd.DataFrame())
if Sg.empty:
    st.info("Todavía no hay campañas con resultado.")
else:
    s = Sg[Sg["tipo"] == "segmento"].groupby("grupo")[["bajas2", "bajas2_enviadas", "ganancia"]].sum()
    s["De las bajas, en este grupo"] = s["bajas2"] / s["bajas2"].sum()
    s["Alcanzamos"] = s["bajas2_enviadas"] / s["bajas2"].where(s["bajas2"] > 0)
    s = s.sort_values("bajas2", ascending=False).reset_index().rename(columns={"grupo": "Grupo de clientes",
                                                                                "ganancia": "Ganancia (M)"})
    a, b = st.columns([3, 2])
    a.dataframe(s[["Grupo de clientes", "De las bajas, en este grupo", "Alcanzamos", "Ganancia (M)"]].style.format(
        {"De las bajas, en este grupo": "{:.0%}", "Alcanzamos": "{:.0%}", "Ganancia (M)": "{:,.0f}"}),
        hide_index=True, width="stretch")
    ciego = s[(s["Alcanzamos"] < 0.35) & (s["De las bajas, en este grupo"] >= 0.03)]
    with b:
        st.markdown("**Para tener en cuenta**")
        top = s.iloc[0]
        st.markdown(f"- La mayoría de las bajas está en **{top['Grupo de clientes']}**; ahí la lista alcanza al "
                    f"{top['Alcanzamos']:.0%}.")
        for r in ciego.itertuples():
            st.markdown(f"- **{r[1]}**: alcanzamos sólo al {r.Alcanzamos:.0%} de los que se van. Es un punto ciego: "
                        "conviene una acción específica para este grupo.")
    Tr = P.get("trayectoria", pd.DataFrame())
    if len(Tr):
        t = Tr[Tr["medida"].str.startswith("meses en el top")].copy()
        t["grupo"] = np.where(t["valor"] >= 3, "En riesgo hace 3+ meses", np.where(t["valor"] == 0, "Nuevos en la lista",
                                                                                  "1 o 2 meses"))
        g = t.groupby("grupo").apply(lambda x: np.average(x["tasa_b2"], weights=x["enviados"])).rename("se fueron")
        st.markdown("**De los contactados, cuántos se iban según su historia:** " + " · ".join(
            f"{k}: **{v:.1%}**" for k, v in g.sort_values().items()) + f" (con más de {B['prob_threshold']:.1%} la "
            "llamada ya paga).")

# ------------------------------------------------------------------ 4. salud del modelo
st.header("4. Salud del modelo: AUC y deterioro")
st.caption("El modelo se entrenó una sola vez con 2019. Acá se mira si con el paso de los meses pierde capacidad de "
           "ordenar a los clientes (AUC) o queda atrás de un modelo que se reentrena todos los meses con datos nuevos.")
Dg = P.get("degradacion", pd.DataFrame())
if R.empty:
    st.info("Todavía no hay campañas con resultado.")
else:
    Ra = R[~R["modelo"].str.startswith("respaldo")].sort_values("foto_mes").copy()
    Ra["Mes"] = Ra["foto_mes"].map(nombre_mes)
    ch = Ra[Ra["modelo"] == CHAMP].reset_index(drop=True)
    dg = Dg[Dg["modelo"] == CHAMP].sort_values("foto_mes").reset_index(drop=True) if len(Dg) else pd.DataFrame()
    auc_u = float(ch["auc"].iloc[-1]) if len(ch) else None
    auc_ini = float(ch["auc"].head(3).mean()) if len(ch) else None
    c = st.columns(4)
    if auc_u is not None:
        c[0].metric(f"AUC de {nombre_mes(ch['foto_mes'].iloc[-1])}", f"{auc_u:.3f}",
                    delta=f"{auc_u - auc_ini:+.3f} vs primeros meses", delta_color="normal",
                    help="Probabilidad de que un cliente que se fue tenga más riesgo que uno que se quedó (1 = perfecto, "
                         "0,5 = azar)")
    if len(dg):
        u = dg.iloc[-1]
        c[1].metric("Ventaja contra reentrenar", f"{u['d_meseta']:+.1f} M",
                    help="Ganancia del modelo entregado menos la de un modelo que se reentrena cada mes. "
                         "Si se vuelve negativa por debajo de -5 M dos meses seguidos, conviene reentrenar el catálogo")
        c[2].metric("Eficiencia", f"{u['eficiencia']:.0%}",
                    help="Ganancia obtenida sobre la mejor posible con ese mismo ranking")
        c[3].metric("Meses desde el entrenamiento", int(u["meses_desde_entrenamiento"]))
        neg = (dg["d_meseta"] < -5).astype(int)
        dos = bool(len(neg) >= 2 and neg.iloc[-1] and neg.iloc[-2])
        cae_auc = auc_u is not None and auc_u < auc_ini - 0.01
        if dos:
            st.error("Deterioro: el modelo quedó más de 5 M por debajo del reentrenado dos meses seguidos. "
                     "Conviene reentrenar el catálogo.")
        elif cae_auc or neg.iloc[-1]:
            motivo = []
            if cae_auc:
                motivo.append(f"el AUC bajó {auc_ini - auc_u:.3f} contra los primeros meses")
            if neg.iloc[-1]:
                motivo.append("quedó más de 5 M por debajo del reentrenado")
            st.warning(f"Señal de deterioro: {' y '.join(motivo)}. Vigilar el próximo mes; "
                       "se recomienda reentrenar si se repite.")
        else:
            st.success("Sin deterioro: el modelo congelado sigue ordenando igual de bien y le gana al reentrenado.")
    a, b = st.columns(2)
    fig = px.line(Ra, x="Mes", y="auc", color="modelo", markers=True, title="AUC por mes y por modelo",
                  category_orders={"Mes": ch["Mes"].tolist()})
    fig.for_each_trace(lambda t: t.update(line_width=4) if t.name == CHAMP else t.update(line_width=1.5, opacity=0.6))
    fig.update_layout(yaxis_title="AUC", xaxis_title="", yaxis_tickformat=".3f", legend_title="", separators=",.")
    a.plotly_chart(fig, width="stretch")
    if len(dg):
        dg["Meses desde el entrenamiento"] = dg["meses_desde_entrenamiento"].astype(str) + " (" + dg["foto_mes"].map(nombre_mes) + ")"
        dg["color"] = np.where(dg["d_meseta"] >= 0, "le gana", "pierde")
        fig = px.bar(dg, x="Meses desde el entrenamiento", y="d_meseta", color="color", text_auto=".1f",
                     color_discrete_map={"le gana": "#27ae60", "pierde": "#c0392b"},
                     title="Deterioro: ventaja contra un modelo reentrenado cada mes (M)")
        fig.add_hline(y=-5, line_dash="dash", line_color="#c0392b", annotation_text="umbral de reentrenamiento (-5 M)")
        fig.update_layout(yaxis_title="M por mes", xaxis_title="meses desde el entrenamiento", showlegend=False,
                          separators=",.")
        b.plotly_chart(fig, width="stretch")
    st.caption("La campaña de feb 2020 (bajas de abril, cuarentena) gana poco para todos los modelos porque se fueron muchos menos clientes; "
               "por eso el deterioro se mide contra el modelo reentrenado del mismo mes y no contra la ganancia absoluta.")
