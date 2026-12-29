"""Consultas ao Supabase; o RLS do banco controla o acesso aos dados."""

from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.services.auth import obter_cliente
from src.ui.formatos import primeiro_dia_mes, proximo_mes


def _sb():
    return obter_cliente()


def carregar_contexto() -> dict | None:
    """Carrega o membro autenticado e os membros da família."""
    usuario_id = st.session_state.get("usuario_id")

    resposta = (
        _sb()
        .table("membros_familia")
        .select("id, familia_id, nome, papel")
        .eq("user_id", usuario_id)
        .eq("ativo", True)
        .limit(1)
        .execute()
    )

    if not resposta.data:
        return None

    usuario = resposta.data[0]

    resposta_membros = (
        _sb()
        .table("membros_familia")
        .select("id, nome")
        .eq("familia_id", usuario["familia_id"])
        .eq("ativo", True)
        .execute()
    )

    return {
        "eu": usuario,
        "familia_id": usuario["familia_id"],
        "membros": resposta_membros.data,
    }


def listar_categorias(tipo: str | None = None) -> list[dict]:
    consulta = (
        _sb()
        .table("categorias")
        .select("id, nome, tipo")
        .eq("ativa", True)
        .order("nome")
    )

    if tipo:
        consulta = consulta.eq("tipo", tipo)

    return consulta.execute().data


def inserir_lancamento(dados: dict) -> None:
    _sb().table("lancamentos").insert(dados).execute()


def excluir_lancamento(lancamento_id: str) -> None:
    _sb().table("lancamentos").delete().eq("id", lancamento_id).execute()


def listar_lancamentos(mes: date) -> pd.DataFrame:
    inicio = primeiro_dia_mes(mes)
    fim = proximo_mes(mes)

    resposta = (
        _sb()
        .table("lancamentos")
        .select(
            "id, tipo, descricao, valor, data_lancamento, categoria_id, "
            "forma_pagamento, pago_por, registrado_por, observacoes, "
            "categorias(nome)"
        )
        .gte("data_lancamento", inicio.isoformat())
        .lt("data_lancamento", fim.isoformat())
        .order("data_lancamento", desc=True)
        .execute()
    )

    linhas = []
    for registro in resposta.data:
        categoria = registro.pop("categorias", None) or {}
        registro["categoria"] = categoria.get("nome", "-")
        registro["valor"] = Decimal(str(registro["valor"]))
        linhas.append(registro)

    colunas = [
        "id", "tipo", "descricao", "valor", "data_lancamento",
        "categoria_id", "forma_pagamento", "pago_por", "registrado_por",
        "observacoes", "categoria",
    ]

    return pd.DataFrame(linhas, columns=colunas)


def listar_orcamento(mes: date) -> dict[str, Decimal]:
    resposta = (
        _sb()
        .table("orcamentos")
        .select("categoria_id, valor_planejado")
        .eq("mes", primeiro_dia_mes(mes).isoformat())
        .execute()
    )

    return {
        registro["categoria_id"]: Decimal(str(registro["valor_planejado"]))
        for registro in resposta.data
    }


def salvar_orcamento(
    familia_id: str,
    categoria_id: str,
    mes: date,
    valor: Decimal,
) -> None:
    _sb().table("orcamentos").upsert(
        {
            "familia_id": familia_id,
            "categoria_id": categoria_id,
            "mes": primeiro_dia_mes(mes).isoformat(),
            "valor_planejado": str(valor),
        },
        on_conflict="familia_id,categoria_id,mes",
    ).execute()

def atualizar_lancamento(lancamento_id, campos: dict) -> None:
    """Atualiza um lançamento existente da família."""
    from src.services import auth

    (
        auth.obter_cliente()
        .table("lancamentos")
        .update(campos)
        .eq("id", str(lancamento_id))
        .execute()
    )

def ids_externos_existentes(familia_id, ids: list[str]) -> set[str]:
    """Retorna quais identificadores já foram importados."""
    existentes = set()
    for inicio in range(0, len(ids), 100):
        lote = ids[inicio:inicio + 100]
        resposta = (
            obter_cliente()
            .table("lancamentos")
            .select("id_externo")
            .eq("familia_id", str(familia_id))
            .in_("id_externo", lote)
            .execute()
        )
        existentes.update(item["id_externo"] for item in resposta.data)
    return existentes


def inserir_lancamentos_em_lote(registros: list[dict]) -> None:
    for inicio in range(0, len(registros), 100):
        (
            obter_cliente()
            .table("lancamentos")
            .insert(registros[inicio:inicio + 100])
            .execute()
        )

# Investimentos: cada atualização de saldo é uma nova linha de histórico.
def listar_investimentos(familia_id: str) -> list[dict]:
    resposta = (
        _sb()
        .table("investimentos")
        .select(
            "id, familia_id, titular_id, nome, identificacao, tipo, "
            "instituicao, data_inicio, ativo, criado_em"
        )
        .eq("familia_id", str(familia_id))
        .order("data_inicio", desc=True)
        .execute()
    )
    return resposta.data or []


def inserir_investimento(registro: dict) -> None:
    _sb().table("investimentos").insert(registro).execute()


def listar_saldos_investimentos(investimento_ids: list[str]) -> list[dict]:
    if not investimento_ids:
        return []
    resposta = (
        _sb()
        .table("investimentos_saldos")
        .select(
            "id, investimento_id, data_saldo, saldo, observacoes, registrado_em"
        )
        .in_("investimento_id", [str(item) for item in investimento_ids])
        .order("data_saldo", desc=True)
        .order("registrado_em", desc=True)
        .execute()
    )
    return resposta.data or []


def inserir_saldo_investimento(registro: dict) -> None:
    # Append-only: nunca atualiza nem apaga registros do histórico.
    _sb().table("investimentos_saldos").insert(registro).execute()
