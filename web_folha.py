"""Leitura dos formulários trabalhistas do Flask."""
from datetime import date

from direitos import decimo_terceiro, ferias, rescisao
from encargos import positivo
from folha import calcular_folha

TIPOS_DOCUMENTO = {"folha": "Folha mensal", "ferias": "Férias", "decimo": "13º salário", "rescisao": "Rescisão"}


def inteiro(form, campo, maximo=None, padrao=0):
    valor = positivo(form.get(campo) or padrao, campo.replace("_", " "), maximo)
    if valor != int(valor):
        raise ValueError(f"Informe um número inteiro em {campo.replace('_', ' ')}.")
    return int(valor)


def data(form, chave, obrigatoria=False):
    texto = form.get(chave, "")
    if not texto and not obrigatoria:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ValueError(f"Informe uma data válida em {chave.replace('_', ' ')}.")


def avos_excluidos(form):
    valores = form.get("meses_excluidos", "").split(",")
    meses = {inteiro({"mes": item.strip()}, "mes", 12) for item in valores if item.strip()}
    if 0 in meses:
        raise ValueError("Informe meses de 1 a 12.")
    return meses


def simular(tipo, funcionario, regras, form, agora):
    def moeda(chave, opcional=False):
        if opcional and not form.get(chave):
            return None
        return positivo(form.get(chave) or "0", chave.replace("_", " "))

    salario = moeda("salario", opcional=True)
    if salario == 0:
        raise ValueError("Informe um salário maior que zero.")
    dependentes = inteiro(form, "dependentes")
    if tipo == "folha":
        periodo = form.get("competencia", "")
        opcoes = {chave: form.get(chave, "") for chave in (
            "salario", "hora_horista", "dias_salario", "outras", "desconto", "intervalo",
            "dsr", "dsr_reflexo", "dsr_falta", "deducoes_ir",
        )}
        opcoes.update(horista=form.get("pagamento") == "horista", dependentes=dependentes,
                      data_pagamento=data(form, "data_pagamento"), dias={})
        for chave in form:
            campo, separador, dia = chave.partition("_dia_")
            if separador and campo in ("noite", "modo"):
                opcoes["dias"].setdefault(dia, {})[campo] = form[chave]
        return periodo, calcular_folha(funcionario, regras, periodo, opcoes, agora)
    if tipo == "ferias":
        referencia = data(form, "referencia", obrigatoria=True)
        resultado = ferias(
            funcionario, referencia, inteiro(form, "periodo"), inteiro(form, "faltas"), moeda("media"),
            inicio_gozo=data(form, "inicio_gozo"), gozo=inteiro(form, "gozo", 30) if form.get("gozo") else None,
            abono=inteiro(form, "abono", 10), ja_usados=inteiro(form, "ja_usados", 30),
            perda_periodo=form.get("perda_periodo") == "sim", salario=salario, dependentes=dependentes,
        )
        return referencia.isoformat(), resultado
    if tipo == "decimo":
        ano = inteiro(form, "ano", min(9998, agora.year + 1))
        if ano < 1900:
            raise ValueError("Informe um ano válido.")
        return str(ano), decimo_terceiro(
            funcionario, ano, form.get("parcela"), moeda("variaveis"), moeda("adiantamento"),
            salario=salario, meses_excluidos=avos_excluidos(form), dependentes=dependentes,
            mes_adiantamento=inteiro(form, "mes_adiantamento", 12, 11), variavel_anterior=moeda("variavel_anterior"),
            fgts_recolhido=moeda("fgts_recolhido", opcional=True),
        )
    fim = data(form, "desligamento", obrigatoria=True)
    if not form.get("dias_saldo"):
        raise ValueError("Informe os dias de saldo salarial conferidos.")
    return fim.isoformat(), rescisao(
        funcionario, regras, fim, form.get("motivo"), inteiro(form, "dias_saldo", 30),
        aviso=form.get("aviso", "dispensado"), media=moeda("media"), faltas=inteiro(form, "faltas"),
        dias_adquiridos=inteiro(form, "dias_adquiridos"), dias_vencidos=inteiro(form, "dias_vencidos"),
        base_fgts=moeda("base_fgts", opcional=True), adiantamento=moeda("adiantamento"),
        fim_pactuado=data(form, "fim_pactuado"), outras=moeda("outras"), descontos=moeda("desconto"),
        salario=salario, dependentes=dependentes, prever_ferias_justa=form.get("prever_justa") == "sim",
        fim_projetado=data(form, "fim_projetado"),
    )
