"""Orçamento Familiar — MVP."""

from datetime import date
from decimal import Decimal

import plotly.express as px
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.config import CORES, FORMAS_PAGAMENTO, LIMITE_ALERTA, NOME_APP
from src.services import auth, dados, investimentos as regras_investimentos
from src.ui.formatos import (
    data_br,
    mes_anterior,
    moeda,
    nome_mes,
    primeiro_dia_mes,
    proximo_mes,
)
from src.ui.tema import aplicar_tema


st.set_page_config(page_title=NOME_APP, layout="centered")
aplicar_tema()


def tela_login() -> None:
    st.title(NOME_APP)
    st.caption("Acesso restrito à família.")

    with st.form("login"):
        email = st.text_input("E-mail")
        senha = st.text_input("Senha", type="password")
        enviar = st.form_submit_button(
            "Entrar",
            type="primary",
            width="stretch",
        )

    if enviar:
        sucesso, mensagem = auth.entrar(email, senha)
        if sucesso:
            st.rerun()
        else:
            st.error(mensagem)


def seletor_mes() -> date:
    if "mes" not in st.session_state:
        st.session_state["mes"] = primeiro_dia_mes(date.today())

    coluna_esquerda, coluna_centro, coluna_direita = st.columns([1, 3, 1])

    if coluna_esquerda.button("◀", width="stretch"):
        st.session_state["mes"] = mes_anterior(st.session_state["mes"])
        st.rerun()

    coluna_centro.markdown(
        f"<h3 style='text-align:center;margin:0'>"
        f"{nome_mes(st.session_state['mes'])}</h3>",
        unsafe_allow_html=True,
    )

    if coluna_direita.button("▶", width="stretch"):
        st.session_state["mes"] = proximo_mes(st.session_state["mes"])
        st.rerun()

    return st.session_state["mes"]


def nome_membro(contexto: dict, membro_id) -> str:
    for membro in contexto["membros"]:
        if membro["id"] == membro_id:
            return membro["nome"]
    return "-"


def barra_categoria(nome: str, gasto: Decimal, planejado: Decimal) -> None:
    if planejado > 0:
        percentual = float(gasto / planejado)
    else:
        percentual = 1.0 if gasto > 0 else 0.0

    if percentual > 1:
        cor, status = "#B00020", "Acima do limite"
    elif percentual >= LIMITE_ALERTA:
        cor, status = "#E0A100", "Próximo do limite"
    else:
        cor, status = "#2E7D32", "Dentro do limite"

    largura = min(percentual, 1.0) * 100
    saldo = planejado - gasto

    st.markdown(
        f"""
        <div class="cat-linha">
          <div class="cat-topo">
            <b>{nome}</b>
            <span>{moeda(gasto)} de {moeda(planejado)}</span>
          </div>
          <div class="barra-fundo">
            <div class="barra"
                 style="width:{largura}%;background:{cor}"></div>
          </div>
          <small>{status} · Saldo: {moeda(saldo)}</small>
        </div>
        """,
        unsafe_allow_html=True,
    )


# Ajuste aqui a chave da forma de pagamento "cartão de crédito",
# conforme o dicionário FORMAS_PAGAMENTO em src/config.py
CHAVE_CARTAO = "credito"


def carregar_historico(mes: date, quantidade: int = 6) -> pd.DataFrame:
    """Junta os lançamentos dos últimos meses em uma só tabela."""
    partes = []
    referencia = mes
    for _ in range(quantidade):
        df_mes = dados.listar_lancamentos(referencia)
        if not df_mes.empty:
            df_mes = df_mes.copy()
            df_mes["mes_ref"] = referencia.strftime("%Y-%m")
            partes.append(df_mes)
        referencia = mes_anterior(referencia)

    if not partes:
        return pd.DataFrame()

    historico = pd.concat(partes, ignore_index=True)
    historico["valor"] = historico["valor"].astype(float)
    return historico


