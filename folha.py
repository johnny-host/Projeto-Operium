"""Prévia da folha mensal a partir do ponto, da escala e do banco de horas."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from banco_horas import lancamentos_ativos, resumo_banco
from encargos import ZERO, centavos, numero, positivo, totalizar
from escalas import planejar_dia
from jornada import converter_data
from jornada_alertas import TRANSICAO, alertas_jornada, limite_semanal
from ponto import apurar_periodo, turno_completo
from regras import regra_vigente

HORA_NOTURNA = Decimal("52.5")


def competencia(texto):
    try:
        inicio = date.fromisoformat(texto + "-01")
    except ValueError:
        raise ValueError("Informe a competência no formato AAAA-MM.")
    return inicio, inicio.replace(day=monthrange(inicio.year, inicio.month)[1])


def divisor_com_origem(contrato, escala, regra, dia):
    carga = (escala or {}).get("carga_semanal", contrato["carga"])
    tipo = (escala or {}).get("tipo", contrato["jornada"])
    regra = regra or {}
    if "divisores_por_escala" in regra:
        cadastrado = regra["divisores_por_escala"].get(tipo)
        origem = f"Regra da escala {tipo}"
    else:
        cadastrado = regra.get("divisor")
        origem = "Valor único da versão anterior"
    if cadastrado is not None:
        cadastrado = numero(cadastrado)
    if tipo == "12x36":
        return cadastrado, origem if cadastrado is not None else None

    geral = numero(min(carga, limite_semanal(dia))) * 5
    if cadastrado is None:
        return geral, "Carga semanal"
    if cadastrado <= geral:
        return cadastrado, origem
    return geral, "Referência da jornada mais favorável"


def divisor_aplicavel(contrato, escala, regra, dia):
    divisor, _ = divisor_com_origem(contrato, escala, regra, dia)
    return divisor


def minutos_noturnos(turno, prorroga=True):
    if not turno_completo(turno):
        return 0
    entrada, saida = turno["entrada"], turno["saida"]
    intervalos = [(entrada, saida)]
    if turno["pausa_inicio"]:
        intervalos = [(entrada, turno["pausa_inicio"]), (turno["pausa_fim"], saida)]
    total = 0
    dia = entrada.date() - timedelta(days=1)
    while dia <= saida.date():
        inicio = datetime.combine(dia, time(22))
        fim = datetime.combine(dia + timedelta(days=1), time(5))
        if prorroga and entrada <= inicio and fim < saida:
            fim = saida
        for a, b in intervalos:
            total += max(0, int((min(b, fim) - max(a, inicio)).total_seconds() // 60))
        dia += timedelta(days=1)
    return total


def valor_extras(hora, diurnos, noturnos, percentual, adicional_noturno, so_adicional=False):
    # O adicional noturno básico é discriminado em rubrica própria.
    principal = 0 if so_adicional else 1
    diurno = numero(diurnos) / 60 * hora * (principal + percentual)
    noturno = numero(noturnos) / HORA_NOTURNA * hora * (principal + percentual * (1 + adicional_noturno))
    return diurno + noturno


def calcular_folha(funcionario, regras, mes, opcoes=None, agora=None):
    opcoes = opcoes or {}
    agora = agora or datetime.now()
    contrato = funcionario["contrato"]
    admissao = converter_data(contrato["data_admissao"])
    inicio, fim = competencia(mes)
    if inicio > agora.date() or fim < admissao:
        raise ValueError("Selecione uma competência que alcance o período do contrato.")
    ate = min(fim, agora.date() - timedelta(days=1))
    data_inicial = max(admissao, inicio)
    if ate < data_inicial:
        raise ValueError("A competência ainda não tem dias encerrados.")
    mensal = not opcoes.get("horista")
    salario = positivo(opcoes.get("salario") or contrato["salario"], "salário")
    hora_horista = positivo(opcoes.get("hora_horista") or "0", "salário-hora")
    if not salario or (not mensal and not hora_horista):
        raise ValueError("Informe o salário contratual ou a remuneração por hora, conforme o vínculo.")

    inicio_semana = data_inicial - timedelta(days=data_inicial.weekday())
    fim_semana = min(ate + timedelta(days=6 - ate.weekday()), agora.date() - timedelta(days=1))
    apuracoes = apurar_periodo(funcionario, max(admissao, inicio_semana).strftime("%d/%m/%Y"),
                              fim_semana.strftime("%d/%m/%Y"), regras, agora)["dias"]
    avisos = alertas_jornada(funcionario, apuracoes, regras)
    if ate < fim:
        avisos.append("Competência em andamento. A prévia inclui somente dias encerrados.")
    if not opcoes.get("salario"):
        avisos.append("A prévia usa o salário atual do cadastro. Confira o salário que vigorava na competência.")
    if mensal and inicio.year == 2026 and salario < 1621:
        avisos.append("Salário-base abaixo de R$ 1.621,00. Confira o piso e a jornada contratual aplicáveis.")
    if inicio < TRANSICAO <= fim:
        avisos.append("Competência atravessa a transição de jornada. Confira a vigência da escala e da convenção.")
    if not mensal and ate >= TRANSICAO:
        avisos.append("Confira a preservação da média remuneratória do horista na transição da EC 141/2026.")
    dias_mes = [d for d in apuracoes if data_inicial <= d["data"] <= ate]
    if contrato["jornada"] == "12x36" and ate >= TRANSICAO:
        horas = sum(d["trabalhado_min"] for d in dias_mes)
        dias = (ate - data_inicial).days + 1
        if horas * 7 > limite_semanal(ate) * 60 * dias:
            avisos.append("12x36 com média de horas acima da referência constitucional. Confira a competência e a compensação do acordo.")

    ativos = {item["data"]: item for item in lancamentos_ativos(funcionario)}
    banco = resumo_banco(funcionario, ate)
    if banco["vencidos"]:
        avisos.append("Há saldo vencido no banco. Confira o acerto exigido pelo acordo, sem compensação automática na folha.")
    semanas = defaultdict(lambda: {"variavel": ZERO, "normal": ZERO, "dias": 0, "repousos": 0, "falta": False})
    valores = defaultdict(lambda: ZERO)
    linhas = []
    normais = extras = creditos = debitos = 0
    for apuracao in apuracoes:
        dia = apuracao["data"]
        iso = dia.isoformat()
        em_mes = data_inicial <= dia <= ate
        planejado, escala = planejar_dia(funcionario, dia)
        regra = regra_vigente(regras, escala["empresa"], escala["categoria"], dia) if escala else None
        semana = semanas[dia - timedelta(days=dia.weekday())]
        classificacao = apuracao["classificacao"]
        trabalho = apuracao["trabalhado_min"]
        lan = ativos.get(iso)
        extra = apuracao["extra_min"]
        deficit = apuracao["debito_min"]
        if classificacao == "injustificada" and deficit and not (lan and lan["debito_min"]):
            semana["falta"] = True
        if not em_mes:
            continue
        repouso = planejado["status"] == "dsr" or planejado.get("feriado", False)
        semana["repousos"] += int(repouso)
        semana["dias"] += int(planejado["status"] == "trabalho" and not repouso)
        pago = lan["pagamento_min"] if lan else 0
        credito = lan["credito_min"] if lan else 0
        debito = lan["debito_min"] if lan else 0
        if apuracao["incompleto"] or (trabalho and not escala):
            avisos.append(f"{dia:%d/%m/%Y} · Ponto pendente ou sem escala. Confira antes de fechar.")
        if extra and not lan:
            avisos.append(f"{dia:%d/%m/%Y} · Excedente sem destinação. Confira a opção 18.")
        if extra and contrato["regime"] == "aprendiz":
            avisos.append(f"{dia:%d/%m/%Y} · Excedente em contrato de aprendizagem. Confira a vedação de prorrogar ou compensar a jornada.")
        if lan and (pago + credito != extra or debito != deficit):
            avisos.append(f"{dia:%d/%m/%Y} · Ponto e banco divergentes. Confira o lançamento antes de fechar.")
        if deficit and not debito and classificacao != "injustificada":
            avisos.append(f"{dia:%d/%m/%Y} · Déficit sem desconto automático. Confira o tratamento do ponto.")
        creditos += credito
        debitos += debito
        extras += pago
        total_normal = max(0, trabalho - extra)
        normais += total_normal
        if not (trabalho or pago or deficit):
            continue
        divisor = origem_divisor = None
        hora = hora_horista
        if mensal:
            divisor, origem_divisor = divisor_com_origem(contrato, escala, regra, dia)
            if divisor is None:
                avisos.append(f"{dia:%d/%m/%Y} · Informe o divisor específico do 12x36 na regra vigente.")
                continue
            hora = salario / divisor
        especial = (escala or {}).get("tipo", contrato["jornada"]) == "12x36"
        noturnos = sum(minutos_noturnos(turno, prorroga=not especial) for turno in apuracao["turnos"])
        acrescimo_noturno = numero(noturnos) * 60 / HORA_NOTURNA - noturnos
        if (acrescimo_noturno and trabalho + acrescimo_noturno - apuracao["previsto_min"]
                > extra + apuracao["tolerancia_diaria"]):
            avisos.append(f"{dia:%d/%m/%Y} · A hora reduzida pode alterar o excedente em relação à escala. Confira a destinação.")
        taxa_extra = max(Decimal("0.50"), numero((regra or {}).get("percentual_extra", 50)) / 100)
        taxa_noite = max(Decimal("0.20"), numero((regra or {}).get("adicional_noturno", 20)) / 100)
        dto = opcoes.get("dias", {}).get(iso, {})
        noturnos_pagos = pago if trabalho and noturnos == trabalho else 0
        minimo_noite = max(0, pago - max(0, trabalho - noturnos))
        maximo_noite = min(pago, noturnos)
        if dto.get("noite") not in (None, ""):
            noturnos_pagos = positivo(dto["noite"], "minutos extras noturnos", maximo_noite)
            if noturnos_pagos != int(noturnos_pagos) or noturnos_pagos < minimo_noite:
                raise ValueError(f"Confira a quantidade de minutos extras noturnos em {dia:%d/%m/%Y}.")
        elif minimo_noite < maximo_noite:
            noturnos_pagos = minimo_noite
            avisos.append(f"{dia:%d/%m/%Y} · Informe quantos minutos de extra para pagamento foram noturnos.")
        elif minimo_noite:
            noturnos_pagos = minimo_noite
        if noturnos and extra and 0 < noturnos < trabalho and not mensal:
            avisos.append(f"{dia:%d/%m/%Y} · Confira a hora reduzida das extras compensadas do horista.")
        modo = dto.get("modo", "")
        if modo not in ("", "dobro", "adicional", "compensado"):
            raise ValueError("Incidência de hora extra inválida.")
        if repouso and trabalho and not especial and not modo:
            avisos.append(f"{dia:%d/%m/%Y} · Trabalho em repouso/feriado. Confira folga compensatória ou pagamento em dobro.")
        extra_valor = valor_extras(hora, pago - noturnos_pagos, noturnos_pagos,
                                   max(taxa_extra, Decimal(1)) if modo == "dobro" else taxa_extra,
                                   taxa_noite, modo == "adicional")
        adicional = numero(noturnos) / HORA_NOTURNA * hora * taxa_noite
        valores["extra"] += extra_valor
        valores["noturno"] += adicional
        semana["variavel"] += extra_valor + adicional
        if not mensal:
            noite_normal = max(0, min(total_normal, noturnos - noturnos_pagos))
            normal = hora * (numero(total_normal - noite_normal) / 60 + numero(noite_normal) / HORA_NOTURNA)
            valores["normais"] += normal
            semana["normal"] += normal
        elif deficit and not debito and classificacao == "injustificada":
            falta_integral = trabalho == 0
            valores["falta" if falta_integral else "atraso"] += salario / 30 if falta_integral else hora * deficit / 60
        linhas.append(dict(data=iso, divisor=divisor, origem_divisor=origem_divisor, hora=hora, normal=total_normal, extras=pago,
                           noturno=noturnos, noturno_pago=noturnos_pagos, modo=modo, regra=regra and regra["versao"]))

    for segunda, semana in semanas.items():
        domingo = segunda + timedelta(days=6)
        if not semana["dias"] and not semana["repousos"]:
            continue
        fator = Decimal(1) / 6 if segunda >= TRANSICAO else numero(semana["repousos"]) / max(1, semana["dias"])
        if segunda < TRANSICAO <= domingo:
            avisos.append("Confira o DSR da semana que inclui a transição de 16 de dezembro.")
        if (segunda < data_inicial or domingo > ate) and (semana["variavel"] or semana["normal"]):
            avisos.append("Confira o DSR das semanas parciais e ajuste o valor, se a incidência alcançar outra competência.")
        if semana["falta"]:
            if mensal and (semana["repousos"] or (segunda >= TRANSICAO and domingo <= ate)):
                valores["dsr_falta"] += salario / 30
            continue
        valores["dsr"] += semana["normal"] * fator
        valores["dsr_reflexo"] += semana["variavel"] * fator

    if mensal:
        # O holerite usa a base mensal. Parcela de admissão pode ser confirmada pelo RH.
        dias = min(30, (ate - data_inicial).days + 1)
        if data_inicial == inicio and ate == fim:
            dias = 30
        dias = positivo(opcoes.get("dias_salario") or dias, "dias de salário", 30)
        if dias != int(dias):
            raise ValueError("Informe um número inteiro de dias de salário.")
        valores["salario"] = salario * dias / 30
    for codigo in ("outras", "desconto", "intervalo"):
        valores[codigo] = positivo(opcoes.get(codigo) or "0", codigo)
    for codigo in ("dsr", "dsr_reflexo", "dsr_falta"):
        if opcoes.get(codigo) not in (None, ""):
            valores[codigo] = positivo(opcoes[codigo], codigo)
    pagamento = opcoes.get("data_pagamento") or fim
    resultado = totalizar(valores.items(), inicio.year, contrato["regime"], opcoes.get("dependentes", 0),
                          positivo(opcoes.get("deducoes_ir") or "0", "deduções de IRRF"), ano_ir=pagamento.year)
    if resultado["irrf"] is None:
        avisos.append("Tabela de IRRF indisponível para a data de pagamento. O subtotal está antes do IRRF.")
    return {**resultado, "salario_base": centavos(salario) if mensal else None,
            "salario_hora": hora_horista if not mensal else None, "normal_min": normais, "extra_min": extras,
            "credito_min": creditos, "debito_min": debitos, "saldo_banco": banco["saldo"],
            "fgts_dia_referencia": (fim + timedelta(days=1)).replace(day=20),
            "variaveis_integraveis": centavos(valores["extra"] + valores["noturno"] + valores["dsr_reflexo"] + valores["outras"]),
            "dias": linhas, "avisos": list(dict.fromkeys(avisos))}
