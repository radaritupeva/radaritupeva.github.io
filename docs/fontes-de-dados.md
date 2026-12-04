# Fontes de dados da Câmara de Itupeva

Levantamento feito em 03/12/2026 para o Radar Itupeva. Descreve onde estão, no portal oficial da Câmara, os dados de presença, propostas e votos de cada vereador, e como baixá-los automaticamente.

## Resumo

- A Câmara usa o **SAPL 2.x** (versão antiga, sobre Zope) em `http://sapl.itupeva.sp.leg.br/sapl`. **Não há API REST** (`/api/` responde 404).
- **Presença**: disponível em HTML estruturado, por sessão, de 2017 até hoje.
- **Propostas e votos**: o cadastro de matérias do SAPL parou em fevereiro/março de 2021, e as sessões recentes não têm Ordem do Dia cadastrada. Os dados atuais só existem no **texto das atas em PDF**, publicadas no próprio SAPL para cada sessão.
- As atas trazem votação nominal (voto de cada vereador) nos projetos. Requerimentos são votados de forma simbólica: a ata registra só o resultado ("aprovado por unanimidade de 10 votos").
- A prova de conceito em [scraper/poc_vereador.py](../scraper/poc_vereador.py) junta as duas fontes e gera um JSON por vereador, com link oficial em cada item.

## Mapa das fontes

| Dado | Onde está | Formato | Situação |
|---|---|---|---|
| Vereadores (nome parlamentar, partido, ativo) | `consultas/parlamentar/parlamentar_index_html` | HTML | Atualizado (13 vereadores, 15ª legislatura) |
| Nome completo (civil) | `consultas/parlamentar/parlamentar_mostrar_proc?cod_parlamentar=N` | HTML | Atualizado. Necessário para ligar o vereador às votações nominais |
| Datas das sessões | `consultas/sessao_plenaria/sessao_plenaria_index_html` (campo `lst_dat_sessao`) | HTML | De 01/01/2017 até a sessão mais recente |
| Sessão de uma data | `consultas/sessao_plenaria/index_html?dat_sessao_sel=DD/MM/AAAA` | HTML | Dá o `cod_sessao_plen`; pode haver mais de uma sessão por data |
| Detalhe e presença da sessão | `consultas/sessao_plenaria/agenda_sessao_plen_mostrar_proc?cod_sessao_plen=N&dat_sessao=DD/MM/AAAA` | HTML | Lista "Nome/Partido" dos presentes. Sem `dat_sessao`, a página dá erro |
| Ata da sessão | `sapl_documentos/ata_sessao/N_ata_sessao` | PDF com texto | Indicações, requerimentos, Ordem do Dia e votações nominais |
| Matérias (proposituras) | `consultas/materia/materia_mostrar_proc?cod_materia=N` | HTML | Só até cerca de `cod_materia=1104` (início de 2021) |
| Pesquisa de matérias | `generico/materia_pesquisar_proc` | HTML | Fora do ar: responde HTTP 503 imediatamente |
| Foto do vereador | `sapl_documentos/parlamentar/fotos/N_foto_parlamentar` | JPEG | Atualizado. Só responde por http: o robô copia e reduz a foto para o site, que é servido por https |
| Subsídio dos vereadores | `https://www.itupeva.sp.leg.br/subsidios.php` (site da Câmara, fora do SAPL) | HTML (lista Ano / Valor) | Em 03/12/2026, só até 2023 (valor de 2023: R$ 10.128,90). Não informa a periodicidade nem separa vereador de presidente. A pesquisa de normas do SAPL (onde estaria a resolução do subsídio) responde HTTP 503, e o portal da transparência exige navegação interativa. |
| Autoria por vereador | `consultas/parlamentar/proposicao/index_html?cod_parlamentar=N` | HTML | Vazia para a legislatura atual |

Todos os caminhos acima são relativos a `http://sapl.itupeva.sp.leg.br/sapl/`.

### Sistemas descartados

- **SIPWeb** (`sistemas.itupeva.sp.leg.br:8080/sipweb/`): o portal o anuncia em "Processos Legislativos", mas é o sistema de RH e folha de pagamento da Fiorilli (holerite, perícia, concurso). Não tem dados legislativos.
- **Portal principal** (`www.itupeva.sp.leg.br`): as páginas `sessoes.php` e `processos.php` só apontam para o SAPL e para o SIPWeb.
- **`camaraitupeva.p2.eti.br`**: intranet.
- **HTTPS do SAPL**: o certificado não é reconhecido como confiável. O próprio portal da Câmara publica os links em HTTP, então a coleta usa HTTP. Isso deve constar na página "Sobre os dados" do site.

