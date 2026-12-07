"""Formulários administrativos: dados do HTML -> funções existentes do Operium."""
from datetime import datetime
from administrador import buscar_admin
from funcionarios import buscar_funcionario, cpf_ja_cadastrado, datas_validas
from validacoes import validar_nome, validar_cpf, validar_nascimento, validar_data, validar_salario, validar_carga, validar_regime
from jornada import criar_turno, validar_jornada, converter_data, periodos_sobrepostos, minutos_horario
from escalas import validar_escala, planejar_dia
from regras import PARAMETROS, TOLERANCIAS, validar_tolerancia, validar_parametro, validar_regra
from regras import ESCALAS_COM_DIVISOR, UNIDADES_PRAZO, definir_prazo_compensacao, validar_divisor
from registros_jornada import criar_registro, validar_registro
from ponto import TIPOS, criar_marcacao, registrar_marcacao
from senhas import proteger_senha

TITULOS = {5:'Cadastrar administrador', 8:'Cadastrar escala por período', 10:'Cadastrar versão de regras',
           11:'Consultar regras', 12:'Ajustar um dia / feriado', 14:'Registrar / corrigir jornada',
           15:'Consultar jornadas realizadas', 16:'Marcação de ponto manual'}
DIAS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']


def campo(nome, rotulo, tipo='text', opcoes=None, valor='', obrigatorio=True):
    return dict(nome=nome, rotulo=rotulo, tipo=tipo, opcoes=opcoes, valor=valor, obrigatorio=obrigatorio)


def campos_acao(acao):
    periodo = [campo('inicio','Início','date'), campo('fim','Fim','date')]
    if acao == 5:
        return [campo('usuario','Usuário'), campo('senha','Senha (mínimo 8 caracteres)','password'), campo('confirmacao','Repita a senha','password')]
    if acao == 10:
        return (
            [campo('empresa','Empresa'), campo('categoria','Função na Empresa')] + periodo
            + [campo(chave, rotulo, 'number') for chave, rotulo in PARAMETROS.items()]
            + [campo(chave, rotulo, 'number', valor='5') for chave, rotulo in TOLERANCIAS.items()]
            + [campo('prazo_unidade', 'Tipo de prazo de compensação', 'select',
                     [('', 'Sem prazo definido'), *UNIDADES_PRAZO.items()], obrigatorio=False),
               campo('prazo_quantidade', 'Quantidade para compensação (Em dias ou meses)', 'number', obrigatorio=False),
               campo('fonte','Referência / acordo')]
        )
    if acao == 8:
        campos = [campo('empresa','Empresa'),campo('categoria','Função na Empresa')] + periodo
        campos += [campo('entrada','Plantão 12x36: entrada','time',valor='19:00',obrigatorio=False),campo('saida','Plantão 12x36: saída','time',valor='07:00',obrigatorio=False),campo('intervalo','Plantão 12x36: intervalo (min)','number',valor='60',obrigatorio=False)]
        for i,nome in enumerate(DIAS):
            campos += [campo(f'dia{i}',nome,'select', [('trabalho','Trabalho'),('folga','Folga'),('dsr','DSR')], 'trabalho' if i<5 else ('folga' if i==5 else 'dsr')),
                       campo(f'entrada{i}',f'{nome}: entrada','time',valor='08:00',obrigatorio=False),
                       campo(f'saida{i}',f'{nome}: saída','time',valor='17:00',obrigatorio=False),
                       campo(f'intervalo{i}',f'{nome}: intervalo (min)','number',valor='60',obrigatorio=False)]
        return campos
    if acao == 12:
        return [campo('data','Data','date'),campo('status','Configuração','select',[('trabalho','Trabalho'),('folga','Folga'),('dsr','DSR')]),campo('entrada','Entrada se trabalhar','time',obrigatorio=False),campo('saida','Saída se trabalhar','time',obrigatorio=False),campo('intervalo','Intervalo em minutos','number',valor='60',obrigatorio=False),campo('feriado','É feriado?','select',[('nao','Não'),('sim','Sim')]),campo('motivo','Motivo')]
    if acao == 14:
        return [campo('data','Data da entrada','date'),campo('entrada','Entrada','time'),campo('saida','Saída','time'),campo('saida_intervalo','Saída para intervalo (opcional)','time',obrigatorio=False),campo('volta_intervalo','Retorno do intervalo (opcional)','time',obrigatorio=False),campo('observacao','Observação','text',obrigatorio=False)]
    if acao == 16:
        return [campo('data','Data real da marcação','date'),campo('hora','Hora','time'),campo('tipo','Tipo','select',[(t,t.replace('_',' ').capitalize()) for t in TIPOS]),campo('observacao','Motivo obrigatório')]
    if acao == 15:
        return periodo
    return []


