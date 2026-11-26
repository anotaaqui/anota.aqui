/**
 * Leitor da conversa aberta no WhatsApp Web.
 *
 * Lê apenas o texto visível da conversa atual e envia para o console local.
 * Não envia mensagens, não clica em botão e não altera o DOM.
 */

(() => {
  const MAX_MESSAGES = 40;
  let timer = null;
  let lastSignature = "";

  const textOf = (element) => (element?.innerText || "").replace(/\s+/g, " ").trim();

  function extract() {
    const main = document.querySelector("#main");
    if (!main) return null;

    const header = main.querySelector("header span[title], header [dir='auto']");
    const name = header?.getAttribute("title") || textOf(header) || "";

    const messages = [];
    let phone = "";

    for (const row of main.querySelectorAll("div[role='row']")) {
      const bubble = row.querySelector(".message-in, .message-out");
      if (!bubble) continue;

      const text = textOf(bubble.querySelector(".selectable-text") || bubble.querySelector("span[dir='ltr']"));
      if (!text) continue;

      const holder = bubble.closest("[data-id]") || row.querySelector("[data-id]");
      const waId = holder?.getAttribute("data-id") || "";
      const metaElement = bubble.querySelector("[data-pre-plain-text]") || row.querySelector("[data-pre-plain-text]");
      const meta = metaElement?.getAttribute("data-pre-plain-text") || "";
      const direction = bubble.classList.contains("message-out") ? "out" : "in";
      const author = meta.match(/\]\s*([^:]+):/)?.[1]?.trim();
      const time = meta.match(/\[(\d{1,2}:\d{2})/)?.[1];
      const date = meta.match(/(\d{2}\/\d{2}\/\d{4})/)?.[1];

      if (!phone) {
        const match = waId.match(/(\d{10,15})@c\.us/);
        if (match) phone = match[1];
      }

      messages.push({
        wa_id: waId || undefined,
        direction,
        body: text.slice(0, 4000),
        author: author || (direction === "out" ? "atendente" : name),
        time,
        date,
      });
    }

    if (!messages.length) return null;
    return { contact: { name, phone }, messages: messages.slice(-MAX_MESSAGES) };
  }

  function send() {
    const payload = extract();
    if (!payload) return;
    const signature = JSON.stringify([
      payload.contact.name,
      payload.contact.phone,
      payload.messages.slice(-8).map((message) => message.wa_id || message.body),
    ]);
    if (signature === lastSignature) return;
    lastSignature = signature;
    browser.runtime.sendMessage({ type: "wa-snapshot", payload }).catch(() => {
      /* console local pode estar desligado; tenta de novo no próximo ciclo */
    });
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(send, 1500);
  }

  const observer = new MutationObserver(schedule);
  observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  setInterval(() => {
    if (document.visibilityState === "visible") send();
  }, 12000);
  setTimeout(send, 2500);
})();
