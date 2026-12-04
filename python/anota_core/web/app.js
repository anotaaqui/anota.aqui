"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
const money = (cents) => (Number(cents || 0) / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const count = (value) => Number(value || 0).toLocaleString("pt-BR");

function addressLines(address) {
  if (!address) return [];
  const line1 = [address.street, address.number].filter(Boolean).join(" ");
  const withComplement = address.complement
    ? `${line1}${line1 ? " - " : ""}${address.complement}`
    : line1;
  const city = [address.district, address.city].filter(Boolean).join(" - ");
  const withState = address.state ? `${city}${city ? "/" : ""}${address.state}` : city;
  const line2 = address.postal_code
    ? `${withState}${withState ? " · " : ""}CEP ${address.postal_code}`
    : withState;
  const reference = address.reference ? `Referência: ${address.reference}` : "";
  const access = address.access_notes ? `Acesso: ${address.access_notes}` : "";
  return [withComplement, line2, reference, access].filter(Boolean);
}

function addressText(address, separator = " · ") {
  return addressLines(address).join(separator);
}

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
  paid_confirmed: ["Novo", "ok"],
  dispatched: ["Novo", "info"],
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
const METHOD = { pix_static: "Pix", cash: "Dinheiro", card: "Cartão", stripe: "Cartão online" };
const PRINT = { queued: "Na fila", printing: "Imprimindo", printed: "Impressa", failed: "Falhou", canceled: "Cancelada" };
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
  dispatched: "Iniciar preparo",
  in_production: "Iniciar preparo",
  ready: "Marcar pronto",
  out_for_delivery: "Despachar",
  delivered: "Marcar entregue",
  picked_up: "Marcar retirado",
  canceled: "Cancelar",
  refunded: "Estornar",
};
const KITCHEN_NEXT = {
  paid_confirmed: {
    to: "start-production",
    label: "Iniciar preparo",
    prompt: "Pagamento confirmado. A cozinha já iniciou o preparo?",
  },
  dispatched: {
    to: "in_production",
    label: "Iniciar preparo",
    prompt: "Pedido em andamento. A cozinha já iniciou o preparo?",
  },
  in_production: {
    to: "ready",
    label: "Marcar pronto",
    prompt: "O preparo terminou? Marque como pronto.",
  },
  ready: {
    to: "out_for_delivery",
    label: "Despachar",
    prompt: "O pedido já saiu para entrega?",
  },
  out_for_delivery: {
    to: "delivered",
    label: "Marcar entregue",
    prompt: "A entrega foi concluída?",
  },
};
const FILTERS = [
  { id: "all", label: "Todos" },
  { id: "open", label: "Em andamento" },
  { id: "awaiting_payment", label: "Aguardando pagamento" },
  { id: "awaiting_address", label: "Aguardando endereço" },
  { id: "new", label: "Novos" },
  { id: "production", label: "Em preparo" },
  { id: "ready", label: "Prontos" },
  { id: "delivery", label: "Em entrega" },
  { id: "receivable", label: "A receber" },
  { id: "faturado", label: "Fatura" },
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
  messages: ["Mensagens", "Conversas classificadas, sugestões e caixa de saída."],
  kitchen: ["Cozinha", "Produção em tempo real, por etapa."],
  transactions: ["Transações", "Pedidos, pagamentos e Mercado Pago."],
  status: ["Status", "O turno em números, filas e atenção."],
  settings: ["Configurações", "O básico agora; módulos avançados quando precisar."],
  overview: ["Status", "O turno em números, filas e atenção."],
  orders: ["Transações", "Pedidos, pagamentos e Mercado Pago."],
  map: ["Mapas", "Clientes e entregas no mapa."],
  indicators: ["Indicadores", "Atendimento, horários, cozinha e entrega em números."],
  menu: ["Cardápio", "Categorias, itens e setores de produção."],
  payments: ["Pagamentos", "Manual com declaração do administrador ou Mercado Pago."],
  mp: ["Mercado Pago", "Transações Pix da conta, independentes dos pedidos."],
};

const ICONS = {
  overview: '<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="5" rx="2"/><rect x="13" y="10" width="8" height="11" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/>',
  orders: '<path d="M7 3h10a2 2 0 0 1 2 2v16l-4-2-3 2-3-2-4 2V5a2 2 0 0 1 2-2Z"/><path d="M9 8h6M9 12h6"/>',
  kitchen: '<path d="M4 20h16"/><path d="M6 20V9a6 6 0 0 1 12 0v11"/><path d="M9 20v-6M15 20v-6"/>',
  messages: '<path d="M4 5h16v11H8l-4 4V5Z"/>',
  map: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Z"/><path d="M9 4v14M15 6v14"/>',
  indicators: '<path d="M4 20V11M10 20V4M16 20v-7M22 20H2"/>',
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
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="M19 16l.7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7L19 16Z"/>',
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

function clockTime(ms) {
  if (!ms) return "sem horário";
  const date = new Date(Number(ms));
  const today = new Date();
  const time = date.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (date.toDateString() === today.toDateString()) return time;
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return `ontem ${time}`;
  return `${date.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} ${time}`;
}

function minutesSince(ms) {
  return Math.max(0, Math.round((Date.now() - Number(ms)) / 60_000));
}

function storedAutoReply() {
  try {
    return localStorage.getItem("anota.autoReply") === "1";
  } catch {
    return false;
  }
}

function storedKitchenSound() {
  try {
    return localStorage.getItem("anota.kitchenSound") !== "0";
  } catch {
    return true;
  }
}

function storedKitchenMode() {
  try {
    return localStorage.getItem("anota.kitchenMode") === "1";
  } catch {
    return false;
  }
}

function storedMenuDelivery() {
  try {
    return localStorage.getItem("anota.menuDeliveryPay") !== "0";
  } catch {
    return true;
  }
}

function storedContactKinds() {
  try {
    return JSON.parse(localStorage.getItem("anota.contactKinds") || "{}") || {};
  } catch {
    return {};
  }
}

function contactKind(threadId) {
  if (!threadId) return "unknown";
  return state.contactKinds[threadId] || "unknown";
}

const DEMO_MODE = new URLSearchParams(location.search).has("demo");
if (DEMO_MODE) { document.title = "anota.aqui — demonstração"; document.getElementById("demo-btn")?.style.setProperty("display", "none"); }

const state = {
  data: null,
  view: location.hash.replace("#/", "") || "messages",
  filter: "all",
  txTab: "orders",
  msgTab: "all",
  msgMode: null,
  msgThread: null,
  waSuggestion: null,
  waSuggestRequest: 0,
  waAutoSeen: {},
  waOrder: null,
  waOrderRequest: 0,
  waCard: null,
  kitchenReminded: {},
  kitchenLateAlerted: {},
  kitchenNodes: {},
  kitchenSound: storedKitchenSound(),
  kitchenMode: storedKitchenMode(),
  kitchenKnown: null,
  menuDeliveryPayment: storedMenuDelivery(),
  menuAssistant: null,
  autoReply: storedAutoReply(),
  contactKinds: storedContactKinds(),
  selected: null,
  lastLoaded: 0,
  error: null,
  mpDays: 30,
  mpData: null,
  mpFilter: "all",
  mpQuery: "",
  mpTab: "in",
  exData: null,
  exDays: 30,
  exPerson: "all",
  exCategory: "all",
  exQuery: "",
  exRequestId: 0,
  kc: { url: "", preview: null },
  notifications: [],
  printers: [],
  indicators: null,
  indicatorDays: 30,
  indicatorLoading: false,
  settingsTab: "general",
  agentLog: [],
  agentOpen: true,
  agentBusy: false,
  agentInfo: null,
  mapData: null,
  mapFilter: "todo",
  mapInstance: null,
  mapLoading: false,
  notifKnown: new Set(),
  notifOpen: false,
  notifInit: false,
  pixModalShown: new Set(),
  pixCopy: "",
};

function viewFromHash() {
  let value = location.hash.replace("#/", "");
  if (value === "overview") value = "status";
  if (value === "orders") value = "transactions";
  return VIEW_META[value] ? value : "messages";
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
    const data = await response.json();
    const previousVersion = state.data && state.data.version;
    state.data = data;
    if (!DEMO_MODE && previousVersion && data.version && previousVersion !== data.version) {
      const active = document.activeElement;
      const typing = active && ["INPUT", "TEXTAREA"].includes(active.tagName);
      if (!typing) {
        location.reload();
        return;
      }
    }
    state.lastLoaded = Date.now();
    state.error = null;
    for (const thread of (state.data.whatsapp && state.data.whatsapp.threads) || []) {
      if (thread.kind && thread.kind !== "unknown") {
        state.contactKinds[thread.id] = thread.kind;
      }
    }
    if (state.selected && !state.data.orders.some((order) => order.id === state.selected)) {
      state.selected = null;
    }
    render();
    maybeAutoSuggest();
    if (!DEMO_MODE) {
      maybeKitchenReminders();
      maybeKitchenNewOrders();
      maybeKitchenLateAlerts();
    }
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

function kitchenBalloon(order, next, { late = false, tolerance = 25, lateLabel = "Atrasado" } = {}) {
  const elapsed = minutesSince(order.updated_at || order.created_at);
  const existing = state.kitchenNodes[order.id];
  if (existing) existing.remove();
  const node = document.createElement("div");
  node.className = `toast kitchen${late ? " late" : ""}`;
  node.dataset.order = order.id;
  node.dataset.status = order.status;
  node.innerHTML = `
    <div class="kitchen-head">
      <strong>#${order.number} · ${late ? esc(lateLabel) : esc((STATUS[order.status] || [order.status])[0])}</strong>
      <button class="kitchen-close" data-action="dismiss-kitchen" data-id="${esc(order.id)}" aria-label="Dispensar">
        ${icon("x", 14)}
      </button>
    </div>
    <div class="kitchen-customer">${esc(order.customer)} · <span class="kitchen-elapsed">${elapsed} min</span></div>
    <div class="help">${late ? `Acima de ${tolerance} min. ` : ""}${esc(next.prompt)}</div>
    <div class="row">
      <button class="btn sm primary" data-action="kitchen-action" data-id="${esc(order.id)}" data-to="${esc(next.to)}">${esc(next.label)}</button>
      <button class="btn sm ghost" data-action="open-order" data-id="${esc(order.id)}">Ver pedido</button>
    </div>`;
  $("#toasts").appendChild(node);
  state.kitchenNodes[order.id] = node;
}

function maybeKitchenReminders() {
  if (!state.data) return;
  const active = state.data.orders.filter((order) => !order.address_pending && KITCHEN_NEXT[order.status]);
  for (const [id, node] of Object.entries(state.kitchenNodes)) {
    const order = active.find((item) => item.id === id);
    if (!order || node.dataset.status !== order.status) {
      node.remove();
      delete state.kitchenNodes[id];
      continue;
    }
    const elapsed = minutesSince(order.updated_at || order.created_at);
    const label = node.querySelector(".kitchen-elapsed");
    if (label) label.textContent = `${elapsed} min`;
  }

  const now = Date.now();
  for (const order of active.slice(0, 4)) {
    if (state.kitchenNodes[order.id]) continue;
    const last = state.kitchenReminded[order.id] || 0;
    if (now - last < 120_000) continue;
    state.kitchenReminded[order.id] = now;
    kitchenBalloon(order, KITCHEN_NEXT[order.status]);
  }
}

function dismissKitchenNode(orderId) {
  const node = state.kitchenNodes[orderId];
  if (node) node.remove();
  delete state.kitchenNodes[orderId];
  state.kitchenReminded[orderId] = Date.now();
}

async function startProduction(orderId) {
  await api(`/api/orders/${orderId}/transition`, { to: "dispatched" });
  return api(`/api/orders/${orderId}/transition`, { to: "in_production" });
}

function applyKitchenMode() {
  document.body.classList.toggle(
    "kitchen-mode",
    Boolean(state.kitchenMode && state.view === "kitchen"),
  );
}

function beepKitchen() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const context = new Ctx();
    context.resume?.().catch(() => {});
    const play = (frequency, delay, duration) => {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.value = frequency;
      gain.gain.setValueAtTime(0.0001, context.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.07, context.currentTime + delay + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + delay + duration);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(context.currentTime + delay);
      oscillator.stop(context.currentTime + delay + duration);
    };
    play(880, 0, 0.18);
    play(660, 0.22, 0.2);
    setTimeout(() => context.close?.(), 800);
  } catch {
    /* som indisponível */
  }
}

function beepKitchenLate() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const context = new Ctx();
    context.resume?.().catch(() => {});
    const play = (frequency, delay, duration) => {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "square";
      oscillator.frequency.value = frequency;
      gain.gain.setValueAtTime(0.0001, context.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.08, context.currentTime + delay + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + delay + duration);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(context.currentTime + delay);
      oscillator.stop(context.currentTime + delay + duration);
    };
    play(980, 0, 0.12);
    play(780, 0.15, 0.12);
    play(980, 0.3, 0.2);
    setTimeout(() => context.close?.(), 900);
  } catch {
    /* som indisponível */
  }
}

function maybeKitchenNewOrders() {
  if (!state.data) return;
  const ids = new Set(state.data.orders.map((order) => order.id));
  if (!state.kitchenKnown) {
    state.kitchenKnown = ids;
    return;
  }
  const fresh = state.data.orders.filter(
    (order) => !order.address_pending && !state.kitchenKnown.has(order.id) && KITCHEN_NEXT[order.status],
  );
  state.kitchenKnown = ids;
  if (fresh.length && state.view === "kitchen") {
    const order = fresh[0];
    const extra = fresh.length > 1 ? ` (+${fresh.length - 1})` : "";
    toast(`Novo pedido #${order.number} na cozinha${extra}`, "ok");
    if (state.kitchenSound) beepKitchen();
  }
}

function maybeKitchenLateAlerts() {
  if (!state.data || state.view !== "kitchen") return;
  const tolerance = state.data.kitchen?.tolerance_minutes || 25;
  const deliveryTolerance = state.data.kitchen?.delivery_tolerance_minutes || 30;
  const active = state.data.orders.filter((order) =>
    !order.address_pending
    && ["paid_confirmed", "dispatched", "in_production", "ready", "out_for_delivery"].includes(order.status),
  );
  const now = Date.now();
  for (const order of active) {
    const isDelivery = order.status === "out_for_delivery";
    const limit = isDelivery ? deliveryTolerance : tolerance;
    const elapsed = minutesSince(order.updated_at || order.created_at);
    if (elapsed <= limit) continue;
    const key = `${order.id}:${order.updated_at || order.created_at}:${isDelivery ? "delivery" : "kitchen"}`;
    const last = state.kitchenLateAlerted[key] || 0;
    if (now - last < 120_000) continue;
    state.kitchenLateAlerted[key] = now;
    if (state.kitchenSound) beepKitchenLate();
    kitchenBalloon(order, KITCHEN_NEXT[order.status], {
      late: true,
      tolerance: limit,
      lateLabel: isDelivery ? "Entrega atrasada" : "Atrasado",
    });
  }
}

/* ── render ─────────────────────────────────────────────────────────────── */

function render() {
  if (!state.data) return;
  const data = state.data;
  const [title, subtitle] = VIEW_META[state.view] || VIEW_META.overview;
  $("#page-title").textContent = title;
  $("#page-sub").textContent = subtitle;
  $("#sb-version").textContent = data.console?.label || `v${data.version}`;

  const navView = ["transactions", "orders", "payments", "mp"].includes(state.view)
    ? "transactions"
    : ["status", "overview"].includes(state.view)
      ? "status"
      : ["settings", "menu", "map", "indicators"].includes(state.view)
        ? "settings"
        : state.view;
  $$(".nav a").forEach((link) => link.classList.toggle("active", link.dataset.nav === navView));

  const openOrders = data.orders.filter((order) => !["delivered", "picked_up", "canceled", "refunded"].includes(order.status));
  const kitchenOrders = data.orders.filter((order) => !order.address_pending && ["paid_confirmed", "dispatched", "in_production", "ready"].includes(order.status));
  const navTx = $("#nav-transactions");
  if (navTx) navTx.textContent = openOrders.length ? String(openOrders.length) : "";
  const navKitchen = $("#nav-kitchen");
  if (navKitchen) navKitchen.textContent = kitchenOrders.length ? String(kitchenOrders.length) : "";
  const navMessages = $("#nav-messages");
  if (navMessages) navMessages.textContent = data.metrics.unanswered ? String(data.metrics.unanswered) : "";
  const demoBtn = $("#demo-btn");
  if (demoBtn) {
    demoBtn.textContent = data.orders.length ? "Recriar demonstração" : "Criar demonstração";
    if (DEMO_MODE) demoBtn.style.display = "none";
  }

  const views = {
    messages, kitchen, transactions, status, settings,
    menu, map: mapsView, indicators, payments, mp,
    overview: status, orders: transactions,
  };
  const messageBox = state.view === "messages" ? document.querySelector(".wa-messages") : null;
  const stickToBottom = messageBox
    ? messageBox.scrollHeight - messageBox.scrollTop - messageBox.clientHeight < 48
    : true;
  $("#view").innerHTML = (views[state.view] || overview)(data);
  if (stickToBottom) {
    requestAnimationFrame(() => {
      const box = document.querySelector(".wa-messages");
      if (box) box.scrollTop = box.scrollHeight;
    });
  }
  renderDrawer();
  const mpVisible = state.view === "mp" || (state.view === "transactions" && state.txTab === "mp");
  if (mpVisible) {
    if (state.mpTab === "out") ensureExpenses();
    else applyMpFilter();
  }
  if (state.view === "settings") applySettingsTab();
  if (state.view === "map") {
    ensureMap();
    if (state.mapData) initMapView();
  }
  applyKitchenMode();
  if (state.view === "indicators") ensureIndicators();
}

function applySettingsTab() {
  const active = state.settingsTab || "general";
  document.querySelectorAll("[data-settings-group]").forEach((node) => {
    node.hidden = node.dataset.settingsGroup !== active;
  });
  document.querySelectorAll('[data-action="settings-tab"]').forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === active);
  });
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
    ${kpi("Novos", count(m.new_orders || 0), "Aguardando início", "clock")}
    ${kpi("Rascunhos", count(m.drafts || 0), "Aguardando definição", "orders")}
    ${kpi("A receber", count(m.receivable), `${money(m.receivable_cents)} a confirmar`, "money")}
    ${kpi("Fila de mensagens", count(m.unanswered), m.oldest_unanswered_at ? `Mais antiga ${relative(m.oldest_unanswered_at)}` : "Tudo em dia", "inbox")}
    ${data.whatsapp && data.whatsapp.stats && data.whatsapp.stats.needs_reply ? kpi("Clientes esperando", count(data.whatsapp.stats.needs_reply), "Sem resposta do atendente", "inbox") : ""}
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

function status(data) {
  return overview(data);
}

function txTabs() {
  const tab = state.txTab || "orders";
  const tabs = [
    ["orders", "Pedidos"],
    ["payments", "Pagamentos"],
    ["mp", "Mercado Pago"],
  ];
  return `<div class="tabs tx-tabs" role="tablist" aria-label="Transações">
    ${tabs.map(([id, label]) => `<button class="tab ${tab === id ? "active" : ""}" data-action="tx-tab" data-tab="${id}" role="tab" aria-selected="${tab === id}">${label}</button>`).join("")}
  </div>`;
}

function transactions(data) {
  const tab = state.txTab || "orders";
  const body = tab === "payments"
    ? payments(data, true)
    : tab === "mp"
      ? mp(data, true)
      : orders(data, true);
  return `
  <div class="page-head"><div><h2>Transações</h2><p>Pedidos, pagamentos e Pix da conta em um só lugar.</p></div></div>
  ${txTabs()}
  ${body}`;
}

