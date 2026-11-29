"""Registros de ponto preservados: originais, tratamentos e conferências."""
from datetime import datetime
from uuid import uuid4
import json
import sqlite3

GRUPOS = {'marcacoes': 'ponto_originais', 'tratamentos': 'ponto_tratamentos', 'ocorrencias': 'ponto_ocorrencias'}


def identificar(registro, responsavel):
    registro.setdefault('id', uuid4().hex)
    registro.setdefault('registrado_em', datetime.now().astimezone().isoformat(timespec='seconds'))
    registro.setdefault('responsavel', responsavel)
    return registro


def preparar_legado(funcionario):
    originais = []
    for indice, registro in enumerate(funcionario.get('marcacoes', [])):
        registro.setdefault('id', f"legado-{funcionario['id']}-{indice}")
        registro.setdefault('registrado_em', 'Legado: momento de registro desconhecido')
        registro.setdefault('responsavel', 'Legado: responsável desconhecido')
        if registro['origem'] == 'manual':
            tratamento = {'id': registro['id'], 'acao': 'incluir', 'marcacao': registro,
                          'data': registro['data'], 'motivo': registro['observacao'],
                          'responsavel': registro['responsavel'], 'registrado_em': registro['registrado_em']}
            funcionario.setdefault('tratamentos', []).append(tratamento)
        else:
            originais.append(registro)
    if originais:
        funcionario['marcacoes'] = originais
    else:
        funcionario.pop('marcacoes', None)


def salvar_ponto(conexao, funcionario):
    for chave, tabela in GRUPOS.items():
        registros = funcionario.get(chave, [])
        ids = {r['id'] for r in registros}
        if len(ids) != len(registros):
            raise ValueError('Identificador de ponto repetido.')
        existentes = {r['id']: r['conteudo'] for r in conexao.execute(f'SELECT id, conteudo FROM {tabela} WHERE funcionario_id = ?', (funcionario['id'],))}
        if set(existentes) - ids:
            raise ValueError('Um registro preservado sumiu da memória. Reabra o sistema antes de salvar.')
        for registro in registros:
            if chave == 'marcacoes' and (registro['origem'] != 'ponto' or registro['tipo'] not in ('entrada','saida_intervalo','volta_intervalo','saida')):
                raise sqlite3.IntegrityError('Marcação original inválida.')
            texto = json.dumps(registro, ensure_ascii=False, sort_keys=True, allow_nan=False)
            if registro['id'] in existentes:
                if json.loads(existentes[registro['id']]) != registro:
                    raise ValueError('Registro de ponto preservado não pode ser alterado. Use um tratamento.')
            else:
                conexao.execute(f'INSERT INTO {tabela} (id, funcionario_id, conteudo) VALUES (?, ?, ?)', (registro['id'], funcionario['id'], texto))


def carregar_ponto(conexao, funcionario):
    for chave, tabela in GRUPOS.items():
        registros = [json.loads(r['conteudo']) for r in conexao.execute(f'SELECT conteudo FROM {tabela} WHERE funcionario_id = ? ORDER BY rowid', (funcionario['id'],))]
        if registros:
            funcionario[chave] = registros