## Como as atas registram cada dado

**Presença.** A ata registra a presença duas vezes: no início da sessão ("constatou-se a presença de 09") e na chamada nominal da Ordem do Dia, com "(PRESENTE)" ou "(AUSENTE)" ao lado de cada nome. Na sessão de 04/11/2026, por exemplo, havia 9 presentes no início e 11 na chamada. A lista de presença do SAPL costuma coincidir com a chamada, mas nem sempre: em 06/10/2026 ela inclui Ezequiel Alves de Oliveira, que aparece como "(AUSENTE)" na chamada. O Radar usa a chamada (ver "Decisões tomadas").

**Indicações.** São lidas em grupos por autor:

```text
INDICAÇÕES: 483 A 485. AUTORIA: VEREADOR CESAR FARALI INDICA: ... INDICA: ... INDICA: ...
```

Trazem rua e bairro, o que serve à busca por bairro prevista na especificação. Os números vêm por faixa ("483 A 485"). Quando a quantidade de itens bate com a faixa, o número de cada indicação é inferido pela ordem, e o JSON marca isso (`numero_inferido_pela_ordem`).

**Requerimentos.**

```text
REQUERIMENTO Nº. 170/2026, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, SOLICITANDO ...
O PRESIDENTE: ... APROVADO POR UNANIMIDADE DE 10 (DEZ) VOTOS.
```

Há também requerimentos coletivos ("dos nobres vereadores signatários"), que não têm como ser atribuídos a um vereador.

**Votação nominal na Ordem do Dia.**

```text
SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES ... APROVO, REJEITO OU ME ABSTENHO.
A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (AUSENTE); EDUARDO RODRIGO CUSTÓDIO - PL (APROVO); ...
O PRESIDENTE: EM VOTAÇÃO, APROVADO POR UNANIMIDADE DE 10 (DEZ) VOTOS.
```

Nas votações nominais aparece o **nome civil**, não o nome parlamentar.

## Armadilhas encontradas

- **Três formas de nome.** Nome parlamentar ("Josi Moura"), nome civil ("Gelzileide de Araujo Moura") e às vezes um misto ("Everaldo (Primo do Hortênsia)"). O SAPL dá os dois primeiros. O script liga cada nome a exatamente um vereador e emite alerta se houver ambiguidade.
- **Grafias diferentes.** "Francisco Rodrigues da Costa" (SAPL) e "Francisco Rodrigo da Costa" (ata); "Márcio Gallo" e "Marcio Galo". O script usa comparação aproximada, com limite alto.
- **Nome de uma palavra só.** Às vezes a ata traz só "VEREADOR PRIMO" ou "VEREADOR CHICÃO". O robô liga esse nome apenas quando a palavra é igual à primeira palavra do nome de um único vereador (Primo do Hortênsia, Chicão do Direto). Nos demais casos, não liga por trecho de nome nem por semelhança. A auditoria mostra esses casos como pendentes de confirmação (decisão de dezembro de 2026).
- **Erros de digitação nas atas.** Partido trocado ("PSB" por "PSD"), ordinal repetido (dois itens "SEXTO") e "(PRESENTE)" duplicado. Os três casos estão na ata da sessão de 04/11/2026 (`ata_sessao/301_ata_sessao`).
- **Formato que varia entre atas.** Às vezes há vírgula depois de "ITEM DA ORDEM DO DIA", às vezes não; existem ordinais compostos ("DÉCIMO PRIMEIRO"). Casos vistos nas atas de 2026, todos tratados pelo robô e pela auditoria:
  - a chamada e as votações são lidas por "O SECRETÁRIO:" em vez de "A SECRETÁRIA:" (26/05, 12/06 e 01/09);
  - votos sem o partido: "CÉSAR ADRIANI FARALI (APROVO)" (24/02);
  - parêntese não fechado: "MARCIO ALVES DOS SANTOS - REPUBLICANOS (AUSENTE;" (01/09);
  - nova chamada no meio de um item, "para continuar a Ordem do Dia", quando um vereador chega atrasado (30/06). Ela não substitui a chamada do início, que é a que vale para a presença;
  - "APROVO POR UNANIMIDADE" no lugar de "APROVADO" (30/06) e "DOA NOBRE VEREADOR" (26/05);
  - autoria com cargo: "VEREADOR PRESIDENTE MARCÃO MARCHI" (10/02);
  - autoria conjunta: "DOS NOBRES VEREADORES EZEQUIEL ALVES E CHICÃO DO DIRETO";
  - item retirado da pauta sem o nome do projeto: "SÉTIMO ITEM DA ORDEM DO DIA O PROJETO FOI RETIRADO DA PAUTA" (25/08). O robô emite alerta e não cria matéria.
