# ⚡ Protocolo 09 (Core Engine)
### O Cérebro da Operação KNS

Este repositório hospeda a engine de automação e as rotinas de **Auto-Cura (Self-Healing)** que compõem o backend do ecossistema KNS.

## 🎯 O Que Ele Faz?
O Protocolo 09 elimina a intervenção humana em falhas de nível L1/L2.
1.  **Monitora:** Zabbix detecta anomalia (ex: Serviço travado, BGP Flapping).
2.  **Valida:** Python analisa se é um falso-positivo.
3.  **Executa:** O Robô aplica a correção via SSH (Restart, Clear Cache, Route Mitigation).
4.  **Reporta:** Gera log de auditoria para o Dashboard.

## 📂 Estrutura do Projeto
- `/automation`: Scripts Python para mitigação de falhas e interação SSH.
- `/zabbix_templates`: Modelos XML otimizados para descoberta de OLTs e BGP.
- `/grafana_dashboards`: JSONs dos painéis visuais de missão crítica.

## 💻 Exemplo de Lógica (Auto-Cura)
O script principal `auto_healing.py` monitora serviços críticos e executa reinicialização forçada em caso de *deadlock*:

```python
def mitigate_failure(service_name):
    print(f"⚠️ CRITICAL ALERT: Falha em {service_name}")
    print(f"🔄 PROTOCOL 09: Iniciando reinício forçado...")
    # Lógica de recuperação proprietária KNS
