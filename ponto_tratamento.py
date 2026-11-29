"""Complementos administrativos; nunca editam os eventos originais."""
from hashlib import sha256
import json
from ponto_dados import identificar
from validacoes import validar_nome, validar_data


def marcacoes_efetivas(funcionario):
    eventos = list(funcionario.get('marcacoes', []))
    ignorados = set()
    for tratamento in funcionario.get('tratamentos', []):
        if tratamento['acao'] == 'incluir':
            eventos.append(tratamento['marcacao'])
        elif tratamento['acao'] == 'desconsiderar':
            ignorados.add(tratamento['alvo'])
    return [m for m in eventos if m.get('id') not in ignorados]


def tratar(funcionario, acao, data, motivo, responsavel, alvo=None, classificacao=None, marcacao=None):
    responsavel = validar_nome(responsavel)
    motivo = validar_nome(motivo)
    data = validar_data(data)
    if acao not in ('incluir', 'desconsiderar', 'justificar'):
        raise ValueError('Tratamento inválido.')
    registro = {'acao':acao,'data':data,'motivo':motivo,'responsavel':responsavel}
    if acao == 'incluir':
        if not marcacao:
            raise ValueError('Informe a marcação complementar.')
        registro['marcacao'] = marcacao
    elif acao == 'desconsiderar':
        if not any(m.get('id') == alvo for m in marcacoes_efetivas(funcionario)):
            raise ValueError('Selecione uma marcação válida ainda considerada na apuração.')
        registro['alvo'] = alvo
    else:
        if classificacao not in ('pendente','injustificada','abonada','atestado'):
            raise ValueError('Selecione uma classificação de ausência.')
        registro['classificacao'] = classificacao
    identificar(registro, responsavel)
    funcionario.setdefault('tratamentos', []).append(registro)
    return registro


def justificativa_dia(funcionario, data):
    return next((t for t in reversed(funcionario.get('tratamentos', [])) if t['acao']=='justificar' and t['data']==data), None)


def guardar_conferencia(funcionario, resumo, responsavel):
    """Guarda um retrato por mudança, incluindo resultados sem ocorrências."""
    mudou = False
    for dia in resumo['dias']:
        conteudo = {chave:dia[chave] for chave in ('previsto_min','trabalhado_min','diferenca_min','extra_min','debito_min','ocorrencias','incompleto','tolerancia_diaria','tolerancia_marcacao','versao_regra','classificacao')}
        conteudo['data'] = dia['data'].strftime('%d/%m/%Y')
        conteudo['eventos'] = [m.get('id') for t in dia['turnos'] for m in t['marcacoes']]
        conteudo['tratamentos'] = [t['id'] for t in funcionario.get('tratamentos', []) if t['data']==conteudo['data']]
        assinatura = sha256(json.dumps(conteudo,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        anterior = next((o for o in reversed(funcionario.get('ocorrencias', [])) if o['data']==conteudo['data']), None)
        if anterior is None or anterior['assinatura'] != assinatura:
            registro = dict(conteudo,assinatura=assinatura)
            identificar(registro,responsavel)
            funcionario.setdefault('ocorrencias', []).append(registro)
            mudou = True
    return mudou


def conferir_evento(funcionario, regras, data, responsavel, agora=None):
    from datetime import timedelta
    from jornada import converter_data
    from ponto import apurar_periodo
    dia = converter_data(data)
    inicio = (dia - timedelta(days=1)).strftime('%d/%m/%Y')
    resumo = apurar_periodo(funcionario, inicio, data, regras, agora)
    guardar_conferencia(funcionario, resumo, responsavel)
