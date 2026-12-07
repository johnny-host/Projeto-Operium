"""Preparo das requisições e permissões compartilhadas pelas rotas."""
from functools import wraps
from hmac import digest
from json import dumps
from secrets import compare_digest, token_hex

from flask import abort, current_app, g, redirect, request, session, url_for

from administrador import buscar_admin
from armazenamento import carregar_dados, salvar_dados
from funcionarios import buscar_funcionario


def versao_da_senha(credencial):
    chave = current_app.secret_key
    if isinstance(chave, str):
        chave = chave.encode()
    conteudo = dumps(credencial, sort_keys=True).encode()
    return digest(chave, b'operium:senha:' + conteudo, 'sha256').hex()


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

    if g.perfil:
        credencial = g.usuario.get('senha') if g.usuario else None
        versao = session.get('versao_senha')
        if (
            not credencial or not isinstance(versao, str) or not versao.isascii()
            or not compare_digest(versao, versao_da_senha(credencial))
        ):
            session.clear()
            session['csrf'] = token_hex(24)
            g.usuario = None
            g.perfil = None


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
