"""Rotas de remuneração e histórico de prévias."""
from datetime import datetime
from hashlib import sha256
import json

from flask import abort, flash, g, redirect, render_template, request, url_for

from direitos import MOTIVOS
from ponto_dados import identificar
from web_acesso import exigir_admin, exigir_login, pessoa_autorizada, salvar
from web_folha import TIPOS_DOCUMENTO, simular


def guardar_previa(pessoa, tipo, periodo, serializado, assinatura):
    if request.form.get('assinatura') != assinatura:
        raise ValueError('Os dados da prévia mudaram. Confira o cálculo atualizado e salve novamente.')

    documentos = pessoa.get('documentos_trabalhistas', [])
    anterior = next(
        (doc for doc in reversed(documentos) if doc['tipo'] == tipo and doc['periodo'] == periodo),
        None,
    )
    if anterior and anterior['assinatura'] == assinatura:
        return anterior['id']

    entradas = {
        chave: valor for chave, valor in request.form.items()
        if chave not in ('csrf', 'acao', 'assinatura')
    }
    novo = identificar({
        'tipo': tipo,
        'periodo': periodo,
        'assinatura': assinatura,
        'resultado': json.loads(serializado),
        'entradas': entradas,
    }, g.usuario['usuario'])
    pessoa.setdefault('documentos_trabalhistas', []).append(novo)
    salvar()
    flash('Prévia guardada no histórico do funcionário.', 'sucesso')
    return novo['id']


def registrar_rotas_folha(app):
    @app.route('/funcionarios/<int:identificador>/folha', methods=['GET', 'POST'])
    @exigir_login
    def folha(identificador):
        pessoa = pessoa_autorizada(identificador)
        documentos = pessoa.get('documentos_trabalhistas', [])
        tipo = request.args.get('tipo', 'folha')
        if tipo not in TIPOS_DOCUMENTO:
            abort(404)
        resultado = None
        assinatura = None
        registro = None
        referencia = request.args.get('registro')
        if referencia:
            registro = next(
                (doc for doc in documentos if doc['id'] == referencia and doc['tipo'] in TIPOS_DOCUMENTO),
                None,
            )
            if registro is None:
                abort(404)
            tipo, resultado = registro['tipo'], registro['resultado']

        agora = datetime.now()
        if request.method == 'POST':
            exigir_admin()
            try:
                periodo, resultado = simular(tipo, pessoa, g.dados['regras'], request.form, agora)
                serializado = json.dumps(resultado, default=str, sort_keys=True, ensure_ascii=False)
                assinatura = sha256(f'{tipo}|{periodo}|{serializado}'.encode()).hexdigest()
                if request.form.get('acao') == 'salvar':
                    registro_id = guardar_previa(pessoa, tipo, periodo, serializado, assinatura)
                    return redirect(url_for('folha', identificador=identificador, registro=registro_id))
            except (ValueError, OverflowError, ArithmeticError) as erro:
                flash(str(erro), 'erro')
        return render_template(
            'folha.html', funcionario=pessoa, tipo=tipo, tipos=TIPOS_DOCUMENTO, motivos=MOTIVOS,
            documentos=documentos, registro=registro, resultado=resultado, assinatura=assinatura, hoje=agora.date(),
        )
