// ============================================================
// Dashboard do Olho na Rede (visual holográfico estilo Jarvis)
// Busca a API a cada 10s e redesenha: resumo (KPIs), cards com
// estatísticas (uptime, perda, jitter...), sparklines, gráfico
// principal, alertas e o modal de detalhe de cada equipamento.
// ============================================================
let hostSelecionado = null;   // host mostrado no gráfico principal
let grafico = null;           // Chart.js do gráfico principal
let graficoModal = null;      // Chart.js do modal de detalhe
let hostsAtuais = [];         // última lista vinda da API

const CORES = {
  ciano: "#22d3ee", azul: "#38bdf8", verde: "#34d399",
  vermelho: "#fb4d6d", laranja: "#fb923c", magenta: "#e879f9",
  grade: "rgba(56,189,248,.09)", texto: "#93a9c4",
};

// Ícones SVG por tipo de equipamento (traço neon, sem emoji)
const ICONES = {
  roteador: '<svg viewBox="0 0 24 24"><rect x="3" y="14" width="18" height="6" rx="2"/><path d="M7 14V8M12 14V5M17 14V8"/><circle cx="7" cy="17" r=".6" fill="currentColor"/><circle cx="12" cy="17" r=".6" fill="currentColor"/><path d="M8.5 4.5a5 5 0 0 1 7 0"/></svg>',
  switch: '<svg viewBox="0 0 24 24"><rect x="2.5" y="9" width="19" height="7" rx="2"/><path d="M6 12.5h.01M10 12.5h.01M14 12.5h.01M18 12.5h.01" stroke-width="2.6"/><path d="M7 9V5.5M17 9V5.5M5 5.5h4M15 5.5h4"/></svg>',
  computador: '<svg viewBox="0 0 24 24"><rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M9 20.5h6M12 16.5v4"/><path d="M6.5 12.5l3-3 2.5 2.5 4-4.5"/></svg>',
  servidor: '<svg viewBox="0 0 24 24"><rect x="4" y="3.5" width="16" height="7" rx="2"/><rect x="4" y="13.5" width="16" height="7" rx="2"/><path d="M7.5 7h.01M7.5 17h.01" stroke-width="2.6"/><path d="M11 7h6M11 17h6"/></svg>',
  outro: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3"/><path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3"/></svg>',
};
const ROTULO_TIPO = { roteador: "Roteador", switch: "Switch", computador: "Computador", servidor: "Servidor", outro: "Outro" };

async function api(caminho, opcoes) {
  const resp = await fetch(caminho, opcoes);
  if (!resp.ok) throw new Error(`Erro ${resp.status} em ${caminho}`);
  return resp.status === 204 ? null : resp.json();
}

// ---------- Formatação ----------
const fmtMs = (v) => (v == null ? "—" : `${v.toFixed(1)} ms`);
const fmtPct = (v) => (v == null ? "—" : `${v.toFixed(1).replace(".", ",")}%`);

// Timestamps do SQLite vêm em UTC ("2026-12-21 22:00:00"); converte p/ Date local
function parseData(texto) {
  if (!texto) return null;
  return new Date(texto.replace(" ", "T") + "Z");
}
// "há 5 min", "há 2 h", "há 3 dias"...
function haQuantoTempo(texto) {
  const data = parseData(texto);
  if (!data) return "—";
  const seg = Math.max(0, (Date.now() - data.getTime()) / 1000);
  if (seg < 45) return "agora há pouco";
  if (seg < 3600) return `há ${Math.round(seg / 60)} min`;
  if (seg < 86400) return `há ${(seg / 3600).toFixed(1).replace(".", ",")} h`;
  return `há ${Math.round(seg / 86400)} dia(s)`;
}
function escapar(texto) {
  const div = document.createElement("div");
  div.textContent = texto ?? "";
  return div.innerHTML;
}

