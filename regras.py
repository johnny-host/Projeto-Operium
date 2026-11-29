"""Parâmetros informados pelo gestor, separados por vigência."""
from calendar import monthrange
from datetime import timedelta
from math import isfinite
from jornada import TIPOS_JORNADA, converter_data, ler_periodo, periodos_sobrepostos
from validacoes import confirmar, ler_validado, validar_nome

UNIDADES_PRAZO = {"dias": "Dias corridos", "meses": "Meses de calendário", "fim_mes": "Até o fim do mês da jornada"}
ESCALAS_COM_DIVISOR = tuple(tipo for tipo in TIPOS_JORNADA if tipo != "horista")
# Não são valores legais predefinidos: cada versão recebe os seus parâmetros.
PARAMETROS = {
    "limite_diario": "Limite de horas trabalhadas por dia",
    "limite_semanal": "Limite de horas trabalhadas por semana",
    "intervalo_minimo": "Intervalo mínimo em minutos",
    "intervalo_acima": "Exigir intervalo quando horas trabalhadas excederem",
    "descanso_minimo": "Descanso mínimo entre turnos em horas",
    "dsr_minimo": "Descanso contínuo mínimo para DSR em horas",
    "percentual_extra": "Adicional de hora extra em % (50 significa 50%)",
    "limite_extra": "Limite diário de horas extras",
    "adicional_noturno": "Adicional noturno em %",
}


TOLERANCIAS = {
    'tolerancia_diaria': 'Tolerância da diferença diária (minutos)',
    'tolerancia_marcacao': 'Tolerância de entrada/saída (minutos)',
}


def validar_tolerancia(valor):
    numero = validar_parametro(str(valor))
    if numero > 60 or not numero.is_integer():
        raise ValueError('A tolerância deve ser um número inteiro de 0 a 60 minutos.')
    return int(numero)


def definir_prazo_compensacao(regra, unidade, valor):
    if unidade not in UNIDADES_PRAZO:
        raise ValueError("Selecione o tipo de prazo de compensação.")
    quantidade = None
    if unidade != "fim_mes":
        texto = valor.strip()
        quantidade = int(texto) if texto.isascii() and texto.isdigit() else 0
        if quantidade < 1:
            raise ValueError("Informe uma quantidade inteira e maior que zero para o prazo.")
    prazo = {"unidade": unidade, "quantidade": quantidade}
    # Valida a data mais distante em que esta versão pode ser usada.
    vencimento_compensacao(converter_data(regra["fim"]), prazo)
    regra["prazo_compensacao"] = prazo


def vencimento_compensacao(dia, prazo):
    unidade = prazo["unidade"]
    quantidade = prazo["quantidade"]
    try:
        if unidade == "dias":
            return dia + timedelta(days=quantidade)
        if unidade == "fim_mes":
            return dia.replace(day=monthrange(dia.year, dia.month)[1])
        anos, mes = divmod(dia.month - 1 + quantidade, 12)
        ano, mes = dia.year + anos, mes + 1
        return dia.replace(year=ano, month=mes, day=min(dia.day, monthrange(ano, mes)[1]))
    except (OverflowError, ValueError):
        raise ValueError("O prazo informado gera uma data de vencimento inválida.")


def descrever_prazo_compensacao(prazo):
    if not prazo:
        return "Pendente"
    unidade = prazo["unidade"]
    quantidade = prazo["quantidade"]
    if unidade == "fim_mes":
        return UNIDADES_PRAZO[unidade]
    if quantidade == 1:
        return "1 dia corrido" if unidade == "dias" else "1 mês de calendário"
    return f"{quantidade} {UNIDADES_PRAZO[unidade].lower()}"


def validar_parametro(valor):
    try:
        numero = float(valor.replace(",", "."))
    except ValueError:
        raise ValueError("Informe um número válido.")
    if not isfinite(numero) or numero < 0:
        raise ValueError("Informe um número finito, maior ou igual a zero.")
    return numero


def validar_divisor(valor):
    divisor = validar_parametro(str(valor))
    if divisor == 0:
        raise ValueError("O divisor mensal deve ser maior que zero.")
    return divisor


def descrever_divisor(regra):
    divisores = regra.get("divisores_por_escala", {})
    if divisores:
        return " · ".join(f"{escala} — {valor:g}" for escala, valor in divisores.items())
    if "divisores_por_escala" not in regra and "divisor" in regra:
        return f"{regra['divisor']:g} · Valor único da versão anterior"
    return "Automático pela jornada"