def grafico_evolucao_mensal(historico: pd.DataFrame) -> None:
    if historico.empty:
        st.info("Ainda não há dados para o gráfico de evolução.")
        return

    base = historico.copy()
    base["valor"] = pd.to_numeric(base["valor"], errors="coerce").fillna(0)

    meses = sorted(base["mes_ref"].dropna().unique())

    resumo = (
        base[base["tipo"].isin(["receita", "despesa"])]
        .pivot_table(
            index="mes_ref",
            columns="tipo",
            values="valor",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(meses, fill_value=0)
    )

    for coluna in ("receita", "despesa"):
        if coluna not in resumo.columns:
            resumo[coluna] = 0.0

    # A chave "credito" vem de FORMAS_PAGAMENTO em src/config.py.
    cartao = (
        base[
            (base["tipo"] == "despesa")
            & (base["forma_pagamento"] == "credito")
        ]
        .groupby("mes_ref")["valor"]
        .sum()
        .reindex(meses, fill_value=0)
    )

    figura = make_subplots(specs=[[{"secondary_y": True}]])

    figura.add_trace(
        go.Bar(
            x=meses,
            y=resumo["receita"],
            name="Receitas",
            marker_color=CORES["bordo"],
            hovertemplate="%{x}<br>Receitas: R$ %{y:,.2f}<extra></extra>",
        ),
        secondary_y=False,
    )

    figura.add_trace(
        go.Bar(
            x=meses,
            y=resumo["despesa"],
            name="Despesas",
            marker_color=CORES["rosa_claro"],
            hovertemplate="%{x}<br>Despesas: R$ %{y:,.2f}<extra></extra>",
        ),
        secondary_y=False,
    )

    figura.add_trace(
        go.Scatter(
            x=meses,
            y=cartao,
            name="Cartão de crédito",
            mode="lines+markers",
            line=dict(color=CORES["marrom_rosado"], width=3),
            marker=dict(size=8),
            hovertemplate="%{x}<br>Cartão de crédito: R$ %{y:,.2f}<extra></extra>",
        ),
        secondary_y=True,
    )

    figura.update_layout(
        barmode="group",
        margin=dict(t=10, b=10, l=10, r=10),
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=-0.2),
        hovermode="x unified",
    )

    figura.update_yaxes(
        title_text="Receitas e despesas (R$)",
        secondary_y=False,
        rangemode="tozero",
        tickformat=",.2f",
    )
    figura.update_yaxes(
        title_text="Gastos no cartão (R$)",
        secondary_y=True,
        rangemode="tozero",
        tickformat=",.2f",
    )

    st.subheader("Evolução mensal: receitas x despesas")
    st.plotly_chart(figura, width="stretch")


def graficos_por_categoria(df: pd.DataFrame) -> None:
    if df.empty:
        st.info("Sem lançamentos para os gráficos por categoria.")
        return

    base = df[df["tipo"].isin(["receita", "despesa"])].copy()

    if base.empty:
        st.info("Sem receitas ou despesas para os gráficos por categoria.")
        return

    base["valor"] = pd.to_numeric(base["valor"], errors="coerce").fillna(0)
    base["categoria"] = base["categoria"].fillna("Sem categoria")
    base["tipo"] = base["tipo"].map(
        {"receita": "Receitas", "despesa": "Despesas"}
    )

    resumo = (
        base.groupby(["categoria", "tipo"], as_index=False)["valor"]
        .sum()
    )

    cores_tipo = {
        "Receitas": CORES["bordo"],
        "Despesas": CORES["rosa_claro"],
    }

    # Gráfico de valores: empilha receitas e despesas por categoria.
    empilhado = go.Figure()

    for tipo in ("Receitas", "Despesas"):
        dados_tipo = resumo[resumo["tipo"] == tipo]

        empilhado.add_trace(
            go.Bar(
                x=dados_tipo["categoria"],
                y=dados_tipo["valor"],
                name=tipo,
                marker_color=cores_tipo[tipo],
            )
        )

    empilhado.update_layout(
        barmode="stack",
        xaxis_title="Categoria",
        yaxis_title="Valor (R$)",
        margin=dict(t=10, b=10, l=10, r=10),
        paper_bgcolor="rgba(0,0,0,0)",
    )

    st.subheader("Receitas e despesas por categoria (empilhado)")
    st.plotly_chart(empilhado, width="stretch")

    # Converte cada valor em percentual do total daquela categoria.
    totais_categoria = resumo.groupby("categoria")["valor"].transform("sum")
    resumo["percentual"] = (
        resumo["valor"] / totais_categoria.where(totais_categoria != 0, 1) * 100
    )

    percentual = go.Figure()

    for tipo in ("Receitas", "Despesas"):
        dados_tipo = resumo[resumo["tipo"] == tipo]

        percentual.add_trace(
            go.Bar(
                x=dados_tipo["categoria"],
                y=dados_tipo["percentual"],
                name=tipo,
                marker_color=cores_tipo[tipo],
                customdata=dados_tipo["valor"],
                hovertemplate=(
                    "%{x}<br>"
                    + tipo
                    + ": %{y:.1f}%"
                    + "<br>Valor: R$ %{customdata:,.2f}"
                    + "<extra></extra>"
                ),
            )
        )

    percentual.update_layout(
        barmode="stack",
        xaxis_title="Categoria",
        yaxis_title="Percentual do total da categoria",
        margin=dict(t=10, b=10, l=10, r=10),
        paper_bgcolor="rgba(0,0,0,0)",
    )
    percentual.update_yaxes(range=[0, 100], ticksuffix="%")

    st.subheader("Receitas e despesas por categoria (100% empilhado)")
    st.plotly_chart(percentual, width="stretch")