def periodo_valido(inicio, fim):
    if not 0 <= (converter_data(fim)-converter_data(inicio)).days <=365:
        raise ValueError('Escolha um período de 1 a 366 dias.')


def intervalo_formulario(form, sufixo=''):
    # O navegador envia duração HH:MM; as jornadas continuam usando minutos.
    if 'pausa' + sufixo in form:
        return minutos_horario(form.get('pausa' + sufixo, ''))
    return form.get('intervalo' + sufixo, '')


def executar_acao(acao, dados, pessoa, form, converter, senha, responsavel='Administrador no terminal'):
    if acao == 5:
        usuario = validar_nome(form.get('usuario',''))
        if buscar_admin(dados['admins'],usuario):
            raise ValueError('Usuário já cadastrado.')
        dados['admins'].append({'usuario':usuario,'senha':senha(form)})
        return
    if acao == 10:
        regra = {chave:validar_nome(form.get(chave,'')).casefold() for chave in ('empresa','categoria')}
        regra.update(inicio=converter(form.get('inicio','')),fim=converter(form.get('fim','')),fonte=validar_nome(form.get('fonte','')),versao=max((r['versao'] for r in dados['regras']),default=0)+1)
        periodo_valido(regra['inicio'],regra['fim'])
        for chave in PARAMETROS:
            regra[chave]=validar_parametro(form.get(chave,''))
        modo_divisor = form.get('modo_divisor')
        if modo_divisor is None and 'divisor' in form:
            regra['divisor'] = validar_divisor(form['divisor'])
        elif modo_divisor in (None, 'automatico'):
            regra['divisores_por_escala'] = {}
        elif modo_divisor == 'especifico':
            divisores = {}
            for escala in ESCALAS_COM_DIVISOR:
                valor = form.get('divisor_' + escala, '').strip()
                if valor:
                    divisores[escala] = validar_divisor(valor)
            if not divisores:
                raise ValueError('Informe o divisor de pelo menos uma escala ou escolha o modo automático.')
            regra['divisores_por_escala'] = divisores
        else:
            raise ValueError('Selecione o modo do divisor mensal.')
        for chave in TOLERANCIAS:
            regra[chave] = validar_tolerancia(form.get(chave, '5'))
        unidade = form.get('prazo_unidade', '')
        quantidade = form.get('prazo_quantidade', '')
        if unidade or quantidade:
            definir_prazo_compensacao(regra, unidade, quantidade)
        validar_regra(dados['regras'],regra)
        dados['regras'].append(regra)
        return
    if not pessoa or pessoa['status'] != 'ativo':
        raise ValueError('Selecione um funcionário ativo.')
    if acao == 8:
        escala={chave:validar_nome(form.get(chave,'')).casefold() for chave in ('empresa','categoria')}
        escala.update(inicio=converter(form.get('inicio','')),fim=converter(form.get('fim','')),tipo=pessoa['contrato']['jornada'],carga_semanal=pessoa['contrato']['carga'])
        periodo_valido(escala['inicio'],escala['fim'])
        if escala['tipo']=='12x36':
            escala['turno']=criar_turno(form.get('entrada',''),form.get('saida',''),intervalo_formulario(form))
            from jornada import duracao_turno
            if duracao_turno(escala['turno']['entrada'],escala['turno']['saida']) !=720:
                raise ValueError('O plantão 12x36 deve ter 12 horas entre entrada e saída.')
        else:
            escala['dias']=[]
            for i in range(7):
                status=form.get(f'dia{i}')
                if status not in ('trabalho','folga','dsr'):
                    raise ValueError('Configuração de dia inválida.')
                escala['dias'].append(criar_turno(form.get(f'entrada{i}',''),form.get(f'saida{i}',''),intervalo_formulario(form,str(i))) if status=='trabalho' else {'status':status})
        validar_escala(pessoa,escala)
        pessoa.setdefault('escalas',[]).append(escala)
    elif acao == 12:
        data=converter(form.get('data',''))
        _,escala=planejar_dia(pessoa,converter_data(data))
        if escala is None:
            raise ValueError('Cadastre uma escala para essa data primeiro.')
        status=form.get('status')
        if status not in ('trabalho','folga','dsr'):
            raise ValueError('Configuração inválida.')
        turno=criar_turno(form.get('entrada',''),form.get('saida',''),form.get('intervalo','')) if status=='trabalho' else {'status':status}
        if status=='trabalho' and escala['tipo']=='12x36':
            from jornada import duracao_turno
            if duracao_turno(turno['entrada'],turno['saida']) !=720:
                raise ValueError('O plantão 12x36 deve ter 12 horas.')
        turno['feriado']=form.get('feriado')=='sim'
        motivo=validar_nome(form.get('motivo',''))
        escala.setdefault('ajustes',[]).append({'data':data,'turno':turno,'motivo':motivo,'registrado_em':datetime.now().isoformat(timespec='seconds')})
    elif acao == 14:
        registro=criar_registro(converter(form.get('data','')),form.get('entrada',''),form.get('saida',''),form.get('saida_intervalo',''),form.get('volta_intervalo',''),form.get('observacao',''))
        validar_registro(pessoa,registro)
        registros=pessoa.setdefault('jornadas',[])
        anterior=next((r for r in registros if r['data']==registro['data']),None)
        if anterior:
            if form.get('substituir')!='sim':
                raise ValueError('Já existe uma jornada nesta data. Marque a autorização de substituição para corrigir.')
            registros[registros.index(anterior)]=registro
        else:
            registros.append(registro)
    elif acao == 16:
        registro=criar_marcacao(form.get('tipo'),converter(form.get('data','')),form.get('hora',''),'manual',form.get('observacao',''))
        registrar_marcacao(pessoa,registro,responsavel=responsavel)


