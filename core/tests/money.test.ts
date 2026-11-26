import { describe, expect, test } from "bun:test";
import { brlToCents, centsToBrl, sumCents } from "../src/money";

describe("money", () => {
  test("converte BRL para centavos", () => {
    expect(brlToCents("R$ 1.234,56")).toBe(123456);
    expect(brlToCents("12,50")).toBe(1250);
    expect(brlToCents("12.50")).toBe(1250);
    expect(brlToCents("1.234")).toBe(123400);
    expect(brlToCents("7")).toBe(700);
  });

  test("formata centavos em BRL", () => {
    expect(centsToBrl(123456)).toBe("R$ 1.234,56");
    expect(centsToBrl(5)).toBe("R$ 0,05");
    expect(centsToBrl(-250)).toBe("-R$ 2,50");
  });

  test("soma só inteiros não negativos", () => {
    expect(sumCents([100, 250, 5])).toBe(355);
    expect(() => sumCents([1.5])).toThrow();
    expect(() => sumCents([-1])).toThrow();
  });
});
