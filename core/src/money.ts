/** Dinheiro sempre em centavos inteiros. Nunca float no domínio. */

export function assertCents(value: number, label = "valor"): number {
  if (!Number.isInteger(value)) {
    throw new Error(`${label} deve ser inteiro em centavos (recebido ${value})`);
  }
  if (value < 0) {
    throw new Error(`${label} não pode ser negativo (recebido ${value})`);
  }
  return value;
}

export function sumCents(values: number[]): number {
  return values.reduce((total, value) => total + assertCents(value), 0);
}

/**
 * Converte texto em BRL para centavos.
 * Aceita "R$ 1.234,56", "1234,56", "1234.56" e "1234".
 */
export function brlToCents(input: string): number {
  const raw = String(input).replace(/[^\d.,-]/g, "").trim();
  if (!raw) throw new Error("valor vazio");

  const negative = raw.startsWith("-");
  const cleaned = raw.replace(/-/g, "");

  const hasComma = cleaned.includes(",");
  let normalized: string;

  if (hasComma) {
    normalized = cleaned.replace(/\./g, "").replace(",", ".");
  } else if (/\.\d{3}$/.test(cleaned)) {
    normalized = cleaned.replace(/\./g, "");
  } else {
    normalized = cleaned;
  }

  const parts = normalized.split(".");
  if (parts.length > 2) throw new Error(`valor inválido: ${input}`);

  const whole = Number.parseInt(parts[0] || "0", 10);
  const frac = Number.parseInt((parts[1] ?? "").padEnd(2, "0").slice(0, 2), 10);

  if (!Number.isFinite(whole) || !Number.isFinite(frac)) {
    throw new Error(`valor inválido: ${input}`);
  }

  const cents = whole * 100 + frac;
  return negative ? -cents : cents;
}

/** Formata centavos como "R$ 1.234,56". */
export function centsToBrl(cents: number): string {
  const integer = Math.trunc(cents);
  const sign = integer < 0 ? "-" : "";
  const abs = Math.abs(integer);
  const whole = Math.floor(abs / 100).toString();
  const frac = (abs % 100).toString().padStart(2, "0");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${sign}R$ ${grouped},${frac}`;
}
