# Manual de uso do Operium — menus e exemplos

Versão conferida em 17/11/2026, na branch `codex/teste-ponto-fase4`, com o commit `141cd30`. Este manual descreve o comportamento do código atual. Exemplos numéricos servem para aprender e testar o programa, não como definição de direitos trabalhistas.

## 1. Entrar no sistema

Na pasta do projeto, execute:

```powershell
python main.py
```

A primeira tela oferece **1 — Entrar** e **2 — Sair**. Se ainda não houver administrador, oferece cadastrar o primeiro.

- Administrador entra com seu **usuário e senha**.
- Funcionário entra com seu **ID e senha** e precisa estar ativo.
- O sistema identifica o perfil após validar a senha. Se as mesmas credenciais corresponderem aos dois perfis, solicita a escolha.
- A senha do login não aparece durante a digitação. Digite e pressione Enter.
- São três tentativas por chamada de login; depois o sistema retorna ao menu de acesso.

As opções **1 a 17 são do menu do administrador**, exibido depois do login. O funcionário possui outro menu, com sete opções, explicado adiante.

## 2. Como preencher os campos

| Campo | Formato/exemplo |
|---|---|
| Data | `16/11/2026` — DD/MM/AAAA |
| Hora | `08:00` — HH:MM, formato de 24 horas |
| Salário | `2500,50` ou `2500.50`, sem separador de milhar |
| Intervalo em minutos | `60` significa uma hora |
| Confirmação | `s` para sim; `n` para não |
| Funcionário | Informe o ID mostrado na listagem, não o nome |
| Período | Início e fim inclusivos; até 366 dias |

Use `0` para cancelar apenas nos submenus que mostram essa opção. Nos demais, responda `n` na confirmação. `Ctrl+C` encerra o programa; operações já salvas permanecem no banco.

## 3. Entenda os três tipos de informação

| Informação | Como registrar | Como consultar | Exemplo |
|---|---|---|---|
| Escala planejada | 8; ajuste pela 12 | 9 | Deveria trabalhar das 08:00 às 17:00 com 60 min de intervalo |
| Jornada realizada manual | 14 | 15 | Gestor informa o turno completo e a pausa depois do trabalho |
| Marcações de ponto | Funcionário: 6; administrador: 16 | Administrador: 17; funcionário: 7 | Entrada 08:00, pausa 12:00, retorno 13:00, saída 17:00 |

**Lançar uma jornada pela opção 14 não cria marcações de ponto.** Ela aparece na 15, mas não alimenta a apuração da 17. Da mesma forma, bater ponto não cria automaticamente um registro para a opção 15. Para testar a Fase 4, use as marcações e a consulta 17.

## 4. Menu do administrador: opções 1 a 17

### 1 — Cadastrar Funcionário

Use para incluir uma pessoa no sistema.

O programa solicita, nesta ordem:

1. Nome.
2. CPF.
3. Data de nascimento.
4. Data de admissão.
5. Cargo.
6. Salário.
7. Carga semanal em horas.
8. Regime: `clt`, `pj`, `estagio`, `aprendiz`, `temporario` ou `outro`.
9. Jornada: `5x2`, `6x1`, `12x36` ou `horista`.
10. Senha inicial do funcionário e confirmação, com pelo menos oito caracteres e não composta só por espaços.

**Resultado:** funcionário ativo, com ID numérico automático. Anote o ID para usar na busca e no login. O cadastro é salvo ao concluir; não existe uma confirmação geral adicional no final.

**Validações:** nome/cargo não vazios; CPF com dígitos verificadores válidos e sem duplicidade, inclusive entre inativos; nascimento anterior a hoje; admissão não anterior ao nascimento; salário positivo; carga positiva até 168h, limite físico usado na validação. Esse limite de cadastro não determina a jornada permitida: os parâmetros da empresa são cadastrados na opção 10.

Pessoas com o mesmo nome podem ser cadastradas. Regime e jornada são campos diferentes: por exemplo, regime `clt` e jornada `5x2`.

### 2 — Listar Funcionários

Mostra uma lista resumida com **ID, nome e status**, incluindo inativos. Não pede filtros nem altera dados. Use para descobrir o ID antes das outras operações.

