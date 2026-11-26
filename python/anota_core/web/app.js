"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
const money = (cents) => (Number(cents || 0) / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const count = (value) => Number(value || 0).toLocaleString("pt-BR");

const onlyDigits = (value) => String(value || "").replace(/\D/g, "");

function formatDocument(value) {
  const d = onlyDigits(value);
  if (d.length === 11) return `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6, 9)}-${d.slice(9)}`;
  if (d.length === 14) return `${d.slice(0, 2)}.${d.slice(2, 5)}.${d.slice(5, 8)}/${d.slice(8, 12)}-${d.slice(12)}`;
  return String(value || "");
}

function formatPhone(value) {
  const d = onlyDigits(value);
  if (d.length === 13 && d.startsWith("55")) {
    return `+55 (${d.slice(2, 4)}) ${d.slice(4, 9)}-${d.slice(9)}`;
  }
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return String(value || "");
}

function publicEmail(value) {
  const email = String(value || "").trim();
  if (!email) return "";
  const local = email.split("@")[0];
  if (local && /^x+$/i.test(local)) return "";
  return email;
}

function payerLabel(tx) {
  if (!tx) return "";
  if (tx.payer_name) return tx.payer_name;
  if (tx.payer_document) {
    const kind = tx.payer_document_type || (onlyDigits(tx.payer_document).length === 14 ? "CNPJ" : "CPF");
    return `${kind} ${formatDocument(tx.payer_document)}`;
  }
  return publicEmail(tx.payer_email);
}

const STATUS = {
  draft: ["Rascunho", "muted"],
  quoted: ["Orçado", "info"],
  awaiting_payment: ["Aguardando pagamento", "warn"],
  paid_confirmed: ["Pago", "ok"],
  dispatched: ["Aceito", "info"],
  in_production: ["Em preparo", "warn"],
  ready: ["Pronto", "ok"],
  out_for_delivery: ["Saiu para entrega", "info"],
  delivered: ["Entregue", "muted"],
  picked_up: ["Retirado", "muted"],
  canceled: ["Cancelado", "bad"],
  refunded: ["Estornado", "bad"],
};
const OUTBOX = {
  queued: ["Não respondida", "warn"],
  inserting: ["Preparando", "info"],
  inserted: ["No campo", "info"],
  sent: ["Enviada", "ok"],
  blocked: ["Bloqueada", "bad"],
  canceled: ["Descartada", "muted"],
  expired: ["Expirada", "muted"],
};
const THEME = { pedido: "Pedido", pagamento: "Pagamento", producao: "Produção", entrega: "Entrega", suporte: "Suporte", posvenda: "Pós-venda" };
const CHANNEL = { whatsapp: "WhatsApp", panel: "Painel", qr: "QR Code", phone: "Telefone" };
const ACTOR = { human: "Humano", agent: "Agente", provider: "Mercado Pago", system: "Sistema" };
const MODE = { manual: "Manual", mercadopago: "Mercado Pago" };
const CHARGE = {
  pending: ["Pendente", "warn"],
  approved: ["Pago", "ok"],
  rejected: ["Recusado", "bad"],
  expired: ["Expirado", "muted"],
  canceled: ["Cancelado", "muted"],
  refunded: ["Estornado", "bad"],
};
const MP = {
  approved: ["Aprovado", "ok"],
  pending: ["Pendente", "warn"],
  in_process: ["Processando", "info"],
  authorized: ["Autorizado", "info"],
  rejected: ["Recusado", "bad"],
  cancelled: ["Cancelado", "muted"],
  canceled: ["Cancelado", "muted"],
  refunded: ["Estornado", "muted"],
  charged_back: ["Contestado", "bad"],
};
const ACTION = {
  quoted: "Orçar",
  awaiting_payment: "Solicitar pagamento",
  dispatched: "Aceitar",
  in_production: "Iniciar preparo",
  ready: "Marcar pronto",
  out_for_delivery: "Despachar",
  delivered: "Marcar entregue",
  picked_up: "Marcar retirado",
  canceled: "Cancelar",
  refunded: "Estornar",
};
const FILTERS = [
  { id: "all", label: "Todos" },
  { id: "open", label: "Em andamento" },
  { id: "awaiting_payment", label: "Aguardando pagamento" },
  { id: "production", label: "Em preparo" },
  { id: "ready", label: "Prontos" },
  { id: "delivery", label: "Em entrega" },
  { id: "done", label: "Finalizados" },
];

const THEMES = [
  { id: "grafite", name: "Grafite", description: "Escuro neutro, foco em operação.", heading: "Segoe UI Semibold", body: "Segoe UI" },
  { id: "papel", name: "Papel", description: "Claro e quente, leitura editorial.", heading: "Georgia", body: "Segoe UI" },
  { id: "neon", name: "Néon", description: "Escuro contrastado, grade técnica.", heading: "Bahnschrift", body: "Segoe UI" },
  { id: "salvia", name: "Sálvia", description: "Claro natural, cantos suaves.", heading: "Palatino", body: "Segoe UI" },
  { id: "terminal", name: "Terminal", description: "Verde fosforescente, monoespaçado.", heading: "Cascadia Mono", body: "Cascadia Mono" },
  { id: "ceu", name: "Céu", description: "Claro arejado, gradientes suaves.", heading: "Trebuchet MS", body: "Segoe UI" },
];

const VIEW_META = {
  overview: ["Visão geral", "Pedidos, pagamentos e mensagens em um só lugar."],
  orders: ["Pedidos", "Acompanhe e avance cada pedido."],
  kitchen: ["Cozinha", "Produção em tempo real, por etapa."],
  messages: ["Mensagens", "O sistema prepara; o envio é manual no WhatsApp."],
  menu: ["Cardápio", "Categorias, itens e setores de produção."],
  payments: ["Pagamentos", "Manual com declaração do administrador ou Mercado Pago."],
  mp: ["Mercado Pago", "Transações Pix da conta, independentes dos pedidos."],
  settings: ["Ajustes", "Operação local, dados e demonstração."],
};

const ICONS = {
  overview: '<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="5" rx="2"/><rect x="13" y="10" width="8" height="11" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/>',
  orders: '<path d="M7 3h10a2 2 0 0 1 2 2v16l-4-2-3 2-3-2-4 2V5a2 2 0 0 1 2-2Z"/><path d="M9 8h6M9 12h6"/>',
  kitchen: '<path d="M4 20h16"/><path d="M6 20V9a6 6 0 0 1 12 0v11"/><path d="M9 20v-6M15 20v-6"/>',
  messages: '<path d="M4 5h16v11H8l-4 4V5Z"/>',
  menu: '<path d="M4 5h16M4 12h16M4 19h10"/>',
  payments: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18"/>',
  settings: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
  inbox: '<path d="M4 13l2-7h12l2 7"/><path d="M4 13v6h16v-6"/><path d="M9 13h6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  check: '<path d="M5 12l4 4 10-10"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5h10"/>',
  send: '<path d="M4 12l16-8-6 16-2-6-8-2Z"/>',
  money: '<rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
};

function icon(name, size = 18) {
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}

function badge(status, kind = "order") {
  const map = kind === "outbox" ? OUTBOX : kind === "charge" ? CHARGE : kind === "mp" ? MP : STATUS;
  const [label, tone] = map[status] || [status, "muted"];
  return `<span class="badge b-${tone}">${esc(label)}</span>`;
}

function relative(ms) {
  if (!ms) return "—";
  const diff = Date.now() - Number(ms);
  if (diff < 45_000) return "agora";
  const minutes = Math.round(diff / 60_000);
  if (minutes < 60) return `há ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `há ${hours} h`;
  const days = Math.round(hours / 24);
  return `há ${days} d`;
}

function minutesSince(ms) {
  return Math.max(0, Math.round((Date.now() - Number(ms)) / 60_000));
}

const state = {
  data: null,
  view: location.hash.replace("#/", "") || "overview",
  filter: "all",
  msgTab: "all",
  selected: null,
  lastLoaded: 0,
  error: null,
  mpDays: 30,
  mpData: null,
  mpFilter: "all",
  mpQuery: "",
  notifications: [],
  notifKnown: new Set(),
  notifOpen: false,
  notifInit: false,
  pixModalShown: new Set(),
  pixCopy: "",
};

function viewFromHash() {
  const value = location.hash.replace("#/", "");
  return VIEW_META[value] ? value : "overview";
}

async function api(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || "Falha na operação");
  return payload;
}

async function load(first = false) {
  try {
    const response = await fetch("/api/app", { cache: "no-store" });
    if (!response.ok) throw new Error("Não foi possível carregar os dados");
    state.data = await response.json();
    state.lastLoaded = Date.now();
    state.error = null;
    if (state.selected && !state.data.orders.some((order) => order.id === state.selected)) {
      state.selected = null;
    }
    render();
  } catch (error) {
    state.error = String(error.message || error);
    render();
    if (!first) toast(state.error, "bad");
  }
}

function toast(message, kind = "ok") {
  const node = document.createElement("div");
  node.className = `toast ${kind}`;
  node.textContent = message;
  $("#toasts").appendChild(node);
  setTimeout(() => node.remove(), 4200);
}

/* ── render ─────────────────────────────────────────────────────────────── */

function render() {
  if (!state.data) return;
  const data = state.data;
  const [title, subtitle] = VIEW_META[state.view] || VIEW_META.overview;
  $("#page-title").textContent = title;
  $("#page-sub").textContent = subtitle;
  $("#sb-version").textContent = `v${data.version}`;

  $$(".nav a").forEach((link) => link.classList.toggle("active", link.dataset.nav === state.view));

  const openOrders = data.orders.filter((order) => !["delivered", "picked_up", "canceled", "refunded"].includes(order.status));
  const kitchenOrders = data.orders.filter((order) => ["paid_confirmed", "dispatched", "in_production", "ready"].includes(order.status));
  $("#nav-orders").textContent = openOrders.length ? String(openOrders.length) : "";
  $("#nav-kitchen").textContent = kitchenOrders.length ? String(kitchenOrders.length) : "";
  $("#nav-messages").textContent = data.metrics.unanswered ? String(data.metrics.unanswered) : "";
  $("#nav-mp").style.display = data.mp.configured || data.mp.source !== "empty" ? "" : "none";
  $("#demo-btn").textContent = data.orders.length ? "Recriar demonstração" : "Criar demonstração";

  const views = { overview, orders, kitchen, messages, menu, payments, mp, settings };
  $("#view").innerHTML = (views[state.view] || overview)(data);
  renderDrawer();
  if (state.view === "mp") applyMpFilter();
}

function kpi(label, value, sub, iconName) {
  return `<div class="card kpi">
    <div class="kpi-top"><span class="kpi-label">${esc(label)}</span><span class="kpi-icon">${icon(iconName, 16)}</span></div>
    <div class="kpi-value">${value}</div>
    <div class="kpi-sub">${sub}</div>
  </div>`;
}

function overview(data) {
  const m = data.metrics;
  const active = data.orders
    .filter((order) => !["delivered", "picked_up", "canceled", "refunded"].includes(order.status))
    .slice(0, 6);
  const hot = data.pipeline.filter((step) => step.count > 0).sort((a, b) => b.count - a.count)[0];

  return `
  <div class="grid kpis">
    ${kpi("Pedidos hoje", count(m.today_orders), `Faturamento ${money(m.today_revenue_cents)}`, "orders")}
    ${kpi("Em preparo", count(m.in_production), "Na cozinha agora", "kitchen")}
    ${kpi("Aguardando pagamento", count(m.awaiting_payment), `${money(m.awaiting_value_cents)} pendentes`, "money")}
    ${kpi("Fila de mensagens", count(m.unanswered), m.oldest_unanswered_at ? `Mais antiga ${relative(m.oldest_unanswered_at)}` : "Tudo em dia", "inbox")}
  </div>

  <div class="card" style="margin-bottom:16px">
    <div class="card-head"><h3>Fluxo do pedido</h3><span class="hint">${hot ? `Maior fila: ${esc(hot.label)}` : "Sem pedidos ativos"}</span></div>
    <div class="pipeline">
      ${data.pipeline.map((step) => `<div class="step ${hot && step.status === hot.status ? "hot" : ""}"><b>${step.count}</b><span>${esc(step.label)}</span></div>`).join("")}
    </div>
  </div>

  <div class="grid two">
    <div class="card">
      <div class="card-head"><h3>Em andamento</h3><a class="btn sm ghost" href="#/orders">Ver todos</a></div>
      <div class="card-body tight">
        ${active.length ? `<table class="table"><thead><tr><th>Pedido</th><th>Cliente</th><th>Status</th><th>Total</th><th>Tempo</th></tr></thead><tbody>
          ${active.map((order) => `<tr data-action="open-order" data-id="${order.id}">
            <td data-label="Pedido" class="strong">#${order.number}</td>
            <td data-label="Cliente">${esc(order.customer)}</td>
            <td data-label="Status">${badge(order.status)}</td>
            <td data-label="Total" class="num">${money(order.total_cents)}</td>
            <td data-label="Tempo" class="muted-2 nowrap">${relative(order.created_at)}</td>
          </tr>`).join("")}
        </tbody></table>` : `<div class="empty"><strong>Nada em andamento</strong>Os novos pedidos aparecem aqui.</div>`}
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h3>Atividade</h3></div>
      <div class="card-body">
        ${data.activity.length ? `<div class="timeline">${data.activity.map((entry) => `
          <div class="tl">
            <span class="tl-dot"></span>
            <div><div class="tl-title">${esc(entry.title)}</div><div class="tl-time">${esc(entry.detail)} · ${relative(entry.at)}</div></div>
          </div>`).join("")}</div>` : `<div class="empty">Sem atividade.</div>`}
      </div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Mensagens por tema</h3><a class="btn sm ghost" href="#/messages">Abrir fila</a></div>
    <div class="card-body">
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px">
        ${data.themes.map((theme) => `<div class="step ${theme.unanswered ? "hot" : ""}">
          <b>${theme.unanswered}</b><span>${esc(theme.label)}</span>
        </div>`).join("")}
      </div>
    </div>
  </div>`;
}

function filterOrders(orders, filter) {
  switch (filter) {
    case "open": return orders.filter((o) => !["delivered", "picked_up", "canceled", "refunded"].includes(o.status));
    case "production": return orders.filter((o) => ["dispatched", "in_production"].includes(o.status));
    case "delivery": return orders.filter((o) => o.status === "out_for_delivery");
    case "done": return orders.filter((o) => ["delivered", "picked_up", "canceled", "refunded"].includes(o.status));
    case "all": return orders;
    default: return orders.filter((o) => o.status === filter);
  }
}

function orders(data) {
  const list = filterOrders(data.orders, state.filter);
  return `
  <div class="page-head"><div><h2>Pedidos</h2><p>${list.length} de ${data.orders.length} pedidos</p></div></div>
  <div class="toolbar">
    ${FILTERS.map((filter) => `<button class="chip ${state.filter === filter.id ? "active" : ""}" data-action="filter" data-filter="${filter.id}">${filter.label}</button>`).join("")}
  </div>
  <div class="card">
    <table class="table">
      <thead><tr><th>Pedido</th><th>Cliente</th><th>Canal</th><th>Itens</th><th>Total</th><th>Status</th><th>Tempo</th></tr></thead>
      <tbody>
        ${list.length ? list.map((order) => `<tr data-action="open-order" data-id="${order.id}">
          <td data-label="Pedido" class="strong">#${order.number}</td>
          <td data-label="Cliente">${esc(order.customer)}</td>
          <td data-label="Canal" class="muted">${CHANNEL[order.channel] || order.channel}</td>
          <td data-label="Itens" class="muted">${order.items.length}</td>
          <td data-label="Total" class="num">${money(order.total_cents)}</td>
          <td data-label="Status">${badge(order.status)}</td>
          <td data-label="Tempo" class="muted-2 nowrap">${relative(order.created_at)}</td>
        </tr>`).join("") : `<tr><td colspan="7"><div class="empty"><strong>Nenhum pedido neste filtro</strong>Troque o filtro ou crie a demonstração.</div></td></tr>`}
      </tbody>
    </table>
  </div>`;
}

function ticket(order, action) {
  const elapsed = minutesSince(order.created_at);
  const late = elapsed > 35;
  return `<div class="ticket">
    <div class="ticket-top"><strong>#${order.number}</strong><span class="timer ${late ? "late" : ""}">${elapsed} min</span></div>
    <div class="muted" style="font-size:12px">${esc(order.customer)}</div>
    <div class="ticket-items">
      ${order.items.map((item) => `<div>${item.qty}× ${esc(item.name)}${item.notes ? ` · <span class="muted-2">${esc(item.notes)}</span>` : ""}</div>`).join("")}
    </div>
    <div class="ticket-foot">
      <span class="total">${money(order.total_cents)}</span>
      <button class="btn sm primary" data-action="transition" data-id="${order.id}" data-to="${action.to}">${action.label}</button>
    </div>
  </div>`;
}

function kitchen(data) {
  const columns = [
    { title: "Aguardando aceite", statuses: ["paid_confirmed"], action: () => ({ to: "dispatched", label: "Aceitar" }) },
    { title: "Em preparo", statuses: ["dispatched", "in_production"], action: (order) => (order.status === "dispatched" ? { to: "in_production", label: "Iniciar" } : { to: "ready", label: "Pronto" }) },
    { title: "Pronto", statuses: ["ready"], action: () => ({ to: "out_for_delivery", label: "Despachar" }) },
    { title: "Em entrega", statuses: ["out_for_delivery"], action: () => ({ to: "delivered", label: "Entregue" }) },
  ];

  return `
  <div class="page-head"><div><h2>Cozinha</h2><p>Arraste o fluxo pelas etapas; cada ação grava o evento.</p></div></div>
  <div class="board">
    ${columns.map((column) => {
      const list = data.orders.filter((order) => column.statuses.includes(order.status));
      return `<div class="column">
        <div class="column-head"><h3>${column.title}</h3><span class="count">${list.length}</span></div>
        <div class="column-body">
          ${list.length ? list.map((order) => ticket(order, column.action(order))).join("") : `<div class="empty" style="padding:18px 6px">Nada aqui.</div>`}
        </div>
      </div>`;
    }).join("")}
  </div>`;
}

function messages(data) {
  const counts = {};
  data.outbox.forEach((message) => {
    if (message.status === "queued" || message.status === "blocked") {
      counts[message.theme] = (counts[message.theme] || 0) + 1;
    }
  });
  const list = state.msgTab === "all" ? data.outbox : data.outbox.filter((message) => message.theme === state.msgTab);

  return `
  <div class="page-head"><div><h2>Mensagens</h2><p>${data.metrics.unanswered} não respondida(s) em ${data.themes.length} temas.</p></div></div>
  <div class="note"><span>${icon("messages", 18)}</span><div>O sistema prepara e copia a mensagem. O envio acontece no WhatsApp, por você. Nada é enviado automaticamente.</div></div>
  <div class="tabs">
    <button class="chip ${state.msgTab === "all" ? "active" : ""}" data-action="msg-tab" data-tab="all">Todas</button>
    ${data.themes.map((theme) => `<button class="chip ${state.msgTab === theme.slug ? "active" : ""}" data-action="msg-tab" data-tab="${theme.slug}">${esc(theme.label)}${counts[theme.slug] ? ` · ${counts[theme.slug]}` : ""}</button>`).join("")}
  </div>
  <div class="msg-list">
    ${list.length ? list.map((message) => {
      const terminal = ["sent", "canceled", "expired"].includes(message.status);
      return `<div class="msg">
        <div class="msg-top">
          <span class="badge b-info">${esc(message.theme_label)}</span>
          ${badge(message.status, "outbox")}
          <strong style="font-size:13px">${esc(message.customer)}</strong>
          ${message.order_number ? `<span class="muted-2" style="font-size:12px">· pedido #${message.order_number}</span>` : ""}
          <span class="msg-meta">${relative(message.created_at)}</span>
        </div>
        <div class="msg-body">${esc(message.body)}</div>
        ${terminal ? "" : `<div class="msg-actions">
          ${message.status === "inserted"
            ? `<button class="btn sm primary" data-action="sent" data-id="${message.id}">${icon("check", 14)} Marcar enviada</button>`
            : `<button class="btn sm" data-action="prepare" data-id="${message.id}">${icon("copy", 14)} Preparar e copiar</button>`}
          <button class="btn sm danger" data-action="cancel-msg" data-id="${message.id}">Descartar</button>
        </div>`}
      </div>`;
    }).join("") : `<div class="card"><div class="empty"><strong>Nenhuma mensagem neste tema</strong>A fila está limpa.</div></div>`}
  </div>`;
}

function menu(data) {
  const total = data.catalog.reduce((sum, category) => sum + category.items.length, 0);
  return `
  <div class="page-head"><div><h2>Cardápio</h2><p>${data.catalog.length} categorias · ${total} itens</p></div></div>
  <div class="note"><span>${icon("menu", 18)}</span><div>Cadastro em leitura nesta versão. Edição e importação assistida entram na próxima etapa.</div></div>
  <div class="cat-grid">
    ${data.catalog.length ? data.catalog.map((category) => `<div class="cat">
      <div class="cat-head"><h3>${esc(category.name)}</h3><span class="muted-2" style="font-size:11.5px">${category.items.length} itens</span></div>
      <div class="cat-items">
        ${category.items.map((item) => `<div class="cat-item">
          <div><div class="name">${esc(item.name)}</div><div class="desc">${esc(item.description || "")}${item.station ? ` · ${esc(item.station)}` : ""}</div></div>
          <div class="price">${money(item.price_cents)}</div>
        </div>`).join("")}
      </div>
    </div>`).join("") : `<div class="card"><div class="empty"><strong>Cardápio vazio</strong>Crie a demonstração para ver o catálogo.</div></div>`}
  </div>`;
}

function payments(data) {
  const policy = data.payments.policy;
  const manual = policy.mode === "manual";
  return `
  <div class="page-head"><div><h2>Pagamentos</h2><p>Escolha como o pagamento é confirmado.</p></div></div>
  <div class="grid two-even">
    <div class="card">
      <div class="card-head"><h3>Modo de confirmação</h3><span class="hint">${MODE[policy.mode]}</span></div>
      <div class="card-body">
        <div class="grid" style="gap:10px">
          <div class="choice ${manual ? "active" : ""}" data-action="set-mode" data-mode="manual" role="button" tabindex="0">
            <strong>Manual</strong>
            <span>O administrador declara o pagamento e a LLM registra a declaração. Sem taxa por transação.</span>
          </div>
          <div class="choice ${!manual ? "active" : ""}" data-action="set-mode" data-mode="mercadopago" role="button" tabindex="0">
            <strong>Mercado Pago</strong>
            <span>Confirmação automática por Pix, 0,99% por transação. Declaração do administrador desabilitada.</span>
          </div>
        </div>

        <div class="field" style="margin-top:16px">
          <label class="switch">
            <input type="checkbox" id="allow-decl" ${policy.allow_admin_declaration ? "checked" : ""} ${manual ? "" : "disabled"}>
            <span class="track"></span>
            <span>Permitir declaração do administrador</span>
          </label>
          <div class="help">${manual ? "A LLM pode reconhecer a declaração do administrador como evidência." : "Desabilitado automaticamente no Mercado Pago."}</div>
        </div>

        <div class="field" style="margin-top:14px">
          <label>Administradores (um por linha)</label>
          <textarea class="textarea" id="admins">${esc(policy.admin_ids.join("\n"))}</textarea>
          <div class="help">Apenas estes nomes podem declarar pagamento.</div>
        </div>

        <div class="row" style="margin-top:12px">
          <button class="btn primary" data-action="save-policy">Salvar política</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h3>Mercado Pago</h3><span class="hint">${policy.mp_configured ? `token •••• ${esc(policy.mp_hint || "")}` : "não configurado"}</span></div>
      <div class="card-body">
        <div class="field">
          <label>Access Token</label>
          <input class="input" id="mp-token" type="password" placeholder="${policy.mp_configured ? "Informe um novo token para substituir" : "APP_USR-..."}" autocomplete="off">
          <div class="help">Fica cifrado neste computador e nunca é devolvido pela interface.</div>
        </div>
        <div class="row" style="margin-top:12px">
          <button class="btn" data-action="save-mp">Salvar token</button>
        </div>
        <div class="note" style="margin-top:16px;margin-bottom:0"><span>${icon("money", 18)}</span><div>Pix online no Mercado Pago: 0,99% por transação, com confirmação automática por consulta periódica. Sem webhook e sem porta pública.</div></div>
      </div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Cobranças recentes</h3><span class="hint">${data.payments.charges.length}</span></div>
    <table class="table">
      <thead><tr><th>ID</th><th>Status</th><th>Valor</th><th>Criada</th><th></th></tr></thead>
      <tbody>
        ${data.payments.charges.length ? data.payments.charges.map((charge) => `<tr>
          <td data-label="ID" class="mono">${esc(charge.id.slice(0, 12))}</td>
          <td data-label="Status">${badge(charge.status, "charge")}</td>
          <td data-label="Valor" class="num">${money(charge.amount_cents)}</td>
          <td data-label="Criada" class="muted-2">${relative(charge.created_at)}</td>
          <td data-label=""><button class="btn sm" data-action="refresh-charge" data-id="${charge.id}">Conferir</button></td>
        </tr>`).join("") : `<tr><td colspan="5"><div class="empty">Nenhuma cobrança ainda. Gere uma a partir de um pedido aguardando pagamento.</div></td></tr>`}
      </tbody>
    </table>
  </div>`;
}

function mp(data) {
  const panel = state.mpData && state.mpData.period_days === state.mpDays ? state.mpData : data.mp;
  const configured = panel.configured;
  const source = panel.source;

  if (source === "empty") {
    return `
    <div class="page-head"><div><h2>Mercado Pago</h2><p>Transações Pix da conta, independentes dos pedidos.</p></div></div>
    <div class="card"><div class="empty">
      <strong>${configured ? "Nenhuma transação sincronizada" : "Mercado Pago não configurado"}</strong>
      ${configured
        ? "Sincronize para trazer as transações Pix da conta."
        : "Conecte a conta em Pagamentos para sincronizar as transações."}
      <div style="margin-top:14px">
        ${configured
          ? `<button class="btn primary" data-action="mp-sync">${icon("refresh", 14)} Sincronizar agora</button>`
          : `<a class="btn primary" href="#/payments">Configurar Mercado Pago</a>`}
      </div>
    </div></div>`;
  }

  const totals = panel.totals;
  const max = Math.max(1, ...panel.series.map((point) => point.gross_cents));
  const chart = panel.series.map((point) => `
    <div class="bar" title="${point.label}: ${money(point.gross_cents)} · ${point.count} transações">
      <i style="height:${Math.max(2, Math.round((100 * point.gross_cents) / max))}%"></i>
      <span>${point.label}</span>
    </div>`).join("");

  const statusChips = Object.entries(panel.by_status).map(([status, value]) => {
    const [label, tone] = MP[status] || [status, "muted"];
    return `<span class="chip"><span class="badge b-${tone}">${esc(label)}</span> ${value.count} · ${money(value.amount_cents)}</span>`;
  }).join("");

  const when = (ms) => (ms ? new Date(ms).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—");

  return `
  <div class="page-head">
    <div><h2>Mercado Pago</h2><p>Todas as transações Pix da conta, com ou sem pedido vinculado.</p></div>
    <div class="row">
      <span class="badge ${source === "mercadopago" ? "b-ok" : "b-warn"}">${source === "mercadopago" ? "Conectado" : "Demonstração"}</span>
      ${panel.demo ? `<button class="btn" data-action="mp-simulate">Simular Pix</button>` : ""}
      ${configured ? `<button class="btn" data-action="mp-sync">${icon("refresh", 14)} Sincronizar</button>` : `<button class="btn" data-action="mp-demo">Gerar exemplo</button>`}
    </div>
  </div>

  <div class="toolbar">
    ${[7, 30, 90].map((days) => `<button class="chip ${state.mpDays === days ? "active" : ""}" data-action="mp-period" data-days="${days}">${days} dias</button>`).join("")}
    <span class="hint muted-2" style="margin-left:6px">histórico local · ${panel.last_sync_at ? `sincronizado ${relative(panel.last_sync_at)}` : "nunca sincronizado"}</span>
  </div>

  ${panel.demo ? `<div class="note"><span>${icon("info", 18)}</span><div>Dados de demonstração — nenhuma transação real. Conecte o Mercado Pago em Pagamentos para sincronizar a conta.</div></div>` : ""}
  ${panel.last_error ? `<div class="note" style="border-color:color-mix(in srgb, var(--bad) 35%, var(--border));background:color-mix(in srgb, var(--bad) 8%, transparent)"><span>${icon("info", 18)}</span><div>Última sincronização falhou: ${esc(panel.last_error)}</div></div>` : ""}

  <div class="mp-kpis">
    ${kpi("Líquido recebido", money(totals.net_cents), `${panel.period_days} dias`, "money")}
    ${kpi("Bruto", money(totals.gross_cents), `${totals.count} transações`, "orders")}
    ${kpi("Taxas", money(totals.fee_cents), "0,99% por Pix", "money")}
    ${kpi("Ticket médio", money(totals.average_cents), "por transação", "orders")}
    ${kpi("Aprovação", `${totals.approval_rate}%`, `${totals.approved} aprovadas`, "check")}
    ${kpi("Sem vínculo", count(totals.unlinked), "transações sem pedido", "info")}
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Últimos 14 dias</h3><span class="hint">bruto por dia</span></div>
    <div class="card-body"><div class="chart">${chart}</div></div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Por status</h3><span class="hint">${panel.period_days} dias</span></div>
    <div class="card-body"><div class="chips">${statusChips || `<span class="muted-2">Sem transações no período.</span>`}</div></div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Transações da conta</h3><span class="hint">${panel.transactions.length} no período</span></div>
    <div class="card-body" style="padding-bottom:0">
      <div class="toolbar" style="margin-bottom:6px">
        <button class="chip ${state.mpFilter === "all" ? "active" : ""}" data-action="mp-filter" data-filter="all">Todas</button>
        <button class="chip ${state.mpFilter === "linked" ? "active" : ""}" data-action="mp-filter" data-filter="linked">Com pedido</button>
        <button class="chip ${state.mpFilter === "unlinked" ? "active" : ""}" data-action="mp-filter" data-filter="unlinked">Sem vínculo</button>
        <input class="input" id="mp-search" placeholder="Buscar descrição, referência ou pagador" value="${esc(state.mpQuery)}" style="max-width:320px;margin-left:auto">
      </div>
    </div>
    <div class="table-scroll">
    <table class="table" id="mp-table">
      <thead><tr><th>Data</th><th>Status</th><th>Descrição</th><th>Pagador</th><th>Bruto</th><th>Taxa</th><th>Líquido</th><th>Pedido</th></tr></thead>
      <tbody>
        ${panel.transactions.length ? panel.transactions.map((tx) => {
          const payer = payerLabel(tx);
          const contact = [tx.payer_bank, publicEmail(tx.payer_email), tx.payer_phone ? formatPhone(tx.payer_phone) : ""].filter(Boolean).join(" · ");
          return `<tr class="mp-row" data-action="mp-open" data-linked="${tx.order_id ? "true" : "false"}" data-id="${esc(tx.id)}" data-search="${esc(`${tx.description || ""} ${tx.external_reference || ""} ${tx.payer_name || ""} ${tx.payer_document || ""} ${tx.payer_email || ""} ${tx.payer_phone || ""} ${tx.payer_bank || ""}`.toLowerCase())}">
          <td data-label="Data" class="muted-2 nowrap">${when(tx.date_created)}</td>
          <td data-label="Status">${badge(tx.status, "mp")}</td>
          <td data-label="Descrição">${esc(tx.description || "Pix recebido")}${tx.external_reference ? `<div class="mono muted-2" style="font-size:10.5px">${esc(tx.external_reference.slice(0, 18))}</div>` : ""}</td>
          <td data-label="Pagador">
            <div class="payer ${payer ? "" : "payer-empty"}">
              <strong>${esc(payer || "Não informado")}</strong>
              <span>${esc(contact || (payer ? "sem contato informado" : "o Mercado Pago não enviou dados"))}</span>
            </div>
          </td>
          <td data-label="Bruto" class="num">${money(tx.amount_cents)}</td>
          <td data-label="Taxa" class="num muted">${money(tx.fee_cents)}</td>
          <td data-label="Líquido" class="num">${money(tx.net_cents ?? tx.amount_cents - tx.fee_cents)}</td>
          <td data-label="Pedido">${tx.order_number ? `<a href="#/orders" data-action="open-order" data-id="${tx.order_id}">#${tx.order_number}</a>` : `<span class="badge b-muted">sem vínculo</span>`}</td>
        </tr>`;
        }).join("") : `<tr><td colspan="8"><div class="empty">Nenhuma transação no período.</div></td></tr>`}
      </tbody>
    </table>
    </div>
  </div>

  <p class="muted-2" style="font-size:11.5px;margin-top:14px">Fonte: conta do Mercado Pago. Transações sem pedido continuam visíveis; o vínculo é opcional e não altera o histórico da plataforma.</p>`;
}

function settings(data) {
  const activeTheme = document.documentElement.dataset.theme || "grafite";
  return `
  <div class="page-head"><div><h2>Ajustes</h2><p>Operação local, aparência e demonstração.</p></div></div>

  <div class="card" id="appearance">
    <div class="card-head"><h3>Aparência</h3><span class="hint">paleta, textura e tipografia</span></div>
    <div class="card-body">
      <div class="theme-grid">
        ${THEMES.map((theme) => `<button class="theme-card ${activeTheme === theme.id ? "active" : ""}" data-action="set-theme" data-theme-id="${theme.id}">
          <div class="theme-preview" data-theme="${theme.id}">
            <div class="tp-row"><span class="tp-dot"></span><span class="tp-pill">Pedido #1042</span></div>
            <div class="tp-row"><span class="tp-aa">Aa</span><div style="flex:1"><div class="tp-line"></div><div class="tp-line short" style="margin-top:5px"></div></div></div>
          </div>
          <div><strong>${esc(theme.name)}</strong>${activeTheme === theme.id ? `<span class="current">atual</span>` : ""}</div>
          <span>${esc(theme.description)}</span>
          <small>${esc(theme.heading)} · ${esc(theme.body)}</small>
        </button>`).join("")}
      </div>
      <div class="help" style="margin-top:12px">O tema vale para este navegador. A página de acompanhamento do cliente mantém a identidade do restaurante.</div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Notificações</h3><span class="hint">Pix recebido</span></div>
    <div class="card-body">
      <label class="switch">
        <input type="checkbox" id="pix-modal" ${data.payments.policy.pix_modal ? "checked" : ""}>
        <span class="track"></span>
        <span>Mostrar modal ao receber Pix</span>
      </label>
      <div class="help">Padrão ligado. Vale para qualquer Pix da conta, com ou sem pedido vinculado.</div>
    </div>
  </div>

  <div class="grid two-even" style="margin-top:16px">
    <div class="card">
      <div class="card-head"><h3>Operação</h3></div>
      <div class="card-body">
        <div class="line"><span class="muted">Produto</span><span>${esc(data.product)}</span></div>
        <div class="line"><span class="muted">Versão</span><span>${esc(data.version)}</span></div>
        <div class="line"><span class="muted">Banco</span><span class="mono" style="font-size:11px">${esc(data.db.path)}</span></div>
        <div class="line"><span class="muted">Schema</span><span>${data.db.schema_version}</span></div>
        <div class="line"><span class="muted">Modo</span><span>${MODE[data.payments.policy.mode]}</span></div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h3>Demonstração</h3></div>
      <div class="card-body">
        <p class="muted" style="margin:0 0 12px;font-size:13px">Recria pedidos, cardápio e mensagens de exemplo. Pedidos reais não são apagados.</p>
        <button class="btn" data-action="demo">${data.orders.length ? "Recriar demonstração" : "Criar demonstração"}</button>
      </div>
    </div>
  </div>`;
}

/* ── drawer ─────────────────────────────────────────────────────────────── */

function renderDrawer() {
  const overlay = $("#drawer-overlay");
  const drawer = $("#drawer");
  const order = state.data && state.data.orders.find((item) => item.id === state.selected);
  if (!order) {
    overlay.hidden = true;
    drawer.hidden = true;
    document.body.style.overflow = "";
    return;
  }
  overlay.hidden = false;
  drawer.hidden = false;
  document.body.style.overflow = "hidden";

  const actions = order.actions.map((action) => {
    if (action.kind === "confirm") {
      return `<button class="btn primary" data-action="confirm-payment" data-id="${order.id}">Confirmar pagamento</button>`;
    }
    if (action.kind === "charge") {
      return `<button class="btn primary" data-action="charge" data-id="${order.id}">Gerar cobrança Pix</button>`;
    }
    const danger = ["canceled", "refunded"].includes(action.to);
    return `<button class="btn ${danger ? "danger" : ""}" data-action="transition" data-id="${order.id}" data-to="${action.to}">${ACTION[action.to] || action.to}</button>`;
  }).join("");

  const paymentLabel = { pending: "Pendente", confirmed: "Confirmado", refunded: "Estornado" }[order.payment_status] || order.payment_status;
  const notices = state.data.outbox.filter((message) => message.order_id === order.id);

  drawer.innerHTML = `
    <div class="drawer-head">
      <div>
        <h2>Pedido #${order.number}</h2>
        <p>${esc(order.customer)} · ${CHANNEL[order.channel] || order.channel} · ${relative(order.created_at)}</p>
      </div>
      <button class="icon-btn" data-action="close-drawer" aria-label="Fechar">${icon("x")}</button>
    </div>
    <div class="drawer-body">
      <div><div class="section-label">Status</div>${badge(order.status)}</div>

      <div>
        <div class="section-label">Itens</div>
        <div class="items">
          ${order.items.map((item) => `<div class="item-row">
            <div><div class="name">${item.qty}× ${esc(item.name)}</div>${item.notes ? `<div class="note-line">${esc(item.notes)}</div>` : ""}</div>
            <div class="num">${money(item.unit_price_cents * item.qty)}</div>
          </div>`).join("")}
        </div>
      </div>

      <div>
        <div class="section-label">Totais</div>
        <div class="line"><span class="muted">Subtotal</span><span class="num">${money(order.subtotal_cents)}</span></div>
        <div class="line"><span class="muted">Entrega</span><span class="num">${money(order.delivery_fee_cents)}</span></div>
        ${order.discount_cents ? `<div class="line"><span class="muted">Desconto</span><span class="num">-${money(order.discount_cents)}</span></div>` : ""}
        <div class="line total"><span>Total</span><span class="num">${money(order.total_cents)}</span></div>
      </div>

      <div>
        <div class="section-label">Pagamento</div>
        <div class="line"><span class="muted">Situação</span><span>${paymentLabel}</span></div>
        ${order.payment_method ? `<div class="line"><span class="muted">Forma</span><span>${esc(order.payment_method)}</span></div>` : ""}
        ${order.charge ? `<div class="line"><span class="muted">Cobrança</span><span>${badge(order.charge.status, "charge")}</span></div>
          ${order.charge.copy_paste ? `<div class="field" style="margin-top:8px"><textarea class="textarea" readonly>${esc(order.charge.copy_paste)}</textarea><button class="btn sm" data-action="copy-charge" data-id="${order.id}">${icon("copy", 14)} Copiar código Pix</button></div>` : ""}` : ""}
      </div>

      <div>
        <div class="section-label">Acompanhamento</div>
        ${order.tracking && order.tracking.path ? `
          <div class="line"><span class="muted">Página do cliente</span><a class="link" href="${order.tracking.path}" target="_blank" rel="noreferrer">Abrir prévia</a></div>
          <div class="row" style="margin-top:8px"><button class="btn sm" data-action="copy-track" data-id="${order.id}">${icon("copy", 14)} Copiar link</button></div>
          ${order.tracking.absolute ? "" : `<div class="help">Defina ANOTA_PUBLIC_URL para enviar o link ao cliente.</div>`}
        ` : `<div class="muted-2" style="font-size:12px">Link indisponível para este pedido.</div>`}
      </div>

      <div>
        <div class="section-label">Avisos ao cliente</div>
        ${notices.length ? notices.map((message) => `
          <div class="item-row" style="margin-bottom:8px">
            <div><div class="name">${esc(message.body)}</div><div class="note-line">${esc(message.theme_label)} · ${relative(message.created_at)}</div></div>
            ${badge(message.status, "outbox")}
          </div>`).join("") : `<div class="muted-2" style="font-size:12px">Nenhum aviso criado ainda.</div>`}
        <div class="help">Vão para a fila de Mensagens; prepare e envie no WhatsApp.</div>
      </div>

      <div>
        <div class="section-label">Histórico</div>
        <div class="timeline">
          ${order.events.map((event) => `<div class="tl">
            <span class="tl-dot"></span>
            <div><div class="tl-title">${event.from_status ? `${esc(STATUS[event.from_status][0])} → ` : ""}${esc(STATUS[event.to_status][0])}</div><div class="tl-time">${ACTOR[event.actor] || event.actor} · ${relative(event.ts)}</div></div>
          </div>`).join("")}
        </div>
      </div>
    </div>
    <div class="drawer-foot">${actions || `<span class="muted-2" style="font-size:12px">Nenhuma ação disponível.</span>`}</div>`;
}

function closeDrawer() {
  state.selected = null;
  renderDrawer();
}

/* ── modal ──────────────────────────────────────────────────────────────── */

let modalHandler = null;

function openModal({ title, body, confirmLabel = "Confirmar", cancelLabel = "Cancelar", danger = false, onConfirm }) {
  const cancelButton = cancelLabel === null
    ? ""
    : `<button class="btn ghost" data-action="modal-cancel">${esc(cancelLabel)}</button>`;
  $("#modal").innerHTML = `
    <div class="modal-head"><h3>${esc(title)}</h3></div>
    <div class="modal-body">${body}</div>
    <div class="modal-foot">
      ${cancelButton}
      <button class="btn ${danger ? "danger" : "primary"}" data-action="modal-confirm">${esc(confirmLabel)}</button>
    </div>`;
  $("#modal-overlay").hidden = false;
  modalHandler = onConfirm;
}

function openPixModal(notification) {
  const payload = notification.payload || {};
  const list = state.mpData?.transactions || state.data?.mp?.transactions || [];
  const tx = list.find((item) => item.id === payload.transaction_id) || null;
  const amount = payload.amount_cents != null ? money(payload.amount_cents) : tx ? money(tx.amount_cents) : "";
  const when = notification.created_at || tx?.date_approved || tx?.date_created || null;
  const link = payload.order_number
    ? `pedido #${payload.order_number}`
    : "sem vínculo";

  const name = payload.payer_name || tx?.payer_name || "";
  const documentType = payload.payer_document_type || tx?.payer_document_type || "";
  const document = payload.payer_document || tx?.payer_document || "";
  const email = publicEmail(payload.payer_email || tx?.payer_email);
  const phone = payload.payer_phone || tx?.payer_phone || "";
  const bank = payload.payer_bank || tx?.payer_bank || "";
  const payerId = payload.payer_id || tx?.payer_id || "";
  const documentLabel = document
    ? `${documentType || (onlyDigits(document).length === 14 ? "CNPJ" : "CPF")} ${formatDocument(document)}`
    : "";

  const facts = [
    ["Nome", name],
    ["Documento", documentLabel],
    ["E-mail", email],
    ["Telefone", phone ? formatPhone(phone) : ""],
    ["Banco de origem", bank],
    ["ID no Mercado Pago", payerId],
  ];

  const payerRows = facts.map(([label, value]) => `
    <div class="pix-fact ${value ? "" : "is-empty"}">
      <dt>${esc(label)}</dt>
      <dd>${esc(value || "Não informado")}</dd>
    </div>`).join("");

  const moneyRows = [
    ["Bruto", tx ? money(tx.amount_cents) : amount],
    ["Taxa", tx ? money(tx.fee_cents) : ""],
    ["Líquido", tx ? money(tx.net_cents ?? tx.amount_cents - tx.fee_cents) : ""],
    ["Status", tx ? (MP[tx.status]?.[0] || tx.status) : "aprovado"],
  ].map(([label, value]) => `
    <div class="pix-fact ${value ? "" : "is-empty"}">
      <dt>${esc(label)}</dt>
      <dd>${esc(value || "—")}</dd>
    </div>`).join("");

  state.pixCopy = [
    `Pix ${amount}`,
    `Quando: ${when ? new Date(when).toLocaleString("pt-BR") : "—"}`,
    `Vínculo: ${link}`,
    ...facts.filter(([, value]) => value).map(([label, value]) => `${label}: ${value}`),
    tx ? `Transação: ${tx.id}` : payload.transaction_id ? `Transação: ${payload.transaction_id}` : "",
  ].filter(Boolean).join("\n");

  openModal({
    title: "Pix recebido",
    body: `<div class="pix-receipt">
      <div class="pix-amount">${esc(amount || notification.title)}</div>
      <div class="pix-detail">${esc(payload.description || notification.body || "Pix recebido")}</div>
      <div class="pix-meta">${relative(when)} · ${esc(link)}</div>
    </div>
    <section class="pix-block">
      <div class="pix-block-head"><span>Pagador</span><span class="hint">dados enviados pelo Mercado Pago</span></div>
      <dl class="pix-facts">${payerRows}</dl>
    </section>
    <section class="pix-block">
      <div class="pix-block-head"><span>Recebimento</span><span class="hint">${esc(payload.transaction_id || tx?.id || "")}</span></div>
      <dl class="pix-facts">${moneyRows}</dl>
    </section>
    <div class="row" style="justify-content:center;margin-top:4px">
      <button class="btn sm ghost" data-action="pix-copy">Copiar dados</button>
      <button class="btn sm" data-action="pix-modal-mp">Ver no painel</button>
    </div>`,
    confirmLabel: "Fechar",
    cancelLabel: null,
    onConfirm: async () => {},
  });
}

function closeModal() {
  $("#modal-overlay").hidden = true;
  modalHandler = null;
  $("#modal").innerHTML = "";
}

async function confirmModal() {
  if (!modalHandler) return;
  try {
    await modalHandler();
    closeModal();
  } catch (error) {
    toast(error.message || "Falha na operação", "bad");
  }
}

/* ── actions ────────────────────────────────────────────────────────────── */

async function run(task, success) {
  try {
    await task();
    if (success) toast(success, "ok");
    await load();
  } catch (error) {
    toast(error.message || "Falha na operação", "bad");
  }
}

function applyTheme(id) {
  if (!THEMES.some((theme) => theme.id === id)) return;
  document.documentElement.dataset.theme = id;
  localStorage.setItem("anota.theme", id);
  render();
}

async function loadMp(days) {
  try {
    const response = await fetch(`/api/mp?days=${days}`, { cache: "no-store" });
    if (!response.ok) throw new Error("Falha ao carregar Mercado Pago");
    state.mpDays = days;
    state.mpData = await response.json();
    render();
  } catch (error) {
    toast(error.message || "Falha ao carregar Mercado Pago", "bad");
  }
}

function applyMpFilter() {
  const term = ($("#mp-search")?.value || "").toLowerCase().trim();
  state.mpQuery = term;
  document.querySelectorAll("#mp-table tbody tr[data-linked]").forEach((row) => {
    const linked = row.dataset.linked === "true";
    const matchesFilter = state.mpFilter === "all" || (state.mpFilter === "linked" ? linked : !linked);
    const matchesTerm = !term || (row.dataset.search || "").includes(term);
    row.style.display = matchesFilter && matchesTerm ? "" : "none";
  });
}

function updateBell(unread) {
  const badge = $("#bell-count");
  if (!badge) return;
  if (unread > 0) {
    badge.textContent = unread > 9 ? "9+" : String(unread);
    badge.hidden = false;
  } else {
    badge.hidden = true;
  }
}

function renderNotifications() {
  const list = $("#notif-list");
  if (!list) return;
  if (!state.notifications.length) {
    list.innerHTML = `<div class="empty">Nenhuma notificação.</div>`;
    $("#notif-unread").textContent = "";
    return;
  }
  const unread = state.notifications.filter((item) => !item.read_at).length;
  $("#notif-unread").textContent = unread ? `${unread} não lida(s)` : "tudo lido";
  list.innerHTML = state.notifications.map((item) => `
    <div class="notif-item ${item.read_at ? "" : "unread"}" data-id="${esc(item.id)}">
      <button class="notif-main" data-action="notif-open" data-id="${esc(item.id)}">
        <span class="notif-dot" aria-hidden="true"></span>
        <span class="notif-text">
          <strong>${esc(item.title)}</strong>
          <span class="notif-body">${esc(item.body)}</span>
          <time>${relative(item.created_at)}</time>
        </span>
        ${item.kind === "mp_pix" ? `<span class="notif-go" aria-hidden="true">${icon("arrow", 14)}</span>` : ""}
      </button>
      <button class="notif-del" data-action="notif-delete" data-id="${esc(item.id)}" aria-label="Remover notificação" title="Remover">${icon("close", 13)}</button>
    </div>`).join("");
}

async function loadNotifications() {
  try {
    const response = await fetch("/api/notifications?limit=30", { cache: "no-store" });
    if (!response.ok) return;
    const data = await response.json();
    const fresh = data.items.filter((item) => !state.notifKnown.has(item.id));
    data.items.forEach((item) => state.notifKnown.add(item.id));
    state.notifications = data.items;
    updateBell(data.unread);

    if (state.notifInit && fresh.length) {
      fresh.slice(0, 3).forEach((item) => {
        toast(`${item.title} · ${item.body}`, "ok");
        if (typeof Notification !== "undefined" && Notification.permission === "granted") {
          new Notification(item.title, { body: item.body });
        }
      });

      const pixFresh = fresh.filter((item) => item.kind === "mp_pix");
      const modalEnabled = Boolean(state.data?.payments?.policy?.pix_modal);
      if (pixFresh.length && modalEnabled && $("#modal-overlay").hidden) {
        const target = pixFresh.find((item) => !state.pixModalShown.has(item.id));
        pixFresh.forEach((item) => state.pixModalShown.add(item.id));
        if (target) openPixModal(target);
      }
    }
    state.notifInit = true;
    if (state.notifOpen) renderNotifications();
  } catch {
    /* silencioso: o polling tenta de novo */
  }
}

function openOrder(id) {
  state.selected = id;
  renderDrawer();
}

async function confirmPayment(id) {
  const order = state.data.orders.find((item) => item.id === id);
  openModal({
    title: `Confirmar pagamento do pedido #${order.number}`,
    body: `
      <p class="muted" style="margin:0;font-size:13px">A declaração do administrador é registrada como evidência. O pedido entra na cozinha em seguida.</p>
      <div class="field"><label>Quem declarou</label><input class="input" id="declared-by" value="admin"></div>
      <div class="field"><label>Declaração</label><textarea class="textarea" id="declaration">Recebi o comprovante do Pix.</textarea></div>`,
    confirmLabel: "Confirmar pagamento",
    onConfirm: async () => {
      await api(`/api/orders/${id}/confirm`, {
        declared_by: $("#declared-by").value.trim() || "admin",
        declaration: $("#declaration").value.trim() || "Pagamento confirmado.",
      });
      toast("Pagamento confirmado", "ok");
      await load();
    },
  });
}

async function demoFlow() {
  const hasData = state.data && state.data.orders.length > 0;
  if (!hasData) {
    state.mpData = null;
    await run(() => api("/api/seed", {}), "Demonstração criada");
    return;
  }
  openModal({
    title: "Recriar demonstração",
    body: `<p class="muted" style="margin:0;font-size:13px">Os pedidos de demonstração serão apagados e recriados. Pedidos reais não são afetados.</p>`,
    confirmLabel: "Recriar",
    danger: true,
    onConfirm: async () => {
      state.mpData = null;
      await api("/api/demo/reset", {});
      toast("Demonstração recriada", "ok");
      await load();
    },
  });
}

async function copyText(text) {
  if (!text) return false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await Promise.race([
        navigator.clipboard.writeText(text),
        new Promise((_, reject) => setTimeout(() => reject(new Error("clipboard timeout")), 900)),
      ]);
      return true;
    }
  } catch {
    /* tenta o caminho antigo abaixo */
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}

document.addEventListener("click", async (event) => {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  const id = target.dataset.id;

  switch (action) {
    case "refresh":
      await load();
      break;

    case "appearance":
      location.hash = "#/settings";
      setTimeout(() => document.getElementById("appearance")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
      break;

    case "set-theme":
      applyTheme(target.dataset.themeId);
      break;

    case "demo":
      await demoFlow();
      break;

    case "filter":
      state.filter = target.dataset.filter;
      render();
      break;

    case "msg-tab":
      state.msgTab = target.dataset.tab;
      render();
      break;

    case "open-order":
      openOrder(id);
      break;

    case "close-drawer":
      closeDrawer();
      break;

    case "transition": {
      const to = target.dataset.to;
      const messages = {
        out_for_delivery: "Pedido despachado. Aviso criado na fila de Entrega.",
        delivered: "Pedido entregue. Aviso de pós-venda criado.",
        ready: "Pedido pronto. Aviso criado na fila de Entrega.",
        canceled: "Pedido cancelado. Aviso criado na fila de Suporte.",
      };
      await run(() => api(`/api/orders/${id}/transition`, { to }), messages[to] || "Status atualizado");
      break;
    }

    case "confirm-payment":
      await confirmPayment(id);
      break;

    case "charge":
      await run(() => api(`/api/orders/${id}/charge`, {}), "Cobrança gerada");
      break;

    case "refresh-charge":
      await run(() => api(`/api/charges/${id}/refresh`, {}), "Cobrança consultada");
      break;

    case "prepare": {
      try {
        const result = await api(`/api/outbox/${id}/prepare`, {});
        const copied = await copyText(result.body);
        toast(copied ? "Mensagem copiada. Envie no WhatsApp." : "Mensagem preparada. Copie pelo WhatsApp.", "ok");
        await load();
      } catch (error) {
        toast(error.message || "Falha ao preparar", "bad");
      }
      break;
    }

    case "sent":
      await run(() => api(`/api/outbox/${id}/sent`, {}), "Marcada como enviada");
      break;

    case "cancel-msg":
      openModal({
        title: "Descartar mensagem",
        body: `<p class="muted" style="margin:0;font-size:13px">A mensagem sai da fila e não será enviada.</p>`,
        confirmLabel: "Descartar",
        danger: true,
        onConfirm: async () => {
          await api(`/api/outbox/${id}/cancel`, { reason: "descartada pelo operador" });
          toast("Mensagem descartada", "ok");
          await load();
        },
      });
      break;

    case "copy-charge": {
      const order = state.data.orders.find((item) => item.id === id);
      const copied = order && order.charge && (await copyText(order.charge.copy_paste || ""));
      toast(copied ? "Código Pix copiado" : "Não foi possível copiar", copied ? "ok" : "bad");
      break;
    }

    case "copy-track": {
      const order = state.data.orders.find((item) => item.id === id);
      if (!order || !order.tracking) {
        toast("Link indisponível", "bad");
        break;
      }
      const url = order.tracking.absolute || `${location.origin}${order.tracking.path}`;
      const copied = await copyText(url);
      toast(copied ? "Link de acompanhamento copiado" : "Não foi possível copiar", copied ? "ok" : "bad");
      break;
    }

    case "set-mode":
      await run(() => api("/api/payment/policy", { mode: target.dataset.mode }), "Modo atualizado");
      break;

    case "save-policy": {
      const allow = $("#allow-decl") && $("#allow-decl").checked;
      const admins = ($("#admins") ? $("#admins").value : "").split(/\n+/).map((value) => value.trim()).filter(Boolean);
      await run(
        () => api("/api/payment/policy", { mode: state.data.payments.policy.mode, allow_admin_declaration: allow, admin_ids: admins }),
        "Política salva",
      );
      break;
    }

    case "save-mp": {
      const token = $("#mp-token") ? $("#mp-token").value.trim() : "";
      if (!token) {
        toast("Informe o Access Token", "bad");
        break;
      }
      await run(() => api("/api/payment/mp", { access_token: token }), "Token salvo");
      break;
    }

    case "mp-sync":
      state.mpData = null;
      await run(() => api("/api/mp/sync", { days: state.mpDays }), "Transações sincronizadas");
      await loadMp(state.mpDays);
      await loadNotifications();
      break;

    case "mp-demo":
      state.mpData = null;
      await run(() => api("/api/mp/demo", {}), "Exemplo de transações criado");
      await loadMp(30);
      break;

    case "mp-simulate":
      try {
        await api("/api/mp/simulate", {});
        toast("Pix recebido (simulação)", "ok");
        state.mpData = null;
        await load();
        await loadMp(30);
        await loadNotifications();
      } catch (error) {
        toast(error.message || "Falha ao simular", "bad");
      }
      break;

    case "mp-period":
      await loadMp(Number(target.dataset.days));
      break;

    case "mp-filter":
      state.mpFilter = target.dataset.filter;
      render();
      break;

    case "notifications":
      state.notifOpen = !state.notifOpen;
      $("#notif-panel").hidden = !state.notifOpen;
      if (state.notifOpen) {
        renderNotifications();
        loadNotifications();
      }
      break;

    case "notif-close":
      state.notifOpen = false;
      $("#notif-panel").hidden = true;
      break;

    case "notif-read":
      try {
        await api("/api/notifications/read", { all: true });
        await loadNotifications();
        if (state.notifOpen) renderNotifications();
      } catch (error) {
        toast(error.message || "Falha ao marcar", "bad");
      }
      break;

    case "notif-open": {
      const item = state.notifications.find((notification) => notification.id === target.dataset.id);
      if (!item) break;
      if (!item.read_at) {
        try {
          await api("/api/notifications/read", { id: item.id });
          item.read_at = Date.now();
          updateBell(state.notifications.filter((notification) => !notification.read_at).length);
          renderNotifications();
        } catch {
          /* segue com a abertura */
        }
      }
      state.notifOpen = false;
      $("#notif-panel").hidden = true;
      if (item.kind === "mp_pix") {
        if (!state.mpData) await loadMp(state.mpDays);
        openPixModal(item);
      } else {
        toast(`${item.title} · ${item.body}`, "ok");
      }
      break;
    }

    case "notif-delete": {
      const id = target.dataset.id;
      try {
        const result = await api("/api/notifications/delete", { id });
        state.notifications = result.items || state.notifications.filter((item) => item.id !== id);
        updateBell(result.unread ?? state.notifications.filter((item) => !item.read_at).length);
        renderNotifications();
      } catch (error) {
        toast(error.message || "Falha ao remover", "bad");
      }
      break;
    }

    case "notif-clear":
      try {
        const result = await api("/api/notifications/delete", { all: true });
        state.notifications = result.items || [];
        updateBell(result.unread || 0);
        renderNotifications();
        toast("Notificações limpas", "ok");
      } catch (error) {
        toast(error.message || "Falha ao limpar", "bad");
      }
      break;

    case "mp-open": {
      const tx = (state.mpData?.transactions || state.data?.mp?.transactions || []).find((item) => item.id === target.dataset.id);
      if (!tx) break;
      openPixModal({
        title: "Pix recebido",
        body: tx.description || "Pix recebido",
        created_at: tx.date_approved || tx.date_created,
        payload: {
          transaction_id: tx.id,
          amount_cents: tx.amount_cents,
          order_number: tx.order_number,
          description: tx.description,
          payer_name: tx.payer_name,
          payer_document: tx.payer_document,
          payer_document_type: tx.payer_document_type,
          payer_email: tx.payer_email,
          payer_phone: tx.payer_phone,
          payer_bank: tx.payer_bank,
          payer_id: tx.payer_id,
        },
      });
      break;
    }

    case "pix-copy": {
      const copied = await copyText(state.pixCopy);
      toast(copied ? "Dados do Pix copiados" : "Não foi possível copiar", copied ? "ok" : "bad");
      break;
    }

    case "notif-enable":
      if (typeof Notification === "undefined") {
        toast("Este navegador não suporta notificações nativas", "bad");
        break;
      }
      try {
        const permission = await Notification.requestPermission();
        toast(permission === "granted" ? "Notificações do navegador ativadas" : "Permissão não concedida", permission === "granted" ? "ok" : "bad");
      } catch {
        toast("Não foi possível pedir permissão", "bad");
      }
      break;

    case "modal-cancel":
      closeModal();
      break;

    case "modal-confirm":
      await confirmModal();
      break;

    case "pix-modal-mp":
      closeModal();
      location.hash = "#/mp";
      break;

    default:
      break;
  }
});

$("#drawer-overlay").addEventListener("click", closeDrawer);
$("#modal-overlay").addEventListener("click", (event) => {
  if (event.target === $("#modal-overlay")) closeModal();
});

document.addEventListener("click", (event) => {
  if (!state.notifOpen) return;
  const panel = $("#notif-panel");
  if (panel.contains(event.target) || event.target.closest('[data-action="notifications"]')) return;
  state.notifOpen = false;
  panel.hidden = true;
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!$("#modal-overlay").hidden) {
    closeModal();
    return;
  }
  if (state.notifOpen) {
    state.notifOpen = false;
    $("#notif-panel").hidden = true;
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!$("#modal-overlay").hidden) {
    closeModal();
    return;
  }
  if (!$("#drawer").hidden) closeDrawer();
});

document.addEventListener("change", async (event) => {
  const id = event.target.id;
  if (id === "allow-decl") {
    try {
      await api("/api/payment/policy", {
        mode: state.data.payments.policy.mode,
        allow_admin_declaration: event.target.checked,
        admin_ids: state.data.payments.policy.admin_ids,
      });
      toast("Política atualizada", "ok");
      await load();
    } catch (error) {
      toast(error.message || "Falha", "bad");
    }
    return;
  }
  if (id === "pix-modal") {
    try {
      await api("/api/payment/pix-modal", { enabled: event.target.checked });
      toast(event.target.checked ? "Modal de Pix ativado" : "Modal de Pix desativado", "ok");
      await load();
    } catch (error) {
      toast(error.message || "Falha", "bad");
    }
  }
});

document.addEventListener("input", (event) => {
  if (event.target && event.target.id === "mp-search") applyMpFilter();
});

window.addEventListener("hashchange", () => {
  state.view = viewFromHash();
  render();
});

setInterval(() => {
  if (!state.lastLoaded) return;
  const seconds = Math.round((Date.now() - state.lastLoaded) / 1000);
  $("#live").textContent = seconds < 5 ? "Atualizado agora" : `Atualizado há ${seconds}s`;
}, 1000);

setInterval(() => {
  if (document.hidden) return;
  const active = document.activeElement;
  if (active && ["INPUT", "TEXTAREA"].includes(active.tagName)) return;
  load();
}, 20_000);

document.documentElement.dataset.theme = (() => {
  const stored = localStorage.getItem("anota.theme") || localStorage.getItem("anota-theme");
  if (THEMES.some((theme) => theme.id === stored)) return stored;
  return stored === "light" ? "papel" : "grafite";
})();
load(true).then(() => loadNotifications());
setInterval(() => {
  if (!document.hidden) loadNotifications();
}, 4_000);
