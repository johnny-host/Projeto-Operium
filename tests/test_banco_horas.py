"""Testes da apuração, dos prazos e do fluxo Flask com SQLite isolado."""
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import criar_app
from armazenamento import carregar_dados, dados_vazios, salvar_dados
from banco_horas import conferir_dia, estornar, lancar_dia, resumo_banco
from regras import definir_prazo_compensacao, vencimento_compensacao
from senhas import proteger_senha
from test_fase3 import escala_exemplo, funcionario_exemplo, regra_exemplo
from test_ponto import AGORA, dia_completo, marcar


SEGUNDA = date(2026, 10, 26)
TERCA = date(2026, 10, 27)
QUARTA = date(2026, 10, 28)


def preparar_ponto():
    funcionario = funcionario_exemplo()
    funcionario["escalas"] = [escala_exemplo()]
    dia_completo(funcionario, "26/10/2026", "08:00", "12:00", "13:00", "19:45")
    dia_completo(funcionario, "27/10/2026", "08:30", "12:00", "13:00", "17:00")
    return funcionario


class BancoHorasTest(TestCase):
    def setUp(self):
        self.funcionario = preparar_ponto()
        self.regras = [regra_exemplo()]

    def prazo(self, dias):
        definir_prazo_compensacao(self.regras[0], "dias", str(dias))

    def lancar(self, dia, credito=0, referencia=None):
        return lancar_dia(self.funcionario, dia, self.regras, credito, "gestor", AGORA, referencia)

    def test_apuracao_divide_credito_e_pagamento_e_compensa_debito(self):
        self.prazo(30)
        credito = self.lancar(SEGUNDA, 120)
        debito = self.lancar(TERCA)
        self.assertEqual((credito["credito_min"], credito["pagamento_min"], debito["debito_min"]), (120, 45, 30))
        self.assertEqual(credito["conferencia_id"], self.funcionario["ocorrencias"][0]["id"])
        self.assertEqual(credito["versao_regra"], 1)
        self.assertEqual(credito["vencimento"], "2026-11-25")
        resumo = resumo_banco(self.funcionario, AGORA.date())
        self.assertEqual((resumo["saldo"], resumo["compensado_min"], resumo["pagamento_min"]), (90, 30, 45))

    def test_prazo_inclui_vencimento_e_impede_compensacao_pos_vencimento(self):
        self.prazo(1)
        self.lancar(SEGUNDA, 120)
        self.lancar(TERCA)
        self.assertEqual(resumo_banco(self.funcionario, TERCA)["saldo"], 90)
        dia_completo(self.funcionario, "28/10/2026", "08:20", "12:00", "13:00", "17:00")
        self.lancar(QUARTA)
        resumo = resumo_banco(self.funcionario, QUARTA)
        self.assertEqual((resumo["saldo"], resumo["compensado_min"]), (-20, 30))
        self.assertEqual(resumo["vencidos"][0]["restante"], 90)

    def test_compensa_primeiro_credito_que_vai_vencer(self):
        anterior, posterior = self.regras[0].copy(), self.regras[0].copy()
        anterior["fim"] = "26/10/2026"
        posterior.update(inicio="27/10/2026", versao=2)
        definir_prazo_compensacao(anterior, "dias", "30")
        definir_prazo_compensacao(posterior, "dias", "7")
        self.regras = [anterior, posterior]
        dia_completo(self.funcionario, "28/10/2026", "08:00", "12:00", "13:00", "19:00")
        dia_completo(self.funcionario, "29/10/2026", "08:20", "12:00", "13:00", "17:00")
        self.lancar(SEGUNDA, 120)
        self.lancar(TERCA)  # Compensa 30 do primeiro crédito.
        self.lancar(QUARTA, 120)
        self.lancar(QUARTA + timedelta(days=1))
        resumo = resumo_banco(self.funcionario, date(2026, 11, 1))
        self.assertEqual([lote["restante"] for lote in resumo["abertos"]], [100, 90])

    def test_sem_prazo_so_permite_encaminhar_excedente_para_pagamento(self):
        for dia, credito in [(SEGUNDA, 90), (TERCA, 0)]:
            with self.assertRaisesRegex(ValueError, "prazo de compensação"):
                self.lancar(dia, credito)
        registro = self.lancar(SEGUNDA)
        self.assertEqual(registro["pagamento_min"], 165)
        self.assertIsNone(registro["vencimento"])

    def test_bloqueia_dia_pendente_sem_diferenca_e_previa_desatualizada(self):
        self.prazo(30)
        with self.assertRaisesRegex(ValueError, "dia encerrado"):
            self.lancar(AGORA.date())
        with self.assertRaisesRegex(ValueError, "apuração concluída"):
            self.lancar(QUARTA)  # Ausência ainda sem classificação.
        marcar(self.funcionario, ("28/10/2026", "08:00", "entrada"))
        with self.assertRaisesRegex(ValueError, "apuração concluída"):
            self.lancar(QUARTA)
        with self.assertRaisesRegex(ValueError, "apuração mudou"):
            self.lancar(SEGUNDA, 120, referencia="valor desatualizado")
        with self.assertRaisesRegex(ValueError, "minutos do excedente"):
            self.lancar(SEGUNDA, 166)
        quinta = QUARTA + timedelta(days=1)
        dia_completo(self.funcionario, "29/10/2026", "08:02", "12:00", "13:00", "17:00")
        with self.assertRaisesRegex(ValueError, "não tem minutos"):
            self.lancar(quinta)
        self.assertFalse(self.funcionario.get("banco_horas"))

    def test_estorno_preserva_historico_e_libera_novo_lancamento(self):
        self.prazo(30)
        original = self.lancar(SEGUNDA, 120)
        with self.assertRaisesRegex(ValueError, "Já existe um lançamento"):
            self.lancar(SEGUNDA, 120)
        with self.assertRaises(ValueError):
            estornar(self.funcionario, original["id"], " ", "gestor")
        estornar(self.funcionario, original["id"], "Destino corrigido", "gestor")
        with self.assertRaisesRegex(ValueError, "já foi estornado"):
            estornar(self.funcionario, original["id"], "Outra tentativa", "gestor")
        novo = self.lancar(SEGUNDA)
        self.assertEqual([item["origem"] for item in self.funcionario["banco_horas"]], ["ponto", "estorno", "ponto"])
        resumo = resumo_banco(self.funcionario, AGORA.date())
        self.assertEqual((resumo["saldo"], resumo["pagamento_min"]), (0, novo["pagamento_min"]))

    def test_prazo_por_mes_de_calendario_e_fim_do_mes(self):
        inicio = date(2027, 8, 31)
        self.assertEqual(vencimento_compensacao(inicio, {"unidade": "meses", "quantidade": 6}), date(2028, 2, 29))
        definir_prazo_compensacao(self.regras[0], "fim_mes", "")
        apuracao = conferir_dia(self.funcionario, SEGUNDA, self.regras, AGORA)
        self.assertEqual(apuracao["vencimento"], "2026-10-31")
        for unidade, quantidade in [("meses", "0"), ("dias", "2.5"), ("horas", "5"), ("meses", "99999999")]:
            with self.assertRaises(ValueError):
                definir_prazo_compensacao(self.regras[0], unidade, quantidade)