// ---------- Resumo geral (KPIs do topo) ----------
async function carregarResumo() {
  const r = await api("/api/summary");
  const kpis = [
    { rotulo: "Equipamentos", valor: r.total_hosts, detalhe: "monitorados agora", cor: CORES.ciano },
    { rotulo: "Online", valor: r.online, detalhe: r.aguardando ? `${r.aguardando} aguardando 1ª checagem` : "respondendo normalmente", cor: CORES.verde },
    { rotulo: "Offline", valor: r.offline, detalhe: r.offline ? "precisam de atenção" : "nenhum equipamento caído", cor: r.offline ? CORES.vermelho : CORES.verde },
    { rotulo: "Disponibilidade 24h", valor: fmtPct(r.uptime_pct_24h), detalhe: "checagens online no período", cor: CORES.azul },
    { rotulo: "Latência média", valor: r.avg_latency_ms == null ? "—" : `${r.avg_latency_ms.toFixed(1)}<small> ms</small>`, detalhe: "dos equipamentos online", cor: CORES.magenta },
    { rotulo: "Alertas em 24h", valor: r.alerts_24h, detalhe: "quedas e voltas registradas", cor: r.alerts_24h ? CORES.laranja : CORES.verde },
  ];
  document.getElementById("kpis").innerHTML = kpis.map((k, i) => `
    <div class="kpi vidro" style="--cor:${k.cor}; animation-delay:${i * 60}ms">
      <div class="rotulo">${k.rotulo}</div>
      <div class="valor">${k.valor}</div>
      <div class="detalhe">${k.detalhe}</div>
    </div>`).join("");

  // Status geral no cabeçalho
  const dot = document.getElementById("dot-geral");
  dot.className = "dot " + (r.total_hosts === 0 ? "" : r.offline ? "alerta" : "ok");
  document.getElementById("resumo").textContent = r.total_hosts
    ? `${r.online}/${r.total_hosts} hosts online`
    : "Nenhum host cadastrado ainda";
  document.getElementById("atualizado").textContent =
    "atualizado às " + new Date().toLocaleTimeString("pt-BR");
}

// ---------- Cards dos equipamentos ----------
function classeUptime(v) { return v == null ? "" : v >= 99 ? "bom" : v >= 95 ? "atencao" : "ruim"; }
function classePerda(v) { return v == null ? "" : v === 0 ? "bom" : v <= 2 ? "atencao" : "ruim"; }

function htmlCard(host, indice) {
  const status = host.online === null ? "aguardando" : host.online ? "online" : "offline";
  const rotuloStatus = { online: "Online", offline: "Offline", aguardando: "Aguardando" }[status];
  const latencia = host.latency_ms != null
    ? `${host.latency_ms.toFixed(1)}<small> ms</small>` : "—";
  const temperatura = host.temperature_c != null
    ? `<div><div class="temperatura">${host.temperature_c.toFixed(0)}<small> °C</small></div><div class="rotulo-numero">Temperatura</div></div>` : "";
  return `
  <article class="card vidro ${status} ${hostSelecionado?.id === host.id ? "selecionado" : ""}"
           data-host-id="${host.id}" style="animation-delay:${indice * 70}ms" title="Clique para ver o detalhe">
    <button class="remover" data-remover="${host.id}" title="Remover equipamento">✕</button>
    <div class="card-topo">
      <div class="icone-equip">${ICONES[host.device_type] || ICONES.outro}</div>
      <div>
        <div class="nome">${escapar(host.name)}</div>
        <div class="endereco">${escapar(host.address)} · ${ROTULO_TIPO[host.device_type] || host.device_type} · ${host.check_type.toUpperCase()}</div>
      </div>
      <span class="pill ${status}">${rotuloStatus}</span>
    </div>
    <div class="card-numeros">
      <div><div class="numero-grande">${latencia}</div><div class="rotulo-numero">Latência atual</div></div>
      ${temperatura}
    </div>
    <canvas class="sparkline" data-sparkline="${host.id}" width="560" height="76"></canvas>
    <div class="card-stats">
      <div class="stat"><div class="rotulo">Uptime 24h</div><div class="valor ${classeUptime(host.uptime_pct)}">${fmtPct(host.uptime_pct)}</div></div>
      <div class="stat"><div class="rotulo">Perda de pacotes</div><div class="valor ${classePerda(host.packet_loss_pct)}">${fmtPct(host.packet_loss_pct)}</div></div>
      <div class="stat"><div class="rotulo">Latência média</div><div class="valor">${fmtMs(host.latency_avg_ms)}</div></div>
      <div class="stat"><div class="rotulo">Mín / Máx</div><div class="valor">${host.latency_min_ms == null ? "—" : `${host.latency_min_ms.toFixed(0)} / ${host.latency_max_ms.toFixed(0)} ms`}</div></div>
      <div class="stat"><div class="rotulo">Jitter</div><div class="valor">${fmtMs(host.jitter_ms)}</div></div>
      <div class="stat"><div class="rotulo">Última checagem</div><div class="valor">${haQuantoTempo(host.checked_at)}</div></div>
      <div class="stat"><div class="rotulo">Última queda</div><div class="valor ${host.last_down_at ? "atencao" : "bom"}">${host.last_down_at ? haQuantoTempo(host.last_down_at) : "nunca"}</div></div>
      <div class="stat"><div class="rotulo">Checagens 24h</div><div class="valor">${host.checks_total ?? "—"}</div></div>
      <div class="stat"><div class="rotulo">Temperatura</div><div class="valor">${host.temperature_c != null ? host.temperature_c.toFixed(0) + " °C" : "—"}</div></div>
    </div>
  </article>`;
}

