import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.linear_model import LinearRegression
import numpy as np
from datetime import datetime, timedelta
# Import streamlit only if you are using it for the UI
# import streamlit as st 


def run_forecast_v2():
    # 1. Configuração de Limites Manuais via Terminal
    print("\n=== Configuração de Limites (Thresholds) ===")
    try:
        limit_cpu = float(input("Limite de CPU % [Default 90]: ") or 90)
        limit_mem = float(input("Limite de RAM % [Default 90]: ") or 90)
        limit_sessions = int(input("Limite de Sessões [Default 10000]: ") or 10000)
        limit_rules = int(input("Limite de Regras [Default 500]: ") or 500)
        limit_objs = int(input("Limite de Objetos [Default 2000]: ") or 2000)
    except ValueError:
        print("Entrada inválida. Usando valores padrão.")
        limit_cpu, limit_mem, limit_sessions, limit_rules, limit_objs = 90, 90, 10000, 500, 2000

    conn = sqlite3.connect('fortigate_metrics.db')
    df = pd.read_sql_query("SELECT * FROM metrics", conn)
    conn.close()

    if len(df) < 5:
        print("Dados insuficientes no banco para gerar tendência.")
        return

    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['ts_epoch'] = df['timestamp'].map(pd.Timestamp.timestamp)
    X = df[['ts_epoch']].values
    
    tempo_coletado = (df['timestamp'].max() - df['timestamp'].min()).total_seconds()
    projecao_segundos = 86400 * 7 if tempo_coletado > 3600 else 1800
    msg_aviso = "Histórico Consolidado" if tempo_coletado > 3600 else "Dados Recentes"

    fig, axes = plt.subplots(5, 1, figsize=(12, 25))
    plt.subplots_adjust(hspace=0.6)

    metrics = [
        {'ax': axes[0], 'col': 'cpu', 'label': 'CPU (%)', 'max': limit_cpu, 'color': '#d62728'},
        {'ax': axes[1], 'col': 'memory', 'label': 'RAM (%)', 'max': limit_mem, 'color': '#1f77b4'},
        {'ax': axes[2], 'col': 'session_count', 'label': 'Sessões Ativas', 'max': limit_sessions, 'color': '#ff7f0e'},
        {'ax': axes[3], 'col': 'policy_count', 'label': 'Total de Regras', 'max': limit_rules, 'color': '#2ca02c'},
        {'ax': axes[4], 'col': 'object_count', 'label': 'Total de Objetos', 'max': limit_objs, 'color': '#9467bd'}
    ]

    for m in metrics:
        y = df[m['col']].values
        model = LinearRegression().fit(X, y)
        
        future_ts = np.linspace(X.min(), X.max() + projecao_segundos, 100).reshape(-1, 1)
        future_dates = [datetime.fromtimestamp(ts) for ts in future_ts.flatten()]
        preds = model.predict(future_ts)
        
        m['ax'].scatter(df['timestamp'], y, color=m['color'], s=30, alpha=0.5, label='Histórico')
        m['ax'].plot(future_dates, preds, color='red', linestyle='--', linewidth=2, label='Forecast')
        m['ax'].axhline(y=m['max'], color='black', linestyle=':', label=f'Threshold ({m["max"]})')
        
        if m['col'] in ['cpu', 'memory']:
            m['ax'].set_ylim(0, 110)
        
        m['ax'].set_title(f"{m['label']} - {msg_aviso}", fontsize=12, fontweight='bold')
        m['ax'].legend(loc='upper left', fontsize='small')
        m['ax'].grid(True, alpha=0.2)

    plt.tight_layout()
    
    # If using Streamlit, this is where the fix is applied:
    # st.pyplot(fig, width="stretch") 
    
    nome_report = f"capacity_report_{datetime.now().strftime('%Y%m%d_%H%M')}.png"
    plt.savefig(nome_report)
    print(f"[*] Relatório Salvo: {nome_report}")
    plt.show()



if __name__ == "__main__":
    run_forecast_v2()