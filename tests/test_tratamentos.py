"""Ponto preservado, migração, tolerâncias e conferências administrativas."""
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import sqlite3

from armazenamento import salvar_dados, carregar_dados, dados_vazios, ESQUEMA
from ponto import criar_marcacao, registrar_marcacao, apurar_dia, apurar_periodo
from ponto_tratamento import tratar, guardar_conferencia, marcacoes_efetivas
from regras import validar_regra
from test_ponto import PontoBase, AGORA, TERCA, marcar, dia_completo


class TratamentosTest(PontoBase):
    def test_original_desconsiderado_complemento_e_autor(self):
        dia_completo(self.f,'27/10/2026','08:30','12:00','13:00','17:00')
        original=deepcopy(self.f['marcacoes'][0])
        tratar(self.f,'desconsiderar','27/10/2026','Horário incorreto','Gestor',alvo=original['id'])
        nova=criar_marcacao('entrada','27/10/2026','08:00','manual','Complemento')
        registrar_marcacao(self.f,nova,AGORA,responsavel='Gestor')
        self.assertEqual(self.f['marcacoes'][0],original)
        self.assertEqual(self.apurar()['trabalhado_min'],480)
        self.assertEqual(self.f['tratamentos'][-1]['responsavel'],'Gestor')
        self.assertEqual(len(self.f['marcacoes']),4)
        self.assertEqual(len(marcacoes_efetivas(self.f)),4)
        with self.assertRaises(ValueError):
            tratar(self.f,'desconsiderar','27/10/2026','Repetição','Gestor',alvo=original['id'])

    def test_falta_pendente_injustificada_e_abonada(self):
        self.assertEqual(self.apurar()['debito_min'],0)
        tratar(self.f,'justificar','27/10/2026','Após conferência','Gestor',classificacao='injustificada')
        self.assertEqual(self.apurar()['debito_min'],480)
        tratar(self.f,'justificar','27/10/2026','Abono autorizado','Gestor',classificacao='abonada')
        self.assertEqual(self.apurar()['debito_min'],0)
        self.assertEqual(self.apurar()['trabalhado_min'],0)
        self.assertEqual(len(self.f['tratamentos']),2)

    def test_atestado_nao_inventa_horas(self):
        dia_completo(self.f,'27/10/2026','09:00','12:00','13:00','17:00')
        self.assertEqual(self.apurar()['debito_min'],60)
        tratar(self.f,'justificar','27/10/2026','Déficit abonado','Gestor',classificacao='atestado')
        self.assertEqual(self.apurar()['debito_min'],0)
        self.assertEqual(self.apurar()['trabalhado_min'],420)

    def test_tolerancias_por_vigencia(self):
        dia_completo(self.f,'27/10/2026','08:06','12:00','13:00','17:00')
        self.regras[0].update(tolerancia_diaria=10,tolerancia_marcacao=2)
        resultado=self.apurar()
        self.assertEqual(resultado['debito_min'],0)
        self.assertTrue(any('Atraso' in o for o in resultado['ocorrencias']))
        nova=dict(self.regras[0],inicio='01/11/2026',fim='30/11/2026',versao=2,tolerancia_diaria=0,tolerancia_marcacao=0)
        self.regras.append(nova)
        dia_completo(self.f,'02/11/2026','08:06','12:00','13:00','17:00')
        r=apurar_dia(self.f,date(2026,11,2),self.regras,AGORA)
        self.assertEqual(r['debito_min'],6)
        self.assertEqual(r['versao_regra'],2)
        for valor in (-1,1.5,61,float('nan')):
            with self.assertRaises(ValueError):
                validar_regra([],dict(nova,tolerancia_diaria=valor))

    def test_sem_escala_nao_rotula_todo_trabalho_como_extra(self):
        self.f['escalas']=[]
        marcar(self.f,('27/10/2026','08:00','entrada'),('27/10/2026','12:00','saida'))
        self.assertEqual(self.apurar()['extra_min'],0)
        self.assertIsNone(self.apurar()['diferenca_min'])

    def test_conferencias_preservam_mudancas_e_nao_duplicam(self):
        resumo=apurar_periodo(self.f,'27/10/2026','27/10/2026',self.regras,AGORA)
        self.assertTrue(guardar_conferencia(self.f,resumo,'Gestor'))
        self.assertFalse(guardar_conferencia(self.f,resumo,'Gestor'))
        tratar(self.f,'justificar','27/10/2026','Conferido','Gestor',classificacao='injustificada')
        novo=apurar_periodo(self.f,'27/10/2026','27/10/2026',self.regras,AGORA)
        guardar_conferencia(self.f,novo,'Gestor')
        self.assertEqual([o['debito_min'] for o in self.f['ocorrencias']],[0,480])

    def test_sql_preserva_ids_e_bloqueia_edicao_exclusao(self):
        marcar(self.f,('27/10/2026','08:00','entrada'))
        with TemporaryDirectory(dir=Path(__file__).parent) as pasta:
            banco=Path(pasta)/'teste.db'
            dados=dados_vazios(); dados['funcionarios']=[self.f]
            salvar_dados(dados,banco)
            original=deepcopy(self.f['marcacoes'][0])
            self.f['nome']='Novo nome'
            salvar_dados(dados,banco)
            self.assertEqual(carregar_dados(banco)['funcionarios'][0]['marcacoes'][0],original)
            con=sqlite3.connect(banco)
            try:
                for sql in ["UPDATE ponto_originais SET conteudo='{}'",'DELETE FROM ponto_originais']:
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute(sql)
                self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            finally:
                con.close()
            self.f['marcacoes'][0]['hora']='09:00'
            with self.assertRaises(ValueError):
                salvar_dados(dados,banco)
            self.assertEqual(carregar_dados(banco)['funcionarios'][0]['marcacoes'][0],original)
            self.f['marcacoes']=[]
            with self.assertRaises(ValueError):
                salvar_dados(dados,banco)

    def test_migracao_legado_separa_manual_e_preserva_backup(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as pasta:
            banco=Path(pasta)/'teste.db'
            dados=dados_vazios(); dados['funcionarios']=[self.f]
            salvar_dados(dados,banco)
            con=sqlite3.connect(banco)
            # Simula banco da versão anterior, sem as tabelas novas.
            for nome in ('ponto_originais','ponto_tratamentos','ponto_ocorrencias','ponto_migracao'):
                con.execute('DROP TABLE '+nome)
            con.execute("INSERT INTO marcacoes (funcionario_id,data,hora,tipo,origem,observacao) VALUES (1,'27/10/2026','08:00','entrada','ponto','')")
            con.execute("INSERT INTO marcacoes (funcionario_id,data,hora,tipo,origem,observacao) VALUES (1,'27/10/2026','17:00','saida','manual','Esquecimento')")
            con.commit(); con.close()
            legado=carregar_dados(banco)
            self.assertEqual(len(legado['funcionarios'][0]['marcacoes']),1)
            self.assertEqual(len(legado['funcionarios'][0]['tratamentos']),1)
            salvar_dados(legado,banco)
            self.assertEqual(carregar_dados(banco),legado)
            self.assertEqual(carregar_dados(banco.with_suffix('.db.bak')),legado)
            con=sqlite3.connect(banco)
            self.assertEqual(con.execute('SELECT count(*) FROM marcacoes').fetchone()[0],2)
            con.close()

    def test_falha_migracao_nao_esconde_legado(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as pasta:
            banco=Path(pasta)/'teste.db'
            dados=dados_vazios(); dados['funcionarios']=[self.f]
            salvar_dados(dados,banco)
            con=sqlite3.connect(banco)
            for nome in ('ponto_originais','ponto_tratamentos','ponto_ocorrencias','ponto_migracao'):
                con.execute('DROP TABLE '+nome)
            con.execute("INSERT INTO marcacoes (funcionario_id,data,hora,tipo,origem,observacao) VALUES (1,'27/10/2026','08:00','entrada','ponto','')")
            con.commit(); con.close()
            legado=carregar_dados(banco)
            legado['funcionarios'][0]['contrato']['salario']=-1
            with self.assertRaises(sqlite3.IntegrityError):
                salvar_dados(legado,banco)
            self.assertEqual(len(carregar_dados(banco)['funcionarios'][0]['marcacoes']),1)