function filterOrders(orders, filter) {
  switch (filter) {
    case "open": return orders.filter((o) => !["delivered", "picked_up", "canceled", "refunded"].includes(o.status));
    case "awaiting_address": return orders.filter((o) => o.address_pending);
    case "new": return orders.filter((o) => ["paid_confirmed", "dispatched"].includes(o.status) && !o.address_pending);
    case "production": return orders.filter((o) => o.status === "in_production" && !o.address_pending);
    case "delivery": return orders.filter((o) => o.status === "out_for_delivery" && !o.address_pending);
    case "receivable": return orders.filter((o) => (
      o.receivable === true
      || (o.payment_status === "pending"
        && (["awaiting_payment", "in_production", "ready", "out_for_delivery"].includes(o.status)
          || (["draft", "quoted"].includes(o.status)
            && ["pix_static", "cash", "card"].includes(o.payment_method))))
    ));
    case "faturado": return orders.filter((o) => (
      o.faturado === true || o.payment_status === "confirmed"
    ));
    case "done": return orders.filter((o) => ["delivered", "picked_up", "canceled", "refunded"].includes(o.status));
    case "all": return orders;
    default: return orders.filter((o) => o.status === filter);
  }
}

function orders(data, embedded = false) {
  const list = filterOrders(data.orders, state.filter);
  const receivable = filterOrders(data.orders, "receivable");
  const receivableTotal = receivable.reduce((sum, order) => sum + order.total_cents, 0);
  const invoiced = filterOrders(data.orders, "faturado");
  const invoicedTotal = invoiced.reduce((sum, order) => sum + order.total_cents, 0);
  const summary = state.filter === "receivable"
    ? ` · ${money(receivableTotal)} a receber`
    : state.filter === "faturado"
      ? ` · ${money(invoicedTotal)} faturado`
      : "";
  return `
  ${embedded ? "" : `<div class="page-head"><div><h2>Pedidos</h2><p>${list.length} de ${data.orders.length} pedidos${summary}</p></div></div>`}
  <div class="toolbar">
    ${FILTERS.map((filter) => `<button class="chip ${state.filter === filter.id ? "active" : ""}" data-action="filter" data-filter="${filter.id}">${filter.label}</button>`).join("")}
  </div>
  ${state.filter === "receivable" ? `<div class="note"><span>${icon("info", 18)}</span><div>Pix fica aqui até o Mercado Pago confirmar ou o atendente declarar o recebimento. Pagamento na entrega fica aqui até marcar o pedido como <strong>entregue</strong>.</div></div>` : ""}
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

function kitchenClock(ts) {
  return new Date(ts).toLocaleTimeString("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function kitchenTiming(order) {
  const events = (order.events || []).slice().sort((left, right) => left.ts - right.ts);
  const first = (statuses) => events.find((event) => statuses.includes(event.to_status))?.ts || null;
  const kitchenStart = first(["paid_confirmed", "dispatched", "in_production"]);
  const kitchenEnd = first(["ready", "out_for_delivery", "delivered", "picked_up"]);
  const deliveryStart = first(["out_for_delivery"]);
  const deliveryEnd = first(["delivered"]);
  return {
    total: minutesSince(order.created_at),
    kitchen: kitchenStart && kitchenEnd && kitchenEnd > kitchenStart
      ? Math.round((kitchenEnd - kitchenStart) / 60_000)
      : null,
    delivery: deliveryStart && deliveryEnd && deliveryEnd > deliveryStart
      ? Math.round((deliveryEnd - deliveryStart) / 60_000)
      : null,
    deliveryElapsed: deliveryStart && !deliveryEnd && order.status === "out_for_delivery"
      ? minutesSince(deliveryStart)
      : null,
  };
}

function ticket(order, action, tolerance = 25) {
  const elapsed = minutesSince(order.updated_at || order.created_at);
  const late = elapsed > tolerance;
  const tone = late ? "late" : elapsed >= Math.max(5, Math.round(tolerance / 2)) ? "warn" : "good";
  const isNew = order.status === "paid_confirmed";
  const timing = kitchenTiming(order);
  const primary = action.to === "start-production"
    ? `<button class="btn sm primary" data-action="start-production" data-id="${order.id}">${esc(action.label)}</button>`
    : `<button class="btn sm primary" data-action="transition" data-id="${order.id}" data-to="${action.to}">${esc(action.label)}</button>`;
  const pickup = order.status === "ready"
    ? `<button class="btn sm ghost" data-action="transition" data-id="${order.id}" data-to="picked_up">Retirado</button>`
    : "";
  return `<div class="ticket ${isNew ? "new" : ""} ${late ? "late" : ""}">
    <div class="ticket-top">
      <strong>#${order.number}</strong>
      ${late ? `<span class="badge b-bad">Atrasado</span>` : ""}
      <span class="timer ${tone}">${elapsed} min</span>
    </div>
    <div class="ticket-customer">${esc(order.customer)} · ${esc(CHANNEL[order.channel] || order.channel)}</div>
    ${order.address
      ? `<div class="ticket-address">${esc(addressText(order.address, " · "))}</div>`
      : order.status === "out_for_delivery"
        ? `<div class="ticket-address missing">Endereço não informado</div>`
        : ""}
    <div class="ticket-items">
      ${(order.items || []).map((item) => {
        const itemMinutes = item.created_at ? minutesSince(item.created_at) : timing.total;
        return `<div class="ticket-item">
          <span class="qty">${item.qty}×</span>
          <span class="name">${esc(item.name)}</span>
          ${item.notes ? `<span class="ticket-note">${esc(item.notes)}</span>` : ""}
          <span class="ticket-item-time">item há ${itemMinutes} min${timing.delivery != null ? ` · entrega ${timing.delivery} min` : timing.deliveryElapsed != null ? ` · em entrega ${timing.deliveryElapsed} min` : ""}</span>
        </div>`;
      }).join("")}
    </div>
    <div class="ticket-times">
      <span>Pedido ${kitchenClock(order.created_at)} · ${timing.total} min</span>
      ${timing.kitchen != null ? `<span>Cozinha ${timing.kitchen} min</span>` : ""}
      ${timing.delivery != null ? `<span>Entrega ${timing.delivery} min</span>` : timing.deliveryElapsed != null ? `<span>Em entrega ${timing.deliveryElapsed} min</span>` : ""}
    </div>
    <div class="ticket-foot">
      <span class="total">${money(order.total_cents)}</span>
      <div class="row">${pickup}${primary}<button class="btn sm ghost" data-action="open-order" data-id="${order.id}">Ver</button></div>
    </div>
  </div>`;
}

async function loadMap(filter = state.mapFilter) {
  if (state.mapLoading) return;
  state.mapLoading = true;
  try {
    const response = await fetch(`/api/map?filter=${encodeURIComponent(filter)}`, {
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Falha ao carregar o mapa");
    state.mapData = data;
    state.mapFilter = data.filter || filter;
    render();
  } catch (error) {
    toast(error.message || "Falha ao carregar o mapa", "bad");
  } finally {
    state.mapLoading = false;
  }
}

function ensureMap() {
  if (!state.mapData || state.mapData.filter !== state.mapFilter) {
    loadMap(state.mapFilter);
  }
}

function mapOrderColor(order) {
  if (order.payment_status === "pending") return "#d64545";
  if (order.status === "out_for_delivery") return "#2f6fed";
  if (["delivered", "picked_up"].includes(order.status)) return "#2f9e6e";
  return "#e08a1e";
}

function addMapPoints(map, data) {
  if (!state.mapLayer) state.mapLayer = L.layerGroup().addTo(map);
  const layer = state.mapLayer;
  const points = [];
  for (const customer of data.customers || []) {
    if (customer.lat == null || customer.lng == null) continue;
    const marker = L.circleMarker([customer.lat, customer.lng], {
      radius: 7,
      color: "#2f6fed",
      weight: 2,
      fillColor: "#2f6fed",
      fillOpacity: 0.65,
    }).addTo(layer);
    marker.bindPopup(`
      <strong>${esc(customer.name)}</strong><br>
      ${customer.phone ? `${esc(customer.phone)}<br>` : ""}
      ${addressLines(customer.address).map((line) => esc(line)).join("<br>")}
    `);
    points.push([customer.lat, customer.lng]);
  }
  for (const order of data.orders || []) {
    if (order.lat == null || order.lng == null) continue;
    const color = mapOrderColor(order);
    const marker = L.circleMarker([order.lat, order.lng], {
      radius: 8,
      color,
      weight: 2,
      fillColor: color,
      fillOpacity: 0.7,
    }).addTo(layer);
    marker.bindPopup(`
      <strong>#${order.number} · ${esc(order.customer)}</strong><br>
      ${esc((STATUS[order.status] || [order.status])[0])} · ${money(order.total_cents)}<br>
      ${addressLines(order.address).map((line) => esc(line)).join("<br>")}<br>
      <button class="btn sm" data-action="open-order" data-id="${esc(order.id)}">Abrir pedido</button>
    `);
    points.push([order.lat, order.lng]);
  }
  return points;
}

function initMapView() {
  const container = document.getElementById("map");
  if (!container || !state.mapData) return;
  if (!window.L) {
    container.innerHTML = `<div class="map-empty">Leaflet não carregou.</div>`;
    return;
  }
  if (state.mapInstance) {
    state.mapInstance.remove();
    state.mapInstance = null;
    state.mapLayer = null;
  }
  const map = L.map(container, { zoomControl: true }).setView([-14.235, -51.925], 4);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  state.mapInstance = map;
  const points = addMapPoints(map, state.mapData);
  if (points.length) {
    map.fitBounds(points, { padding: [30, 30], maxZoom: 16 });
  }
  map.on("click", async (event) => {
    const popup = L.popup()
      .setLatLng(event.latlng)
      .setContent("Buscando endereço...")
      .openOn(map);
    try {
      const response = await fetch("/api/geo/reverse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lat: event.latlng.lat, lng: event.latlng.lng }),
      });
      const data = await response.json();
      const location = data.location;
      popup.setContent(
        location
          ? `<strong>${esc(location.display_name || "Local")}</strong><br>${esc(location.street || "")} ${esc(location.number || "")}<br>${esc(location.city || "")}`
          : "Não foi possível identificar o endereço.",
      );
    } catch {
      popup.setContent("Falha ao buscar o endereço.");
    }
  });
  requestAnimationFrame(() => map.invalidateSize());
}

async function refreshMapSilent() {
  if (state.mapLoading || !state.mapData || !state.mapInstance) return;
  state.mapLoading = true;
  try {
    const response = await fetch(`/api/map?filter=${encodeURIComponent(state.mapFilter)}`, {
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) return;
    const previous = (state.mapData.orders?.length || 0) + (state.mapData.customers?.length || 0);
    state.mapData = data;
    const map = state.mapInstance;
    if (!map || !state.mapLayer) return;
    state.mapLayer.clearLayers();
    const points = addMapPoints(map, data);
    if (!previous && points.length) {
      map.fitBounds(points, { padding: [30, 30], maxZoom: 16 });
    }
    const sub = document.getElementById("page-sub");
    if (sub) {
      sub.textContent = `OpenStreetMap · ${count(points.length)} ponto(s) com coordenadas.`;
    }
  } catch {
    // silencioso: mantém os pontos atuais
  } finally {
    state.mapLoading = false;
  }
}

function mapsView() {
  const data = state.mapData;
  const filters = [
    ["customers", "Clientes cadastrados"],
    ["todo", "Entregas a realizar"],
    ["progress", "Em andamento"],
    ["delivered", "Entregues"],
    ["receivable", "A receber"],
    ["all", "Todos os pedidos"],
  ];
  if (!data) {
    return `
    <div class="page-head"><div><h2>Mapas</h2><p>Clientes e entregas no mapa.</p></div></div>
    <div class="toolbar">${filters.map(([id, label]) => `<button class="chip ${state.mapFilter === id ? "active" : ""}" data-action="map-filter" data-filter="${id}">${label}</button>`).join("")}</div>
    <div class="card"><div class="empty"><strong>Carregando mapa</strong>Buscando clientes e entregas.</div></div>`;
  }
  const points = (data.customers?.length || 0) + (data.orders?.length || 0);
  return `
  <div class="page-head"><div><h2>Mapas</h2><p>${count(points)} ponto(s) no mapa.</p></div></div>
  <div class="toolbar">
    ${filters.map(([id, label]) => `<button class="chip ${state.mapFilter === id ? "active" : ""}" data-action="map-filter" data-filter="${id}">${label}${data.counts?.[id] != null ? ` · ${count(data.counts[id])}` : ""}</button>`).join("")}
  </div>
  ${data.missing_addresses ? `<div class="note"><span>${icon("info", 18)}</span><div>${count(data.missing_addresses)} pedido(s) ativo(s) sem endereço. Abra o pedido e adicione o endereço para aparecer no mapa.</div></div>` : ""}
  ${data.pending_geocode ? `<div class="note"><span>${icon("info", 18)}</span><div>${count(data.pending_geocode)} pedido(s) com endereço aguardando coordenadas. A busca é automática; se precisar, use "Buscar coordenadas dos endereços".</div></div>` : ""}
  <div class="row" style="margin-bottom:10px">
    <button class="btn sm ghost" data-action="map-geocode">Buscar coordenadas dos endereços</button>
  </div>
  <div class="card map-card">
    <div id="map"></div>
    ${!points ? `<div class="map-empty">Nenhum ponto com coordenadas neste filtro.</div>` : ""}
  </div>
  <div class="map-legend">
    <span><i class="dot-customer"></i>Cliente</span>
    <span><i class="dot-todo"></i>Entrega a realizar</span>
    <span><i class="dot-progress"></i>Em andamento</span>
    <span><i class="dot-delivered"></i>Entregue</span>
    <span><i class="dot-pending"></i>Pagamento pendente</span>
  </div>`;
}

async function loadIndicators(days = state.indicatorDays) {
  if (state.indicatorLoading) return;
  state.indicatorLoading = true;
  try {
    const response = await fetch(`/api/indicators?days=${encodeURIComponent(days)}`, {
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Falha ao carregar indicadores");
    state.indicators = data;
    state.indicatorDays = days;
    render();
  } catch (error) {
    toast(error.message || "Falha ao carregar indicadores", "bad");
  } finally {
    state.indicatorLoading = false;
  }
}

function ensureIndicators() {
  if (!state.indicators || state.indicators.period_days !== state.indicatorDays) {
    loadIndicators(state.indicatorDays);
  }
}

function timingCard(title, data, key) {
  const item = data ? data[key] : null;
  return `<div class="card timing-card">
    <span class="kpi-label">${esc(title)}</span>
    ${item
      ? `<strong>#${item.number}</strong><span class="muted">${esc(item.customer)}</span><b>${item.minutes} min</b>`
      : `<span class="muted-2">Sem dados no período.</span>`}
  </div>`;
}

function indicators() {
  const k = state.indicators;
  const period = [7, 30, 90].map((days) => `<button class="chip ${state.indicatorDays === days ? "active" : ""}" data-action="indicator-period" data-days="${days}">${days} dias</button>`).join("");
  if (!k) {
    return `
    <div class="page-head"><div><h2>Indicadores</h2><p>Atendimento, horários, cozinha e entrega em números.</p></div></div>
    <div class="toolbar">${period}</div>
    <div class="card"><div class="empty"><strong>Carregando indicadores</strong>Calculando o período.</div></div>`;
  }
  const s = k.sentiment;
  const maxHour = Math.max(...k.peak.hourly, 1);
  const top = k.peak.top.length
    ? k.peak.top.map((item) => `${item.label} (${item.count})`).join(" · ")
    : "Sem pedidos no período";
  return `
  <div class="page-head"><div><h2>Indicadores</h2><p>Últimos ${k.period_days} dias · ${k.orders.total} pedido(s).</p></div></div>
  <div class="toolbar">${period}</div>
  <div class="grid kpis">
    ${kpi("Detratores", count(s.negative), `${s.negative_pct}% das mensagens`, "info")}
    ${kpi("Elogios", count(s.positive), `${s.positive_pct}% das mensagens`, "check")}
    ${kpi("Neutros", count(s.neutral), `${s.neutral_pct}% das mensagens`, "messages")}
    ${kpi("Pedidos", count(k.orders.total), `${k.orders.delivered} entregues`, "orders")}
    ${kpi("Cozinha", `${k.kitchen.average_minutes} min`, `${k.kitchen.on_time_pct}% no prazo`, "kitchen")}
    ${kpi("Entrega", `${k.delivery.average_minutes} min`, `${k.delivery.on_time_pct}% no prazo`, "clock")}
  </div>

  <div class="grid two-even" style="margin-bottom:16px">
    <div class="card">
      <div class="card-head"><h3>Sentimento no atendimento</h3><span class="hint">${s.total} mensagem(ns) de clientes</span></div>
      <div class="card-body">
        <div class="sentiment-bar">
          <span class="positive" style="width:${s.positive_pct}%"></span>
          <span class="neutral" style="width:${s.neutral_pct}%"></span>
          <span class="negative" style="width:${s.negative_pct}%"></span>
        </div>
        <div class="sentiment-legend">
          <span><i class="dot positive"></i>Elogios ${s.positive}</span>
          <span><i class="dot neutral"></i>Neutros ${s.neutral}</span>
          <span><i class="dot negative"></i>Detratores ${s.negative}</span>
        </div>
      </div>
    </div>
    <div class="card">
      <div class="card-head"><h3>Horários de maior pedido</h3><span class="hint">${esc(top)}</span></div>
      <div class="card-body">
        <div class="hour-chart">
          ${k.peak.hourly.map((value, hour) => `<div class="hour-col" title="${hour}h: ${value} pedido(s)"><div class="hour-bar" style="height:${Math.max(4, Math.round((value / maxHour) * 100))}%"></div><span>${hour}</span></div>`).join("")}
        </div>
      </div>
    </div>
  </div>

  <div class="grid three-even" style="margin-bottom:16px">
    ${timingCard("Pedido mais rápido", k.total_time, "fastest")}
    ${timingCard("Pedido mais demorado", k.total_time, "slowest")}
    ${timingCard("Cozinha mais rápida", k.kitchen, "fastest")}
    ${timingCard("Cozinha mais demorada", k.kitchen, "slowest")}
    ${timingCard("Entrega mais rápida", k.delivery, "fastest")}
    ${timingCard("Entrega mais demorada", k.delivery, "slowest")}
  </div>

  <div class="grid three-even">
    <div class="card kpi"><span class="kpi-label">Faturamento no período</span><strong class="kpi-value">${money(k.orders.revenue_cents)}</strong><span class="kpi-sub">Ticket médio ${money(k.orders.average_ticket_cents)}</span></div>
    <div class="card kpi"><span class="kpi-label">Pedidos entregues</span><strong class="kpi-value">${count(k.orders.delivered)}</strong><span class="kpi-sub">${count(k.orders.canceled)} cancelado(s)</span></div>
    <div class="card kpi"><span class="kpi-label">Média de tempo total</span><strong class="kpi-value">${k.total_time.average_minutes} min</strong><span class="kpi-sub">Criação até entrega/retirada</span></div>
  </div>`;
}

function kitchen(data) {
  const columns = [
    {
      title: "Novos",
      tone: "new",
      statuses: ["paid_confirmed", "dispatched"],
      action: (order) => (order.status === "dispatched"
        ? { to: "in_production", label: "Iniciar preparo" }
        : { to: "start-production", label: "Iniciar preparo" }),
    },
    {
      title: "Em preparo",
      tone: "prep",
      statuses: ["in_production"],
      action: () => ({ to: "ready", label: "Marcar pronto" }),
    },
    {
      title: "Prontos",
      tone: "ready",
      statuses: ["ready"],
      action: () => ({ to: "out_for_delivery", label: "Despachar" }),
    },
    {
      title: "Em entrega",
      tone: "delivery",
      statuses: ["out_for_delivery"],
      action: () => ({ to: "delivered", label: "Entregue" }),
    },
  ];
  const tolerance = data.kitchen?.tolerance_minutes || 25;
  const deliveryTolerance = data.kitchen?.delivery_tolerance_minutes || 30;
  const active = data.orders.filter((order) => !order.address_pending && columns.some((column) => column.statuses.includes(order.status)));
  const late = active.filter((order) => order.status !== "out_for_delivery" && minutesSince(order.updated_at || order.created_at) > tolerance).length;
  const lateDelivery = active.filter((order) => order.status === "out_for_delivery" && minutesSince(order.updated_at || order.created_at) > deliveryTolerance).length;
  const newCount = active.filter((order) => ["paid_confirmed", "dispatched"].includes(order.status)).length;
  const prepCount = active.filter((order) => order.status === "in_production").length;
  const readyCount = active.filter((order) => order.status === "ready").length;

  return `
  <div class="kitchen-top">
    <div>
      <h2>Cozinha</h2>
      <p>Pedidos em tempo real. Toque para avançar o status.</p>
    </div>
    <div class="row">
      <button class="btn sm ghost" data-action="kitchen-sound">${state.kitchenSound ? "Som ligado" : "Som desligado"}</button>
      <button class="btn sm ghost" data-action="kitchen-fullscreen">Tela cheia</button>
      <button class="btn sm ${state.kitchenMode ? "primary" : ""}" data-action="kitchen-mode">${state.kitchenMode ? "Sair do modo cozinha" : "Modo cozinha"}</button>
    </div>
  </div>
  ${late || lateDelivery ? `<div class="kitchen-late-banner"><strong>${late ? `${late} pedido(s) acima de ${tolerance} min` : ""}${late && lateDelivery ? " · " : ""}${lateDelivery ? `${lateDelivery} entrega(s) acima de ${deliveryTolerance} min` : ""}</strong><span>Priorize os cartões vermelhos.</span></div>` : ""}
  <div class="kitchen-kpis">
    <div class="kitchen-kpi new"><b>${newCount}</b><span>Novos</span></div>
    <div class="kitchen-kpi prep"><b>${prepCount}</b><span>Em preparo</span></div>
    <div class="kitchen-kpi ready"><b>${readyCount}</b><span>Prontos</span></div>
    <div class="kitchen-kpi late"><b>${late}</b><span>+${tolerance} min</span></div>
    <div class="kitchen-kpi late"><b>${lateDelivery}</b><span>Entregas +${deliveryTolerance} min</span></div>
  </div>
  <div class="board">
    ${columns.map((column) => {
      const list = data.orders
        .filter((order) => column.statuses.includes(order.status))
        .sort((left, right) => (left.updated_at || left.created_at) - (right.updated_at || right.created_at));
      return `<div class="column ${column.tone}">
        <div class="column-head"><h3>${column.title}</h3><span class="count">${list.length}</span></div>
        <div class="column-body">
          ${list.length
            ? list.map((order) => ticket(
              order,
              column.action(order),
              order.status === "out_for_delivery" ? deliveryTolerance : tolerance,
            )).join("")
            : `<div class="empty" style="padding:18px 6px">Nada aqui.</div>`}
        </div>
      </div>`;
    }).join("")}
  </div>`;
}

function messages(data) {
  const wa = data.whatsapp || { threads: [], stats: {} };
  const mode = state.msgMode || (wa.threads.length ? "inbox" : "outbox");
  if (mode === "inbox") return whatsappInbox(data, wa);

  const counts = {};
  data.outbox.forEach((message) => {
    if (message.status === "queued" || message.status === "blocked") {
      counts[message.theme] = (counts[message.theme] || 0) + 1;
    }
  });
  const list = state.msgTab === "all" ? data.outbox : data.outbox.filter((message) => message.theme === state.msgTab);

  return `
  <div class="page-head"><div><h2>Mensagens</h2><p>${data.metrics.unanswered} não respondida(s) em ${data.themes.length} temas.</p></div></div>
  ${waTabs(wa, "outbox")}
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

function kindBadge(kind, label) {
  const labels = {
    order: "Pedido",
    payment: "Pagamento",
    question: "Dúvida",
    complaint: "Reclamação",
    greeting: "Saudação",
    other: "Outro",
  };
  const tones = { payment: "b-ok", order: "b-info", complaint: "b-bad" };
  return `<span class="badge ${tones[kind] || "b-muted"}">${esc(label || labels[kind] || kind || "—")}</span>`;
}

function waTabs(wa, active) {
  const threads = (wa.threads || []).length;
  const outbox = (state.data?.outbox || []).length;
  return `<div class="mp-tabs" role="tablist" aria-label="Mensagens">
    <button class="tab ${active === "inbox" ? "active" : ""}" data-action="wa-mode" data-mode="inbox">Conversas${threads ? `<span class="tab-badge">${threads}</span>` : ""}</button>
    <button class="tab ${active === "outbox" ? "active" : ""}" data-action="wa-mode" data-mode="outbox">Caixa de saída${outbox ? `<span class="tab-badge">${outbox}</span>` : ""}</button>
  </div>`;
}

function menuPreview(items) {
  if (!items || !items.length) return "";
  return `<div class="wa-menu-preview">
    <div class="wa-menu-head"><strong>Prévia do cardápio</strong><span class="hint">${items.length} itens · imagens do cadastro</span></div>
    <div class="wa-menu-grid">
      ${items.map((item) => `<article class="wa-menu-item">
        ${item.image_url
          ? `<img src="${esc(item.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer">`
          : `<span class="wa-menu-ph" aria-hidden="true">${esc((item.name || "?").slice(0, 1).toUpperCase())}</span>`}
        <div class="wa-menu-body">
          <span class="wa-menu-cat">${esc(item.category || "")}</span>
          <strong>${esc(item.name || "")}</strong>
          ${item.description ? `<p>${esc(item.description)}</p>` : ""}
          <span class="wa-menu-price">${money(item.price_cents)}</span>
        </div>
      </article>`).join("")}
    </div>
  </div>`;
}

function buildMenuReply(thread) {
  const catalog = (state.data && state.data.catalog) || [];
  const categories = catalog
    .map((category) => ({ ...category, items: (category.items || []).filter((item) => item.active !== 0) }))
    .filter((category) => category.items.length);
  if (!categories.length) {
    return { text: "", items: [], error: "Nenhum item ativo no cardápio. Importe o cardápio em Ajustes." };
  }

  const normalize = (value) => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const context = (thread?.messages || [])
    .filter((message) => message.direction === "in")
    .slice(-4)
    .map((message) => message.body || "")
    .join(" ")
    .toLowerCase();
  const hints = [
    ["bebida", ["bebida", "suco", "refrigerante", "agua", "cerveja", "drink"]],
    ["sobremesa", ["sobremesa", "doce", "pudim", "bolo", "sorvete"]],
    ["porcao", ["porcao", "petisco", "fritas", "batata"]],
    ["marmita", ["marmita", "almoco", "jantar", "prato", "comida"]],
    ["lanche", ["lanche", "hamburguer", "sanduiche"]],
  ];
  let highlight = "";
  for (const [needle, words] of hints) {
    if (words.some((word) => context.includes(word))) {
      highlight = needle;
      break;
    }
  }

  const ordered = [...categories].sort((left, right) => {
    const leftMatch = highlight && normalize(left.name).includes(highlight) ? 0 : 1;
    const rightMatch = highlight && normalize(right.name).includes(highlight) ? 0 : 1;
    return leftMatch - rightMatch;
  });

  const lines = ["*Cardápio completo*", ""];
  if (highlight) {
    const featured = ordered.find((category) => normalize(category.name).includes(highlight));
    if (featured) lines.push(`Separei *${featured.name}* por conta do que você perguntou.`, "");
  }

  const used = [];
  for (const category of ordered) {
    lines.push(`*${category.name}*`);
    for (const item of category.items) {
      lines.push(`• *${item.name}* — ${money(item.price_cents)}`);
      if (item.description) lines.push(`  ${String(item.description).slice(0, 140)}`);
      used.push({ ...item, category: category.name });
    }
    lines.push("");
  }
  const policy = (state.data && state.data.payments && state.data.payments.policy) || {};
  const pixKey = policy.pix_key || "";
  if (pixKey || state.menuDeliveryPayment) {
    lines.push("", "*Pagamento*");
    if (pixKey) lines.push(`• Pix: ${pixKey} (confirmação automática)`);
    if (state.menuDeliveryPayment) lines.push("• Dinheiro ou cartão na entrega, direto para o entregador");
  }
  lines.push("Me diga os itens, a quantidade e os detalhes (sem cebola, adicional, etc.) que eu monto o pedido e envio para a cozinha.");
  return { text: lines.join("\n").trim(), items: used, error: null };
}

async function requestSuggestion(threadId) {
  if (contactKind(threadId) !== "customer") {
    toast("Marque o contato como cliente para sugerir respostas", "bad");
    return;
  }
  const token = ++state.waSuggestRequest;
  const current = state.waSuggestion;
  state.waSuggestion = {
    threadId,
    loading: true,
    text: current && current.threadId === threadId ? current.text : "",
    items: current && current.threadId === threadId ? current.items || [] : [],
    error: null,
    blocked: false,
    source: "llm",
  };
  render();
  try {
    const result = await api("/api/whatsapp/suggest", { thread_id: threadId, kind: contactKind(threadId) });
    if (token !== state.waSuggestRequest) return;
    const blocked = result.should_reply === false;
    state.waSuggestion = {
      threadId,
      loading: false,
      text: blocked ? "" : result.suggestion || "",
      items: blocked ? [] : result.items || [],
      error: blocked ? result.reason || "Sem sugestão para esta conversa." : null,
      blocked,
      source: "llm",
    };
  } catch (error) {
    if (token !== state.waSuggestRequest) return;
    state.waSuggestion = {
      threadId,
      loading: false,
      text: "",
      items: [],
      error: error.message || "Falha ao sugerir resposta",
      blocked: false,
      source: "llm",
    };
  }
  render();
  if (
    state.waSuggestion
    && state.waSuggestion.threadId === threadId
    && !state.waSuggestion.blocked
    && (state.waSuggestion.items || []).length
  ) {
    generateCard(threadId, state.waSuggestion.items);
  }
}

function maybeAutoSuggest() {
  const data = state.data;
  if (!data || !state.autoReply) return;
  if (!data.ai || !data.ai.enabled || !data.ai.configured) return;
  if (state.view !== "messages" || state.msgMode === "outbox") return;
  const threads = (data.whatsapp && data.whatsapp.threads) || [];
  if (!threads.length) return;
  const thread = threads.find((item) => item.id === state.msgThread) || threads[0];
  if (!thread) return;
  if (contactKind(thread.id) !== "customer") return;
  const current = state.waSuggestion;
  if (current && current.threadId === thread.id && (current.loading || current.text)) return;
  const messages = thread.messages || [];
  const last = messages[messages.length - 1];
  if (!last || last.direction !== "in") return;
  const lastId = last.id || "";
  if (state.waAutoSeen[thread.id] === lastId) return;
  state.waAutoSeen[thread.id] = lastId;
  requestSuggestion(thread.id);
}

function waOrderCard(order) {
  if (!order) return "";
  if (order.loading) {
    return `<div class="wa-order"><div class="wa-order-head"><strong>Analisando conversa...</strong></div></div>`;
  }
  if (order.error || order.intent === "not_order") {
    return `<div class="wa-order">
      <div class="wa-order-head"><strong>Pedido não identificado</strong></div>
      <div class="help">${esc(order.error || order.reason || "A conversa não parece um pedido.")}</div>
      <div class="row"><button class="btn ghost sm" data-action="wa-order-dismiss">Fechar</button></div>
    </div>`;
  }
  const intent = order.intent === "repeat_order"
    ? `Repetição${order.reference_order ? ` do #${order.reference_order}` : ""}`
    : order.intent === "order_update"
      ? `Atualização${order.reference_order ? ` do #${order.reference_order}` : ""}`
      : "Pedido novo";
  return `<div class="wa-order">
    <div class="wa-order-head"><strong>Pedido detectado</strong><span class="badge b-info">${esc(intent)}</span></div>
    ${order.address ? `<div class="help">Entrega: ${esc(addressText(order.address, " · "))}</div>` : ""}
    <div class="wa-order-items">
      ${(order.items || []).map((item) => `<div class="wa-order-item">
        <span>${item.qty}× ${esc(item.name)}</span>
        <span>${money((item.unit_price_cents || 0) * item.qty)}</span>
        ${item.notes ? `<small>${esc(item.notes)}</small>` : ""}
      </div>`).join("")}
    </div>
    <div class="wa-order-totals">
      <span>Subtotal ${money(order.subtotal_cents)}</span>
      ${order.delivery_fee_cents ? `<span>Entrega ${money(order.delivery_fee_cents)}</span>` : ""}
      ${order.discount_cents ? `<span>Desconto −${money(order.discount_cents)}</span>` : ""}
      <strong>Total ${money(order.total_cents)}</strong>
    </div>
    ${order.notes ? `<div class="help">${esc(order.notes)}</div>` : ""}
    <div class="row">
      <button class="btn primary sm" data-action="wa-order-commit">Criar pedido</button>
      <button class="btn ghost sm" data-action="wa-order-dismiss">Descartar</button>
    </div>
    <div class="help">Entra como rascunho em Pedidos e fica em A receber. A cozinha só recebe depois do pagamento confirmado; os detalhes (sem cebola, adicionais) seguem com os itens.</div>
  </div>`;
}

function waKindNotice(kind) {
  if (kind === "customer") {
    return `<div class="wa-suggest-bar"><span class="hint">Cliente sem sugestão disponível: ative o LLM ou importe o cardápio em Ajustes.</span></div>`;
  }
  const label = kind === "supplier" ? "Fornecedor" : kind === "other" ? "Outro contato" : "Contato não classificado";
  return `<div class="wa-suggest-bar"><span class="hint">${label}: sugestões de resposta desativadas. Marque como cliente para liberar.</span></div>`;
}

async function generateCard(threadId, items) {
  state.waCard = { threadId, loading: true };
  render();
  try {
    const result = await api("/api/whatsapp/menu-card", {
      thread_id: threadId,
      item_ids: (items || []).map((item) => item.id).filter(Boolean),
    });
    state.waCard = { threadId, loading: false, url: result.url, path: result.path, count: result.items };
  } catch (error) {
    state.waCard = { threadId, loading: false, error: error.message || "Falha ao gerar a imagem" };
  }
  render();
}

function waSuggestBox(thread, suggestion, aiReady) {
  if (!suggestion) {
    return `<div class="wa-suggest-bar">
      <div class="row">
        <button class="btn sm" data-action="wa-menu" data-id="${esc(thread.id)}">${icon("menu", 14)} Montar cardápio</button>
        ${aiReady ? `<button class="btn sm" data-action="wa-suggest" data-id="${esc(thread.id)}">${icon("spark", 14)} Sugerir resposta</button>` : ""}
      </div>
      <label class="switch">
        <input type="checkbox" id="menu-delivery-pay" ${state.menuDeliveryPayment ? "checked" : ""}>
        <span class="track"></span>
        <span>Pagamento ao entregador</span>
      </label>
    </div>`;
  }
  if (suggestion.loading) {
    return `<div class="wa-suggest-bar"><span class="hint">Gerando sugestão...</span><button class="btn sm ghost" disabled>${icon("spark", 14)} Gerando</button></div>`;
  }
  if (suggestion.blocked) {
    return `<div class="wa-suggest-bar">
      <span class="hint">${esc(suggestion.error || "Sem sugestão para esta conversa.")}</span>
      ${aiReady ? `<button class="btn sm ghost" data-action="wa-suggest" data-id="${esc(thread.id)}">${icon("spark", 14)} Tentar de novo</button>` : ""}
    </div>`;
  }
  const card = state.waCard && state.waCard.threadId === thread.id ? state.waCard : null;
  return `<div class="wa-suggest">
    <div class="wa-suggest-head"><strong>Sugestão de resposta</strong><span class="hint">revise antes de enviar</span></div>
    ${menuPreview(suggestion.items || [])}
    ${card ? `<div class="wa-card-preview">
      ${card.loading
        ? `<div class="help">Gerando imagem do cardápio...</div>`
        : card.url
          ? `<img src="${esc(card.url)}" alt="Cardápio em imagem">
             <div class="row">
               <button class="btn primary sm" data-action="wa-card-paste" data-id="${esc(thread.id)}">Anexar imagem no WhatsApp</button>
               <a class="btn sm ghost" href="${esc(card.url)}" download="cardapio.png">Baixar</a>
             </div>
             <div class="help">A imagem vai como anexo. O texto pode ir como legenda ou em seguida.</div>`
          : `<div class="help" style="color:var(--bad)">${esc(card.error || "Falha ao gerar a imagem")}</div>`}
    </div>` : ""}
    <textarea class="textarea" id="wa-suggest-text" rows="4" placeholder="A sugestão aparece aqui">${esc(suggestion.text || "")}</textarea>
    ${suggestion.error ? `<div class="help" style="color:var(--bad)">${esc(suggestion.error)}</div>` : ""}
    <div class="row">
      <button class="btn primary sm" data-action="wa-fill" data-id="${esc(thread.id)}">Usar e preencher</button>
      <button class="btn ghost sm" data-action="wa-copy" data-id="${esc(thread.id)}">Copiar</button>
      <button class="btn ghost sm" data-action="wa-paste" data-id="${esc(thread.id)}">Colar no WhatsApp</button>
      <button class="btn ghost sm" data-action="wa-card" data-id="${esc(thread.id)}">${card && card.url ? "Gerar outra imagem" : "Gerar imagem"}</button>
      ${aiReady ? `<button class="btn ghost sm" data-action="wa-suggest" data-id="${esc(thread.id)}">Gerar outra</button>` : ""}
      <button class="btn ghost sm" data-action="wa-menu" data-id="${esc(thread.id)}">Montar cardápio</button>
      ${suggestion.source === "menu" ? `<label class="switch">
        <input type="checkbox" id="menu-delivery-pay" ${state.menuDeliveryPayment ? "checked" : ""}>
        <span class="track"></span>
        <span>Pagamento ao entregador</span>
      </label>` : ""}
      <button class="btn ghost sm" data-action="wa-dismiss">Descartar</button>
    </div>
  </div>`;
}

function whatsappInbox(data, wa) {
  const threads = wa.threads || [];
  const stats = wa.stats || {};
  const byKind = stats.by_kind || {};
  const selected = threads.find((thread) => thread.id === state.msgThread) || threads[0];
  const suggestion = selected && state.waSuggestion && state.waSuggestion.threadId === selected.id ? state.waSuggestion : null;
  const kind = selected ? contactKind(selected.id) : "unknown";
  const aiReady = Boolean(data.ai && data.ai.enabled && data.ai.configured);
  const catalogItems = (data.catalog || []).reduce(
    (total, category) => total + (category.items || []).filter((item) => item.active !== 0).length,
    0,
  );
  const canSuggest = Boolean(selected && kind === "customer" && (aiReady || catalogItems > 0));
  const chips = [
    ["order", "Pedidos"],
    ["payment", "Pagamentos"],
    ["question", "Dúvidas"],
    ["complaint", "Reclamações"],
  ].map(([kind, label]) => `<span class="chip">${kindBadge(kind)} ${byKind[kind] || 0}</span>`).join("");

  return `
  <div class="page-head">
    <div><h2>Mensagens</h2><p>Conversas lidas do WhatsApp Web e triagem automática.</p></div>
    <div class="hint muted-2">${stats.inbound || 0} recebidas · ${stats.attention || 0} para olhar${stats.needs_reply ? ` · <strong style="color:var(--warn)">${stats.needs_reply} esperando</strong>` : ""}</div>
  </div>
  ${waTabs(wa, "inbox")}
  ${threads.length ? `
    <div class="chips" style="margin-bottom:14px">${chips}</div>
    <div class="inbox-grid">
      <div class="conv-list">
        ${threads.map((thread) => `
          <button class="conv-item ${selected && selected.id === thread.id ? "active" : ""}" data-action="wa-thread" data-id="${esc(thread.id)}">
            <span class="conv-top">
              <strong>${esc(thread.customer)}</strong>
              ${thread.attention ? `<span class="wa-attention" title="Precisa de atenção"></span>` : ""}
              <time>${clockTime(thread.last_at)}</time>
            </span>
            <span class="conv-last">${esc(thread.last_body || "")}</span>
            <span class="conv-bottom">${kindBadge(thread.last_kind)} ${thread.supervisor && thread.supervisor.needs_reply ? `<span class="badge b-warn" title="${esc(thread.supervisor.label || "Precisa de resposta")}${thread.supervisor.reason ? " · " + esc(thread.supervisor.reason) : ""}${thread.supervisor.reply ? " · sugestão: " + esc(thread.supervisor.reply) : ""}">esperando</span>` : ""}${thread.supervisor && thread.supervisor.status === "closing" ? `<span class="badge b-ok">fechado</span>` : ""} <span class="muted-2">${thread.count} mensagem(ns)</span></span>
          </button>`).join("")}
      </div>
      <div class="card">
        <div class="card-head">
          <div><h3>${esc(selected?.customer || "")}</h3><span class="hint">${esc(selected?.phone || "")}</span></div>
          ${selected ? `<select class="input wa-kind-select" data-action="wa-kind" data-id="${esc(selected.id)}" aria-label="Tipo de contato">
            <option value="unknown" ${kind === "unknown" ? "selected" : ""}>Classificar contato</option>
            <option value="customer" ${kind === "customer" ? "selected" : ""}>Cliente</option>
            <option value="supplier" ${kind === "supplier" ? "selected" : ""}>Fornecedor</option>
            <option value="other" ${kind === "other" ? "selected" : ""}>Outro</option>
          </select>` : ""}
          ${selected ? `<button class="btn sm ghost" data-action="wa-open" data-id="${esc(selected.id)}">Abrir no WhatsApp</button>` : ""}
        </div>
        ${canSuggest ? waSuggestBox(selected, suggestion, aiReady) : selected ? waKindNotice(kind) : ""}
        ${data.features?.order_detect && aiReady && selected && kind === "customer" ? `<div class="wa-order-bar">
          <span class="hint">Transforme a conversa em pedido com itens, quantidades e observações.</span>
          <button class="btn sm" data-action="wa-order-detect" data-id="${esc(selected.id)}">Detectar pedido</button>
        </div>` : ""}
        ${state.waOrder && selected && state.waOrder.threadId === selected.id ? waOrderCard(state.waOrder) : ""}
        <div class="wa-messages">
          ${(selected?.messages || []).map((message) => `
            <div class="wa-msg ${message.direction === "out" ? "out" : "in"} ${message.needs_attention ? "attention" : ""}">
              <header>
                <span>${esc(message.author || (message.direction === "out" ? "atendente" : selected.customer))}</span>
                <time>${clockTime(message.sent_at)}</time>
              </header>
              <p>${esc(message.body)}</p>
              <div class="wa-kind">${kindBadge(message.kind, message.kind_label)}<span class="muted-2">${message.classifier === "llm" ? "LLM" : "regras"} · ${Math.round((message.confidence || 0) * 100)}%</span></div>
            </div>`).join("") || `<div class="wa-empty">Sem mensagens nesta conversa.</div>`}
        </div>
      </div>
    </div>`
    : `<div class="card"><div class="wa-empty"><strong>Nenhuma conversa lida</strong>Abra uma conversa no WhatsApp Web para ler as mensagens aqui.</div></div>`}`;
}

function menu(data) {
  const total = data.catalog.reduce((sum, category) => sum + category.items.length, 0);
  const active = data.catalog.reduce(
    (sum, category) => sum + (category.items || []).filter((item) => item.active).length,
    0,
  );
  const thumb = (item) => item.image_url
    ? `<img class="cat-thumb" src="${esc(item.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer" width="52" height="52">`
    : `<span class="cat-thumb empty" aria-hidden="true">${esc((item.name || "?").slice(0, 1).toUpperCase())}</span>`;
  return `
  <div class="page-head">
    <div><h2>Cardápio</h2><p>${data.catalog.length} categorias · ${active} ativos de ${total} itens</p></div>
    <div class="row">${data.features?.menu_assistant && data.ai?.enabled && data.ai?.configured ? `<button class="btn" data-action="ma-open">Assistente de cardápio</button>` : ""}<button class="btn primary" data-action="kc-open">Importar cardápio</button></div>
  </div>
  <div class="note"><span>${icon("menu", 18)}</span><div>Ative ou desative um prato quando faltar. Itens desativados continuam cadastrados, mas não aparecem no cardápio do WhatsApp nem nas sugestões.</div></div>
  <div class="cat-grid">
    ${data.catalog.length ? data.catalog.map((category) => `<div class="cat">
      <div class="cat-head"><h3>${esc(category.name)}</h3><span class="muted-2" style="font-size:11.5px">${category.items.length} itens</span></div>
      <div class="cat-items">
        ${category.items.map((item) => `<div class="cat-item ${item.active ? "" : "is-off"}">
          ${thumb(item)}
          <div>
            <div class="name">${esc(item.name)} ${item.active ? "" : `<span class="badge b-warn">Indisponível</span>`}</div>
            <div class="desc">${esc(item.description || "")}${item.station ? ` · ${esc(item.station)}` : ""}</div>
          </div>
          <div class="cat-side">
            <div class="price">${money(item.price_cents)}</div>
            <button class="btn sm ${item.active ? "ghost" : "primary"}" data-action="item-toggle" data-id="${esc(item.id)}" data-active="${item.active ? "1" : "0"}">${item.active ? "Desativar" : "Ativar"}</button>
          </div>
        </div>`).join("")}
      </div>
    </div>`).join("") : `<div class="card"><div class="empty"><strong>Cardápio vazio</strong>Importe um cardápio do KiCardápio para começar.<div style="margin-top:14px"><button class="btn primary" data-action="kc-open">Importar cardápio</button></div></div></div>`}
  </div>`;
}

function payments(data, embedded = false) {
  const policy = data.payments.policy;
  const manual = policy.mode === "manual";
  return `
  ${embedded ? "" : `<div class="page-head"><div><h2>Pagamentos</h2><p>Escolha como o pagamento é confirmado.</p></div></div>`}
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
          <label>Chave Pix</label>
          <input class="input" id="pix-key" value="${esc(policy.pix_key || "")}" placeholder="telefone, e-mail, CPF/CNPJ ou aleatória">
          <div class="help">Enviada nas respostas de pagamento. No Mercado Pago a confirmação é automática; não peça comprovante.</div>
        </div>

        <label class="switch" style="margin-top:14px">
          <input type="checkbox" id="manual-confirm" ${policy.manual_confirmation ? "checked" : ""}>
          <span class="track"></span>
          <span>Aceitar confirmação manual (dinheiro/cartão)</span>
        </label>
        <div class="help">No Mercado Pago, o Pix continua automático. Esta opção libera dinheiro/cartão na entrega e inicia o pedido quando o atendente confirmar.</div>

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
        </tr>`).join("") : `<tr><td colspan="5"><div class="empty">Nenhuma cobrança ainda. Gere uma a partir de um pedido em rascunho ou aguardando pagamento.</div></td></tr>`}
      </tbody>
    </table>
  </div>`;
}

function mpTabs() {
  const pending = Number(state.data?.expenses?.uncategorized_pj || 0);
  return `<div class="mp-tabs" role="tablist" aria-label="Mercado Pago">
    <button class="tab ${state.mpTab === "in" ? "active" : ""}" data-action="mp-tab" data-tab="in" role="tab" aria-selected="${state.mpTab === "in"}">Recebimentos</button>
    <button class="tab ${state.mpTab === "out" ? "active" : ""}" data-action="mp-tab" data-tab="out" role="tab" aria-selected="${state.mpTab === "out"}">Gastos${pending ? `<span class="tab-badge">${pending}</span>` : ""}</button>
  </div>`;
}

function mp(data) {
  return state.mpTab === "out" ? expensesView() : mpIncoming(data);
}

function mpIncoming(data) {
  const panel = state.mpData && state.mpData.period_days === state.mpDays ? state.mpData : data.mp;
  const configured = panel.configured;
  const source = panel.source;

  if (source === "empty") {
    return `
    <div class="page-head"><div><h2>Mercado Pago</h2><p>Transações Pix da conta, independentes dos pedidos.</p></div></div>
    ${mpTabs()}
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

  ${mpTabs()}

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