// Mini gráfico de latência desenhado à mão no canvas do card (sem biblioteca)
function desenharSparkline(canvas, metricas, online) {
  const ctx = canvas.getContext("2d");
  const { width: w, height: h } = canvas;
  ctx.clearRect(0, 0, w, h);
  const pontos = metricas.map((m) => m.latency_ms);
  const validos = pontos.filter((v) => v != null);
  if (validos.length < 2) return;
  const min = Math.min(...validos), max = Math.max(...validos);
  const faixa = Math.max(max - min, 1);
  const x = (i) => (i / (pontos.length - 1)) * (w - 8) + 4;
  const y = (v) => h - 8 - ((v - min) / faixa) * (h - 18);
  const cor = online ? CORES.ciano : CORES.vermelho;
  // Preenchimento com gradiente sob a linha
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, online ? "rgba(34,211,238,.35)" : "rgba(251,77,109,.3)");
  grad.addColorStop(1, "rgba(34,211,238,0)");
  ctx.beginPath();
  let comecou = false, primeiroX = x(0), ultimoX = x(0);
  pontos.forEach((v, i) => {
    if (v == null) { comecou = false; return; }
    if (!comecou) { ctx.moveTo(x(i), y(v)); comecou = true; if (primeiroX === x(0)) primeiroX = x(i); }
    else ctx.lineTo(x(i), y(v));
    ultimoX = x(i);
  });
  ctx.strokeStyle = cor; ctx.lineWidth = 2.4;
  ctx.shadowColor = cor; ctx.shadowBlur = 7;
  ctx.stroke();
  ctx.shadowBlur = 0;
  ctx.lineTo(ultimoX, h); ctx.lineTo(primeiroX, h); ctx.closePath();
  ctx.fillStyle = grad; ctx.fill();
}

async function carregarHosts() {
  hostsAtuais = await api("/api/hosts");
  const cards = document.getElementById("cards");
  if (!hostsAtuais.length) {
    cards.innerHTML = '<div class="vazio vidro">Nenhum equipamento cadastrado ainda.<br>Adicione o primeiro no formulário acima — ex.: o roteador da empresa pelo IP dele.</div>';
    return;
  }
  if (!hostSelecionado) hostSelecionado = hostsAtuais[0];
  cards.innerHTML = hostsAtuais.map(htmlCard).join("");

  // Clique no card: seleciona no gráfico principal e abre o detalhe
  cards.querySelectorAll(".card").forEach((card) => {
    card.onclick = () => {
      const host = hostsAtuais.find((h) => h.id === Number(card.dataset.hostId));
      hostSelecionado = host;
      carregarGrafico();
      cards.querySelectorAll(".card").forEach((c) => c.classList.toggle("selecionado", c === card));
      abrirDetalhe(host.id);
    };
  });
  cards.querySelectorAll("[data-remover]").forEach((botao) => {
    botao.onclick = async (e) => {
      e.stopPropagation();
      await api(`/api/hosts/${botao.dataset.remover}`, { method: "DELETE" });
      if (hostSelecionado?.id === Number(botao.dataset.remover)) hostSelecionado = null;
      atualizar();
    };
  });
  // Sparklines: histórico curto de cada host
  for (const host of hostsAtuais) {
    const canvas = cards.querySelector(`[data-sparkline="${host.id}"]`);
    if (!canvas) continue;
    api(`/api/metrics?host_id=${host.id}&limit=40`)
      .then((m) => desenharSparkline(canvas, m, host.online))
      .catch(() => {});
  }
}

