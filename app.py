"""Interface Flask local. Execute app.py com o Python do ambiente virtual."""
from datetime import datetime
from functools import wraps
from secrets import token_hex, compare_digest
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash, g, abort
from armazenamento import ARQUIVO, carregar_dados, salvar_dados
from administrador import buscar_admin
from funcionarios import buscar_funcionario, cpf_ja_cadastrado, datas_validas
from senhas import proteger_senha, verificar_senha
from validacoes import (validar_nome, validar_cpf, validar_nascimento, validar_data,
                        validar_salario, validar_carga, validar_regime)
from jornada import validar_jornada, formatar_minutos, converter_data
from escalas import gerar_planejamento, alertas_planejamento
from ponto import criar_marcacao, registrar_marcacao, tipos_permitidos, apurar_periodo, ROTULOS
from ponto_tratamento import tratar, marcacoes_efetivas, guardar_conferencia, conferir_evento
from web_formularios import TITULOS, campos_acao, executar_acao, editar_campo


def criar_app(banco=ARQUIVO, configuracao=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=token_hex(32), BANCO=banco,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      MAX_CONTENT_LENGTH=64 * 1024)
    if configuracao:
        app.config.update(configuracao)
    app.jinja_env.globals.update(formatar_minutos=formatar_minutos, rotulos=ROTULOS)

    @app.before_request
    def preparar_requisicao():
        session.setdefault('csrf', token_hex(24))
        if request.method == 'POST':
            token = request.form.get('csrf', '')
            if not compare_digest(token, session['csrf']):
                abort(400, 'Formulário expirado. Atualize a página e tente novamente.')
        g.dados = carregar_dados(app.config['BANCO'])
        g.usuario = None
        g.perfil = session.get('perfil')
        if g.perfil == 'administrador':
            g.usuario = buscar_admin(g.dados['admins'], session.get('identificador', ''))
        elif g.perfil == 'funcionario':
            g.usuario = buscar_funcionario(g.dados['funcionarios'], session.get('identificador', ''))
            if g.usuario and g.usuario['status'] != 'ativo':
                g.usuario = None

    def exigir_login(funcao):
        @wraps(funcao)
        def protegida(*args, **kwargs):
            if not g.usuario:
                return redirect(url_for('login'))
            return funcao(*args, **kwargs)
        return protegida

    def exigir_admin():
        if g.perfil != 'administrador':
            abort(403)

    def salvar():
        salvar_dados(g.dados, app.config['BANCO'])

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if not g.dados['admins']:
            return redirect(url_for('configurar'))
        if request.method == 'POST':
            identificador = request.form.get('identificador', '').strip()
            senha = request.form.get('senha', '')
            # tem que validar a senha e o perfil selecionado antes de abrir o menu.
            perfil = request.form.get('perfil', '')
            if perfil not in ('administrador', 'funcionario'):
                flash('Selecione Funcionário ou Administrador.', 'erro')
                return render_template('login.html')
            acessos = []
            admin = buscar_admin(g.dados['admins'], identificador)
            funcionario = buscar_funcionario(g.dados['funcionarios'], identificador)
            if admin and verificar_senha(senha, admin['senha']):
                acessos.append(('administrador', admin['usuario']))
            if funcionario and funcionario['status'] == 'ativo' and funcionario.get('senha') and verificar_senha(senha, funcionario['senha']):
                acessos.append(('funcionario', funcionario['id']))
            if perfil != 'automatico':
                acessos = [acesso for acesso in acessos if acesso[0] == perfil]
            if len(acessos) == 1:
                session.clear()
                session['perfil'], session['identificador'] = acessos[0]
                return redirect(url_for('inicio'))
            flash('Escolha o perfil para diferenciar as duas contas.' if len(acessos) > 1 else 'Credenciais inválidas ou conta inativa.', 'erro')
        return render_template('login.html')

    @app.route('/configurar', methods=['GET', 'POST'])
    def configurar():
        if g.dados['admins']:
            return redirect(url_for('login'))
        if request.method == 'POST':
            try:
                usuario = validar_nome(request.form.get('usuario', ''))
                senha = nova_senha(request.form)
                g.dados['admins'].append({'usuario': usuario, 'senha': senha})
                salvar()
                flash('Administrador criado. Faça login.', 'sucesso')
                return redirect(url_for('login'))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('configurar.html')

    @app.post('/sair')
    def sair():
        session.clear()
        return redirect(url_for('login'))

    @app.get('/')
    @exigir_login
    def inicio():
        return render_template('inicio.html')

    @app.get('/funcionarios')
    @exigir_login
    def funcionarios():
        exigir_admin()
        busca = request.args.get('busca', '').strip().casefold()
        pessoas = [f for f in g.dados['funcionarios'] if not busca or busca == str(f['id']) or busca in f['nome'].casefold()]
        return render_template('funcionarios.html', pessoas=pessoas, busca=busca)

    @app.route('/funcionarios/novo', methods=['GET', 'POST'])
    @exigir_login
    def novo_funcionario():
        exigir_admin()
        if request.method == 'POST':
            try:
                f = ler_funcionario(request.form)
                if cpf_ja_cadastrado(g.dados['funcionarios'], f['cpf']):
                    raise ValueError('CPF já cadastrado.')
                f['id'] = max((p['id'] for p in g.dados['funcionarios']), default=0) + 1
                f['status'] = 'ativo'
                f['senha'] = nova_senha(request.form)
                g.dados['funcionarios'].append(f)
                salvar()
                flash(f"Funcionário cadastrado. ID de acesso: {f['id']}.", 'sucesso')
                return redirect(url_for('detalhe', identificador=f['id']))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('formulario.html', funcionario=None)

    def pessoa_autorizada(identificador):
        if g.perfil != 'administrador' and g.usuario['id'] != identificador:
            abort(403)
        pessoa = buscar_funcionario(g.dados['funcionarios'], identificador)
        if not pessoa:
            abort(404)
        return pessoa

    @app.route('/funcionarios/<int:identificador>/editar', methods=['GET', 'POST'])
    @exigir_login
    def editar(identificador):
        exigir_admin()
        pessoa = pessoa_autorizada(identificador)
        if request.method == 'POST':
            try:
                if request.form.get('confirmar') != 'sim':
                    raise ValueError('Confirme a alteração antes de salvar.')
                editar_campo(pessoa, g.dados, request.form, data_formulario)
                salvar()
                flash('Dado atualizado. Escalas já cadastradas mantêm sua configuração.', 'sucesso')
                return redirect(url_for('detalhe', identificador=identificador))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('editar.html', funcionario=pessoa)

    @app.route('/gestao/<int:acao>', methods=['GET', 'POST'])
    @exigir_login
    def gestao(acao):
        exigir_admin()
        if acao not in TITULOS:
            abort(404)
        precisa_pessoa = acao in (8, 12, 14, 15, 16)
        pessoa = None
        resumo = None
        formulario = request.form if request.method == 'POST' else request.args
        if precisa_pessoa:
            pessoa = buscar_funcionario(g.dados['funcionarios'], formulario.get('funcionario', ''))
        if request.method == 'POST' and acao != 11:
            try:
                if acao == 15:
                    if not pessoa:
                        raise ValueError('Selecione um funcionário.')
                    inicio = data_formulario(formulario.get('inicio', ''))
                    fim = data_formulario(formulario.get('fim', ''))
                    from web_formularios import periodo_valido
                    periodo_valido(inicio, fim)
                    registros = sorted([r for r in pessoa.get('jornadas', []) if converter_data(inicio) <= converter_data(r['data']) <= converter_data(fim)], key=lambda r: converter_data(r['data']))
                    from jornada import minutos_trabalhados
                    resumo = {'registros': registros, 'total': sum(minutos_trabalhados(r) for r in registros)}
                else:
                    if formulario.get('confirmar') != 'sim':
                        raise ValueError('Confira os dados e marque a confirmação.')
                    executar_acao(acao, g.dados, pessoa, formulario, data_formulario, nova_senha, responsavel=g.usuario['usuario'])
                    if acao == 16:
                        conferir_evento(pessoa, g.dados['regras'], data_formulario(formulario.get('data','')), g.usuario['usuario'])
                    salvar()
                    flash('Operação salva com sucesso.', 'sucesso')
                    return redirect(url_for('gestao', acao=acao))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('gestao.html', acao=acao, titulo=TITULOS[acao], campos=campos_acao(acao),
                               precisa_pessoa=precisa_pessoa, pessoa=pessoa, resumo=resumo)

    @app.get('/funcionarios/<int:identificador>')
    @exigir_login
    def detalhe(identificador):
        return render_template('detalhe.html', funcionario=pessoa_autorizada(identificador))

    @app.post('/funcionarios/<int:identificador>/status')
    @exigir_login
    def status(identificador):
        exigir_admin()
        pessoa = pessoa_autorizada(identificador)
        pessoa['status'] = 'inativo' if pessoa['status'] == 'ativo' else 'ativo'
        salvar()
        flash('Status atualizado.', 'sucesso')
        return redirect(url_for('detalhe', identificador=identificador))

    @app.route('/funcionarios/<int:identificador>/senha', methods=['GET', 'POST'])
    @exigir_login
    def senha(identificador):
        pessoa = pessoa_autorizada(identificador)
        if request.method == 'POST':
            try:
                if g.perfil != 'administrador' and not verificar_senha(request.form.get('atual', ''), pessoa['senha']):
                    raise ValueError('Senha atual incorreta.')
                pessoa['senha'] = nova_senha(request.form)
                salvar()
                flash('Senha atualizada.', 'sucesso')
                return redirect(url_for('detalhe', identificador=identificador))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('senha.html', funcionario=pessoa)

    @app.route('/funcionarios/<int:identificador>/ponto', methods=['GET', 'POST'])
    @exigir_login
    def ponto(identificador):
        pessoa = pessoa_autorizada(identificador)
        agora = datetime.now().replace(second=0, microsecond=0)
        if request.method == 'POST':
            try:
                if g.perfil == 'funcionario':
                    if request.form.get('acao', 'bater') != 'bater':
                        abort(403)
                    marcacao = criar_marcacao(request.form.get('tipo'), agora.strftime('%d/%m/%Y'), agora.strftime('%H:%M'))
                    registrar_marcacao(pessoa, marcacao, agora)
                    conferir_evento(pessoa, g.dados['regras'], marcacao['data'], f"Funcionário #{pessoa['id']}", agora)
                    salvar()
                    flash('Marcação original preservada às ' + agora.strftime('%H:%M') + '.', 'sucesso')
                else:
                    acao = request.form.get('acao')
                    responsavel = g.usuario['usuario']
                    if acao == 'conferir':
                        resumo = apurar_periodo(pessoa, data_formulario(request.form.get('inicio','')), data_formulario(request.form.get('fim','')), g.dados['regras'], agora)
                        if guardar_conferencia(pessoa, resumo, responsavel):
                            salvar()
                        flash('Conferência salva. Resultados anteriores foram preservados.', 'sucesso')
                    elif acao in ('desconsiderar','justificar'):
                        data = data_formulario(request.form.get('data', ''))
                        if converter_data(data) > agora.date():
                            raise ValueError('Não é possível justificar ou tratar uma data futura.')
                        if acao == 'desconsiderar':
                            alvo = next((m for m in marcacoes_efetivas(pessoa) if m['id']==request.form.get('alvo')), None)
                            if not alvo:
                                raise ValueError('Selecione uma marcação ainda considerada.')
                            data = alvo['data']
                        tratar(pessoa, acao, data, request.form.get('motivo',''), responsavel,
                               alvo=request.form.get('alvo'), classificacao=request.form.get('classificacao'))
                        conferir_evento(pessoa, g.dados['regras'], data, responsavel, agora)
                        salvar()
                        flash('Tratamento salvo. A marcação original não foi alterada.', 'sucesso')
                    else:
                        abort(403)
            except ValueError as erro:
                flash(str(erro), 'erro')
            return redirect(url_for('ponto', identificador=identificador, inicio=request.form.get('inicio', agora.strftime('%Y-%m-%d')), fim=request.form.get('fim', agora.strftime('%Y-%m-%d'))))
        inicio = request.args.get('inicio', agora.strftime('%Y-%m-%d'))
        fim = request.args.get('fim', inicio)
        resumo = None
        try:
            resumo = apurar_periodo(pessoa, data_formulario(inicio), data_formulario(fim), g.dados['regras'], agora)
        except ValueError as erro:
            flash(str(erro), 'erro')
        return render_template('ponto.html', funcionario=pessoa, resumo=resumo,
                               inicio=inicio, fim=fim, tipos=tipos_permitidos(pessoa, agora), agora=agora, efetivas=marcacoes_efetivas(pessoa))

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
        return render_template('escala.html', funcionario=pessoa, inicio=inicio, fim=fim, linhas=linhas, alertas=alertas)

    @app.get('/minhas-jornadas')
    @exigir_login
    def minhas_jornadas():
        if g.perfil != 'funcionario':
            abort(403)
        inicio = request.args.get('inicio', datetime.now().strftime('%Y-%m-%d'))
        fim = request.args.get('fim', inicio)
        resumo = None
        try:
            de, ate = data_formulario(inicio), data_formulario(fim)
            from web_formularios import periodo_valido
            from jornada import minutos_trabalhados
            periodo_valido(de, ate)
            registros = sorted([r for r in g.usuario.get('jornadas', []) if converter_data(de) <= converter_data(r['data']) <= converter_data(ate)], key=lambda r: converter_data(r['data']))
            resumo = {'registros': registros, 'total': sum(minutos_trabalhados(r) for r in registros)}
        except ValueError as erro:
            flash(str(erro), 'erro')
        return render_template('jornadas.html', inicio=inicio, fim=fim, resumo=resumo)

    @app.errorhandler(ValueError)
    @app.errorhandler(sqlite3.Error)
    def erro_banco(erro):
        app.logger.error('Erro SQLite: %s', erro)
        return render_template('erro.html', mensagem='Não foi possível acessar ou salvar o banco. Confira o arquivo e tente novamente.'), 500

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(400)
    def erro_pagina(erro):
        return render_template('erro.html', mensagem=erro.description), erro.code

    return app