/* ── gastos ─────────────────────────────────────────────────────────────── */

function todayISO() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function parseMoneyInput(value) {
  let text = String(value || "").replace(/[^\d,.-]/g, "").trim();
  if (!text) return null;
  const negative = text.startsWith("-") || (text.startsWith("(") && text.endsWith(")"));
  text = text.replace(/[()-]/g, "");
  if (text.includes(",") && text.includes(".")) {
    text = text.lastIndexOf(",") > text.lastIndexOf(".")
      ? text.replace(/\./g, "").replace(",", ".")
      : text.replace(/,/g, "");
  } else if (text.includes(",")) {
    text = text.replace(",", ".");
  }
  const number = Number(text);
  if (!Number.isFinite(number) || number <= 0) return null;
  const cents = Math.round(number * 100);
  return negative ? null : cents;
}

function personBadge(type) {
  const map = {
    pj: ["PJ", "b-info", "Pessoa jurídica"],
    pf: ["PF", "b-warn", "Pessoa física"],
    unknown: ["—", "b-muted", "Não identificado"],
  };
  const [label, tone, title] = map[type] || map.unknown;
  return `<span class="badge ${tone}" title="${title}">${label}</span>`;
}

function categoryOptions(selected = "", allowEmpty = true) {
  const categories = state.exData?.categories || [];
  const empty = allowEmpty ? `<option value="">Sem categoria</option>` : "";
  return empty + categories.map((category) =>
    `<option value="${esc(category.id)}" ${category.id === selected ? "selected" : ""}>${esc(category.name)}</option>`
  ).join("");
}