- **Formatos vistos nas atas de 2025**, também tratados pelo robô e pela auditoria (decisões de dezembro de 2026):
  - sessão presidida por uma vereadora: "A PRESIDENTE:" no lugar de "O PRESIDENTE:";
  - lista de votos sem "A SECRETÁRIA:" antes dela (a instrução termina em "OU ME ABSTENHO.");
  - votos e presenças sem ";" entre um nome e outro, parêntese duplicado ("UNIÃO ((PRESENTE)") e o cabeçalho do PDF ("- Itupeva -SP") no meio de um nome ou de um título;
  - "MINDICA:" colado ao nome do autor de uma indicação;
  - votação nominal de requerimento antes da Ordem do Dia (09/09 e 04/11/2025). Ela entra nas votações nominais, ligada ao requerimento, com o rótulo "Votação de requerimento, antes da Ordem do Dia";
  - item da Ordem do Dia sem número ("O PRESIDENTE: TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO...", 16/04/2025). Ele entra como item, com o rótulo "Item da Ordem do Dia sem número na ata";
  - vários itens votados juntos ("PRIMEIRO AO TERCEIRO ITEM ... ENGLOBADAMENTE", 12/08/2025; "PRIMEIRO AO NONO ITENS", 22/05/2025). Cada projeto listado vira um item, com o mesmo resultado e o rótulo "Votado em conjunto com outros itens". Se a quantidade de projetos não bater com a faixa, o robô emite alerta e não cria os itens;
  - a eleição da Mesa Diretora na posse (01/01/2025) é o "único item" da Ordem do Dia, mas não é matéria: fica fora das matérias e das contagens;
  - erros de digitação: "O PRESIDNETE:" (12/08/2025) e "PROJETO DE Nº 1.110", sem "LEI" (22/05/2025; o robô mantém o texto da ata, e a matéria fica no grupo Outros).
- **Vetos.** "VETO PARCIAL À REDAÇÃO FINAL DO PROJETO DE LEI 1.819" (sem "Nº") é a votação do veto do prefeito, não a do projeto. O robô cria uma matéria própria, do tipo Veto, com autoria do Executivo.
- **Extração de PDF.** Em pelo menos um grupo de indicações a quantidade de itens não bate com a faixa de números. Nesses casos o número individual fica vazio.
- **Tipos de sessão.** O SAPL lista também audiências públicas. Elas não entram na contagem de presença. A lista de presença de uma audiência pode trazer só pessoas que não são vereadores em exercício (sessão 283, de 2026).
- **Cadastro do SAPL.** A sessão de 2026 aparece como "1ª Sessão Legislativa", mas a ata diz "segundo ano da 15ª legislatura".

## Prova de conceito

Ambiente: Python 3.12 em `C:\Tools\python-envs\itupeva`, com `pypdf` (ver [requirements.txt](../requirements.txt)).

```powershell
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\poc_vereador.py --listar
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\poc_vereador.py --vereador "Josi Moura" --sessoes 6
```

Saída em `dados/poc/<vereador>.json`, com:

- `sessoes`: presença em cada sessão, com link para a página da sessão e para a ata;
- `indicacoes`, `requerimentos`, `votos_nominais`: cada item com a URL da ata de origem;
- `calculos_do_radar`: contagens e percentuais, marcados como cálculo próprio;
- `alertas`: anomalias encontradas na leitura.

Cuidados implementados:

- intervalo de um segundo entre requisições e User-Agent identificando o projeto;
- cache local em `.cache/` para não baixar a mesma página duas vezes;
- nova tentativa em caso de erro 503;
- validação: lista de vereadores incompleta ou bloco de presença ausente interrompe a coleta sem gravar nada;
- gravação atômica do JSON.

Resultado em 6 sessões (de 22/09/2026 a 17/11/2026, uma delas audiência pública), conferido contra o texto das atas:

| Vereador | Presença (deliberativas) | Indicações | Requerimentos | Votos nominais |
|---|---|---|---|---|
| Josi Moura | 5/5 | 13 | 10 | 18 |
| Juba | 4/5 | 5 | 0 | 18 |
| Osvando | 5/5 | 5 | 0 | 18 |

Em cada ata, a quantidade de votos lidos é igual à quantidade de "(APROVO)", "(REJEITO)" e "(ME ABSTENHO)" no texto, e todos os 35 nomes distintos encontrados correspondem a um único vereador.

## Prefeitura (TCE-SP)

Levantamento de 04/12/2026. O site da Prefeitura (`itupeva.sp.gov.br`) tem um portal da transparência interativo (sistema da Citynex, em Oracle APEX), sem download de dados, e uma lista de licitações em HTML (1.316 itens, sem exportação). Não há seção de dados abertos nem plano de metas publicado. A fonte usada é o TCE-SP:

| Dado | Endereço | Formato | Situação |
|---|---|---|---|
| Totais do município por ano | `https://transparencia.tce.sp.gov.br/municipio/itupeva/<ano>` | HTML | "Receita Total" e "Despesa Total" (despesa empenhada, todos os órgãos). Usados na conferência |
| Receita detalhada | `https://transparencia.tce.sp.gov.br/sites/default/files/csv/receitas-itupeva-<ano>.zip` | CSV (`;`, Latin-1) | Um lançamento por linha, com órgão, mês, fonte de recurso e a classificação da receita em níveis (categoria, subcategoria, ..., `ds_dd2`). Deduções vêm negativas |
| Despesa detalhada | `https://transparencia.tce.sp.gov.br/sites/default/files/csv/despesas-itupeva-<ano>.zip` | CSV (`;`, Latin-1) | Cerca de 2,8 MB compactado. Eventos: Empenhado, Anulação, Valor Liquidado, Valor Pago ("Reforço" não apareceu em 2025 nem em 2026, mas o robô o soma ao empenhado se aparecer). Traz credor, função, subfunção, programa, ação, fonte, modalidade de licitação, elemento e histórico |
| API | `https://transparencia.tce.sp.gov.br/api/json/despesas/itupeva/<ano>/<mês>` (e `receitas`) | JSON | Sem autenticação. Não traz função nem elemento. A página da API diz 2014 a 2019, mas 2024 e 2026 responderam |
| Painel de obras | `https://paineldeobras.tce.sp.gov.br/` | Interativo | Não lido |

Em 04/12/2026, os arquivos de 2026 iam até outubro (atualizados em 25/11/2026). As somas do município conferiram ao centavo com a página do TCE em 2025 e 2026. Os órgãos presentes são Prefeitura, Câmara e Instituto de Previdência; o "credor" de maior valor é o próprio Município (CNPJ 45.780.061/0001-57), que corresponde à folha dos servidores.

## Decisões tomadas

- **Critério de presença (dezembro de 2026).** Vale a chamada nominal feita no início da Ordem do Dia e registrada na ata, e só em sessões ordinárias e extraordinárias. Sem chamada na ata, vale a lista de presença do SAPL, e o robô emite alerta. A lista do SAPL fica guardada como segunda fonte, e as diferenças aparecem na página da sessão.
- **Faixa de indicações que não bate com os pedidos.** O robô emite um alerta e deixa o número de cada pedido em branco; o site explica a diferença junto de cada pedido do grupo.

- **Período do site (dezembro de 2026).** Entram todas as sessões do mandato atual, desde 01/01/2025 (`DESDE` em deploy.yml): 65 sessões, de 01/01/2025 a 17/11/2026, na coleta de 04/12/2026. A auditoria desse período terminou com 423 conferências que batem, nenhuma divergência e 44 pendências.

## Decisões em aberto

1. **Histórico.** As atas cobrem desde 2017. O site mostra o mandato atual (desde 01/01/2025); falta decidir se entram mandatos anteriores.
2. **Matérias antigas.** As de 2016 a 2021 estão estruturadas no SAPL e poderiam complementar as atas desse período.
3. **Contato com a Câmara.** Vale pedir, pelo e-SIC, que voltem a cadastrar matérias e votações no SAPL, ou que liberem uma exportação. Isso tornaria a coleta muito mais confiável do que a leitura de PDF.
