"""Destinação da apuração diária e saldo por ordem de vencimento."""
from datetime import datetime

from escalas import planejar_dia
from ponto import apurar_dia
from ponto_dados import identificar
from ponto_tratamento import guardar_conferencia
from regras import regra_vigente, vencimento_compensacao
from validacoes import validar_nome


def lancamentos_ativos(funcionario):
    historico = funcionario.get("banco_horas", [])
    estornados = {item["estorna_id"] for item in historico if item["estorna_id"]}
    return [item for item in historico if not item["estorna_id"] and item["id"] not in estornados]


def conferir_dia(funcionario, dia, regras, agora):
    if dia >= agora.date():
        raise ValueError("Selecione um dia encerrado, anterior a hoje.")
    apuracao = apurar_dia(funcionario, dia, regras, agora)
    _, escala = planejar_dia(funcionario, dia)
    regra = regra_vigente(regras, escala["empresa"], escala["categoria"], dia) if escala else None
    prazo = regra.get("prazo_compensacao") if regra else None
    apuracao["vencimento"] = vencimento_compensacao(dia, prazo).isoformat() if prazo else None
    if apuracao["incompleto"] or apuracao["diferenca_min"] is None:
        raise ValueError("O dia precisa ter escala e apuração concluída. Confira as ocorrências do ponto.")
    apuracao["referencia"] = ":".join(str(apuracao[chave]) for chave in (
        "extra_min", "debito_min", "versao_regra", "vencimento"
    ))
    return apuracao


def lancar_dia(funcionario, dia, regras, minutos_credito, responsavel, agora=None, referencia=None):
    agora = agora or datetime.now()
    data = dia.isoformat()
    if any(item["data"] == data for item in lancamentos_ativos(funcionario)):
        raise ValueError("Já existe um lançamento para esse dia. Para corrigir, estorne o lançamento primeiro.")

    apuracao = conferir_dia(funcionario, dia, regras, agora)
    if referencia is not None and referencia != apuracao["referencia"]:
        raise ValueError("A apuração mudou. Confira os valores atualizados antes de lançar.")
    extra = apuracao["extra_min"]
    debito = apuracao["debito_min"]
    if not extra and not debito:
        raise ValueError("A apuração não tem minutos para destinar.")
    if type(minutos_credito) is not int or not 0 <= minutos_credito <= extra:
        raise ValueError("Informe quantos minutos do excedente devem ir para o banco.")

    vencimento = apuracao["vencimento"] if minutos_credito or debito else None
    if (minutos_credito or debito) and not vencimento:
        raise ValueError("Defina o prazo de compensação na regra vigente para lançar minutos no banco.")

    guardar_conferencia(funcionario, {"dias": [apuracao]}, responsavel)
    conferencia = next(
        item for item in reversed(funcionario["ocorrencias"])
        if item["data"] == dia.strftime("%d/%m/%Y")
    )
    registro = identificar({
        "data": data,
        "origem": "ponto",
        "conferencia_id": conferencia["id"],
        "versao_regra": apuracao["versao_regra"],
        "credito_min": minutos_credito,
        "debito_min": debito,
        "pagamento_min": extra - minutos_credito,
        "vencimento": vencimento,
        "estorna_id": None,
        "motivo": "",
    }, responsavel)
    funcionario.setdefault("banco_horas", []).append(registro)
    return registro


def estornar(funcionario, identificador, motivo, responsavel):
    original = next((item for item in lancamentos_ativos(funcionario) if item["id"] == identificador), None)
    if original is None:
        raise ValueError("O lançamento já foi estornado ou não pertence a este funcionário.")
    registro = identificar({
        **{chave: original[chave] for chave in ("data", "conferencia_id", "versao_regra", "vencimento")},
        "origem": "estorno",
        "credito_min": 0,
        "debito_min": 0,
        "pagamento_min": 0,
        "estorna_id": original["id"],
        "motivo": validar_nome(motivo),
    }, responsavel)
    funcionario["banco_horas"].append(registro)


def resumo_banco(funcionario, hoje):
    data = hoje.isoformat()
    ativos = sorted(
        (item for item in lancamentos_ativos(funcionario) if item["data"] <= data),
        key=lambda item: item["data"],
    )
    lotes = []
    for item in ativos:
        restante = item["credito_min"] - item["debito_min"]
        # Só compensam entre si lotes abertos na data do lançamento mais recente.
        disponiveis = sorted(lotes, key=lambda lote: (lote["vencimento"], lote["data"]))
        for lote in disponiveis:
            saldo = lote["restante"]
            if lote["vencimento"] >= item["data"] and saldo * restante < 0:
                abatimento = min(abs(saldo), abs(restante))
                abatimento = abatimento if restante > 0 else -abatimento
                lote["restante"] += abatimento
                restante -= abatimento
        if restante:
            lotes.append({**item, "restante": restante})

    abertos = [lote for lote in lotes if lote["restante"] and lote["vencimento"] >= data]
    vencidos = [lote for lote in lotes if lote["restante"] and lote["vencimento"] < data]
    return {
        "saldo": sum(lote["restante"] for lote in abertos),
        "abertos": sorted(abertos, key=lambda lote: lote["vencimento"]),
        "vencidos": sorted(vencidos, key=lambda lote: lote["vencimento"]),
        "pagamento_min": sum(item["pagamento_min"] for item in ativos),
        "compensado_min": sum(item["credito_min"] for item in ativos)
        - sum(max(lote["restante"], 0) for lote in lotes),
        "ativos": {item["id"]: item for item in ativos},
    }