// ---------- Gráficos Chart.js (neon com gradiente) ----------
function dadosGrafico(metricas) {
  return {
    labels: metricas.map((m) => {
      const d = parseData(m.checked_at);
      return d ? d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "";
    }),
    datasets: [{
      label: "Latência (ms)",
      data: metricas.map((m) => m.latency_ms),
      borderColor: CORES.ciano, borderWidth: 2.4, pointRadius: 0, pointHoverRadius: 4,
      pointBackgroundColor: CORES.ciano, tension: 0.35, fill: true, spanGaps: false, yAxisID: "y",
      backgroundColor: (c) => {
        const { ctx, chartArea } = c.chart;
        if (!chartArea) return "rgba(34,211,238,.15)";
        const g = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
        g.addColorStop(0, "rgba(34,211,238,.38)");
        g.addColorStop(1, "rgba(34,211,238,0)");
        return g;
      },
    }, {
      label: "Temperatura (°C)",
      data: metricas.map((m) => m.temperature_c),
      borderColor: CORES.laranja, borderWidth: 2.2, pointRadius: 0, pointHoverRadius: 4,
      pointBackgroundColor: CORES.laranja, tension: 0.35, fill: true, spanGaps: true, yAxisID: "y1",
      backgroundColor: (c) => {
        const { ctx, chartArea } = c.chart;
        if (!chartArea) return "rgba(251,146,60,.12)";
        const g = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
        g.addColorStop(0, "rgba(251,146,60,.30)");
        g.addColorStop(1, "rgba(251,146,60,0)");
        return g;
      },
    }],
  };
}

function opcoesGrafico() {
  return {
    responsive: true, maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    scales: {
      x: { ticks: { color: CORES.texto, maxTicksLimit: 9, font: { size: 11 } }, grid: { color: CORES.grade } },
      y: { beginAtZero: true, ticks: { color: CORES.ciano, callback: (v) => v + " ms" }, grid: { color: CORES.grade } },
      y1: { position: "right", ticks: { color: CORES.laranja, callback: (v) => v + " °C" }, grid: { drawOnChartArea: false } },
    },
    plugins: {
      legend: { labels: { color: "#cfe6ff", usePointStyle: true, pointStyle: "line", font: { size: 12.5 } } },
      tooltip: {
        backgroundColor: "rgba(7,18,36,.94)", borderColor: "rgba(56,189,248,.45)", borderWidth: 1,
        titleColor: "#fff", bodyColor: "#cfe6ff", padding: 12, cornerRadius: 10,
      },
    },
  };
}

async function carregarGrafico() {
  if (!hostSelecionado) return;
  document.getElementById("grafico-titulo").textContent = hostSelecionado.name;
  const metricas = await api(`/api/metrics?host_id=${hostSelecionado.id}&limit=90`);
  if (grafico) { grafico.data = dadosGrafico(metricas); grafico.update(); return; }
  grafico = new Chart(document.getElementById("grafico"), {
    type: "line", data: dadosGrafico(metricas), options: opcoesGrafico(),
  });
}

// ---------- Alertas recentes ----------
function htmlAlerta(alerta) {
  const data = parseData(alerta.created_at);
  const hora = data ? data.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : alerta.created_at;
  return `<li class="${alerta.kind}"><time>${hora}</time><span class="${alerta.kind}">${escapar(alerta.message)}</span></li>`;
}

async function carregarAlertas() {
  const alertas = await api("/api/alerts?limit=20");
  document.getElementById("alertas").innerHTML = alertas.length
    ? alertas.map(htmlAlerta).join("")
    : '<li class="sem-alerta">Nenhum alerta ainda — rede tranquila por aqui.</li>';
}

