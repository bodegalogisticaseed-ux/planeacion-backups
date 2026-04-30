import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from sklearn.cluster import KMeans
import math
from io import BytesIO
from datetime import datetime

# =====================
# Configuración
# =====================
st.set_page_config(layout="wide")
st.title("📍 Planeación de Backups por Zona (PRO)")

# =====================
# Cargar archivo
# =====================
file = st.file_uploader("Carga tu archivo de tiendas", type=["xlsx", "csv"])

if file:
    if file.name.endswith("xlsx"):
        df = pd.read_excel(file)
    else:
        df = pd.read_csv(file)

    # =====================
    # Validación básica
    # =====================
    columnas_necesarias = ["Proyecto", "Formato", "Zona", "latitud", "longitud", "TIENDA"]
    faltantes = [col for col in columnas_necesarias if col not in df.columns]

    if faltantes:
        st.error(f"Faltan columnas obligatorias: {faltantes}")
        st.stop()

    # =====================
    # Filtros
    # =====================
    st.sidebar.header("Filtros")

    proyecto = st.sidebar.multiselect(
        "Proyecto",
        df["Proyecto"].unique(),
        default=df["Proyecto"].unique()
    )

    formato = st.sidebar.multiselect(
        "Formato",
        df["Formato"].unique(),
        default=df["Formato"].unique()
    )

    zona = st.sidebar.multiselect(
        "Zona",
        df["Zona"].unique(),
        default=df["Zona"].unique()
    )

    # =====================
    # Parámetros
    # =====================
    st.sidebar.header("Criterios de Backup")

    tiendas_por_backup = st.sidebar.slider("Tiendas por backup", 4, 15, 8)
    radio_km = st.sidebar.slider("Radio cobertura (km)", 1, 30, 10)

    usar_formato = st.sidebar.checkbox("Calcular por formato", value=True)

    # =====================
    # Filtrado
    # =====================
    df_f = df[
        (df["Proyecto"].isin(proyecto)) &
        (df["Formato"].isin(formato)) &
        (df["Zona"].isin(zona))
    ].copy()

    # =====================
    # Fecha de corte (HISTÓRICO)
    # =====================
    fecha_corte = datetime.today().date()
    df_f["Fecha_Corte"] = fecha_corte

    # =====================
    # Agrupación CORREGIDA
    # =====================
    if usar_formato:
        agrupacion = ["Proyecto", "Zona", "Formato"]
    else:
        agrupacion = ["Proyecto", "Zona"]

    grupos = df_f.groupby(agrupacion)

    # =====================
    # TABLA RESUMEN
    # =====================
    st.subheader("📊 Resumen")

    resumen = []

    for nombre, data in grupos:
        total = len(data)
        backups = math.ceil(total / tiendas_por_backup)

        if usar_formato:
            proyecto_nombre, zona_nombre, formato_nombre = nombre
        else:
            proyecto_nombre, zona_nombre = nombre
            formato_nombre = "Todos"

        resumen.append({
            "Proyecto": proyecto_nombre,
            "Zona": zona_nombre,
            "Formato": formato_nombre,
            "Tiendas": total,
            "Backups": backups
        })

    df_resumen = pd.DataFrame(resumen)
    st.dataframe(df_resumen, use_container_width=True)

    # =====================
    # MAPA
    # =====================
    m = folium.Map(
        location=[df_f["latitud"].mean(), df_f["longitud"].mean()],
        zoom_start=6
    )

    # =====================
    # TIENDAS
    # =====================
    for _, row in df_f.iterrows():
        folium.Marker(
            [row["latitud"], row["longitud"]],
            icon=folium.DivIcon(html="🔵"),
            popup=f"""
            <b>{row['TIENDA']}</b><br>
            Proyecto: {row['Proyecto']}<br>
            Formato: {row['Formato']}<br>
            Zona: {row['Zona']}
            """
        ).add_to(m)

    # =====================
    # BACKUPS CORREGIDOS
    # =====================
    backups_lista = []
    total_backups = 0

    for nombre, data in grupos:

        total = len(data)
        k = math.ceil(total / tiendas_por_backup)

        if total < tiendas_por_backup:
            continue

        coords = data[["latitud", "longitud"]]

        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        kmeans.fit(coords)

        centros = kmeans.cluster_centers_

        if usar_formato:
            proyecto_nombre, zona_nombre, formato_nombre = nombre
        else:
            proyecto_nombre, zona_nombre = nombre
            formato_nombre = "Todos"

        for i, (lat, lon) in enumerate(centros):

            backups_lista.append({
                "Proyecto": proyecto_nombre,
                "Zona": zona_nombre,
                "Formato": formato_nombre,
                "Backup_ID": i + 1,
                "Latitud": lat,
                "Longitud": lon,
                "Fecha_Corte": fecha_corte
            })

            folium.Marker(
                [lat, lon],
                icon=folium.DivIcon(
                    html=f"<div style='font-size:22px;'>👩‍🔧 {i+1}</div>"
                ),
                popup=f"""
                <b>BACKUP</b><br>
                Proyecto: {proyecto_nombre}<br>
                Zona: {zona_nombre}<br>
                Formato: {formato_nombre}
                """
            ).add_to(m)

            folium.Circle(
                [lat, lon],
                radius=radio_km * 1000,
                color="red",
                fill=True,
                fill_opacity=0.1
            ).add_to(m)

            total_backups += 1

    st_folium(m, width=1400, height=700)

    st.success(f"Tiendas: {len(df_f)} | Backups generados: {total_backups}")

    # =====================
    # EXPORTAR EXCEL
    # =====================
    df_backups = pd.DataFrame(backups_lista)

    def generar_excel():
        output = BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df_f.to_excel(writer, sheet_name='Tiendas', index=False)
            df_resumen.to_excel(writer, sheet_name='Resumen', index=False)
            df_backups.to_excel(writer, sheet_name='Backups', index=False)
        return output.getvalue()

    excel_file = generar_excel()

    st.download_button(
        label="📥 Descargar Excel",
        data=excel_file,
        file_name=f"Planeacion_Backups_{fecha_corte}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