def validar_regra(regras, regra):
    if converter_data(regra["fim"]) < converter_data(regra["inicio"]):
        raise ValueError("Vigência final anterior à inicial.")
    for campo in PARAMETROS:
        valor = validar_parametro(str(regra[campo]))
        if campo in ("limite_diario", "limite_semanal") and valor == 0:
            raise ValueError(f"{PARAMETROS[campo]} deve ser maior que zero.")
    if "divisores_por_escala" in regra:
        if "divisor" in regra:
            raise ValueError("Escolha somente uma configuração de divisor mensal.")
        for escala, divisor in regra["divisores_por_escala"].items():
            if escala not in ESCALAS_COM_DIVISOR:
                raise ValueError("Selecione uma escala válida para o divisor mensal.")
            validar_divisor(divisor)
    elif "divisor" in regra:
        validar_divisor(regra["divisor"])
    for chave in TOLERANCIAS:
        validar_tolerancia(regra.get(chave, 5))
    for outra in regras:
        mesmo_grupo = (outra["empresa"] == regra["empresa"] and outra["categoria"] == regra["categoria"])
        if mesmo_grupo and periodos_sobrepostos(regra["inicio"], regra["fim"], outra["inicio"], outra["fim"]):
            raise ValueError("Já existe uma regra para esta Empresa e Função na Empresa nessa vigência.")


def cadastrar_regra(regras):
    print("\nInforme os parâmetros da Empresa e Função na Empresa. Consulte o acordo aplicável.")
    empresa = ler_validado("Empresa: ", validar_nome).casefold()
    categoria = ler_validado("Função na Empresa: ", validar_nome).casefold()
    inicio, fim = ler_periodo()
    regra = {"empresa": empresa, "categoria": categoria, "inicio": inicio, "fim": fim}
    for campo, descricao in PARAMETROS.items():
        while True:
            valor = ler_validado(descricao + ": ", validar_parametro)
            if campo in ("limite_diario", "limite_semanal") and valor == 0:
                print("Este parâmetro deve ser maior que zero.")
            else:
                regra[campo] = valor
                break
    divisores = {}
    if confirmar("Usar divisor mensal específico por escala?"):
        for escala in ESCALAS_COM_DIVISOR:
            valor = ler_validado(f"Divisor da escala {escala} (em branco para usar o automático): ",
                                  lambda texto: validar_divisor(texto) if texto.strip() else None)
            if valor is not None:
                divisores[escala] = valor
        if not divisores:
            print("Informe o divisor de pelo menos uma escala ou escolha o modo automático.")
            return
    regra["divisores_por_escala"] = divisores
    for chave, descricao in TOLERANCIAS.items():
        regra[chave] = ler_validado(descricao + ': ', validar_tolerancia)
    regra["fonte"] = ler_validado("Referência do acordo/convenção ou observação: ", validar_nome)
    regra["versao"] = len(regras) + 1
    try:
        validar_regra(regras, regra)
    except ValueError as erro:
        print(erro)
        return
    mostrar_regra(regra)
    if confirmar("Salvar esta versão?"):
        regras.append(regra)
        print("Versão cadastrada. Versões anteriores foram preservadas.")


def regra_vigente(regras, empresa, categoria, dia):
    for regra in regras:
        if (regra["empresa"] == empresa.casefold() and regra["categoria"] == categoria.casefold()
                and converter_data(regra["inicio"]) <= dia <= converter_data(regra["fim"])):
            return regra
    return None


def mostrar_regra(regra):
    print(f"\nVersão {regra['versao']} | {regra['empresa']} / {regra['categoria']} | {regra['inicio']} a {regra['fim']}")
    for campo, descricao in PARAMETROS.items():
        print(f"{descricao}: {regra[campo]}")
    print("Divisor mensal:", descrever_divisor(regra))
    for chave, descricao in TOLERANCIAS.items():
        print(descricao + ':', regra.get(chave, 5))
    print("Prazo de compensação:", descrever_prazo_compensacao(regra.get("prazo_compensacao")))
    print("Referência:", regra["fonte"])


def listar_regras(regras):
    if not regras:
        print("Nenhuma regra cadastrada.")
    for regra in regras:
        mostrar_regra(regra)
