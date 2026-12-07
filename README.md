# Projeto-Operium

Manual dos menus, subopções e exemplos: [Manual do usuário](MANUAL_USUARIO.md).

Projeto relacionado a cadeira de Algoritmos e Programação II - Onde recebemos a tarefa de criar um projeto que resolve um problema para o mercado atual.

A proposta do projeto é desenvolver um sistema para gestão de colaboradores e automatização de cálculos relacionados à jornada de trabalho, banco de horas, remuneração e encargos trabalhistas.

O sistema busca facilitar o trabalho de pequenos gestores e administradores que ainda realizam esse controle manualmente por planilhas, reduzindo cálculos repetitivos e possíveis erros. O administrador poderá cadastrar colaboradores com informações como nome, cargo, salário-base, data de admissão, carga horária e regime de trabalho, como 5x2, 6x1 ou 12x36.

O Operium registra o ponto, apura a diferença em relação à escala e permite ao gestor confirmar a destinação das horas no banco de horas.

Entre as funções previstas estão cadastro de colaboradores, cálculo do valor da hora, horas extras, horas debitadas, banco de horas, remuneração simplificada, INSS, FGTS e geração de relatórios mensais.

O projeto será desenvolvido inicialmente em Python, aplicando conteúdos da disciplina de Algoritmos e Programação, como variáveis, condicionais, repetições, funções, listas e dicionários.

Como evolução, pretendemos adicionar interface gráfica ou web, banco de dados e sistema de login ainda durante o semestre. Futuramente, poderão ser incluídos ponto eletrônico, férias, 13º salário, rescisões, dashboards, relatórios avançados e integração com outros sistemas de gestão.

## Versão atual — funcionários, jornada e persistência

Execute `python main.py` com Python 3. Não há dependências externas. Mantivemos funções, listas e dicionários para facilitar o estudo.

O módulo de funcionários inclui ID sequencial, CPF validado e único, nascimento, admissão, edição confirmada e inativação. Nomes iguais são permitidos. Regime contratual e tipo de jornada são campos separados.

### Banco SQLite

O armazenamento agora usa `dados/operium.db`, criado a partir de `schema.sql`. O Python instalado já oferece `sqlite3`; não é necessário instalar um servidor, Docker ou dependências adicionais. Execute normalmente `python main.py`.

Tabelas: `administradores`, `funcionarios`, `contratos`, `escalas`, `ajustes_escala`, `jornadas` e `regras`. Funcionários têm ID e CPF único; contratos, escalas e jornadas usam referências ao funcionário. Só pode existir uma jornada por funcionário/data. Consultas e gravações usam valores parametrizados.

Para manter o código intermediário, os menus continuam usando listas e dicionários. `armazenamento.py` converte esses dados em registros SQL. Cada salvamento grava o retrato completo das listas em uma transação: se uma operação falhar, o banco desfaz a alteração. Não execute duas instâncias do Operium ao mesmo tempo: os menus ainda mantêm uma cópia em memória e não coordenam alterações concorrentes.

Dados principais ficam em colunas SQL; a configuração variável dos dias/plantões, o turno de cada ajuste, parâmetros de regras e os hashes de senha usam JSON em colunas específicas. Datas mantêm DD/MM/AAAA nesta primeira migração; não ordene essas colunas diretamente para obter ordem cronológica em SQL. Senhas continuam protegidas por hash com salt. O arquivo do banco não é criptografado.

Antes de cada gravação em um banco existente, o sistema gera `dados/operium.db.bak` usando a função de backup do SQLite. Esse arquivo guarda a versão anterior, não o histórico completo. Para restaurar, feche o programa, preserve uma cópia do banco atual e copie o backup para `operium.db`. Não sincronize nem edite o banco simultaneamente entre computadores. A pasta `dados/` permanece fora do Git.

Na primeira abertura sem `operium.db`, se existir `operium.pkl`, `migracao.py` importa automaticamente os dados locais. Ela cria um banco temporário, compara os dados recuperados com os originais e só depois ativa o SQLite. O pickle original e seu backup permanecem intactos; ele não volta a ser importado se o SQLite já existir. Se houver erro ou incompatibilidade, a migração é interrompida sem ativar um banco parcial. O leitor aceita apenas os tipos simples usados pelo projeto antigo.