def pagina_resumo(mes: date) -> None:
    df = dados.listar_lancamentos(mes)

    if df.empty:
        receitas = Decimal("0")
        despesas = Decimal("0")
        investido = Decimal("0")
    else:
        investido = sum(
            df.loc[df["tipo"] == "investimento", "valor"],
            Decimal("0"),
        )
        receitas = sum(
            df.loc[df["tipo"] == "receita", "valor"],
            Decimal("0"),
        )
        despesas = sum(
            df.loc[df["tipo"] == "despesa", "valor"],
            Decimal("0"),
        )

    col_receitas, col_despesas, col_investido = st.columns(3)
    col_receitas.metric("Receitas", moeda(receitas))
    col_despesas.metric("Despesas", moeda(despesas))
    col_investido.metric("Investido no mês", moeda(investido))
    st.metric("Saldo do mês", moeda(receitas - despesas))
    st.metric(
        "Sobra após investimentos",
        moeda(receitas - despesas - investido),
    )

    st.caption(
        "Registre as receitas pelo valor líquido efetivamente disponível."
    )

    if not df.empty and (df["tipo"] == "despesa").any():
        despesas_categoria = df[df["tipo"] == "despesa"].copy()
        despesas_categoria["valor"] = despesas_categoria["valor"].astype(float)

        resumo = (
            despesas_categoria
            .groupby("categoria", as_index=False)["valor"]
            .sum()
        )

        figura = px.pie(
            resumo,
            names="categoria",
            values="valor",
            hole=0.5,
            color_discrete_sequence=[
                CORES["bordo"],
                CORES["marrom_rosado"],
                CORES["rosa_claro"],
                "#A64B5F",
                "#C98E8E",
            ],
        )
        figura.update_layout(
            margin=dict(t=10, b=10, l=10, r=10),
            paper_bgcolor="rgba(0,0,0,0)",
        )

        st.subheader("Despesas por categoria")
        st.plotly_chart(figura, width="stretch")
    else:
        st.info("Ainda não há despesas neste mês.")

        st.divider()

    historico = carregar_historico(mes, quantidade=6)
    if historico.empty:
        st.info("Ainda não há dados para os gráficos de evolução.")
    else:
        grafico_evolucao_mensal(historico)
        graficos_por_categoria(df)    


