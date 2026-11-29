"""Casos de cálculo e integração da folha e direitos com Flask e SQLite."""
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import criar_app
from armazenamento import carregar_dados, dados_vazios, salvar_dados
from banco_horas import lancar_dia
from direitos import avos_decimo, decimo_terceiro, dias_ferias, ferias, rescisao
from encargos import inss, irrf, totalizar
from folha import calcular_folha, divisor_aplicavel, divisor_com_origem, minutos_noturnos, valor_extras
from jornada_alertas import alertas_jornada, limite_semanal
from ponto import apurar_periodo
from regras import definir_prazo_compensacao
from senhas import proteger_senha
from test_banco_horas import preparar_ponto
from test_ponto import AGORA, marcar, regra_exemplo


class FolhaCalculoTest(TestCase):
    def test_inss_progressivo_teto_e_fgts_sem_desconto(self):
        self.assertEqual(inss(D("1621"), 2026), D("121.57"))
        self.assertEqual(inss(D("2902.84"), 2026), D("236.93"))
        self.assertEqual(inss(D("8475.55"), 2026), D("988.07"))
        self.assertEqual(inss(D("20000"), 2026), D("988.07"))
        with self.assertRaisesRegex(ValueError, "tabela oficial"):
            inss(D("1621"), 2027)
        r = totalizar([("salario", D("2000")), ("decimo", D("2000")), ("falta", D("100"))], 2026, "clt")
        self.assertEqual(r["inss"], inss(D("1900"), 2026) + inss(D("2000"), 2026))
        self.assertEqual(r["fgts"], D("312.00"))
        self.assertEqual(r["liquido"], D("3900") - r["inss"])
        aprendiz = totalizar([("salario", D("2000"))], 2026, "aprendiz")
        self.assertEqual(aprendiz["fgts"], D("40.00"))
        self.assertEqual(irrf(D("5000"), inss(D("5000"), 2026), 2026), D("0.00"))

    def test_divisor_e_transicao_preservam_a_regra_favoravel(self):
        contrato = {"carga": 44, "jornada": "5x2"}
        self.assertEqual(divisor_aplicavel(contrato, None, None, date(2026, 12, 15)), 220)
        self.assertEqual(divisor_aplicavel(contrato, None, None, date(2026, 12, 16)), 210)
        self.assertEqual(divisor_aplicavel(contrato, None, None, date(2027, 12, 16)), 200)
        self.assertEqual(divisor_aplicavel(contrato, None, {"divisor": 180}, date(2026, 12, 16)), 180)
        self.assertEqual(limite_semanal(date(2027, 12, 15)), 42)

    def test_divisor_especifico_atinge_somente_as_escalas_configuradas(self):
        dia = date(2026, 11, 25)
        regra = {"divisores_por_escala": {"12x36": 220, "6x1": 216}}
        cinco = {"carga": 40, "jornada": "5x2"}
        seis = {"carga": 44, "jornada": "6x1"}
        plantao = {"carga": 42, "jornada": "12x36"}
        self.assertEqual(divisor_com_origem(cinco, None, regra, dia), (200, "Carga semanal"))
        self.assertEqual(divisor_com_origem(seis, None, regra, dia), (216, "Regra da escala 6x1"))
        self.assertEqual(divisor_com_origem(plantao, None, regra, dia), (220, "Regra da escala 12x36"))
        self.assertIsNone(divisor_aplicavel(plantao, None, {"divisores_por_escala": {}}, dia))
        self.assertEqual(divisor_aplicavel(plantao, None, {"divisor": 220}, dia), 220)
        self.assertEqual(divisor_aplicavel(seis, None, regra, date(2026, 12, 16)), 210)

    def test_noite_atravessa_meia_noite_e_desconta_intervalo(self):
        turno = {"entrada": datetime(2026, 10, 1, 22), "saida": datetime(2026, 10, 2, 6),
                 "pausa_inicio": datetime(2026, 10, 2, 1), "pausa_fim": datetime(2026, 10, 2, 2),
                 "ocorrencias": []}
        self.assertEqual(minutos_noturnos(turno), 420)
        self.assertEqual(minutos_noturnos(turno, prorroga=False), 360)
        adicional_separado = D("10") * D("0.20")
        extra = valor_extras(D("10"), 0, D("52.5"), D("0.50"), D("0.20"))
        self.assertEqual(extra + adicional_separado, D("18.00"))
        self.assertEqual(valor_extras(D("10"), 60, 0, D("1"), D("0.20")), D("20"))

    def test_integracao_somente_minutos_destinados_a_pagamento(self):
        f = preparar_ponto()
        regra = regra_exemplo()
        definir_prazo_compensacao(regra, "dias", "30")
        regras = [regra]
        lancar_dia(f, date(2026, 10, 26), regras, 120, "gestor", AGORA)
        lancar_dia(f, date(2026, 10, 27), regras, 0, "gestor", AGORA)
        r = calcular_folha(f, regras, "2026-10", agora=AGORA)
        self.assertEqual((r["extra_min"], r["credito_min"], r["debito_min"], r["saldo_banco"]), (45, 120, 30, 90))
        valores = {item["nome"]: item["valor"] for item in r["linhas"]}
        self.assertEqual(valores["Horas extras para pagamento"], D("11.25"))
        self.assertFalse(any("Atrasos" in nome for nome in valores))

        del regra["divisor"]
        regra["divisores_por_escala"] = {"5x2": 180, "12x36": 220}
        novo = calcular_folha(f, regras, "2026-10", agora=AGORA)
        linha = novo["dias"][0]
        self.assertEqual((linha["divisor"], linha["origem_divisor"]), (180, "Regra da escala 5x2"))

    def test_horista_com_dsr_confirmado_e_sem_salario_mensal(self):
        f = preparar_ponto()
        r = calcular_folha(f, [regra_exemplo()], "2026-10",
                           {"horista": True, "hora_horista": "10", "dsr": "50"}, AGORA)
        linhas = {item["nome"]: item["valor"] for item in r["linhas"]}
        self.assertEqual(linhas["Horas normais (horista)"], D("155"))
        self.assertEqual(linhas["Descanso semanal e feriados (horista)"], D("50"))
        self.assertNotIn("Salário-base", linhas)
        self.assertIsNone(r["dias"][0]["divisor"])

    def test_alerta_sem_descanso_excesso_e_reducao_na_conferencia(self):
        f = preparar_ponto()
        f["marcacoes"] = []
        for i in range(7):
            dia = (date(2026, 10, 26) + timedelta(days=i)).strftime("%d/%m/%Y")
            marcar(f, (dia, "08:00", "entrada"), (dia, "20:00", "saida"))
        f["ocorrencias"] = [
            {"data": "26/10/2026", "trabalhado_min": 720, "debito_min": 0},
            {"data": "26/10/2026", "trabalhado_min": 650, "debito_min": 10},
        ]
        regras = [regra_exemplo()]
        dias = apurar_periodo(f, "26/10/2026", "01/11/2026", regras, AGORA)["dias"]
        avisos = " ".join(alertas_jornada(f, dias, regras))
        for aviso in ("Excedente acima", "Intervalo registrado abaixo", "Sete dias seguidos",
                      "acima da referência normal", "reduziu as horas"):
            self.assertIn(aviso, avisos)