Depois da migração, mudanças no `.pkl` não afetam o programa. Nunca apague o `.db` para forçar uma migração, pois isso pode recuperar dados antigos. A presença de um backup sem banco principal bloqueia a criação de uma base vazia.

Exemplo de consulta para estudar, usando uma conexão com `dados/operium.db`:

```sql
SELECT f.id, f.nome, c.cargo, c.data_admissao
FROM funcionarios AS f
JOIN contratos AS c ON c.funcionario_id = f.id
WHERE f.status = 'ativo';
```

### Como usar a Fase 3

1. Cadastre o administrador, entre e cadastre os funcionários.
2. Na opção **10**, cadastre regras para uma empresa/categoria, com início e fim de vigência. Os valores são informados pelo gestor, sem perfil legal automático.
3. Na opção **8**, selecione o funcionário pelo ID e cadastre sua escala para um período. Informe a mesma empresa/categoria das regras.
4. Na opção **9**, consulte o planejamento diário e os totais semanais.
5. Na opção **12**, ajuste uma data específica, como uma troca de folga, horário diferente ou feriado local. O padrão semanal permanece intacto e os ajustes anteriores ficam registrados.
6. A opção **11** mostra os parâmetros e as versões cadastradas.

**5x2 e 6x1:** escolha os dias de trabalho, folga e DSR. Cada dia trabalhado recebe entrada, saída e intervalo próprios. O cadastro confere a quantidade de dias e exige identificação de DSR.

**12x36:** a data inicial é a data de entrada do primeiro plantão. Os próximos começam a cada 48 horas, inclusive atravessando meses. O período entre entrada e saída deve ser de 12 horas. O intervalo informado é descontado das horas trabalhadas: um turno de 12 horas com 60 minutos de intervalo aparece com 11 horas líquidas. Não há cálculo de indenização do intervalo.

**Horista:** configure os dias e horários individualmente no padrão semanal, com ao menos um dia trabalhado e um DSR identificado. A escala pode receber ajustes por data. O campo de salário continua sendo remuneração mensal; pagamento por hora ainda não é calculado.

**Turno noturno:** saída menor que entrada significa saída no dia seguinte. Horas são contadas em minutos e atribuídas à data de entrada do turno. Não há distribuição por meia-noite para fins de folha, hora noturna reduzida ou cálculo financeiro de adicional nesta etapa.

Escalas têm períodos de até 366 dias, não podem se sobrepor nem começar antes da admissão. As antigas ficam preservadas. Alterar jornada ou carga do contrato não altera escalas já cadastradas; cadastre um período novo para aplicar a mudança. Ajustes diários permitem corrigir o planejamento existente. Funcionários inativos continuam consultáveis, mas não recebem novas escalas ou ajustes.

### Regras configuráveis e limites do relatório

As regras guardam empresa, categoria, versão, vigência, referência do acordo e os seguintes parâmetros:

- Limites diário e semanal, intervalo mínimo e quantidade de horas acima da qual ele é exigido.
- Descanso entre turnos, descanso contínuo para o DSR e limite diário de horas extras.
- Percentual de hora extra, adicional noturno e divisor mensal, usados na prévia da folha. Para o divisor, escolha **Automático pela jornada** ou **Específico por escala**. Escalas comuns com campo em branco usam a carga semanal. Para 12x36, informe o divisor aplicável no modo específico. A opção 11 exibe os valores por escala e identifica o valor único das versões antigas.

Não se permite sobreposição de vigências para a mesma empresa/categoria. Uma versão nova não sobrescreve a anterior. Os relatórios selecionam a regra aplicável pela data de entrada de cada turno; quando falta uma regra, mostram essa ausência. Nesta etapa as versões são somente adicionadas; não há tela de correção de versão já cadastrada.

Os alertas verificam duração diária, excedente diário, intervalos e descanso entre turnos, além do descanso contínuo associado a um DSR identificado. Procuram o turno anterior em até sete dias antes do início da consulta. Sem esse contexto, não afirmam ter verificado o descanso inicial. O descanso posterior ao último turno consultado só pode ser avaliado em uma consulta que inclua o próximo turno. A avaliação de DSR é básica e não cobre todas as sequências móveis ou exigências legais.