class BancoHorasWebTest(TestCase):
    def setUp(self):
        pasta = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(pasta.cleanup)
        self.banco = Path(pasta.name) / "teste.db"
        dados = dados_vazios()
        funcionario = preparar_ponto()
        senha = proteger_senha("senha12345")
        funcionario["senha"] = senha
        dados["funcionarios"] = [funcionario]
        dados["admins"] = [{"usuario": "gestor", "senha": senha}]
        dados["regras"] = [regra_exemplo()]
        salvar_dados(dados, self.banco)
        self.client = criar_app(self.banco, {"TESTING": True, "SECRET_KEY": "teste"}).test_client()
        self.url = "/funcionarios/1/banco-horas"
        relogio = patch("rotas_ponto.datetime", wraps=datetime)
        relogio.start().now.return_value = AGORA
        self.addCleanup(relogio.stop)

    def post(self, url, dados):
        self.client.get("/login")
        with self.client.session_transaction() as sessao:
            csrf = sessao["csrf"]
        return self.client.post(url, data={**dados, "csrf": csrf}, follow_redirects=True)

    def login(self, perfil, identificador):
        return self.post("/login", {"perfil": perfil, "identificador": identificador, "senha": "senha12345"})

    def formulario_lancamento(self, dia, credito=0):
        pagina = self.client.get(self.url, query_string={"dia": dia.isoformat()})
        referencia = re.search(r'name="referencia" value="([^"]+)"', pagina.get_data(as_text=True))
        self.assertIsNotNone(referencia)
        return {"acao": "lancar", "dia": dia.isoformat(), "minutos_credito": credito, "referencia": referencia[1]}

    def test_fluxo_com_banco_anterior_reabertura_estorno_e_permissoes(self):
        with closing(sqlite3.connect(self.banco)) as conexao:
            conexao.execute("DROP TABLE banco_horas")
        self.assertIn(b"Banco de horas", self.login("administrador", "gestor").data)
        self.assertIn(self.url.encode(), self.client.get("/funcionarios?acao=18").data)
        self.assertIn(b"Nenhum saldo", self.client.get(self.url).data)
        regra = {"versao": 1, "prazo_unidade": "meses", "prazo_quantidade": 12}
        self.assertIn(b"12 meses", self.post("/gestao/11", regra).data)
        self.assertIn(b"outra vig", self.post("/gestao/11", {**regra, "prazo_quantidade": 1}).data)
        formulario = self.formulario_lancamento(SEGUNDA, 120)
        self.assertIn("Alteração registrada".encode(), self.post(self.url, formulario).data)
        self.assertIn("Já existe".encode(), self.post(self.url, formulario).data)
        pagina = self.post(self.url, self.formulario_lancamento(TERCA))
        self.assertIn(b"01h30", pagina.data)
        self.assertIn(b"00h45", pagina.data)

        salvo = carregar_dados(self.banco)
        funcionario = salvo["funcionarios"][0]
        credito, debito = funcionario["banco_horas"]
        self.assertEqual(salvo["regras"][0]["prazo_compensacao"]["quantidade"], 12)
        self.assertEqual(credito["vencimento"], "2027-10-26")
        self.assertEqual(debito["debito_min"], 30)
        with closing(sqlite3.connect(self.banco)) as conexao:
            with self.assertRaises(sqlite3.IntegrityError):
                conexao.execute("UPDATE banco_horas SET credito_min = 0 WHERE id = ?", (credito["id"],))
            with self.assertRaises(sqlite3.IntegrityError):
                conexao.execute("DELETE FROM banco_horas WHERE id = ?", (credito["id"],))

        self.post("/sair", {})
        self.assertIn(b"Meu banco de horas", self.login("funcionario", "1").data)
        pagina = self.client.get(self.url)
        self.assertIn(b"01h30", pagina.data)
        self.assertNotIn(b"Confirmar estorno", pagina.data)
        self.assertEqual(self.post(self.url, formulario).status_code, 403)
        self.assertEqual(self.client.get("/funcionarios/2/banco-horas").status_code, 403)

        self.post("/sair", {})
        self.login("administrador", "gestor")
        pagina = self.post(self.url, {
            "acao": "estornar", "lancamento": credito["id"], "dia": SEGUNDA.isoformat(), "motivo": "Destino corrigido",
        })
        self.assertIn(b"Destino corrigido", pagina.data)
        self.assertIn(b"-00h30", pagina.data)
        reaberto = carregar_dados(self.banco)["funcionarios"][0]
        self.assertEqual(reaberto["banco_horas"][:2], [credito, debito])
        self.assertEqual(reaberto["banco_horas"][2]["estorna_id"], credito["id"])

    def test_cadastra_regra_nova_com_prazo_em_dias(self):
        self.login("administrador", "gestor")
        regra = {**regra_exemplo(), "inicio": "2026-11-01", "fim": "2026-12-31",
                 "prazo_unidade": "dias", "prazo_quantidade": 30, "confirmar": "sim"}
        self.post("/gestao/10", regra)
        self.assertIn(b"30 dias corridos", self.client.get("/gestao/11").data)
        self.assertEqual(carregar_dados(self.banco)["regras"][1]["prazo_compensacao"],
                         {"unidade": "dias", "quantidade": 30})
