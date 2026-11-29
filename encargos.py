"""Valores em reais com Decimal e incidências separadas por tipo de verba."""
import json
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
from pathlib import Path

ZERO = Decimal("0")
CENTAVO = Decimal("0.01")
TABELAS_INSS = Path(__file__).with_name("tabelas_inss.json")

# Provento/desconto, grupo de INSS, incidência de FGTS, grupo de IRRF.
RUBRICAS = {
    "salario": ("Salário-base", 1, "mensal", True, "mensal"),
    "normais": ("Horas normais (horista)", 1, "mensal", True, "mensal"),
    "extra": ("Horas extras para pagamento", 1, "mensal", True, "mensal"),
    "noturno": ("Adicional noturno", 1, "mensal", True, "mensal"),
    "dsr": ("Descanso semanal e feriados (horista)", 1, "mensal", True, "mensal"),
    "dsr_reflexo": ("Reflexo das parcelas variáveis no DSR", 1, "mensal", True, "mensal"),
    "falta": ("Faltas injustificadas", -1, "mensal", True, "mensal"),
    "atraso": ("Atrasos ou saídas antecipadas", -1, "mensal", True, "mensal"),
    "dsr_falta": ("Desconto de repouso por falta", -1, "mensal", True, "mensal"),
    "intervalo": ("Intervalo suprimido indenizatório", 1, None, False, None),
    "outras": ("Outras verbas remuneratórias", 1, "mensal", True, "mensal"),
    "desconto": ("Outros descontos autorizados", -1, None, False, None),
    "ferias": ("Férias gozadas", 1, "mensal", True, "ferias"),
    "terco": ("Terço constitucional sobre férias gozadas", 1, "mensal", True, "ferias"),
    "abono": ("Abono pecuniário e terço correspondente", 1, None, False, None),
    "ferias_indenizadas": ("Férias indenizadas e terço", 1, None, False, None),
    "dobra": ("Dobra indenizatória de férias e terço", 1, None, False, None),
    "decimo": ("13º salário", 1, "13º", True, "13º"),
    "adiantamento_13": ("Adiantamento do 13º", 1, None, True, None),
    "ajuste_13": ("Adiantamento ou valor de 13º já pago", -1, None, False, None),
    "aviso": ("Aviso prévio indenizado", 1, None, True, None),
    "indenizacao": ("Indenização pelo término antecipado", 1, None, False, None),
    "saldo": ("Saldo salarial", 1, "mensal", True, "mensal"),
}


def numero(valor):
    try:
        valor = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError("Informe um número válido.")
    if not valor.is_finite():
        raise ValueError("Informe um número finito.")
    return valor


def positivo(valor, nome, maximo=None):
    valor = numero(valor)
    if valor < 0 or (maximo is not None and valor > maximo):
        raise ValueError(f"Confira o valor de {nome}.")
    return valor


def centavos(valor):
    return numero(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def inss(base, ano):
    tabela = json.loads(TABELAS_INSS.read_text(encoding="utf-8")).get(str(ano))
    if tabela is None:
        raise ValueError(f"Cadastre a tabela oficial de INSS da competência {ano} em tabelas_inss.json.")
    anterior, total = ZERO, ZERO
    for teto, aliquota in tabela["faixas"]:
        limite = numero(teto)
        parcela = max(ZERO, min(base, limite) - anterior) * numero(aliquota) / 100
        total += parcela.quantize(CENTAVO, rounding=ROUND_DOWN)
        anterior = limite
    return total


def irrf(bruto, inss_retido, ano, dependentes=0, outras_deducoes=ZERO):
    if ano != 2026:
        return None
    deducoes = inss_retido + Decimal("189.59") * dependentes + outras_deducoes
    base = max(ZERO, bruto - max(Decimal("607.20"), deducoes))
    faixas = [("2428.80", "0", "0"), ("2826.65", "7.5", "182.16"),
              ("3751.05", "15", "394.16"), ("4664.68", "22.5", "675.49"),
              ("Infinity", "27.5", "908.73")]
    for teto, taxa, deducao in faixas:
        if base <= Decimal(teto):
            imposto = max(ZERO, base * numero(taxa) / 100 - numero(deducao))
            break
    reducao = ZERO
    if bruto <= 5000:
        reducao = Decimal("312.89")
    elif bruto <= 7350:
        reducao = Decimal("978.62") - Decimal("0.133145") * bruto
    return centavos(max(ZERO, imposto - reducao))


def totalizar(verbas, ano, regime, dependentes=0, deducoes_ir=ZERO, fgts_ja_recolhido=ZERO, ano_ir=None):
    if regime not in ("clt", "aprendiz"):
        raise ValueError("Selecione um vínculo CLT urbano ou de aprendizagem para aplicar estas incidências.")
    bases_inss = {"mensal": ZERO, "13º": ZERO}
    bases_ir = {"mensal": ZERO, "13º": ZERO, "ferias": ZERO}
    bases_fgts = {}
    bruto = descontos = ZERO
    linhas = []
    for codigo, valor in verbas:
        valor = centavos(valor)
        if not valor:
            continue
        nome, sinal, grupo_inss, inc_fgts, grupo_ir = RUBRICAS[codigo]
        if sinal > 0:
            bruto += valor
        else:
            descontos += valor
        if grupo_inss:
            bases_inss[grupo_inss] += sinal * valor
        if grupo_ir:
            bases_ir[grupo_ir] += sinal * valor
        grupo_fgts = None
        if inc_fgts:
            grupo_fgts = "aviso" if codigo == "aviso" else "13º" if codigo in ("decimo", "adiantamento_13") else "mensal"
            bases_fgts[grupo_fgts] = bases_fgts.get(grupo_fgts, ZERO) + sinal * valor
        linhas.append(dict(nome=nome, valor=valor * sinal, inss=grupo_inss, fgts=grupo_fgts, ir=grupo_ir))

    contrib = {grupo: inss(base, ano) if base > 0 else ZERO for grupo, base in bases_inss.items()}
    imposto = ZERO
    for grupo, base in bases_ir.items():
        if base <= 0:
            continue
        retencao = irrf(base, contrib["mensal" if grupo == "ferias" else grupo],
                        ano if ano_ir is None else ano_ir, dependentes, deducoes_ir)
        if retencao is None:
            imposto = None
            break
        imposto += retencao
    taxa_fgts = Decimal("0.02") if regime == "aprendiz" else Decimal("0.08")
    fgts = sum(((max(ZERO, base) * taxa_fgts).quantize(CENTAVO, rounding=ROUND_DOWN)
                for base in bases_fgts.values()), ZERO)
    total_inss = sum(contrib.values(), ZERO)
    return dict(linhas=linhas, bruto=bruto, descontos=descontos, bases_inss=bases_inss,
                inss=total_inss, inss_13=contrib["13º"], irrf=imposto,
                base_fgts=sum((max(ZERO, valor) for valor in bases_fgts.values()), ZERO),
                fgts=max(ZERO, fgts - fgts_ja_recolhido), fgts_total=fgts,
                liquido=bruto - descontos - total_inss - (imposto or ZERO))
