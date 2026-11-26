/**
 * Background (event page MV3 do Firefox) do anota.aqui.
 *
 * F0: esqueleto. Não há caminho de envio de mensagens em nenhum ponto.
 * O canal com o core é native messaging; WebSocket loopback não é usado aqui.
 */

const PRODUCT = "anota.aqui";
const VERSION = "0.1.1";
const NATIVE_HOST = "anota_aqui";
const CONSOLE_API = "http://127.0.0.1:8790";

/** @type {Map<string, browser.runtime.Port>} */
const ports = new Map();

export function connectNative(name = NATIVE_HOST) {
  const port = browser.runtime.connectNative(name);
  ports.set(name, port);
  port.onDisconnect.addListener(() => {
    ports.delete(name);
  });
  return port;
}

browser.runtime.onMessage.addListener((message) => {
  if (message?.type === "ping") {
    return Promise.resolve({ ok: true, product: PRODUCT, version: VERSION });
  }
  if (message?.type === "wa-snapshot") {
    return fetch(`${CONSOLE_API}/api/whatsapp/ingest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(message.payload || {}),
    })
      .then(async (response) => ({
        ok: response.ok,
        status: response.status,
        body: await response.json().catch(() => ({})),
      }))
      .catch((error) => ({ ok: false, error: String(error) }));
  }
  return undefined;
});

browser.runtime.onInstalled.addListener(() => {
  console.info(`[${PRODUCT}] ${VERSION} instalado`);
});
