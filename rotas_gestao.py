"""Rotas de gestão, planejamento de escalas e consulta de jornadas."""
from datetime import datetime

from flask import abort, flash, g, redirect, render_template, request, url_for

from escalas import alertas_planejamento, gerar_planejamento
from funcionarios import buscar_funcionario
from jornada import DIAS_SEMANA, converter_data, minutos_trabalhados
from ponto_tratamento import conferir_evento
from regras import definir_prazo_compensacao
from web_acesso import exigir_admin, exigir_login, pessoa_autorizada, salvar
from web_formularios import (
    TITULOS, campos_acao, data_formulario, executar_acao, nova_senha, periodo_valido,
)

MESES = (
    'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
    'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
)


def agrupar_semanas_da_escala(linhas):
    semanas = {}
    for linha in linhas:
        dia = linha['data']
        # A primeira semana termina no primeiro domingo do mês.
        numero = (dia.day - 1 + dia.replace(day=1).weekday()) // 7 + 1
        chave = (dia.year, dia.month, numero)
        semana = semanas.setdefault(chave, {
            'numero': numero, 'mes': MESES[dia.month - 1], 'ano': dia.year, 'linhas': [],
        })
        semana['linhas'].append(linha)
    return list(semanas.values())


def resumir_jornadas(pessoa, inicio, fim):
    de = data_formulario(inicio)
    ate = data_formulario(fim)
    periodo_valido(de, ate)
    primeiro_dia, ultimo_dia = converter_data(de), converter_data(ate)
    registros = [
        registro for registro in pessoa.get('jornadas', [])
        if primeiro_dia <= converter_data(registro['data']) <= ultimo_dia
    ]
    registros.sort(key=lambda registro: converter_data(registro['data']))
    total = sum(minutos_trabalhados(registro) for registro in registros)
    return {'registros': registros, 'total': total}


def salvar_prazo_da_regra(formulario):
    versao = formulario.get('versao')
    regra = next((r for r in g.dados['regras'] if str(r['versao']) == versao), None)
    if regra is None:
        abort(404)
    try:
        if 'prazo_compensacao' in regra:
            raise ValueError('Esta versão já tem prazo definido. Cadastre outra vigência para mudar o prazo.')
        definir_prazo_compensacao(
            regra, formulario.get('prazo_unidade', ''), formulario.get('prazo_quantidade', ''),
        )
        salvar()
        flash('Prazo de compensação registrado nesta versão.', 'sucesso')
    except ValueError as erro:
        flash(str(erro), 'erro')
    return redirect(url_for('gestao', acao=11))


def registrar_rotas_gestao(app):
    @app.route('/gestao/<int:acao>', methods=['GET', 'POST'])
    @exigir_login
    def gestao(acao):
        exigir_admin()
        if acao not in TITULOS:
            abort(404)
        if request.method == 'POST' and acao == 11:
            return salvar_prazo_da_regra(request.form)
        precisa_pessoa = acao in (8, 12, 14, 15, 16)
        pessoa = None
        resumo = None
        formulario = request.form if request.method == 'POST' else request.args
        if precisa_pessoa:
            identificador = formulario.get('funcionario', '')
            pessoa = buscar_funcionario(g.dados['funcionarios'], identificador)
        if request.method == 'POST':
            try:
                if acao == 15:
                    if not pessoa:
                        raise ValueError('Selecione um funcionário.')
                    resumo = resumir_jornadas(pessoa, formulario.get('inicio', ''), formulario.get('fim', ''))
                else:
                    if formulario.get('confirmar') != 'sim':
                        raise ValueError('Confira os dados e marque a confirmação.')
                    responsavel = g.usuario['usuario']
                    executar_acao(
                        acao, g.dados, pessoa, formulario, data_formulario, nova_senha, responsavel=responsavel,
                    )
                    if acao == 16:
                        data = data_formulario(formulario.get('data', ''))
                        conferir_evento(pessoa, g.dados['regras'], data, responsavel)
                    salvar()
                    flash('Operação salva com sucesso.', 'sucesso')
                    return redirect(url_for('gestao', acao=acao))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template(
            'gestao.html', acao=acao, titulo=TITULOS[acao], campos=campos_acao(acao),
            precisa_pessoa=precisa_pessoa, pessoa=pessoa, resumo=resumo,
        )

    @app.get('/funcionarios/<int:identificador>/escala')
    @exigir_login
    def escala(identificador):
        pessoa = pessoa_autorizada(identificador)
        inicio = request.args.get('inicio', datetime.now().strftime('%Y-%m-%d'))
        fim = request.args.get('fim', inicio)
        linhas = []
        alertas = []
        try:
            linhas = gerar_planejamento(pessoa, data_formulario(inicio), data_formulario(fim))
            alertas = alertas_planejamento(pessoa, linhas, g.dados['regras'])
        except ValueError as erro:
            flash(str(erro), 'erro')
        return render_template(
            'escala.html', funcionario=pessoa, inicio=inicio, fim=fim, alertas=alertas,
            semanas=agrupar_semanas_da_escala(linhas), dias_semana=DIAS_SEMANA,
            total_previsto=sum(linha['minutos'] for linha in linhas),
        )

    @app.get('/minhas-jornadas')
    @exigir_login
    def minhas_jornadas():
        if g.perfil != 'funcionario':
            abort(403)
        inicio = request.args.get('inicio', datetime.now().strftime('%Y-%m-%d'))
        fim = request.args.get('fim', inicio)
        resumo = None
        try:
            resumo = resumir_jornadas(g.usuario, inicio, fim)
        except ValueError as erro:
            flash(str(erro), 'erro')
        return render_template('jornadas.html', inicio=inicio, fim=fim, resumo=resumo)