### 3 — Buscar Funcionário

Digite o ID. O programa mostra os dados pessoais e contratuais, como CPF, nascimento, cargo, salário, carga, regime, jornada e admissão. Não mostra a senha.

Se o ID não existir, informa “Funcionário não encontrado!”. A busca é por ID, não pelo nome.

### 4 — Editar Funcionário

Escolha o funcionário pelo ID e depois um campo:

| Subopção | Campo |
|---|---|
| 1 | Nome |
| 2 | Cargo |
| 3 | Salário |
| 4 | Carga semanal |
| 5 | Regime |
| 6 | Jornada |
| 7 | Admissão |
| 8 | Nascimento |
| 9 | CPF |
| 0 | Cancelar |

O sistema mostra o valor atual, solicita e valida o novo valor e pede confirmação. Apenas um campo é alterado por vez; entre novamente para editar outro.

**Exemplo:** opção 4 do menu principal → ID → subopção 2 → novo cargo → `s`.

A admissão não pode ficar depois de uma escala ou jornada manual já cadastrada. A versão atual não faz essa mesma conferência contra todas as marcações de ponto ao editar a admissão; evite mudanças incompatíveis com marcações existentes.

Alterar carga ou tipo de jornada **não reconfigura as escalas antigas**. Para novos períodos, use a opção 8. Esta edição não registra histórico salarial. Para status, use 7; para senha, use 13.

### 5 — Cadastrar Novo Administrador

Informe usuário, senha e confirmação. O usuário não pode estar vazio nem repetir outro, desconsiderando maiúsculas/minúsculas. Nesta versão, a senha desse cadastro exige quatro caracteres; diferentemente do login, este formulário usa entrada visível no terminal.

A nova conta pode acessar todas as opções administrativas. Cadastro de administrador não cria um funcionário. Concluído o preenchimento, a conta é salva.

### 6 — Sair (logout)

Encerra a sessão do administrador e volta à tela inicial. Não apaga cadastros. Para fechar o programa, escolha **2 — Sair** na tela inicial.

### 7 — Inativar / reativar funcionário

Selecione o ID. Se estiver ativo, o programa propõe inativar; se estiver inativo, propõe reativar. Confirme com `s`.

O cadastro e os registros anteriores permanecem guardados. Um funcionário inativo não consegue fazer login nem receber novas escalas, ajustes, jornadas ou marcações pelos fluxos atuais. O administrador continua podendo consultar seus dados. A inativação não registra uma data de desligamento nem calcula rescisão.

### 8 — Cadastrar escala por período

Define **o que está previsto**, sem registrar trabalho realizado.

1. Selecione um funcionário ativo.
2. Informe início e fim da escala.
3. Informe empresa e categoria; use os mesmos nomes cadastrados nas regras da opção 10.
4. Configure os dias e horários conforme a jornada do funcionário.
5. Confira o resumo e confirme o salvamento.

**Para 5x2, 6x1 e horista:** em cada dia da semana, de segunda a domingo, escolha:

- `1 — Trabalho`: informar entrada, saída e intervalo não trabalhado em minutos.
- `2 — Folga`: nenhum horário é solicitado.
- `3 — DSR`: identifica o descanso semanal remunerado no planejamento; não calcula pagamento.

5x2 exige cinco dias de trabalho; 6x1 exige seis. Horista permite uma configuração semanal própria com ao menos um dia trabalhado. Todos esses modelos exigem ao menos um DSR identificado.

**Exemplo 5x2:** segunda a sexta, 08:00–17:00 com 60 minutos de intervalo; sábado folga; domingo DSR. São 8h líquidas por dia e 40h na semana.

**Para 12x36:** a data inicial é o primeiro plantão. Informe um turno com 12h entre entrada e saída; o sistema repete a entrada a cada 48h. O intervalo é descontado: 19:00–07:00 com 60 minutos de pausa gera 11h líquidas.

Saída menor que entrada significa dia seguinte. Não são aceitas escalas sobrepostas para o mesmo funcionário nem início anterior à admissão. Uma configuração pode começar no meio da semana; no modelo semanal, os horários são aplicados pelo dia da semana dentro do período.

