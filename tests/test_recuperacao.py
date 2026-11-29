from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from armazenamento import dados_vazios, salvar_dados, carregar_dados
from senhas import proteger_senha, verificar_senha
from recuperar_acesso import recuperar_acesso


class RecuperacaoTest(TestCase):
    def test_altera_apenas_conta_escolhida_com_backup(self):
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / 'teste.db'
            dados = dados_vazios()
            dados['admins'] = [{'usuario': nome, 'senha': proteger_senha('antiga123')} for nome in ['Ana', 'Bia']]
            salvar_dados(dados, arquivo)
            with patch('builtins.input', side_effect=['1', 's']), patch('senhas.getpass', side_effect=['nova12345', 'nova12345']), redirect_stdout(StringIO()):
                recuperar_acesso(arquivo)
            novos = carregar_dados(arquivo)
            self.assertTrue(verificar_senha('nova12345', novos['admins'][0]['senha']))
            self.assertFalse(verificar_senha('antiga123', novos['admins'][0]['senha']))
            self.assertEqual(novos['admins'][1], dados['admins'][1])
            self.assertEqual(carregar_dados(arquivo.with_suffix('.recuperacao.bak')), dados)

    def test_cancelamento_preserva_senha(self):
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / 'teste.db'
            dados = dados_vazios()
            dados['admins'] = [{'usuario': 'Ana', 'senha': proteger_senha('antiga123')}]
            salvar_dados(dados, arquivo)
            with patch('builtins.input', side_effect=['1','n']), patch('senhas.getpass', side_effect=['nova12345','nova12345']), redirect_stdout(StringIO()):
                recuperar_acesso(arquivo)
            self.assertEqual(carregar_dados(arquivo), dados)