Totais semanais usam segunda a domingo. Semanas incompletas ou com datas sem escala são identificadas como parciais e não recebem avaliação de limite semanal. Em semanas com mudança de regra, o total é comparado com cada versão encontrada, emitindo alertas para conferência, sem rateio ou conclusão automática sobre compensação. Em 12x36, o total pode variar entre semanas; uma diferença em relação à carga contratual é apenas um alerta.

O limite fixo de 44 horas foi retirado do cadastro. Ele agora aceita uma carga positiva até o limite físico de 168 horas na semana, e o planejamento é comparado com os limites configurados. Isso não autoriza jornadas de qualquer duração.

O sistema possui jornada planejada, lançamentos manuais, ponto, banco de horas e prévias de folha mensal, férias, 13º e rescisão. Os feriados são informados na escala. O salário usado na prévia pode ser confirmado para a competência correspondente.

A referência de estudo é a [CLT no Portal Planalto](https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452compilado.htm), especialmente os arts. 58, 59, 59-A, 66, 67, 71 e 73. A aplicação depende do regime e dos instrumentos coletivos; os alertas do programa não certificam conformidade trabalhista.

### Roteiro de leitura e testes

- `validacoes.py`: entrada de dados, funções de validação e `try/except`.
- `armazenamento.py` e `schema.sql`: tabelas, consultas SQL, transações e backups. `migracao.py`: importação dos dados antigos.
- `jornada.py`: datas, horários e duração em minutos.
- `regras.py`: cadastro e seleção das regras pela vigência.
- `escalas.py`: padrão semanal, ciclo 12x36, ajustes e relatório.
- `main.py`: integração das funções no menu e salvamento.

Execute `python -B -m unittest discover -s tests -v` para verificar persistência, backup, login após reabrir, cadastro integrado, escalas, feriados, virada de dia/mês, cancelamentos, alertas e vigências. Os testes usam arquivos temporários e não modificam os dados reais.

### Login do funcionário e data de admissão

Na tela inicial, use **1 — Entrar**. O administrador informa seu usuário; o funcionário informa seu ID. Após validar a senha, o sistema identifica o perfil e abre o menu correspondente. Não é necessário escolher o tipo de acesso antes de entrar. Se um usuário de administrador coincidir com um ID e a senha for válida para ambos, o sistema pede qual dos dois acessos deseja usar, sem escolher automaticamente o administrador. O cadastro de novos funcionários agora pede uma senha inicial com pelo menos 8 caracteres e confirmação. A digitação fica oculta no terminal. São permitidas três tentativas por chamada de login; não há bloqueio permanente entre chamadas.

Para funcionários já cadastrados, o administrador deve usar **13 — Definir / redefinir senha do funcionário**. Não existe senha padrão e não é necessário apagar ou recadastrar os registros antigos. Funcionários inativos não podem entrar. Senhas são salvas como hash com salt, usando as mesmas funções do administrador.

O funcionário pode consultar apenas seus dados e sua escala, trocar a própria senha informando a atual e encerrar a sessão. Não pode cadastrar, editar dados contratuais ou acessar o menu administrativo. O administrador pode redefinir uma senha esquecida pela opção 13.

A data de admissão já é obrigatória no cadastro e fica em `contrato["data_admissao"]`, no formato DD/MM/AAAA. Pode ser corrigida pelo administrador na edição (opção 7), com validação e confirmação. Não pode anteceder o nascimento nem ficar depois de uma escala existente. A função `obter_data_admissao()` devolve um objeto `date` para os futuros cálculos. Ela não calcula direitos: regras e valores de 13º, férias e outros benefícios ainda serão implementados. Não criamos uma segunda data de início para representar o mesmo vínculo.

O armazenamento foi migrado para SQLite, preservando os acessos existentes.

### Jornada realizada — lançamento e integração

As funções compartilhadas de `jornada.py` foram recuperadas. O registro de entrada, saída e horários de intervalo foi integrado em `registros_jornada.py`, para não criar dependência circular com o módulo de funcionários.

- Administrador: opção **14** para registrar ou corrigir uma jornada; opção **15** para consultar por período.
- Funcionário: opção **5** para consultar somente suas próprias jornadas.
- As opções 8 e 9 continuam tratando de escalas planejadas, separadamente dos lançamentos realizados.