### 9 — Consultar jornada e escala planejada

Informe ID, início e fim. Mostra os dias previstos de trabalho, folga, DSR, horários, intervalos e totais. Também informa dias sem escala e alertas relacionados às regras cadastradas.

Os totais semanais usam segunda a domingo. Semanas parciais não recebem a mesma avaliação de limite semanal. Uma diferença entre carga contratual e total da semana é um alerta para conferência, especialmente em ciclos 12x36.

**Esta consulta não usa marcações reais.** Mesmo sem ninguém bater ponto, ela consegue mostrar o planejamento.

### 10 — Cadastrar versão de regras

Define parâmetros que os relatórios usam para conferir as jornadas. Informe empresa, categoria, início e fim de vigência e os campos abaixo.

| Campo | O que preencher / efeito atual |
|---|---|
| Limite diário | Horas trabalhadas por dia; acima disso pode aparecer alerta |
| Limite semanal | Horas por semana; usado na consulta do planejamento |
| Intervalo mínimo | Minutos de pausa exigidos pela configuração |
| Exigir intervalo quando horas excederem | Limiar em horas: a comparação usa “maior que”, não “maior ou igual” |
| Descanso mínimo entre turnos | Horas de descanso para comparação entre jornadas |
| Descanso contínuo para DSR | Horas; conferência básica no planejamento |
| Adicional de hora extra | Percentual; armazenado, sem cálculo de pagamento nesta versão |
| Limite diário de horas extras | Horas acima do limite diário; pode gerar alerta de excedente |
| Adicional noturno | Percentual; armazenado, sem cálculo financeiro nesta versão |
| Divisor mensal | Automático pela carga semanal ou específico para uma escala. Informe um divisor positivo no modo específico. |
| Referência do acordo/convenção ou observação | Texto obrigatório para identificar a origem da configuração |

**Vigência** é o intervalo de datas em que aquela regra se aplica. A seleção é feita por empresa, categoria e data; a escala precisa usar a mesma combinação de empresa/categoria. Maiúsculas e minúsculas são normalizadas, mas nomes diferentes não são associados automaticamente.

Não pode haver sobreposição de vigência para o mesmo grupo. Cada cadastro recebe uma versão nova. Não há submenu para editar ou apagar uma versão existente.

Não há valores legais preenchidos automaticamente. Para testes, use um grupo claramente identificado como fictício; para uso real, os parâmetros precisam ser definidos conforme as regras aplicáveis à empresa.

### 11 — Consultar regras

Lista todas as versões cadastradas, mostrando empresa, categoria, vigência, parâmetros e referência. Não exige ID nem altera valores.

Use para conferir se existe uma regra para o período e se o nome da empresa/categoria coincide com a escala.

### 12 — Ajustar um dia / informar feriado

Modifica apenas uma data dentro de uma escala já existente.

1. Selecione o ID e a data.
2. Confira a configuração atual.
3. Escolha `1 — Trabalho`, `2 — Folga`, `3 — DSR` ou `0 — Cancelar`.
4. Se escolher trabalho, informe o turno e o intervalo.
5. Responda se é feriado na localidade.
6. Informe o motivo e confirme.

**Exemplo:** numa terça-feira que normalmente seria trabalhada, escolher folga por compensação. Os outros dias continuam com o padrão anterior.

Se fizer novos ajustes na mesma data, o último prevalece; os anteriores ficam registrados. Marcar “feriado” é uma informação sobre a data: **não cria pagamento em dobro nem adicional automático**. O funcionário precisa estar ativo.

### 13 — Definir / redefinir senha do funcionário

Selecione o ID, confirme a intenção e informe uma nova senha com pelo menos oito caracteres, seguida da confirmação.

Use quando o funcionário esquecer a senha ou tiver sido cadastrado antes da existência do login. Não exige a senha antiga. Não muda ID nem status; um inativo continua sem acesso.

**Esta opção não redefine senha de administrador.** Para recuperação local de administrador, feche o Operium e execute `python recuperar_acesso.py`, quando esse utilitário estiver disponível na máquina.

### 14 — Registrar / corrigir jornada realizada

