# Radar Itupeva

Site estático que mostra, só com dados oficiais da Câmara Municipal de Itupeva/SP, o que cada vereador faz: presença nas sessões, propostas apresentadas e votos. Cada dado tem link para o documento oficial de origem.

Projeto independente, sem vínculo com a Câmara, com a Prefeitura ou com partidos.

- Site: https://radaritupeva.github.io
- Repositório: https://github.com/radaritupeva/radaritupeva.github.io (organização `radaritupeva` no GitHub)
- Correções: https://github.com/radaritupeva/radaritupeva.github.io/issues

## Estrutura

| Pasta ou arquivo | Conteúdo |
|---|---|
| `scraper/poc_vereador.py` | Coleta no SAPL da Câmara e leitura das atas em PDF |
| `scraper/classificacao.py` | Regras que colocam cada matéria em um dos 5 grupos |
| `scraper/materias.py` | Identifica a matéria e o autor em cada trecho da ata |
| `scraper/locais.py` | Bairros, ruas e temas citados em cada matéria; cruzamento de pedidos repetidos |
| `scraper/gerar_dados_site.py` | Gera `site/dados/radar.json` |
| `scraper/validar_dados.py` | Confere a estrutura do JSON antes da publicação |
| `scraper/subsidios.py` | Lê a página oficial de subsídios dos vereadores |
| `scraper/fotos.py` | Copia e reduz as fotos oficiais dos vereadores para `site/fotos/` |
| `scraper/prefeitura.py` | Receitas e despesas da Prefeitura (arquivos do TCE-SP); gera `site/dados/prefeitura.json` |
| `site/` | O site (HTML, CSS e JavaScript, sem dependências) |
| `tests/` | Testes da coleta, da classificação, da busca por bairro, do painel da Prefeitura e da auditoria |
| `.github/workflows/deploy.yml` | Coleta diária e publicação no GitHub Pages |
| `auditoria/auditar_dados.py` | Confere os dados do robô contra o portal da Câmara e gera `auditoria/relatorio.md` |
| `auditoria/amostra_manual.csv` | Conferências feitas à mão no portal |
| `docs/fontes-de-dados.md` | Onde ficam os dados no portal da Câmara e no TCE-SP |

## Como rodar

O Python roda no ambiente virtual `C:\Tools\python-envs\itupeva`.

```powershell
$py = "C:\Tools\python-envs\itupeva\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py scraper\gerar_dados_site.py --desde 01/01/2025  # gera site/dados/radar.json (ou --sessoes N: as N mais recentes)
& $py scraper\prefeitura.py                         # gera site/dados/prefeitura.json (TCE-SP)
& $py scraper\validar_dados.py                      # confere a estrutura dos dois JSON
& $py -m unittest discover -s tests -v              # testes
& $py auditoria\auditar_dados.py                   # auditoria contra o portal
& $py -m http.server 8765 --bind 127.0.0.1 -d site  # site em http://127.0.0.1:8765/
```

## Presença

Conta como presente o vereador marcado "(PRESENTE)" na chamada nominal feita no início da Ordem do Dia e registrada na ata. A chamada lista todos os vereadores em exercício, presentes e ausentes.

- Se a ata não tiver essa chamada, vale a lista de presença publicada na página da sessão no SAPL. O JSON registra a fonte usada em `presenca_fonte` (`ata` ou `sapl`) e o robô emite um alerta.
- A lista do SAPL também é guardada (`presentes_sapl`). Quando ela difere da chamada, a página da sessão mostra a diferença e o robô emite um alerta. Exemplo: em 06/10/2026, Ezequiel Alves de Oliveira consta na lista do SAPL, mas aparece como "(AUSENTE)" na chamada.
- Só contam as sessões ordinárias e extraordinárias. Audiências públicas aparecem no site, com a lista do SAPL, mas ficam fora da contagem.

## Página inicial e painéis

A página inicial reúne, nesta ordem:

1. **Pedidos que se repetem**: os seis grupos de pedidos com o mesmo local e o mesmo tema que têm mais pedidos, com quantos vereadores pediram e o intervalo de datas. A seção não tem título visível (só para leitores de tela).
2. **Os números do período**: bairros mais citados em botões, total de propostas dos vereadores, propostas por vereador (em ordem alfabética, com foto e barra), temas mais pedidos e bairros mais citados.
3. **O que os vereadores propuseram**: barra com a divisão nos 5 grupos e um cartão por grupo, com o link "Ver todas" (`#/grupo/<id>`).
4. **Os vereadores, um por um**: crachá com foto oficial, nome parlamentar e civil, partido, anel de presença, subsídio com o ano, votos nominais e propostas por grupo. No alto da seção, a proporção de votações nominais em que todos os que votaram votaram igual.
5. **De onde vêm os números**: atalhos para a página Sobre.