Informe a data de entrada, entrada e saída em HH:MM. Se houver intervalo, informe saída para pausa e retorno. Saída menor que entrada representa o dia seguinte. O programa calcula minutos trabalhados descontando a pausa. Aceita um turno inferior a 24 horas e um intervalo por data de entrada; múltiplos turnos ou intervalos por dia ficam para uma evolução posterior.

Os registros ficam em `funcionario["jornadas"]`, sem alterar escalas. Funcionários antigos não precisam ser recadastrados: a lista é criada no primeiro lançamento confirmado. Uma segunda entrada para a mesma data exige confirmação de correção e substitui o registro, sem duplicar o total. Não há histórico de versões desses lançamentos nesta etapa.

São rejeitados horários inválidos, intervalos fora do turno, jornadas anteriores à admissão, jornadas ainda não encerradas e sobreposição com outra data. Funcionários inativos podem ser consultados, mas não recebem novos lançamentos. A edição da admissão também respeita as jornadas já registradas.

O salvamento usa SQLite e ocorre após confirmação no menu administrativo. A consulta soma apenas os lançamentos do período, pela data de entrada. Datas sem registro não são tratadas como falta. Não há conversão automática dessa soma para horas extras, descontos, adicionais ou banco de horas.

### Ponto eletrônico — marcações e apuração (Fase 4)

O módulo `ponto.py` registra marcações e apura o realizado. Ele só lê cadastro, escalas e regras; não altera folha, banco de horas nem cadastro. As marcações ficam em `funcionario["marcacoes"]` e são gravadas na tabela `marcacoes` (criada automaticamente em bancos antigos, sem apagar dados).

- **Funcionário:** opção **6 — Bater ponto** usa a hora do sistema (não é possível informar outra) e oferece só os tipos válidos naquele momento: entrada, saída para intervalo, volta do intervalo e saída. A opção **7** mostra suas marcações e ocorrências por período.
- **Administrador:** opção **16** lança uma marcação manual (esquecimento/correção), com data, hora e motivo obrigatório; fica identificada como `manual`. A opção **17** consulta o ponto de qualquer funcionário.

**Sequência e turnos:** entrada → [saída para intervalo → volta] → saída. Marcações no mesmo minuto, futuras ou anteriores à admissão são recusadas. O turno pode virar a meia-noite e é atribuído à data da entrada, como nas escalas. Um turno aberto há 24 h ou mais é tratado como esquecido (ocorrência) e uma nova entrada é aceita. Um intervalo esquecido pode ser lançado em dois passos pelo admin; o dia fica sinalizado até a volta ser lançada.

**Apuração diária:** compara as marcações com a escala planejada (incluindo ajustes e 12x36) e com a regra vigente da empresa/categoria. Calcula horas líquidas, intervalo realizado, previsto e diferença do dia; extra e débito só existem acima da tolerância (`TOLERANCIA_MIN = 5` min, parâmetro de `apurar_dia`).

**Ocorrências:** atraso, entrada antecipada, saída antecipada ou tardia, intervalo menor que o configurado, limite diário e excedente de horas extras, descanso entre jornadas, turno sem saída, intervalo sem retorno, marcação em folga/DSR/dia sem escala e ausência de marcação em dia de trabalho previsto (dias já passados).

As diferenças diárias ficam disponíveis para conferência e lançamento pela opção 18 do Flask. As jornadas lançadas manualmente (opções 14/15) continuam separadas das marcações de ponto. A apuração considera um intervalo por turno e verifica ausência em dias com previsão de trabalho.


### Interface web com Flask

O frontend usa Azul Petróleo `#0C4651` e Ouro Suave `#F2C94C`. A tela de entrada pede o perfil Funcionário ou Administrador, o identificador e a senha. O painel administrativo oferece 19 opções. O funcionário consulta os próprios registros, inclusive as prévias de remuneração que o administrador guardou.

No Windows, dê dois cliques em **Iniciar Operium.cmd** na pasta do projeto. Deixe a janela aberta e acesse `http://127.0.0.1:5000`. Ao salvar um arquivo Python, o Flask recarrega o servidor automaticamente. Atualize a página do navegador (F5) para conferir alterações em Python, HTML ou CSS. Para encerrar, pressione Ctrl+C na janela do servidor.

