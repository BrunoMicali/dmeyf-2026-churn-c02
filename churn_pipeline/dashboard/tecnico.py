"""Tablero TÉCNICO: estado del pipeline, KPIs del modelo, semáforo de alertas y diagnóstico.

    streamlit run dashboard/tecnico.py -- --config config/prod.yaml
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from _comun import B, CHAMP, Q, REF, S, barras_ic, cargar, con_ic, entregado, nm, nombre_mes  # noqa: E402

st.set_page_config(page_title="Churn · tablero técnico", layout="wide")
H, R, P = cargar()
if H.empty:
    st.warning("Sin meses procesados.")
    st.stop()
# ---- mes a ver: por defecto el último; al elegir uno anterior, se muestra lo que se sabía al procesarlo
meses_h = [int(x) for x in H.loc[H["fase"].fillna("") != "historia", "foto_mes"]] if "fase" in H else [int(x) for x in H["foto_mes"]]
meses_h = meses_h or [int(H["foto_mes"].iloc[-1])]
m = st.sidebar.selectbox("Mes", meses_h[::-1], format_func=nombre_mes, key="mes_tablero",
                         help="Muestra el tablero como estaba al procesar ese mes: sólo los resultados ya conocidos entonces")


def _ym(a: int, k: int) -> int:
    y, mm = divmod(a // 100 * 12 + a % 100 - 1 + k, 12)
    return y * 100 + mm + 1


_EVAL = {"degradacion", "ic", "calibracion", "segmentos", "errores", "curvas", "trayectoria", "ensamble"}
H = H[H["foto_mes"] <= m]
R = R[R["foto_mes"] <= _ym(m, -2)] if len(R) else R
P = {k: (v[v["foto_mes"] <= (_ym(m, -2) if k in _EVAL else _ym(m, -1) if k == "temprana" else m)]
         if len(v) and "foto_mes" in v else v) for k, v in P.items()}
RE = con_ic(entregado(R, P), P)
last = H.iloc[-1]
E = P.get("entregas", pd.DataFrame())
G = P.get("degradacion", pd.DataFrame())
Te, Es = P.get("temprana", pd.DataFrame()), P.get("estabilidad", pd.DataFrame())
ent = E[E["foto_mes"] == m]["entregado"].iloc[0] if len(E[E["foto_mes"] == m]) else CHAMP

st.title(f"Pipeline de churn · {nombre_mes(m)}")

# ------------------------------------------------------------------ semáforo
def estado(v, ok, warn, mayor_es_malo=True):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "⚪"
    bad = (v > warn) if mayor_es_malo else (v < warn)
    good = (v <= ok) if mayor_es_malo else (v >= ok)
    return "🟢" if good else ("🔴" if bad else "🟡")


u = RE.iloc[-1] if len(RE) else None
eff = float(u["ganancia"] / u["ganancia_optima"]) if u is not None and u["ganancia_optima"] else None
gch = G[G["modelo"] == CHAMP].sort_values("foto_mes") if len(G) else pd.DataFrame()
d_last = float(gch["d_meseta"].iloc[-1]) if len(gch) else None
d_prev = float(gch["d_meseta"].iloc[-2]) if len(gch) > 1 else None
deg = "🔴" if d_last is not None and d_prev is not None and d_last < -5 and d_prev < -5 else (
    "🟡" if d_last is not None and d_last < -5 else ("🟢" if d_last is not None else "⚪"))
cb1 = Te.sort_values("foto_mes")["cobertura_b1"].tolist() if len(Te) else []
cb1_drop = (np.median(cb1[:-1]) - cb1[-1]) if len(cb1) >= 3 else None
rach = 0
if len(R):
    piv = R.pivot_table(index="foto_mes", columns="modelo", values="ganancia_meseta").sort_index()
    if CHAMP in piv:   # racha más larga (hasta el último mes) de UN MISMO retador ganándole al entregado
        for col in piv.columns.drop(CHAMP):
            n_ = 0
            for v in (piv[col] > piv[CHAMP])[::-1]:
                if not v:
                    break
                n_ += 1
            rach = max(rach, n_)
rows = [
    ("Datos", "Variables rotas en el mes", int(last.get("rotas") or 0), estado(last.get("rotas") or 0, 0, 10),
     "0 · la contingencia depende del peso (≥ 10 % de la importancia)"),
    ("Datos", "Variables con drift (PSI > 0,25)", int(last.get("vars_drift") or 0), estado(last.get("vars_drift") or 0, Q["max_vars_drift"], 40),
     f"≤ {Q['max_vars_drift']}"),
    ("Datos", "Cambio del puntaje vs mes anterior (PSI)", round(float(last.get("psi_puntaje") or 0), 3),
     estado(float(last.get("psi_puntaje") or 0), Q["psi_score_alert"], 0.25), f"≤ {Q['psi_score_alert']}"),
    ("Datos", "Salidas del último mes vs normal", "caída" if "salidas de clientes cayeron" in str(last.get("alertas")) else "normal",
     "🟡" if "salidas de clientes cayeron" in str(last.get("alertas")) else "🟢", "≥ 50 % de la mediana"),
    ("Modelo", "Modelo entregado", nm(ent), "🟢" if ent == CHAMP else "🟡", f"= {nm(CHAMP)}"),
    ("Modelo", "Eficiencia real (último mes evaluado)", f"{eff:.0%}" if eff is not None else "—",
     estado(eff, 0.9, 0.7, mayor_es_malo=False), "≥ 90 %"),
    ("Modelo", "Degradación: meseta vs reentrena (M)", f"{d_last:+.1f}" if d_last is not None else "—", deg,
     "> −5 M; 2 meses seguidos debajo → reentrenar"),
    ("Modelo", "Meses seguidos que un mismo retador gana", rach, "🟢" if rach < 2 else ("🟡" if rach < 3 else "🔴"), "< 3"),
    ("Modelo", "Cobertura de BAJA+1 (temprana) vs mediana", f"{-cb1_drop:+.1%}" if cb1_drop is not None else "—",
     estado(cb1_drop, 0.05, 0.10) if cb1_drop is not None else "⚪", "caída < 5 pp"),
    ("Modelo", "Enviados repetidos vs mes anterior", f"{Es.sort_values('foto_mes')['pct_repetidos'].iloc[-1]:.0%}" if len(Es) else "—",
     estado(Es.sort_values('foto_mes')['pct_repetidos'].iloc[-1], 0.6, 0.4, mayor_es_malo=False) if len(Es) else "⚪", "≥ 60 %"),
    ("Operación", "Tiempo del ciclo (s)", round(float(last["segundos_total"])), estado(float(last["segundos_total"]), Q["max_seconds"], 900),
     f"≤ {Q['max_seconds']} (límite 900)"),
]
sem = pd.DataFrame(rows, columns=["área", "indicador", "valor", "estado", "objetivo"])
sem["valor"] = sem["valor"].astype(str)
n_r, n_y = (sem["estado"] == "🔴").sum(), (sem["estado"] == "🟡").sum()
c = st.columns(6)
c[0].metric("Estado", "🔴 crítico" if n_r else ("🟡 atención" if n_y else "🟢 normal"), f"{n_r} críticos · {n_y} atención",
            delta_color="off")
c[1].metric("Modelo entregado", nm(ent), f"K = {int(last['K']):,}".replace(",", "."), delta_color="off")
c[2].metric("Tiempo del ciclo", f"{last['segundos_total']:.0f} s", "límite 900 s", delta_color="off")
if u is not None:
    c[3].metric(f"Ganancia real {u['foto_mes']}", f"{u['ganancia']:.0f} M", f"óptima {u['ganancia_optima']:.0f} M", delta_color="off")
    c[4].metric("AUC · cobertura", f"{u['auc']:.3f} · {u['recall']:.0%}")
if d_last is not None:
    c[5].metric("vs reentrenar (meseta)", f"{d_last:+.1f} M", f"{int(gch['meses_desde_entrenamiento'].iloc[-1])} meses desde el entrenamiento",
                delta_color="off")
a, b = st.columns([3, 2])
a.dataframe(sem, hide_index=True, width="stretch", height=422)
al = [x for x in str(last.get("alertas") or "").split(" | ") if x]
with b:
    st.markdown(f"**Alertas de {nombre_mes(m)}**")
    for x in al or ["Sin alertas"]:
        (st.error if any(k in x for k in ("contingencia", "rotas", "cayó", "eficiencia")) else st.warning)(x[:300])

t1, t_salud, t2, t3, t4, t5, t_rep, t_flujo, t_glos = st.tabs(
    ["Rendimiento", "Salud del modelo", "Modelos y degradación", "Datos", "K y calibración", "Operación", "Reportes",
     "Flujo de decisión", "Glosario"])

# ------------------------------------------------------------------ rendimiento
with t1:
    if RE.empty:
        st.info("Sin meses evaluados.")
    else:
        a, b = st.columns(2)
        fig = go.Figure()
        e = barras_ic(RE, "ganancia")
        fig.add_bar(x=RE["mes"], y=RE["ganancia"], name="real (K usado)",
                    error_y=dict(type="data", array=e["error_y"], arrayminus=e["error_y_minus"]) if e else None)
        fig.add_scatter(x=RE["mes"], y=RE["ganancia_optima"], name="óptima", mode="lines+markers")
        a.plotly_chart(fig.update_layout(title="Ganancia real (IC 90 %) vs óptima (M) del modelo entregado"), width="stretch")
        fig = px.line(RE, x="mes", y=["auc", "recall", "precision"], markers=True,
                      title="AUC (IC 90 %), cobertura y precisión (K usado)").update_layout(yaxis_title="")
        e = barras_ic(RE, "auc")
        if e:
            fig.update_traces(selector=dict(name="auc"),
                              error_y=dict(type="data", array=e["error_y"], arrayminus=e["error_y_minus"]))
        b.plotly_chart(fig, width="stretch")
        k = RE[["foto_mes", "clientes", "bajas2", "K", "K_optimo", "ganancia", "ganancia_optima", "ganancia_meseta", "recall",
                "precision", "auc"]].copy()
        k["eficiencia"] = k["ganancia"] / k["ganancia_optima"]
        st.dataframe(k.style.format({"ganancia": "{:.1f}", "ganancia_optima": "{:.1f}", "ganancia_meseta": "{:.1f}",
                                     "recall": "{:.0%}", "precision": "{:.1%}", "auc": "{:.3f}", "eficiencia": "{:.0%}"}),
                     hide_index=True, width="stretch")
        Er = P.get("errores", pd.DataFrame())
        if len(Er):
            me = int(Er["foto_mes"].max())
            d = Er[Er["foto_mes"] == me]
            st.plotly_chart(px.bar(d, x="clientes", y="categoria", orientation="h", text="clientes",
                                   title=f"Aciertos y errores en {me}").update_yaxes(autorange="reversed", title=""),
                            width="stretch")

# ------------------------------------------------------------------ modelos y degradación
with t2:
    if len(R):
        piv = R.pivot_table(index="foto_mes", columns="modelo", values="ganancia_meseta")
        dif = piv.sub(piv[CHAMP], axis=0).drop(columns=CHAMP) if CHAMP in piv else piv
        tot = pd.DataFrame({"meseta media (M)": piv.mean(), "Δ vs entregado (M/mes)": dif.mean().reindex(piv.columns).fillna(0),
                            "meses que le gana": (dif > 0).sum().reindex(piv.columns).fillna(0).astype(int), "AUC medio":
                            R.groupby("modelo")["auc"].mean()}).sort_values("meseta media (M)", ascending=False)
        tot.index = [f"{nm(i)} (entregado)" if i == CHAMP else nm(i) for i in tot.index]
        a, b = st.columns([2, 3])
        a.markdown("**Campeón vs retadores** (meseta = ganancia media con K entre 2,5 % y 4,5 % de la cartera)")
        a.dataframe(tot.style.format({"meseta media (M)": "{:.1f}", "Δ vs entregado (M/mes)": "{:+.2f}", "AUC medio": "{:.3f}"}),
                    width="stretch")
        dd = dif.reset_index().melt("foto_mes", var_name="modelo", value_name="Δ meseta")
        dd["mes"] = pd.to_datetime(dd["foto_mes"].astype(str), format="%Y%m")
        dd["modelo"] = dd["modelo"].map(nm)
        b.plotly_chart(px.bar(dd, x="mes", y="Δ meseta", color="modelo", barmode="group",
                              title="Diferencia de cada retador contra el entregado (M)"), width="stretch")
        st.caption("Barras por debajo de 0: el retador ganó menos que el entregado ese mes.")
        # rendimiento absoluto de cada modelo mes a mes (el entregado resaltado, con IC 90 %)
        Rm = con_ic(R[~R["modelo"].str.startswith("respaldo")].copy(), P).sort_values("foto_mes")
        Rm["Mes"] = Rm["foto_mes"].map(nombre_mes)
        Rm["Modelo"] = Rm["modelo"].map(nm)
        a, b = st.columns(2)
        fig = px.line(Rm, x="Mes", y="ganancia_meseta", color="Modelo", markers=True,
                      title="Rendimiento de cada modelo por mes (meseta, M)",
                      category_orders={"Mes": list(dict.fromkeys(Rm["Mes"]))})
        fig.for_each_trace(lambda t: t.update(line_width=4) if t.name == nm(CHAMP) else t.update(line_width=1.5, opacity=0.55))
        e = barras_ic(Rm[Rm["modelo"] == CHAMP].assign(meseta=lambda d: d["ganancia_meseta"]), "meseta")
        if e:
            fig.update_traces(selector=dict(name=nm(CHAMP)),
                              error_y=dict(type="data", array=e["error_y"].tolist(), arrayminus=e["error_y_minus"].tolist()))
        fig.update_layout(yaxis_title="M por mes", xaxis_title="", legend_title="", separators=",.")
        a.plotly_chart(fig, width="stretch")
        if len(G):
            g = con_ic(G[G["modelo"].isin([CHAMP, "base_simple"])], P).sort_values("foto_mes")
            g["Meses desde el entrenamiento"] = g["meses_desde_entrenamiento"].astype(str) + " (" + g["foto_mes"].map(nombre_mes) + ")"
            g["Modelo"] = g["modelo"].map(nm)
            fig = px.line(g, x="Meses desde el entrenamiento", y="d_meseta", color="Modelo", markers=True,
                          **barras_ic(g, "d_meseta"),
                          title=f"Degradación: ventaja contra «{nm(REF)}» (M, IC 90 %)")
            fig.for_each_trace(lambda t: t.update(line_width=4, line_color="#27ae60") if t.name == nm(CHAMP)
                               else t.update(line_width=1.5, line_dash="dot", line_color="#95a5a6"))
            fig.add_hline(y=0, line_dash="dot")
            fig.add_hline(y=-5, line_dash="dash", line_color="red", annotation_text="umbral: reentrenar si 2 meses seguidos")
            fig.update_layout(yaxis_title="M por mes", legend_title="", separators=",.")
            b.plotly_chart(fig, width="stretch")
            st.caption(f"Arriba de 0, el modelo congelado le gana a uno reentrenado cada mes con datos nuevos: no se degradó. "
                       f"La línea gris («{nm('base_simple')}») sirve de comparación: siempre queda abajo.")

# ------------------------------------------------------------------ datos
with t3:
    a, b = st.columns(2)
    if "rotas" in H:
        a.plotly_chart(px.bar(H, x="mes", y=["rotas", "vars_drift"], barmode="group",
                              title="Variables rotas y con drift por mes"), width="stretch")
    if "psi_puntaje" in H:
        fig = px.bar(H, x="mes", y="psi_puntaje", title="Cambio de la distribución del puntaje (PSI vs mes anterior)", log_y=True)
        fig.add_hline(y=Q["psi_score_alert"], line_dash="dot")
        b.plotly_chart(fig, width="stretch")
    I = P.get("importancia", pd.DataFrame())
    if len(I):
        d = I[I["modelo"] == CHAMP if CHAMP in set(I["modelo"]) else I["modelo"] == I["modelo"].iloc[0]].head(20).copy()
        d["estado"] = np.where(d["rota_ultimo_mes"], "rota", np.where(d["psi_ultimo_mes"].fillna(0) > Q["psi_alert"], "con drift", "estable"))
        fig = px.bar(d, x="importancia", y="variable", color="estado", orientation="h",
                     category_orders={"variable": list(d["variable"])},
                     color_discrete_map={"estable": "#4c78a8", "con drift": "#f58518", "rota": "#e45756"},
                     title=f"Top 20 variables de «{nm(CHAMP)}» y su estado en {nombre_mes(m)}")
        a, b = st.columns([3, 1])
        a.plotly_chart(fig.update_layout(height=560).update_yaxes(dtick=1, title=""), width="stretch")
        b.metric("Importancia en variables rotas o con drift", f"{d.loc[d['estado'] != 'estable', 'importancia'].sum() / d['importancia'].sum():.0%}",
                 help="Sobre el top 20. Más de ~20 %: el ranking del mes es menos confiable")
    D = pd.read_parquet(S / "drift.parquet") if (S / "drift.parquet").exists() else pd.DataFrame()
    br = json.loads((S / "broken.json").read_text()) if (S / "broken.json").exists() else {}
    with st.expander("Detalle: variables rotas y con más drift del mes"):
        st.write(", ".join(br.get(str(m), [])) or "Sin variables rotas")
        if len(D):
            st.dataframe(D[D["foto_mes"] == m].sort_values("psi", ascending=False).head(25)[["var", "psi"]], hide_index=True)

# ------------------------------------------------------------------ K y calibración
with t4:
    a, b = st.columns(2)
    sc = [x for x in ["ganancia", "sombra_frac30", "sombra_frac35", "sombra_frac40", "sombra_k125", "ganancia_optima"] if x in R]
    if len(R) and len(sc) > 2:
        nom = {"ganancia": "regla oficial", "sombra_frac30": "3,0 % de la cartera", "sombra_frac35": "3,5 % de la cartera",
               "sombra_frac40": "4,0 % de la cartera", "sombra_k125": "1,25 × K0 (anterior)", "ganancia_optima": "corte perfecto"}
        tot = R[R["modelo"] == CHAMP][sc].sum().rename("total (M)").round(1).to_frame().rename(index=nom)
        a.markdown("**Políticas de K en sombra** (total de los meses evaluados)")
        a.dataframe(tot, width="stretch")
    Ca = P.get("calibracion", pd.DataFrame())
    if len(Ca):
        t0 = Ca[Ca["tramo"] == 0].copy()
        t0["real / esperada"] = t0["ganancia_real"] / t0["ganancia_esperada"]
        b.plotly_chart(px.bar(t0, x="mes", y="real / esperada", title="Calibración: ganancia real / esperada en los enviados")
                       .add_hline(y=1, line_dash="dot").update_layout(yaxis_tickformat=".0%"), width="stretch")
    Cu = P.get("curvas", pd.DataFrame())
    if len(Cu):
        me = int(Cu["foto_mes"].max())
        c_ = Cu[Cu["foto_mes"] == me]
        fig = px.line(c_, x="K", y="ganancia", title=f"Curva de ganancia según K ({me})")
        ku = c_.loc[c_["K_usado"] == 1, "K"]
        if len(ku):
            fig.add_vline(x=int(ku.iloc[0]), line_dash="dot", annotation_text="K usado")
        st.plotly_chart(fig, width="stretch")

# ------------------------------------------------------------------ operación
with t5:
    tcols = [x for x in H.columns if x.startswith("t_") and not x.startswith("t_modelo_")]
    fig = px.bar(H.melt("mes", tcols), x="mes", y="value", color="variable", title="Tiempo por etapa (s)")
    fig.add_hline(y=900, line_dash="dot", annotation_text="límite 15 min")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(E.drop(columns="mes", errors="ignore") if len(E) else H[["foto_mes", "K", "alertas"]], hide_index=True,
                 width="stretch")
    rp = S / "reportes" / f"reporte_{m}.md"
    if rp.exists():
        st.download_button(f"Descargar reporte de {nombre_mes(m)}", rp.read_text(encoding="utf-8"), file_name=rp.name)


# ------------------------------------------------------------------ salud del modelo (AUC y deterioro)
with t_salud:
    st.caption("El modelo se entrenó una sola vez con 2019. Acá se mira si con el paso de los meses pierde capacidad de "
               "ordenar a los clientes (AUC) o queda atrás de un modelo que se reentrena todos los meses con datos nuevos.")
    Dg = P.get("degradacion", pd.DataFrame())
    if R.empty:
        st.info("Todavía no hay campañas con resultado.")
    else:
        Ra = con_ic(R[~R["modelo"].str.startswith("respaldo")].sort_values("foto_mes").copy(), P)
        Ra["Mes"] = Ra["foto_mes"].map(nombre_mes)
        ch = Ra[Ra["modelo"] == CHAMP].reset_index(drop=True)
        dg = con_ic(Dg[Dg["modelo"] == CHAMP].sort_values("foto_mes").reset_index(drop=True), P) if len(Dg) else pd.DataFrame()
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
        e = barras_ic(Ra[Ra["modelo"] == CHAMP], "auc")
        if e:   # IC sólo en el modelo entregado, para no tapar el gráfico
            fig.update_traces(selector=dict(name=CHAMP),
                              error_y=dict(type="data", array=e["error_y"].tolist(), arrayminus=e["error_y_minus"].tolist()))
        fig.update_layout(title=f"AUC por mes y por modelo (IC 90 % de «{nm(CHAMP)}»)")
        fig.for_each_trace(lambda t: t.update(name=nm(t.name)))
        fig.update_layout(yaxis_title="AUC", xaxis_title="", yaxis_tickformat=".3f", legend_title="", separators=",.")
        a.plotly_chart(fig, width="stretch")
        if len(dg):
            dg["Meses desde el entrenamiento"] = dg["meses_desde_entrenamiento"].astype(str) + " (" + dg["foto_mes"].map(nombre_mes) + ")"
            dg["color"] = np.where(dg["d_meseta"] >= 0, "le gana", "pierde")
            fig = px.bar(dg, x="Meses desde el entrenamiento", y="d_meseta", color="color", text_auto=".1f",
                         color_discrete_map={"le gana": "#27ae60", "pierde": "#c0392b"}, **barras_ic(dg, "d_meseta"),
                         title="Deterioro: ventaja contra un modelo reentrenado cada mes (M, IC 90 %)")
            fig.update_traces(textposition="inside", insidetextanchor="start")
            fig.add_hline(y=-5, line_dash="dash", line_color="#c0392b", annotation_text="umbral de reentrenamiento (-5 M)")
            fig.update_layout(yaxis_title="M por mes", xaxis_title="meses desde el entrenamiento", showlegend=False,
                              separators=",.")
            b.plotly_chart(fig, width="stretch")
        st.caption("Las barras de error son intervalos de confianza del 90 % por bootstrap de clientes: cuánto podría variar "
               "el resultado si el mes hubiera tenido otros clientes con el mismo comportamiento. El deterioro es "
               "significativo cuando el intervalo entero queda por debajo de 0.")
    st.caption("La campaña de feb 2020 (bajas de abril, cuarentena) gana poco para todos los modelos porque se fueron muchos menos clientes; "
                   "por eso el deterioro se mide contra el modelo reentrenado del mismo mes y no contra la ganancia absoluta.")

# ------------------------------------------------------------------ reportes de cada mes
with t_rep:
    reps = sorted((S / "reportes").glob("reporte_*.md"))
    if not reps:
        st.info("Todavía no hay reportes.")
    else:
        meses_r = [int(f.stem.split("_")[1]) for f in reps]
        mr = st.selectbox("Mes del reporte", meses_r[::-1], format_func=nombre_mes, key="mes_reporte")
        txt = (S / "reportes" / f"reporte_{mr}.md").read_text(encoding="utf-8")
        st.download_button(f"Descargar el reporte de {nombre_mes(mr)} (.md)", txt.encode("utf-8"),
                           file_name=f"reporte_{mr}.md")
        with st.container(border=True):
            st.markdown(txt)

# ------------------------------------------------------------------ flujo de decisión de cada mes
with t_flujo:
    st.markdown("Qué hace el pipeline con cada archivo mensual y qué camino toma en cada caso. "
                "Rombos = preguntas; verde = lo que se entrega; naranja = avisos; rojo = acción manual.")
    nP, nR, nH, nS, nT = (nm("divf"), nm("respaldo_divf"), nm("campeon"), nm("base_simple"), nm("reentrena"))
    st.graphviz_chart(f"""