function vendorDatalist() {
  const vendors = state.exData?.vendors || [];
  return `<datalist id="ex-vendor-list">${vendors.map((vendor) =>
    `<option value="${esc(vendor.name)}" data-doc="${esc(vendor.document || "")}" data-category="${esc(vendor.default_category_id || "")}" data-person="${esc(vendor.person_type)}"></option>`
  ).join("")}</datalist>`;
}

function ensureExpenses() {
  if (state.exData) return;
  loadExpenses(state.exDays, { quiet: true });
}

function applyExpenseStats(result) {
  state.exData = result;
  if (state.data?.expenses && result?.totals) {
    state.data.expenses.uncategorized_pj = result.totals.uncategorized_pj;
    state.data.expenses.month_count = result.totals.count;
    state.data.expenses.month_cents = result.totals.amount_cents;
  }
}

function expenseFilterPayload() {
  return {
    days: state.exDays,
    person: state.exPerson !== "all" ? state.exPerson : null,
    category: state.exCategory !== "all" ? state.exCategory : null,
    query: state.exQuery || null,
  };
}

async function loadExpenses(days = state.exDays, { quiet = false } = {}) {
  const requestId = (state.exRequestId = (state.exRequestId || 0) + 1);
  try {
    const params = new URLSearchParams({ days: String(days) });
    if (state.exPerson !== "all") params.set("person", state.exPerson);
    if (state.exCategory !== "all") params.set("category", state.exCategory);
    if (state.exQuery) params.set("query", state.exQuery);
    const response = await fetch(`/api/expenses?${params.toString()}`, { cache: "no-store" });
    if (!response.ok) throw new Error("Falha ao carregar gastos");
    const data = await response.json();
    if (requestId !== state.exRequestId) return;
    state.exDays = days;
    state.exData = data;
    render();
  } catch (error) {
    if (requestId === state.exRequestId && !quiet) toast(error.message || "Falha ao carregar gastos", "bad");
  }
}

function expensesView() {
  const ex = state.exData;
  const head = `
  <div class="page-head">
    <div><h2>Mercado Pago</h2><p>Recebimentos e saídas da operação.</p></div>
    <div class="row">
      <button class="btn" data-action="ex-import">Importar extrato</button>
      <button class="btn primary" data-action="ex-new">Lançar gasto</button>
    </div>
  </div>
  ${mpTabs()}`;

  if (!ex) {
    setTimeout(ensureExpenses, 0);
    return `${head}<div class="card"><div class="empty"><strong>Carregando gastos</strong>Lendo as saídas do período.</div></div>`;
  }

  const totals = ex.totals;
  const maxCategory = Math.max(1, ...ex.by_category.map((item) => item.amount_cents));
  const maxSeries = Math.max(1, ...ex.series.map((item) => item.amount_cents));
  const personTotal = Math.max(1, totals.amount_cents);
  const percent = (value) => Math.round((100 * value) / personTotal);

  const categoryRows = ex.by_category.length
    ? ex.by_category.map((item) => {
      const categoryId = item.id === "none" ? "uncategorized" : item.id;
      return `
      <button class="cat-row ${state.exCategory === categoryId ? "active" : ""}" data-action="ex-category" data-id="${esc(item.id)}">
        <span class="cat-name">${esc(item.name)}<small>${item.count}</small></span>
        <span class="cat-bar"><i style="width:${Math.max(2, Math.round((100 * item.amount_cents) / maxCategory))}%"></i></span>
        <span class="cat-val">${money(item.amount_cents)}</span>
      </button>`;
    }).join("")
    : `<div class="empty" style="padding:22px">Sem saídas no período.</div>`;

  const vendorRows = ex.by_vendor.length
    ? ex.by_vendor.map((item) => `
      <div class="vendor-row">
        <div class="vendor-id"><strong>${esc(item.name)}</strong><span>${item.count} lançamento(s)</span></div>
        ${personBadge(item.person_type)}
        <span class="num">${money(item.amount_cents)}</span>
      </div>`).join("")
    : `<div class="empty" style="padding:22px">Nenhum fornecedor identificado.</div>`;

  const rows = ex.expenses.length
    ? ex.expenses.map((item) => `
      <tr class="${item.person_type === "pj" && !item.category_id ? "row-alert" : ""}">
        <td data-label="Data" class="muted-2 nowrap">${new Date(item.date).toLocaleDateString("pt-BR")}</td>
        <td data-label="Descrição">${esc(item.description)}<div class="mono muted-2" style="font-size:10.5px">${item.provider === "mercadopago_csv" ? "extrato MP" : "manual"}</div></td>
        <td data-label="Fornecedor">${esc(item.vendor_name || item.counterparty_name || "—")}</td>
        <td data-label="Documento" class="mono" style="font-size:11px">${esc(item.document_formatted || "—")}</td>
        <td data-label="Tipo">${personBadge(item.person_type)}</td>
        <td data-label="Categoria">${item.category_name ? `<span class="badge b-soft">${esc(item.category_name)}</span>` : `<span class="badge b-warn">Sem categoria</span>`}</td>
        <td data-label="Valor" class="num strong">${money(item.amount_cents)}</td>
        <td data-label=""><button class="btn sm ghost" data-action="ex-classify" data-id="${esc(item.id)}">Classificar</button></td>
      </tr>`).join("")
    : `<tr><td colspan="8"><div class="empty">Nenhum gasto no período. Importe o extrato do Mercado Pago ou lance um gasto manual.</div></td></tr>`;

  return `${head}

  <div class="toolbar">
    ${[7, 30, 90].map((days) => `<button class="chip ${state.exDays === days ? "active" : ""}" data-action="ex-period" data-days="${days}">${days} dias</button>`).join("")}
    <span class="toolbar-sep"></span>
    ${[["all", "Todos"], ["pj", "PJ"], ["pf", "PF"], ["unknown", "Sem tipo"]].map(([value, label]) =>
      `<button class="chip ${state.exPerson === value ? "active" : ""}" data-action="ex-person" data-person="${value}">${label}</button>`
    ).join("")}
    <button class="chip ${state.exCategory === "uncategorized" ? "active" : ""}" data-action="ex-category" data-id="uncategorized">Sem categoria</button>
    <input class="input" id="ex-search" placeholder="Buscar descrição, fornecedor ou documento" value="${esc(state.exQuery)}" style="max-width:320px;margin-left:auto">
  </div>

  ${totals.uncategorized_pj ? `<div class="note warn"><span>${icon("info", 18)}</span><div><strong>${totals.uncategorized_pj} gasto(s) para CNPJ sem categoria</strong> · ${money(totals.uncategorized_pj_cents)}. Categorize para fechar o mês.</div></div>` : ""}

  <div class="mp-kpis">
    ${kpi("Total gasto", money(totals.amount_cents), `${totals.count} lançamentos`, "money")}
    ${kpi("Pessoa jurídica", money(totals.pj_cents), `${percent(totals.pj_cents)}% do total`, "orders")}
    ${kpi("Pessoa física", money(totals.pf_cents), `${percent(totals.pf_cents)}% do total`, "info")}
    ${kpi("Ticket médio", money(totals.average_cents), "por saída", "orders")}
    ${kpi("Sem categoria", count(totals.uncategorized), `${totals.uncategorized_pj} de CNPJ`, "info")}
    ${kpi("Importados", count(totals.imported), "do extrato do MP", "refresh")}
  </div>

  <div class="exp-grid">
    <div class="card">
      <div class="card-head"><h3>Por categoria</h3><span class="row" style="gap:8px">
        <button class="btn sm ghost" data-action="ex-rules">Regras</button>
        <button class="btn sm ghost" data-action="ex-categories">Categorias</button>
      </span></div>
      <div class="card-body"><div class="cat-list">${categoryRows}</div></div>
    </div>
    <div class="card">
      <div class="card-head"><h3>Quem recebeu</h3><span class="hint">${ex.period_days} dias</span></div>
      <div class="card-body">
        <div class="person-split">
          <div class="person-row"><span class="p-dot pj"></span><span>Pessoa jurídica</span><strong>${money(totals.pj_cents)}</strong></div>
          <div class="person-row"><span class="p-dot pf"></span><span>Pessoa física</span><strong>${money(totals.pf_cents)}</strong></div>
          <div class="person-row"><span class="p-dot unknown"></span><span>Não identificado</span><strong>${money(totals.unknown_cents)}</strong></div>
        </div>
        <div class="section-label" style="margin-top:18px">Fornecedores</div>
        <div class="vendor-list">${vendorRows}</div>
      </div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Saídas do período</h3><span class="hint">${ex.expenses.length} lançamento(s)</span></div>
    <div class="table-scroll">
      <table class="table" id="ex-table">
        <thead><tr><th>Data</th><th>Descrição</th><th>Fornecedor</th><th>Documento</th><th>Tipo</th><th>Categoria</th><th>Valor</th><th></th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-head"><h3>Últimos 14 dias</h3><span class="hint">saídas por dia</span></div>
    <div class="card-body"><div class="chart">${ex.series.map((point) => `
      <div class="bar" title="${point.label}: ${money(point.amount_cents)}">
        <i style="height:${Math.max(2, Math.round((100 * point.amount_cents) / maxSeries))}%"></i>
        <span>${point.label}</span>
      </div>`).join("")}</div></div>
  </div>

  <p class="muted-2" style="font-size:11.5px;margin-top:14px">Saídas importadas do relatório <strong>Dinheiro em conta</strong> do Mercado Pago. Lançamentos manuais ficam neste console. Gastos para CNPJ exigem categoria.</p>`;
}

function exNewModal() {
  const body = `
    <div class="form-grid">
      <label class="field"><span>Descrição</span><input class="input" id="ex-desc" placeholder="Ex.: Cerveja Brahma 30x" autocomplete="off"></label>
      <label class="field"><span>Valor (R$)</span><input class="input" id="ex-amount" inputmode="decimal" placeholder="0,00" autocomplete="off"></label>
      <label class="field"><span>Data</span><input class="input" id="ex-date" type="date" value="${todayISO()}"></label>
      <label class="field"><span>Categoria</span><select class="input" id="ex-category">${categoryOptions()}</select></label>
      <label class="field"><span>Fornecedor</span><input class="input" id="ex-vendor" list="ex-vendor-list" placeholder="Nome ou razão social" autocomplete="off">${vendorDatalist()}</label>
      <label class="field"><span>CPF/CNPJ</span><input class="input" id="ex-doc" placeholder="Somente números ou formatado" autocomplete="off"></label>
      <label class="field"><span>Tipo</span><select class="input" id="ex-person">
        <option value="">Automático pelo documento</option>
        <option value="pj">Pessoa jurídica</option>
        <option value="pf">Pessoa física</option>
      </select></label>
      <label class="field"><span>Observações</span><input class="input" id="ex-notes" placeholder="Opcional" autocomplete="off"></label>
    </div>
    <label class="check-row"><input type="checkbox" id="ex-rule"> Criar regra automática com esta descrição</label>
    <p class="hint">Todo gasto para CNPJ precisa de categoria. O tipo é detectado pelo documento: 14 dígitos = CNPJ, 11 = CPF.</p>`;

  openModal({
    title: "Lançar gasto",
    body,
    confirmLabel: "Salvar gasto",
    onConfirm: async () => {
      const amount = parseMoneyInput($("#ex-amount").value);
      if (!amount) throw new Error("Informe um valor válido");
      const result = await api("/api/expenses/manual", {
        description: $("#ex-desc").value.trim(),
        amount_cents: amount,
        date: $("#ex-date").value,
        category_id: $("#ex-category").value || null,
        vendor_name: $("#ex-vendor").value.trim() || null,
        vendor_document: $("#ex-doc").value.trim() || null,
        person_type: $("#ex-person").value || null,
        notes: $("#ex-notes").value.trim() || null,
        create_rule: $("#ex-rule").checked,
        ...expenseFilterPayload(),
      });
      applyExpenseStats(result);
      render();
      toast("Gasto lançado", "ok");
    },
  });

  setTimeout(() => {
    $("#ex-vendor")?.addEventListener("change", () => {
      const value = $("#ex-vendor").value;
      const option = [...document.querySelectorAll("#ex-vendor-list option")].find((item) => item.value === value);
      if (!option) return;
      if (option.dataset.doc) $("#ex-doc").value = option.dataset.doc;
      if (option.dataset.category) $("#ex-category").value = option.dataset.category;
      if (option.dataset.person && option.dataset.person !== "unknown") $("#ex-person").value = option.dataset.person;
    });
  }, 0);
}

