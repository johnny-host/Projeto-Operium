"""Controles de tentativa e de sessão no login web com SQLite temporário."""
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import criar_app
from armazenamento import conectar, dados_vazios, salvar_dados
from recuperar_acesso import recuperar_acesso
from senhas import proteger_senha
from test_fase3 import funcionario_exemplo


class SegurancaLoginTest(TestCase):
    senha_inicial = 'senha-de-teste'
    senha_nova = 'senha-nova-teste'

    @classmethod
    def setUpClass(cls):
        cls.credencial = proteger_senha(cls.senha_inicial)

    def setUp(self):
        pasta = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(pasta.cleanup)
        self.banco = Path(pasta.name) / 'operium.db'
        dados = dados_vazios()
        dados['admins'] = [{'usuario': 'Gestor', 'senha': self.credencial}]
        dados['funcionarios'] = [{**funcionario_exemplo(), 'senha': self.credencial}]
        salvar_dados(dados, self.banco)
        self.app = self.criar_app()

    def criar_app(self):
        return criar_app(self.banco, {'TESTING': True, 'SECRET_KEY': 'chave-ficticia'})

    def form(self, cliente, url, dados):
        cliente.get('/login')
        with cliente.session_transaction() as sessao:
            csrf = sessao['csrf']
        return cliente.post(url, data={**dados, 'csrf': csrf})

    def login(self, cliente, perfil='administrador', identificador='Gestor', senha=None):
        return self.form(cliente, '/login', {
            'perfil': perfil,
            'identificador': identificador,
            'senha': self.senha_inicial if senha is None else senha,
        })

    def logar_funcionario(self, cliente, senha=None):
        return self.login(cliente, 'funcionario', '1', senha)

    def test_quinta_falha_bloqueia_conta_e_expira_entre_clientes(self):
        # Reabre também um banco que ainda não tinha a tabela de tentativas.
        with closing(conectar(self.banco)) as conexao, conexao:
            conexao.execute('DROP TABLE tentativas_login')
        cliente = self.app.test_client()
        with patch('tentativas_login.time', return_value=1000) as relogio:
            for _ in range(4):
                resposta = self.login(cliente, senha='incorreta')
                self.assertEqual(resposta.status_code, 200)
                self.assertIn('Credenciais inválidas'.encode(), resposta.data)

            resposta = self.login(cliente, identificador=' gESTOR ', senha='incorreta')
            self.assertEqual(resposta.status_code, 429)
            self.assertEqual(resposta.headers['Retry-After'], '300')

            outro = self.criar_app().test_client()
            resposta = self.login(outro)
            self.assertEqual(resposta.status_code, 429)
            self.assertEqual(outro.get('/').location, '/login')
            self.assertEqual(self.logar_funcionario(outro).location, '/')

            relogio.return_value = 1299
            self.assertEqual(self.login(cliente).headers['Retry-After'], '1')
            relogio.return_value = 1300
            self.assertEqual(self.login(cliente).location, '/')
            self.assertEqual(cliente.get('/').status_code, 200)

    def test_entrada_correta_limpa_o_contador_de_falhas(self):
        cliente = self.app.test_client()
        with patch('tentativas_login.time', return_value=1000):
            self.assertEqual(self.login(cliente, senha='incorreta').status_code, 200)
            self.assertEqual(self.login(cliente).location, '/')
            self.form(cliente, '/sair', {})
            for _ in range(4):
                self.assertEqual(self.login(cliente, senha='incorreta').status_code, 200)
            self.assertEqual(self.login(cliente, senha='incorreta').status_code, 429)

    def test_sessao_anterior_a_mudanca_pede_novo_login(self):
        cliente = self.app.test_client()
        with cliente.session_transaction() as sessao:
            sessao['perfil'] = 'administrador'
            sessao['identificador'] = 'Gestor'
        self.assertEqual(cliente.get('/funcionarios').location, '/login')
        with cliente.session_transaction() as sessao:
            self.assertNotIn('perfil', sessao)
        self.assertEqual(self.login(cliente).location, '/')

    def test_troca_pelo_funcionario_encerra_as_duas_sessoes(self):
        atual = self.app.test_client()
        outra = self.app.test_client()
        for cliente in (atual, outra):
            self.assertEqual(self.logar_funcionario(cliente).location, '/')
            self.assertEqual(cliente.get('/funcionarios/1').status_code, 200)
        resposta = self.form(atual, '/funcionarios/1/senha', {
            'atual': self.senha_inicial, 'senha': self.senha_nova, 'confirmacao': self.senha_nova,
        })
        self.assertEqual(resposta.location, '/login')
        for cliente in (atual, outra):
            self.assertEqual(cliente.get('/funcionarios/1').location, '/login')
        self.assertEqual(self.logar_funcionario(outra).status_code, 200)
        self.assertEqual(self.logar_funcionario(outra, self.senha_nova).location, '/')

    def test_redefinicao_afeta_so_a_conta_cuja_senha_mudou(self):
        admin = self.app.test_client()
        funcionario = self.app.test_client()
        self.assertEqual(self.login(admin).location, '/')
        self.assertEqual(self.logar_funcionario(funcionario).location, '/')
        resposta = self.form(admin, '/funcionarios/1/senha', {
            'senha': self.senha_nova, 'confirmacao': self.senha_nova,
        })
        self.assertEqual(resposta.location, '/funcionarios/1')
        self.assertEqual(funcionario.get('/funcionarios/1').location, '/login')
        self.assertEqual(admin.get('/funcionarios').status_code, 200)

        nova_credencial = proteger_senha(self.senha_nova)
        with (
            patch('builtins.input', return_value='1'),
            patch('recuperar_acesso.solicitar_senha', return_value=nova_credencial),
            patch('recuperar_acesso.confirmar', return_value=True),
            redirect_stdout(StringIO()),
        ):
            recuperar_acesso(self.banco)
        self.assertEqual(admin.get('/funcionarios').location, '/login')
        self.assertEqual(self.login(admin, senha=self.senha_nova).location, '/')