digraph G {{
  graph [rankdir=TB, fontname="Helvetica", nodesep=0.35, ranksep=0.35];
  node  [shape=box, style="rounded,filled", fillcolor="#f4f6f8", color="#9aa5b1", fontname="Helvetica", fontsize=11];
  edge  [color="#7b8794", fontname="Helvetica", fontsize=10];

  llega   [label="Llega AAAAMM.csv a produccion/input/"];
  nombre  [shape=diamond, fillcolor="#e8eefc", label="¿Se llama AAAAMM.csv?"];
  ignora  [fillcolor="#fdebd0", label="Se ignora y avisa"];
  hecho   [shape=diamond, fillcolor="#e8eefc", label="¿Ya se procesó?"];
  saltea  [fillcolor="#fdebd0", label="Se saltea\n(salvo --force --mes)"];
  forma   [label="Chequea la forma: columnas, tipos,\nduplicados, clientes sin ID"];
  sigue   [shape=diamond, fillcolor="#e8eefc", label="¿Es el mes siguiente?"];
  falta   [fillcolor="#fdebd0", label="Aviso: falta un mes\n(se procesa igual)"];
  rotas   [label="Detecta variables rotas\ny las que dependen de ellas"];
  hay     [shape=diamond, fillcolor="#e8eefc", label="¿Hay variables rotas?"];
  arr     [label="En los modelos congelados, las rotas\ntoman el valor del mes anterior"];
  peso    [shape=diamond, fillcolor="#e8eefc", label="¿Pesan ≥ 10 % de\nla importancia?"];
  normal  [label="Puntúan los modelos del catálogo:\n{nP}\n{nH}\n{nS}\n+ {nT} (3 semillas)"];
  conting [fillcolor="#fdebd0", label="Contingencia: puntúa el catálogo,\nentrena {nR}\n(3 semillas, ~7 min);\n{nT} no corre"];
  entP    [fillcolor="#d5f5e3", color="#27ae60", label="Se entrega\n{nP}"];
  entR    [fillcolor="#d5f5e3", color="#27ae60", label="Se entrega\n{nR}"];
  lista   [label="Ordena por riesgo · enviar = 3,5 % de la cartera\nurgentes = 20 % más riesgoso de la lista"];
  salida  [fillcolor="#d5f5e3", color="#27ae60", label="Escribe output/churn_AAAAMM.csv"];
  clase   [shape=diamond, fillcolor="#e8eefc", label="¿Ya se conoce la clase\nde M−2?"];
  eval    [label="Ganancia real, AUC e IC 90 %\nde cada modelo en M−2"];
  sincl   [label="Solo métricas sin clase:\ndrift, estabilidad, BAJA+1 de M−1"];
  deter   [shape=diamond, fillcolor="#e8eefc", label="¿Principal < reentrenado − 5 M\ndos meses seguidos?"];
  reent   [fillcolor="#fadbd8", color="#c0392b", label="Alerta: reentrenar el catálogo\n(acción manual)"];
  monit   [label="Monitoreo: alertas, tableros\ny reporte_AAAAMM.md"];
  tiempo  [shape=diamond, fillcolor="#e8eefc", label="¿Tardó más de 12 min?"];
  avt     [fillcolor="#fdebd0", label="Aviso de tiempo\n(límite 15 min)"];
  fin     [label="Mueve el CSV a input_procesados/"];

  llega -> nombre;
  nombre -> ignora [label="no"];  nombre -> hecho [label="sí"];
  hecho -> saltea [label="sí"];   hecho -> forma [label="no"];
  forma -> sigue;
  sigue -> falta [label="no"];    sigue -> rotas [label="sí"];  falta -> rotas;
  rotas -> hay;
  hay -> normal [label="no"];     hay -> arr [label="sí"];
  arr -> peso;
  peso -> normal [label="no"];    peso -> conting [label="sí"];
  normal -> entP;                 conting -> entR;
  entP -> lista;                  entR -> lista;
  lista -> salida -> clase;
  clase -> eval [label="sí"];     clase -> sincl [label="no"];
  eval -> deter;
  deter -> reent [label="sí"];    deter -> monit [label="no"];
  reent -> monit;                 sincl -> monit;
  monit -> tiempo;
  tiempo -> avt [label="sí"];     tiempo -> fin [label="no"];  avt -> fin;
}}
""", width="stretch")
    st.caption("Fuera del flujo mensual: si cambia el catálogo, se rearma todo con windows\\prueba_completa_2020.bat "
               "(historia 2019, entrenamiento del catálogo y meses de 2020 de a uno).")

# ------------------------------------------------------------------ glosario
with t_glos:
    st.markdown("**Modelos**")
    st.dataframe(pd.DataFrame([
        (nm("divf"), "divf", "El que se entrega. LightGBM con la historia del cliente (lags, forma de 6 meses), fechas "
                             "relativas y eventos «pasó a cero». Entrenado una vez con 2019 y congelado."),
        (nm("respaldo_divf"), "respaldo_divf", "Igual al principal pero reentrenado en el mes sin las variables rotas. "
                                               "Se entrega solo en contingencia."),
        (nm("campeon"), "campeon / H1", "El campeón anterior: historia del cliente sin fechas ni árboles grandes. Retador."),
        (nm("reentrena"), "reentrena", "Se reentrena cada mes con los 3 últimos meses. Retador y vara para medir el deterioro."),
        (nm("base_simple"), "base_simple", "Solo las variables del mes, sin historia. Muestra cuánto aporta la historia."),
    ], columns=["Nombre", "Identificador interno", "Qué es"]), hide_index=True, width="stretch")
    st.markdown("**Términos**")
    st.dataframe(pd.DataFrame([
        ("BAJA+1", "Cliente que está en M y ya no está en M+1: se va el mes que viene."),
        ("BAJA+2", "Cliente que está en M+1 y no en M+2. Es el objetivo: queda un mes para retenerlo."),
        ("CONTINUA", "Cliente que sigue en M+2."),
        ("M−2", "La clase BAJA+2 de un mes se conoce dos meses después. Por eso cada mes se evalúa el de dos meses atrás."),
        ("Miembro", "Cada modelo interno del ensamble: «base» aprende BAJA+2 y «baja12» aprende cualquier baja."),
        ("Semilla / semillerío", "Cada repetición con distinto azar (10). El puntaje final promedia los rankings de todas."),
        ("Catálogo", "Los modelos entrenados una sola vez con 2019 y guardados en state/modelos."),
        ("Retador", "Modelo que se evalúa todos los meses pero no se entrega; sirve de comparación."),
        ("K", "Cantidad de clientes a contactar: 3,5 % de la cartera del mes."),
        ("Urgentes", "El 20 % de la lista con más riesgo según el miembro baja12: llamarlos primero."),
        ("Ganancia", "1.072.500 por cada BAJA+2 contactada − 27.500 por cada contactado que no lo era."),
        ("Ganancia óptima", "La mejor ganancia posible con el mismo ranking, eligiendo el K ideal a posteriori."),
        ("Eficiencia", "Ganancia real / ganancia óptima: si el corte K quedó bien puesto."),
        ("Meseta", "Ganancia media con K entre 2,5 % y 4,5 % de la cartera; más estable que un K puntual."),
        ("AUC", "Probabilidad de que un cliente que se fue tenga más riesgo que uno que se quedó (1 = perfecto, 0,5 = azar)."),
        ("Cobertura", "BAJA+2 contactadas / BAJA+2 del mes."),
        ("Precisión", "BAJA+2 contactadas / contactados. Con más de 2,5 % el contacto ya paga."),
        ("Deterioro", "Ganancia del principal menos la del reentrenado cada mes. Debajo de −5 M dos meses seguidos: reentrenar."),
        ("Variable rota", "Constante en el mes, o casi toda en cero o vacía cuando antes no lo estaba."),
        ("Peso de las rotas", "Parte de la importancia del modelo que depende de las variables rotas."),
        ("Contingencia", "Mes con rotas que pesan ≥ 10 %: se entrega el respaldo."),
        ("Drift / PSI", "Cambio de distribución de una variable contra el entrenamiento. PSI > 0,25 = cambio grande."),
        ("IC 90 %", "Intervalo de confianza por bootstrap de clientes: cuánto podría variar el resultado con otros clientes."),
        ("Política en sombra", "Otra regla de K que se calcula pero no se entrega, para comparar."),
        ("Calentamiento", "201912 procesado como si fuera producción, para tener historia de puntajes."),
    ], columns=["Término", "Significado"]), hide_index=True, width="stretch")
