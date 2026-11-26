/**
 * Background (event page MV3 do Firefox) do anota.aqui.
 *
 * F0: esqueleto. Não há caminho de envio de mensagens em nenhum ponto.
 * O canal com o core é native messaging; WebSocket loopback não é usado aqui.
 */

const PRODUCT = "anota.aqui";
const VERSION = "0.1.0";
const NATIVE_HOST = "anota_aqui";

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
  return undefined;
});

browser.runtime.onInstalled.addListener(() => {
  console.info(`[${PRODUCT}] ${VERSION} instalado`);
});
