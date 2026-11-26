/** Framing do native messaging: uint32 LE com o tamanho + JSON UTF-8. */

export const MAX_NATIVE_BYTES = 1024 * 1024;

export function encodeNative(value: unknown): Uint8Array {
  const json = Buffer.from(JSON.stringify(value), "utf8");
  if (json.length > MAX_NATIVE_BYTES) throw new Error("mensagem maior que 1 MiB");
  const out = Buffer.allocUnsafe(4 + json.length);
  out.writeUInt32LE(json.length, 0);
  json.copy(out, 4);
  return out;
}

export interface DecodedNative {
  messages: unknown[];
  rest: Buffer;
}

export function decodeNative(input: Buffer): DecodedNative {
  const messages: unknown[] = [];
  let buffer = input;

  while (buffer.length >= 4) {
    const size = buffer.readUInt32LE(0);
    if (size > MAX_NATIVE_BYTES) throw new Error(`frame inválido: ${size} bytes`);
    if (buffer.length < 4 + size) break;

    const body = buffer.subarray(4, 4 + size).toString("utf8");
    messages.push(JSON.parse(body));
    buffer = buffer.subarray(4 + size);
  }

  return { messages, rest: buffer };
}
