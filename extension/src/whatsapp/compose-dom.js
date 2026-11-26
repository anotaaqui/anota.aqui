/**
 * Adaptador de DOM para compor no WhatsApp Web.
 *
 * INVARIANTE: não envia. Não existe clique em botão de enviar, nem evento de
 * teclado. A única escrita é `execCommand('insertText')` com fallback de paste
 * sintético. Quem aperta Enter é o humano.
 */

import { ComposeCode, isComposerEmpty, normalizeText } from "./compose-core.js";

const TEXT_LIMIT = 60_000;

/** Lê o texto atual do campo (contenteditable ou input). */
export function readComposer(el) {
  if (!el) return "";
  if (el.isContentEditable) {
    return normalizeText(el.innerText ?? el.textContent ?? "");
  }
  return normalizeText(el.value ?? "");
}

function placeCaretAtEnd(el) {
  const selection = window.getSelection();
  if (!selection) return;
  const range = document.createRange();
  range.selectNodeContents(el);
  range.collapse(false);
  selection.removeAllRanges();
  selection.addRange(range);
}

/**
 * Escreve o texto no campo. Nunca envia, nunca limpa, nunca pressiona tecla.
 * @returns {{ok: boolean, code: string, value: string}}
 */
export function insertIntoComposer(el, text) {
  const body = String(text ?? "").slice(0, TEXT_LIMIT);
  if (!el) return { ok: false, code: ComposeCode.INSERT_FAILED, value: "" };
  if (!body.trim()) return { ok: false, code: ComposeCode.INSERT_FAILED, value: readComposer(el) };
  if (!isComposerEmpty(readComposer(el))) {
    return { ok: false, code: ComposeCode.COMPOSER_NOT_EMPTY, value: readComposer(el) };
  }

  el.focus();
  placeCaretAtEnd(el);

  let executed = false;
  try {
    executed = document.execCommand("insertText", false, body);
  } catch {
    executed = false;
  }

  if (!executed || normalizeText(readComposer(el)) !== normalizeText(body)) {
    try {
      const data = new DataTransfer();
      data.setData("text/plain", body);
      el.dispatchEvent(
        new ClipboardEvent("paste", {
          clipboardData: data,
          bubbles: true,
          cancelable: true,
        }),
      );
    } catch {
      /* cai no retorno abaixo */
    }
  }

  const value = readComposer(el);
  const ok = normalizeText(value) === normalizeText(body);
  return { ok, code: ok ? ComposeCode.OK : ComposeCode.INSERT_FAILED, value };
}

/** Confere se o campo contém exatamente o texto esperado. */
export function verifyComposer(el, expected) {
  return normalizeText(readComposer(el)) === normalizeText(expected);
}