class DireitosTest(TestCase):
    def setUp(self):
        self.f = preparar_ponto()
        self.f["contrato"]["data_admissao"] = "01/01/2024"

    def test_ferias_faltas_abono_e_dobra(self):
        self.assertEqual([dias_ferias(n) for n in (5, 6, 15, 24, 33)], [30, 24, 18, 12, 0])
        r = ferias(self.f, date(2026, 10, 1), 0, 6, inicio_gozo=date(2026, 10, 5), abono=8)
        self.assertEqual(r["dias_direito"], 24)
        self.assertEqual(r["fim_aquisitivo"], date(2024, 12, 31))
        self.assertEqual(r["fim_concessivo"], date(2025, 12, 31))
        self.assertEqual(r["pagamento_ate"], date(2026, 10, 3))
        linhas = {item["nome"]: item for item in r["linhas"]}
        self.assertFalse(linhas["Abono pecuniário e terço correspondente"]["fgts"])
        self.assertEqual(linhas["Dobra indenizatória de férias e terço"]["valor"], D("1422.22"))
        with self.assertRaisesRegex(ValueError, "um terço"):
            ferias(self.f, date(2026, 10, 1), 0, 6, abono=9)

    def test_decimo_avos_parcelas_e_variaveis(self):
        self.assertEqual(avos_decimo(date(2026, 10, 17), date(2026, 12, 31)), 3)
        self.assertEqual(avos_decimo(date(2026, 10, 18), date(2026, 12, 31)), 2)
        primeira = decimo_terceiro(self.f, 2026, "primeira")
        self.assertEqual((primeira["bruto"], primeira["inss"], primeira["fgts"]), (D("1000"), D("0"), D("80")))
        segunda = decimo_terceiro(self.f, 2026, "segunda", D("330"), D("1000"))
        self.assertEqual(segunda["bruto"], D("2030.00"))
        self.assertEqual(segunda["fgts"], D("82.40"))
        ajuste = decimo_terceiro(self.f, 2026, "ajuste", D("480"), D("1000"), variavel_anterior=D("330"))
        self.assertEqual(ajuste["diferenca_ajuste"], D("10"))

    def test_rescisao_modalidades_aviso_multa_e_termo(self):
        data = date(2026, 10, 20)
        sem = rescisao(self.f, [], data, "sem_justa_causa", 20, aviso="indenizado", base_fgts=D("10000"))
        self.assertEqual((sem["aviso_dias"], sem["multa_fgts"], sem["avos"]), (36, D("4000"), 11))
        misto = rescisao(self.f, [], data, "sem_justa_causa", 20, aviso="misto")
        self.assertEqual(misto["aviso_dias_indenizados"], 6)
        self.assertEqual(misto["fim_projetado"], date(2026, 10, 26))
        acordo = rescisao(self.f, [], data, "acordo", 20, aviso="indenizado", base_fgts=D("10000"),
                          fim_projetado=date(2026, 11, 7))
        self.assertEqual(acordo["multa_fgts"], D("2000"))
        self.assertEqual(next(item["valor"] for item in acordo["linhas"] if item["nome"] == "Aviso prévio indenizado"), D("1200"))
        justa = rescisao(self.f, [], data, "justa_causa", 20, dias_adquiridos=30)
        self.assertEqual((justa["avos"], justa["avos_ferias"], justa["multa_fgts"]), (0, 0, D("0")))
        self.assertTrue(any("indenizadas" in item["nome"] and not item["fgts"] for item in justa["linhas"]))
        pedido = rescisao(self.f, [], data, "pedido", 20, aviso="descontado")
        self.assertEqual(pedido["descontos"], D("2000"))
        termo = rescisao(self.f, [], data, "termino", 20)
        self.assertEqual(termo["multa_fgts"], D("0"))
        antecipado = rescisao(self.f, [], data, "antecipado_empresa", 20, fim_pactuado=date(2026, 11, 19))
        self.assertTrue(any(item["valor"] == D("1000") and "antecipado" in item["nome"] for item in antecipado["linhas"]))