def pagina_lancamentos(contexto: dict, mes: date) -> None:
    st.subheader("Novo lançamento")

    tipo = st.radio(
        "Tipo",
        ["despesa", "receita", "investimento"],
        horizontal=True,
        format_func=str.capitalize,
    )

    categorias = dados.listar_categorias(tipo)
    mapa_categorias = {item["nome"]: item["id"] for item in categorias}
    mapa_membros = {
        membro["nome"]: membro["id"]
        for membro in contexto["membros"]
    }

    if not mapa_categorias:
        st.warning("Não há categorias disponíveis para este tipo.")
        return

    if not mapa_membros:
        st.error("Não foram encontrados membros ativos na família.")
        return

    with st.form("novo_lancamento", clear_on_submit=True):
        descricao = st.text_input("Descrição", max_chars=200)
        valor = st.number_input(
            "Valor (R$)",
            min_value=0.0,
            step=0.01,
            format="%.2f",
        )
        data_lancamento = st.date_input(
            "Data",
            value=date.today(),
            format="DD/MM/YYYY",
        )
        categoria = st.selectbox(
            "Categoria",
            list(mapa_categorias.keys()),
        )
        forma = st.selectbox(
            "Forma de pagamento",
            list(FORMAS_PAGAMENTO.keys()),
            format_func=lambda chave: FORMAS_PAGAMENTO[chave],
        )

        rotulos = {
            "despesa": "Quem pagou",
            "receita": "Quem recebeu",
            "investimento": "Quem investiu",
        }
        rotulo = rotulos[tipo]
        pessoa = st.selectbox(rotulo, list(mapa_membros.keys()))
        observacoes = st.text_area("Observações", max_chars=500)

        salvar = st.form_submit_button(
            "Salvar lançamento",
            type="primary",
            width="stretch",
        )

    if salvar:
        if not descricao.strip():
            st.error("Informe a descrição.")
        elif valor <= 0:
            st.error("O valor deve ser maior que zero.")
        else:
            try:
                dados.inserir_lancamento(
                    {
                        "familia_id": contexto["familia_id"],
                        "tipo": tipo,
                        "descricao": descricao.strip(),
                        "valor": round(valor, 2),
                        "data_lancamento": data_lancamento.isoformat(),
                        "categoria_id": mapa_categorias[categoria],
                        "forma_pagamento": forma,
                        "pago_por": mapa_membros[pessoa],
                        "registrado_por": contexto["eu"]["id"],
                        "observacoes": observacoes.strip() or None,
                    }
                )
                st.success("Lançamento salvo.")
                st.rerun()
            except Exception:
                st.error(
                    "Não foi possível salvar o lançamento. "
                    "Confira as configurações e permissões do banco."
                )

    st.divider()
    st.subheader(f"Lançamentos de {nome_mes(mes)}")

    df = dados.listar_lancamentos(mes)

    if df.empty:
        st.info("Nenhum lançamento neste mês.")
        return

    st.markdown("**Filtros**")
    col_f1, col_f2 = st.columns(2)
    filtro_tipo = col_f1.multiselect(
        "Tipo",
        ["despesa", "receita", "investimento"],
        format_func=str.capitalize,
        key="filtro_tipo",
    )
    filtro_categoria = col_f2.multiselect(
        "Categoria",
        sorted(df["categoria"].dropna().unique().tolist()),
        key="filtro_categoria",
    )

    col_f3, col_f4 = st.columns(2)
    nomes_pessoas = list(mapa_membros.keys())
    filtro_pessoa = col_f3.multiselect(
        "Pessoa (pagou/recebeu/investiu)",
        nomes_pessoas,
        key="filtro_pessoa",
    )
    filtro_texto = col_f4.text_input(
        "Buscar na descrição",
        key="filtro_texto",
    )

    if filtro_tipo:
        df = df[df["tipo"].isin(filtro_tipo)]
    if filtro_categoria:
        df = df[df["categoria"].isin(filtro_categoria)]
    if filtro_pessoa:
        ids_pessoas = [mapa_membros[n] for n in filtro_pessoa]
        df = df[df["pago_por"].isin(ids_pessoas)]
    if filtro_texto.strip():
        df = df[
            df["descricao"]
            .astype(str)
            .str.contains(filtro_texto.strip(), case=False, na=False)
        ]

    st.caption(f"{len(df)} lançamento(s) exibido(s).")

    if df.empty:
        st.info("Nenhum lançamento corresponde aos filtros.")
        return

    for _, registro in df.iterrows():
        marcadores = {"despesa": "🔴", "receita": "🟢", "investimento": "🔵"}
        sinais = {"despesa": "−", "receita": "+", "investimento": "→"}
        marcador = marcadores.get(registro["tipo"], "⚪")
        sinal = sinais.get(registro["tipo"], "")
        responsavel = nome_membro(contexto, registro["pago_por"])
        titulo = (
            f"{marcador} {data_br(registro['data_lancamento'])} · "
            f"{responsavel} · "
            f"{registro['descricao']} · "
            f"{sinal}{moeda(registro['valor'])}"
        )

        with st.expander(titulo):
            st.write(f"**Categoria:** {registro['categoria']}")
            st.write(
                "**Forma de pagamento:** "
                f"{FORMAS_PAGAMENTO.get(registro['forma_pagamento'], '-')}"
            )
            st.write(
                "**Pago/recebido por:** "
                f"{nome_membro(contexto, registro['pago_por'])}"
            )
            st.write(
                "**Registrado por:** "
                f"{nome_membro(contexto, registro['registrado_por'])}"
            )

            if registro["observacoes"]:
                st.write(f"**Observações:** {registro['observacoes']}")

            st.markdown("**Editar lançamento**")

            tipos_possiveis = ["despesa", "receita", "investimento"]
            tipo_edicao = st.selectbox(
                "Tipo do lançamento",
                tipos_possiveis,
                index=tipos_possiveis.index(registro["tipo"]),
                format_func=str.capitalize,
                key=f"ed_tipo_{registro['id']}",
            )

            with st.form(f"form_editar_{registro['id']}"):

                nova_descricao = st.text_input(
                    "Descrição",
                    value=registro["descricao"],
                    max_chars=200,
                    key=f"ed_desc_{registro['id']}",
                )
                novo_valor = st.number_input(
                    "Valor (R$)",
                    min_value=0.0,
                    step=0.01,
                    format="%.2f",
                    value=float(registro["valor"]),
                    key=f"ed_valor_{registro['id']}",
                )
                nova_data = st.date_input(
                    "Data",
                    value=date.fromisoformat(
                        str(registro["data_lancamento"])[:10]
                    ),
                    format="DD/MM/YYYY",
                    key=f"ed_data_{registro['id']}",
                )

                categorias_do_tipo = dados.listar_categorias(tipo_edicao)
                mapa_categorias_edicao = {
                    c["nome"]: c["id"] for c in categorias_do_tipo
                }
                nomes_categorias = list(mapa_categorias_edicao.keys())
                try:
                    indice_cat = nomes_categorias.index(
                        registro["categoria"]
                    )
                except ValueError:
                    indice_cat = 0
                nova_categoria = st.selectbox(
                    "Categoria",
                    nomes_categorias,
                    index=indice_cat,
                    key=f"ed_cat_{registro['id']}",
                )

                chaves_forma = list(FORMAS_PAGAMENTO.keys())
                try:
                    indice_forma = chaves_forma.index(
                        registro["forma_pagamento"]
                    )
                except ValueError:
                    indice_forma = 0
                nova_forma = st.selectbox(
                    "Forma de pagamento",
                    chaves_forma,
                    index=indice_forma,
                    format_func=lambda chave: FORMAS_PAGAMENTO[chave],
                    key=f"ed_forma_{registro['id']}",
                )

                novas_obs = st.text_area(
                    "Observações",
                    value=registro["observacoes"] or "",
                    max_chars=500,
                    key=f"ed_obs_{registro['id']}",
                )

                salvar_edicao = st.form_submit_button(
                    "Salvar alterações",
                    width="stretch",
                )

            if salvar_edicao:
                if not nova_descricao.strip():
                    st.error("Informe a descrição.")
                elif novo_valor <= 0:
                    st.error("O valor deve ser maior que zero.")
                else:
                    try:
                        dados.atualizar_lancamento(
                            registro["id"],
                            {
                                "tipo": tipo_edicao,
                                "descricao": nova_descricao.strip(),
                                "valor": round(novo_valor, 2),
                                "data_lancamento": nova_data.isoformat(),
                                "categoria_id": mapa_categorias_edicao[
                                    nova_categoria
                                ],
                                "forma_pagamento": nova_forma,
                                "observacoes": novas_obs.strip() or None,
                            },
                        )
                        st.success("Lançamento atualizado.")
                        st.rerun()
                    except Exception:
                        st.error("Não foi possível atualizar o lançamento.")

            st.divider()

            confirmar = st.checkbox(
                "Confirmo que quero excluir este lançamento",
                key=f"confirmar_{registro['id']}",
            )

            if st.button(
                "Excluir lançamento",
                key=f"excluir_{registro['id']}",
                disabled=not confirmar,
            ):
                try:
                    dados.excluir_lancamento(registro["id"])
                    st.rerun()
                except Exception:
                    st.error("Não foi possível excluir o lançamento.")

