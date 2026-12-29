from src.services.investimentos import saldo_mais_recente


def test_sem_saldos_retorna_none():
    assert saldo_mais_recente([]) is None


def test_escolhe_data_de_saldo_mais_recente():
    saldos = [
        {"data_saldo": "2026-03-01", "registrado_em": "2026-03-01T10:00:00+00:00", "saldo": "120"},
        {"data_saldo": "2026-03-02", "registrado_em": "2026-03-02T09:00:00+00:00", "saldo": "150"},
    ]
    assert saldo_mais_recente(saldos)["saldo"] == "150"


def test_desempata_pela_hora_de_registro():
    saldos = [
        {"data_saldo": "2026-03-02", "registrado_em": "2026-03-02T09:00:00+00:00", "saldo": "150"},
        {"data_saldo": "2026-03-02", "registrado_em": "2026-03-02T12:00:00+00:00", "saldo": "165"},
    ]
    assert saldo_mais_recente(saldos)["saldo"] == "165"