def editar_campo(pessoa, dados, form, converter):
    validadores={'nome':validar_nome,'cpf':validar_cpf,'data_nascimento':validar_nascimento,'cargo':validar_nome,'salario':validar_salario,'carga':validar_carga,'regime':validar_regime,'jornada':validar_jornada,'data_admissao':validar_data}
    chave=form.get('campo')
    if chave not in validadores:
        raise ValueError('Campo inválido.')
    valor=form.get('valor','')
    if chave.startswith('data_'):
        # Aqui a edição usa texto DD/MM/AAAA, como no terminal.
        valor=validar_data(valor)
    valor=validadores[chave](valor)
    if chave=='cpf' and cpf_ja_cadastrado(dados['funcionarios'],valor,pessoa['id']):
        raise ValueError('CPF já cadastrado.')
    nascimento=valor if chave=='data_nascimento' else pessoa['data_nascimento']
    admissao=valor if chave=='data_admissao' else pessoa['contrato']['data_admissao']
    if not datas_validas(nascimento,admissao):
        raise ValueError('Admissão anterior ao nascimento.')
    if chave=='data_admissao':
        datas=[e['inicio'] for e in pessoa.get('escalas',[])]+[r['data'] for r in pessoa.get('jornadas',[])]+[m['data'] for m in pessoa.get('marcacoes',[])]
        if any(converter_data(data)<converter_data(admissao) for data in datas):
            raise ValueError('A admissão ficaria depois de registros existentes.')
    destino=pessoa if chave in ('nome','cpf','data_nascimento') else pessoa['contrato']
    destino[chave]=valor


def nova_senha(formulario):
    senha = formulario.get('senha', '')
    if len(senha) < 8 or not senha.strip():
        raise ValueError('Use uma senha com pelo menos 8 caracteres.')
    if senha != formulario.get('confirmacao', ''):
        raise ValueError('As senhas não conferem.')
    return proteger_senha(senha)


def data_formulario(valor):
    # O campo date do HTML envia AAAA-MM-DD; o código existente usa DD/MM/AAAA.
    try:
        return datetime.strptime(valor, '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        raise ValueError('Informe uma data válida.')


def ler_funcionario(formulario):
    nascimento = validar_nascimento(data_formulario(formulario.get('data_nascimento', '')))
    admissao = validar_data(data_formulario(formulario.get('data_admissao', '')))
    if not datas_validas(nascimento, admissao):
        raise ValueError('A admissão não pode ser anterior ao nascimento.')
    return {
        'nome': validar_nome(formulario.get('nome', '')),
        'cpf': validar_cpf(formulario.get('cpf', '')),
        'data_nascimento': nascimento,
        'contrato': {
            'cargo': validar_nome(formulario.get('cargo', '')),
            'salario': validar_salario(formulario.get('salario', '')),
            'carga': validar_carga(formulario.get('carga', '')),
            'regime': validar_regime(formulario.get('regime', '')),
            'jornada': validar_jornada(formulario.get('jornada', '')),
            'data_admissao': admissao,
        },
    }