def pagina_orcamento(contexto: dict, mes: date) -> None:
    categorias = dados.listar_categorias("despesa")
    planejado = dados.listar_orcamento(mes)
    df = dados.listar_lancamentos(mes)

    gastos = {}
    if not df.empty:
        despesas = df[df["tipo"] == "despesa"]
        gastos = {
            categoria_id: Decimal(str(total))
            for categoria_id, total in
            despesas.groupby("categoria_id")["valor"].sum().items()
        }

    st.subheader("Acompanhamento por categoria")

    for categoria in categorias:
        barra_categoria(
            categoria["nome"],
            gastos.get(categoria["id"], Decimal("0")),
            planejado.get(categoria["id"], Decimal("0")),
        )

    st.divider()
    st.subheader("Definir valores planejados")

    with st.form("form_orcamento"):
        novos_valores = {}

        for categoria in categorias:
            atual = float(
                planejado.get(categoria["id"], Decimal("0"))
            )
            novos_valores[categoria["id"]] = st.number_input(
                categoria["nome"],
                min_value=0.0,
                step=10.0,
                value=atual,
                format="%.2f",
                key=f"orcamento_{categoria['id']}",
            )

        salvar = st.form_submit_button(
            "Salvar orçamento",
            type="primary",
            width="stretch",
        )

    if salvar:
        try:
            for categoria_id, valor in novos_valores.items():
                dados.salvar_orcamento(
                    contexto["familia_id"],
                    categoria_id,
                    mes,
                    Decimal(str(valor)),
                )

            st.success("Orçamento salvo.")
            st.rerun()
        except Exception:
            st.error("Não foi possível salvar o orçamento.")

