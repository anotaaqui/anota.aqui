import base64
from datetime import datetime, timedelta

import pytest

from anota_core.db import make_test_db
from anota_core.expenses import csv_import, repo
from anota_core.expenses.classify import ExpenseError, format_document, infer_person_type


def _now() -> int:
    return int(datetime.now().timestamp() * 1000)


def test_categorias_e_regras_iniciais() -> None:
    conn = make_test_db()
    assert len(repo.categories(conn)) == 10
    assert repo.match_rule(conn, "CERVEJA IPA 500 ML")["category_id"] == "cat_bebidas"
    assert repo.match_rule(conn, "Distribuidora de bebidas")["category_id"] == "cat_bebidas"
    assert repo.match_rule(conn, "pagamento avulso") is None
    conn.close()


def test_gasto_para_cnpj_exige_categoria() -> None:
    conn = make_test_db()
    with pytest.raises(ExpenseError):
        repo.create_manual(
            conn,
            description="Compra de insumos",
            amount_cents=15000,
            date_ms=_now(),
            vendor_name="Bebidas XYZ LTDA",
            vendor_document="12.345.678/0001-90",
        )
    conn.close()


def test_gasto_para_cnpj_com_categoria_cria_fornecedor() -> None:
    conn = make_test_db()
    expense = repo.create_manual(
        conn,
        description="Compra de insumos",
        amount_cents=15000,
        date_ms=_now(),
        category_id="cat_insumos",
        vendor_name="Bebidas XYZ LTDA",
        vendor_document="12.345.678/0001-90",
    )
    assert expense["person_type"] == "pj"
    assert expense["category_id"] == "cat_insumos"
    assert expense["category_source"] == "manual"
    vendor = conn.execute(
        "SELECT * FROM expense_vendors WHERE id = ?", (expense["vendor_id"],)
    ).fetchone()
    assert vendor["document"] == "12345678000190"
    assert vendor["person_type"] == "pj"
    assert vendor["document_type"] == "CNPJ"
    conn.close()


def test_saida_para_pessoa_fisica_e_identificada() -> None:
    conn = make_test_db()
    expense = repo.create_manual(
        conn,
        description="Diária de ajudante",
        amount_cents=12000,
        date_ms=_now(),
        vendor_name="Joao da Silva",
        vendor_document="123.456.789-09",
    )
    assert expense["person_type"] == "pf"
    assert expense["category_id"] == "cat_pessoal"
    assert expense["category_source"] == "rule"
    assert format_document(expense["counterparty_document"]) == "123.456.789-09"
    conn.close()


def test_regra_automatica_na_criacao() -> None:
    conn = make_test_db()
    expense = repo.create_manual(
        conn,
        description="Cerveja Brahma 30x",
        amount_cents=8900,
        date_ms=_now(),
        vendor_name="Distribuidora ABC",
    )
    assert expense["category_id"] == "cat_bebidas"
    assert expense["category_source"] == "rule"
    conn.close()


def test_classificar_e_criar_regra() -> None:
    conn = make_test_db()
    expense = repo.create_manual(
        conn,
        description="Fornecedor de gelo",
        amount_cents=4500,
        date_ms=_now(),
        vendor_name="Joao da Silva",
        vendor_document="123.456.789-09",
    )
    updated = repo.classify(
        conn,
        expense["id"],
        category_id="cat_insumos",
        vendor_name="Gelo Puro LTDA",
        vendor_document="11.222.333/0001-44",
        create_rule=True,
    )
    assert updated["person_type"] == "pj"
    assert updated["category_id"] == "cat_insumos"
    assert updated["counterparty_document"] == "11222333000144"

    similar = repo.create_manual(
        conn,
        description="Fornecedor de gelo em cubos",
        amount_cents=5000,
        date_ms=_now(),
    )
    assert similar["category_id"] == "cat_insumos"
    assert similar["category_source"] == "rule"
    conn.close()


def _csv(rows: list[str]) -> str:
    header = (
        "SOURCE_ID;TRANSACTION_TYPE;TRANSACTION_AMOUNT;TRANSACTION_CURRENCY;"
        "TRANSACTION_DATE;DESCRIPTION;COUNTERPARTY_NAME;COUNTERPARTY_DOCUMENT;BANK"
    )
    return "\n".join([header, *rows])