Lançamento manual de **um turno completo** pelo administrador, depois que ele já terminou.

1. Selecione o ID e a data de entrada.
2. Se já existir lançamento nessa data, confira-o e autorize a correção.
3. Informe entrada e saída.
4. Responda se houve intervalo; se sim, informe saída para pausa e retorno.
5. Informe uma observação opcional.
6. Confira os horários e as horas líquidas; confirme.

**Exemplo:** entrada 08:00, saída 17:00, pausa 12:00–13:00 → 8h trabalhadas.

A correção substitui o lançamento da mesma data, sem somar os dois. O programa rejeita intervalos fora do turno, jornadas ainda não encerradas, anteriores à admissão ou sobrepostas a outro lançamento. Aceita um turno menor que 24h e um intervalo por data de entrada. Funcionário precisa estar ativo.

**O registro aparece na opção 15, não na 17.** Não é uma forma de consertar uma marcação errada do ponto eletrônico.

### 15 — Consultar jornadas realizadas

Informe ID e período. Mostra os turnos completos lançados pela opção 14, intervalos, observações e total realizado.

Datas sem lançamento não são tratadas como faltas nessa consulta. Ela não calcula saldo acumulado nem incorpora as marcações da Fase 4.

### 16 — Registrar marcação de ponto manual

Lança **um evento por vez**, útil quando houve esquecimento de uma marcação.

1. Selecione o funcionário ativo.
2. Confira as últimas marcações.
3. Informe a data e a hora do evento.
4. Escolha o tipo:

| Subopção | Tipo |
|---|---|
| 1 | Entrada |
| 2 | Saída para intervalo |
| 3 | Volta do intervalo |
| 4 | Saída |

5. Informe o motivo obrigatório.
6. Confira e confirme.

**Exemplo:** para registrar um dia completo com pausa, execute essa opção quatro vezes: entrada 08:00, saída para pausa 12:00, volta 13:00 e saída 17:00. Depois consulte a opção 17.

As marcações manuais aparecem identificadas como `[manual]` e ficam em tratamentos separados, com autor e momento de registro. São recusados horários futuros ou anteriores à admissão. Repetições no mesmo minuto e sequências inconsistentes agora são preservadas e sinalizadas para tratamento na tela web.

No turno noturno, informe a **data real de cada evento**: entrada em 16/11 às 22:00 e saída em 17/11 às 06:00. A apuração reúne esse turno na data da entrada.

Apesar de servir para suprir esquecimentos, esta opção **adiciona uma marcação; não edita nem exclui uma marcação existente**. Para intervalo esquecido, é possível inserir saída para pausa e depois retorno em dois lançamentos; o dia fica com pendência até completar os dois.

### 17 — Consultar ponto e ocorrências

Informe ID e período. O programa reúne as marcações do funcionário, monta turnos e compara com a escala e a regra vigente.

| Informação | Significado |
|---|---|
| Previsto | Minutos de trabalho planejados na escala, descontada a pausa |
| Realizado | Minutos líquidos dos turnos completos de ponto |
| Diferença | Realizado menos previsto, quando a apuração permite calcular |
| Extra | Diferença positiva acima da tolerância do programa |
| Débito | Diferença negativa acima da tolerância do programa |
| Ocorrências | Mensagens que indicam divergências ou dados incompletos |

As tolerâncias de diferença diária e de entrada/saída são configuráveis no menu 10. Regras antigas usam 5 minutos para compatibilidade; os valores podem variar por vigência. Uma diferença de +4 min não gera extra; +6 min gera 6 min de extra, não apenas 1 min. A configuração descreve o comportamento do protótipo, não uma conclusão sobre pagamento devido.

Exemplos de ocorrências: atraso, entrada antecipada, saída antecipada/tardia, pausa curta, descanso insuficiente, limite diário excedido, turno sem saída, intervalo sem retorno, ponto em folga/DSR ou em dia sem escala.

**Cuidados ao interpretar:**