def pagina_importar(contexto: dict) -> None:
    import pandas as pd

    from src.services import importacao

    st.subheader("Importar extrato")
    st.caption("Aceita arquivos OFX (recomendado) e CSV do seu banco.")

    arquivo = st.file_uploader("Arquivo do extrato", type=["ofx", "csv"])
    if arquivo is None:
        return

    conteudo = arquivo.getvalue()

    try:
        if arquivo.name.lower().endswith(".ofx"):
            extrato = importacao.ler_ofx(conteudo)
        else:
            colunas = importacao.colunas_csv(conteudo)
            c1, c2, c3 = st.columns(3)
            c1, c2, c3 = st.columns(3)
            col_data = c1.selectbox("Coluna da data", colunas, index=0)
            col_desc = c2.selectbox(
                "Coluna da descrição", colunas,
                index=min(1, len(colunas) - 1),
            )
            col_valor = c3.selectbox(
                "Coluna do valor", colunas,
                index=min(2, len(colunas) - 1),
            )
            extrato = importacao.ler_csv(
                conteudo, col_data, col_desc, col_valor
            )
    except Exception as erro:
        st.error("Não foi possível ler o arquivo. Confira o formato.")
        st.exception(erro)
        return

    if extrato.empty:
        st.warning("Nenhuma transação encontrada no arquivo.")
        return

    existentes = dados.ids_externos_existentes(
        contexto["familia_id"], extrato["id_externo"].tolist()
    )
    extrato["duplicado"] = extrato["id_externo"].isin(existentes)
    extrato["importar"] = ~extrato["duplicado"]

    cat_despesa = [c["nome"] for c in dados.listar_categorias("despesa")]
    cat_receita = [c["nome"] for c in dados.listar_categorias("receita")]
    todas = cat_despesa + [c for c in cat_receita if c not in cat_despesa]

    extrato["categoria"] = extrato["tipo"].map(
        {"despesa": cat_despesa[0] if cat_despesa else None,
         "receita": cat_receita[0] if cat_receita else None}
    )
    extrato["valor"] = extrato["valor"].astype(float)

    nomes_membros = [m["nome"] for m in contexto["membros"]]
    extrato["pessoa"] = contexto["eu"]["nome"]

    st.info(
        f"{len(extrato)} transações lidas. "
        f"{int(extrato['duplicado'].sum())} já importadas antes."
    )

    editado = st.data_editor(
        extrato[["importar", "data", "descricao", "valor", "tipo",
                 "categoria", "pessoa", "duplicado"]],
        column_config={
            "importar": st.column_config.CheckboxColumn("Importar"),
            "data": st.column_config.DateColumn(
                "Data", format="DD/MM/YYYY", disabled=True
            ),
            "descricao": st.column_config.TextColumn("Descrição"),
            "valor": st.column_config.NumberColumn(
                "Valor (R$)", format="%.2f", disabled=True
            ),
            "tipo": st.column_config.SelectboxColumn(
                "Tipo", options=["despesa", "receita",  "investimento"]
            ),
            "categoria": st.column_config.SelectboxColumn(
                "Categoria", options=todas
            ),
            "pessoa": st.column_config.SelectboxColumn(
                "Quem", options=nomes_membros
            ),
            "duplicado": st.column_config.CheckboxColumn(
                "Duplicado", disabled=True
            ),
        },
        hide_index=True,
        width="stretch",
    )

    if st.button("Importar selecionados", type="primary"):
        mapa_cat = {}
        for tipo in ("despesa", "receita"):
            for item in dados.listar_categorias(tipo):
                mapa_cat[(tipo, item["nome"])] = item["id"]
        mapa_pessoa = {m["nome"]: m["id"] for m in contexto["membros"]}

        registros = []
        ignorados = 0
        for posicao, linha in editado.iterrows():
            if not linha["importar"]:
                continue
            categoria_id = mapa_cat.get((linha["tipo"], linha["categoria"]))
            if categoria_id is None:
                ignorados += 1
                continue
            registros.append(
                {
                    "familia_id": contexto["familia_id"],
                    "tipo": linha["tipo"],
                    "descricao": str(linha["descricao"]).strip()[:200],
                    "valor": round(float(linha["valor"]), 2),
                    "data_lancamento": pd.Timestamp(linha["data"]).date().isoformat(),
                    "categoria_id": categoria_id,
                    "forma_pagamento": "outro",
                    "pago_por": mapa_pessoa[linha["pessoa"]],
                    "registrado_por": contexto["eu"]["id"],
                    "id_externo": extrato.loc[posicao, "id_externo"],
                }
            )

        if not registros:
            st.warning("Nada selecionado para importar.")
            return

        try:
            dados.inserir_lancamentos_em_lote(registros)
            st.success(f"{len(registros)} lançamentos importados.")
            if ignorados:
                st.warning(
                    f"{ignorados} ignorados: categoria incompatível com o tipo."
                )
        except Exception as erro:
            st.error("Não foi possível ler o arquivo. Confira o formato.")
            st.caption(f"Detalhe técnico: {type(erro).__name__}: {erro}")
            return