Se a pasta `.venv` ainda precisar ser preparada, faça a primeira instalação no PowerShell, dentro da pasta do projeto.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Se preferir iniciar pelo PowerShell, use `.\.venv\Scripts\python.exe -B app.py --recarregar`. O modo terminal continua disponível com `python main.py`.

A aplicação usa o mesmo `dados/operium.db`. Feche o modo terminal antes de usar o frontend. Como a persistência ainda salva um retrato completo dos dados, use localmente uma instância por vez, sem alterações simultâneas por várias pessoas. O servidor inicia somente em 127.0.0.1, com debug desligado; esta etapa é voltada ao desenvolvimento local.

**Roteiro prático para entender Flask:**

1. Abra `app.py` e acompanhe a configuração e o registro das rotas. Abra `rotas_cadastro.py` e encontre `@app.route('/login', methods=['GET', 'POST'])`. A rota liga uma URL a uma função Python. GET abre a tela e POST recebe o formulário.
2. Abra `templates/login.html`. Os campos têm nomes como `perfil` e `identificador`, lidos pelo Python com `request.form.get(...)`.
3. Depois da validação, `session` guarda apenas o perfil e o identificador, sem senha. `redirect(url_for('inicio'))` leva ao painel correto.
4. `render_template()` combina o HTML com dados Python. Os trechos `{{ ... }}` mostram valores; `{% for ... %}` e `{% if ... %}` constroem listas e condições no HTML.
5. `templates/base.html` contém o layout reutilizado pelas outras páginas. `static/style.css` controla cores, tamanhos e adaptação a telas pequenas. `static/interface.js` faz confirmações e exibe os campos do tipo de escala selecionado.
6. `web_formularios.py` converte os valores dos formulários para o formato que as funções existentes esperam. Os cadastros e lançamentos são validados novamente no servidor antes de salvar.

Os formulários de alteração possuem um token de proteção vinculado à sessão. As rotas conferem o perfil e o ID. A recarga automática preserva o login enquanto a mesma janela do servidor estiver aberta. Encerrar a janela e iniciar outra sessão do servidor exige entrar novamente. O primeiro administrador é cadastrado pelo navegador quando o banco está vazio. As próximas contas são criadas pelo administrador na opção 5.

O login web bloqueia o perfil e usuário ou ID por 5 minutos na quinta tentativa incorreta. Antes do bloqueio, uma entrada bem-sucedida ou 5 minutos sem novas falhas limpa a contagem. O bloqueio fica no SQLite e vale entre abas e reinícios do servidor. Cada requisição autenticada compara a versão da senha da sessão com a credencial atual. Depois de trocar ou redefinir a senha, os acessos daquele usuário pedem um novo login.

As rotas de escalas e regras estão em `rotas_gestao.py`. Ponto e banco de horas estão em `rotas_ponto.py`, e remuneração e direitos em `rotas_folha.py`. As rotas compartilham as verificações de acesso em `web_acesso.py`.

No cadastro web de escalas, os sete dias aparecem em colunas com campos compactos. Entrada, saída e intervalo usam HH:MM (intervalo 01:00 = 60 minutos; 00:00 = sem pausa). O servidor converte a duração do intervalo para minutos antes de salvar. Dias de folga/DSR desabilitam os horários; 12x36 exibe apenas o plantão. Em telas menores, role a semana horizontalmente.

No frontend, seleção de funcionário e edição substituem as perguntas do terminal. A edição mostra os dados atuais e altera um campo por vez; exige confirmação. Escalas usam datas e horários HTML, convertidos para os formatos já usados pelo Operium. O ajuste diário e a correção de jornada mantêm suas regras anteriores, com autorização explícita para substituir um turno existente. A consulta da escala exibe os dias, total previsto e alertas básicos diários/de descanso; a avaliação semanal detalhada continua disponível na opção 9 do terminal.

As jornadas manuais completas e as marcações de ponto continuam sendo registros separados. A marcação manual acrescenta um evento. A prévia mensal usa o ponto, o banco de horas e os parâmetros da regra vigente em cada dia.

