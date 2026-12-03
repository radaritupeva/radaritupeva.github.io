/* Radar Itupeva: página única, sem dependências. Lê dados/radar.json e monta as telas.
 * Regra: só dados oficiais. Toda contagem é marcada como cálculo do Radar e todo item
 * traz o link do documento oficial de onde saiu. Texto das fontes entra sempre como texto,
 * nunca como HTML. O grupo de cada matéria vem pronto do JSON (scraper/classificacao.py):
 * o navegador não reclassifica nada. */
"use strict";

// Canal de correções do projeto: a página de "issues" do repositório no GitHub.
const CONTATO_CORRECOES = {
  texto: "página de avisos do projeto no GitHub",
  url: "https://github.com/rogerioacruz/radar-itupeva/issues",
};

let D = null; // dados carregados
const porCod = new Map();
const sessaoPorCod = new Map();
const grupoPorId = new Map();
const materiaPorId = new Map();
const localPorId = new Map();
const temaPorId = new Map();

// ---------------------------------------------------------------- utilidades de DOM

function h(tag, attrs, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos.flat(Infinity)) {
    if (f == null || f === false) continue;
    el.append(f instanceof Node ? f : String(f));
  }
  return el;
}

/** Troca o conteúdo de um elemento, aceitando listas aninhadas e nulos. */
function preencher(el, ...filhos) {
  el.replaceChildren(...filhos.flat(Infinity).filter((f) => f != null && f !== false));
}

/** Link para a fonte oficial: abre em nova aba e avisa leitores de tela. */
function fonte(href, texto) {
  if (!href) return null;
  return h("a", { href, target: "_blank", rel: "noopener" },
    texto, h("span", { "aria-hidden": "true" }, " ↗"),
    h("span", { class: "sr" }, " (abre o site da Câmara em nova aba)"));
}