def pagina_investimentos(contexto: dict) -> None:
    """Cadastro por titular e histórico de saldos, sem somar aportes."""
    st.subheader("Aplicações da família")
    st.caption(
        "O saldo é informado manualmente em cada atualização. "
        "Aportes registrados em Lançamentos não são somados aqui."
    )

    membros = contexto.get("membros", [])
    ids_membros = [str(membro["id"]) for membro in membros]
    nomes_membros = {str(membro["id"]): membro["nome"] for membro in membros}
    if not ids_membros:
        st.warning("Não há membros ativos para associar como titulares.")
        return

    tipos = {
        "renda_fixa": "Renda fixa",
        "previdencia_privada": "Previdência privada",
        "criptomoedas": "Criptomoedas",
        "renda_variavel": "Renda variável",
    }

    with st.expander("Cadastrar aplicação", expanded=False):
        with st.form("form_novo_investimento", clear_on_submit=True):
            nome = st.text_input("Nome da aplicação", max_chars=160)
            identificacao = st.text_input(
                "Identificação / conta (opcional)", max_chars=160
            )
            tipo = st.selectbox(
                "Tipo", list(tipos), format_func=lambda chave: tipos[chave]
            )
            instituicao = st.text_input(
                "Instituição ou corretora (opcional)", max_chars=160
            )
            titular_id = st.selectbox(
                "Titular",
                ids_membros,
                format_func=lambda membro_id: nomes_membros.get(membro_id, membro_id),
            )
            data_inicio = st.date_input(
                "Data de início", value=date.today(), format="DD/MM/YYYY"
            )
            cadastrar = st.form_submit_button(
                "Cadastrar aplicação", type="primary", width="stretch"
            )

        if cadastrar:
            if not nome.strip():
                st.error("Informe o nome da aplicação.")
            else:
                try:
                    dados.inserir_investimento(
                        {
                            "familia_id": str(contexto["familia_id"]),
                            "titular_id": titular_id,
                            "nome": nome.strip(),
                            "identificacao": identificacao.strip() or None,
                            "tipo": tipo,
                            "instituicao": instituicao.strip() or None,
                            "data_inicio": data_inicio.isoformat(),
                        }
                    )
                    st.success("Aplicação cadastrada.")
                    st.rerun()
                except Exception:
                    st.error(
                        "Não foi possível cadastrar. Verifique a sessão e "
                        "as permissões do Supabase."
                    )

    try:
        registros = dados.listar_investimentos(str(contexto["familia_id"]))
    except Exception:
        st.error("Não foi possível carregar as aplicações da família.")
        return

    st.divider()
    st.markdown("**Filtros**")
    col_titular, col_tipo, col_situacao = st.columns(3)
    titular_filtro = col_titular.selectbox(
        "Titular",
        ["todos", *ids_membros],
        format_func=lambda valor: (
            "Todos" if valor == "todos" else nomes_membros.get(valor, valor)
        ),
        key="investimentos_filtro_titular",
    )
    tipos_filtro = col_tipo.multiselect(
        "Tipo", list(tipos), format_func=lambda chave: tipos[chave],
        key="investimentos_filtro_tipo",
    )
    situacao = col_situacao.selectbox(
        "Situação", ["Ativos", "Inativos", "Todos"],
        key="investimentos_filtro_situacao",
    )

    if titular_filtro != "todos":
        registros = [r for r in registros if str(r["titular_id"]) == titular_filtro]
    if tipos_filtro:
        registros = [r for r in registros if r["tipo"] in tipos_filtro]
    if situacao == "Ativos":
        registros = [r for r in registros if r["ativo"]]
    elif situacao == "Inativos":
        registros = [r for r in registros if not r["ativo"]]

    if not registros:
        st.info("Nenhuma aplicação corresponde aos filtros.")
        return

    try:
        saldos = dados.listar_saldos_investimentos(
            [str(r["id"]) for r in registros]
        )
    except Exception:
        st.error("Não foi possível carregar o histórico de saldos.")
        return

    saldos_por_investimento: dict[str, list[dict]] = {}
    for saldo in saldos:
        saldos_por_investimento.setdefault(
            str(saldo["investimento_id"]), []
        ).append(saldo)

    for registro in registros:
        investimento_id = str(registro["id"])
        historico = saldos_por_investimento.get(investimento_id, [])
        atual = regras_investimentos.saldo_mais_recente(historico)
        titulo = (
            f"{registro['nome']} · "
            f"{nomes_membros.get(str(registro['titular_id']), 'Titular')} · "
            f"{tipos.get(registro['tipo'], registro['tipo'])}"
        )
        with st.expander(titulo):
            col_saldo, col_instituicao, col_inicio = st.columns(3)
            col_saldo.metric(
                "Saldo mais recente",
                moeda(Decimal(str(atual["saldo"]))) if atual else "Sem saldo registrado",
            )
            col_instituicao.write(
                "**Instituição**\n\n" + (registro.get("instituicao") or "—")
            )
            col_inicio.write(
                "**Início**\n\n" + data_br(registro["data_inicio"])
            )
            if registro.get("identificacao"):
                st.caption(f"Identificação: {registro['identificacao']}")
            st.caption("Situação: ativo" if registro["ativo"] else "Situação: inativo")

            st.markdown("**Registrar atualização de saldo**")
            with st.form(f"form_saldo_{investimento_id}", clear_on_submit=True):
                col_data, col_valor = st.columns(2)
                data_saldo = col_data.date_input(
                    "Data do saldo", value=date.today(), format="DD/MM/YYYY",
                    key=f"data_saldo_{investimento_id}",
                )
                valor_saldo = col_valor.number_input(
                    "Saldo (R$)", min_value=0.0, step=0.01, format="%.2f",
                    key=f"valor_saldo_{investimento_id}",
                )
                observacoes = st.text_input(
                    "Observações (opcional)", max_chars=300,
                    key=f"obs_saldo_{investimento_id}",
                )
                salvar_saldo = st.form_submit_button(
                    "Adicionar ao histórico", width="stretch"
                )

            if salvar_saldo:
                if atual and data_saldo < date.fromisoformat(str(atual["data_saldo"])[:10]):
                    st.warning(
                        "A data é anterior à atualização mais recente. "
                        "Ela será registrada no histórico, mas não passará a ser o saldo atual."
                    )
                try:
                    dados.inserir_saldo_investimento(
                        {
                            "investimento_id": investimento_id,
                            "data_saldo": data_saldo.isoformat(),
                            "saldo": str(Decimal(str(valor_saldo)).quantize(Decimal("0.01"))),
                            "observacoes": observacoes.strip() or None,
                        }
                    )
                    st.success("Atualização de saldo adicionada ao histórico.")
                    st.rerun()
                except Exception:
                    st.error("Não foi possível registrar o saldo.")

            st.markdown("**Histórico de saldos**")
            if not historico:
                st.caption("Ainda não há atualizações de saldo.")
            else:
                for item in historico:
                    linha = f"**{data_br(item['data_saldo'])}** · {moeda(Decimal(str(item['saldo'])))}"
                    if item.get("observacoes"):
                        linha += f" · {item['observacoes']}"
                    st.write(linha)