// ---------- Modal de detalhe do equipamento ----------
async function abrirDetalhe(hostId) {
  const [detalhe, metricas] = await Promise.all([
    api(`/api/hosts/${hostId}`),
    api(`/api/metrics?host_id=${hostId}&limit=180`),
  ]);
  const status = detalhe.online === null ? "aguardando" : detalhe.online ? "online" : "offline";
  const stats = [
    ["Status", { online: "Online", offline: "Offline", aguardando: "Aguardando" }[status]],
    ["Uptime 24h", fmtPct(detalhe.uptime_pct)],
    ["Perda de pacotes", fmtPct(detalhe.packet_loss_pct)],
    ["Latência atual", fmtMs(detalhe.latency_ms)],
    ["Latência média", fmtMs(detalhe.latency_avg_ms)],
    ["Mín / Máx", detalhe.latency_min_ms == null ? "—" : `${detalhe.latency_min_ms.toFixed(1)} / ${detalhe.latency_max_ms.toFixed(1)} ms`],
    ["Jitter", fmtMs(detalhe.jitter_ms)],
    ["Temperatura", detalhe.temperature_c != null ? `${detalhe.temperature_c.toFixed(0)} °C` : "—"],
    ["Última checagem", haQuantoTempo(detalhe.checked_at)],
    ["Última queda", detalhe.last_down_at ? haQuantoTempo(detalhe.last_down_at) : "nunca"],
    ["Checagens (24h)", detalhe.checks_total ?? "—"],
    ["Tipo de checagem", detalhe.check_type.toUpperCase()],
  ];
  document.getElementById("modal-conteudo").innerHTML = `
    <div class="modal-topo">
      <div class="icone-equip">${ICONES[detalhe.device_type] || ICONES.outro}</div>
      <div>
        <h3 id="modal-titulo">${escapar(detalhe.name)}</h3>
        <div class="endereco" style="color:var(--texto-2);font-family:var(--fonte-mono);font-size:13px">
          ${escapar(detalhe.address)} · ${ROTULO_TIPO[detalhe.device_type] || detalhe.device_type}
        </div>
      </div>
      <span class="pill ${status}" style="margin-left:auto">${{ online: "Online", offline: "Offline", aguardando: "Aguardando" }[status]}</span>
    </div>
    <div class="modal-stats">
      ${stats.map(([rotulo, valor]) => `<div class="stat"><div class="rotulo">${rotulo}</div><div class="valor">${valor}</div></div>`).join("")}
    </div>
    <h4>Histórico de latência e temperatura</h4>
    <div class="modal-grafico"><canvas id="grafico-modal"></canvas></div>
    <h4>Alertas deste equipamento</h4>
    <ul class="alertas" style="max-height:none">
      ${detalhe.alerts.length ? detalhe.alerts.map(htmlAlerta).join("") : '<li class="sem-alerta">Nenhum alerta registrado para este equipamento.</li>'}
    </ul>`;
  document.getElementById("modal").hidden = false;
  if (graficoModal) graficoModal.destroy();
  graficoModal = new Chart(document.getElementById("grafico-modal"), {
    type: "line", data: dadosGrafico(metricas), options: opcoesGrafico(),
  });
}

function fecharModal() {
  document.getElementById("modal").hidden = true;
  if (graficoModal) { graficoModal.destroy(); graficoModal = null; }
}
document.querySelectorAll("[data-fechar]").forEach((el) => (el.onclick = fecharModal));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") fecharModal(); });

// ---------- Formulário e atualização automática ----------
document.getElementById("form-host").onsubmit = async (e) => {
  e.preventDefault();
  const dados = Object.fromEntries(new FormData(e.target));
  await api("/api/hosts", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dados),
  });
  e.target.reset();
  atualizar();
};

// Relógio do cabeçalho (1s)
setInterval(() => {
  document.getElementById("relogio").textContent = new Date().toLocaleTimeString("pt-BR");
}, 1000);

async function atualizar() {
  try {
    await carregarResumo();
    await carregarHosts();
    await carregarGrafico();
    await carregarAlertas();
  } catch (e) { console.error(e); }
}

atualizar();
setInterval(atualizar, 10000);
