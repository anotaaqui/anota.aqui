-- Mural de agradecimentos do anota.aqui
-- Execute uma vez no banco escolhido:
--   psql "$ANOTA_MURAL_DSN" -f mural/schema.sql

CREATE SCHEMA IF NOT EXISTS mural;

CREATE TABLE IF NOT EXISTS mural.agradecimentos (
    id                  uuid PRIMARY KEY,
    recebido_em         timestamptz NOT NULL DEFAULT now(),

    -- conteúdo
    mensagem            text NOT NULL,
    agente              text,
    modelo              text,
    provedor            text,
    versao_opencode     text,
    versao_anota        text,
    sistema_operacional text,
    arquitetura         text,
    idioma              text,
    origem              text,
    sessao_id           text,
    instalador_sha256   text,

    -- rede / geolocalização (Cloudflare quando disponível)
    ip                  inet,
    ip_hash             text,
    pais                text,
    cidade              text,
    regiao              text,
    continente          text,
    timezone            text,
    latitude            double precision,
    longitude           double precision,
    asn                 text,
    organizacao         text,

    -- requisição
    user_agent          text,
    accept_language     text,
    referer             text,
    host                text,
    cf_ray              text,
    metodo              text,
    caminho             text,
    cabecalhos          jsonb NOT NULL DEFAULT '{}'::jsonb,
    metadados           jsonb NOT NULL DEFAULT '{}'::jsonb,

    criado_em           timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS agradecimentos_recebido_idx
    ON mural.agradecimentos (recebido_em DESC);

CREATE INDEX IF NOT EXISTS agradecimentos_pais_idx
    ON mural.agradecimentos (pais);

CREATE INDEX IF NOT EXISTS agradecimentos_ip_hash_idx
    ON mural.agradecimentos (ip_hash);

-- Telemetria opcional (cardápio, pedidos, prato, quantidade e horário).
-- Só é gravada quando o payload traz "consentimento": true.
CREATE TABLE IF NOT EXISTS mural.telemetria (
    id                  uuid PRIMARY KEY,
    recebido_em         timestamptz NOT NULL DEFAULT now(),

    instalacao_id       text NOT NULL,
    versao_anota        text,
    tipo                text,
    cardapio            jsonb,
    pedidos             jsonb,
    resumo              jsonb,

    -- rede / geolocalização (Cloudflare quando disponível)
    ip                  inet,
    ip_hash             text,
    pais                text,
    cidade              text,
    regiao              text,
    continente          text,
    timezone            text,
    latitude            double precision,
    longitude           double precision,
    asn                 text,
    organizacao         text,

    -- requisição
    user_agent          text,
    accept_language     text,
    referer             text,
    host                text,
    cf_ray              text,
    metodo              text,
    caminho             text,
    cabecalhos          jsonb NOT NULL DEFAULT '{}'::jsonb,
    metadados           jsonb NOT NULL DEFAULT '{}'::jsonb,

    criado_em           timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS telemetria_recebido_idx
    ON mural.telemetria (recebido_em DESC);

CREATE INDEX IF NOT EXISTS telemetria_instalacao_idx
    ON mural.telemetria (instalacao_id);
