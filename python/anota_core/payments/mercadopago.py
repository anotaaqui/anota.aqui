"""Cliente do Mercado Pago (Pix), com transporte injetável para testes."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

DEFAULT_BASE_URL = "https://api.mercadopago.com"

Transport = Callable[[str, str, bytes | None, dict[str, str]], tuple[int, dict[str, Any]]]


class MercadoPagoError(RuntimeError):
    def __init__(self, status: int, message: str, code: str | None = None) -> None:
        super().__init__(f"mercadopago {status}: {message}")
        self.status = status
        self.code = code


@dataclass(frozen=True, slots=True)
class ChargeResult:
    provider_payment_id: str
    status: str
    amount_cents: int
    copy_paste: str | None
    qr_image: str | None
    expires_at_ms: int | None
    fee_cents: int | None
    net_cents: int | None


def map_status(value: str | None) -> str:
    if value in ("approved",):
        return "approved"
    if value in ("rejected",):
        return "rejected"
    if value in ("cancelled", "canceled"):
        return "canceled"
    if value in ("refunded", "charged_back"):
        return "refunded"
    if value in ("expired",):
        return "expired"
    return "pending"


def _epoch_ms(value: str | None) -> int | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return int(parsed.timestamp() * 1000)


def _urllib_transport(method: str, url: str, body: bytes | None, headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = response.read().decode("utf-8")
            return response.status, json.loads(payload) if payload else {}
    except urllib.error.HTTPError as error:
        payload = error.read().decode("utf-8")
        try:
            data = json.loads(payload) if payload else {}
        except json.JSONDecodeError:
            data = {"message": payload}
        return error.code, data


class MercadoPagoClient:
    def __init__(
        self,
        access_token: str,
        *,
        base_url: str | None = None,
        transport: Transport | None = None,
    ) -> None:
        if not access_token:
            raise MercadoPagoError(401, "access token ausente")
        self.access_token = access_token
        self.base_url = (base_url or os.environ.get("ANOTA_MP_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.transport = transport or _urllib_transport

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        status, data = self.transport(method, f"{self.base_url}{path}", payload, headers)
        if status >= 400:
            message = str(data.get("message") or data.get("error") or "erro")
            code = data.get("error")
            raise MercadoPagoError(status, message, code)
        return data

    def me(self) -> dict[str, Any]:
        return self._request("GET", "/users/me")

    def create_pix(
        self,
        *,
        amount_cents: int,
        description: str,
        external_reference: str,
        idempotency_key: str,
        payer_email: str | None = None,
        expires_in_minutes: int = 30,
    ) -> ChargeResult:
        body = {
            "transaction_amount": round(amount_cents / 100, 2),
            "description": description,
            "payment_method_id": "pix",
            "external_reference": external_reference,
            "payer": {"email": payer_email or f"pedido-{external_reference}@anota.local"},
        }
        if expires_in_minutes > 0:
            tz = timezone(timedelta(hours=-3))
            expires = datetime.now(tz) + timedelta(minutes=expires_in_minutes)
            body["date_of_expiration"] = expires.isoformat(timespec="seconds")
        data = self._request(
            "POST",
            "/v1/payments",
            body,
            {"X-Idempotency-Key": idempotency_key},
        )
        return self._to_charge(data)

    def get_payment(self, provider_payment_id: str) -> ChargeResult:
        data = self._request("GET", f"/v1/payments/{provider_payment_id}")
        return self._to_charge(data)

    def search_by_reference(self, external_reference: str) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            f"/v1/payments/search?external_reference={urllib.parse.quote(external_reference)}",
        )
        return list(data.get("results") or [])

    @staticmethod
    def _to_charge(data: dict[str, Any]) -> ChargeResult:
        transaction = (data.get("point_of_interaction") or {}).get("transaction_data") or {}
        qr_image = transaction.get("qr_code_base64")
        fee = data.get("fee_details") or []
        fee_cents = int(round(float(fee[0].get("amount", 0)) * 100)) if fee else None
        net = data.get("transaction_details", {}).get("net_received_amount")
        net_cents = int(round(float(net) * 100)) if net is not None else None
        amount = data.get("transaction_amount")
        return ChargeResult(
            provider_payment_id=str(data.get("id")),
            status=map_status(data.get("status")),
            amount_cents=int(round(float(amount) * 100)) if amount is not None else 0,
            copy_paste=transaction.get("qr_code"),
            qr_image=f"data:image/png;base64,{qr_image}" if qr_image else None,
            expires_at_ms=_epoch_ms(data.get("date_of_expiration")),
            fee_cents=fee_cents,
            net_cents=net_cents,
        )
