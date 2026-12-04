# CLAUDE.md

Orientações para o Claude Code ao trabalhar neste repositório. A especificação completa está em [especificacao.txt](especificacao.txt).

## Sobre o projeto

**Radar Itupeva** é um site estático e automatizado que coleta, organiza e exibe dados oficiais do trabalho dos vereadores da Câmara Municipal de Itupeva/SP: presenças, proposituras e demandas por bairro. É inspirado no [Radar Hortolândia](https://radarptlandia.org/).

- **Público:** moradores de Itupeva, a maioria acessando pelo celular.
- **Hospedagem:** GitHub Pages em https://radaritupeva.github.io (repositório `radaritupeva/radaritupeva.github.io`, da organização `radaritupeva`; transferido de `rogerioacruz/radar-itupeva` em 03/12/2026). Domínio próprio (ex.: `radaritupeva.com.br`) fica para depois.
- **Estado atual:** fase inicial. Existe uma prova de conceito do coletor em [scraper/poc_vereador.py](scraper/poc_vereador.py). As fontes oficiais estão mapeadas em [docs/fontes-de-dados.md](docs/fontes-de-dados.md): leia antes de mexer no coletor.

## Princípios inegociáveis

Valem para todo código, texto e dado do projeto:

1. **Imparcialidade.** Não há juízo de valor sobre vereadores, partidos ou a Prefeitura. Textos descritivos, nada de rankings opinativos nem linguagem adjetivada.
2. **Todo dado tem fonte.** Cada número, proposição ou registro exibido deve trazer um link direto para o registro oficial no site da Câmara. Nunca exiba um dado sem `url` de origem.
3. **Separar dado oficial de cálculo próprio.** Valores derivados (contagens, percentuais, agrupamentos, estimativas) devem vir marcados visualmente como cálculo do Radar.
4. **Falhar com segurança.** Se a coleta vier incompleta ou corrompida, o pipeline deve falhar e **não** publicar. A versão anterior do site continua no ar.
5. **Aviso sobre pedidos repetidos.** Toda tela que agrupa pedidos repetidos por bairro ou tema deve explicar que a repetição não prova que a Prefeitura ignorou o problema.
6. **Canal de correção.** O site deve sempre mostrar um contato para quem quiser reportar erros.

## Funcionalidades

### Coleta automática (scraper)
- Fonte: o sistema de processo legislativo da Câmara de Itupeva (provavelmente SAPL; confirmar) e/ou o portal da transparência.
- Dados a coletar: vereadores atuais, presença em sessões, proposituras (indicações, requerimentos, moções, projetos de lei) e votações nominais, quando existirem.
- Antes de gravar, valide os dados: contagens mínimas, campos obrigatórios e comparação com a coleta anterior (por exemplo, uma queda brusca no número de registros indica falha).
- Se a fonte oferecer API (o SAPL tem API REST), prefira-a à raspagem de HTML. Respeite o servidor da Câmara: faça poucas requisições, com intervalo entre elas e um User-Agent genérico identificando o projeto.

### Categorização de proposituras
| Categoria | Conteúdo típico |
|---|---|
| Melhorias nos Bairros | Indicações: obras, manutenção, iluminação, asfaltamento |
| Perguntas e Cobranças | Requerimentos: pedidos de informação à Prefeitura e a órgãos públicos |
| Homenagens | Moções de congratulação e de pesar, nomes de vias e próprios públicos, datas comemorativas |
| Projetos de Lei | Propostas legislativas efetivas |
| Outros | Matérias administrativas e diversas |

A regra de classificação deve ficar em um só lugar, ser testável e ser fácil de revisar.

### Busca por bairro e problemas recorrentes
- Busca pelo nome do bairro ou da rua.
- Agrupamento de pedidos repetidos para o mesmo local ou tema ao longo do tempo.
- Mostrar o aviso obrigatório descrito no princípio 5.

## Arquitetura e stack

- **Front-end:** HTML, CSS (Tailwind ou CSS puro, priorizando leveza) e JavaScript puro ou React estático. Mobile-first.
- **Dados:** arquivos JSON versionados no repositório, gerados pelo scraper e lidos pelo front-end.
- **Automação:** [.github/workflows/deploy.yml](.github/workflows/deploy.yml) roda diariamente às 03h17 (horário de Brasília): testes → coleta da Câmara → coleta da Prefeitura → `validar_dados.py` → auditoria → commit dos JSON → deploy no GitHub Pages. Se qualquer etapa falhar, o deploy é interrompido e o site anterior continua no ar. Detalhes no README, na seção "Publicação automática".
- **Ambiente de desenvolvimento:** Claude Code dentro do VS Code, com o repositório no GitHub.

> Quando a estrutura de pastas, a linguagem do scraper e os comandos de build e teste forem definidos, registre-os aqui (seção "Comandos").

## Comandos

Python roda **sempre** no ambiente virtual `C:\Tools\python-envs\itupeva`. Não instale pacotes no Python global.

```powershell
# instalar dependências
C:\Tools\python-envs\itupeva\Scripts\python.exe -m pip install -r requirements.txt

# listar vereadores ativos (código, nome parlamentar, partido, nome civil)
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\poc_vereador.py --listar

# coletar um vereador (saída em dados/poc/<nome>.json)
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\poc_vereador.py --vereador "Josi Moura" --sessoes 6

# gerar os dados do site (todos os vereadores, sessões desde 01/01/2025, início do mandato) em site/dados/radar.json
# o workflow usa a data em DESDE, no topo de deploy.yml; --sessoes N usa apenas as N mais recentes
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\gerar_dados_site.py --desde 01/01/2025

# gerar o painel da Prefeitura (arquivos do TCE-SP, desde 2025) em site/dados/prefeitura.json
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\prefeitura.py

# conferir a estrutura dos JSON (a mesma checagem que barra o deploy)
C:\Tools\python-envs\itupeva\Scripts\python.exe scraper\validar_dados.py

# auditar os dados contra o portal (relatório em auditoria/relatorio.md; código 1 se houver divergência)
C:\Tools\python-envs\itupeva\Scripts\python.exe auditoria\auditar_dados.py

# ver o site localmente em http://127.0.0.1:8765/
C:\Tools\python-envs\itupeva\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 -d site
```

No terminal do Windows, defina `PYTHONIOENCODING=utf-8` para ver os acentos corretamente.

## Site

- Pasta `site/`: `index.html`, `estilo.css`, `app.js` (JavaScript puro, sem dependências) e `dados/radar.json`. Navegação por `#` (ex.: `#/vereador/30`), funciona no GitHub Pages sem configuração.
- Texto vindo das fontes entra sempre via `textContent` (função `h()` em `app.js`), nunca como HTML.
- Contagens são feitas no navegador e rotuladas como "contagem do Radar". Presença só conta sessões ordinárias e extraordinárias; votos "(AUSENTE)" não contam como voto dado.
- **Critério de presença (decidido):** vale o "(PRESENTE)" na chamada nominal do início da Ordem do Dia, registrada na ata. Sem chamada na ata, vale a lista do SAPL (`presenca_fonte`), com alerta. As diferenças entre as duas fontes aparecem na página da sessão.
- Sem cores de julgamento (verde/vermelho). A lista de vereadores abre em ordem alfabética; quem usa o site pode reordená-la por uma contagem do Radar (presença, propostas de cada grupo, votos), do maior para o menor, com empates em ordem alfabética. Rótulos descritivos ("Sessões com presença (maior número primeiro)"), nunca "quem mais faltou" nem destaque de primeiro ou último colocado; a tela explica que ordenar não é avaliar desempenho.
- Cores dos 5 grupos: paleta categórica fixa por grupo, validada para daltonismo, sem verde nem vermelho (`.g-<grupo>` em `estilo.css`). Gráfico sempre com legenda de nomes e contagens.
- Subsídio: cópia da página oficial "Subsídios de Vereadores e Presidente" (`scraper/subsidios.py`), sem contador, sem estimativa e sem cálculo de reajuste. Se a página falhar, mantém o valor anterior com alerta.
- Layout da página inicial inspirado no do Radar Hortolândia (seções com rótulo e título grandes, cartões de pedidos repetidos, painel de números, cartões por grupo, crachás). Os textos são neutros: nada de "o problema continua", "quem mais propôs" ou "homenagem ou trabalho" (decisão de dezembro de 2026).
- Fotos: cópia reduzida da foto oficial do SAPL em `site/fotos/` (`scraper/fotos.py`), sempre com o link da original. O workflow grava `site/fotos` junto com o JSON.
- Não há botão para cobrar o vereador nem mensagem pronta (decisão de dezembro de 2026: uma mensagem pronta afirmaria que o problema continua, o que o princípio 5 manda não presumir).
- O canal de correções fica em `CONTATO_CORRECOES`, no topo de `app.js`.
- Visitas: GoatCounter (`radaritupeva.goatcounter.com`, sem cookies). O script em `index.html` não conta sozinho (`no_onload`); `contarVisita()` em `app.js` conta cada rota, só com o caminho (nunca o `?q=` da busca). O total aparece no rodapé, lido de `/counter/TOTAL.json`; se falhar, o rodapé segue sem ele. A seção "Contagem de visitas" de `telaSobre` explica a contagem.

## Prefeitura

- Aba `#/prefeitura` (primeira do menu), separada das telas dos vereadores. Dados em `site/dados/prefeitura.json`, carregado só quando a aba é aberta.
- Coleta e todas as somas ficam em [scraper/prefeitura.py](scraper/prefeitura.py), com testes em [tests/test_prefeitura.py](tests/test_prefeitura.py). O navegador não soma lançamentos; só formata e calcula percentuais.
- Fonte: arquivos "Receita Detalhada" e "Despesa Detalhada" do TCE-SP, por ano, desde `ANO_INICIAL = 2025`. Só o órgão Prefeitura entra.
- A soma do município inteiro tem de bater ao centavo com os totais da página do TCE-SP; senão o ano mantém a versão anterior. Uma falha na coleta da Prefeitura não barra a atualização dos dados da Câmara.
- Crachás do prefeito e do vice: `coletar_executivo()` em `prefeitura.py` lê nome (título da página) e foto das páginas oficiais da Prefeitura a cada coleta. Sem partido nem dados que a página não traga. O texto da tela diz que os números são da Prefeitura como órgão, não de uma pessoa.
- Privacidade: pessoas físicas só somadas, sem nomes; o histórico das despesas não é copiado. A folha (credor = o próprio Município) fica fora da lista de credores.
- Neutralidade: sem comparação entre anos, sem saldo e sem avaliação da gestão. Receita em azul e despesa em âmbar (`.s-receita`, `.s-despesa`), nunca verde ou vermelho.
- Mudou uma regra? Atualize juntos: `prefeitura.py`, os testes, a seção "Prefeitura: receitas e despesas" do README.md e a seção "Prefeitura: receitas e despesas" de `telaSobre` em `site/app.js`.

## Classificação das matérias

- Os 5 grupos são decididos **só** por `classificar(tipo, texto)` em [scraper/classificacao.py](scraper/classificacao.py). A função não recebe o autor; não crie regra que dependa de vereador, partido ou autor.
- O navegador não reclassifica: só exibe `grupo` e `regra` vindos do JSON.
- Mudou uma regra? Atualize juntos: `REGRAS` no código, [tests/test_classificacao.py](tests/test_classificacao.py) e a seção "Classificação das matérias" do [README.md](README.md). Rode os testes: `C:\Tools\python-envs\itupeva\Scripts\python.exe -m unittest discover -s tests`.

## Bairros e pedidos repetidos

- Locais, temas e o cruzamento de pedidos repetidos ficam **só** em [scraper/locais.py](scraper/locais.py) (`anotar`, chamada por `gerar_dados_site.py`). O navegador só exibe `locais`, `temas` e `recorrencias` do JSON.
- Pedido repetido = indicação ou requerimento com o mesmo local, pelo menos um tema em comum e datas diferentes. O autor não entra na regra.
- Grafias diferentes não são unidas automaticamente; uniões conferidas à mão vão em `APELIDOS`.
- O aviso sobre pedidos repetidos tem texto único em `avisoRepeticao()` de `app.js`. Fica no rodapé de todas as páginas, em letra pequena, e como parágrafo na seção de bairros de `telaSobre` (decisão de dezembro de 2026: sem quadro de destaque nas telas).
- Mudou uma regra? Atualize juntos: `locais.py`, [tests/test_locais.py](tests/test_locais.py), a seção "Busca por bairro e pedidos repetidos" do README.md e a seção "Bairros, ruas e pedidos repetidos" de `telaSobre` em `site/app.js`.

## Auditoria

- [auditoria/auditar_dados.py](auditoria/auditar_dados.py) tem leitura própria do portal e **não deve importar as regras de leitura de `scraper/`** (só o `Cliente` HTTP). Se usar o mesmo código, deixa de ser uma conferência independente.
- A ligação de nome por aproximação vai sempre para "pendentes de confirmação", nunca para "bate".

## Fontes de dados (resumo)

- Subsídio: `https://www.itupeva.sp.leg.br/subsidios.php` (lista de ano e valor; em dezembro de 2026, só chegava a 2023). O portal da transparência da Câmara exige navegação interativa e não é lido pelo robô.
- SAPL 2.x em `http://sapl.itupeva.sp.leg.br/sapl`, **sem API REST**. O HTTPS tem certificado não confiável; use o HTTP que o próprio portal publica. Não desative a verificação de certificado.
- Presença: chamada nominal na ata (critério do projeto) e lista em HTML por sessão no SAPL (segunda fonte). Propostas e votos atuais: só no texto das atas em PDF.
- A pesquisa de matérias do SAPL está fora do ar (503) e o cadastro de matérias parou em 2021.
- Votações nominais usam o nome civil do vereador; o resto usa o nome parlamentar.
- Prefeitura: o portal da Prefeitura (Citynex) é interativo e não é lido. O robô usa os arquivos CSV por ano do TCE-SP (`transparencia.tce.sp.gov.br/municipio/itupeva/<ano>`). Detalhes em [docs/fontes-de-dados.md](docs/fontes-de-dados.md).

## Convenções

- Idioma: interface, textos do site e documentação em **português do Brasil**. Nomes de variáveis e funções podem ficar em inglês, mas mantenha o mesmo padrão em todo o projeto.
- Não commite credenciais nem segredos. O projeto usa apenas dados públicos.
- O site deve funcionar bem em telas pequenas e conexões lentas: páginas leves, poucas dependências, nada de frameworks pesados sem necessidade.
- Acessibilidade: HTML semântico, contraste adequado e textos alternativos.

## Revisão de documentos

Regra geral: **o modelo maior escreve e valida o conteúdo; o Haiku faz o polimento e a formatação.**

**Haiku (subagente `revisor-docs`):**
- revisão ortográfica e gramatical;
- padronização de formatação (títulos, tabelas, listas, Markdown);
- aplicação de template a um texto que já existe;
- resumir ou encurtar seções;
- conversão de formatos (Markdown ↔ tabela, tópicos ↔ prosa);
- ajustes pequenos e bem definidos ("troque X por Y em todo o documento").

**Sonnet ou Opus (sessão principal):**
- revisão técnica do conteúdo (se a arquitetura descrita faz sentido, se o Terraform bate com o documento);
- escrita de documentação nova a partir do código ou de decisões de arquitetura;
- documentos longos com muitas referências cruzadas;
- texto para cliente em que tom e argumentação importam (propostas, relatórios executivos).

Como aplicar:
- As tarefas da lista do Haiku **devem ser delegadas ao `revisor-docs`**, não feitas na sessão principal.
- Ao terminar de escrever ou alterar um documento, chamar o `revisor-docs` sobre o **texto fonte** (Markdown ou HTML no scratchpad ou em `documentation/`) **antes de gerar o PDF**. Ele não lê PDF nem DOCX.
- Ao chamar o `revisor-docs`, repassar no pedido as regras desta seção "Documentos e escrita" que se aplicam ao texto: sem travessão (—), português do Brasil, não citar outros clientes/projetos/tenancies
- Revisão técnica de conteúdo (arquitetura, segurança, fatos que exigem confirmação em internet) continua na sessão principal; usar a lista de pendências que o `revisor-docs` devolve como ponto de partida.
