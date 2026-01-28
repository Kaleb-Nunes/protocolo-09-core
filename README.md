# ⚡ Protocolo 09 (Core Engine)
> **Engine de Automação e Self-Healing para Monitoramento de Missão Crítica.**

![Python](https://img.shields.io/badge/python-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54)
![Zabbix](https://img.shields.io/badge/zabbix-%23CC0000.svg?style=for-the-badge&logo=zabbix&logoColor=white)
![Grafana](https://img.shields.io/badge/grafana-%23F46800.svg?style=for-the-badge&logo=grafana&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)

O **Protocolo 09 Core** é o coração tecnológico da **KNS Consultoria Global**. Esta engine foi projetada para atuar na vanguarda da **Engenharia de Continuidade**, eliminando a necessidade de intervenção humana em falhas de Nível 1 e 2 através de rotinas inteligentes de auto-cura.

## 🎯 Objetivo Operacional
Transformar operações de rede caóticas em sistemas previsíveis. O Protocolo 09 fecha o ciclo de disponibilidade:
* **Detecção:** Monitoramento profundo via Zabbix.
* **Validação:** Análise de falso-positivo via Python.
* **Mitigação:** Execução de comandos via SSH/API em hardware Huawei, Datacom e OLTs.
* **Observabilidade:** Dashboards de alta fidelidade no Grafana para auditoria.

## 📂 Estrutura do Projeto
* `/automation`: Scripts Python voltados para mitigação e interação com infraestrutura.
* `/zabbix_templates`: Modelos XML com descoberta automática (LLD) de ativos críticos.
* `/grafana_dashboards`: Definições JSON para painéis de controle de missão crítica.

## 🛠️ Requisitos Técnicos
* Python 3.8+
* Zabbix Server 6.0+
* Acesso SSH/API aos ativos de rede

---
### 👨‍💻 Autor
**Kaleb Nunes dos Santos** *Founder & Head of Engineering na [KNS Consultoria Global](https://knsconsultoria.com.br)*  
Especialista em Observabilidade e Infraestrutura de Redes com 6 anos de experiência em NOC.

[LinkedIn](https://linkedin.com/in/kalebnunes) | [GitHub](https://github.com/Kaleb-Nunes)