Para testar a interface sem usar seu banco real:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_frontend.py -v
```

Os sete testes cobrem renderização das páginas, perfis/permissões, proteção de formulários, cadastros, edição, status, senhas, escalas, regras, ajustes, jornadas e marcações. A pasta de teste temporária é criada dentro de `tests/` e removida no final.


### Complementos da Fase 4 e uso no frontend

As marcações originais agora são acrescentadas em `ponto_originais`, com ID estável, momento do registro e responsável. `ponto_tratamentos` guarda inclusões manuais, desconsiderações e classificações de ausência; `ponto_ocorrencias` guarda os retratos das conferências. Os registros dessas três tabelas não são atualizados ou apagados pelo salvamento geral e possuem gatilhos SQLite que rejeitam UPDATE/DELETE. Isso é proteção do protótipo contra alterações pelos fluxos comuns, não certificação REP-P ou proteção contra alguém com acesso irrestrito ao arquivo.

Bancos antigos são lidos normalmente e copiados para o novo formato na próxima gravação. A tabela `marcacoes` antiga é mantida como legado. Marcas antigas sem informação de responsável/momento são identificadas como legado desconhecido; os horários originais são preservados. A cópia `.db.bak` continua sendo criada antes do salvamento. Uma migração interrompida não oculta as marcações antigas.

**Como usar:** abra o ponto do funcionário pela opção 17. A tela oferece:

- **Salvar conferência deste período**: guarda totais, tolerâncias usadas, versão de regra, ocorrências e responsável. Conferências iguais consecutivas não são duplicadas; mudanças geram outro retrato, sem sobrescrever o anterior.
- **Desconsiderar marcação**: seleciona um evento e registra o motivo. O original continua visível, mas deixa de entrar no cálculo. Para corrigir um horário, desconsidere o errado e inclua um complemento na opção 16.
- **Classificar ausência / déficit**: Pendente, Injustificada, Abonada ou Atestado. Pendente não gera débito por ausência sem marcação; injustificada calcula o déficit. Abono/atestado retiram o déficit integral do dia, sem inventar horas trabalhadas. Não há upload de documentos ou abono parcial por horas nesta etapa.

Inclusões manuais na opção 16 guardam o usuário do administrador. O registro do funcionário, o complemento manual e os tratamentos disparam uma conferência automática da data e do dia anterior (para alcançar a virada da meia-noite). Para ausências em um período maior, use o botão de conferência do período. Consultar uma página não altera o banco. O funcionário pode consultar os próprios originais, tratamentos e conferências, mas não pode executar as ações administrativas.

Na opção 10, existem **Tolerância da diferença diária** e **Tolerância de entrada/saída**, em minutos inteiros de 0 a 60. Regras antigas usam 5 minutos como compatibilidade. A apuração informa a diferença inteira quando ela ultrapassa a tolerância. Trabalho sem escala aparece apenas para conferência.

A coleta permite os quatro tipos de evento mesmo quando a sequência está incorreta ou o minuto se repete: o fato é preservado e a apuração indica a inconsistência. Turnos inconsistentes não produzem diferença calculável até o tratamento; datas/horários inválidos, futuros, anteriores à admissão ou acesso de funcionário inativo ainda são recusados. O protótipo continua tratando um intervalo por turno; múltiplos intervalos incoerentes ficam registrados para conferência.

O formulário de regras, os novos fluxos administrativos e os históricos estão no frontend. O terminal mantém as marcações, complementos manuais com autor, regras/tolerâncias e salvamento das conferências administrativas. Desconsideração e classificação são feitas pela tela web.

Novos arquivos para estudar: `ponto_dados.py` reúne a persistência dos registros preservados; `ponto_tratamento.py` reúne tratamentos e conferências; `templates/tratamentos_ponto.html` apresenta esses recursos. As horas normais separadas, AFD/AEJ e adequação REP-P permanecem fora do escopo desta entrega.

### Banco de horas (Fase 5)

1. No Flask, cadastre o prazo de compensação na opção **10**, ou defina-o pela opção **11** se a versão existente estiver sem prazo. O prazo pode ser em dias corridos, meses de calendário ou até o fim do mês da jornada. Use o prazo do acordo que se aplica à empresa e à função. [CLT, art. 59](https://planalto.gov.br/ccivil_03/decreto-lei/del5452compilado.htm)
2. Abra **18 — Banco de horas**, selecione o funcionário e confira a data. A tela usa a apuração do ponto com a escala, as tolerâncias e os tratamentos daquela jornada.
3. Se houver excedente, informe quantos minutos vão para compensação. O restante fica encaminhado para pagamento de hora extra. Para encaminhar tudo, use zero. Se houver déficit apurado, confirme o débito integral.
4. Confira o saldo e os vencimentos. Entradas opostas de datas compatíveis são compensadas pela ordem de vencimento. O prazo inclui o próprio dia do vencimento. O saldo mostra somente os minutos no prazo, e a lista identifica o restante vencido.
5. Se corrigir o ponto depois do lançamento, estorne o original com um motivo e confira a data novamente. O lançamento e o estorno ficam no histórico.

O funcionário consulta a própria conta em **Meu banco de horas**. O módulo `banco_horas.py` calcula o saldo em minutos. A tabela `banco_horas` guarda cada lançamento com a data, a origem, o responsável, o vencimento e a referência à conferência do ponto. Ela é criada no primeiro salvamento em bancos anteriores. O lançamento para pagamento registra os minutos a encaminhar à folha.

Execute os testes da Fase 5 em um SQLite temporário.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_banco_horas.py -v
```