function exClassifyModal(expense) {
  const body = `
    <div class="classify-head">
      <div><strong>${esc(expense.description)}</strong><span>${new Date(expense.date).toLocaleDateString("pt-BR")} · ${money(expense.amount_cents)}</span></div>
      ${personBadge(expense.person_type)}
    </div>
    <div class="form-grid">
      <label class="field"><span>Categoria</span><select class="input" id="ex-category">${categoryOptions(expense.category_id)}</select></label>
      <label class="field"><span>Tipo</span><select class="input" id="ex-person">
        <option value="">Automático</option>
        <option value="pj" ${expense.person_type === "pj" ? "selected" : ""}>Pessoa jurídica</option>
        <option value="pf" ${expense.person_type === "pf" ? "selected" : ""}>Pessoa física</option>
      </select></label>
      <label class="field"><span>Fornecedor</span><input class="input" id="ex-vendor" list="ex-vendor-list" value="${esc(expense.vendor_name || expense.counterparty_name || "")}" autocomplete="off">${vendorDatalist()}</label>
      <label class="field"><span>CPF/CNPJ</span><input class="input" id="ex-doc" value="${esc(expense.document_formatted || "")}" autocomplete="off"></label>
    </div>
    <label class="check-row"><input type="checkbox" id="ex-rule"> Criar regra automática para gastos parecidos</label>
    <p class="hint">Gasto para CNPJ precisa de categoria. A regra usa a descrição deste lançamento.</p>`;

  openModal({
    title: "Classificar gasto",
    body,
    confirmLabel: "Salvar classificação",
    onConfirm: async () => {
      const result = await api(`/api/expenses/${expense.id}/classify`, {
        category_id: $("#ex-category").value || null,
        vendor_name: $("#ex-vendor").value.trim() || null,
        vendor_document: $("#ex-doc").value.trim() || null,
        person_type: $("#ex-person").value || null,
        create_rule: $("#ex-rule").checked,
        ...expenseFilterPayload(),
      });
      applyExpenseStats(result);
      render();
      toast("Gasto classificado", "ok");
    },
  });

  setTimeout(() => {
    $("#ex-vendor")?.addEventListener("change", () => {
      const value = $("#ex-vendor").value;
      const option = [...document.querySelectorAll("#ex-vendor-list option")].find((item) => item.value === value);
      if (!option) return;
      if (option.dataset.doc) $("#ex-doc").value = option.dataset.doc;
      if (option.dataset.category && !$("#ex-category").value) $("#ex-category").value = option.dataset.category;
      if (option.dataset.person && option.dataset.person !== "unknown") $("#ex-person").value = option.dataset.person;
    });
  }, 0);
}

async function fileToBase64(file) {
  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(index, index + chunk));
  }
  return btoa(binary);
}

async function importExpenseFile(file) {
  if (!file) return;
  if (file.size > 4 * 1024 * 1024) throw new Error("Arquivo maior que 4 MB");
  const content = await fileToBase64(file);
  const result = await api("/api/expenses/import", { content_base64: content, ...expenseFilterPayload() });
  applyExpenseStats(result);
  render();
  closeModal();
  const summary = result.result;
  toast(
    `${summary.created} gasto(s) importado(s)` +
      (summary.updated ? `, ${summary.updated} atualizado(s)` : "") +
      (summary.skipped ? `, ${summary.skipped} linha(s) ignorada(s)` : ""),
    "ok"
  );
}

function exImportModal() {
  openModal({
    title: "Importar extrato",
    body: `
      <ol class="steps-list">
        <li>No Mercado Pago, abra <strong>Relatórios e faturamento</strong> e gere o relatório <strong>Dinheiro em conta</strong>.</li>
        <li>Baixe o arquivo CSV do período.</li>
        <li>Selecione o arquivo aqui. Saídas são importadas; vendas e entradas são ignoradas.</li>
      </ol>
      <p class="hint">O arquivo fica no seu computador. O anota.aqui só lê as colunas de saída do relatório.</p>
      <div class="row" style="margin-top:14px">
        <a class="btn sm ghost" href="https://www.mercadopago.com.br/balance/reports/settlement_v2" target="_blank" rel="noreferrer">Abrir relatórios</a>
        <button class="btn sm primary" data-action="ex-pick-file">Selecionar CSV</button>
      </div>
      <input type="file" id="ex-file" accept=".csv,text/csv" hidden>`,
    confirmLabel: "Fechar",
    cancelLabel: null,
    onConfirm: async () => {},
  });

  setTimeout(() => {
    $("#ex-file")?.addEventListener("change", async (event) => {
      try {
        await importExpenseFile(event.target.files?.[0]);
      } catch (error) {
        toast(error.message || "Falha ao importar", "bad");
      }
    });
  }, 0);
}

function exCategoriesModal() {
  const categories = state.exData?.categories || [];
  openModal({
    title: "Categorias de gasto",
    body: `
      <div class="manage-list">
        ${categories.map((category) => `
          <div class="manage-row">
            <span>${esc(category.name)}</span>
            <button class="icon-btn" data-action="ex-del-category" data-id="${esc(category.id)}" aria-label="Remover categoria" title="Remover">${icon("close", 13)}</button>
          </div>`).join("")}
      </div>
      <div class="row" style="margin-top:14px">
        <input class="input" id="ex-new-category" placeholder="Nova categoria" autocomplete="off">
        <button class="btn sm" data-action="ex-add-category">Adicionar</button>
      </div>`,
    confirmLabel: "Fechar",
    cancelLabel: null,
    onConfirm: async () => {},
  });
}

function exRulesModal() {
  const rules = state.exData?.rules || [];
  openModal({
    title: "Regras automáticas",
    body: `
      <p class="hint">Quando a descrição contém a palavra, o gasto entra na categoria.</p>
      <div class="manage-list">
        ${rules.map((rule) => `
          <div class="manage-row">
            <span><code>${esc(rule.pattern)}</code> → ${esc(rule.category_name)}</span>
            <button class="icon-btn" data-action="ex-del-rule" data-id="${esc(rule.id)}" aria-label="Remover regra" title="Remover">${icon("close", 13)}</button>
          </div>`).join("")}
      </div>
      <div class="row" style="margin-top:14px">
        <input class="input" id="ex-rule-pattern" placeholder="Palavra-chave" autocomplete="off">
        <select class="input" id="ex-rule-category" style="max-width:200px">${categoryOptions("", false)}</select>
        <button class="btn sm" data-action="ex-add-rule">Adicionar</button>
      </div>`,
    confirmLabel: "Fechar",
    cancelLabel: null,
    onConfirm: async () => {},
  });
}

