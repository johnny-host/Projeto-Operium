"""Rotas de login, menu inicial e cadastro de funcionários."""
from flask import flash, g, redirect, render_template, request, session, url_for

from administrador import buscar_admin
from funcionarios import buscar_funcionario, cpf_ja_cadastrado
from jornada_alertas import alerta_contrato, registrar_alerta_contrato
from senhas import verificar_senha
from tentativas_login import tentar_login
from validacoes import validar_nome
from web_acesso import exigir_admin, exigir_login, pessoa_autorizada, salvar, versao_da_senha
from web_formularios import data_formulario, editar_campo, ler_funcionario, nova_senha


def registrar_rotas_cadastro(app):
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if not g.dados['admins']:
            return redirect(url_for('configurar'))
        if request.method != 'POST':
            return render_template('login.html')

        perfil = request.form.get('perfil', '')
        if perfil not in ('administrador', 'funcionario'):
            flash('Selecione Funcionário ou Administrador.', 'erro')
            return render_template('login.html')

        identificador = request.form.get('identificador', '').strip()
        senha = request.form.get('senha', '')
        if perfil == 'administrador':
            conta = buscar_admin(g.dados['admins'], identificador)
            chave = 'usuario'
        else:
            conta = buscar_funcionario(g.dados['funcionarios'], identificador)
            if conta and conta['status'] != 'ativo':
                conta = None
            chave = 'id'

        credencial = conta.get('senha') if conta else None
        autenticado, espera = tentar_login(app.config['BANCO'], perfil, identificador, senha, credencial)
        if espera:
            flash('Muitas tentativas incorretas. Aguarde alguns minutos e tente novamente.', 'erro')
            return render_template('login.html'), 429, {'Retry-After': str(espera)}
        if not autenticado:
            flash('Credenciais inválidas ou conta inativa.', 'erro')
            return render_template('login.html')

        session.clear()
        session['perfil'] = perfil
        session['identificador'] = conta[chave]
        session['versao_senha'] = versao_da_senha(credencial)
        return redirect(url_for('inicio'))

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
        pessoas = [
            pessoa for pessoa in g.dados['funcionarios']
            if not busca or busca == str(pessoa['id']) or busca in pessoa['nome'].casefold()
        ]
        return render_template('funcionarios.html', pessoas=pessoas, busca=busca)

    @app.route('/funcionarios/novo', methods=['GET', 'POST'])
    @exigir_login
    def novo_funcionario():
        exigir_admin()
        if request.method == 'POST':
            try:
                pessoa = ler_funcionario(request.form)
                if cpf_ja_cadastrado(g.dados['funcionarios'], pessoa['cpf']):
                    raise ValueError('CPF já cadastrado.')
                pessoa['id'] = max((p['id'] for p in g.dados['funcionarios']), default=0) + 1
                pessoa['status'] = 'ativo'
                pessoa['senha'] = nova_senha(request.form)
                g.dados['funcionarios'].append(pessoa)
                salvar()
                flash(f"Funcionário cadastrado. ID de acesso: {pessoa['id']}.", 'sucesso')
                return redirect(url_for('detalhe', identificador=pessoa['id']))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('formulario.html', funcionario=None)

    @app.route('/funcionarios/<int:identificador>/editar', methods=['GET', 'POST'])
    @exigir_login
    def editar(identificador):
        exigir_admin()
        pessoa = pessoa_autorizada(identificador)
        if request.method == 'POST':
            try:
                if request.form.get('confirmar') != 'sim':
                    raise ValueError('Confirme a alteração antes de salvar.')
                antes = pessoa['contrato'].copy()
                editar_campo(pessoa, g.dados, request.form, data_formulario)
                campo = request.form.get('campo')
                aviso = alerta_contrato(campo, antes, pessoa['contrato'])
                if aviso:
                    motivo = request.form.get('justificativa', '').strip()
                    if not motivo:
                        pessoa['contrato'] = antes
                        raise ValueError(aviso + ' Informe o motivo para salvar a alteração.')
                    registrar_alerta_contrato(pessoa, campo, aviso, motivo, g.usuario['usuario'])
                salvar()
                if aviso:
                    flash(aviso, 'erro')
                flash('Dado atualizado. Escalas já cadastradas mantêm sua configuração.', 'sucesso')
                return redirect(url_for('detalhe', identificador=identificador))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('editar.html', funcionario=pessoa)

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
                if g.perfil != 'administrador':
                    senha_atual = request.form.get('atual', '')
                    if not verificar_senha(senha_atual, pessoa['senha']):
                        raise ValueError('Senha atual incorreta.')
                pessoa['senha'] = nova_senha(request.form)
                salvar()
                if g.perfil == 'funcionario':
                    session.clear()
                    flash('Senha atualizada. Entre novamente.', 'sucesso')
                    return redirect(url_for('login'))
                flash('Senha atualizada.', 'sucesso')
                return redirect(url_for('detalhe', identificador=identificador))
            except ValueError as erro:
                flash(str(erro), 'erro')
        return render_template('senha.html', funcionario=pessoa)
