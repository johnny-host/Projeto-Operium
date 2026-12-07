"""Rotas de marcação de ponto, tratamentos e banco de horas."""
from datetime import datetime, timedelta
import re

from flask import abort, flash, g, redirect, render_template, request, url_for

from banco_horas import conferir_dia, estornar, lancar_dia, resumo_banco
from jornada import converter_data, formatar_minutos
from jornada_alertas import alertas_jornada
from ponto import apurar_periodo, criar_marcacao, registrar_marcacao, tipos_permitidos
from ponto_tratamento import conferir_evento, guardar_conferencia, marcacoes_efetivas, tratar
from web_acesso import exigir_admin, exigir_login, pessoa_autorizada, salvar
from web_formularios import data_formulario


def registrar_ponto_funcionario(pessoa, agora):
    if request.form.get('acao', 'bater') != 'bater':
        abort(403)
    hora = agora.strftime('%H:%M')
    marcacao = criar_marcacao(request.form.get('tipo'), agora.strftime('%d/%m/%Y'), hora)
    registrar_marcacao(pessoa, marcacao, agora)
    responsavel = f"Funcionário #{pessoa['id']}"
    conferir_evento(pessoa, g.dados['regras'], marcacao['data'], responsavel, agora)
    salvar()
    flash(f'Marcação original preservada às {hora}.', 'sucesso')


def tratar_ponto_administrativo(pessoa, agora):
    formulario = request.form
    acao = formulario.get('acao')
    responsavel = g.usuario['usuario']
    regras = g.dados['regras']

    if acao == 'conferir':
        inicio = data_formulario(formulario.get('inicio', ''))
        fim = data_formulario(formulario.get('fim', ''))
        resumo = apurar_periodo(pessoa, inicio, fim, regras, agora)
        if guardar_conferencia(pessoa, resumo, responsavel):
            salvar()
        flash('Conferência salva. Resultados anteriores foram preservados.', 'sucesso')
        return

    if acao not in ('desconsiderar', 'justificar'):
        abort(403)

    data = data_formulario(formulario.get('data', ''))
    if converter_data(data) > agora.date():
        raise ValueError('Não é possível justificar ou tratar uma data futura.')
    alvo_id = formulario.get('alvo')
    if acao == 'desconsiderar':
        alvo = next((item for item in marcacoes_efetivas(pessoa) if item['id'] == alvo_id), None)
        if not alvo:
            raise ValueError('Selecione uma marcação ainda considerada.')
        data = alvo['data']
    tratar(
        pessoa, acao, data, formulario.get('motivo', ''), responsavel,
        alvo=alvo_id, classificacao=formulario.get('classificacao'),
    )
    conferir_evento(pessoa, regras, data, responsavel, agora)
    salvar()
    flash('Tratamento salvo. A marcação original não foi alterada.', 'sucesso')


def registrar_rotas_ponto(app):
    @app.template_filter('horario_do_aviso')
    def horario_do_aviso(aviso):
        if not aviso.startswith(('Atraso de ', 'Entrada ', 'Saída ')):
            return aviso
        return re.sub(r'([0-9]+) min\b',
                      lambda duracao: formatar_minutos(int(duracao[1]), separador=':'),
                      aviso, count=1)

    @app.route('/funcionarios/<int:identificador>/ponto', methods=['GET', 'POST'])
    @exigir_login
    def ponto(identificador):
        pessoa = pessoa_autorizada(identificador)
        agora = datetime.now().replace(second=0, microsecond=0)
        hoje = agora.strftime('%Y-%m-%d')
        if request.method == 'POST':
            try:
                if g.perfil == 'funcionario':
                    registrar_ponto_funcionario(pessoa, agora)
                else:
                    tratar_ponto_administrativo(pessoa, agora)
            except ValueError as erro:
                flash(str(erro), 'erro')
            inicio = request.form.get('inicio', hoje)
            fim = request.form.get('fim', hoje)
            return redirect(url_for('ponto', identificador=identificador, inicio=inicio, fim=fim))

        inicio = request.args.get('inicio', hoje)
        fim = request.args.get('fim', inicio)
        resumo = None
        try:
            resumo = apurar_periodo(pessoa, data_formulario(inicio), data_formulario(fim), g.dados['regras'], agora)
        except ValueError as erro:
            flash(str(erro), 'erro')
        alertas = alertas_jornada(pessoa, resumo['dias'], g.dados['regras']) if resumo else []
        return render_template(
            'ponto.html', funcionario=pessoa, resumo=resumo, inicio=inicio, fim=fim,
            tipos=tipos_permitidos(pessoa, agora), agora=agora,
            efetivas=marcacoes_efetivas(pessoa), alertas=alertas,
        )

    @app.route('/funcionarios/<int:identificador>/banco-horas', methods=['GET', 'POST'])
    @exigir_login
    def banco_horas(identificador):
        pessoa = pessoa_autorizada(identificador)
        agora = datetime.now()
        data_padrao = (agora.date() - timedelta(days=1)).isoformat()
        formulario = request.form if request.method == 'POST' else request.args
        data = formulario.get('dia', data_padrao)
        regras = g.dados['regras']
        if request.method == 'POST':
            exigir_admin()
            acao = formulario.get('acao')
            responsavel = g.usuario['usuario']
            try:
                if acao == 'lancar':
                    minutos = formulario.get('minutos_credito', '0')
                    if not minutos.isascii() or not minutos.isdigit() or len(minutos) > 6:
                        raise ValueError('Informe os minutos para compensação como um número inteiro.')
                    lancar_dia(
                        pessoa, converter_data(data_formulario(data)), regras, int(minutos),
                        responsavel, agora, formulario.get('referencia', ''),
                    )
                elif acao == 'estornar':
                    estornar(pessoa, formulario.get('lancamento'), formulario.get('motivo', ''), responsavel)
                else:
                    abort(400)
                salvar()
                flash('Alteração registrada no histórico do banco de horas.', 'sucesso')
            except ValueError as erro:
                flash(str(erro), 'erro')
            return redirect(url_for('banco_horas', identificador=identificador, dia=data))

        resumo = resumo_banco(pessoa, agora.date())
        apuracao = erro_dia = None
        dia_lancado = any(item['data'] == data for item in resumo['ativos'].values())
        if g.perfil == 'administrador' and not dia_lancado:
            try:
                apuracao = conferir_dia(pessoa, converter_data(data_formulario(data)), regras, agora)
            except ValueError as erro:
                erro_dia = str(erro)
        return render_template(
            'banco_horas.html', funcionario=pessoa, resumo=resumo, dia=data, ultima_data=data_padrao,
            apuracao=apuracao, erro_dia=erro_dia, dia_lancado=dia_lancado,
        )
