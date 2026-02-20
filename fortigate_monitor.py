import os
import argparse
import sqlite3
import urllib3
import requests
from datetime import datetime
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv  # Nova dependência

# Silencia avisos de SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Carrega as variáveis do arquivo .env
load_dotenv()

class FortiGateAPI:
    def __init__(self, host: str, api_key: str, vdom: str = "root", verify_ssl: bool = True):
        self.host = host
        self.vdom = vdom
        self.verify_ssl = verify_ssl
        self.session = requests.Session()
        self.session.verify = self.verify_ssl
        self.session.headers.update({"Authorization": f"Bearer {api_key}"})

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        url = f"https://{self.host}{path}"
        if params is None: params = {}
        params.setdefault("vdom", self.vdom)
        try:
            resp = self.session.get(url, params=params, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            return {"error": str(e)}

    # Monitoramento
    def get_resources(self):
        return self._get("/api/v2/monitor/system/resource/usage")

    def get_session_count(self):
        """
        Attempts to retrieve session count from FortiGate API.
        Tries multiple endpoints for compatibility and logs issues.
        """
        endpoints = [
            "/api/v2/monitor/firewall/session/statistics",
            "/api/v2/monitor/firewall/session",
            "/api/v2/monitor/firewall/session/list"
        ]
        session_keys = ["active_sessions", "total", "session_count"]
        for ep in endpoints:
            data = self._get(ep)
            if isinstance(data, dict):
                res = data.get("results", data)
                for key in session_keys:
                    if key in res:
                        return res[key]
                # Log if endpoint returns error
                if "error" in res:
                    print(f"[Session API] Endpoint {ep} error: {res['error']}")
            else:
                print(f"[Session API] Non-dict response from {ep}: {data}")
        print("[Session API] No valid session endpoint found.")
        return 0

    def get_arp_count(self):
        data = self._get("/api/v2/monitor/network/arp")
        return len(data.get("results", [])) if isinstance(data, dict) else 0

    # Configuração (CMDB)
    def get_policy_count(self):
        data = self._get("/api/v2/cmdb/firewall/policy")
        return len(data.get("results", [])) if isinstance(data, dict) else 0

    def get_address_count(self):
        data = self._get("/api/v2/cmdb/firewall/address")
        return len(data.get("results", [])) if isinstance(data, dict) else 0

def save_to_sqlite(host, cpu, mem, arp, pols, objs, sessions):
    db_name = "fortigate_metrics.db"
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME,
            host TEXT,
            cpu REAL,
            memory REAL,
            arp_count INTEGER,
            policy_count INTEGER,
            object_count INTEGER,
            session_count INTEGER
        )
    ''')
    
    cursor.execute('''
        INSERT INTO metrics (timestamp, host, cpu, memory, arp_count, policy_count, object_count, session_count)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), host, cpu, mem, arp, pols, objs, sessions))
    
    conn.commit()
    conn.close()

def main():
    parser = argparse.ArgumentParser(description="FortiGate Capacity Planning Collector")
    parser.add_argument("-i", "--ip", dest="hosts", nargs='+', required=True, help="List of FortiGate IPs")
    parser.add_argument("--vdom", default="root")
    parser.add_argument("--no-verify", dest="verify", action="store_false", default=True)
    parser.add_argument("--arp", dest="show_arp", action="store_true", help="Apenas visual no terminal")
    args = parser.parse_args()

    api_key = os.getenv("FORTI_TOKEN")
    if not api_key:
        print("[-] Erro: Variável FORTI_TOKEN não encontrada no arquivo .env")
        return

    for host in args.hosts:
        api = FortiGateAPI(host=host, api_key=api_key, vdom=args.vdom, verify_ssl=args.verify)
        res = api.get_resources()
        if "error" in res:
            print(f"Erro na coleta de recursos ({host}): {res['error']}")
            continue

        results = res.get("results", {})
        cpu_list = results.get("cpu", [])
        mem_list = results.get("mem", [])

        cpu = cpu_list[0].get("current", 0) if cpu_list else 0
        mem = mem_list[0].get("current", 0) if mem_list else 0

        sessions = api.get_session_count()
        arp = api.get_arp_count()
        pols = api.get_policy_count()
        objs = api.get_address_count()

        print(f"\n--- Status Coletado: {host} ---")
        print(f"CPU: {cpu}% | RAM: {mem}% | Sessões Ativas: {sessions}")
        print(f"Policies: {pols} | Objects: {objs} | ARP Count: {arp}")

        save_to_sqlite(host, cpu, mem, arp, pols, objs, sessions)
        print(f"[*] Dados persistidos em fortigate_metrics.db")

if __name__ == "__main__":
    main()