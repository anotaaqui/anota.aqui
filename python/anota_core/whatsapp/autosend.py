"""Tecla de envio usada exclusivamente pela resposta automática.

O preenchimento manual continua sem envio. Esta ação só é chamada pelo
auto_reply quando a opção está ligada e confirmada pelo usuário.
"""

from __future__ import annotations

from typing import Callable

ENTER_ACTIONS = [
    {
        "type": "key",
        "id": "keyboard",
        "actions": [
            {"type": "keyDown", "value": "\ue007"},
            {"type": "keyUp", "value": "\ue007"},
        ],
    }
]


def press_enter(perform: Callable[[list[dict]], None]) -> None:
    perform(ENTER_ACTIONS)