function sem(s) {
  return (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

function plural(n, um, varios) { return `${n} ${n === 1 ? um : varios}`; }

function rotuloSessao(s) {
  return s.deliberativa ? `Sessão ${s.tipo.toLowerCase()} de ${s.data}` : `${s.tipo} de ${s.data}`;
}

const VOTO = {
  "APROVO": "Aprovou",
  "REJEITO": "Rejeitou",
  "ME ABSTENHO": "Absteve-se",
  "ABSTENÇÃO": "Absteve-se",
  "ABSTENCAO": "Absteve-se",
  "AUSENTE": "Ausente na votação",
};

// ---------------------------------------------------------------- dados derivados (cálculo do Radar)

function resumo(cod) {
  const delib = D.sessoes.filter((s) => s.deliberativa);
  return {
    sessoes: delib.length,
    presencas: delib.filter((s) => s.presentes.includes(cod)).length,
    materias: D.materias.filter((m) => autores(m).includes(cod)),  // coautoria conta para cada autor
    // todas as votações nominais em que o nome aparece, inclusive como "(AUSENTE)"
    votos: D.votacoes.flatMap((vt) =>
      vt.votos.filter((v) => v.vereador === cod).map((v) => ({ vt, voto: v.voto }))),
  };
}

const votou = (r) => r.votos.filter((x) => x.voto !== "AUSENTE");

/** De onde vem a presença da sessão: a chamada nominal da ata ou, se a ata não tem chamada, a lista do SAPL. */
function fontePresenca(s) {
  return s.presenca_fonte === "ata"
    ? { href: s.ata, link: "Chamada nominal na ata (PDF)", sim: "Presente na chamada", nao: "Ausente na chamada",
        descricao: "chamada nominal do início da Ordem do Dia, registrada na ata",
        ausentes: "Registrados como ausentes na chamada:" }
    : { href: s.fonte, link: "Lista de presença no site da Câmara", sim: "Na lista de presença",
        nao: "Não consta na lista de presença", descricao: "lista de presença publicada na página da sessão",
        ausentes: "Vereadores em exercício que não constam nessa lista (comparação feita pelo Radar):" };
}

function contarPorGrupo(materias) {
  const n = Object.fromEntries(D.grupos.map((g) => [g.id, 0]));
  materias.forEach((m) => { n[m.grupo] += 1; });
  return n;
}

// ---------------------------------------------------------------- grupos de matérias (expansíveis)

/**
 * Os 5 grupos, sempre na mesma ordem e sempre todos (inclusive vazios), para qualquer vereador.
 * Cada grupo é um <details>: fechado mostra nome e quantidade; aberto mostra item por item.
 */
function blocoGrupos(materias, { comAutor = false, prefixoId = "grupo", abrir = null } = {}) {
  const detalhes = D.grupos.map((g) => {
    const itens = materias.filter((m) => m.grupo === g.id);
    return h("details", { class: "grupo", id: `${prefixoId}-${g.id}`, open: abrir === g.id },
      h("summary", {},
        h("span", { class: "grupo-nome" }, g.nome),
        h("span", { class: "grupo-qtd" }, String(itens.length))),
      h("div", { class: "grupo-corpo" },
        h("p", { class: "nota" }, g.descricao),
        itens.length
          ? h("ul", { class: "lista" }, itens.map((m) => cardMateria(m, comAutor)))
          : h("p", { class: "vazio" }, "Nenhum item neste grupo no período.")));
  });
  const todos = (aberto) => () => detalhes.forEach((d) => { d.open = aberto; });
  return [
    h("p", { class: "acoes" },
      h("button", { type: "button", class: "botao", onclick: todos(true) }, "Abrir todos os grupos"),
      h("button", { type: "button", class: "botao", onclick: todos(false) }, "Fechar todos")),
    h("div", { class: "grupos" }, detalhes),
  ];
}

function numeroDaMateria(m) {
  if (m.tipo !== "INDICACAO") return m.titulo;
  if (m.numero != null) return `Indicação nº ${m.numero}`;
  if (m.numeros_do_grupo && m.numeros_do_grupo.length)
    return `Uma das indicações nº ${m.numeros_do_grupo[0]} a ${m.numeros_do_grupo.at(-1)}`;
  return "Indicação";
}

/** Vereadores autores da matéria: o primeiro citado na ata e os coautores ("X E Y"). */
const autores = (m) => (m.vereador != null ? [m.vereador, ...(m.coautores || [])] : []);

function autoria(m) {
  const cods = autores(m);
  if (cods.length) {
    return [cods.length > 1 ? "Autoria conjunta: " : null,
      cods.map((c, i) => [i ? (i === cods.length - 1 ? " e " : ", ") : "",
        h("a", { href: `#/vereador/${c}` }, porCod.get(c).nome)])];
  }
  if (m.tipo_de_autor === "nao_informado") return "Autoria não informada neste trecho da ata";
  return `Autoria na ata: ${m.autor_na_ata}`;
}

function cardMateria(m, comAutor) {
  return h("li", { class: "card" },
    // na página do vereador o autor é óbvio, exceto na autoria conjunta
    comAutor || autores(m).length > 1 ? h("p", { class: "meta" }, autoria(m)) : null,
    h("p", { class: "meta" }, h("strong", {}, numeroDaMateria(m))),
    m.numero_inferido ? h("p", { class: "calculo" }, "Número atribuído pelo Radar segundo a ordem de leitura na ata.") : null,
    m.faixa_diverge ? h("p", { class: "calculo" },
      `A ata anuncia ${plural(m.faixa_diverge.numeros, "número", "números")} para este grupo de indicações, `,
      `mas traz ${plural(m.faixa_diverge.pedidos, "pedido", "pedidos")}. Por isso o número de cada pedido não foi atribuído.`) : null,
    h("p", { class: "texto-ata" }, m.texto),
    (m.locais || []).length ? h("p", { class: "locais" },
      h("span", { class: "calculo" }, "Locais citados (identificados pelo Radar): "),
      m.locais.map((id, i) => [i ? ", " : "", h("a", { href: `#/local/${id}` }, localPorId.get(id).nome)])) : null,
    h("ul", { class: "ocorrencias" }, m.ocorrencias.map((o) => {
      const s = sessaoPorCod.get(o.sessao);
      return h("li", {},
        `${o.etapa}, ${rotuloSessao(s).replace(/^Sessão/, "sessão")}`,
        o.resultado ? h("span", { class: "meta" }, `. Na ata: ${o.resultado}`) : null,
        h("br"), fonte(o.fonte, "Ata da sessão (PDF)"));
    })),
    h("p", { class: "calculo" },
      `Grupo "${grupoPorId.get(m.grupo).nome}" pela `,
      h("a", { href: `#/sobre/regra-${m.regra}` }, `regra ${m.regra}`), "."));
}

// ---------------------------------------------------------------- telas

function telaVereadores() {
  const lista = h("ul", { class: "lista" });
  const contagem = h("p", { class: "contagem", "aria-live": "polite" });

  function desenhar(filtro) {
    const f = sem(filtro);
    const vs = D.vereadores.filter((v) => !f || sem(`${v.nome} ${v.nome_completo} ${v.partido}`).includes(f));
    preencher(lista, vs.map(cardVereador));
    contagem.textContent = f ? plural(vs.length, "vereador encontrado", "vereadores encontrados") : "";
  }
  desenhar("");

  return [
    h("h1", {}, "Vereadores de Itupeva"),
    h("p", { class: "intro" },
      `Presença, propostas e votos dos ${D.vereadores.length} vereadores em exercício, `,
      "com link para o documento oficial da Câmara em cada dado."),
    h("p", {}, h("a", { class: "botao", href: "#/bairros" }, "Procure seu bairro ou sua rua")),
    h("label", { class: "rotulo", for: "filtro" }, "Procurar vereador"),
    h("input", { id: "filtro", class: "campo", type: "search", placeholder: "Nome ou partido",
      autocomplete: "off", oninput: (e) => desenhar(e.target.value) }),
    contagem,
    h("p", { class: "nota" },
      "Em ordem alfabética. Os números são contagens feitas pelo Radar a partir dos documentos ",
      "oficiais listados na página de cada vereador."),
    lista,
  ];
}

function cardVereador(v) {
  const r = resumo(v.cod);
  const n = contarPorGrupo(r.materias);
  const base = `#/vereador/${v.cod}`;
  const tile = (href, valor, texto) => h("li", {}, h("a", { class: "numero", href }, h("strong", {}, valor), h("span", {}, texto)));
  return h("li", { class: "card" },
    h("div", { class: "card-cab" },
      h("h3", {}, h("a", { href: base }, v.nome)),
      h("span", { class: "partido" }, v.partido)),
    h("p", { class: "civil" }, `Nome civil: ${v.nome_completo}`),
    h("ul", { class: "numeros dois", "aria-label": `Presença e votos de ${v.nome} (contagem do Radar)` },
      tile(`${base}/presenca`, `${r.presencas} de ${r.sessoes}`, "sessões com presença"),
      tile(`${base}/votacoes`, votou(r).length, "votos nominais dados")),
    h("p", { class: "subtitulo" }, `Propostas apresentadas (${r.materias.length})`),
    h("ul", { class: "resumo-grupos", "aria-label": `Propostas de ${v.nome} por grupo (contagem do Radar)` },
      D.grupos.map((g) => h("li", {},
        h("a", { href: `${base}/grupo-${g.id}` }, h("span", {}, g.nome), h("strong", {}, String(n[g.id])))))),
    h("p", { class: "acoes" },
      h("a", { href: base }, "Ver cada item e sua fonte"),
      fonte(v.fonte, "Ficha oficial na Câmara")));
}

function telaVereador(cod, secao) {
  const v = porCod.get(cod);
  if (!v) return telaNaoEncontrada();
  const r = resumo(cod);
  const base = `#/vereador/${cod}`;
  const grupoAberto = secao && secao.startsWith("grupo-") ? secao.slice(6) : null;

  return [
    h("p", {}, h("a", { href: "#/" }, "← Todos os vereadores")),
    h("div", { class: "card" },
      h("div", { class: "card-cab" }, h("h1", {}, v.nome), h("span", { class: "partido" }, v.partido)),
      h("p", { class: "civil" }, `Nome civil: ${v.nome_completo}`),
      h("p", { class: "fonte" }, fonte(v.fonte, "Ficha oficial na Câmara")),
      h("ul", { class: "indice", "aria-label": "Seções desta página" },
        h("li", {}, h("a", { href: `${base}/presenca` }, "Presença")),
        h("li", {}, h("a", { href: `${base}/propostas` }, `Propostas (${r.materias.length})`)),
        h("li", {}, h("a", { href: `${base}/votacoes` }, `Votações (${r.votos.length})`)))),

    // Presença
    h("h2", { id: "presenca" }, "Presença nas sessões"),
    h("p", { class: "calculo" },
      `Contagem do Radar: presente na chamada nominal do início da Ordem do Dia em ${r.presencas} de ${r.sessoes} `,
      "sessões ordinárias e extraordinárias do período. A chamada fica registrada na ata; quando a ata não tem chamada, ",
      "vale a lista de presença do sistema da Câmara. Audiências públicas aparecem abaixo, mas não entram na contagem."),
    h("ul", { class: "lista" }, D.sessoes.map((s) => {
      const p = fontePresenca(s);
      return h("li", { class: "card" },
        h("h3", {}, h("a", { href: `#/sessao/${s.cod}` }, rotuloSessao(s))),
        h("p", {}, s.presentes.includes(cod)
          ? h("span", { class: "etiqueta" }, p.sim)
          : h("span", { class: "etiqueta vazia" }, p.nao)),
        h("p", { class: "fonte" }, fonte(p.href, p.link)));
    })),

    // Propostas por grupo
    h("h2", { id: "propostas" }, `Propostas apresentadas (${r.materias.length})`),
    h("p", { class: "nota" },
      "Indicações, requerimentos, moções e projetos em que a ata registra este vereador como autor. ",
      "Os grupos seguem as mesmas regras para todos os vereadores: ",
      h("a", { href: "#/sobre/regras" }, "veja as regras"), ". ",
      "Matérias com mais de um autor citado pelo nome contam para cada um deles. ",
      "Matérias dos \"vereadores signatários\" não aparecem aqui porque a ata não lista os nomes."),
    blocoGrupos(r.materias, { abrir: grupoAberto }),

    // Votações
    h("h2", { id: "votacoes" }, `Votações nominais (${r.votos.length})`),
    h("p", { class: "nota" },
      "Votações da Ordem do Dia em que a ata registra o voto de cada vereador pelo nome. ",
      "Em algumas votações a ata não lista o nome de quem preside a sessão."),
    r.votos.length ? h("p", { class: "calculo" },
      `Contagem do Radar: votou em ${votou(r).length}; registrado como ausente em `,
      `${r.votos.length - votou(r).length} dessas votações.`) : null,
    listaOuVazio(r.votos.map(({ vt, voto }) => cardVoto(vt, voto)), "Nenhum voto nominal deste vereador nas atas do período."),
  ];
}

function cardVoto(vt, voto) {
  const s = sessaoPorCod.get(vt.sessao);
  return h("li", { class: "card" },
    h("h3", {}, vt.titulo || "Matéria da Ordem do Dia"),
    h("p", { class: "meta" }, rotuloSessao(s)),
    h("p", {}, h("span", { class: "etiqueta" }, VOTO[voto] || voto),
      h("span", { class: "meta" }, ` (na ata: "${voto}")`)),
    vt.resultado ? h("p", { class: "meta" }, `Resultado na ata: ${vt.resultado}`) : null,
    h("details", {}, h("summary", {}, "Texto completo na ata"), h("p", { class: "texto-ata" }, vt.texto_na_ata)),
    h("p", { class: "acoes" },
      fonte(vt.fonte, "Ata da sessão (PDF)"),
      h("a", { href: `#/sessao/${vt.sessao}` }, "Como cada vereador votou")));
}

function listaOuVazio(itens, msg) {
  return itens.length ? h("ul", { class: "lista" }, itens) : h("p", { class: "vazio" }, msg);
}

function telaSessoes() {
  return [
    h("h1", {}, "Sessões"),
    h("p", { class: "intro" }, "Sessões do período, da mais recente para a mais antiga. ",
      "Cada uma tem a página oficial no site da Câmara e a ata em PDF."),
    h("ul", { class: "lista" }, D.sessoes.map((s) => {
      const nv = D.votacoes.filter((v) => v.sessao === s.cod).length;
      return h("li", { class: "card" },
        h("h3", {}, h("a", { href: `#/sessao/${s.cod}` }, rotuloSessao(s))),
        h("p", { class: "meta" }, `${plural(s.presentes.length, "vereador presente", "vereadores presentes")} · `,
          plural(nv, "votação nominal", "votações nominais")),
        h("p", { class: "acoes" }, fonte(s.fonte, "Página da sessão"), fonte(s.ata, "Ata (PDF)")));
    })),
  ];
}

function telaSessao(cod) {
  const s = sessaoPorCod.get(cod);
  if (!s) return telaNaoEncontrada();
  const ausentes = D.vereadores.filter((v) => !s.presentes.includes(v.cod));
  const p = fontePresenca(s);
  const sapl = new Set(s.presentes_sapl || s.presentes);
  const difereSapl = s.presenca_fonte !== "ata" ? [] : D.vereadores.map((v) => v.cod)
    .filter((c) => sapl.has(c) !== s.presentes.includes(c));
  const votacoes = D.votacoes.filter((v) => v.sessao === cod);
  const materias = D.materias.filter((m) => m.ocorrencias.some((o) => o.sessao === cod));
  const nomeLink = (c) => { const v = porCod.get(c); return h("a", { href: `#/vereador/${c}` }, v.nome); };

  return [
    h("p", {}, h("a", { href: "#/sessoes" }, "← Todas as sessões")),
    h("h1", {}, rotuloSessao(s)),
    h("p", { class: "meta" }, `Título no sistema da Câmara: ${s.titulo_sapl}`),
    h("p", { class: "acoes" }, fonte(s.fonte, "Página da sessão"), fonte(s.ata, "Ata (PDF)")),

    h("h2", {}, `Presença (${s.presentes.length})`),
    h("p", { class: "nota" }, `Segundo a ${p.descricao}.`),
    h("ul", {}, s.presentes.map((c) => h("li", {}, nomeLink(c)))),
    ausentes.length ? [
      h("p", { class: "calculo" }, p.ausentes),
      h("ul", {}, ausentes.map((v) => h("li", {}, nomeLink(v.cod)))),
    ] : null,
    h("p", { class: "fonte" }, fonte(p.href, p.link)),
    difereSapl.length ? h("p", { class: "nota" },
      "A lista de presença publicada na página da sessão, no sistema da Câmara, é diferente da chamada para: ",
      difereSapl.map((c, i) => [i ? ", " : "", nomeLink(c),
        (s.presentes_sapl || []).includes(c) ? " (consta na lista, ausente na chamada)" : " (presente na chamada, não consta na lista)"]),
      ". O Radar usa a chamada da ata. ", fonte(s.fonte, "Ver a lista do sistema da Câmara")) : null,

    h("h2", {}, `Votações nominais (${votacoes.length})`),
    votacoes.length ? h("ul", { class: "lista" }, votacoes.map((vt) => h("li", { class: "card" },
      h("h3", {}, vt.titulo || `Item ${vt.item} da Ordem do Dia`),
      vt.resultado ? h("p", { class: "meta" }, `Resultado na ata: ${vt.resultado}`) : null,
      h("details", {}, h("summary", {}, "Texto completo na ata"), h("p", { class: "texto-ata" }, vt.texto_na_ata)),
      h("table", {},
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Vereador"), h("th", { scope: "col" }, "Voto na ata"))),
        h("tbody", {}, vt.votos.map((x) => h("tr", {},
          h("td", {}, x.vereador != null ? nomeLink(x.vereador) : x.nome_na_ata),
          h("td", {}, x.voto))))),
      h("p", { class: "fonte" }, fonte(vt.fonte, "Ata da sessão (PDF)")))))
      : h("p", { class: "vazio" }, "A ata desta sessão não registra votação nominal."),

    h("h2", {}, `Matérias citadas na ata (${materias.length})`),
    h("p", { class: "nota" }, "Inclui matérias de vereadores, do Executivo e de comissões, nos mesmos 5 grupos."),
    blocoGrupos(materias, { comAutor: true, prefixoId: "sessao-grupo" }),
  ];
}

function telaBusca(qInicial) {
  const resultados = h("div", { "aria-live": "polite" });

  function desenhar(q) {
    const termos = sem(q).split(/\s+/).filter((t) => t.length >= 2);
    if (sem(q).trim().length < 3) {
      preencher(resultados, h("p", { class: "vazio" }, "Digite pelo menos 3 letras."));
      return;
    }
    const casa = (txt) => { const t = sem(txt); return termos.every((x) => t.includes(x)); };
    const achados = D.materias.filter((m) => casa(m.texto));
    preencher(resultados,
      h("p", { class: "contagem" }, `${plural(achados.length, "matéria encontrada", "matérias encontradas")}, nos 5 grupos abaixo.`),
      achados.length ? blocoGrupos(achados, { comAutor: true, prefixoId: "busca-grupo" }) : null);
    // Abre os grupos que têm resultado.
    resultados.querySelectorAll("details.grupo").forEach((d) => {
      d.open = d.querySelector(".grupo-qtd").textContent !== "0";
    });
  }

  const campo = h("input", { id: "busca", class: "campo", type: "search", value: qInicial || "",
    placeholder: "Ex.: Parque dos Cafezais, iluminação", autocomplete: "off",
    oninput: (e) => {
      history.replaceState(null, "", `#/busca?q=${encodeURIComponent(e.target.value)}`);
      desenhar(e.target.value);
    } });
  desenhar(qInicial || "");

  return [
    h("h1", {}, "Buscar rua, bairro ou assunto"),
    h("p", { class: "intro" }, "Procura no texto de todas as matérias citadas nas atas do período."),
    h("label", { class: "rotulo", for: "busca" }, "O que você procura?"),
    campo,
    h("p", { class: "nota" }, "Para ver as propostas de um bairro e os pedidos repetidos, use ",
      h("a", { href: "#/bairros" }, "Bairros e ruas"), "."),
    avisoRepeticao(),
    resultados,
  ];
}

// ---------------------------------------------------------------- bairros e pedidos repetidos

/** Aviso obrigatório em toda tela que junta pedidos por local ou tema (princípio 5 do projeto). */
function avisoRepeticao() {
  return h("aside", { class: "aviso", role: "note", "aria-label": "Aviso sobre pedidos repetidos" },
    h("p", { class: "aviso-titulo" }, "Pedido repetido não é prova de omissão"),
    h("p", {}, "Pedidos repetidos não significam, necessariamente, omissão da Prefeitura (Poder Executivo). ",
      "Um pedido pode voltar porque o serviço está em andamento ou depende de orçamento, licitação ou outro órgão; ",
      "porque vereadores diferentes pediram a mesma coisa; ou porque o problema reapareceu depois de resolvido."),
    h("p", {}, "O Radar mostra apenas os pedidos registrados nas atas da Câmara. Ele não tem informação sobre o atendimento."));
}

const ROTULO_TIPO_LOCAL = { bairro: "Bairro ou loteamento", via: "Rua, avenida, estrada ou praça" };

/** Data da primeira sessão em que a matéria aparece (a usada no cruzamento). */
function primeiraSessao(m) {
  const chave = (s) => s.data.split("/").reverse().join("");
  return m.ocorrencias.map((o) => sessaoPorCod.get(o.sessao)).sort((a, b) => chave(a).localeCompare(chave(b)))[0];
}

function linhaLocal(l) {
  const rep = D.recorrencias.filter((r) => r.local === l.id).length;
  return h("li", {}, h("a", { class: "linha-local", href: `#/local/${l.id}` },
    h("span", {}, l.nome),
    h("span", { class: "meta" }, plural(l.materias.length, "matéria", "matérias"),
      rep ? ` · ${plural(rep, "tema repetido", "temas repetidos")}` : "")));
}

function cardRecorrencia(r, { comLocal = false } = {}) {
  const ms = r.materias.map((id) => materiaPorId.get(id));
  const local = localPorId.get(r.local);
  return h("li", { class: "card" },
    h("h3", {}, comLocal ? [h("a", { href: `#/local/${local.id}` }, local.nome), ": "] : null, temaPorId.get(r.tema).nome),
    h("p", { class: "calculo" },
      `Agrupamento do Radar: ${plural(ms.length, "pedido", "pedidos")} com o mesmo local e o mesmo tema, `,
      `em ${plural(r.datas.length, "data", "datas")} diferentes (${r.datas.join(", ")}).`),
    h("ol", { class: "linha-do-tempo" }, ms.map((m) => {
      const s = primeiraSessao(m);
      const o = m.ocorrencias.find((x) => x.sessao === s.cod);
      return h("li", {},
        h("p", { class: "meta" }, h("strong", {}, s.data), " · ", numeroDaMateria(m), " · ", autoria(m)),
        h("p", { class: "texto-ata" }, m.texto),
        m.reitera ? h("p", {}, h("span", { class: "etiqueta" }, "O texto da ata diz \"reiterando\"")) : null,
        h("p", { class: "fonte" }, fonte(o.fonte, "Ata da sessão (PDF)")));
    })));
}

function telaBairros(qInicial) {
  const resultados = h("div", { "aria-live": "polite" });
  const bairros = D.locais.filter((l) => l.tipo === "bairro");
  const vias = D.locais.filter((l) => l.tipo === "via");

  function desenhar(q) {
    const termos = sem(q).split(/\s+/).filter(Boolean);
    if (sem(q).trim().length < 3) {
      preencher(resultados,
        h("h2", {}, "Pedidos sobre o mesmo tema no mesmo local"),
        h("p", { class: "nota" }, "Locais em ordem alfabética. Cada grupo junta pedidos (indicações e requerimentos) ",
          "que citam o mesmo bairro ou rua e tratam do mesmo tema, lidos em sessões de datas diferentes."),
        listaOuVazio(D.recorrencias.map((r) => cardRecorrencia(r, { comLocal: true })),
          "Nenhum pedido repetido no período."),
        h("h2", {}, "Todos os locais citados"),
        h("details", { class: "grupo" },
          h("summary", {}, h("span", { class: "grupo-nome" }, "Bairros e loteamentos"), h("span", { class: "grupo-qtd" }, String(bairros.length))),
          h("div", { class: "grupo-corpo" }, h("ul", { class: "locais-lista" }, bairros.map(linhaLocal)))),
        h("details", { class: "grupo" },
          h("summary", {}, h("span", { class: "grupo-nome" }, "Ruas, avenidas, estradas e praças"), h("span", { class: "grupo-qtd" }, String(vias.length))),
          h("div", { class: "grupo-corpo" }, h("ul", { class: "locais-lista" }, vias.map(linhaLocal)))));
      return;
    }
    const casa = (txt) => { const t = sem(txt); return termos.every((x) => t.includes(x)); };
    const achados = D.locais.filter((l) => casa(l.nome));
    const ligadas = new Set(achados.flatMap((l) => l.materias));
    const soNoTexto = D.materias.filter((m) => !ligadas.has(m.id) && casa(m.texto));
    preencher(resultados,
      h("p", { class: "contagem" }, plural(achados.length, "local encontrado", "locais encontrados")),
      achados.length ? h("ul", { class: "locais-lista" }, achados.map(linhaLocal))
        : h("p", { class: "vazio" }, "Nenhum bairro ou rua com esse nome nas matérias do período. ",
          "Tente só uma parte do nome (por exemplo, \"Hortênsia\") ou sem acentos."),
      soNoTexto.length ? [
        h("h2", {}, "Outras matérias com esse texto"),
        h("p", { class: "nota" }, `${plural(soNoTexto.length, "matéria cita", "matérias citam")} "${q.trim()}" no texto, `,
          "mas o Radar não reconheceu ali um nome de bairro ou rua. Confira o texto de cada uma."),
        h("p", {}, h("a", { href: `#/busca?q=${encodeURIComponent(q.trim())}` }, "Ver essas matérias na busca geral")),
      ] : null);
  }

  const campo = h("input", { id: "busca-local", class: "campo", type: "search", value: qInicial || "",
    placeholder: "Ex.: Hortênsias, Medeiros, Monte Serrat", autocomplete: "off",
    oninput: (e) => {
      history.replaceState(null, "", `#/bairros?q=${encodeURIComponent(e.target.value)}`);
      desenhar(e.target.value);
    } });
  desenhar(qInicial || "");

  return [
    h("h1", {}, "Bairros e ruas"),
    h("p", { class: "intro" }, "Encontre as propostas que citam um bairro ou uma rua de Itupeva, ",
      "com o link da ata de cada uma."),
    avisoRepeticao(),
    h("label", { class: "rotulo", for: "busca-local" }, "Nome do bairro ou da rua"),
    campo,
    h("p", { class: "calculo" }, "A Câmara não registra o bairro de cada pedido: o Radar identifica os nomes no texto das atas. ",
      "Grafias diferentes (por exemplo, \"Monte Serrat\" e \"Nova Monte Serrat\") ficam separadas. ",
      h("a", { href: "#/sobre/bairros" }, "Como funciona"), "."),
    resultados,
  ];
}

function telaLocal(id) {
  const l = localPorId.get(id);
  if (!l) return telaNaoEncontrada();
  const materias = l.materias.map((x) => materiaPorId.get(x));
  const recorrencias = D.recorrencias.filter((r) => r.local === id);
  const nome = sem(l.nome);
  const parecidos = D.locais.filter((o) => o.id !== id && o.tipo === l.tipo && nome.length >= 4 &&
    (sem(o.nome).includes(nome) || nome.includes(sem(o.nome))));
  const bloco = blocoGrupos(materias, { comAutor: true, prefixoId: "local-grupo" });
  bloco[1].querySelectorAll("details.grupo").forEach((d) => { d.open = d.querySelector(".grupo-qtd").textContent !== "0"; });

  return [
    h("p", {}, h("a", { href: "#/bairros" }, "← Bairros e ruas")),
    h("h1", {}, l.nome),
    h("p", { class: "meta" }, ROTULO_TIPO_LOCAL[l.tipo]),
    parecidos.length ? h("p", { class: "nota" }, "Nomes parecidos, mantidos separados pelo Radar: ",
      parecidos.map((o, i) => [i ? ", " : "", h("a", { href: `#/local/${o.id}` }, o.nome)]), ".") : null,
    avisoRepeticao(),

    h("h2", {}, `Pedidos sobre o mesmo tema em datas diferentes (${recorrencias.length})`),
    h("p", { class: "nota" }, "Indicações e requerimentos que citam este local e tratam do mesmo tema, ",
      "lidos em sessões de datas diferentes. ", h("a", { href: "#/sobre/bairros" }, "Como o Radar agrupa"), "."),
    listaOuVazio(recorrencias.map((r) => cardRecorrencia(r)),
      "Nenhum pedido sobre o mesmo tema em datas diferentes para este local no período."),

    h("h2", {}, `Todas as matérias que citam este local (${materias.length})`),
    h("p", { class: "calculo" }, "Contagem do Radar. Inclui matérias de qualquer autor, nos mesmos 5 grupos usados em todo o site."),
    bloco,
  ];
}

function telaSobre() {
  const contato = CONTATO_CORRECOES.url
    ? [
      h("p", {}, "Para pedir uma correção, abra um aviso na ",
        h("a", { href: CONTATO_CORRECOES.url, target: "_blank", rel: "noopener" }, CONTATO_CORRECOES.texto || CONTATO_CORRECOES.url),
        ". Informe o endereço da página do Radar, o que está errado e, se possível, o link do documento oficial que mostra o dado certo."),
      h("p", { class: "nota" }, "É preciso ter uma conta gratuita no GitHub. Os avisos ficam públicos."),
    ]
    : h("p", {}, "O canal para pedir correções ainda não foi configurado nesta versão de teste. ",
      "Enquanto isso, confira sempre o documento oficial ligado a cada dado: ele é a referência.");

  return [
    h("h1", {}, "Sobre os dados"),
    h("p", { class: "intro" }, "O Radar Itupeva reúne, em um só lugar, informações que a Câmara Municipal já publica. ",
      "Não há notas, rankings nem opiniões: apenas os dados e o link para o documento de origem."),

    h("h2", {}, "De onde vêm os dados"),
    h("ul", {},
      h("li", {}, "Vereadores e sessões: ", fonte(D.fonte_base, "sistema de processo legislativo (SAPL) da Câmara"), "."),
      h("li", {}, "Presença, indicações, requerimentos, moções, projetos e votações nominais: texto das atas das sessões, em PDF, publicadas no mesmo sistema.")),

    h("h2", {}, "O que significam os números"),
    h("ul", {},
      h("li", {}, "Os números são contagens feitas pelo Radar a partir desses documentos. Não são números oficiais da Câmara."),
      h("li", {}, "Presença: \"presente\" na chamada nominal feita no início da Ordem do Dia e registrada na ata. Se a ata não tiver essa chamada, vale a lista de presença publicada na página da sessão. Quando as duas fontes diferem, a página da sessão mostra a diferença. Só contam as sessões ordinárias e extraordinárias; audiências públicas ficam de fora da contagem."),
      h("li", {}, "Votos: só os registrados nominalmente na ata (\"aprovo\", \"rejeito\", \"me abstenho\"). Requerimentos e moções costumam ser votados sem registro do voto de cada vereador, então aparecem só com o resultado."),
      h("li", {}, "Uma matéria que aparece em várias sessões (por exemplo, retirada da pauta e votada depois) é contada uma vez só, com o link de cada sessão.")),

    h("h2", { id: "regras" }, "Como as propostas são agrupadas"),
    h("p", {}, "Toda matéria é colocada em um dos 5 grupos abaixo por um programa, com as mesmas regras para todos os vereadores. ",
      "O programa olha apenas o tipo da matéria e o texto dela na ata; ele não sabe quem é o autor. ",
      "As regras são testadas na ordem e vale a primeira que se aplica."),
    h("ul", { class: "lista" }, D.grupos.map((g) => h("li", { class: "card" },
      h("h3", {}, g.nome), h("p", { class: "nota" }, g.descricao)))),
    h("h3", {}, "As regras, na ordem em que são testadas"),
    h("ol", { class: "regras" }, D.regras.map((r) => h("li", { id: `regra-${r.id}` },
      h("p", { class: "regra-cab" }, h("strong", {}, r.id), " → ", grupoPorId.get(r.grupo).nome),
      h("p", { class: "regra-texto" }, r.descricao)))),
    h("p", { class: "nota" }, "A classificação é automática e pode errar em textos fora do padrão. ",
      "O texto original de cada matéria fica sempre visível, com o link da ata."),

    h("h2", { id: "bairros" }, "Bairros, ruas e pedidos repetidos"),
    h("p", {}, "A Câmara não registra o bairro nem o assunto de cada pedido. O Radar os identifica no texto das atas, ",
      "com as mesmas regras para todas as matérias:"),
    h("ul", {},
      h("li", {}, "Bairro: nome depois de \"bairro\" ou \"bairros\", ou de \"Jardim\", \"Parque\", \"Vila\", \"Residencial\", \"Chácaras\" e semelhantes. ",
        "Um bairro já encontrado assim também é reconhecido em outros textos que citam o nome completo, sem a palavra \"bairro\"."),
      h("li", {}, "Rua: nome depois de \"rua\", \"avenida\", \"estrada\", \"rodovia\", \"travessa\", \"praça\" e semelhantes."),
      h("li", {}, "Grafias diferentes não são juntadas: \"Monte Serrat\" e \"Nova Monte Serrat\" são locais separados. Juntar por aproximação poderia criar repetições que não existem."),
      h("li", {}, "Tema: palavras do texto. Por exemplo, \"buraco\", \"asfalto\" ou \"estrada de terra\" indicam o tema \"Buracos, asfalto e estradas de terra\". Um pedido pode ter mais de um tema."),
      h("li", {}, "Pedido repetido: indicações ou requerimentos com o mesmo local e pelo menos um tema em comum, lidos em sessões de datas diferentes. ",
        "Pode juntar pedidos de vereadores diferentes e pedidos parecidos, mas não idênticos (por exemplo, a quadra e o parquinho do mesmo bairro). ",
        "O autor não entra na regra."),
      h("li", {}, "Pedidos que valem para a cidade toda, ou que não citam um nome de local, ficam fora da busca por bairro. Eles continuam na busca geral e na página de cada vereador.")),
    avisoRepeticao(),

    h("h2", {}, "Limites desta versão"),
    h("ul", {},
      h("li", {}, `Versão de teste: cobre ${D.sessoes.length} sessões, de ${D.periodo.inicio} a ${D.periodo.fim}.`),
      h("li", {}, "As atas são lidas por um programa. Erros de digitação na ata ou na leitura do PDF podem gerar erros aqui. Em caso de dúvida, vale o documento oficial."),
      h("li", {}, "O sistema da Câmara é acessado por http (sem cadeado), porque o certificado de segurança do endereço https não é reconhecido. Os links para a fonte usam o mesmo endereço que o site da Câmara publica.")),

    h("h2", {}, "Encontrou um erro?"),
    contato,

    h("h2", {}, "Quem faz"),
    h("p", {}, "Projeto independente, sem vínculo com a Câmara Municipal de Itupeva, com a Prefeitura ou com partidos."),
  ];
}

function telaNaoEncontrada() {
  return [h("h1", {}, "Página não encontrada"), h("p", {}, h("a", { href: "#/" }, "Voltar para a lista de vereadores"))];
}

// ---------------------------------------------------------------- rotas

function rotear() {
  const main = document.getElementById("conteudo");
  const [caminho, query] = location.hash.replace(/^#/, "").split("?");
  const partes = caminho.split("/").filter(Boolean);
  const params = new URLSearchParams(query || "");
  let tela, rota, secao = null;

  if (partes[0] === "vereador") { secao = partes[2]; tela = telaVereador(Number(partes[1]), secao); rota = "vereadores"; }
  else if (partes[0] === "sessoes") { tela = telaSessoes(); rota = "sessoes"; }
  else if (partes[0] === "sessao") { tela = telaSessao(Number(partes[1])); rota = "sessoes"; }
  else if (partes[0] === "busca") { tela = telaBusca(params.get("q")); rota = "busca"; }
  else if (partes[0] === "bairros") { tela = telaBairros(params.get("q")); rota = "bairros"; }
  else if (partes[0] === "local") { tela = telaLocal(decodeURIComponent(partes[1] || "")); rota = "bairros"; }
  else if (partes[0] === "sobre") { tela = telaSobre(); rota = "sobre"; secao = partes[1]; }
  else if (partes.length === 0) { tela = telaVereadores(); rota = "vereadores"; }
  else { tela = telaNaoEncontrada(); }

  preencher(main, tela);
  document.querySelectorAll(".menu a").forEach((a) => {
    if (a.dataset.rota === rota) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });

  const h1 = main.querySelector("h1");
  document.title = h1 ? `${h1.textContent} · Radar Itupeva` : "Radar Itupeva";
  const alvo = secao && document.getElementById(secao);
  if (alvo) alvo.scrollIntoView();
  else window.scrollTo(0, 0);
  main.focus({ preventScroll: true });
}

async function iniciar() {
  const main = document.getElementById("conteudo");
  try {
    const resp = await fetch("dados/radar.json", { cache: "no-cache" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    D = await resp.json();
  } catch (e) {
    preencher(main, h("div", { class: "erro" },
      h("p", {}, "Não foi possível carregar os dados. Verifique a conexão e recarregue a página.")));
    return;
  }
  D.vereadores.forEach((v) => porCod.set(v.cod, v));
  D.sessoes.forEach((s) => sessaoPorCod.set(s.cod, s));
  D.grupos.forEach((g) => grupoPorId.set(g.id, g));
  D.materias.forEach((m) => materiaPorId.set(m.id, m));
  D.locais.forEach((l) => localPorId.set(l.id, l));
  D.temas.forEach((t) => temaPorId.set(t.id, t));

  if (D.versao_de_teste) {
    const faixa = document.getElementById("faixa-teste");
    faixa.append(h("p", {}, h("strong", {}, "Versão de teste: "),
      `dados de ${D.sessoes.length} sessões, de ${D.periodo.inicio} a ${D.periodo.fim}. Ainda não cobre o mandato inteiro.`));
    faixa.hidden = false;
  }
  const gerado = new Date(D.gerado_em);
  document.getElementById("rodape-atualizacao").textContent =
    `Dados coletados em ${gerado.toLocaleDateString("pt-BR")}.`;
  if (CONTATO_CORRECOES.url) {  // princípio 6: o contato para correções aparece em todas as páginas
    preencher(document.getElementById("rodape-contato"), "Encontrou um erro? Avise na ",
      h("a", { href: CONTATO_CORRECOES.url, target: "_blank", rel: "noopener" }, CONTATO_CORRECOES.texto), ".");
  }

  window.addEventListener("hashchange", rotear);
  rotear();
}

iniciar();