def nova_senha(formulario):
    senha = formulario.get('senha', '')
    if len(senha) < 8 or not senha.strip():
        raise ValueError('Use uma senha com pelo menos 8 caracteres.')
    if senha != formulario.get('confirmacao', ''):
        raise ValueError('As senhas não conferem.')
    return proteger_senha(senha)


def data_formulario(valor):
    # O campo date do HTML envia AAAA-MM-DD; o código existente usa DD/MM/AAAA.
    try:
        return datetime.strptime(valor, '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        raise ValueError('Informe uma data válida.')


def ler_funcionario(formulario):
    nascimento = validar_nascimento(data_formulario(formulario.get('data_nascimento', '')))
    admissao = validar_data(data_formulario(formulario.get('data_admissao', '')))
    if not datas_validas(nascimento, admissao):
        raise ValueError('A admissão não pode ser anterior ao nascimento.')
    return {'nome': validar_nome(formulario.get('nome', '')),
            'cpf': validar_cpf(formulario.get('cpf', '')), 'data_nascimento': nascimento,
            'contrato': {'cargo': validar_nome(formulario.get('cargo', '')),
                         'salario': validar_salario(formulario.get('salario', '')),
                         'carga': validar_carga(formulario.get('carga', '')),
                         'regime': validar_regime(formulario.get('regime', '')),
                         'jornada': validar_jornada(formulario.get('jornada', '')),
                         'data_admissao': admissao}}


if __name__ == '__main__':
    criar_app().run(host='127.0.0.1', port=5000, threaded=False)
