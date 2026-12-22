# 👁️ Olho na Rede

Painel de monitoramento de rede estilo **Zabbix + Grafana**, feito em Python:
cadastre os equipamentos da empresa — **roteadores, switches, computadores e
servidores** — e acompanhe em tempo real quem está online, a latência, a
temperatura e os alertas de queda/volta, com gráficos de histórico.

> Projeto em construção: este é o esqueleto funcional. A coleta de temperatura
> via SNMP é o próximo passo (ver Roadmap).

## O que já funciona

- Cadastro de hosts com nome, endereço, tipo de checagem (ping/HTTP) e
  **tipo de equipamento** (roteador, switch, computador, servidor, outro)
- Checagem automática de disponibilidade e latência a cada 30s (configurável)
- Histórico salvo em SQLite (status, latência e temperatura de cada checagem)
- Dashboard futurístico holográfico (azul-marinho + neon ciano, vidro/glass):
  logo com radar animado, relógio, status geral pulsante e animações suaves
- **Painel de resumo** no topo: total de equipamentos, online/offline,
  disponibilidade geral (24h), latência média e alertas nas últimas 24h
- **Cards detalhados** por equipamento, com ícone do tipo, status com brilho,
  latência e temperatura em destaque, mini gráfico (sparkline) e estatísticas
  das últimas 24h: **uptime %**, **perda de pacotes estimada**,
  latência média/mínima/máxima, **jitter** (variação da latência),
  última checagem e tempo desde a última queda
- **Detalhe ao clicar num card**: janela com todas as estatísticas, gráfico
  maior de latência + temperatura e o histórico de alertas daquele equipamento
- Gráfico principal (Chart.js) com gradiente neon e lista de alertas recentes
- Alertas automáticos quando um equipamento cai e quando volta
- API REST completa (documentação interativa em `/docs`)

## Stack

- **Backend:** Python 3.11+ · FastAPI · Uvicorn
- **Banco:** SQLite (biblioteca padrão, sem instalar nada)
- **Frontend:** HTML/CSS/JS puro + Chart.js (CDN)
- **Testes:** pytest

## Como rodar

```bash
# 1. Criar e ativar o ambiente virtual
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux:    source .venv/bin/activate

# 2. Instalar as dependências
pip install -r requirements.txt

# 3. Subir o servidor
uvicorn app.main:app --reload
```

Abra **http://localhost:8000** no navegador, cadastre o primeiro equipamento
(ex.: o roteador, pelo IP dele) e veja o card ficar verde. 🎉

Configurações opcionais ficam no arquivo `.env` (copie de `.env.example`):
intervalo entre checagens e caminho do banco.

## API

| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/hosts` | Lista hosts com status atual + estatísticas 24h (uptime, perda, latência média/mín/máx, jitter, última queda) |
| GET | `/api/hosts/{id}` | Detalhe do host: estatísticas + alertas recentes dele |
| GET | `/api/summary` | Resumo geral (total, online/offline, disponibilidade 24h, latência média, alertas em 24h) |
| POST | `/api/hosts` | Cadastra host (`name`, `address`, `check_type`, `device_type`) |
| DELETE | `/api/hosts/{id}` | Remove host |
| POST | `/api/hosts/{id}/check` | Força checagem imediata |
| GET | `/api/metrics?host_id=1&limit=60` | Histórico (latência + temperatura) p/ gráfico |
| GET | `/api/alerts` | Alertas recentes de queda/volta (aceita `?host_id=` para filtrar) |

## Estrutura de pastas

```
olho-na-rede/
├── app/
│   ├── main.py       # FastAPI: API REST, dashboard e loop de checagem
│   ├── database.py   # SQLite: tabelas hosts, checks, alerts
│   ├── checker.py    # Ping, HTTP e coleta de temperatura (stub SNMP)
│   ├── alerts.py     # Registro de checagens + alertas de queda/volta
│   ├── stats.py      # Estatísticas: uptime, perda, jitter, resumo geral
│   └── models.py     # Modelos Pydantic da API
├── static/           # Dashboard (index.html, style.css, app.js)
├── tests/            # Testes pytest (API + lógica de alertas)
├── data/             # Banco SQLite (criado ao rodar, fora do Git)
├── requirements.txt
└── .env.example
```

## Testes

```bash
pytest -v
```

## Roadmap

- [ ] **Temperatura via SNMP** — implementar `collect_temperature()` em
  `app/checker.py` com `pysnmp` (OID do sensor de cada fabricante;
  roteadores/switches/servidores costumam expor via comunidade somente leitura)
- [ ] Alerta de temperatura alta (limite configurável por equipamento)
- [ ] Notificações de alerta (e-mail, Telegram ou WhatsApp)
- [x] Uptime % por host (últimas 24h), perda de pacotes e jitter nos cards
- [ ] Estatísticas de 7/30 dias e relatório de disponibilidade
- [ ] Login de usuário e tela de configurações
- [ ] Dockerfile para rodar em qualquer servidor da empresa

---

Feito por **Silas Souza** · Técnico de TI · Rio de Janeiro