- Turnos incompletos não têm suas horas estimadas até o momento atual; podem aparecer com realizado zero e uma ocorrência.
- Dia passado com trabalho previsto e sem marcação gera pendência. Para gerar débito por essa ausência, o administrador deve classificá-la como injustificada; abono/atestado retiram o déficit do dia.
- Sem escala, não há referência adequada para comparar. Trabalho sem escala não gera extra/débito automaticamente; primeiro confira e cadastre o planejamento adequado.
- Sem regra vigente, aparece aviso e os limites daquela regra não são avaliados.
- O total “previsto neles” se refere aos dias com diferença calculável, não necessariamente a todas as datas escolhidas.
- Extra/débito são apurações informativas. Não há crédito automático em banco de horas nem cálculo financeiro de salário/adicionais.

## 5. Menu do funcionário

O funcionário vê apenas os próprios dados. Não precisa selecionar outro ID depois do login.

| Opção | Uso |
|---|---|
| 1 — Meus dados | Consulta cadastro e contrato; não edita |
| 2 — Minha escala | Pede período e mostra planejamento, como a opção 9 administrativa |
| 3 — Trocar minha senha | Exige senha atual, nova senha, repetição e confirmação |
| 4 — Sair | Volta à tela de acesso |
| 5 — Minhas jornadas realizadas | Consulta os lançamentos completos feitos pelo administrador na opção 14 |
| 6 — Bater ponto | Usa a data/hora do computador e pede confirmação |
| 7 — Meu ponto | Pede período e mostra marcações, apuração e ocorrências, como a opção 17 administrativa |

### Como usar “6 — Bater ponto”

A sequência usual é:

```text
Entrada → Saída para intervalo → Volta do intervalo → Saída
```

Também é possível entrada → saída, quando não houve intervalo. O programa oferece os próximos tipos permitidos. Quando só há um, ele já o seleciona e pede confirmação; quando há mais de um, mostra uma lista numerada. Esses números são da lista exibida naquele momento, não necessariamente os números fixos da opção 16.

A data/hora é capturada ao entrar na função, sem segundos. Confirme prontamente. O menu do funcionário usa o horário atual. Dois eventos no mesmo minuto ficam preservados e sinalizados para conferência. Para simular um dia inteiro sem esperar, use a opção 16 do administrador com horários passados.

Depois de uma marcação não encerrada muito antiga, a função pode liberar nova entrada: a verificação de próximos tipos usa 24h desde a última marcação. A montagem dos turnos usa 24h desde a entrada. Esse caso de turno longo/esquecido merece conferência no relatório; não use isso como procedimento normal de correção.

## 6. Exercício guiado: testar um dia completo

Use dados de teste separados dos registros reais. Os números abaixo são um cenário didático e não um perfil trabalhista recomendado. Nenhum registro é criado simplesmente por ler este manual.

1. **Opção 1:** cadastre um funcionário de teste, com nascimento/admissão coerentes e admissão até 16/11/2026. Informe CPF válido e não repetido. Escolha jornada 5x2, carga 40 e anote o ID. O ID não será necessariamente 1.
2. **Opção 10:** cadastre uma regra para empresa `Teste Manual` e categoria `Equipe Demo`, vigente de 16/11/2026 a 22/11/2026. Se já existir uma nesse grupo/período, consulte pela 11 ou use outro nome de grupo.
3. Para o exercício, informe limite diário `8`, semanal `40`, intervalo mínimo `60`, exigir intervalo acima de `6`, descanso entre turnos `11`, DSR `24`, percentual extra `50`, limite extra `2` e noturno `20`. Escolha o divisor automático ao responder `n` à pergunta sobre divisor específico por escala. Informe tolerância diária `5`, tolerância de entrada/saída `5` e referência `Cenário fictício de teste`. Confirme.
4. **Opção 8:** crie escala de 16/11/2026 a 22/11/2026 para o ID, com exatamente a mesma empresa/categoria. Segunda a sexta: trabalho 08:00–17:00, intervalo 60. Sábado: folga. Domingo: DSR. Confirme.
5. **Opção 9:** consulte esse período. O total da semana deve ser 40h; o de segunda-feira, 8h.
6. **Opção 16:** registre para 16/11/2026 as quatro marcações 08:00 (entrada), 12:00 (saída para intervalo), 13:00 (volta), 17:00 (saída), com motivo `Teste do manual` em cada uma. A data é passada em relação à elaboração deste manual.
7. **Opção 17:** consulte somente 16/11/2026. Esperado: previsto 08h00, realizado 08h00 e diferença 00h00, considerando apenas esses dados.
8. **Opção 15:** consulte a mesma data. Se não fez lançamento pela 14, não haverá jornada manual nessa consulta. Isso demonstra que os dois módulos são separados.
9. **Opção 6 administrativa:** faça logout. Entre com ID/senha do funcionário e use sua opção 7 para conferir o mesmo ponto.