function kcModal() {
  if (!state.kc.preview) {
    openModal({
      title: "Adicionar restaurante",
      body: `
        <label class="field">
          <span>Link do cardápio no KiCardápio</span>
          <input class="input" id="kc-url" placeholder="https://kicardapio.com.br/toca-do-sabor" value="${esc(state.kc.url)}" autocomplete="off">
        </label>
        <p class="hint">O importador lê categorias, itens, descrições e preços públicos. O link precisa ser do kicardapio.com.br.</p>`,
      confirmLabel: "Buscar cardápio",
      onConfirm: async () => {
        const url = ($("#kc-url").value || "").trim();
        if (!url) throw new Error("Informe o link do cardápio");
        const result = await api("/api/catalog/preview", { url });
        state.kc = { url, preview: result.preview };
        setTimeout(() => kcModal(), 120);
      },
    });
    setTimeout(() => $("#kc-url")?.focus(), 60);
    return;
  }

  const preview = state.kc.preview;
  const sample = (preview.sample || []).map((item) => `
    <div class="manage-row">
      <span class="manage-item">
        ${item.image_url ? `<img class="manage-thumb" src="${esc(item.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : ""}
        <span>${esc(item.name)}${item.category ? ` <small class="muted-2">· ${esc(item.category)}</small>` : ""}</span>
      </span>
      <span class="num">${money(item.price_cents)}</span>
    </div>`).join("");

  openModal({
    title: "Importar cardápio",
    body: `
      <div class="classify-head">
        <div>
          <strong>${esc(preview.restaurant.name || "Restaurante")}</strong>
          <span>${preview.counts.categories} categorias · ${preview.counts.items} itens</span>
        </div>
        <span class="badge b-info">KiCardápio</span>
      </div>
      <div class="manage-list" style="margin-top:12px">${sample}</div>
      <div class="mode-picker">
        ${[
          ["merge", "Mesclar", "Atualiza itens existentes e adiciona os novos; mantém o restante do cardápio."],
          ["replace", "Substituir", "Apaga o cardápio atual e importa este. O histórico dos pedidos é preservado."],
          ["duplicate", "Duplicar", "Mantém o cardápio atual e cria uma cópia separada deste restaurante."],
        ].map(([value, label, description]) => `
          <label class="mode-option">
            <input type="radio" name="kc-mode" value="${value}" ${value === "merge" ? "checked" : ""}>
            <span><strong>${label}</strong><small>${description}</small></span>
          </label>`).join("")}
      </div>
      <p class="hint">${esc(preview.limitations || "")}</p>
      <button class="btn sm ghost" data-action="kc-reset">Trocar link</button>`,
    confirmLabel: "Importar",
    onConfirm: async () => {
      const mode = document.querySelector('input[name="kc-mode"]:checked')?.value || "merge";
      const result = await api("/api/catalog/import", { url: state.kc.url, mode });
      const stats = result.result;
      state.kc = { url: state.kc.url, preview: null };
      await load();
      location.hash = "#/menu";
      toast(
        `${stats.categories_created + stats.categories_updated} categorias e ${stats.items_created + stats.items_updated} itens importados`,
        "ok"
      );
    },
  });
}

function settings(data) {
  const activeTheme = document.documentElement.dataset.theme || "grafite";
  const ai = data.ai || {};
  const catalogCategories = data.catalog.length;
  const catalogItems = data.catalog.reduce((sum, category) => sum + category.items.length, 0);
  const settingsTabs = [
    ["general", "Geral"],
    ["kitchen", "Cozinha"],
    ["service", "Atendimento"],
    ["modules", "Módulos"],
    ["system", "Sistema"],
  ];
  return `
  <div class="page-head"><div><h2>Configurações</h2><p>O básico agora; módulos avançados quando precisar.</p></div></div>
  <div class="toolbar">
    ${settingsTabs.map(([id, label]) => `<button class="chip ${state.settingsTab === id ? "active" : ""}" data-action="settings-tab" data-tab="${id}">${label}</button>`).join("")}
  </div>

  <div class="card" style="margin-bottom:16px" data-settings-group="modules">
    <div class="card-head"><h3>Módulos opcionais</h3><span class="hint">nada foi removido</span></div>
    <div class="card-body">
      <p class="help" style="margin:0 0 14px">O console abre no básico. Ligue aqui o que precisar — cada módulo continua com a tela completa.</p>
      <div class="module-grid">
        <a class="module-card" href="#/menu"><strong>Cardápio</strong><span>Categorias, itens e setores de produção.</span></a>
        <a class="module-card" href="#/map"><strong>Mapas</strong><span>Clientes e entregas no mapa.</span></a>
        <a class="module-card" href="#/indicators"><strong>Indicadores</strong><span>Atendimento, horários, cozinha e entrega.</span></a>
        <a class="module-card" href="#/payments"><strong>Pagamentos</strong><span>Política de confirmação e Mercado Pago.</span></a>
        <a class="module-card" href="#/mp"><strong>Mercado Pago</strong><span>Transações Pix da conta.</span></a>
        <button class="module-card" data-action="demo"><strong>Demonstração</strong><span>Recriar pedidos e mensagens de exemplo.</span></button>
      </div>
    </div>
  </div>

  <div class="card" style="margin-bottom:16px" id="restaurante" data-settings-group="general">
    <div class="card-head"><h3>Restaurante</h3><span class="hint">KiCardápio</span></div>
    <div class="card-body">
      <div class="line"><span class="muted">Cardápio atual</span><span>${catalogCategories} categorias · ${catalogItems} itens</span></div>
      <p class="help" style="margin:10px 0 14px">Adicione um restaurante pelo link público do KiCardápio. Você escolhe entre mesclar, substituir ou duplicar o cardápio atual.</p>
      <button class="btn primary" data-action="kc-open">Adicionar restaurante</button>
    </div>
  </div>

  <div class="card" id="kitchen-config" style="margin-bottom:16px" data-settings-group="kitchen">
    <div class="card-head"><h3>Cozinha e entrega</h3><span class="hint">tempo de tolerância</span></div>
    <div class="card-body">
      <div class="form-grid">
        <label class="field"><span>Tolerância da cozinha (min)</span><input class="input" id="kitchen-tolerance" type="number" min="5" max="120" value="${data.kitchen?.tolerance_minutes || 25}"></label>
        <label class="field"><span>Tolerância da entrega (min)</span><input class="input" id="delivery-tolerance" type="number" min="5" max="240" value="${data.kitchen?.delivery_tolerance_minutes || 30}"></label>
        <label class="field"><span>Tempo estimado de entrega (min)</span><input class="input" id="delivery-estimate" type="number" min="10" max="180" value="${data.kitchen?.delivery_estimate_minutes || 50}"></label>
        <label class="field"><span>Taxa de entrega padrão (R$)</span><input class="input" id="delivery-fee" type="number" min="0" max="50" step="0.50" value="${((data.kitchen?.delivery_fee_cents ?? 500) / 100).toFixed(2)}"></label>
      </div>
      <div class="section-label" style="margin-top:14px">Entrega humanizada</div>
      <label class="switch">
        <input type="checkbox" id="delivery-reference" ${data.kitchen?.request_reference !== false ? "checked" : ""}>
        <span class="track"></span>
        <span>Pedir ponto de referência</span>
      </label>
      <label class="switch" style="margin-top:8px">
        <input type="checkbox" id="delivery-access" ${data.kitchen?.request_access !== false ? "checked" : ""}>
        <span class="track"></span>
        <span>Perguntar se é para subir (andar/apto, elevador, escada)</span>
      </label>
      <div class="row" style="margin-top:12px">
        <button class="btn primary" data-action="kitchen-save">Salvar tempos</button>
        <span class="hint muted-2">Acima do tempo, o cartão fica vermelho e o alerta toca.</span>
      </div>
      <div class="help">O som dos alertas é ligado/desligado na tela Cozinha. O tempo estimado é usado pela LLM para responder o prazo ao cliente.</div>
    </div>
  </div>

  <div class="card" id="printing" style="margin-bottom:16px" data-settings-group="kitchen">
    <div class="card-head"><h3>Impressora da cozinha</h3><span class="hint">comanda automática</span></div>
    <div class="card-body">
      <label class="switch">
        <input type="checkbox" id="printer-enabled" ${(data.printing?.enabled ?? true) ? "checked" : ""}>
        <span class="track"></span>
        <span>Imprimir comanda quando o pedido entrar em Novos</span>
      </label>
      <div class="form-grid" style="margin-top:12px">
        <label class="field" style="grid-column:1/-1"><span>Impressora</span>
          <input class="input" id="printer-name" list="printer-list" value="${esc(data.printing?.printer || "")}" placeholder="Escolha ou digite o nome da impressora">
          <datalist id="printer-list">${(state.printers || []).map((printer) => `<option value="${esc(printer.name)}">${esc(printer.driver || printer.port || "")}</option>`).join("")}</datalist>
        </label>
        <label class="field"><span>Cópias</span><input class="input" id="printer-copies" type="number" min="1" max="5" value="${data.printing?.copies || 1}"></label>
        <label class="field"><span>Largura</span><input class="input" id="printer-width" type="number" min="30" max="80" value="${data.printing?.width || 42}"></label>
      </div>
      <div class="row" style="margin-top:12px">
        <button class="btn primary" data-action="printer-save">Salvar impressora</button>
        <button class="btn ghost" data-action="printer-scan">Detectar impressoras</button>
        <span class="hint muted-2">${state.printers?.length ? `${state.printers.length} encontrada(s)` : "Windows"}</span>
      </div>
      <div class="help">A comanda é gerada ao pedido entrar em Novos. Sem impressora configurada, ela fica na fila e aparece no pedido.</div>
    </div>
  </div>

  <div class="card" id="ai" style="margin-bottom:16px" data-settings-group="service">
    <div class="card-head"><h3>Triagem e respostas com LLM</h3><span class="hint">${esc(ai.provider || "deepseek")}</span></div>
    <div class="card-body">
      <label class="switch">
        <input type="checkbox" id="ai-enabled" ${ai.enabled ? "checked" : ""}>
        <span class="track"></span>
        <span>Classificar mensagens e sugerir respostas com LLM</span>
      </label>
      <div class="help">As regras rodam sempre. Com o LLM ligado, ele refina a triagem e sugere respostas no console; você revisa e envia.</div>
      <label class="switch" style="margin-top:10px">
        <input type="checkbox" id="ai-auto" ${state.autoReply ? "checked" : ""} ${ai.configured ? "" : "disabled"}>
        <span class="track"></span>
        <span>Gerar sugestão automaticamente</span>
      </label>
      <div class="help">Ao abrir uma conversa de cliente com mensagem nova, o LLM prepara a sugestão para você revisar e usar.</div>
      <div class="form-grid" style="margin-top:12px">
        <label class="field"><span>Modelo</span><input class="input" id="ai-model" value="${esc(ai.model || "deepseek-chat")}"></label>
        <label class="field"><span>Base URL</span><input class="input" id="ai-base" value="${esc(ai.base_url || "https://api.deepseek.com")}"></label>
        <label class="field" style="grid-column:1/-1"><span>API key</span>
          <input class="input" id="ai-key" type="password" autocomplete="new-password" placeholder="${ai.configured ? `configurada (${esc(ai.hint || "…")}) — informe para trocar` : "sk-..."}">
        </label>
      </div>
      <div class="row" style="margin-top:12px">
        <button class="btn primary" data-action="ai-save">Salvar</button>
        <button class="btn ghost" data-action="ai-test">Testar conexão</button>
        <button class="btn ghost" data-action="ai-retry">Reprocessar erros</button>
        ${ai.configured ? `<button class="btn danger sm" data-action="ai-clear">Remover chave</button>` : ""}
        <span class="hint muted-2">${ai.last_run_at ? `última execução ${relative(ai.last_run_at)}` : "ainda não executou"}</span>
      </div>
      <div class="note privacy" style="margin-top:12px">
        <span>${icon("info", 18)}</span>
        <div>A chave fica cifrada com DPAPI neste computador e nunca é devolvida pela API. O texto das conversas só é enviado ao DeepSeek quando o LLM está ligado. Sem chave, a triagem é local por regras e as funções de LLM ficam desativadas.</div>
      </div>
      ${ai.last_error ? `<div class="note" style="margin-top:12px"><span>${icon("info", 18)}</span><div>${esc(ai.last_error)}</div></div>` : ""}
    </div>
  </div>

  <div class="card" id="auto-reply" style="margin-bottom:16px" data-settings-group="service">
    <div class="card-head"><h3>Resposta automática</h3><span class="hint">envio sob sua responsabilidade</span></div>
    <div class="card-body">
      <label class="switch">
        <input type="checkbox" id="auto-send-enabled" ${data.auto_reply?.enabled ? "checked" : ""}>
        <span class="track"></span>
        <span>Enviar respostas automaticamente pelo WhatsApp</span>
      </label>
      <div class="form-grid" style="margin-top:12px">
        <label class="field"><span>Modo</span>
          <select class="input" id="auto-send-mode">
            <option value="heuristic" ${data.auto_reply?.mode !== "llm" ? "selected" : ""}>Heurístico (sem LLM)</option>
            <option value="llm" ${data.auto_reply?.mode === "llm" ? "selected" : ""}>LLM (DeepSeek)</option>
          </select>
        </label>
      </div>
      <div class="help">O sistema varre mensagens novas, separa pedido, saudação, pagamento, dúvida e reclamação, e responde apenas clientes. Fornecedor e contatos marcados como "outro" ficam de fora.</div>
      <div class="help">Com esta opção ligada, os avisos de status (em preparo, pronto, saiu para entrega, entregue) também são enviados automaticamente.</div>
      <div class="note privacy" style="margin-top:10px">
        <span>${icon("info", 18)}</span>
        <div>O envio usa sua conta do WhatsApp e é de sua responsabilidade.</div>
      </div>
      ${!data.ai?.configured ? `<div class="help">O modo LLM exige a chave do DeepSeek configurada acima; sem chave, o sistema usa o heurístico.</div>` : ""}
      <div class="row" style="margin-top:12px"><button class="btn primary" data-action="auto-send-save">Salvar resposta automática</button></div>
    </div>
  </div>

  <div class="brand-card" data-settings-group="system">
    <div class="brand-card-main">
      <svg class="brand-card-mark" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="9" fill="var(--text)"/>
        <rect x="8" y="9" width="13" height="2" rx="1" fill="var(--bg)"/>
        <rect x="8" y="14.5" width="9" height="2" rx="1" fill="var(--bg)" opacity="0.72"/>
        <rect x="8" y="20" width="6" height="2" rx="1" fill="var(--bg)" opacity="0.42"/>
        <circle cx="22.5" cy="21.5" r="2.6" fill="var(--accent)"/>
      </svg>
      <div>
        <span class="brand-card-kicker">anota.aqui · operação local</span>
        <h3>O console é seu.</h3>
        <p>Sem servidor centralizado, sem assinatura e sem venda de dados. O banco fica nesta máquina.</p>
        <p class="brand-card-free">É grátis e sempre será.</p>
      </div>
    </div>
    <div class="brand-card-meta">
      <span><b>${esc(data.console?.label || `v${data.version}`)}</b></span>
      <span>licença MIT</span>
      <a href="https://anotaaqui.github.io/" target="_blank" rel="noreferrer">Site</a>
      <a href="https://github.com/anotaaqui/anota.aqui" target="_blank" rel="noreferrer">GitHub</a>
      <a href="https://anotaaqui.github.io/licenca.html" target="_blank" rel="noreferrer">Licença</a>
      <a href="https://anotaaqui.github.io/privacidade.html" target="_blank" rel="noreferrer">Privacidade</a>
    </div>
  </div>

  <div class="card" id="appearance" data-settings-group="general">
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

  <div class="card" style="margin-top:16px" data-settings-group="service">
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

  <div class="grid two-even" style="margin-top:16px" data-settings-group="system">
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

    <div class="card">
      <div class="card-head"><h3>Informativos</h3><span class="hint">a cada 30 min</span></div>
      <div class="card-body">
        <p class="muted" style="margin:0 0 12px;font-size:13px">Avisos da comunidade publicados no repositório <span class="mono">anotaaqui/informativos</span> entram na central de notificações.</p>
        <button class="btn" data-action="informativos-sync">Verificar agora</button>
      </div>
    </div>
  </div>`;
}

/* ── agente ─────────────────────────────────────────────────────────────── */

const AGENT_QUICK = {
  messages: ["O que precisa de resposta agora?", "Resuma as conversas de hoje", "Quem está esperando há mais tempo?"],
  kitchen: ["O que está atrasado na cozinha?", "Quais pedidos estão prontos?", "Como está a fila de produção?"],
  transactions: ["Quais pagamentos estão pendentes?", "Resumo do faturamento de hoje", "Quais pedidos estão a receber?"],
  status: ["Como está o turno agora?", "O que exige atenção?", "Resumo do dia em 3 linhas"],
  settings: ["O que posso configurar aqui?", "Como ligo o Mercado Pago?"],
};

function agentLoadLog() {
  try {
    const raw = localStorage.getItem("anota.agent.log");
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed)
      ? parsed.filter((item) => item && item.role && item.text).slice(-40)
      : [];
  } catch {
    return [];
  }
}

function agentSaveLog() {
  try {
    localStorage.setItem("anota.agent.log", JSON.stringify(state.agentLog.slice(-40)));
  } catch {
    /* sem storage, mantém só em memória */
  }
}

function agentStatusLabel() {
  const info = state.agentInfo;
  if (!info) return "conectando…";
  if (info.modo === "deepseek") return `DeepSeek · ${info.modelo || "deepseek-chat"}`;
  if (info.modo === "opencode") {
    const uso = info.uso || {};
    const partes = [];
    if (uso.prompts != null) partes.push(`${uso.prompts} msg hoje`);
    if (uso.limite_esgotado) partes.push(`grátis esgotado${uso.renova_em ? ` · volta ${uso.renova_em}` : ""}`);
    return `OpenCode grátis${partes.length ? ` · ${partes.join(" · ")}` : ""}`;
  }
  return "sem IA disponível";
}

function agentRender() {
  const dock = $("#agent-dock");
  if (!dock) return;
  document.body.classList.toggle("agent-open", state.agentOpen);

  const list = $("#agent-messages");
  if (list) {
    const bubbles = state.agentLog.map((item) => `
      <div class="agent-msg ${item.role === "user" ? "user" : "assistant"}">
        <div class="agent-bubble">${esc(item.text)}</div>
        ${item.tools && item.tools.length ? `<div class="agent-tools">${item.tools.map((tool) => `<span>${esc(tool)}</span>`).join("")}</div>` : ""}
      </div>`).join("");
    list.innerHTML = (bubbles || `<div class="agent-empty">
        <strong>Pergunte à vontade.</strong>
        <span>Eu vejo pedidos, cozinha, mensagens, cardápio e pagamentos. Não envio WhatsApp, não cobro e não confirmo pagamento.</span>
      </div>`) + (state.agentBusy ? `<div class="agent-msg assistant"><div class="agent-bubble typing"><i></i><i></i><i></i></div></div>` : "");
    list.scrollTop = list.scrollHeight;
  }

  const quick = $("#agent-quick");
  if (quick) {
    const prompts = AGENT_QUICK[state.view] || AGENT_QUICK.status;
    quick.innerHTML = prompts
      .map((text) => `<button class="chip" data-action="agent-prompt" data-prompt="${esc(text)}">${esc(text)}</button>`)
      .join("");
  }

  const status = $("#agent-status");
  if (status) status.textContent = agentStatusLabel();

  const setup = $("#agent-setup");
  if (setup) {
    const uso = state.agentInfo && state.agentInfo.uso;
    const semIa = state.agentInfo && !state.agentInfo.disponivel;
    const semLimite = uso && uso.limite_esgotado;
    setup.hidden = !(semIa || semLimite);
  }
}

async function agentStatus() {
  try {
    const response = await fetch("/api/agent/status", { cache: "no-store" });
    const info = await response.json();
    if (info && info.ok !== false) state.agentInfo = info;
  } catch {
    /* mantém o último estado conhecido */
  }
  agentRender();
}

async function agentAsk(text) {
  const pergunta = String(text || "").trim();
  if (!pergunta || state.agentBusy) return;
  state.agentLog.push({ role: "user", text: pergunta });
  agentSaveLog();
  state.agentBusy = true;
  agentRender();

  const historico = state.agentLog.slice(-12).map((item) => ({
    role: item.role === "assistant" ? "assistant" : "user",
    content: item.text,
  }));

  try {
    const resposta = await api("/api/agent/chat", {
      messages: historico,
      context: { view: state.view, selected: state.selected || "" },
    });
    if (resposta.ok) {
      state.agentLog.push({
        role: "assistant",
        text: resposta.texto,
        tools: resposta.ferramentas || [],
      });
      if ((resposta.ferramentas || []).length) load();
    } else {
      state.agentLog.push({
        role: "assistant",
        text: resposta.dica || resposta.erro || "Não consegui responder agora.",
      });
      if (resposta.configurar) {
        state.agentInfo = { ...(state.agentInfo || {}), disponivel: false };
      }
    }
  } catch (error) {
    state.agentLog.push({ role: "assistant", text: error.message || "Falha ao falar com o agente." });
  }

  state.agentBusy = false;
  agentSaveLog();
  agentRender();
  agentStatus();
}

function agentToggle(open) {
  state.agentOpen = typeof open === "boolean" ? open : !state.agentOpen;
  agentRender();
}

function agentInit() {
  state.agentLog = agentLoadLog();
  state.agentOpen = window.matchMedia("(min-width: 1180px)").matches;
  agentRender();
  agentStatus();

  const form = $("#agent-form");
  if (form) {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const input = $("#agent-input");
      const text = input ? input.value : "";
      if (input) {
        input.value = "";
        input.style.height = "";
      }
      agentAsk(text);
    });
  }

  const input = $("#agent-input");
  if (input) {
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        $("#agent-form")?.requestSubmit();
      }
    });
    input.addEventListener("input", () => {
      input.style.height = "auto";
      input.style.height = `${Math.min(120, input.scrollHeight)}px`;
    });
  }

  const backdrop = $("#agent-backdrop");
  if (backdrop) backdrop.addEventListener("click", () => agentToggle(false));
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
    if (order.status === "paid_confirmed" && action.to === "dispatched") {
      return `<button class="btn primary" data-action="start-production" data-id="${order.id}">Iniciar preparo</button>`;
    }
    const danger = ["canceled", "refunded"].includes(action.to);
    return `<button class="btn ${danger ? "danger" : ""}" data-action="transition" data-id="${order.id}" data-to="${action.to}">${ACTION[action.to] || action.to}</button>`;
  }).join("");

  const invoiced = order.payment_status === "confirmed";
  const deliveryPending =
    order.payment_status === "pending"
    && ["cash", "card"].includes(order.payment_method)
    && !["draft", "quoted", "awaiting_payment"].includes(order.status);
  const pixPending = order.payment_status === "pending" && order.payment_method === "pix_static";
  const paymentLabel = invoiced
    ? "Fatura paga"
    : deliveryPending
      ? "Fatura na entrega"
      : pixPending
        ? "Pix a receber"
        : ({ pending: "Pendente", confirmed: "Confirmado", refunded: "Estornado" }[order.payment_status] || order.payment_status);
  const canAdjust =
    order.payment_status === "pending"
    && !["delivered", "picked_up", "canceled", "refunded"].includes(order.status);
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
      <div><div class="section-label">Status</div><div class="row">${badge(order.status)}${order.address_pending ? `<span class="badge b-bad">Aguardando endereço</span>` : ""}</div></div>

      <div>
        <div class="section-label">Entrega</div>
        ${order.address_pending ? `<div class="note" style="margin-bottom:8px"><span>${icon("info", 18)}</span><div>Endereço pendente: a cozinha só é liberada depois do endereço, do ponto de referência e da informação de subida/acesso.</div></div>` : ""}
        ${order.address
          ? `<div class="address-box">${addressLines(order.address).map((line) => `<div>${esc(line)}</div>`).join("")}</div>`
          : `<div class="muted-2" style="font-size:12px">Endereço ainda não informado.</div>`}
        <div class="row" style="margin-top:8px">
          <button class="btn sm ghost" data-action="order-address" data-id="${order.id}">${order.address ? "Editar endereço" : "Adicionar endereço"}</button>
        </div>
      </div>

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
        ${order.discount_cents ? `<div class="line"><span class="muted">Desconto${order.discount_reason ? ` · ${esc(order.discount_reason)}` : ""}</span><span class="num">-${money(order.discount_cents)}</span></div>` : ""}
        <div class="line total"><span>Total</span><span class="num">${money(order.total_cents)}</span></div>
        ${canAdjust ? `<div class="adjust-box">
          <div class="field" style="margin-bottom:8px">
            <label>Desconto ou valor final</label>
            <div class="row">
              <select class="input" id="adjust-mode" style="max-width:170px">
                <option value="percent">Desconto %</option>
                <option value="total">Valor final R$</option>
                <option value="discount">Desconto R$</option>
              </select>
              <input class="input" id="adjust-value" placeholder="10 ou 30,00">
              <button class="btn sm primary" data-action="apply-adjust" data-id="${order.id}">Aplicar</button>
            </div>
          </div>
          <div class="field" style="margin-bottom:4px">
            <label>Motivo</label>
            <input class="input" id="adjust-reason" placeholder="aniversário, cliente fiel, promoção...">
          </div>
          <div class="help">O total, o pagamento e a cobrança Pix são ajustados para o novo valor.</div>
        </div>` : ""}
      </div>

      <div>
        <div class="section-label">Pagamento</div>
        <div class="line"><span class="muted">Situação</span><span>${paymentLabel}</span></div>
        ${order.payment_method ? `<div class="line"><span class="muted">Forma</span><span>${esc(METHOD[order.payment_method] || order.payment_method)}</span></div>` : ""}
        ${order.payment_methods?.length ? `<div class="line"><span class="muted">Formas conhecidas</span><span>${esc(order.payment_methods.map((item) => METHOD[item.method] || item.method).join(", "))}</span></div>` : ""}
        ${order.status === "draft" && order.payment_method === "pix_static" ? `<div class="row" style="margin-top:8px"><button class="btn sm ghost" data-action="simulate-pix" data-id="${order.id}">Simular Pix recebido (teste)</button></div>` : ""}
        ${order.charge ? `<div class="line"><span class="muted">Cobrança</span><span>${badge(order.charge.status, "charge")}</span></div>
          ${order.charge.copy_paste ? `<div class="field" style="margin-top:8px"><textarea class="textarea" readonly>${esc(order.charge.copy_paste)}</textarea><button class="btn sm" data-action="copy-charge" data-id="${order.id}">${icon("copy", 14)} Copiar código Pix</button></div>` : ""}` : ""}
        ${order.print ? `<div class="line"><span class="muted">Comanda da cozinha</span><span>${esc(PRINT[order.print.status] || order.print.status)}</span></div>` : ""}
        <div class="row" style="margin-top:8px"><button class="btn sm ghost" data-action="print-order" data-id="${order.id}">Imprimir cozinha</button></div>
      </div>

      <div>
        <div class="section-label">Acompanhamento</div>
        ${order.tracking && order.tracking.path ? `
          <div class="line"><span class="muted">Página do cliente</span><a class="link" href="${order.tracking.path}" target="_blank" rel="noreferrer">Abrir prévia</a></div>
        ` : `<div class="muted-2" style="font-size:12px">Link indisponível para este pedido.</div>`}
      </div>

      <div>
        <div class="section-label">Avisos ao cliente</div>
        ${notices.length ? notices.map((message) => `
          <div class="item-row" style="margin-bottom:8px">
            <div><div class="name">${esc(message.body)}</div><div class="note-line">${esc(message.theme_label)} · ${relative(message.created_at)}</div></div>
            ${badge(message.status, "outbox")}
          </div>`).join("") : `<div class="muted-2" style="font-size:12px">Nenhum aviso criado ainda.</div>`}
        <div class="help">Vão para a fila de Mensagens.</div>
      </div>

      <div>
        <div class="section-label">Histórico</div>
        <div class="timeline">
          ${order.events.map((event) => event.meta && event.meta.adjustment === "discount" ? `<div class="tl">
            <span class="tl-dot"></span>
            <div><div class="tl-title">Desconto aplicado${event.meta.reason ? ` · ${esc(event.meta.reason)}` : ""}</div><div class="tl-time">-${money(event.meta.discount_cents)}${event.meta.percent ? ` (${esc(event.meta.percent)}%)` : ""} · ${ACTOR[event.actor] || event.actor} · ${relative(event.ts)}</div></div>
          </div>` : `<div class="tl">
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

function openMenuAssistant() {
  if (!state.menuAssistant) {
    state.menuAssistant = {
      messages: [],
      images: [],
      proposal: [],
      missing: [],
      input: "",
      loading: false,
    };
  }
  openModal({
    title: "Assistente de cardápio",
    body: '<div id="ma-root"></div>',
    confirmLabel: "Fechar",
    onConfirm: async () => {},
  });
  $("#modal").classList.add("wide");
  renderMenuAssistant();
}

function renderMenuAssistant() {
  const root = document.getElementById("ma-root");
  const assistant = state.menuAssistant;
  if (!root || !assistant) return;
  const itemOps = assistant.proposal.filter((operation) => operation.kind === "item");
  const categoryOps = assistant.proposal.filter((operation) => operation.kind === "category");
  root.innerHTML = `
    <div class="ma-note">
      ${icon("info", 16)}
      <span>O assistente só cadastra o que você informar. Nada de preço, item ou descrição inventados. Confira a prévia antes de confirmar.</span>
    </div>
    <div class="ma-chat">
      ${assistant.messages.length
        ? assistant.messages.map((message) => `<div class="ma-msg ${message.role}">${esc(message.content)}</div>`).join("")
        : `<div class="ma-msg assistant">Olá. Diga as categorias, itens, preços e descrições. Pode mandar vários de uma vez e anexar imagens por URL ou upload.</div>`}
    </div>
    ${assistant.images.length ? `<div class="ma-images">${assistant.images.map((image, index) => `<span class="ma-img">
      <img src="${esc(image.url)}" alt="">
      <button data-action="ma-remove-image" data-index="${index}" aria-label="Remover imagem">${icon("x", 12)}</button>
    </span>`).join("")}</div>` : ""}
    <div class="ma-input">
      <textarea class="textarea" id="ma-text" rows="3" placeholder="Ex.: cadastre a categoria Bebidas com Suco de laranja a 8,00 e Água a 3,00.">${esc(assistant.input)}</textarea>
      <div class="row">
        <label class="btn sm ghost">Anexar imagem<input type="file" id="ma-file" accept="image/*" hidden></label>
        <input class="input" id="ma-url" placeholder="URL da imagem">
        <button class="btn sm ghost" data-action="ma-add-url">Adicionar URL</button>
        <button class="btn primary sm" data-action="ma-send" ${assistant.loading ? "disabled" : ""}>${assistant.loading ? "Enviando..." : "Enviar"}</button>
      </div>
    </div>
    ${assistant.proposal.length ? `<div class="ma-proposal">
      <div class="ma-proposal-head">
        <strong>Prévia do cadastro</strong>
        <span class="hint">${categoryOps.length} categoria(s) · ${itemOps.length} item(ns)</span>
      </div>
      ${assistant.proposal.map((operation, index) => operation.kind === "category"
        ? `<div class="ma-op" id="ma-op-${index}">
            <label class="ma-check"><input type="checkbox" data-ma-include="${index}" checked></label>
            <span class="ma-kind">Categoria</span>
            <input class="input" data-ma-field="name" value="${esc(operation.name)}" placeholder="Nome da categoria">
          </div>`
        : `<div class="ma-op item" id="ma-op-${index}">
            <label class="ma-check"><input type="checkbox" data-ma-include="${index}" checked></label>
            <span class="ma-kind">Item</span>
            <input class="input" data-ma-field="category" value="${esc(operation.category)}" placeholder="Categoria">
            <input class="input" data-ma-field="name" value="${esc(operation.name)}" placeholder="Nome do item">
            <input class="input" data-ma-field="price" value="${operation.price_cents != null ? (operation.price_cents / 100).toFixed(2).replace(".", ",") : ""}" placeholder="Preço">
            <input class="input" data-ma-field="description" value="${esc(operation.description || "")}" placeholder="Descrição">
            <input class="input" data-ma-field="image_url" value="${esc(operation.image_url || "")}" placeholder="URL da imagem">
          </div>`).join("")}
      ${assistant.missing.length ? `<div class="ma-missing">Falta: ${assistant.missing.map((item) => esc(item)).join(" · ")}</div>` : ""}
      <div class="row" style="margin-top:10px">
        <button class="btn primary sm" data-action="ma-commit">Cadastrar selecionados</button>
        <button class="btn ghost sm" data-action="ma-reset">Limpar conversa</button>
      </div>
    </div>` : ""}
  `;
}

async function maSend() {
  const assistant = state.menuAssistant;
  if (!assistant || assistant.loading) return;
  const text = document.getElementById("ma-text")?.value.trim() || "";
  const url = document.getElementById("ma-url")?.value.trim() || "";
  if (url) {
    assistant.images.push({ url });
  }
  if (!text) {
    toast("Escreva o que deseja cadastrar", "bad");
    return;
  }
  assistant.messages.push({ role: "user", content: text });
  assistant.input = "";
  assistant.loading = true;
  renderMenuAssistant();
  try {
    const result = await api("/api/menu/assistant", {
      messages: assistant.messages.slice(0, -1),
      text,
      image_urls: assistant.images.map((image) => image.url),
    });
    if (result.reply) assistant.messages.push({ role: "assistant", content: result.reply });
    assistant.proposal = result.operations || [];
    assistant.missing = result.missing || [];
  } catch (error) {
    toast(error.message || "Falha no assistente", "bad");
    assistant.messages.push({
      role: "assistant",
      content: error.message || "Não consegui processar agora. Tente de novo.",
    });
  }
  assistant.loading = false;
  renderMenuAssistant();
}

async function maUpload(file) {
  const assistant = state.menuAssistant;
  if (!assistant || !file) return;
  if (file.size > 8 * 1024 * 1024) {
    toast("Imagem maior que 8 MB", "bad");
    return;
  }
  try {
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("falha ao ler o arquivo"));
      reader.readAsDataURL(file);
    });
    const result = await api("/api/menu/upload", { filename: file.name, data });
    assistant.images.push({ url: result.url, path: result.path, name: result.name });
    assistant.messages.push({ role: "user", content: `Imagem anexada: ${file.name}` });
    renderMenuAssistant();
    toast("Imagem anexada", "ok");
  } catch (error) {
    toast(error.message || "Falha ao anexar imagem", "bad");
  }
}

