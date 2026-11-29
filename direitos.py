"""Prévia de férias, gratificação de Natal e verbas rescisórias."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN

from banco_horas import resumo_banco
from encargos import ZERO, centavos, positivo, totalizar
from escalas import planejar_dia
from folha import divisor_aplicavel
from jornada import converter_data
from regras import regra_vigente

MOTIVOS = {
    "pedido": "Pedido de demissão",
    "sem_justa_causa": "Dispensa sem justa causa",
    "justa_causa": "Dispensa por justa causa",
    "acordo": "Acordo entre empregado e empregador",
    "termino": "Término no prazo combinado",
    "antecipado_empresa": "Término antecipado pela empresa (art. 479)",
    "antecipado_empregado": "Término antecipado pelo empregado (art. 480)",
}


def somar_meses(dia, meses):
    anos, posicao = divmod(dia.month - 1 + meses, 12)
    ano, mes = dia.year + anos, posicao + 1
    return date(ano, mes, min(dia.day, monthrange(ano, mes)[1]))


def periodos_completos(admissao, fim):
    anos = fim.year - admissao.year
    return anos - (somar_meses(admissao, 12 * anos) > fim)


def avos_ferias(inicio, fim):
    meses = (fim.year - inicio.year) * 12 + fim.month - inicio.month
    if somar_meses(inicio, meses) > fim:
        meses -= 1
    restantes = (fim - somar_meses(inicio, meses)).days + 1
    return min(12, meses + (restantes >= 15))


def dias_ferias(faltas):
    for limite, dias in ((5, 30), (14, 24), (23, 18), (32, 12)):
        if faltas <= limite:
            return dias
    return 0


def avos_decimo(admissao, fim, meses_excluidos=()):
    ano = fim.year
    quantidade = 0
    for mes in range(1, fim.month + 1):
        inicio = max(date(ano, mes, 1), admissao)
        termino = min(date(ano, mes, monthrange(ano, mes)[1]), fim)
        if mes not in meses_excluidos and (termino - inicio).days + 1 >= 15:
            quantidade += 1
    return quantidade


def ferias(funcionario, referencia, periodo, faltas, media=ZERO, inicio_gozo=None, gozo=None, abono=0,
           ja_usados=0, perda_periodo=False, salario=None, dependentes=0):
    contrato = funcionario["contrato"]
    admissao = converter_data(contrato["data_admissao"])
    inicio = somar_meses(admissao, periodo * 12)
    fim = somar_meses(admissao, (periodo + 1) * 12) - timedelta(days=1)
    concessivo = somar_meses(admissao, (periodo + 2) * 12) - timedelta(days=1)
    if referencia < inicio:
        raise ValueError("O período aquisitivo ainda não começou nessa data.")
    avos = 12 if referencia >= fim else avos_ferias(inicio, referencia)
    direito = 0 if perda_periodo else dias_ferias(faltas)
    dias_direito = Decimal(direito) * avos / 12
    if ja_usados > dias_direito or abono > direito // 3:
        raise ValueError("Confira os dias já usados e o limite de um terço para o abono.")
    dias_gozo = dias_direito - abono - ja_usados if gozo is None else Decimal(gozo)
    if dias_gozo < 0 or dias_gozo + abono + ja_usados > dias_direito:
        raise ValueError("Gozo, abono e dias usados superam as férias devidas.")
    base = (salario or positivo(contrato["salario"], "salário")) + media
    total = base / 30 * dias_gozo
    avisos = []
    dobra = ZERO
    fim_gozo = None
    if inicio_gozo:
        if inicio_gozo <= fim or avos < 12 or not dias_gozo:
            raise ValueError("Informe um período aquisitivo completo e uma data de gozo após a aquisição.")
        if dias_gozo != int(dias_gozo):
            raise ValueError("Informe dias inteiros de gozo.")
        fim_gozo = inicio_gozo + timedelta(days=int(dias_gozo) - 1)
        fora_do_prazo = max(0, (fim_gozo - max(concessivo, inicio_gozo - timedelta(days=1))).days)
        dobra = base / 30 * fora_do_prazo * 4 / 3
        if dias_gozo + abono < direito or ja_usados:
            if dias_gozo < 5:
                raise ValueError("Cada parcela fracionada de férias deve ter ao menos cinco dias corridos.")
            avisos.append("Confira o consentimento, o máximo de três períodos e um período com ao menos 14 dias.")
        if abono:
            avisos.append("Confira se o abono foi solicitado até 15 dias antes do fim do período aquisitivo.")
        for distancia in (1, 2):
            proximo = inicio_gozo + timedelta(days=distancia)
            turno, _ = planejar_dia(funcionario, proximo)
            if turno["status"] == "dsr" or turno.get("feriado"):
                avisos.append(f"Início em até dois dias antes de repouso ou feriado registrado em {proximo:%d/%m/%Y}.")
        avisos.append("Confira o calendário de feriados e repousos antes de marcar o início das férias.")
        if inicio_gozo.month != fim_gozo.month or inicio_gozo.year != fim_gozo.year:
            avisos.append("Distribua INSS e FGTS por competência de gozo. O total abaixo é uma estimativa agregada.")
        ano = inicio_gozo.year
    else:
        ano = referencia.year
        avisos.append("Informe o início do gozo para conferir prazo de concessão, dobra e data de pagamento.")
    if avos < 12:
        avisos.append("Projeção proporcional do período aquisitivo. O gozo regular depende da aquisição.")
    rubricas = [("ferias", total), ("terco", total / 3), ("abono", base / 30 * abono * 4 / 3), ("dobra", dobra)]
    resultado = totalizar(rubricas, ano, contrato["regime"], dependentes,
                          ano_ir=(inicio_gozo - timedelta(days=2)).year if inicio_gozo else ano)
    return {**resultado, "inicio_aquisitivo": inicio, "fim_aquisitivo": fim, "fim_concessivo": concessivo,
            "gozo_ate": fim_gozo, "pagamento_ate": inicio_gozo - timedelta(days=2) if inicio_gozo else None,
            "avos": avos, "dias_direito": dias_direito, "avisos": avisos}


def decimo_terceiro(funcionario, ano, parcela, variaveis=ZERO, adiantamento=ZERO, salario=None,
                   meses_excluidos=(), dependentes=0, mes_adiantamento=11, variavel_anterior=ZERO,
                   fgts_recolhido=None):
    contrato = funcionario["contrato"]
    admissao = converter_data(contrato["data_admissao"])
    fim = date(ano, 12, 31)
    avos = avos_decimo(admissao, fim, meses_excluidos)
    if not avos:
        raise ValueError("O vínculo não tem avos nessa competência.")
    fixo = salario or positivo(contrato["salario"], "salário")
    avisos = []
    fgts_ja_pago = ZERO
    if parcela == "primeira":
        if not 2 <= mes_adiantamento <= 11:
            raise ValueError("O adiantamento regular é feito entre fevereiro e novembro.")
        avos_anteriores = avos_decimo(admissao, date(ano, mes_adiantamento, 1) - timedelta(days=1), meses_excluidos)
        media = variaveis / max(1, avos_anteriores)
        if admissao.year == ano:
            valor = (fixo + media) * avos / 24
            avisos.append("Primeira parcela proporcional projetada para admissão no ano. Confira os avos previstos.")
        else:
            valor = (fixo + media) / 2
        rubricas = [("adiantamento_13", valor)]
        prazo = date(ano, mes_adiantamento, monthrange(ano, mes_adiantamento)[1])
    elif parcela in ("segunda", "ajuste"):
        valor = fixo * avos / 12 + variaveis / (11 if parcela == "segunda" else 12)
        rubricas = [("decimo", valor), ("ajuste_13", adiantamento)]
        taxa_fgts = Decimal("0.02") if contrato["regime"] == "aprendiz" else Decimal("0.08")
        fgts_ja_pago = fgts_recolhido if fgts_recolhido is not None else adiantamento * taxa_fgts
        prazo = date(ano, 12, 20) if parcela == "segunda" else date(ano + 1, 1, 10)
        if parcela == "ajuste":
            anterior = totalizar([("decimo", fixo * avos / 12 + variavel_anterior / 11)],
                                  ano, contrato["regime"], dependentes)
        else:
            anterior = None
    else:
        raise ValueError("Selecione a parcela do décimo terceiro.")
    resultado = totalizar(rubricas, ano, contrato["regime"], dependentes, fgts_ja_recolhido=centavos(fgts_ja_pago))
    if parcela == "ajuste":
        resultado["diferenca_ajuste"] = resultado["bruto"] - anterior["bruto"]
        resultado["liquido"] = resultado["liquido"] - (anterior["liquido"] - adiantamento)
        resultado["fgts"] = resultado["fgts_total"] - anterior["fgts_total"]
        resultado["inss"] -= anterior["inss"]
        if resultado["irrf"] is not None and anterior["irrf"] is not None:
            resultado["irrf"] -= anterior["irrf"]
    if parcela == "primeira":
        mes_seguinte = somar_meses(date(ano, mes_adiantamento, 20), 1)
    else:
        mes_seguinte = date(ano + 1, 1, 20)
    return {**resultado, "avos": avos, "pagamento_ate": prazo, "fgts_dia_referencia": mes_seguinte, "avisos": avisos}


def rescisao(funcionario, regras, fim, motivo, dias_saldo, aviso="dispensado", media=ZERO,
            faltas=0, dias_adquiridos=0, dias_vencidos=0, base_fgts=None, adiantamento=ZERO,
            fim_pactuado=None, outras=ZERO, descontos=ZERO, salario=None, dependentes=0,
            prever_ferias_justa=False, fim_projetado=None):
    contrato = funcionario["contrato"]
    admissao = converter_data(contrato["data_admissao"])
    if fim < admissao or motivo not in MOTIVOS or aviso not in ("dispensado", "trabalhado", "indenizado", "misto", "descontado"):
        raise ValueError("Confira a data, o motivo da rescisão e o tipo de aviso.")
    fixo = salario or positivo(contrato["salario"], "salário")
    base = fixo + media
    anos = periodos_completos(admissao, fim)
    aviso_dias = min(90, 30 + 3 * anos)
    outros_dias = 0
    multa_percentual = 0
    resumo = [("saldo", fixo * dias_saldo / 30), ("outras", outras), ("desconto", descontos)]
    avisos = ["Confira a base rescisória oficial no FGTS Digital, as médias e eventuais verbas do acordo coletivo."]
    if aviso in ("indenizado", "misto"):
        if motivo not in ("sem_justa_causa", "acordo"):
            raise ValueError("Aviso indenizado selecionável na dispensa sem justa causa ou por acordo.")
        outros_dias = aviso_dias if aviso == "indenizado" else aviso_dias - 30
        if not outros_dias:
            raise ValueError("Selecione aviso trabalhado. O vínculo tem 30 dias de aviso nesta prévia.")
        fator = Decimal("0.5") if motivo == "acordo" else Decimal(1)
        resumo.append(("aviso", base * outros_dias / 30 * fator))
        if motivo == "acordo" and fim_projetado is None:
            raise ValueError("Informe a projeção do aviso no acordo, conforme a conferência rescisória.")
    if fim_projetado and (aviso not in ("indenizado", "misto") or not fim <= fim_projetado <= fim + timedelta(days=outros_dias)):
        raise ValueError("Confira a projeção do aviso indenizado.")
    if aviso == "descontado":
        if motivo != "pedido":
            raise ValueError("Desconto de aviso selecionável no pedido de demissão.")
        resumo.append(("desconto", fixo))
    if aviso == "trabalhado" and motivo not in ("pedido", "sem_justa_causa", "acordo"):
        raise ValueError("Confira o tipo de aviso para este motivo.")
    if aviso == "trabalhado" and motivo != "pedido" and aviso_dias > 30:
        avisos.append("Confira o aviso proporcional. Se apenas 30 dias foram trabalhados, use a opção mista.")
    if motivo in ("termino", "antecipado_empresa", "antecipado_empregado"):
        if motivo == "termino" and fim_pactuado and fim != fim_pactuado:
            raise ValueError("A data informada difere do término pactuado.")
        if motivo != "termino" and (not fim_pactuado or fim_pactuado <= fim):
            raise ValueError("Informe a data pactuada para o contrato a prazo.")
        if motivo == "antecipado_empresa":
            resumo.append(("indenizacao", base / 60 * (fim_pactuado - fim).days))
        if motivo == "antecipado_empregado":
            avisos.append("Art. 480. Só lance prejuízo demonstrado e validado, dentro do limite legal.")
        avisos.append("Confira se há cláusula assecuratória do art. 481 da CLT.")
    projetado = fim_projetado or fim + timedelta(days=outros_dias)
    anos_projetados = periodos_completos(admissao, projetado + timedelta(days=1))
    periodo = somar_meses(admissao, anos_projetados * 12)
    avos_f = avos_ferias(periodo, projetado) if periodo <= projetado else 0
    avos_13 = avos_decimo(admissao, fim) if motivo != "justa_causa" else 0
    proj_13 = avos_decimo(admissao, min(projetado, date(fim.year, 12, 31))) if motivo != "justa_causa" else 0
    prox_13 = avos_decimo(admissao, projetado) if motivo != "justa_causa" and projetado.year > fim.year else 0
    if prox_13:
        avisos.append(f"Aviso projetado no ano seguinte com {prox_13} avo(s) de 13º. Confira a tributação por ano-calendário.")
    resumo += [("decimo", base * (proj_13 + prox_13) / 12), ("ajuste_13", adiantamento)]
    if motivo == "justa_causa" and not prever_ferias_justa:
        avos_f = 0
        avisos.append("Férias proporcionais na justa causa: confira a orientação aplicável ao caso. Férias adquiridas seguem devidas.")
    dias_prop = Decimal(dias_ferias(faltas)) * avos_f / 12
    dias_projetados_ferias = max(0, anos_projetados - periodos_completos(admissao, fim + timedelta(days=1))) * dias_ferias(faltas)
    resumo.append(("ferias_indenizadas", base / 30 * (dias_prop + dias_adquiridos + dias_projetados_ferias) * 4 / 3))
    resumo.append(("ferias_indenizadas", base / 30 * dias_vencidos * 8 / 3))

    banco = resumo_banco(funcionario, fim)
    minutos = sum(max(0, lote["restante"]) for lote in banco["abertos"])
    if minutos:
        _, escala = planejar_dia(funcionario, fim)
        regra = regra_vigente(regras, escala["empresa"], escala["categoria"], fim) if escala else None
        divisor = divisor_aplicavel(contrato, escala, regra, fim)
        if divisor:
            taxa = max(Decimal("0.50"), Decimal(str((regra or {}).get("percentual_extra", 50))) / 100)
            resumo.append(("extra", fixo / divisor * minutos / 60 * (1 + taxa)))
        else:
            avisos.append("Informe o divisor específico do 12x36 na regra vigente para estimar o acerto do banco.")
    if minutos or any(lote["restante"] > 0 for lote in banco["vencidos"]):
        avisos.append("Confira o saldo positivo do banco a quitar, inclusive lotes vencidos e adicionais aplicáveis.")
    if motivo in ("sem_justa_causa", "antecipado_empresa", "acordo"):
        multa_percentual = 20 if motivo == "acordo" else 40
        if base_fgts is None:
            avisos.append("Informe a base rescisória de FGTS para calcular a multa.")
    multa = centavos(base_fgts * multa_percentual / 100) if base_fgts is not None and multa_percentual else ZERO
    if adiantamento:
        avisos.append("Confira no FGTS Digital o crédito do FGTS sobre o 13º adiantado e a competência de compensação.")
    taxa_fgts = Decimal("0.02") if contrato["regime"] == "aprendiz" else Decimal("0.08")
    credito_fgts = (min(adiantamento, base * (proj_13 + prox_13) / 12) * taxa_fgts).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    resultado = totalizar(resumo, fim.year, contrato["regime"], dependentes, fgts_ja_recolhido=credito_fgts)
    if resultado["descontos"] > base:
        avisos.append("Os descontos informados superam uma remuneração. Confira a natureza e o limite de compensação do art. 477.")
    return {**resultado, "avos": proj_13 + prox_13, "avos_ferias": avos_f,
            "aviso_dias": aviso_dias if outros_dias else 30 if aviso in ("trabalhado", "descontado") else 0,
            "aviso_dias_indenizados": outros_dias,
            "fim_projetado": projetado, "pagamento_ate": fim + timedelta(days=10), "multa_fgts": multa,
            "percentual_multa": multa_percentual, "minutos_banco": minutos, "avisos": avisos}