def principal() -> None:
    try:
        contexto = dados.carregar_contexto()
    except Exception:
        st.error(
            "Não foi possível carregar os dados. "
            "Confira as chaves, o login e as políticas do Supabase."
        )
        if st.button("Voltar ao login"):
            auth.sair()
            st.rerun()
        return

    if contexto is None or contexto["eu"]["papel"] != "admin":
        st.error("Este usuário não tem acesso à área administrativa.")
        if st.button("Sair"):
            auth.sair()
            st.rerun()
        return

    coluna_titulo, coluna_sair = st.columns([4, 1])
    coluna_titulo.title(NOME_APP)
    coluna_titulo.caption(f"Olá, {contexto['eu']['nome']}")

    if coluna_sair.button("Sair"):
        auth.sair()
        st.rerun()

    mes = seletor_mes()

    (
        aba_resumo, aba_lancamentos, aba_orcamento, aba_importar,
        aba_investimentos,
    ) = st.tabs(
        ["Resumo", "Lançamentos", "Orçamento", "Importar", "Investimentos"]
    )

    with aba_resumo:
        pagina_resumo(mes)

    with aba_lancamentos:
        pagina_lancamentos(contexto, mes)

    with aba_orcamento:
        pagina_orcamento(contexto, mes)

    with aba_importar:
        pagina_importar(contexto)

    with aba_investimentos:
        pagina_investimentos(contexto)


if auth.esta_logado():
    principal()
else:
    tela_login()