async function maCommit() {
  const assistant = state.menuAssistant;
  if (!assistant) return;
  const operations = [];
  assistant.proposal.forEach((operation, index) => {
    const box = document.getElementById(`ma-op-${index}`);
    if (!box) return;
    if (!box.querySelector(`[data-ma-include="${index}"]`)?.checked) return;
    const field = (name) => box.querySelector(`[data-ma-field="${name}"]`)?.value.trim() || "";
    if (operation.kind === "category") {
      operations.push({ kind: "category", name: field("name") });
      return;
    }
    const imageUrl = field("image_url");
    const image = assistant.images.find((entry) => entry.url === imageUrl);
    operations.push({
      kind: "item",
      category: field("category"),
      name: field("name"),
      price: field("price"),
      description: field("description"),
      image_url: imageUrl || null,
      image_path: image?.path || null,
    });
  });
  if (!operations.length) {
    toast("Selecione ao menos uma operação", "bad");
    return;
  }
  try {
    const result = await api("/api/menu/assistant/commit", { operations });
    const stats = result.result || {};
    toast(
      `Cardápio atualizado: ${stats.categories_created || 0} categoria(s), ${stats.items_created || 0} item(ns)`,
      "ok",
    );
    await load();
    assistant.messages.push({ role: "assistant", content: "Cadastro concluído." });
    assistant.proposal = [];
    assistant.missing = [];
    renderMenuAssistant();
  } catch (error) {
    toast(error.message || "Falha ao cadastrar", "bad");
  }
}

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

async function openPixModal(notification) {
  const payload = notification.payload || {};
  const list = state.mpData?.transactions || state.data?.mp?.transactions || [];
  const tx = list.find((item) => item.id === payload.transaction_id) || null;
  const amount = payload.amount_cents != null ? money(payload.amount_cents) : tx ? money(tx.amount_cents) : "";
  const when = notification.created_at || tx?.date_approved || tx?.date_created || null;
  const link = payload.order_number
    ? `pedido #${payload.order_number}`
    : "sem vínculo";
  const transactionId = payload.transaction_id || tx?.id || "";
  let candidates = [];
  let context = null;
  if (transactionId && !payload.order_number) {
    try {
      const response = await fetch(
        `/api/mp/transactions/${encodeURIComponent(transactionId)}/candidates`,
        { cache: "no-store" },
      );
      if (response.ok) {
        const data = await response.json();
        candidates = data.items || [];
        context = data.context || null;
      }
    } catch {
      /* silencioso: o modal ainda mostra os dados do Pix */
    }
  }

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

  const anomaly = context?.anomaly || null;
  const knownOrder = anomaly?.order || (context?.orders?.length === 1 ? context.orders[0] : null);
  const checkSection = knownOrder ? `
    <section class="pix-block">
      <div class="pix-block-head"><span>Conferência do pagamento</span><span class="hint">${esc(context?.customer?.name || "cliente conhecido")}</span></div>
      <dl class="pix-facts">
        <div class="pix-fact"><dt>Pedido</dt><dd>#${knownOrder.number}</dd></div>
        <div class="pix-fact"><dt>Valor do pedido</dt><dd>${money(knownOrder.total_cents)}</dd></div>
        <div class="pix-fact"><dt>Pix recebido</dt><dd>${money(anomaly?.paid_cents ?? payload.amount_cents ?? 0)}</dd></div>
        ${anomaly ? `<div class="pix-fact"><dt>Diferença</dt><dd>${money(anomaly.difference_cents)} ${anomaly.type === "underpaid" ? "a menor" : "a maior"}</dd></div>` : `<div class="pix-fact"><dt>Conferência</dt><dd>Valor confere</dd></div>`}
      </dl>
      ${anomaly ? `<div class="pix-alert danger">
        <strong>Valor divergente</strong>
        <div>O Pix veio ${money(anomaly.paid_cents)} e o pedido está em ${money(anomaly.expected_cents)}. ${anomaly.type === "underpaid" ? "Faltam" : "Sobram"} ${money(anomaly.difference_cents)}. O pagamento não foi confirmado automaticamente.</div>
        <div class="help">Ajuste o valor do pedido antes de vincular ou confirme manualmente com o cliente.</div>
      </div>` : `<div class="pix-alert ok">Pagamento confere com o pedido em aberto.</div>`}
    </section>` : "";

  const linkSection = !payload.order_number && transactionId ? `
    <section class="pix-block">
      <div class="pix-block-head"><span>Vincular a um pedido</span><span class="hint">mesmo valor</span></div>
      ${candidates.length ? `
        <div class="field">
          <label>Pedido com o mesmo valor</label>
          <select class="input" id="pix-link-order">
            ${candidates.map((order) => `<option value="${esc(order.id)}">#${order.number} · ${esc(order.customer)} · ${money(order.total_cents)} · ${esc((STATUS[order.status] || [order.status])[0])}</option>`).join("")}
          </select>
        </div>
        <div class="help">Ao vincular, o Pix confirma a fatura e remove o pagamento pendente. A forma fica no perfil do cliente.</div>
        <div class="row" style="margin-top:8px"><button class="btn sm primary" data-action="link-pix" data-id="${esc(transactionId)}">Vincular e confirmar</button></div>
      ` : `<div class="help">Nenhum pedido em aberto com o mesmo valor. O pedido continua em esboço até o vínculo.</div>`}
    </section>` : "";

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
    ${checkSection}
    ${linkSection}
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
  $("#modal").classList.remove("wide");
}

