"""Preparo das requisições e permissões compartilhadas pelas rotas."""
from functools import wraps
from secrets import compare_digest, token_hex

from flask import abort, current_app, g, redirect, request, session, url_for

from administrador import buscar_admin
from armazenamento import carregar_dados, salvar_dados
from funcionarios import buscar_funcionario


def preparar_requisicao():
    session.setdefault('csrf', token_hex(24))
    if request.method == 'POST':
        token = request.form.get('csrf', '')
        if not compare_digest(token, session['csrf']):
            abort(400, 'Formulário expirado. Atualize a página e tente novamente.')
    g.dados = carregar_dados(current_app.config['BANCO'])
    g.usuario = None
    g.perfil = session.get('perfil')
    identificador = session.get('identificador', '')
    if g.perfil == 'administrador':
        g.usuario = buscar_admin(g.dados['admins'], identificador)
    elif g.perfil == 'funcionario':
        funcionario = buscar_funcionario(g.dados['funcionarios'], identificador)
        if funcionario and funcionario['status'] == 'ativo':
            g.usuario = funcionario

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
    salvar_dados(g.dados, current_app.config['BANCO'])

def pessoa_autorizada(identificador):
    if g.perfil != 'administrador' and g.usuario['id'] != identificador:
        abort(403)
    pessoa = buscar_funcionario(g.dados['funcionarios'], identificador)
    if not pessoa:
        abort(404)
    return pessoa