### Remuneração e direitos (Fases 6 e 7)

Abra **19 — Remuneração e direitos**, selecione um funcionário e escolha **Folha mensal**, **Férias**, **13º salário** ou **Rescisão**. Depois de calcular, use **Guardar prévia no histórico**. O SQLite preserva cada prévia e o funcionário pode consultar a própria conta em **Minha remuneração**.

- **Folha mensal.** Confira o salário da competência, a forma de remuneração e o calendário da escala. As horas extras vêm das destinações para pagamento da opção 18. A tabela de jornada permite conferir minutos extras noturnos e incidência em dobro ou somente do adicional. Informe os valores de DSR e de outras verbas quando a convenção ou a apuração do RH exigir outro cálculo.
- **Férias.** Informe o período contado desde a admissão, as faltas injustificadas, a média aplicável e os dias já usados. A prévia mostra o terço, o abono solicitado, os prazos e a dobra dos dias de gozo após o fim concessivo. Confira fracionamento, hipóteses de perda do período e rateio por competência com o RH.
- **13º.** Informe os valores variáveis conforme a parcela. Inclua os reflexos das horas extras habituais no DSR quando aplicáveis. A base de INSS fica separada do salário mensal. Use o ajuste de dezembro para comparar o novo total com a prévia baseada nas variáveis até novembro.
- **Rescisão.** Informe dias de saldo, férias adquiridas e vencidas, médias e base rescisória oficial do FGTS. Confira a projeção do aviso e o acordo aplicável. A simulação evita alterar a situação do funcionário.
- **Avisos.** A tela de ponto mostra excesso de jornada, intervalos, repouso e alterações na apuração. A edição registra justificativa, data e responsável quando houver redução salarial, aumento de carga ou mudança de jornada, regime ou admissão. São sinais para conferência. O motivo e a legislação aplicável determinam se houve irregularidade.

A prévia cobre vínculos urbanos CLT e de aprendizagem dentro dos casos descritos. Use folhas oficiais para verificar vínculos simultâneos, afastamentos, convenções, trabalho rural, regimes especiais, férias em mais de uma competência e cálculos rescisórios de exceção. O aplicativo guarda estimativas e valores informados. O recolhimento de guias e o envio ao eSocial ocorrem no fluxo oficial.

O INSS é parametrizado em `tabelas_inss.json`, com as portarias de 2025 e 2026. Adicione uma tabela oficial antes de calcular uma nova competência anual. A estimativa de IRRF usa os valores de 2026. A transição de jornada da EC 141/2026 e seus efeitos sobre divisor e repouso são consultados pela data. Confira o calendário e a norma coletiva nas semanas de transição, e revise as cautelares e regras especiais quando aplicáveis. [INSS](https://www.gov.br/inss/pt-br/direitos-e-deveres/inscricao-e-contribuicao/tabela-de-contribuicao-mensal/) · [Receita Federal](https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/tabelas/2026) · [EC 141/2026](https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc141.htm) · [Portaria MTE 2.041/2026](https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/2026/novembro/governo-federal-publica-portaria-com-regras-complementares-para-aplicacao-da-escala-5x2/)

Para estudar o código, comece por `folha.py` para a apuração mensal, `encargos.py` para rubricas e tributos, `direitos.py` para férias, 13º e rescisão, e `jornada_alertas.py` para a conferência do ponto.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_folha_direitos.py -v
```
