"""Regras puras de apresentação do histórico de investimentos."""


def saldo_mais_recente(saldos: list[dict]) -> dict | None:
    """Retorna o saldo mais recente por data e, em empate, registro."""
    if not saldos:
        return None
    return max(
        saldos,
        key=lambda item: (
            str(item.get("data_saldo", ""))[:10],
            str(item.get("registrado_em", "")),
        ),
    )
