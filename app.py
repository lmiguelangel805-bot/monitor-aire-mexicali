import streamlit as st
import pandas as pd
import requests
import folium
from streamlit_folium import st_folium
from folium.plugins import HeatMap
from datetime import datetime

# --- 1. CONFIGURACIÓN ---
st.set_page_config(page_title="Monitor Aire Mexicali", layout="wide")

# --- 2. BACKEND (DATOS) ---
@st.cache_data(ttl=300)
def cargar_datos_purpleair():
    # Validación de secretos
    if "purpleair" not in st.secrets:
        st.error("❌ Falta configurar el secreto 'purpleair' en Streamlit Cloud.")
        return pd.DataFrame()
    
    api_key = st.secrets["purpleair"]["api_key"]
    # Pedimos datos históricos
    campos = "name,latitude,longitude,last_seen,pm2.5_atm,pm2.5_10minute,pm2.5_30minute,pm2.5_60minute"
    
    url = "https://api.purpleair.com/v1/sensors"
    headers = {"X-API-Key": api_key}
    params = {
        "fields": campos,
        "nwlat": 32.7600, "selat": 32.5500,
        "nwlng": -115.6500, "selng": -115.3000
    }
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        # Si falla, retornamos vacío sin romper la app
        if response.status_code != 200:
            return pd.DataFrame()

        data = response.json()
        df = pd.DataFrame(data['data'], columns=data['fields'])
        
        # Limpieza
        df['minutos_offline'] = (datetime.now().timestamp() - df['last_seen']) / 60
        df_limpio = df[
            (df['minutos_offline'] < 60) & 
            (df['pm2.5_atm'] > 0) &
            (df['pm2.5_atm'] < 1000) 
        ].copy()
        
        # --- CORRECCIÓN CLAVE: Rellenar datos vacíos ---
        # Si un sensor no tiene dato histórico, asumimos 0 o el valor actual para no romper la media
        cols_historia = ['pm2.5_10minute', 'pm2.5_30minute', 'pm2.5_60minute']
        for col in cols_historia:
            if col in df_limpio.columns:
                df_limpio[col] = df_limpio[col].fillna(df_limpio['pm2.5_atm'])
        
        return df_limpio
    except Exception:
        return pd.DataFrame()

def obtener_color_aqi(pm25):
    if pm25 <= 12: return '#00e400'      # Verde
    elif pm25 <= 35.4: return '#ffff00'  # Amarillo
    elif pm25 <= 55.4: return '#ff7e00'  # Naranja
    elif pm25 <= 150.4: return '#ff0000' # Rojo
    else: return '#8f3f97'               # Morado

# --- 3. FRONTEND ---

st.title("🛡️ Calidad del Aire - Mexicali & Calexico")

df = cargar_datos_purpleair()

if not df.empty:
    
    # --- CONTENEDOR 1: KPIs ---
    with st.container():
        promedio = df['pm2.5_atm'].mean()
        # Protección contra columnas faltantes
        val_anterior = df['pm2.5_60minute'].mean() if 'pm2.5_60minute' in df.columns else promedio
        delta = promedio - val_anterior
        
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Sensores", len(df))
        col2.metric("Promedio Actual", f"{promedio:.1f}", f"{delta:.1f} vs 1h", delta_color="inverse")
        
        if promedio < 12: col4.success("Calidad: BUENA 🟢")
        elif promedio < 35: col4.warning("Calidad: REGULAR 🟡")
        else: col4.error("Calidad: MALA 🔴")

    st.write("---")

    # --- CONTENEDOR 2: MAPA ---
    with st.container():
        col_mapa, col_filtros = st.columns([3, 1])
        
        with col_filtros:
            st.subheader("⚙️ Filtros")
            ver_calor = st.checkbox("Mapa de Calor", value=True)
            ver_puntos = st.checkbox("Ver Sensores", value=True)
            if st.button("🔄 Actualizar"):
                st.cache_data.clear()
                st.rerun()

        with col_mapa:
            m = folium.Map(location=[32.64, -115.45], zoom_start=12, tiles='CartoDB positron')
            
            if ver_calor:
                heat_data = []
                for _, row in df.iterrows():
                    peso = min(row['pm2.5_atm'] / 150, 1.0)
                    heat_data.append([row['latitude'], row['longitude'], peso])
                gradiente = {0.0: '#00e400', 0.2: '#ffff00', 0.5: '#ff7e00', 0.8: '#ff0000', 1.0: '#8f3f97'}
                HeatMap(heat_data, radius=25, blur=20, gradient=gradiente).add_to(m)

            if ver_puntos:
                for _, row in df.iterrows():
                    folium.CircleMarker(
                        [row['latitude'], row['longitude']],
                        radius=6, color='black', weight=1,
                        fill=True, fill_color=obtener_color_aqi(row['pm2.5_atm']), fill_opacity=1.0,
                        tooltip=f"{row['name']}: {row['pm2.5_atm']}"
                    ).add_to(m)

            st_folium(m, height=500, use_container_width=True)

    st.write("---")

    # --- CONTENEDOR 3: GRÁFICA BLINDADA ---
    with st.container():
        st.subheader("📈 Tendencia Histórica (Última Hora)")
        
        # CORRECCIÓN: Usamos números para el eje X (-60, -30...)
        # Esto garantiza que la gráfica se dibuje correctamente
        val_60 = df['pm2.5_60minute'].mean() if 'pm2.5_60minute' in df.columns else 0
        val_30 = df['pm2.5_30minute'].mean() if 'pm2.5_30minute' in df.columns else 0
        val_10 = df['pm2.5_10minute'].mean() if 'pm2.5_10minute' in df.columns else 0
        val_now = df['pm2.5_atm'].mean()

        chart_data = pd.DataFrame({
            'Minutos': [-60, -30, -10, 0],  # Números enteros, no texto
            'Nivel PM2.5': [val_60, val_30, val_10, val_now]
        }).set_index('Minutos')
        
        st.area_chart(chart_data, color="#ff4b4b", height=300)

else:
    st.warning("⚠️ Esperando datos...")
    # --- PIE DE PÁGINA (TU FIRMA) ---
st.markdown("""
    <div style="position: fixed; bottom: 0; left: 0; width: 100%; background-color: #0E1117; padding: 10px; text-align: center; border-top: 1px solid #333;">
        <p style="margin: 0; color: #888; font-size: 0.8rem;">
            Desarrollado por Miguel A. Lopez | Ingeniero de Desarrollo software | 
        
        </p>
    </div>
    """, unsafe_allow_html=True)