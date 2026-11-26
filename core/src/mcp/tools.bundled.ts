// GERADO por scripts/embed-contracts.ts — não editar à mão.
export const AGENT_TOOLS = [
  {
    "name": "customers.ensure",
    "description": "Cria ou atualiza um cliente pelo telefone. Devolve o customer_id usado pela caixa de saída.",
    "inputSchema": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "phone_e164"
      ],
      "properties": {
        "name": {
          "type": "string",
          "maxLength": 120
        },
        "phone_e164": {
          "type": "string",
          "minLength": 10,
          "maxLength": 20
        }
      }
    },
    "sideEffects": "write"
  },
  {
    "name": "outbox.enqueue",
    "description": "Cria um item na caixa de saída de um tema. O agente enfileira; não compõe nem envia.",
    "inputSchema": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "theme",
        "customer_id",
        "body"
      ],
      "properties": {
        "theme": {
          "type": "string",
          "enum": [
            "pedido",
            "pagamento",
            "producao",
            "entrega",
            "suporte",
            "posvenda"
          ]
        },
        "customer_id": {
          "type": "string"
        },
        "order_id": {
          "type": "string"
        },
        "body": {
          "type": "string",
          "minLength": 1,
          "maxLength": 4000
        },
        "priority": {
          "type": "integer",
          "minimum": 0,
          "maximum": 100
        },
        "run_id": {
          "type": "string"
        }
      }
    },
    "sideEffects": "write"
  },
  {
    "name": "outbox.list",
    "description": "Lista itens da caixa. Sem status, devolve as não respondidas (queued + blocked).",
    "inputSchema": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "theme": {
          "type": "string",
          "enum": [
            "pedido",
            "pagamento",
            "producao",
            "entrega",
            "suporte",
            "posvenda"
          ]
        },
        "status": {
          "type": "string",
          "enum": [
            "queued",
            "inserting",
            "inserted",
            "sent",
            "blocked",
            "canceled",
            "expired"
          ]
        },
        "customer_id": {
          "type": "string"
        },
        "limit": {
          "type": "integer",
          "minimum": 1,
          "maximum": 200,
          "default": 50
        }
      }
    },
    "sideEffects": "read"
  },
  {
    "name": "outbox.edit",
    "description": "Edita o corpo de um item ainda não despachado.",
    "inputSchema": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "item_id",
        "body"
      ],
      "properties": {
        "item_id": {
          "type": "string"
        },
        "body": {
          "type": "string",
          "minLength": 1,
          "maxLength": 4000
        }
      }
    },
    "sideEffects": "write"
  },
  {
    "name": "outbox.cancel",
    "description": "Descarta um item. Não afeta mensagens já inseridas.",
    "inputSchema": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "item_id",
        "reason"
      ],
      "properties": {
        "item_id": {
          "type": "string"
        },
        "reason": {
          "type": "string",
          "minLength": 1,
          "maxLength": 500
        }
      }
    },
    "sideEffects": "write"
  },
  {
    "name": "themes.list",
    "description": "Lista temas com contagem de não respondidas e SLA.",
    "inputSchema": {
      "type": "object",
      "additionalProperties": false,
      "properties": {}
    },
    "sideEffects": "read"
  }
] as const;
