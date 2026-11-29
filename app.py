"""Configuração e inicialização do Flask do Operium."""
from argparse import ArgumentParser
from os import environ
from secrets import token_hex
import sqlite3

from flask import Flask, render_template

from armazenamento import ARQUIVO
from jornada import formatar_minutos
from ponto import ROTULOS
from regras import ESCALAS_COM_DIVISOR, UNIDADES_PRAZO, descrever_divisor, descrever_prazo_compensacao
from rotas_cadastro import registrar_rotas_cadastro
from rotas_folha import registrar_rotas_folha
from rotas_gestao import registrar_rotas_gestao
from rotas_ponto import registrar_rotas_ponto
from web_acesso import preparar_requisicao


def criar_app(banco=ARQUIVO, configuracao=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=token_hex(32),
        BANCO=banco,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if configuracao:
        app.config.update(configuracao)
    app.jinja_env.globals.update(
        formatar_minutos=formatar_minutos,
        rotulos=ROTULOS,
        unidades_prazo=UNIDADES_PRAZO,
        descrever_prazo=descrever_prazo_compensacao,
        escalas_com_divisor=ESCALAS_COM_DIVISOR,
        descrever_divisor=descrever_divisor,
    )

    app.before_request(preparar_requisicao)
    registrar_rotas_cadastro(app)
    registrar_rotas_gestao(app)
    registrar_rotas_ponto(app)
    registrar_rotas_folha(app)

    @app.errorhandler(ValueError)
    @app.errorhandler(sqlite3.Error)
    def erro_banco(erro):
        app.logger.error('Erro SQLite: %s', erro)
        mensagem = 'Não foi possível acessar ou salvar o banco. Confira o arquivo e tente novamente.'
        return render_template('erro.html', mensagem=mensagem), 500

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(400)
    def erro_pagina(erro):
        return render_template('erro.html', mensagem=erro.description), erro.code

    return app


if __name__ == '__main__':
    parser = ArgumentParser(description='Servidor local do Operium')
    parser.add_argument('--recarregar', action='store_true', help='Recarrega o app quando arquivos do projeto mudam.')
    opcoes = parser.parse_args()
    configuracao = {}
    if opcoes.recarregar:
        # O processo reiniciado pelo Flask reutiliza a chave da sessão.
        chave = environ.setdefault('OPERIUM_CHAVE_SESSAO_RECARREGAMENTO', token_hex(32))
        configuracao.update(SECRET_KEY=chave, TEMPLATES_AUTO_RELOAD=True)
    criar_app(configuracao=configuracao).run(
        host='127.0.0.1', port=5000, threaded=False,
        debug=False, use_debugger=False, use_reloader=opcoes.recarregar,
    )