function openOrderCloseModal(kind) {
  const order = (state.data?.orders || []).find((item) => item.id === state.selected);
  if (!order) return;
  const refund = kind === "refund";
  const amount = money(order.total_cents);
  openModal({
    title: refund ? `Estornar pedido #${order.number}` : `Cancelar pedido #${order.number}`,
    body: `
      <p class="muted" style="margin-top:0">
        ${refund
          ? "A devolução do dinheiro é manual: faça no Mercado Pago ou no caixa e registre aqui."
          : "O pedido será cancelado e sairá da cozinha."}
      </p>
      ${refund ? `<div class="line"><span class="muted">Valor a devolver</span><strong>${amount}</strong></div>` : ""}
      <label class="field" style="margin-top:12px"><span>Motivo</span>
        <textarea class="textarea" id="order-reason" placeholder="Ex.: cliente desistiu, item esgotado, endereço fora da área..."></textarea>
      </label>
      <label class="switch" style="margin-top:12px">
        <input type="checkbox" id="order-notify" checked>
        <span class="track"></span>
        <span>Criar mensagem para o cliente na caixa de saída</span>
      </label>
      <div class="note" style="margin-top:12px">
        <span>${icon("info", 18)}</span>
        <div>${refund
          ? "O pedido vira <strong>Estornado</strong> na aplicação. O dinheiro só volta depois da devolução manual."
          : "O pedido vira <strong>Cancelado</strong> na aplicação. Se já houve pagamento, use o estorno."}</div>
      </div>`,
    confirmLabel: refund ? "Confirmar estorno" : "Confirmar cancelamento",
    danger: true,
    onConfirm: async () => {
      const reason = ($("#order-reason")?.value || "").trim();
      const notify = Boolean($("#order-notify")?.checked);
      await api(`/api/orders/${order.id}/${refund ? "refund" : "cancel"}`, { reason, notify });
      await load();
      toast(
        refund ? "Pedido estornado. Devolução manual registrada." : "Pedido cancelado.",
        "ok",
      );
      if (notify) toast("Mensagem criada na caixa de saída.", "ok");
    },
  });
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
        ${item.kind === "mp_pix" || (item.payload && item.payload.kind === "informativo") ? `<span class="notif-go" aria-hidden="true">${icon("arrow", 14)}</span>` : ""}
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

function addressModal(order) {
  const current = order.address || {};
  openModal({
    title: order.address
      ? `Editar endereço do pedido #${order.number}`
      : `Adicionar endereço ao pedido #${order.number}`,
    body: `
      <p class="muted" style="margin:0 0 12px;font-size:13px">O endereço aparece no card do pedido, na cozinha e na comanda impressa.</p>
      <div class="form-grid">
        <label class="field" style="grid-column:1/-1"><span>Rua ou avenida</span><input class="input" id="addr-street" value="${esc(current.street || "")}" autocomplete="off" placeholder="Rua das Flores"></label>
        <label class="field"><span>Número</span><input class="input" id="addr-number" value="${esc(current.number || "")}" autocomplete="off" placeholder="123"></label>
        <label class="field"><span>Complemento</span><input class="input" id="addr-complement" value="${esc(current.complement || "")}" autocomplete="off" placeholder="Apto 12, casa"></label>
        <label class="field" style="grid-column:1/-1"><span>Ponto de referência</span><input class="input" id="addr-reference" value="${esc(current.reference || "")}" autocomplete="off" placeholder="Portão azul, ao lado da padaria"></label>
        <label class="field" style="grid-column:1/-1"><span>Subir / acesso</span><input class="input" id="addr-access" value="${esc(current.access_notes || "")}" autocomplete="off" placeholder="Apto 302, elevador, portaria, escada"></label>
        <label class="field"><span>Bairro</span><input class="input" id="addr-district" value="${esc(current.district || "")}" autocomplete="off"></label>
        <label class="field"><span>Cidade</span><input class="input" id="addr-city" value="${esc(current.city || "")}" autocomplete="off"></label>
        <label class="field"><span>Estado</span><input class="input" id="addr-state" value="${esc(current.state || "")}" autocomplete="off" maxlength="2" placeholder="RJ"></label>
        <label class="field"><span>CEP</span><input class="input" id="addr-postal" value="${esc(current.postal_code || "")}" autocomplete="off"></label>
      </div>`,
    confirmLabel: "Salvar endereço",
    onConfirm: async () => {
      const payload = {
        street: ($("#addr-street")?.value || "").trim(),
        number: ($("#addr-number")?.value || "").trim(),
        complement: ($("#addr-complement")?.value || "").trim(),
        reference: ($("#addr-reference")?.value || "").trim(),
        access_notes: ($("#addr-access")?.value || "").trim(),
        district: ($("#addr-district")?.value || "").trim(),
        city: ($("#addr-city")?.value || "").trim(),
        state: ($("#addr-state")?.value || "").trim().toUpperCase(),
        postal_code: ($("#addr-postal")?.value || "").trim(),
      };
      if (!payload.street) throw new Error("Informe a rua do endereço");
      await api(`/api/orders/${order.id}/address`, payload);
      closeModal();
      await load();
      toast("Endereço salvo", "ok");
    },
  });
}

async function confirmPayment(id) {
  const order = state.data.orders.find((item) => item.id === id);
  if (!order) return;
  const method = order.payment_method || (state.data.payments.policy.mode === "mercadopago" ? "cash" : "pix_static");
  openModal({
    title: `Confirmar pagamento do pedido #${order.number}`,
    body: `
      <p class="muted" style="margin:0;font-size:13px">A confirmação é registrada como evidência e o pedido entra em preparo imediatamente.</p>
      <div class="field"><label>Forma de pagamento</label>
        <select class="input" id="payment-method">
          <option value="pix_static" ${method === "pix_static" ? "selected" : ""}>Pix</option>
          <option value="cash" ${method === "cash" ? "selected" : ""}>Dinheiro na entrega</option>
          <option value="card" ${method === "card" ? "selected" : ""}>Cartão na entrega</option>
        </select>
      </div>
      <div class="field"><label>Quem confirmou</label><input class="input" id="declared-by" value="admin"></div>
      <div class="field"><label>Observação</label><textarea class="textarea" id="declaration">Pagamento confirmado pelo atendente.</textarea></div>`,
    confirmLabel: "Confirmar e iniciar",
    onConfirm: async () => {
      await api(`/api/orders/${id}/confirm`, {
        declared_by: $("#declared-by").value.trim() || "admin",
        declaration: $("#declaration").value.trim() || "Pagamento confirmado pelo atendente.",
        method: $("#payment-method").value,
      });
      toast("Pagamento confirmado. Pedido em preparo.", "ok");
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

document.addEventListener("input", (event) => {
  if (event.target.id === "wa-suggest-text" && state.waSuggestion) {
    state.waSuggestion.text = event.target.value;
  }
  if (event.target.id === "ma-text" && state.menuAssistant) {
    state.menuAssistant.input = event.target.value;
  }
});

document.addEventListener("change", (event) => {
  if (event.target.id === "ma-file") {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (file) maUpload(file);
    return;
  }
  if (event.target.id === "menu-delivery-pay") {
    state.menuDeliveryPayment = event.target.checked;
    try {
      localStorage.setItem("anota.menuDeliveryPay", state.menuDeliveryPayment ? "1" : "0");
    } catch {
      /* preferência local indisponível */
    }
    if (state.waSuggestion && state.waSuggestion.source === "menu") {
      const thread = ((state.data && state.data.whatsapp && state.data.whatsapp.threads) || []).find(
        (item) => item.id === state.waSuggestion.threadId,
      );
      const built = buildMenuReply(thread);
      state.waSuggestion = {
        threadId: state.waSuggestion.threadId,
        loading: false,
        text: built.text,
        items: built.items,
        error: built.error,
        blocked: false,
        source: "menu",
      };
    }
    render();
    return;
  }
  if (event.target.id === "ai-auto") {
    state.autoReply = event.target.checked;
    try {
      localStorage.setItem("anota.autoReply", state.autoReply ? "1" : "0");
    } catch {
      /* preferência local indisponível */
    }
    if (state.autoReply) maybeAutoSuggest();
    return;
  }
  if (event.target.matches("[data-action='wa-kind']")) {
    const threadId = event.target.dataset.id;
    const kind = event.target.value || "unknown";
    if (!threadId) return;
    state.contactKinds[threadId] = kind;
    try {
      localStorage.setItem("anota.contactKinds", JSON.stringify(state.contactKinds));
    } catch {
      /* preferência local indisponível */
    }
    if (kind !== "customer") state.waSuggestion = null;
    render();
    api("/api/whatsapp/kind", { thread_id: threadId, kind }).catch(() => {
      /* versão antiga do console: mantém só a preferência local */
    });
    if (kind === "customer") maybeAutoSuggest();
  }
});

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

    case "tx-tab":
      state.txTab = target.dataset.tab || "orders";
      render();
      break;

    case "agent-focus":
      agentToggle(true);
      setTimeout(() => $("#agent-input")?.focus(), 60);
      break;

    case "agent-toggle":
      agentToggle();
      break;

    case "agent-clear":
      state.agentLog = [];
      agentSaveLog();
      agentRender();
      break;

    case "agent-prompt":
      agentAsk(target.dataset.prompt || "");
      break;

    case "agent-setup":
      state.settingsTab = "service";
      location.hash = "#/settings";
      setTimeout(() => document.getElementById("ai")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
      break;

    case "informativos-sync": {
      try {
        const resultado = await api("/api/informativos/sync", {});
        if (resultado.ok) {
          toast(
            resultado.novos ? `${resultado.novos} informativo(s) novo(s)` : "Nenhum informativo novo",
            "ok",
          );
          await loadNotifications();
        } else {
          toast(resultado.erro || "Não foi possível verificar agora", "bad");
        }
      } catch (error) {
        toast(error.message || "Falha ao verificar informativos", "bad");
      }
      break;
    }

    case "wa-mode":
      state.msgMode = target.dataset.mode === "outbox" ? "outbox" : "inbox";
      render();
      break;

    case "wa-thread":
      state.msgThread = target.dataset.id;
      state.msgMode = "inbox";
      render();
      maybeAutoSuggest();
      break;

    case "wa-open": {
      const threadId = target.dataset.id;
      if (!threadId) break;
      try {
        const result = await api("/api/whatsapp/open", { thread_id: threadId });
        toast(
          `Conversa aberta${result.chat ? `: ${result.chat}` : ""}. A leitura atualiza em instantes.`,
          "ok",
        );
      } catch (error) {
        toast(error.message || "Falha ao abrir a conversa", "bad");
      }
      break;
    }

    case "wa-suggest":
      if (target.dataset.id) await requestSuggestion(target.dataset.id);
      break;

    case "wa-menu": {
      const threadId = target.dataset.id;
      if (!threadId) break;
      if (contactKind(threadId) !== "customer") {
        toast("Marque o contato como cliente para montar o cardápio", "bad");
        break;
      }
      const thread = ((state.data && state.data.whatsapp && state.data.whatsapp.threads) || []).find(
        (item) => item.id === threadId,
      );
      const built = buildMenuReply(thread);
      state.waSuggestion = {
        threadId,
        loading: false,
        text: built.text,
        items: built.items,
        error: built.error,
        blocked: false,
        source: "menu",
      };
      render();
      if (built.items.length) generateCard(threadId, built.items);
      break;
    }

    case "wa-fill": {
      const threadId = target.dataset.id;
      if (contactKind(threadId) !== "customer") {
        toast("Marque o contato como cliente antes de preencher", "bad");
        break;
      }
      const text = document.getElementById("wa-suggest-text")?.value.trim() || "";
      if (!text) {
        toast("A sugestão está vazia", "bad");
        break;
      }
      try {
        const result = await api("/api/whatsapp/fill", { thread_id: threadId, body: text });
        toast(`Campo preenchido${result.chat ? ` para ${result.chat}` : ""}. Revise e envie.`, "ok");
      } catch (error) {
        toast(error.message || "Falha ao preencher o campo", "bad");
      }
      break;
    }

    case "wa-dismiss": {
      const thread = ((state.data && state.data.whatsapp && state.data.whatsapp.threads) || []).find(
        (item) => item.id === (state.waSuggestion && state.waSuggestion.threadId),
      );
      if (thread) {
        const last = (thread.messages || [])[thread.messages.length - 1];
        state.waAutoSeen[thread.id] = (last && last.id) || "";
      }
      state.waSuggestion = null;
      render();
      break;
    }

    case "wa-copy": {
      const text = document.getElementById("wa-suggest-text")?.value.trim() || "";
      if (!text) {
        toast("A sugestão está vazia", "bad");
        break;
      }
      const copied = await copyText(text);
      toast(copied ? "Texto copiado. Cole no WhatsApp." : "Não foi possível copiar", copied ? "ok" : "bad");
      break;
    }

    case "wa-paste": {
      const threadId = target.dataset.id;
      if (!threadId) break;
      if (contactKind(threadId) !== "customer") {
        toast("Marque o contato como cliente antes de colar", "bad");
        break;
      }
      try {
        const result = await api("/api/whatsapp/paste", { thread_id: threadId });
        toast(`Campo preenchido${result.chat ? ` para ${result.chat}` : ""}. Revise e envie.`, "ok");
      } catch (error) {
        toast(error.message || "Falha ao colar no campo", "bad");
      }
      break;
    }

    case "wa-card": {
      const threadId = target.dataset.id;
      if (!threadId) break;
      const items = (state.waSuggestion && state.waSuggestion.items) || [];
      generateCard(threadId, items);
      break;
    }

    case "wa-card-paste": {
      const threadId = target.dataset.id;
      if (!threadId) break;
      if (contactKind(threadId) !== "customer") {
        toast("Marque o contato como cliente antes de anexar", "bad");
        break;
      }
      const items = (state.waSuggestion && state.waSuggestion.items) || [];
      try {
        const result = await api("/api/whatsapp/menu-card/paste", {
          thread_id: threadId,
          item_ids: items.map((item) => item.id).filter(Boolean),
        });
        toast(
          result.attached === false
            ? "Imagem enviada ao campo; confirme no WhatsApp."
            : "Imagem anexada. Revise e envie.",
          "ok",
        );
      } catch (error) {
        toast(error.message || "Falha ao anexar a imagem", "bad");
      }
      break;
    }

    case "wa-order-detect": {
      const threadId = target.dataset.id;
      if (!threadId) break;
      if (contactKind(threadId) !== "customer") {
        toast("Marque o contato como cliente para detectar pedidos", "bad");
        break;
      }
      const token = ++state.waOrderRequest;
      state.waOrder = { threadId, loading: true };
      render();
      try {
        const result = await api("/api/whatsapp/order/detect", { thread_id: threadId });
        if (token !== state.waOrderRequest) return;
        state.waOrder = { ...result, threadId };
      } catch (error) {
        if (token !== state.waOrderRequest) return;
        state.waOrder = { threadId, error: error.message || "Falha ao detectar pedido" };
      }
      render();
      break;
    }

    case "wa-order-commit": {
      const order = state.waOrder;
      if (!order || order.loading) break;
      try {
        const result = await api("/api/whatsapp/order/commit", {
          thread_id: order.threadId,
          intent: order.intent,
          reference_order: order.reference_order,
          items: (order.items || []).map((item) => ({
            id: item.item_id,
            qty: item.qty,
            notes: item.notes,
          })),
          notes: order.notes,
          fulfillment: order.fulfillment,
          address: order.address,
          delivery_fee_cents: order.delivery_fee_cents,
          discount_cents: order.discount_cents,
        });
        state.waOrder = null;
        await load();
        toast(`Pedido #${result.number} em rascunho. Pagamento em A receber.`, "ok");
      } catch (error) {
        toast(error.message || "Falha ao criar pedido", "bad");
      }
      break;
    }

    case "wa-order-dismiss":
      state.waOrder = null;
      render();
      break;

    case "open-order":
      openOrder(id);
      break;

    case "order-address": {
      const order = (state.data?.orders || []).find((item) => item.id === id);
      if (order) addressModal(order);
      break;
    }

    case "dismiss-kitchen":
      if (id) dismissKitchenNode(id);
      break;

    case "kitchen-sound":
      state.kitchenSound = !state.kitchenSound;
      try {
        localStorage.setItem("anota.kitchenSound", state.kitchenSound ? "1" : "0");
      } catch {
        /* preferência local indisponível */
      }
      if (state.kitchenSound) beepKitchen();
      render();
      break;

    case "kitchen-mode":
      state.kitchenMode = !state.kitchenMode;
      try {
        localStorage.setItem("anota.kitchenMode", state.kitchenMode ? "1" : "0");
      } catch {
        /* preferência local indisponível */
      }
      applyKitchenMode();
      render();
      break;

    case "kitchen-fullscreen":
      if (document.fullscreenElement) {
        document.exitFullscreen?.();
      } else {
        document.documentElement.requestFullscreen?.();
      }
      break;

    case "kitchen-action": {
      const to = target.dataset.to;
      if (!id || !to) break;
      try {
        if (to === "start-production") {
          await startProduction(id);
        } else {
          await api(`/api/orders/${id}/transition`, { to });
        }
        dismissKitchenNode(id);
        await load();
        toast("Status atualizado", "ok");
      } catch (error) {
        toast(error.message || "Falha ao atualizar o status", "bad");
      }
      break;
    }

    case "start-production": {
      if (!id) break;
      try {
        await startProduction(id);
        dismissKitchenNode(id);
        await load();
        toast("Pedido em preparo", "ok");
      } catch (error) {
        toast(error.message || "Falha ao iniciar o preparo", "bad");
      }
      break;
    }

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

    case "apply-adjust": {
      const mode = ($("#adjust-mode") || {}).value || "percent";
      const value = (($("#adjust-value") || {}).value || "").trim();
      const reason = (($("#adjust-reason") || {}).value || "").trim();
      if (!value) {
        toast("Informe o desconto ou o valor final", "bad");
        break;
      }
      const payload = { reason };
      if (mode === "percent") payload.percent = value;
      else if (mode === "total") payload.total = value;
      else payload.discount = value;
      try {
        const result = await api(`/api/orders/${id}/adjust`, payload);
        await load();
        if (result.charge_error) {
          toast(`Valor atualizado, mas a cobrança Pix falhou: ${result.charge_error}`, "bad");
        } else if (result.charge_changed) {
          toast(`Valor atualizado para ${money(result.total_cents)}. Nova cobrança Pix gerada.`, "ok");
        } else {
          toast(`Valor atualizado para ${money(result.total_cents)}`, "ok");
        }
      } catch (error) {
        toast(error.message || "Falha ao ajustar o valor", "bad");
      }
      break;
    }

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
      const pixKey = $("#pix-key") ? $("#pix-key").value.trim() : "";
      const manualConfirm = $("#manual-confirm") ? $("#manual-confirm").checked : true;
      await run(
        () => api("/api/payment/policy", {
          mode: state.data.payments.policy.mode,
          allow_admin_declaration: allow,
          admin_ids: admins,
          pix_key: pixKey,
          manual_confirmation: manualConfirm,
        }),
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

    case "simulate-pix": {
      try {
        const result = await api("/api/mp/simulate", { order_id: id });
        if (result.notification) {
          await openPixModal(result.notification);
        }
        await loadNotifications();
      } catch (error) {
        toast(error.message || "Falha ao simular o Pix", "bad");
      }
      break;
    }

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

    case "map-filter":
      state.mapFilter = target.dataset.filter || "todo";
      state.mapData = null;
      render();
      await loadMap(state.mapFilter);
      break;

    case "map-geocode": {
      try {
        const result = await api("/api/geo/geocode-missing", { limit: 12 });
        toast(`${result.updated} endereço(s) localizado(s)`, "ok");
        state.mapData = null;
        await loadMap(state.mapFilter);
      } catch (error) {
        toast(error.message || "Falha ao buscar coordenadas", "bad");
      }
      break;
    }

    case "indicator-period":
      state.indicatorDays = Number(target.dataset.days) || 30;
      state.indicators = null;
      render();
      await loadIndicators(state.indicatorDays);
      break;

    case "mp-filter":
      state.mpFilter = target.dataset.filter;
      render();
      break;

    case "mp-tab":
      state.mpTab = target.dataset.tab === "out" ? "out" : "in";
      render();
      if (state.mpTab === "out") loadExpenses(state.exDays, { quiet: true });
      break;

    case "ex-period":
      state.exDays = Number(target.dataset.days) || 30;
      render();
      loadExpenses(state.exDays);
      break;

    case "ex-person":
      state.exPerson = target.dataset.person || "all";
      render();
      loadExpenses(state.exDays);
      break;

    case "ex-category": {
      const raw = target.dataset.id;
      const selected = raw === "none" ? "uncategorized" : raw;
      state.exCategory = state.exCategory === selected ? "all" : selected;
      render();
      loadExpenses(state.exDays);
      break;
    }

    case "ex-new":
      exNewModal();
      break;

    case "ex-import":
      exImportModal();
      break;

    case "ex-pick-file":
      $("#ex-file")?.click();
      break;

    case "ex-classify": {
      const expense = (state.exData?.expenses || []).find((item) => item.id === id);
      if (expense) exClassifyModal(expense);
      break;
    }

    case "ex-categories":
      exCategoriesModal();
      break;

    case "ex-rules":
      exRulesModal();
      break;

    case "ex-add-category": {
      const name = ($("#ex-new-category")?.value || "").trim();
      if (!name) {
        toast("Informe o nome da categoria", "bad");
        break;
      }
      try {
        const result = await api("/api/expense-categories", { name, ...expenseFilterPayload() });
        applyExpenseStats(result);
        render();
        exCategoriesModal();
        toast("Categoria criada", "ok");
      } catch (error) {
        toast(error.message || "Falha ao criar categoria", "bad");
      }
      break;
    }

    case "ex-del-category":
      try {
        const result = await api("/api/expense-categories/delete", { id, ...expenseFilterPayload() });
        applyExpenseStats(result);
        render();
        exCategoriesModal();
        toast("Categoria removida", "ok");
      } catch (error) {
        toast(error.message || "Falha ao remover categoria", "bad");
      }
      break;

    case "ex-add-rule": {
      const pattern = ($("#ex-rule-pattern")?.value || "").trim();
      const categoryId = $("#ex-rule-category")?.value || "";
      if (!pattern || !categoryId) {
        toast("Informe a palavra-chave e a categoria", "bad");
        break;
      }
      try {
        const result = await api("/api/expense-rules", { pattern, category_id: categoryId, ...expenseFilterPayload() });
        applyExpenseStats(result);
        render();
        exRulesModal();
        toast("Regra criada", "ok");
      } catch (error) {
        toast(error.message || "Falha ao criar regra", "bad");
      }
      break;
    }

    case "ex-del-rule":
      try {
        const result = await api("/api/expense-rules/delete", { id, ...expenseFilterPayload() });
        applyExpenseStats(result);
        render();
        exRulesModal();
        toast("Regra removida", "ok");
      } catch (error) {
        toast(error.message || "Falha ao remover regra", "bad");
      }
      break;

    case "ma-open":
      openMenuAssistant();
      break;

    case "ma-send":
      await maSend();
      break;

    case "ma-add-url": {
      const assistant = state.menuAssistant;
      const url = document.getElementById("ma-url")?.value.trim() || "";
      if (assistant && url) {
        assistant.images.push({ url });
        renderMenuAssistant();
      }
      break;
    }

    case "ma-remove-image": {
      const assistant = state.menuAssistant;
      const index = Number(target.dataset.index);
      if (assistant && Number.isInteger(index)) {
        assistant.images.splice(index, 1);
        renderMenuAssistant();
      }
      break;
    }

    case "ma-commit":
      await maCommit();
      break;

    case "ma-reset":
      state.menuAssistant = {
        messages: [],
        images: [],
        proposal: [],
        missing: [],
        input: "",
        loading: false,
      };
      renderMenuAssistant();
      break;

    case "kc-open":
      state.kc = { url: state.kc.url || "", preview: null };
      kcModal();
      break;

    case "kc-reset":
      state.kc.preview = null;
      kcModal();
      break;

    case "settings-tab":
      state.settingsTab = target.dataset.tab || "general";
      applySettingsTab();
      break;

    case "auto-send-save": {
      const enabled = Boolean(($("#auto-send-enabled") || {}).checked);
      const mode = (($("#auto-send-mode") || {}).value) || "heuristic";
      if (enabled && mode === "llm" && !state.data.ai?.configured) {
        toast("Configure a chave do DeepSeek para usar o modo LLM", "bad");
        break;
      }
      openModal({
        title: enabled ? "Ativar resposta automática" : "Desativar resposta automática",
        body: enabled
          ? `<p class="muted" style="margin:0 0 10px;font-size:13px">O sistema vai ler mensagens novas e responder sozinho aos clientes no modo <strong>${mode === "llm" ? "LLM" : "heurístico"}</strong>.</p>
             <div class="note privacy"><span>${icon("info", 18)}</span><div>O envio usa sua conta do WhatsApp e é de sua responsabilidade. Pedidos, saudações, pagamentos, dúvidas e reclamações podem receber resposta; fornecedor, spam e contatos marcados como "outro" não recebem.</div></div>`
          : `<p class="muted" style="margin:0;font-size:13px">As respostas automáticas serão desligadas. Nenhuma mensagem será enviada até você ligar de novo.</p>`,
        confirmLabel: enabled ? "Ativar e assumir" : "Desativar",
        danger: enabled,
        onConfirm: async () => {
          try {
            await api("/api/whatsapp/auto-reply", { enabled, mode });
            closeModal();
            await load();
            toast(enabled ? `Resposta automática ligada (${mode === "llm" ? "LLM" : "heurístico"})` : "Resposta automática desligada", "ok");
          } catch (error) {
            toast(error.message || "Falha ao salvar a resposta automática", "bad");
          }
        },
      });
      break;
    }

    case "kitchen-save": {
      const tolerance = parseInt(($("#kitchen-tolerance") || {}).value, 10) || 25;
      const delivery = parseInt(($("#delivery-tolerance") || {}).value, 10) || 30;
      const estimate = parseInt(($("#delivery-estimate") || {}).value, 10) || 50;
      const feeValue = parseFloat(($("#delivery-fee") || {}).value);
      const feeCents = Math.max(0, Math.round((Number.isFinite(feeValue) ? feeValue : 5) * 100));
      const requestReference = Boolean(($("#delivery-reference") || {}).checked);
      const requestAccess = Boolean(($("#delivery-access") || {}).checked);
      await run(
        () => api("/api/kitchen/config", {
          tolerance_minutes: tolerance,
          delivery_tolerance_minutes: delivery,
          delivery_estimate_minutes: estimate,
          delivery_fee_cents: feeCents,
          request_reference: requestReference,
          request_access: requestAccess,
        }),
        "Tempos da cozinha salvos",
      );
      break;
    }

    case "item-toggle": {
      const id = target.dataset.id;
      if (!id) break;
      const next = target.dataset.active !== "1";
      await run(
        () => api(`/api/items/${id}/active`, { active: next }),
        next ? "Prato ativado" : "Prato desativado",
      );
      break;
    }

    case "printer-scan": {
      try {
        const response = await fetch("/api/printers", { cache: "no-store" });
        const data = await response.json();
        state.printers = data.items || [];
        render();
        toast(`${state.printers.length} impressora(s) encontrada(s)`, "ok");
      } catch (error) {
        toast(error.message || "Falha ao detectar impressoras", "bad");
      }
      break;
    }

    case "printer-save": {
      const printer = (($("#printer-name") || {}).value || "").trim();
      const enabled = Boolean(($("#printer-enabled") || {}).checked);
      const copies = parseInt(($("#printer-copies") || {}).value, 10) || 1;
      const width = parseInt(($("#printer-width") || {}).value, 10) || 42;
      await run(
        () => api("/api/printers/config", { printer, enabled, copies, width }),
        "Impressora salva",
      );
      break;
    }

    case "print-order": {
      try {
        const result = await api(`/api/orders/${id}/print`, {});
        const status = result.job?.status;
        toast(
          status === "printed"
            ? "Comanda impressa"
            : status === "failed"
              ? "Falha ao imprimir. Veja a impressora."
              : "Comanda na fila da impressora",
          status === "failed" ? "bad" : "ok",
        );
        await load();
      } catch (error) {
        toast(error.message || "Falha ao imprimir a comanda", "bad");
      }
      break;
    }

    case "ai-save":
      try {
        const autoReply = Boolean($("#ai-auto")?.checked);
        state.autoReply = autoReply;
        try {
          localStorage.setItem("anota.autoReply", autoReply ? "1" : "0");
        } catch {
          /* preferência local indisponível */
        }
        await api("/api/ai/settings", {
          enabled: $("#ai-enabled").checked,
          model: $("#ai-model").value.trim(),
          base_url: $("#ai-base").value.trim(),
          api_key: $("#ai-key").value.trim() || null,
          auto_reply: autoReply,
        });
        await load();
        toast("Configuração de IA salva", "ok");
      } catch (error) {
        toast(error.message || "Falha ao salvar IA", "bad");
      }
      break;

    case "ai-test":
      try {
        const result = await api("/api/ai/test", {});
        toast(`DeepSeek ok · ${result.result.kind}`, "ok");
      } catch (error) {
        toast(error.message || "Falha no teste do DeepSeek", "bad");
      }
      break;

    case "ai-retry":
      try {
        await api("/api/ai/retry", {});
        await load();
        toast("Mensagens reenfileiradas para o LLM", "ok");
      } catch (error) {
        toast(error.message || "Falha ao reenfileirar", "bad");
      }
      break;

    case "ai-clear":
      openModal({
        title: "Remover chave do DeepSeek",
        body: `<p class="muted" style="margin:0">A chave será apagada deste computador e todas as funções de LLM serão desativadas. A triagem por regras continua funcionando.</p>`,
        confirmLabel: "Remover chave",
        danger: true,
        onConfirm: async () => {
          await api("/api/ai/clear", {});
          await load();
          toast("Chave removida. Funções de LLM desativadas.", "ok");
        },
      });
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
      if (item.payload && item.payload.kind === "customer_waiting" && item.payload.thread_id) {
        state.msgThread = item.payload.thread_id;
        state.msgMode = "inbox";
        location.hash = "#/messages";
        render();
        toast(`${item.title} · ${item.body}`, "warn");
      } else if (item.kind === "mp_pix") {
        if (!state.mpData) await loadMp(state.mpDays);
        openPixModal(item);
      } else if (item.payload && item.payload.kind === "informativo" && item.payload.url) {
        window.open(item.payload.url, "_blank", "noopener");
        toast(item.title, "ok");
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

    case "link-pix": {
      const transactionId = id;
      const orderId = ($("#pix-link-order") || {}).value || "";
      if (!transactionId || !orderId) {
        toast("Escolha um pedido para vincular", "bad");
        break;
      }
      try {
        const result = await api(
          `/api/mp/transactions/${encodeURIComponent(transactionId)}/link`,
          { order_id: orderId },
        );
        closeModal();
        state.mpData = null;
        await load();
        await loadMp(state.mpDays);
        await loadNotifications();
        toast(`Pix vinculado ao pedido #${result.order_number}. Fatura confirmada.`, "ok");
      } catch (error) {
        toast(error.message || "Falha ao vincular o Pix", "bad");
      }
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
  if (event.target && event.target.id === "ex-search") {
    state.exQuery = event.target.value.trim();
    clearTimeout(state.exSearchTimer);
    state.exSearchTimer = setTimeout(() => {
      loadExpenses(state.exDays, { quiet: true });
    }, 350);
  }
});

window.addEventListener("hashchange", () => {
  state.view = viewFromHash();
  render();
  agentRender();
});

setInterval(() => {
  if (!state.lastLoaded) return;
  const seconds = Math.round((Date.now() - state.lastLoaded) / 1000);
  $("#live").textContent = seconds < 5 ? "Atualizado agora" : `Atualizado há ${seconds}s`;
}, 1000);

let pollInFlight = false;
setInterval(() => {
  if (DEMO_MODE) return;
  if (document.hidden || pollInFlight) return;
  if (state.view !== "messages") return;
  if (!$("#modal-overlay").hidden) return;
  const active = document.activeElement;
  if (active && active.id === "wa-suggest-text") return;
  pollInFlight = true;
  load().finally(() => {
    pollInFlight = false;
  });
}, 3_000);

setInterval(() => {
  if (DEMO_MODE) return;
  if (document.hidden || pollInFlight) return;
  if (state.view !== "kitchen") return;
  if (!$("#modal-overlay").hidden) return;
  pollInFlight = true;
  load().finally(() => {
    pollInFlight = false;
  });
}, 4_000);

setInterval(() => {
  if (DEMO_MODE) return;
  if (document.hidden || pollInFlight) return;
  if (state.view !== "map") return;
  if (!$("#modal-overlay").hidden) return;
  refreshMapSilent();
}, 10_000);

setInterval(() => {
  if (DEMO_MODE) return;
  if (document.hidden) return;
  if (state.view === "map") return;
  const active = document.activeElement;
  if (active && ["INPUT", "TEXTAREA"].includes(active.tagName)) return;
  load();
}, 10_000);

setInterval(() => {
  if (DEMO_MODE) return;
  maybeKitchenReminders();
}, 120_000);

document.documentElement.dataset.theme = (() => {
  const stored = localStorage.getItem("anota.theme") || localStorage.getItem("anota-theme");
  if (THEMES.some((theme) => theme.id === stored)) return stored;
  return stored === "light" ? "papel" : "grafite";
})();
agentInit();
load(true).then(() => loadNotifications());
setInterval(() => {
  if (DEMO_MODE) return;
  if (!document.hidden) loadNotifications();
}, 4_000);
