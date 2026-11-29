"""Testes HTTP com banco separado do banco real. Execute com o Python da .venv."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from app import criar_app
from armazenamento import dados_vazios, salvar_dados, carregar_dados
from senhas import proteger_senha


class FrontendTest(TestCase):
    def setUp(self):
        self.pasta=TemporaryDirectory(dir=Path(__file__).parent)
        self.banco=Path(self.pasta.name)/'teste.db'
        dados=dados_vazios()
        self.credencial=proteger_senha('senha12345')
        dados['admins']=[{'usuario':'gestor','senha':self.credencial}]
        dados['funcionarios']=[{'id':1,'nome':'Ana','cpf':'52998224725','data_nascimento':'01/01/2000','status':'ativo','senha':self.credencial,'contrato':{'cargo':'Analista','salario':2000,'carga':40,'regime':'clt','jornada':'5x2','data_admissao':'01/01/2020'}}]
        salvar_dados(dados,self.banco)
        self.app=criar_app(self.banco,{'TESTING':True,'SECRET_KEY':'chave-apenas-testes'})
        self.client=self.app.test_client()

    def tearDown(self):
        self.pasta.cleanup()

    def post(self,url,dados):
        self.client.get('/login')
        with self.client.session_transaction() as sessao:
            token=sessao['csrf']
        return self.client.post(url,data={**dados,'csrf':token},follow_redirects=True)

    def login(self,perfil='administrador',usuario='gestor'):
        return self.post('/login',{'perfil':perfil,'identificador':usuario,'senha':'senha12345'})

    def test_login_perfil_csrf_e_restricoes(self):
        self.assertEqual(self.client.get('/').status_code,302)
        self.assertEqual(self.client.post('/login',data={}).status_code,400)
        self.post('/login',{'perfil':'funcionario','identificador':'gestor','senha':'senha12345'})
        self.assertEqual(self.client.get('/funcionarios').status_code,302)
        r=self.login('funcionario','1')
        self.assertEqual(r.status_code,200)
        self.assertIn('Meu ponto'.encode(),r.data)
        self.assertEqual(self.client.get('/funcionarios').status_code,403)
        self.assertEqual(self.client.get('/gestao/10').status_code,403)
        self.assertEqual(self.client.get('/funcionarios/2').status_code,403)
        self.assertEqual(self.client.get('/funcionarios/1').status_code,200)
        self.assertEqual(self.client.get('/minhas-jornadas').status_code,200)
        self.assertEqual(self.post('/sair',{}).status_code,200)
        self.assertEqual(self.client.get('/').status_code,302)

    def test_todas_paginas_administrativas_renderizam(self):
        self.assertEqual(self.login().status_code,200)
        urls=['/funcionarios','/funcionarios/novo','/funcionarios/1','/funcionarios/1/editar','/funcionarios/1/senha','/funcionarios/1/escala','/funcionarios/1/ponto']
        urls += ['/gestao/'+str(n) for n in (5,8,10,11,12,14,15,16)]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(self.client.get('/gestao/999').status_code,404)

    def test_cadastro_edicao_duplicidade_e_status(self):
        self.login()
        form={'nome':'Bia','cpf':'11144477735','data_nascimento':'2000-01-01','data_admissao':'2020-01-01','cargo':'Analista','salario':'2500','carga':'40','regime':'clt','jornada':'5x2','senha':'nova12345','confirmacao':'nova12345'}
        r=self.post('/funcionarios/novo',form)
        self.assertIn(b'Bia',r.data)
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios']),2)
        self.post('/funcionarios/novo',form)
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios']),2)
        self.post('/funcionarios/2/editar',{'campo':'nome','valor':'Beatriz','confirmar':'sim'})
        self.assertEqual(carregar_dados(self.banco)['funcionarios'][1]['nome'],'Beatriz')
        self.post('/funcionarios/2/status',{})
        self.post('/sair',{})
        self.post('/login',{'perfil':'funcionario','identificador':'2','senha':'nova12345'})
        self.assertEqual(self.client.get('/').status_code,302)

    def test_escala_regra_ajuste_jornada_e_marcacoes(self):
        self.login()
        regra={'empresa':'Teste','categoria':'Equipe','inicio':'2026-01-01','fim':'2026-12-31','fonte':'Teste','limite_diario':'8','limite_semanal':'40','intervalo_minimo':'60','intervalo_acima':'6','descanso_minimo':'11','dsr_minimo':'24','percentual_extra':'50','limite_extra':'2','adicional_noturno':'20','divisor':'200','confirmar':'sim'}
        self.post('/gestao/10',regra)
        self.assertEqual(len(carregar_dados(self.banco)['regras']),1)
        escala={'funcionario':'1','empresa':'Teste','categoria':'Equipe','inicio':'2026-10-26','fim':'2026-11-01','confirmar':'sim'}
        for i in range(7):
            escala.update({f'dia{i}':'trabalho' if i<5 else ('folga' if i==5 else 'dsr'),f'entrada{i}':'08:00',f'saida{i}':'17:00',f'intervalo{i}':'60'})
        self.post('/gestao/8',escala)
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios'][0]['escalas']),1)
        self.post('/gestao/12',{'funcionario':'1','data':'2026-10-27','status':'folga','feriado':'sim','motivo':'Teste','confirmar':'sim'})
        self.assertEqual(carregar_dados(self.banco)['funcionarios'][0]['escalas'][0]['ajustes'][0]['turno']['status'],'folga')
        self.post('/gestao/14',{'funcionario':'1','data':'2026-10-26','entrada':'08:00','saida':'17:00','saida_intervalo':'12:00','volta_intervalo':'13:00','confirmar':'sim'})
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios'][0]['jornadas']),1)
        r=self.post('/gestao/15',{'funcionario':'1','inicio':'2026-10-26','fim':'2026-10-26'})
        self.assertIn(b'08h00',r.data)
        for tipo,hora in [('entrada','08:00'),('saida_intervalo','12:00'),('volta_intervalo','13:00'),('saida','17:00')]:
            self.post('/gestao/16',{'funcionario':'1','data':'2026-10-26','hora':hora,'tipo':tipo,'observacao':'Teste','confirmar':'sim'})
        r=self.client.get('/funcionarios/1/ponto?inicio=2026-10-26&fim=2026-10-26')
        self.assertIn(b'08h00',r.data)
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios'][0]['tratamentos']),4)

    def test_modos_do_divisor_persistem_apenas_a_configuracao_ativa(self):
        self.login()
        tela = self.client.get('/gestao/10').get_data(as_text=True)
        self.assertIn('Automático pela jornada', tela)
        self.assertIn('Específico por escala', tela)
        self.assertRegex(tela, r'name="divisor_12x36"[^>]*disabled')
        regra = {'empresa': 'Teste', 'categoria': 'Equipe', 'inicio': '2026-01-01', 'fim': '2026-12-31',
                 'fonte': 'Teste', 'limite_diario': '8', 'limite_semanal': '40', 'intervalo_minimo': '60',
                 'intervalo_acima': '6', 'descanso_minimo': '11', 'dsr_minimo': '24', 'percentual_extra': '50',
                 'limite_extra': '2', 'adicional_noturno': '20', 'confirmar': 'sim'}
        self.post('/gestao/10', {**regra, 'modo_divisor': 'automatico', 'divisor_5x2': '180', 'divisor': '210'})
        antiga = carregar_dados(self.banco)['regras'][0]
        self.assertEqual(antiga['divisores_por_escala'], {})
        self.assertNotIn('divisor', antiga)
        especifica = {**regra, 'categoria': 'Plantões', 'modo_divisor': 'especifico', 'divisor': '210'}
        r = self.post('/gestao/10', especifica).get_data(as_text=True)
        self.assertIn('Informe o divisor de pelo menos uma escala', r)
        self.assertNotRegex(r, r'name="divisor_12x36"[^>]*disabled')
        self.assertEqual(len(carregar_dados(self.banco)['regras']), 1)
        r = self.post('/gestao/10', {**especifica, 'divisor_12x36': '0'}).get_data(as_text=True)
        self.assertIn('O divisor mensal deve ser maior que zero.', r)
        self.post('/gestao/10', {**especifica, 'divisor_5x2': '190', 'divisor_12x36': '220'})
        nova = carregar_dados(self.banco)['regras'][1]
        self.assertEqual(nova['divisores_por_escala'], {'5x2': 190, '12x36': 220})
        self.assertNotIn('divisor', nova)
        self.assertIn('12x36 — 220', self.client.get('/gestao/11').get_data(as_text=True))

    def test_cadastro_admin_e_senhas(self):
        self.login()
        self.post('/gestao/5',{'usuario':'novo','senha':'senha12345','confirmacao':'senha12345','confirmar':'sim'})
        self.assertEqual(len(carregar_dados(self.banco)['admins']),2)
        self.post('/funcionarios/1/senha',{'senha':'outra12345','confirmacao':'outra12345'})
        self.post('/sair',{})
        self.post('/login',{'perfil':'funcionario','identificador':'1','senha':'outra12345'})
        self.post('/funcionarios/1/senha',{'atual':'errada','senha':'terceira123','confirmacao':'terceira123'})
        self.post('/sair',{})
        r=self.post('/login',{'perfil':'funcionario','identificador':'1','senha':'outra12345'})
        self.assertIn('Meu ponto'.encode(),r.data)

    def test_bootstrap_e_validacao_de_formularios(self):
        banco=Path(self.pasta.name)/'novo.db'
        c=criar_app(banco,{'TESTING':True}).test_client()
        r=c.get('/login',follow_redirects=True)
        self.assertIn(b'primeiro administrador',r.data)
        with c.session_transaction() as s:
            token=s['csrf']
        c.post('/configurar',data={'csrf':token,'usuario':'primeiro','senha':'senha12345','confirmacao':'senha12345'})
        self.assertEqual(len(carregar_dados(banco)['admins']),1)
        self.login()
        r=self.post('/gestao/8',{'funcionario':'1','confirmar':'sim'})
        self.assertEqual(r.status_code,200)
        self.assertNotIn('escalas',carregar_dados(self.banco)['funcionarios'][0])

    def test_ponto_do_proprio_funcionario_e_duplicidade(self):
        self.login('funcionario','1')
        self.post('/funcionarios/1/ponto',{'tipo':'entrada'})
        pessoa=carregar_dados(self.banco)['funcionarios'][0]
        self.assertEqual(len(pessoa['marcacoes']),1)
        self.post('/funcionarios/1/ponto',{'tipo':'saida'})
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios'][0]['marcacoes']),2)
        self.post('/sair',{})
        self.login()
        self.assertEqual(self.post('/funcionarios/1/ponto',{'tipo':'saida'}).status_code,403)


    def test_escala_em_colunas_e_intervalo_horas_minutos(self):
        self.login()
        pagina=self.client.get('/gestao/8').get_data(as_text=True)
        self.assertEqual(pagina.count('class="dia-coluna"'),7)
        self.assertIn('name="pausa6"',pagina)
        escala={'funcionario':'1','empresa':'Teste','categoria':'Analista','inicio':'2026-10-26','fim':'2026-11-01','confirmar':'sim'}
        for i in range(7):
            escala[f'dia{i}']='trabalho' if i<5 else ('folga' if i==5 else 'dsr')
            if i<5:
                escala.update({f'entrada{i}':'08:00',f'saida{i}':'17:00',f'pausa{i}':'00:30'})
        self.post('/gestao/8',escala)
        dias=carregar_dados(self.banco)['funcionarios'][0]['escalas'][0]['dias']
        self.assertEqual(dias[0]['intervalo'],30)
        self.assertEqual(dias[5],{'status':'folga'})
        self.assertEqual(dias[6],{'status':'dsr'})

    def test_plantao_com_intervalo_hhmm_e_pausa_invalida(self):
        self.login()
        dados=carregar_dados(self.banco)
        dados['funcionarios'][0]['contrato']['jornada']='12x36'
        salvar_dados(dados,self.banco)
        escala={'funcionario':'1','empresa':'Teste','categoria':'Analista','inicio':'2026-10-26','fim':'2026-11-01','entrada':'19:00','saida':'07:00','pausa':'01:30','confirmar':'sim'}
        self.post('/gestao/8',escala)
        pessoa=carregar_dados(self.banco)['funcionarios'][0]
        self.assertEqual(pessoa['escalas'][0]['turno']['intervalo'],90)
        escala.update(inicio='2026-11-02',fim='2026-11-08',pausa='12:00')
        self.post('/gestao/8',escala)
        self.assertEqual(len(carregar_dados(self.banco)['funcionarios'][0]['escalas']),1)

    def test_tratamento_web_permissoes_e_conferencia_persistida(self):
        self.login('funcionario','1')
        self.post('/funcionarios/1/ponto',{'tipo':'entrada'})
        original=carregar_dados(self.banco)['funcionarios'][0]['marcacoes'][0]
        pagina=self.client.get('/funcionarios/1/ponto').get_data(as_text=True)
        self.assertIn('Marcações originais preservadas',pagina)
        self.assertNotIn('Confirmar desconsideração',pagina)
        self.assertEqual(self.post('/funcionarios/1/ponto',{'acao':'justificar','data':'2026-10-27','motivo':'Teste','classificacao':'abonada'}).status_code,403)
        self.post('/sair',{})
        self.login()
        self.post('/funcionarios/1/ponto',{'acao':'desconsiderar','alvo':original['id'],'data':'2026-10-27','motivo':'Duplicidade', 'responsavel':'falso'})
        pessoa=carregar_dados(self.banco)['funcionarios'][0]
        self.assertEqual(pessoa['marcacoes'][0],original)
        self.assertEqual(pessoa['tratamentos'][0]['responsavel'],'gestor')
        self.assertTrue(pessoa['ocorrencias'])
        self.post('/funcionarios/1/ponto',{'acao':'justificar','data':'2026-10-27','motivo':'Atestado conferido','classificacao':'atestado'})
        dados=carregar_dados(self.banco)
        self.assertEqual(dados['funcionarios'][0]['tratamentos'][-1]['classificacao'],'atestado')
        self.post('/funcionarios/1/ponto',{'acao':'conferir','inicio':'2026-10-27','fim':'2026-10-27'})
        pessoa=carregar_dados(self.banco)['funcionarios'][0]
        ultima=next(o for o in reversed(pessoa['ocorrencias']) if o['data']=='27/10/2026')
        self.assertEqual(ultima['debito_min'],0)
        self.assertEqual(ultima['responsavel'],'gestor')
        self.assertEqual(ultima['classificacao'],'atestado')
        r=self.client.get('/funcionarios/1/ponto?inicio=2026-10-27&fim=2026-10-27')
        self.assertIn('Conferências salvas',r.get_data(as_text=True))