Os textos são descritivos: não afirmam que um problema continua, não há botão para cobrar vereadores e nenhum número tem cor de "bom" ou "ruim". Toda contagem é do Radar e vem rotulada como tal. O subsídio é a exceção: é o valor oficial, copiado da página da Câmara, com o ano e o link.

- **Lista de vereadores.** Abre em ordem alfabética. Pode ser filtrada por nome ou partido e reordenada por uma contagem (sessões com presença, propostas de cada grupo, votos nominais dados), do maior número para o menor, com empates em ordem alfabética. A tela explica que ordenar não é avaliar desempenho. Não há cores de "bom" ou "ruim".
- **Cores dos grupos.** Cada grupo tem sempre a mesma cor, de uma paleta sem verde nem vermelho e conferida quanto a daltonismo. O gráfico traz legenda com nome e quantidade de cada grupo.
- **Fotos.** Foto oficial de cada vereador, copiada do SAPL pelo robô (`scraper/fotos.py`) e recortada em quadrado e reduzida para 192 × 192 pixels, porque o SAPL só responde por http e o site é servido por https. Cada crachá tem o link da foto original. Sem foto, o site mostra as iniciais.
- **Subsídio.** Cópia da página oficial "Subsídios de Vereadores e Presidente" (`scraper/subsidios.py`), com o ano de cada valor e o link. O site mostra o ano mais recente publicado e avisa quando a página não traz os anos seguintes. Não há contador nem estimativa. Se a página falhar, o robô mantém o último valor lido e emite alerta.
- **Página do vereador.** Medidor de presença, divisão das propostas nos 5 grupos e filtro de votos por tipo (todos, não votou "aprovo", aprovou, rejeitou, absteve-se, ausente).
- **Bairros.** Filtro por tema, com o número de pedidos de cada tema.
- **Contagem de visitas.** Feita pelo [GoatCounter](https://www.goatcounter.com/), que não usa cookies nem guarda dados pessoais. Cada tela é contada pelo caminho da rota (ex.: `/vereador/30`); o texto digitado na busca não é enviado. O total aparece no rodapé e a página Sobre explica a contagem. Se o serviço estiver fora do ar ou bloqueado, o site funciona normalmente, sem o número.

## Publicação automática

O workflow `.github/workflows/deploy.yml` roda todos os dias às 03h17 (horário de Brasília) e também pode ser disparado manualmente na aba Actions. Entram no site todas as sessões a partir da data em `DESDE`, no topo do workflow (atualmente, 01/01/2026). As etapas, em ordem:

1. Roda os testes.
2. Coleta os dados da Câmara (`scraper/gerar_dados_site.py`). Falha se o portal estiver fora do ar, se a leitura das atas vier inconsistente ou se o número de vereadores, sessões ou matérias cair mais de 20% em relação ao JSON publicado.
3. Coleta as receitas e despesas da Prefeitura no TCE-SP (`scraper/prefeitura.py`). Um ano que falhe ou que não confira com os totais do TCE mantém a versão publicada anteriormente, com alerta. Sem versão anterior, a etapa falha.
4. Confere a estrutura dos dois JSON (`scraper/validar_dados.py`): listas vazias, menos de 9 vereadores, dado sem link da fonte oficial ou ano da Prefeitura sem conferência cancelam a publicação.
5. Audita os dados contra o portal (`auditoria/auditar_dados.py`). Divergência sem explicação cancela a publicação; pendências, não. O relatório aparece no resumo da execução.
6. Grava o `site/dados/radar.json` e o `site/dados/prefeitura.json` novos e as fotos (`site/fotos/`) no repositório.
7. Publica a pasta `site/` no GitHub Pages.

Se qualquer etapa falhar, as seguintes não rodam e o site continua na última versão publicada. Os alertas da coleta aparecem como avisos na execução.

Para publicar mesmo com uma queda grande e esperada nos números (por exemplo, no início de uma legislatura), dispare o workflow manualmente e marque a opção `forcar`.

Configuração necessária, uma vez, no GitHub: em Settings, Pages, Build and deployment, campo Source, escolha "GitHub Actions". O `site/dados/radar.json` precisa estar no repositório, porque a coleta compara os números novos com ele.

## Prefeitura: receitas e despesas

A aba Prefeitura (`#/prefeitura`) mostra as receitas e despesas da Prefeitura Municipal de Itupeva desde 2025, início do mandato atual do Executivo. Fica separada das telas dos vereadores.

### Fonte

O Portal da Transparência Municipal do TCE-SP tem uma página por município e ano (`https://transparencia.tce.sp.gov.br/municipio/itupeva/<ano>`) com os totais do município e dois arquivos CSV compactados, "Receita Detalhada" e "Despesa Detalhada", com um registro por lançamento. São três pedidos por ano. Os dados são informados pela própria Prefeitura e o TCE-SP avisa que ainda serão verificados pela fiscalização.

A API do TCE-SP (`/api/json/despesas/...`) também funciona, mas não traz a área de governo da despesa e exige um pedido por mês. Por isso o robô usa os arquivos.

### O que o painel mostra

- Crachás do prefeito e do vice-prefeito: nome e cargo tirados do título da página oficial de cada um no site da Prefeitura (`/secretarias/gabinete-do-prefeito` e `/secretarias/vice-prefeito`) e a foto publicada nessa página, copiada e reduzida para `site/fotos/executivo-*.jpg`, com link para as duas. O partido não aparece porque a página não o informa (a consulta do TSE recusa acesso automatizado). Se a página falhar, fica a versão anterior, com alerta.
- Resumo do período: receita arrecadada e despesa empenhada, liquidada e paga.
- Mês a mês: receita arrecadada e despesa paga, na mesma escala, em tabela com barras.
- Receitas: as 10 maiores (nome oficial da classificação da receita, já com as deduções registradas) e o total por tipo de receita.
- Despesas: por área de governo (função), por grupo de natureza (pessoal, outras despesas correntes, investimentos, dívida) e por modalidade de contratação.
- Quem recebeu: as 15 pessoas jurídicas que mais receberam pagamentos, com CNPJ.

### Regras (`scraper/prefeitura.py`)

- Entram só os lançamentos do órgão "PREFEITURA MUNICIPAL DE ITUPEVA". A Câmara e o Instituto de Previdência ficam de fora.
- Empenhado = empenhado + reforço − anulação. Liquidado e pago são somados como vêm. Os três se referem a empenhos do próprio ano; restos a pagar de anos anteriores ficam em outro arquivo do TCE e não entram.
- O grupo de natureza da despesa vem do 2º dígito do código do elemento (classificação nacional da despesa). Um código fora da tabela barra a coleta do ano.
- Pagamentos ao CNPJ do próprio Município (folha dos servidores) aparecem à parte, fora da lista de credores.
- Pessoas físicas aparecem só somadas, com a quantidade, sem nomes. O histórico (texto livre) de cada despesa não é copiado.
- **Conferência:** a soma do município inteiro (receitas e despesa empenhada) precisa bater ao centavo com os totais da página do TCE-SP. Se não bater, o ano mantém a versão anterior. Um ano que já estava no site também não pode perder meses.
- O painel não compara anos, não calcula saldo entre receita e despesa e não avalia a gestão. Cores: azul para receita e âmbar para despesa, validadas para daltonismo; nada de verde ou vermelho.

### Limites

- A despesa não traz o bairro nem a obra específica; a ação e o programa existem no arquivo, mas ainda não são exibidos.
- Os arquivos do TCE-SP são atualizados periodicamente (semanalmente, segundo o portal), então o mês mais recente pode estar incompleto.

## Classificação das matérias

O site organiza as matérias de cada vereador em 5 grupos com nomes do dia a dia. Esta seção explica exatamente como a classificação é feita.

### Princípio: a mesma regra para todos

- Uma única função, `classificar(tipo, texto)` em `scraper/classificacao.py`, decide o grupo de **todas** as matérias, de qualquer autor (vereador, Executivo, comissão).
- A função recebe só o **tipo** da matéria e o **texto** dela na ata. Ela não recebe o nome do autor, então não existe regra que valha para um vereador e não para outro. Um teste (`test_classificar_nao_depende_do_autor`) confere isso.
- O grupo é decidido uma vez, quando os dados são gerados. O site só exibe o grupo que veio no JSON.
- As regras são testadas em ordem. Vale a **primeira** que se aplicar.

### Os 5 grupos

| Grupo | O que entra |
|---|---|
| 1. Pedidos de melhoria nos bairros | Indicações: pedidos do vereador à Prefeitura, como obras, manutenção, iluminação e asfalto. Inclui pedidos que valem para a cidade toda. |
| 2. Perguntas e cobranças | Requerimentos: pedidos de informação ou de providência à Prefeitura e a outros órgãos. |
| 3. Homenagens | Moções de congratulação ou de pesar, títulos de cidadão, nomes de ruas e de prédios públicos, datas comemorativas. |
| 4. Propostas de lei | Projetos de lei, de lei complementar, de decreto legislativo, de resolução e de emenda à Lei Orgânica, e emendas a esses projetos. |
| 5. Outros | O que não se encaixa nos grupos acima, como moções de apoio ou de repúdio e requerimentos sobre o andamento das sessões. |

### Tipos de matéria

O tipo sai do título como aparece na ata (função `tipo_da_materia`).

| Tipo | Como aparece na ata |
|---|---|
| Indicação | Lista "INDICAÇÕES: 483 A 485. AUTORIA: VEREADOR ..." |
| Requerimento | "REQUERIMENTO Nº 170/2026, DE AUTORIA DA NOBRE VEREADORA ..." |
| Moção | "PROJETO DE MOÇÃO Nº 422" |
| Projeto de lei | "PROJETO DE LEI Nº 1.864" |
| Projeto de lei complementar | "PROJETO DE LEI COMPLEMENTAR Nº 692" |
| Projeto de decreto legislativo | "PROJETO DE DECRETO LEGISLATIVO Nº 475" |
| Projeto de resolução | "PROJETO DE RESOLUÇÃO Nº ..." |
| Emenda à Lei Orgânica | "PROJETO DE EMENDA A LEI ORGÂNICA MUNICIPAL DE ITUPEVA Nº 37" |
| Emenda ou subemenda | "PROJETO DE EMENDA MODIFICATIVA Nº 01", "PROJETO DE SUBEMENDA Nº 02" |
| Veto | "VETO PARCIAL À REDAÇÃO FINAL DO PROJETO DE LEI 1.819": veto do prefeito a projeto aprovado, votado pela Câmara. É uma matéria separada do projeto vetado. |
| Outro | Qualquer título fora dos padrões acima |

### As regras, na ordem em que são testadas

As comparações de texto ignoram acentos e maiúsculas/minúsculas.

| Regra | Tipo | Condição no texto | Grupo | Exemplo real |
|---|---|---|---|---|
| R1 | Moção | Contém congratula, aplauso, louvor, parabé(ns), pesar, condolência, homenag(em) ou reconhecimento | Homenagens | Moção 422, "de congratulações a todos os membros da Secretaria de Saúde Bucal" |
| R2 | Moção | Qualquer outra | Outros | Moção 425, "de apelo" |
| R3 | Requerimento | Contém "voto(s) de" seguido de pesar, congratulação, aplauso, louvor ou reconhecimento | Homenagens | (nenhum nas sessões de 2026) |
| R4 | Requerimento | Dirigido ao plenário sobre o andamento da sessão: "ao (egrégio) plenário", inclusão na pauta ou na Ordem do Dia, regime de urgência, adiamento da discussão ou votação, retirada do projeto ou da pauta | Outros | Requerimento 191/2026, "ao egrégio plenário a inclusão do Projeto de Lei nº 1.864 ... na pauta" |
| R5 | Requerimento | Qualquer outro | Perguntas e cobranças | Requerimento 177/2026, informações sobre o escoamento de águas pluviais na Rua Pascoal Poli |
| R6 | Indicação | Qualquer uma | Pedidos de melhoria nos bairros | "Operação tapa-buracos no bairro Residencial Girassol" |
| R7 | Projeto, emenda ou veto | Título de cidadão (itupevense, honorário, emérito), medalha, comenda, honra ao mérito, "denomina", "dá denominação", denominação de rua/avenida/estrada/praça/prédio público, "institui o dia/a semana/o mês", data comemorativa, calendário oficial | Homenagens | PDL 475, "concede título de cidadão itupevense" |
| R8 | Projeto, emenda ou veto | Qualquer outro | Propostas de lei | PLC 692, vencimentos dos conselheiros tutelares; veto parcial ao PL 1.847 |
| R9 | Qualquer | Nenhuma regra anterior se aplicou | Outros | |

As expressões regulares exatas estão no topo de `scraper/classificacao.py`.

### Casos de fronteira (decisões tomadas)

- **Indicação é sempre grupo 1**, mesmo quando o pedido vale para a cidade toda (por exemplo, "contratação de médico geriatra") ou cita um nome de rua. Separar "bairro" de "cidade" pelo texto exigiria adivinhar, e o erro seria diferente para cada vereador.
- **Requerimento só vira homenagem com "voto de pesar/congratulações"**. Um requerimento que pede informações "sobre a denominação de rua" continua em Perguntas e cobranças.
- **"Denomina" não é o mesmo que "denominado"**. "Institui o programa denominado Mercadinho Solidário" é proposta de lei, não homenagem.
- **Emendas usam o texto todo do item na ata**, que costuma incluir a descrição do projeto emendado. Uma emenda a um projeto de homenagem fica em Homenagens.
- **Decreto legislativo e resolução que não são homenagem** entram em Propostas de lei. Para o público, os dois funcionam como propostas de norma.

### Autoria

A classificação vale para todas as matérias, mas uma matéria só aparece na página de um vereador quando a ata o registra como autor, logo depois do número da matéria:

- "PROJETO DE MOÇÃO Nº 422, **DE AUTORIA DO NOBRE VEREADOR OSVANDO FERREIRA DOS SANTOS**" é atribuída ao vereador.
- "EMENDA MODIFICATIVA Nº 01 AO PROJETO DE LEI Nº 1.864, DE AUTORIA DO EXECUTIVO": o autor citado é o do projeto de lei, não o da emenda. A emenda fica com autoria "não informada" e não é atribuída a ninguém.
- Matérias "dos vereadores signatários" ou "subscreventes" não são atribuídas, porque a ata não lista os nomes.
- Matérias do Executivo e de comissões aparecem na página da sessão, mas não na de nenhum vereador. Vetos são sempre do prefeito.
- **Autoria conjunta.** "DE AUTORIA DOS NOBRES VEREADORES EZEQUIEL ALVES E CHICÃO DO DIRETO": a matéria aparece na página de cada um e conta para cada um. O JSON guarda o primeiro nome em `vereador` e os demais em `coautores`. Se algum dos nomes não corresponder a exatamente um vereador, a matéria não é atribuída a ninguém e o robô emite alerta.

### Contagem sem duplicidade

A mesma matéria pode aparecer em várias sessões (protocolada, retirada da pauta, votada). Ela é contada uma vez, com a lista de sessões e o link de cada ata. A identificação usa o tipo e o número. Para emendas e subemendas, usa também a cadeia de matérias a que se referem: a "Subemenda nº 01 à Emenda Modificativa nº 01 ao PLC 677" é diferente da "Subemenda nº 01 à Emenda Modificativa nº 02 ao PLC 677".

Indicações não são juntadas: cada leitura em sessão conta como um pedido.

### Limites

- A classificação é automática e lê texto extraído de PDF. Um texto fora do padrão pode cair no grupo errado. O texto original e o link da ata ficam sempre visíveis no site.
- A regra R3 ainda não apareceu nas sessões de 2026, e a R2 apareceu uma vez. As duas estão cobertas por testes com exemplos escritos para esse fim.

### Como mudar uma regra

1. Altere `REGRAS` (ou um dos padrões) em `scraper/classificacao.py`.
2. Acrescente ou ajuste casos em `tests/test_classificacao.py` e rode os testes.
3. Atualize as tabelas desta seção.
4. Gere os dados de novo. A página "Sobre" do site lê as regras do JSON, então se atualiza sozinha.

## Busca por bairro e pedidos repetidos

A página "Bairros" (`#/bairros`) lista as matérias que citam um bairro ou uma rua e junta os pedidos sobre o mesmo tema feitos para o mesmo local em datas diferentes. Tudo isso é **cálculo do Radar**: a Câmara não registra o bairro nem o assunto de cada pedido. O código fica em `scraper/locais.py` e os testes, em `tests/test_locais.py`.

### Como um local é reconhecido

O texto da matéria, na ata, é lido sem acentos e em letras maiúsculas. Um nome termina na pontuação ou em uma palavra que inicia outra parte da frase ("no", "na", "próximo", "reiterando" etc.).

| Tipo | O texto precisa ter | Exemplo real |
|---|---|---|
| Bairro | "bairro" seguido do nome | "no bairro Medeiros" → Medeiros |
| Bairro | "bairros" seguido de uma lista | "dos bairros Santa Eliza, Guacuri, Nova Era e Cafezal" → 4 bairros |
| Bairro | "Parque", "Jardim", "Vila", "Residencial", "Chácaras", "Condomínio", "Loteamento", "Portal" ou "Recanto" depois de "no", "do", "da" etc. | "no Parque das Hortênsias" |
| Rua | "rua", "avenida", "estrada", "rodovia", "travessa", "alameda", "viela", "praça" ou "via" seguido do nome | "na Rua Vicente Falco" |

Depois disso, há uma segunda etapa: um bairro de **duas palavras ou mais** já encontrado em alguma matéria também é reconhecido quando outro texto cita o nome sem a palavra "bairro" (por exemplo, "no Vale das Pedras"). Essa etapa não se aplica nestes casos:

- dentro de um nome já reconhecido: "Nova Monte Serrat" não conta como "Monte Serrat", e "Rua João Medeiros" não conta como bairro Medeiros;
- logo depois de "hospital", "escola", "UBS", "creche" e semelhantes: "Hospital Nova Era" é um prédio, não um pedido para o bairro Nova Era.

Nomes de uma palavra só ("Medeiros", "Mina") só são reconhecidos quando a palavra "bairro" vem antes, porque costumam aparecer também em nomes de pessoas e de ruas.

Expressões genéricas ("via pública", "Parque da Cidade", "bairros do município") e trechos como "rua do bairro Santa Fé" não viram locais. As listas estão em `NAO_SAO_LOCAIS` e `NOMES_INVALIDOS`.

### Grafias diferentes não são juntadas

"Monte Serrat" e "Nova Monte Serrat", ou "Cafezal II" e "Parque dos Cafezais II", ficam como locais separados. Juntar nomes por aproximação poderia criar repetições que não existem. A página de cada local mostra os "nomes parecidos" com link. Uma união só entra em `APELIDOS` depois de conferida à mão.

### Temas

Cada matéria recebe zero, um ou mais temas, conforme as palavras do texto (lista `TEMAS`):

- iluminação pública;
- buracos, asfalto e estradas de terra;
- drenagem e águas de chuva;
- limpeza, mato e poda;
- trânsito e sinalização;
- ônibus e pontos de ônibus;
- praças, parques e esporte;
- calçadas e acessibilidade;
- saúde;
- escolas e creches;
- segurança;
- água e esgoto.

Exemplo: "limpeza de guias e sarjetas" é limpeza, mas "construção de guias" entra em "Buracos, asfalto e estradas de terra".

### O que é um pedido repetido

Um grupo de pedidos repetidos reúne **indicações e requerimentos** que têm:

1. o mesmo local;
2. pelo menos um tema em comum;
3. datas diferentes. A data de cada pedido é a da primeira sessão em que ele aparece.

O autor não entra na regra, então o grupo pode juntar pedidos de vereadores diferentes. Também pode juntar pedidos parecidos, mas não idênticos: nas sessões de 2026, a quadra e o parquinho do Pacaembu I entram no mesmo tema ("Praças, parques e esporte"). Por isso o site mostra o texto de cada pedido e o link da ata. Quando a própria ata diz "reiterando", o pedido recebe uma etiqueta com essa informação.

Projetos de lei e moções aparecem na busca por bairro, mas não entram no cruzamento.

### Aviso obrigatório

O rodapé de todas as páginas mostra, em letra pequena, o aviso de que pedidos repetidos não significam, necessariamente, omissão da Prefeitura (Poder Executivo). A página "Sobre" repete o aviso na seção de bairros. O texto está só na função `avisoRepeticao()` em `site/app.js`.

### Limites

- Pedidos que valem para a cidade toda, ou que não citam um nome de local, ficam fora da busca por bairro (251 dos 618 pedidos nas sessões de 2026). Eles continuam na busca geral, que procura qualquer palavra no texto.
- Um erro de digitação na ata cria um local separado.
- Ruas são reconhecidas pelo nome, sem saber o bairro em que ficam.

### Como mudar uma regra

1. Altere os padrões, `NAO_SAO_LOCAIS`, `APELIDOS` ou `TEMAS` em `scraper/locais.py`.
2. Acrescente ou ajuste casos em `tests/test_locais.py` e rode os testes.
3. Atualize esta seção e a seção "Bairros, ruas e pedidos repetidos" da página "Sobre" (`telaSobre` em `site/app.js`).
4. Gere os dados de novo.

## Auditoria dos dados

O script `auditoria/auditar_dados.py` compara os totais que o robô gravou em `site/dados/radar.json` com dados baixados na hora, direto do portal da Câmara. O resultado sai no terminal e em `auditoria/relatorio.md`, em três listas: onde os números batem, divergências identificadas e dados pendentes de confirmação.

```powershell
$py = "C:\Tools\python-envs\itupeva\Scripts\python.exe"
& $py auditoria\auditar_dados.py                  # baixa de novo do portal (cerca de 15 segundos)
& $py auditoria\auditar_dados.py --usar-cache     # usa o que já foi baixado, sem acessar o portal
& $py auditoria\auditar_dados.py --nova-amostra 8 # sorteia 8 conferências para fazer à mão
```

O script termina com código 1 quando há divergência entre o robô e o portal, para poder barrar uma publicação automática.

### O que é conferido

| Dado | Valor do robô | Valor do portal |
|---|---|---|
| Vereadores em exercício | Lista no JSON | Lista de parlamentares do SAPL, baixada de novo |
| Sessões do período | Datas no JSON | Datas listadas no SAPL entre o início e o fim do período |
| Presença em cada sessão | Lista de presentes no JSON | Chamada nominal da Ordem do Dia, na ata (ou a lista do SAPL, se a ata não tiver chamada) |
| Presença: segunda fonte | Chamada da ata | Lista de presença da página da sessão no SAPL; as diferenças aparecem como observação |
| Indicações | Textos lidos ("INDICA:") | Faixas de numeração anunciadas na ata ("INDICAÇÕES: 433 A 435"), grupo a grupo |
| Requerimentos | Matérias do tipo requerimento | Números distintos de "REQUERIMENTO Nº ..., DE AUTORIA ..." na ata |
| Votações nominais e votos dados | Votações no JSON | "ANUNCIAR SEUS VOTOS" e "(APROVO)", "(REJEITO)", "(ME ABSTENHO)" no texto da ata |
| Itens da Ordem do Dia | Itens identificados | Ocorrências de "item da Ordem do Dia" na ata |
| Totais por vereador | Contagem no JSON | Presença, indicações, requerimentos e votos recontados com a leitura da auditoria |

### Independência

A auditoria tem sua própria leitura do HTML e do PDF e não usa as regras de leitura do robô (`scraper/`). Do robô, usa só o cliente HTTP, que mantém o intervalo entre requisições e o mesmo User-Agent.

A ligação entre nomes e vereadores também é própria: vale o nome exato (parlamentar ou civil, comparado sem acentos) ou uma das partes de um nome com parênteses (na ata, "Everaldo (Primo do Hortênsia)" liga ao vereador Primo do Hortênsia). Quando a ligação é por semelhança ou pelo início do nome civil, ela aparece nas pendências para uma pessoa confirmar.

Limite: as duas leituras usam a mesma biblioteca (`pypdf`) para extrair o texto do PDF. Um erro de extração que afete as duas só aparece na amostra manual.

### O que fica pendente de confirmação

- Sessão deliberativa cuja ata não tem a chamada nominal no formato esperado (a presença cai para a lista do SAPL).
- Grupos de indicações em que a faixa anunciada na ata não bate com os pedidos escritos. O robô também emite alerta, no site e no registro da coleta. Só a conferência do PDF original diz qual número vale.
- Nomes ligados por semelhança ou pelo início do nome civil.
- Projetos, moções e emendas: o cadastro de matérias do SAPL parou em 2021 e não há segunda fonte oficial.
- Matérias sem autor individual na ata e números de indicação inferidos pela ordem de leitura.
- Linhas da amostra manual que ainda não foram conferidas.

### Amostra manual

`--nova-amostra N` sorteia N conferências (sessão, vereador e dado) e grava `auditoria/amostra_manual.csv` com o link da página ou da ata onde conferir. Abra o link, confira o valor e preencha as colunas `valor_no_portal`, `conferido_por` e `conferido_em`. Na próxima execução, cada linha preenchida vira "bate" ou "diverge". O sorteio depende da data de coleta dos dados, então a mesma coleta gera sempre a mesma amostra. O script não sobrescreve um arquivo que já existe.
