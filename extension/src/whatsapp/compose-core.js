/**
 * Regras puras da composição no WhatsApp.
 *
 * INVARIANTE: este módulo não envia nada. Não existe função de envio.
 * O sistema copia e insere; quem aperta Enter é o humano.
 * Ver docs/adr/0001-invariante-sem-envio.md e tools/check-invariants.py.
 */

export const ComposeCode = Object.freeze({
  OK: "ok",
  TAB_MISSING: "tab_missing",
  NOT_LOGGED_IN: "not_logged_in",
  CHAT_NOT_FOUND: "chat_not_found",
  WRONG_CHAT: "wrong_chat",
  COMPOSER_NOT_EMPTY: "composer_not_empty",
  INSERT_FAILED: "insert_failed",
  TIMEOUT: "timeout",
  THEME_LOCKED: "theme_locked",
  ALREADY_INSERTED: "already_inserted",
  INVALID_STATE: "invalid_state",
});

const COMPOSABLE_STATUSES = new Set(["queued", "blocked"]);
const INSERTED_STATUSES = new Set(["inserting", "inserted"]);

/** Normaliza texto do editor: NBSP, zero-width, CRLF e espaços de borda. */
export function normalizeText(value) {
  return String(value ?? "")
    .replace(/\u00a0/g, " ")
    .replace(/[\u200b-\u200d\ufeff]/g, "")
    .replace(/\r\n?/g, "\n")
    .trim();
}

export function digitsOnly(value) {
  return String(value ?? "").replace(/\D+/g, "");
}

export function isComposerEmpty(value) {
  return normalizeText(value).length === 0;
}

/** Compara telefones tolerando +55 e formatação. */
export function samePhone(a, b) {
  const left = digitsOnly(a);
  const right = digitsOnly(b);
  if (left.length < 10 || right.length < 10) return false;
  const size = Math.min(left.length, right.length, 11);
  return left.slice(-size) === right.slice(-size);
}

/**
 * Confere se o cabeçalho da conversa é do cliente esperado.
 * Aceita número (com ou sem +55) ou nome, quando o cabeçalho não expõe o telefone.
 */
export function matchHeader(headerText, phoneE164, customerName = "") {
  const header = normalizeText(headerText);
  if (!header) return false;

  if (samePhone(header, phoneE164)) return true;

  const name = normalizeText(customerName).toLowerCase();
  if (name.length >= 4 && header.toLowerCase().includes(name)) return true;

  return false;
}

/**
 * Guardas antes de qualquer escrita no campo.
 * Ordem importa: estado, tema, telefone, cabeçalho e, por último, campo vazio.
 */
export function checkComposeGuards(input = {}) {
  const { status, insertAllowed, phoneE164, headerText, customerName, composerText } = input;

  if (INSERTED_STATUSES.has(status)) {
    return { ok: false, code: ComposeCode.ALREADY_INSERTED };
  }
  if (!COMPOSABLE_STATUSES.has(status)) {
    return { ok: false, code: ComposeCode.INVALID_STATE };
  }
  if (insertAllowed === false) {
    return { ok: false, code: ComposeCode.THEME_LOCKED };
  }
  if (digitsOnly(phoneE164).length < 10) {
    return { ok: false, code: ComposeCode.CHAT_NOT_FOUND };
  }
  if (!matchHeader(headerText, phoneE164, customerName)) {
    return { ok: false, code: ComposeCode.WRONG_CHAT };
  }
  if (!isComposerEmpty(composerText)) {
    return { ok: false, code: ComposeCode.COMPOSER_NOT_EMPTY };
  }
  return { ok: true, code: ComposeCode.OK };
}

/** Texto para o operador. Nunca inclui o corpo da mensagem. */
export function describeCode(code) {
  switch (code) {
    case ComposeCode.OK:
      return "Pronto para inserir.";
    case ComposeCode.TAB_MISSING:
      return "Abra o WhatsApp Web nesta janela.";
    case ComposeCode.NOT_LOGGED_IN:
      return "WhatsApp Web não está conectado. Leia o QR Code.";
    case ComposeCode.CHAT_NOT_FOUND:
      return "Cliente sem telefone válido para abrir a conversa.";
    case ComposeCode.WRONG_CHAT:
      return "A conversa aberta não é deste cliente.";
    case ComposeCode.COMPOSER_NOT_EMPTY:
      return "O campo já tem texto. Nada foi sobrescrito.";
    case ComposeCode.INSERT_FAILED:
      return "Não foi possível escrever no campo. A mensagem está no clipboard.";
    case ComposeCode.TIMEOUT:
      return "A conversa demorou a abrir. Tente novamente.";
    case ComposeCode.THEME_LOCKED:
      return "Este tema está em modo somente clipboard.";
    case ComposeCode.ALREADY_INSERTED:
      return "Já existe uma mensagem no campo aguardando envio.";
    case ComposeCode.INVALID_STATE:
      return "Este item não está mais na fila.";
    default:
      return "Falha desconhecida.";
  }
}
