"use strict";

const card = document.getElementById("card");
const token = location.pathname.split("/").filter(Boolean).pop();

const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
const money = (cents) => (Number(cents || 0) / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

function renderError(message) {
  card.innerHTML = `<div class="error"><strong>Pedido não encontrado</strong>${esc(message || "Confira o link com o restaurante.")}</div>`;
}

function render(data) {
  const eta = data.status === "out_for_delivery" && data.eta_minutes
    ? `<div class="eta"><span>Previsão de entrega</span><b>~${data.eta_minutes} min</b></div>`
    : "";
  const canceled = data.canceled
    ? `<div class="canceled">Este pedido foi cancelado. Fale com o restaurante se precisar de ajuda.</div>`
    : "";

  card.innerHTML = `
    <div class="head">
      <div class="row">
        <span class="order">Pedido #${data.number}</span>
        <span class="pill ${data.status === "delivered" ? "ok" : data.canceled ? "bad" : ""}">${esc(data.status_label)}</span>
      </div>
      <h1>${esc(data.status_label)}</h1>
      <p>${esc(data.customer || "")}</p>
    </div>
    ${canceled}
    ${eta}
    <ol class="steps">
      ${data.steps.map((step) => `<li class="${step.done ? "done" : ""} ${step.current ? "current" : ""}">
        <span class="dot"></span>
        <span class="label">${esc(step.label)}</span>
      </li>`).join("")}
    </ol>
    <div class="items">
      ${data.items.map((item) => `<div class="item"><span><span class="qty">${item.qty}×</span>${esc(item.name)}</span><span>${money(item.unit_price_cents * item.qty)}</span></div>`).join("")}
      <div class="total"><span>Total</span><span>${money(data.total_cents)}</span></div>
    </div>
    <div class="footer"><span>anota.aqui</span><span>atualizado automaticamente</span></div>`;
}

async function load() {
  try {
    const response = await fetch(`/api/track/${encodeURIComponent(token)}`, { cache: "no-store" });
    if (!response.ok) {
      renderError(response.status === 404 ? "Confira o link com o restaurante." : "Tente novamente em instantes.");
      return;
    }
    render(await response.json());
  } catch {
    renderError("Sem conexão com o restaurante.");
  }
}

load();
setInterval(load, 15_000);
