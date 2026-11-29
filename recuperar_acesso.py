"""Recuperação local pelo responsável pelo computador/banco do Operium."""
from contextlib import closing
from pathlib import Path
import sqlite3
from armazenamento import ARQUIVO, conectar, conferir_banco, json_texto
from senhas import solicitar_senha
from validacoes import confirmar


def recuperar_acesso(caminho=ARQUIVO):
    caminho = Path(caminho)
    if not caminho.exists():
        print("Banco não encontrado. Execute o Operium para cadastrar o primeiro administrador.")
        return
    print("Feche as outras janelas do Operium antes de continuar.")
    with closing(conectar(caminho)) as conexao:
        conferir_banco(conexao)
        usuarios = conexao.execute("SELECT usuario FROM administradores ORDER BY usuario").fetchall()
        if not usuarios:
            print("Nenhum administrador cadastrado.")
            return
        for numero, usuario in enumerate(usuarios, 1):
            print(f"{numero} - {usuario['usuario']}")
        escolha = input("Número do administrador (0 para cancelar): ").strip()
        if escolha == "0":
            return
        opcoes = {str(i): usuario['usuario'] for i, usuario in enumerate(usuarios, 1)}
        if escolha not in opcoes:
            print("Opção inválida. Nenhuma senha foi alterada.")
            return
        usuario = opcoes[escolha]
        senha = solicitar_senha()
        if not confirmar(f"Redefinir a senha de {usuario}?"):
            print("Recuperação cancelada.")
            return
        with closing(sqlite3.connect(caminho.with_suffix('.recuperacao.bak'))) as backup:
            conexao.backup(backup)
        with conexao:
            conexao.execute("UPDATE administradores SET senha = ? WHERE usuario = ?", (json_texto(senha), usuario))
        print(f"Senha redefinida! Entre no Operium com o usuário: {usuario}")


if __name__ == '__main__':
    try:
        recuperar_acesso()
    except (EOFError, KeyboardInterrupt):
        print("\nRecuperação interrompida.")
    except (OSError, ValueError, sqlite3.Error) as erro:
        print(f"Não foi possível redefinir a senha: {erro}")
