import streamlit as st
import sqlite3
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from datetime import datetime
import plotly.graph_objects as go

# Configuração da página
st.set_page_config(page_title="FortiGate Capacity Planning", layout="wide")

METRICS = [
    {'col': 'cpu', 'label': 'CPU (%)'},
    {'col': 'memory', 'label': 'RAM (%)'},
    {'col': 'session_count', 'label': 'Sessões Ativas'},
    {'col': 'policy_count', 'label': 'Total de Regras'},
    {'col': 'object_count', 'label': 'Total de Objetos'}
]

@st.cache_data(show_spinner=True)
def get_data():
    try:
        with sqlite3.connect('fortigate_metrics.db') as conn:
            df = pd.read_sql_query("SELECT * FROM metrics", conn)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        return df
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        return pd.DataFrame()

st.title("🛡️ FortiGate Performance & Forecast Dashboard")

# --- PROCESSAMENTO INICIAL ---
with st.spinner("Carregando dados..."):
    df_raw = get_data()

# --- BARRA LATERAL ---
st.sidebar.header("🔍 Filtro de Dispositivos")

# FILTRO POR IP (HOST)
lista_ips = sorted(df_raw['host'].unique().tolist())
ips_selecionados = st.sidebar.multiselect(
    "Selecione os IPs dos FortiGates:", 
    options=lista_ips, 
    default=lista_ips
)

st.sidebar.divider()
st.sidebar.header("⚙️ Limites de Projeto (Thresholds)")
limit_cpu = st.sidebar.slider("Limite CPU (%)", 0, 100, 90)
limit_mem = st.sidebar.slider("Limite RAM (%)", 0, 100, 90)
limit_sessions = st.sidebar.number_input("Capacidade de Sessões (Datasheet)", value=10000)
limit_rules = st.sidebar.number_input("Limite de Regras", value=500)
limit_objs = st.sidebar.number_input("Limite de Objetos", value=2000)

days_to_forecast = st.sidebar.selectbox("Projeção Futura (Dias)", [1, 7, 30, 90], index=1)

# Aplicar filtro de IP
df = df_raw[df_raw['host'].isin(ips_selecionados)].copy()

if df.empty or len(df) < 5:
    st.warning("Selecione ao menos um endereço IP válido com dados coletados.")
else:
    df['ts_epoch'] = df['timestamp'].map(pd.Timestamp.timestamp)
    X = df[['ts_epoch']].values

    last_ts = X.max()
    future_ts = np.linspace(last_ts, last_ts + (days_to_forecast * 86400), 100).reshape(-1, 1)
    future_dates = pd.to_datetime(future_ts.flatten(), unit='s')

    limits = [limit_cpu, limit_mem, limit_sessions, limit_rules, limit_objs]

    # --- CARDS DE RESUMO (Última Coleta) ---
    st.subheader(f"Status Atual - Seleção: {', '.join(ips_selecionados)}")
    cols = st.columns(len(METRICS))
    for i, m in enumerate(METRICS):
        current_val = df[m['col']].iloc[-1]
        distancia = current_val - limits[i]
        cols[i].metric(
            label=m['label'], 
            value=f"{current_val}", 
            delta=f"{distancia:.1f} p/ Limite", 
            delta_color="inverse"
        )

    st.divider()

    # --- GRÁFICOS POR MÉTRICA ---
    for i, m in enumerate(METRICS):
        y = df[m['col']].values
        model = LinearRegression().fit(X, y)
        preds = np.maximum(0, model.predict(future_ts))

        fig = go.Figure()
        for ip in ips_selecionados:
            df_ip = df[df['host'] == ip]
            fig.add_trace(go.Scatter(
                x=df_ip['timestamp'], 
                y=df_ip[m['col']], 
                mode='markers', 
                name=f'IP: {ip}',
                marker=dict(size=8)
            ))

        fig.add_trace(go.Scatter(
            x=future_dates, 
            y=preds, 
            mode='lines', 
            name='Tendência Geral', 
            line=dict(color='red', dash='dash', width=3)
        ))

        fig.add_shape(type="line", x0=df['timestamp'].min(), y0=limits[i], x1=future_dates.max(), y1=limits[i],
                      line=dict(color="black", width=2, dash="dot"))

        fig.update_layout(
            title=f"Evolução e Previsão: {m['label']}", 
            height=450, 
            template="plotly_white",
            hovermode="x unified",
            yaxis=dict(range=[0, max(max(y), max(preds), limits[i]) * 1.2], title="Valor"),
            xaxis=dict(title="Data/Hora")
        )

        st.plotly_chart(fig, use_container_width=True)

    with st.expander("📄 Visualizar Tabela de Dados Completa"):
        st.dataframe(df.sort_values(by='timestamp', ascending=False), use_container_width=True)