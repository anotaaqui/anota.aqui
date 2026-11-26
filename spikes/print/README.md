# Spike — impressão ESC/POS por spooler RAW

Prova de viabilidade do caminho mais arriscado do MVP: mandar bytes ESC/POS para uma térmica **sem** trocar driver por WinUSB e **sem** depender de serviço proprietário.

## O que já está provado

- Layout de 30–80 colunas com preview textual idêntico ao papel.
- Codificação CP850 (acentos) com fallback ASCII.
- Corte, gaveta, negrito e dupla largura.
- Roteamento por setor: a comanda do `bar` não leva item da `cozinha`.

```powershell
python spikes/print/escpos.py --selftest
python spikes/print/escpos.py --demo --out out
```

Saída: `out/comanda.bin` (bytes) e `out/comanda.txt` (preview).

## Envio real

```powershell
powershell -File spikes/print/print-raw.ps1 `
  -BytesPath out\comanda.bin `
  -PrinterName "Elgin i9"
```

O script usa `winspool.drv`: `OpenPrinter` → `StartDocPrinter(RAW)` → `WritePrinter` → `ClosePrinter`. Usa o driver do fabricante, então a impressora continua funcionando para o resto do Windows.

Sem `-PrinterName` (ou com `-DryRun`), retorna metadados e não envia.

## Matriz de teste (pendente de hardware)

| Modelo | Largura | Driver | Resultado |
|---|---|---|---|
| Elgin i9 | 44 | Elgin | pendente |
| Epson TM-T20X | 48 | Epson | pendente |
| Bematech MP-4200 TH | 42 | Bematech | pendente |
| POS-80 genérica | 48 | Generic / Text Only | pendente |

## Portão de saída

Se o RAW falhar em algum modelo, o plano B é TCP 9100 (mesmo payload, sem driver). O renderizador não muda.

## Limitações conhecidas

- Impressoras **fiscais** não são suportadas (somente térmica não-fiscal).
- `Microsoft Print to PDF` não serve como teste: o driver espera EMF, não RAW.
- Status da impressora (papel, offline) não é lido nesta fase; a fila trata como `failed` após timeout.
