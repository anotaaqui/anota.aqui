# ADR 0006 — Impressão por spooler RAW

**Status:** aceito

## Contexto

Firefox não tem WebUSB; Web Serial só cobre USB-serial. Impressoras térmicas de balcão (Elgin, Epson, Bematech) são USB *printer-class* ou rede. O concorrente usa um agente desktop próprio; nós já temos um companion.

## Decisão

O core renderiza ESC/POS e envia via `WritePrinter` com datatype `RAW` no spooler do Windows, usando o driver do fabricante. Fallback imediato: TCP 9100. Serial fica para depois (Web Serial ou `serialport` no companion).

## Consequências

- Sem Zadig/WinUSB: a impressora continua disponível para o resto do sistema.
- Idempotência por `order_id + station + revision` evita comanda duplicada.
- Preview em texto de 48 colunas é o teste de layout antes de imprimir.
- Driver do fabricante é pré-requisito de implantação.
