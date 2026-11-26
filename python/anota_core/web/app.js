"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
const money = (cents) => (Number(cents || 0) / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const count = (value) => Number(value || 0).toLocaleString("pt-BR");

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

const VIEW_META = {
  overview: ["Visão geral", "Pedidos, pagamentos e mensagens em um só lugar."],
  orders: ["Pedidos", "Acompanhe e avance cada pedido."],
  kitchen: ["Cozinha", "Produção em tempo real, por etapa."],
  messages: ["Mensagens", "O sistema prepara; o envio é manual no WhatsApp."],
  menu: ["Cardápio", "Categorias, itens e setores de produção."],
  payments: ["Pagamentos", "Manual com declaração do administrador ou Mercado Pago."],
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
};

function icon(name, size = 18) {
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}

function badge(status, kind = "order") {
  const map = kind === "outbox" ? OUTBOX : kind === "charge" ? CHARGE : STATUS;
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
  $("#demo-btn").textContent = data.orders.length ? "Recriar demonstração" : "Criar demonstração";

  const views = { overview, orders, kitchen, messages, menu, payments, settings };
  $("#view").innerHTML = (views[state.view] || overview)(data);
  renderDrawer();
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
            <td class="strong">#${order.number}</td>
            <td>${esc(order.customer)}</td>
            <td>${badge(order.status)}</td>
            <td class="num">${money(order.total_cents)}</td>
            <td class="muted-2 nowrap">${relative(order.created_at)}</td>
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
          <td class="strong">#${order.number}</td>
          <td>${esc(order.customer)}</td>
          <td class="muted">${CHANNEL[order.channel] || order.channel}</td>
          <td class="muted">${order.items.length}</td>
          <td class="num">${money(order.total_cents)}</td>
          <td>${badge(order.status)}</td>
          <td class="muted-2 nowrap">${relative(order.created_at)}</td>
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
          <td class="mono">${esc(charge.id.slice(0, 12))}</td>
          <td>${badge(charge.status, "charge")}</td>
          <td class="num">${money(charge.amount_cents)}</td>
          <td class="muted-2">${relative(charge.created_at)}</td>
          <td><button class="btn sm" data-action="refresh-charge" data-id="${charge.id}">Conferir</button></td>
        </tr>`).join("") : `<tr><td colspan="5"><div class="empty">Nenhuma cobrança ainda. Gere uma a partir de um pedido aguardando pagamento.</div></td></tr>`}
      </tbody>
    </table>
  </div>`;
}

function settings(data) {
  return `
  <div class="page-head"><div><h2>Ajustes</h2><p>Operação local, dados e demonstração.</p></div></div>
  <div class="grid two-even">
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
  $("#modal").innerHTML = `
    <div class="modal-head"><h3>${esc(title)}</h3></div>
    <div class="modal-body">${body}</div>
    <div class="modal-foot">
      <button class="btn ghost" data-action="modal-cancel">${esc(cancelLabel)}</button>
      <button class="btn ${danger ? "danger" : "primary"}" data-action="modal-confirm">${esc(confirmLabel)}</button>
    </div>`;
  $("#modal-overlay").hidden = false;
  modalHandler = onConfirm;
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
    await run(() => api("/api/seed", {}), "Demonstração criada");
    return;
  }
  openModal({
    title: "Recriar demonstração",
    body: `<p class="muted" style="margin:0;font-size:13px">Os pedidos de demonstração serão apagados e recriados. Pedidos reais não são afetados.</p>`,
    confirmLabel: "Recriar",
    danger: true,
    onConfirm: async () => {
      await api("/api/demo/reset", {});
      toast("Demonstração recriada", "ok");
      await load();
    },
  });
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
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

    case "toggle-theme": {
      const root = document.documentElement;
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      localStorage.setItem("anota-theme", next);
      break;
    }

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

    case "transition":
      await run(() => api(`/api/orders/${id}/transition`, { to: target.dataset.to }));
      break;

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

    case "modal-cancel":
      closeModal();
      break;

    case "modal-confirm":
      await confirmModal();
      break;

    default:
      break;
  }
});

$("#drawer-overlay").addEventListener("click", closeDrawer);
$("#modal-overlay").addEventListener("click", (event) => {
  if (event.target === $("#modal-overlay")) closeModal();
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
  if (event.target.id !== "allow-decl") return;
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

document.documentElement.dataset.theme = localStorage.getItem("anota-theme") || "dark";
load(true);
