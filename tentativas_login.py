"""Limite de tentativas no login web, compartilhado entre sessões."""
from contextlib import closing
from hashlib import sha256
from time import time

from armazenamento import ESQUEMA, conectar
from senhas import verificar_senha


LIMITE_TENTATIVAS = 5
BLOQUEIO_SEGUNDOS = 5 * 60


def tentar_login(banco, perfil, identificador, senha, credencial):
    chave = sha256(f'{perfil}:{identificador.strip().lower()}'.encode()).hexdigest()
    with closing(conectar(banco)) as conexao:
        # Um banco criado antes deste controle recebe a tabela no primeiro login.
        if not conexao.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tentativas_login'",
        ).fetchone():
            conexao.executescript(ESQUEMA.read_text(encoding='utf-8-sig'))

        with conexao:
            # Serializa a conferência e a atualização do contador.
            conexao.execute('BEGIN IMMEDIATE')
            agora = int(time())
            conexao.execute('DELETE FROM tentativas_login WHERE expira_em <= ?', (agora,))
            registro = conexao.execute(
                'SELECT erros, expira_em FROM tentativas_login WHERE chave = ?', (chave,),
            ).fetchone()
            erros = registro['erros'] if registro else 0
            if erros >= LIMITE_TENTATIVAS:
                return False, registro['expira_em'] - agora

            if credencial and verificar_senha(senha, credencial):
                conexao.execute('DELETE FROM tentativas_login WHERE chave = ?', (chave,))
                return True, 0

            erros += 1
            conexao.execute(
                'INSERT INTO tentativas_login (chave, erros, expira_em) VALUES (?, ?, ?) '
                'ON CONFLICT(chave) DO UPDATE SET erros=excluded.erros, expira_em=excluded.expira_em',
                (chave, erros, agora + BLOQUEIO_SEGUNDOS),
            )
            return False, BLOQUEIO_SEGUNDOS if erros >= LIMITE_TENTATIVAS else 0