Para um segundo cenário, registre em outro dia passado e planejado: entrada 08:10, pausa 12:00–13:00 e saída 17:00. São 7h50 trabalhadas, diferença -10 min, débito informativo de 10 min e ocorrência de atraso, desde que não existam outros turnos/ajustes alterando o cenário.

## 7. Problemas comuns

| Mensagem ou dúvida | O que conferir |
|---|---|
| Funcionário não encontrado | Use o ID numérico mostrado na opção 2 |
| Sem regra vigente | Empresa, categoria e datas da regra devem corresponder à escala |
| Sem escala | Cadastre pela 8 um período que inclua o dia consultado |
| Escala sobreposta | Já existe período para o funcionário; para uma exceção diária use 12 |
| CPF inválido | O programa confere os dígitos verificadores; um número aleatório de 11 dígitos pode ser recusado |
| Já existe marcação no mesmo minuto | Aguarde outro minuto no ponto atual; não repita o evento |
| Sequência inválida | Confira a ordem entrada/pausa/retorno/saída na opção 17 |
| Jornada aparece na 15, mas não na 17 | Foi lançada pela 14 e não é marcação de ponto |
| Realizado zero com entrada registrada | Turno ainda não está completo; consulte as ocorrências |
| Senha parece não digitar | A entrada de senha no login fica oculta; pressione Enter ao terminar |

## 8. Salvamento e limites desta versão

Os dados ficam em `dados/operium.db`. Aguarde a mensagem de salvamento ao concluir uma alteração. Consultas não exigem um botão de salvar. O banco é recuperado ao reabrir o programa; use uma instância do Operium por vez.

O menu atual ainda não oferece folha de pagamento, férias, 13º, saldo acumulado de banco de horas, exclusão/edição de marcações individuais ou edição de versões de regras existentes. As opções 14 e 16 possuem comportamentos diferentes de correção, conforme explicado acima.

Na validação deste commit, os testes de ponto passaram, mas o teste de tratamento de banco corrompido falhou: o código atual não trata esse erro do SQLite na inicialização. Isso é uma pendência técnica; não tente contorná-la apagando o banco. As mensagens antigas que citam `.pkl` nesse erro não representam o armazenamento principal atual.

## 9. Onde cada grupo do menu está implementado

| Arquivo | Responsabilidade |
|---|---|
| `main.py` | Menu administrativo, menu do funcionário e salvamento após ações |
| `acesso.py` | Login geral e identificação do perfil |
| `funcionarios.py` | Cadastro, busca, edição, status e senhas de funcionários |
| `administrador.py` | Cadastro de administradores |
| `escalas.py` | Opções 8, 9 e 12 |
| `regras.py` | Opções 10 e 11 |
| `registros_jornada.py` | Opções 14 e 15 |
| `ponto.py` | Opções 16 e 17; opções 6 e 7 do funcionário |
| `jornada.py` | Funções comuns de datas, horários e duração |
| `armazenamento.py` / `schema.sql` | Leitura, gravação e estrutura do SQLite |


## Atualização dos itens parciais da Fase 4

Na tela web de ponto há ações para salvar conferência, desconsiderar um evento sem apagá-lo e classificar ausência/déficit (Pendente, Injustificada, Abonada, Atestado). Os originais, os tratamentos e as conferências anteriores ficam visíveis abaixo da apuração. Marcações e tratamentos novos geram uma conferência automática; para um intervalo maior de datas, use Salvar conferência deste período. A coleta não limita mais os tipos pela sequência esperada: inconsistências passam a gerar alertas. Para mais detalhes e limitações, consulte a seção Complementos da Fase 4 no README.
