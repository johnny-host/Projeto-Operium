"""Sinais para conferência de jornada e alterações administrativas."""
from collections import defaultdict
from datetime import date, timedelta

from escalas import planejar_dia
from ponto import turno_completo
from ponto_dados import identificar
from regras import regra_vigente

TRANSICAO = date(2026, 12, 16)
LIMITE_40 = date(2027, 12, 16)


def limite_semanal(dia):
    if dia >= LIMITE_40:
        return 40
    return 42 if dia >= TRANSICAO else 44


def alertas_jornada(funcionario, dias, regras):
    avisos = []
    datas = {dia["data"].strftime("%d/%m/%Y") for dia in dias}
    semanas = defaultdict(list)
    turnos = []
    sequencia = 0
    for apuracao in dias:
        dia = apuracao["data"]
        planejado, escala = planejar_dia(funcionario, dia)
        regra = regra_vigente(regras, escala["empresa"], escala["categoria"], dia) if escala else None
        minutos = apuracao["trabalhado_min"]
        semana = dia - timedelta(days=dia.weekday())
        semanas[semana].append((apuracao, planejado["status"], escala))
        rotulo = dia.strftime("%d/%m/%Y")
        limite_extra = min((regra or {}).get("limite_extra", 2), 2) * 60
        especial = escala and escala["tipo"] == "12x36"
        if apuracao["extra_min"] > limite_extra or (especial and minutos > 720):
            avisos.append(f"{rotulo} · Excedente acima do limite de referência. Confira a escala e a hipótese legal.")
        if not especial and minutos > 600 and not (TRANSICAO <= dia < LIMITE_40 and minutos <= 624):
            avisos.append(f"{rotulo} · Jornada longa. Confira o limite diário e eventual regime especial.")
        if minutos:
            sequencia += 1
            if sequencia == 7:
                avisos.append(f"{rotulo} · Sete dias seguidos com trabalho registrado. Confira o descanso semanal.")
        else:
            sequencia = 0
        for turno in apuracao["turnos"]:
            if not turno_completo(turno):
                continue
            pausa = ((turno["pausa_fim"] - turno["pausa_inicio"]).total_seconds() / 60
                     if turno["pausa_inicio"] else 0)
            liquido = (turno["saida"] - turno["entrada"]).total_seconds() / 60 - pausa
            minimo = 60 if liquido > 360 else 15 if liquido > 240 else 0
            if pausa < minimo:
                avisos.append(f"{rotulo} · Intervalo registrado abaixo de {minimo} min. Verifique a regra aplicável.")
            turnos.append((turno["entrada"], turno["saida"], especial))
    turnos.sort()
    for anterior, atual in zip(turnos, turnos[1:]):
        descanso = 36 if anterior[2] and atual[2] else 11
        if atual[0] - anterior[1] < timedelta(hours=descanso):
            avisos.append(f"{atual[0]:%d/%m/%Y} · Descanso entre turnos abaixo de {descanso} horas.")
    for semana, itens in semanas.items():
        if len(itens) != 7 or not all(escala for _, _, escala in itens):
            continue
        ultima = semana + timedelta(days=6)
        tipo_especial = any(escala["tipo"] == "12x36" for _, _, escala in itens)
        if not tipo_especial and sum(d["previsto_min"] for d, _, _ in itens) > 60 * limite_semanal(ultima):
            avisos.append(f"Semana de {semana:%d/%m/%Y} · Escala supera a referência semanal de {limite_semanal(ultima)} horas.")
        total_realizado = sum(d["trabalhado_min"] for d, _, _ in itens)
        if not tipo_especial and total_realizado > limite_semanal(ultima) * 60:
            avisos.append(f"Semana de {semana:%d/%m/%Y} · Horas realizadas acima da referência normal. Confira pagamento e compensação.")
        descansos = sum(status != "trabalho" and not d["turnos"] for d, status, _ in itens)
        if ultima >= TRANSICAO > semana:
            continue  # A semana da transição exige conferência do calendário.
        if descansos < (2 if semana >= TRANSICAO else 1):
            avisos.append(f"Semana de {semana:%d/%m/%Y} · Confira os repousos e eventual acordo de compensação.")

    for item in funcionario.get("tratamentos", []):
        if item["data"] in datas and item["acao"] == "desconsiderar":
            avisos.append(f"{item['data']} · Marcação original desconsiderada. Confira responsável e motivo no ponto.")
    conferencias = {}
    for item in funcionario.get("ocorrencias", []):
        if item["data"] not in datas:
            continue
        anterior = conferencias.get(item["data"])
        if anterior and (item.get("trabalhado_min", 0) < anterior.get("trabalhado_min", 0)
                         or item.get("debito_min", 0) > anterior.get("debito_min", 0)):
            avisos.append(f"{item['data']} · Uma conferência posterior reduziu as horas ou aumentou o débito. Revise o histórico.")
        conferencias[item["data"]] = item
    for escala in funcionario.get("escalas", []):
        for ajuste in escala.get("ajustes", []):
            if ajuste["data"] in datas:
                avisos.append(f"{ajuste['data']} · Escala alterada. Confira a justificativa e eventual impacto.")
    return list(dict.fromkeys(avisos))


def alerta_contrato(campo, antes, depois):
    if campo == "salario" and depois["salario"] < antes["salario"]:
        return "Redução salarial registrada. Confira o fundamento legal e a norma coletiva."
    if campo == "carga" and depois["carga"] > antes["carga"]:
        return "Aumento da carga registrada. Confira o efeito no salário-hora e a autorização aplicável."
    if campo in ("regime", "jornada", "data_admissao") and antes[campo] != depois[campo]:
        return "Mudança de vínculo, jornada ou admissão. Confira impactos nos direitos do funcionário."
    return None


def registrar_alerta_contrato(funcionario, campo, aviso, motivo, responsavel):
    registro = identificar({"tipo": "alteracao", "campo": campo, "motivo": motivo, "aviso": aviso}, responsavel)
    funcionario.setdefault("documentos_trabalhistas", []).append(registro)