def test_importar_extrato_do_mercado_pago() -> None:
    conn = make_test_db()
    stamp = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    content = _csv(
        [
            f"sale_1;PAYMENT;100,00;BRL;{stamp};Venda no balcão;;;",
            f"out_1;WITHDRAWAL;-50,00;BRL;{stamp};Saque para conta;;;",
            f"out_2;PIX_SENT;-120,00;BRL;{stamp};Cerveja Brahma;Distribuidora ABC LTDA;12.345.678/0001-90;Itau",
            f"out_3;PIX_SENT;-80,00;BRL;{stamp};Pagamento fornecedor;Fornecedor XYZ LTDA;98.765.432/0001-10;",
        ]
    )
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    result = csv_import.import_report(conn, encoded)
    assert result["created"] == 3
    assert result["skipped"] == 1

    data = repo.stats(conn, days=30)
    assert data["totals"]["count"] == 3
    assert data["totals"]["amount_cents"] == 25000
    assert data["totals"]["pj_cents"] == 20000
    assert data["totals"]["unknown_cents"] == 5000
    assert data["totals"]["uncategorized_pj"] == 1
    categories = {item["id"]: item for item in data["by_category"]}
    assert categories["cat_bebidas"]["amount_cents"] == 12000
    assert categories["none"]["amount_cents"] == 13000

    again = csv_import.import_report(conn, encoded)
    assert again["created"] == 0
    assert again["updated"] == 3
    assert repo.stats(conn, days=30)["totals"]["count"] == 3
    conn.close()


def test_importar_csv_com_virgula_e_valor_ingles() -> None:
    conn = make_test_db()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    content = "\n".join(
        [
            "SOURCE_ID,TRANSACTION_TYPE,TRANSACTION_AMOUNT,TRANSACTION_DATE,DESCRIPTION",
            f"o1,SEND,-12.34,{stamp},Pix enviado",
        ]
    )
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    result = csv_import.import_report(conn, encoded)
    assert result["created"] == 1
    expense = repo.stats(conn, days=30)["expenses"][0]
    assert expense["amount_cents"] == 1234
    conn.close()


def test_parse_helpers() -> None:
    assert csv_import.parse_amount("R$ 1.234,56") == 123456
    assert csv_import.parse_amount("1234.56") == 123456
    assert csv_import.parse_amount("(10,00)") == -1000
    assert csv_import.parse_amount("-50,00") == -5000
    assert csv_import.parse_date("2026-11-26") is not None
    assert csv_import.parse_date("26/11/2026 10:30:00") is not None
    assert infer_person_type("12.345.678/0001-90") == "pj"
    assert infer_person_type("123.456.789-09") == "pf"
    assert infer_person_type(None, "Mercado Central LTDA") == "pj"
    assert infer_person_type(None, "Maria Souza") == "unknown"


def test_filtros_do_painel() -> None:
    conn = make_test_db()
    repo.create_manual(
        conn,
        description="Cerveja",
        amount_cents=3000,
        date_ms=_now(),
        category_id="cat_bebidas",
    )
    repo.create_manual(
        conn,
        description="Pagamento avulso",
        amount_cents=2000,
        date_ms=_now() - timedelta(days=2).total_seconds() * 1000,
        vendor_name="Fornecedor XYZ LTDA",
        vendor_document="98.765.432/0001-10",
        category_id="cat_outros",
    )
    repo.create_manual(
        conn,
        description="Ajudante avulso",
        amount_cents=7000,
        date_ms=_now() - timedelta(days=3).total_seconds() * 1000,
        vendor_name="Maria Souza",
        vendor_document="123.456.789-09",
    )
    by_person = repo.stats(conn, days=30, person="pj")
    assert by_person["totals"]["count"] == 1
    assert by_person["totals"]["amount_cents"] == 2000

    uncategorized = repo.stats(conn, days=30, category="uncategorized")
    assert uncategorized["totals"]["count"] == 1
    assert uncategorized["totals"]["amount_cents"] == 7000

    by_query = repo.stats(conn, days=30, query="cerveja")
    assert by_query["totals"]["count"] == 1
    conn.close()