class FolhaWebTest(TestCase):
    def setUp(self):
        pasta = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(pasta.cleanup)
        self.banco = Path(pasta.name) / "teste.db"
        dados = dados_vazios()
        f = preparar_ponto()
        f["senha"] = proteger_senha("senha12345")
        dados["admins"] = [{"usuario": "gestor", "senha": f["senha"]}]
        dados["funcionarios"] = [f]
        dados["regras"] = [regra_exemplo()]
        salvar_dados(dados, self.banco)
        self.client = criar_app(self.banco, {"TESTING": True, "SECRET_KEY": "teste"}).test_client()
        self.url = "/funcionarios/1/folha"
        relogio = patch("rotas_folha.datetime", wraps=datetime)
        relogio.start().now.return_value = AGORA
        self.addCleanup(relogio.stop)

    def post(self, url, dados):
        self.client.get("/login")
        with self.client.session_transaction() as sessao:
            csrf = sessao["csrf"]
        return self.client.post(url, data={**dados, "csrf": csrf}, follow_redirects=True)

    def login(self, perfil, identificador):
        return self.post("/login", {"perfil": perfil, "identificador": identificador, "senha": "senha12345"})

    def test_previa_salva_consulta_propria_e_auditoria_contratual(self):
        self.assertIn("Remuneração e direitos".encode(), self.login("administrador", "gestor").data)
        self.assertIn(self.url.encode(), self.client.get("/funcionarios?acao=19").data)
        formulario = {"competencia": "2026-10", "pagamento": "mensal", "salario": "2000"}
        previa = self.post(self.url, formulario)
        self.assertIn(b"2000,00", previa.data)
        assinatura = re.search(r'name="assinatura" value="([a-f0-9]+)"', previa.get_data(as_text=True))[1]
        salva = self.post(self.url, {**formulario, "acao": "salvar", "assinatura": assinatura})
        self.assertIn("Prévia guardada".encode(), salva.data)
        self.post(self.url, {**formulario, "acao": "salvar", "assinatura": assinatura})
        alterar = {"campo": "salario", "valor": "1800", "confirmar": "sim"}
        self.assertIn("Informe o motivo".encode(), self.post("/funcionarios/1/editar", alterar).data)
        self.assertEqual(carregar_dados(self.banco)["funcionarios"][0]["contrato"]["salario"], 2000)
        self.post("/funcionarios/1/editar", {**alterar, "justificativa": "Conferência de ajuste"})
        f = carregar_dados(self.banco)["funcionarios"][0]
        self.assertEqual(f["contrato"]["salario"], 1800)
        self.assertEqual([item["tipo"] for item in f["documentos_trabalhistas"]], ["folha", "alteracao"])
        self.post("/sair", {})
        self.login("funcionario", "1")
        r = self.client.get(self.url + "?registro=" + f["documentos_trabalhistas"][0]["id"])
        self.assertIn("Rubricas e incidências".encode(), r.data)
        self.assertIn(b"2000,00", r.data)
        self.assertEqual(self.post(self.url, formulario).status_code, 403)
        self.assertEqual(self.client.get("/funcionarios/2/folha").status_code, 403)

    def test_formularios_de_ferias_decimo_rescisao(self):
        self.login("administrador", "gestor")
        casos = {
            "ferias": ({"referencia": "2026-10-31", "periodo": 0}, b"Fim do concessivo"),
            "decimo": ({"ano": 2026, "parcela": "segunda"}, b"Avos"),
            "rescisao": ({"desligamento": "2026-10-31", "motivo": "pedido", "dias_saldo": 30}, b"Saldo salarial"),
        }
        for tipo, (formulario, rotulo) in casos.items():
            with self.subTest(tipo=tipo):
                r = self.post(self.url + "?tipo=" + tipo, formulario)
                self.assertEqual(r.status_code, 200)
                self.assertIn(rotulo, r.data)
