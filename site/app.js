/* Radar Itupeva: página única, sem dependências. Lê dados/radar.json e monta as telas.
 * Regra: só dados oficiais. Toda contagem é marcada como cálculo do Radar e todo item
 * traz o link do documento oficial de onde saiu. Texto das fontes entra sempre como texto,
 * nunca como HTML. O grupo de cada matéria vem pronto do JSON (scraper/classificacao.py):
 * o navegador não reclassifica nada. */
"use strict";

// Canal de correções do projeto: a página de "issues" do repositório no GitHub.
const CONTATO_CORRECOES = {
  texto: "página de avisos do projeto no GitHub",
  url: "https://github.com/radaritupeva/radaritupeva.github.io/issues",
};

// Contagem de visitas: GoatCounter (sem cookies, sem dados pessoais). O script fica em index.html.
const CONTADOR_VISITAS = "https://radaritupeva.goatcounter.com";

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

// ---------------------------------------------------------------- ícones (desenhos próprios, constantes do código)

const ICONES = {
  pin: '<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
  pergunta: '<path d="M4 5h16v11H9l-5 4z"/><path d="M10 9a2 2 0 1 1 2.8 1.8c-.6.3-.8.7-.8 1.2"/><path d="M12 14.5h.01"/>',
  medalha: '<circle cx="12" cy="15" r="5"/><path d="M8.5 11 6 3h4l2 5 2-5h4l-2.5 8"/>',
  documento: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/><path d="M9 13h7M9 17h7"/>',
  pontos: '<circle cx="6" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="18" cy="12" r="1.5"/>',
  iluminacao: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
  pavimentacao: '<path d="M8 3 5 21M16 3l3 18M12 4v3M12 10v3M12 16v3"/>',
  drenagem: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/>',
  limpeza: '<path d="M5 19c0-9 6-14 15-14 0 9-5 15-14 15"/><path d="M5 19l7-7"/>',
  transito: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
  transporte: '<rect x="5" y="3" width="14" height="14" rx="2"/><path d="M5 11h14M8 17v3M16 17v3"/>',
  lazer: '<path d="M12 21v-6"/><path d="M12 3a5 5 0 0 0-5 5 4 4 0 0 0 1 7h8a4 4 0 0 0 1-7 5 5 0 0 0-5-5z"/>',
  calcadas: '<circle cx="13" cy="4" r="1.6"/><path d="M11 21l2-6-3-3 1-4 4 3h3M9 12l-2 3"/>',
  saude: '<path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z"/>',
  educacao: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2 9 2 12 0v-5"/>',
  seguranca: '<path d="M12 3l8 3v6c0 4.5-3.5 8-8 9-4.5-1-8-4.5-8-9V6z"/>',
  agua_esgoto: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/><path d="M9 14a3 3 0 0 0 3 3"/>',
};
const ICONE_DO_GRUPO = { melhorias: "pin", perguntas: "pergunta", homenagens: "medalha", leis: "documento", outros: "pontos" };

function icone(nome) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("aria-hidden", "true");
  s.setAttribute("class", "icone");
  s.innerHTML = ICONES[nome] || ICONES.pontos;  // só desenhos fixos deste arquivo, nunca texto vindo das fontes
  return s;
}

// ---------------------------------------------------------------- peças visuais

const TIPOS_DE_PEDIDO = ["INDICACAO", "REQUERIMENTO"];
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const pct = (x, total) => (total ? Math.round((100 * x) / total) : 0);
/** Percentual para exibir: "menos de 1%" em vez de um 0% que esconderia itens existentes. */
const pctTexto = (x, total) => (x > 0 && pct(x, total) === 0 ? "menos de 1%" : `${pct(x, total)}%`);
const numBR = (n) => n.toLocaleString("pt-BR");
const mesAno = (data) => { const [, m, a] = data.split("/"); return `${MESES[Number(m) - 1]} ${a}`; };
const anosDoPeriodo = () => {
  const [a, b] = [D.periodo.inicio.slice(-4), D.periodo.fim.slice(-4)];
  return a === b ? `em ${a}` : `de ${a} a ${b}`;
};
const deVereadores = () => D.materias.filter((m) => autores(m).length);

function dataBR(iso) {
  return new Date(iso).toLocaleDateString("pt-BR", { timeZone: "America/Sao_Paulo" });
}

/** Foto oficial (copiada do site da Câmara) ou, sem foto, as iniciais do nome. */
function foto(v, classe = "foto") {
  if (v.foto) {
    return h("img", { class: classe, src: v.foto.arquivo, alt: `Foto oficial de ${v.nome}`, loading: "lazy",
      width: "192", height: "192" });
  }
  const iniciais = v.nome.split(/\s+/).filter((p) => p.length > 2).slice(0, 2).map((p) => p[0]).join("");
  return h("span", { class: `${classe} iniciais`, "aria-hidden": "true" }, iniciais || v.nome[0]);
}

/** Cabeçalho de seção: rótulo pequeno, título grande e texto de apoio. */
function cabecalho(id, rotulo, titulo, ...texto) {
  return [
    h("p", { class: "sobretitulo" }, rotulo),
    h("h2", { class: "titulo-secao", id: `${id}-titulo` }, titulo),
    texto.length ? h("p", { class: "apoio" }, ...texto) : null,
  ];
}

/**
 * Barra segmentada: um todo (as propostas) dividido nos 5 grupos. Cada grupo tem sempre a mesma cor,
 * de uma paleta categórica sem verde e vermelho (não há cor "boa" ou "ruim"). Na versão alta, a legenda
 * dá nome e quantidade de cada grupo; na fina, a lista ao lado já traz os números.
 */
function barraGrupos(materias, titulo, { fina = false } = {}) {
  const n = contarPorGrupo(materias);
  const total = materias.length;
  const cabe = (g) => !fina && pct(n[g.id], total) >= 9;  // percentual impresso dentro do bloco
  const descricao = D.grupos.map((g) => `${g.nome}: ${n[g.id]} (${pctTexto(n[g.id], total)})`).join("; ");
  const barra = h("div", { class: fina ? "barra-seg fina" : "barra-seg", role: "img", "aria-label": `${titulo}. ${descricao}.` },
    D.grupos.filter((g) => n[g.id] > 0).map((g) => h("span", {
      class: `seg g-${g.id}`, style: `flex-grow:${n[g.id]}`, title: `${g.nome}: ${n[g.id]} (${pctTexto(n[g.id], total)})` },
    cabe(g) ? `${pct(n[g.id], total)}%` : "")));
  if (fina) return barra;
  return h("figure", { class: "figura" }, barra,
    h("figcaption", {},
      h("ul", { class: "legenda" }, D.grupos.map((g) => h("li", {},
        h("span", { class: `amostra g-${g.id}`, "aria-hidden": "true" }),
        h("span", { class: "legenda-nome" }, g.nome),
        h("span", { class: "legenda-valor" }, String(n[g.id]),
          !cabe(g) && n[g.id] ? h("span", { class: "meta" }, ` (${pctTexto(n[g.id], total)})`) : null))))));
}

/** Medidor de presença: sessões com presença sobre o total de sessões deliberativas. Cor neutra. */
function medidor(valor, total, rotulo) {
  return h("div", { class: "medidor", role: "img", "aria-label": `${rotulo}: ${valor} de ${total} (${pct(valor, total)}%)` },
    h("span", { class: "medidor-fill", style: `width:${pct(valor, total)}%` }));
}

/** Anel de presença do crachá. Uma cor neutra só; o número no centro é o percentual. */
function anel(valor, total) {
  const p = pct(valor, total);
  const r = 31;
  const c = 2 * Math.PI * r;
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 80 80");
  s.setAttribute("class", "anel");
  s.setAttribute("role", "img");
  s.setAttribute("aria-label", `Presente em ${valor} de ${total} sessões (${p}%), contagem do Radar`);
  // só números calculados aqui; nenhum texto das fontes
  s.innerHTML = `<circle cx="40" cy="40" r="${r}" class="anel-trilho"/>` +
    `<circle cx="40" cy="40" r="${r}" class="anel-valor" stroke-dasharray="${(c * p) / 100} ${c}" transform="rotate(-90 40 40)"/>` +
    `<text x="40" y="40" class="anel-texto" text-anchor="middle" dominant-baseline="central">${p}%</text>`;
  return s;
}

// ---------------------------------------------------------------- seções da página inicial

function secaoRepetidos() {
  const lista = [...D.recorrencias].sort((a, b) =>
    b.materias.length - a.materias.length || b.datas.length - a.datas.length ||
    localPorId.get(a.local).nome.localeCompare(localPorId.get(b.local).nome, "pt-BR")).slice(0, 6);
  const card = (r) => {
    const l = localPorId.get(r.local);
    const ms = r.materias.map((id) => materiaPorId.get(id));
    const quem = new Set(ms.flatMap(autores)).size;
    const datas = r.datas.map((d) => d.split("/").reverse().join("")).sort();
    const br = (x) => x.slice(6, 8) + "/" + x.slice(4, 6) + "/" + x.slice(0, 4);
    return h("li", { class: "card-repetido" },
      h("div", { class: "repetido-num" }, h("strong", {}, String(ms.length)), h("span", {}, "pedidos")),
      h("div", { class: "repetido-corpo" },
        h("h3", {}, l.nome),
        h("p", { class: "meta" }, ROTULO_TIPO_LOCAL[l.tipo]),
        h("p", { class: "repetido-info" },
          h("span", { class: "chip-tema" }, temaPorId.get(r.tema).nome),
          quem ? ` ${plural(quem, "vereador pediu", "vereadores pediram")} · ` : " Autoria coletiva · ",
          `de ${mesAno(br(datas[0]))} a ${mesAno(br(datas.at(-1)))}`),
        h("a", { class: "seta", href: `#/local/${l.id}` }, "Ver os pedidos e as atas →")));
  };
  return h("section", { class: "secao", id: "repetidos", "aria-labelledby": "repetidos-titulo" },
    h("h2", { class: "sr", id: "repetidos-titulo" }, "Pedidos que se repetem"),
    h("p", { class: "apoio" }, "Quando o mesmo tema volta a ser pedido para o mesmo lugar em sessões diferentes, o Radar junta os pedidos. ",
      "O site da Câmara não faz esse cruzamento."),
    h("ul", { class: "grade-3" }, lista.map(card)),
    h("p", { class: "calculo" }, `Contagem do Radar: ${plural(D.recorrencias.length, "grupo", "grupos")} de pedidos com o mesmo local `,
      "e o mesmo tema, em datas diferentes. Os seis com mais pedidos. ",
      h("a", { href: "#/bairros" }, "Ver todos e procurar o seu bairro"), "."));
}

function secaoNumeros() {
  const props = deVereadores();
  const porVereador = D.vereadores.map((v) => ({ v, n: props.filter((m) => autores(m).includes(v.cod)).length }));
  const maior = Math.max(1, ...porVereador.map((x) => x.n));
  const pedidos = D.materias.filter((m) => TIPOS_DE_PEDIDO.includes(m.tipo));
  const temas = D.temas.map((t) => ({ t, n: pedidos.filter((m) => (m.temas || []).includes(t.id)).length }))
    .filter((x) => x.n).sort((a, b) => b.n - a.n || a.t.nome.localeCompare(b.t.nome, "pt-BR"));
  const bairros = D.locais.filter((l) => l.tipo === "bairro")
    .sort((a, b) => b.materias.length - a.materias.length || a.nome.localeCompare(b.nome, "pt-BR"));
  return h("section", { class: "secao", id: "numeros", "aria-labelledby": "numeros-titulo" },
    h("h2", { class: "sr", id: "numeros-titulo" }, "Os números do período"),
    h("ul", { class: "chips rolagem", "aria-label": "Bairros citados em mais matérias" },
      bairros.slice(0, 10).map((l) => h("li", {}, h("a", { class: "chip", href: `#/local/${l.id}` }, l.nome)))),
    h("div", { class: "painel-numeros" },
      h("p", { class: "hero" }, h("strong", {}, numBR(props.length)),
        h("span", {}, "propostas dos vereadores ", h("b", {}, anosDoPeriodo()))),
      h("div", { class: "colunas-3" },
        h("div", {},
          h("h3", { class: "sobretitulo" }, "Propostas por vereador"),
          h("ul", { class: "lista-barras" }, porVereador.map(({ v, n }) => h("li", {},
            h("a", { href: `#/vereador/${v.cod}/propostas` },
              foto(v, "foto-mini"),
              h("span", { class: "lb-nome" }, h("b", {}, v.nome), h("span", { class: "meta" }, ` · ${v.partido}`)),
              h("strong", { class: "lb-num" }, numBR(n))),
            h("span", { class: "lb-barra", "aria-hidden": "true" }, h("span", { style: `width:${(100 * n) / maior}%` }))))),
          h("p", { class: "calculo" }, "Em ordem alfabética. Proposta com mais de um autor conta para cada um.")),
        h("div", {},
          h("h3", { class: "sobretitulo" }, "O que mais pedem"),
          h("ul", { class: "lista-icones" }, temas.slice(0, 6).map(({ t, n }) => h("li", {},
            h("a", { href: `#/bairros?tema=${t.id}` }, h("span", { class: "caixa-icone" }, icone(t.id)),
              h("span", { class: "li-nome" }, t.nome), h("strong", {}, numBR(n)))))),
          h("p", { class: "calculo" }, "Indicações e requerimentos com cada tema, identificado pelo Radar no texto.")),
        h("div", {},
          h("h3", { class: "sobretitulo" }, "Bairros mais citados"),
          h("ul", { class: "lista-icones" }, bairros.slice(0, 6).map((l) => h("li", {},
            h("a", { href: `#/local/${l.id}` }, h("span", { class: "caixa-icone" }, icone("pin")),
              h("span", { class: "li-nome" }, l.nome), h("strong", {}, numBR(l.materias.length)))))),
          h("p", { class: "calculo" }, "Matérias que citam o bairro, de qualquer autor."))),
      h("p", { class: "calculo" }, "Todos os números desta área são contagens do Radar a partir das atas. ",
        h("a", { href: "#/sobre/numeros" }, "Como contamos"), ".")));
}

function secaoGrupos() {
  const props = deVereadores();
  const n = contarPorGrupo(props);
  return h("section", { class: "secao", id: "grupos", "aria-labelledby": "grupos-titulo" },
    cabecalho("grupos", "O trabalho da Câmara", "O que os vereadores propuseram",
      `São ${numBR(props.length)} propostas no período. Toque em um grupo para ler cada uma.`),
    barraGrupos(props, "Propostas dos vereadores por grupo", { fina: true }),
    h("ul", { class: "grade-grupos" }, D.grupos.map((g) => h("li", { class: `card-grupo g-${g.id}` },
      h("div", { class: "cg-topo" },
        h("span", { class: "caixa-icone branca" }, icone(ICONE_DO_GRUPO[g.id])),
        h("p", {}, h("strong", { class: "cg-num" }, numBR(n[g.id])),
          h("span", { class: "cg-nome" }, h("b", {}, g.nome), " no período"))),
      h("p", { class: "cg-desc" }, g.descricao),
      h("a", { class: "seta", href: `#/grupo/${g.id}` }, "Ver todas →")))),
    h("p", { class: "calculo" }, "Contagem do Radar. Propostas com autor identificado na ata; com mais de um autor, contam uma vez aqui. ",
      h("a", { href: "#/sobre/regras" }, "Como cada proposta é agrupada"), "."));
}

/** Ordenações da lista de vereadores. Rótulos descritivos: ordenar por um número não é avaliação. */
function ordenacoes() {
  const n = (v) => contarPorGrupo(resumo(v.cod).materias);
  return [
    { id: "nome", nome: "Nome (A a Z)", valor: null },
    { id: "presenca", nome: "Sessões com presença (maior número primeiro)", valor: (v) => resumo(v.cod).presencas },
    ...D.grupos.map((g) => ({ id: g.id, nome: `${g.nome} (maior número primeiro)`, valor: (v) => n(v)[g.id] })),
    { id: "votos", nome: "Votos nominais dados (maior número primeiro)", valor: (v) => votou(resumo(v.cod)).length },
  ];
}

function secaoVereadores() {
  const lista = h("ul", { class: "grade-3 crachas" });
  const contagem = h("p", { class: "contagem", "aria-live": "polite" });
  const notaOrdem = h("p", { class: "nota" });
  const ords = ordenacoes();
  const partidos = [...new Set(D.vereadores.map((v) => v.partido))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  const estado = { filtro: "", partido: "", ordem: "nome" };
  const iguais = D.votacoes.filter((vt) => new Set(votou({ votos: vt.votos.map((x) => ({ voto: x.voto })) }).map((x) => x.voto)).size === 1).length;

  function desenhar() {
    const f = sem(estado.filtro);
    const ord = ords.find((o) => o.id === estado.ordem) || ords[0];
    const vs = D.vereadores
      .filter((v) => !f || sem(`${v.nome} ${v.nome_completo} ${v.partido}`).includes(f))
      .filter((v) => !estado.partido || v.partido === estado.partido)
      .map((v) => ({ v, x: ord.valor ? ord.valor(v) : 0 }))
      .sort((a, b) => b.x - a.x || sem(a.v.nome).localeCompare(sem(b.v.nome)));  // empate: ordem alfabética
    preencher(lista, vs.map(({ v }) => cracha(v)));
    contagem.textContent = vs.length === D.vereadores.length
      ? `Mostrando os ${D.vereadores.length} vereadores.` : `Mostrando ${plural(vs.length, "vereador", "vereadores")}.`;
    notaOrdem.textContent = ord.valor
      ? `Ordenados por: ${ord.nome.replace(/ \(.*\)$/, "").toLowerCase()}, contagem do Radar; empates em ordem alfabética. ` +
        "Ordenar por um número só reorganiza a lista: não é avaliação de desempenho."
      : "";
  }
  desenhar();

  const sel = (id, rotulo, opcoes, chave) => h("div", {},
    h("label", { class: "rotulo-peq", for: id }, rotulo),
    h("select", { id, class: "campo", onchange: (e) => { estado[chave] = e.target.value; desenhar(); } },
      opcoes.map(([valor, texto]) => h("option", { value: valor }, texto))));

  return h("section", { class: "secao", id: "vereadores", "aria-labelledby": "vereadores-titulo" },
    cabecalho("vereadores", "Um por um", `Os ${D.vereadores.length} vereadores`,
      `${anosDoPeriodo()[0].toUpperCase()}${anosDoPeriodo().slice(1)}, em ${iguais} de ${D.votacoes.length} votações nominais `,
      `(${pct(iguais, D.votacoes.length)} de cada 100) todos os vereadores que votaram votaram igual (contagem do Radar). `,
      "Toque nos números do crachá para ver os detalhes."),
    h("div", { class: "filtros" },
      h("div", {},
        h("label", { class: "rotulo-peq", for: "filtro" }, "Buscar por nome"),
        h("input", { id: "filtro", class: "campo", type: "search", placeholder: "Ex.: Josi Moura, Duzinho",
          autocomplete: "off", oninput: (e) => { estado.filtro = e.target.value; desenhar(); } })),
      sel("partido", "Partido", [["", "Todos"], ...partidos.map((p) => [p, p])], "partido"),
      sel("ordem", "Ordenar por", ords.map((o) => [o.id, o.nome]), "ordem")),
    contagem,
    notaOrdem,
    lista);
}

/** Crachá do vereador: foto, nomes, partido, presença, subsídio, votos e propostas por grupo. */
function cracha(v) {
  const r = resumo(v.cod);
  const n = contarPorGrupo(r.materias);
  const base = `#/vereador/${v.cod}`;
  const sub = D.subsidio && (D.subsidio.valores || [])[0];
  const ausente = r.sessoes - r.presencas;
  return h("li", { class: "cracha" },
    h("div", { class: "cracha-cab" },
      h("span", { class: "cracha-furo", "aria-hidden": "true" }),
      h("div", { class: "cracha-id" },
        foto(v, "foto"),
        h("div", {},
          h("h3", {}, h("a", { href: base }, v.nome)),
          h("p", { class: "civil" }, v.nome_completo))),
      h("span", { class: "partido-escuro" }, v.partido)),
    h("div", { class: "cracha-corpo" },
      h("a", { class: "cracha-presenca", href: `${base}/presenca` },
        anel(r.presencas, r.sessoes),
        h("span", {},
          h("span", { class: "cp-linha" }, h("b", {}, `${r.presencas} de ${r.sessoes}`), " sessões no período"),
          h("span", { class: "meta" }, ausente ? `${plural(ausente, "sessão", "sessões")} sem presença registrada` : "Presente em todas"))),
      h("ul", { class: "numeros dois" },
        sub ? h("li", {}, h("a", { class: "numero", href: "#/sobre/subsidio" },
          h("strong", {}, sub.valor), h("span", {}, `subsídio, valor de ${sub.ano}`))) : null,
        h("li", {}, h("a", { class: "numero", href: `${base}/votacoes` },
          h("strong", {}, numBR(votou(r).length)), h("span", {}, `votos nominais ${anosDoPeriodo()}`)))),
      h("p", { class: "sobretitulo" }, "O que propôs no período"),
      barraGrupos(r.materias, `Propostas de ${v.nome} por grupo`, { fina: true }),
      h("ul", { class: "resumo-grupos", "aria-label": `Propostas de ${v.nome} por grupo (contagem do Radar)` },
        D.grupos.map((g) => h("li", {},
          h("a", { href: `${base}/grupo-${g.id}` },
            h("span", { class: `amostra redonda g-${g.id}`, "aria-hidden": "true" }),
            h("span", { class: "resumo-nome" }, g.nome), h("strong", {}, String(n[g.id])),
            h("span", { class: "chevron", "aria-hidden": "true" }, "›"))))),
      h("p", { class: "acoes" },
        h("a", { href: base }, "Ver cada item e sua fonte"),
        fonte(v.fonte, "Ficha oficial na Câmara")),
      v.foto ? h("p", { class: "calculo" }, fonte(v.foto.fonte, "Foto: site da Câmara")) : null));
}

function painelMetodo() {
  const item = (href, titulo, texto) => h("li", {}, h("a", { href }, titulo), `: ${texto}`);
  return h("section", { class: "secao", id: "metodo", "aria-labelledby": "metodo-titulo" },
    cabecalho("metodo", "Método", "De onde vêm os números"),
    h("ul", { class: "metodo" },
      item("#/sobre/numeros", "Presença", "chamada nominal do início da Ordem do Dia, registrada na ata."),
      item("#/sobre/regras", "Propostas", "lidas nas atas e agrupadas pelas mesmas regras para todos."),
      item("#/sobre/bairros", "Pedidos repetidos", "mesmo local e mesmo tema, em datas diferentes; não provam omissão."),
      item("#/sobre/numeros", "Votos", "só os registrados nome a nome na ata."),
      item("#/sobre/subsidio", "Subsídio", "página oficial de subsídios da Câmara, copiada como está."),
      item("#/sobre/correcoes", "Achou um erro?", "veja como avisar.")));
}

// ---------------------------------------------------------------- telas

function telaVereadores() {
  return [
    h("div", { class: "abertura" },
      h("h1", {}, "Vereadores de Itupeva"),
      h("p", { class: "intro" },
        `Presença, propostas e votos dos ${D.vereadores.length} vereadores em exercício, `,
        "com link para o documento oficial da Câmara em cada dado."),
      h("p", { class: "atualizado" },
        `Dados coletados em ${dataBR(D.gerado_em)}. Período: ${plural(D.sessoes.length, "sessão", "sessões")}, `,
        `de ${D.periodo.inicio} a ${D.periodo.fim}.`)),
    secaoRepetidos(),
    secaoNumeros(),
    secaoGrupos(),
    secaoVereadores(),
    painelMetodo(),
  ];
}

/** Todas as propostas de vereadores de um grupo ("Ver todas"), da sessão mais recente para a mais antiga. */
function telaGrupo(id) {
  const g = grupoPorId.get(id);
  if (!g) return telaNaoEncontrada();
  const chave = (m) => { const s = primeiraSessao(m); return s.data.split("/").reverse().join(""); };
  const ms = deVereadores().filter((m) => m.grupo === id).sort((a, b) => chave(b).localeCompare(chave(a)));
  const lista = h("ul", { class: "lista" });
  const mais = h("button", { type: "button", class: "botao" });
  let mostrados = 0;
  function proximos() {
    const lote = ms.slice(mostrados, mostrados + 30);
    lista.append(...lote.map((m) => cardMateria(m, true)));
    mostrados += lote.length;
    mais.hidden = mostrados >= ms.length;
    mais.textContent = `Mostrar mais (${ms.length - mostrados} restantes)`;
  }
  mais.addEventListener("click", proximos);
  proximos();
  return [
    h("p", {}, h("a", { href: "#/" }, "← Início")),
    h("p", { class: "sobretitulo" }, "O trabalho da Câmara"),
    h("h1", {}, g.nome),
    h("p", { class: "intro" }, g.descricao),
    h("p", { class: "calculo" }, `Contagem do Radar: ${plural(ms.length, "proposta", "propostas")} de vereadores no período, `,
      "da sessão mais recente para a mais antiga. ", h("a", { href: "#/sobre/regras" }, "Como as propostas são agrupadas"), "."),
    lista,
    h("p", {}, mais),
  ];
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
      h("div", { class: "card-cab" },
        h("div", { class: "cracha-id" }, foto(v, "foto"), h("h1", {}, v.nome)),
        h("span", { class: "partido" }, v.partido)),
      h("p", { class: "civil" }, `Nome civil: ${v.nome_completo}`),
      h("p", { class: "fonte" }, fonte(v.fonte, "Ficha oficial na Câmara")),
      h("ul", { class: "indice", "aria-label": "Seções desta página" },
        h("li", {}, h("a", { href: `${base}/presenca` }, "Presença")),
        h("li", {}, h("a", { href: `${base}/propostas` }, `Propostas (${r.materias.length})`)),
        h("li", {}, h("a", { href: `${base}/votacoes` }, `Votações (${r.votos.length})`)))),

    // Presença
    h("h2", { id: "presenca" }, "Presença nas sessões"),
    h("p", { class: "destaque" }, `${r.presencas} de ${r.sessoes}`,
      h("span", { class: "destaque-sub" }, ` sessões (${pct(r.presencas, r.sessoes)}%)`)),
    medidor(r.presencas, r.sessoes, "Sessões com presença"),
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
    r.materias.length ? barraGrupos(r.materias, `Propostas de ${v.nome} por grupo`) : null,
    r.materias.length ? h("p", { class: "calculo" }, "Contagem e percentuais do Radar.") : null,
    blocoGrupos(r.materias, { abrir: grupoAberto }),

    // Votações
    h("h2", { id: "votacoes" }, `Votações nominais (${r.votos.length})`),
    h("p", { class: "nota" },
      "Votações da Ordem do Dia em que a ata registra o voto de cada vereador pelo nome. ",
      "Em algumas votações a ata não lista o nome de quem preside a sessão."),
    r.votos.length ? h("p", { class: "calculo" },
      `Contagem do Radar: votou em ${votou(r).length}; registrado como ausente em `,
      `${r.votos.length - votou(r).length} dessas votações.`) : null,
    filtroVotos(r.votos),
  ];
}

/** Tipo de voto para o filtro: as grafias de abstenção na ata viram uma só opção. */
function tipoVoto(voto) {
  return ["ME ABSTENHO", "ABSTENÇÃO", "ABSTENCAO"].includes(voto) ? "ABSTENCAO" : voto;
}

/** Lista de votos do vereador com botões para ver só um tipo de voto (ex.: quando não votou "aprovo"). */
function filtroVotos(votos) {
  if (!votos.length) return h("p", { class: "vazio" }, "Nenhum voto nominal deste vereador nas atas do período.");
  const opcoes = [
    ["todos", "Todos", () => true],
    ["nao-aprovou", "Não votou \"aprovo\"", (x) => x.voto !== "APROVO"],
    ["APROVO", "Aprovou", (x) => x.voto === "APROVO"],
    ["REJEITO", "Rejeitou", (x) => x.voto === "REJEITO"],
    ["ABSTENCAO", "Absteve-se", (x) => tipoVoto(x.voto) === "ABSTENCAO"],
    ["AUSENTE", "Ausente na votação", (x) => x.voto === "AUSENTE"],
  ];
  const lista = h("div", { "aria-live": "polite" });
  const botoes = opcoes.map(([id, texto, f]) => {
    const n = votos.filter(f).length;
    return h("button", { type: "button", class: "botao", "data-filtro": id, "aria-pressed": id === "todos" ? "true" : "false",
      disabled: n === 0 && id !== "todos", onclick: () => mostrar(id) }, `${texto} (${n})`);
  });
  function mostrar(id) {
    const f = opcoes.find((o) => o[0] === id)[2];
    botoes.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.filtro === id)));
    const vs = votos.filter(f);
    preencher(lista, listaOuVazio(vs.map(({ vt, voto }) => cardVoto(vt, voto)), "Nenhum voto deste tipo no período."));
  }
  mostrar("todos");
  return [
    h("div", { class: "filtro-votos", role: "group", "aria-label": "Mostrar votos por tipo (contagem do Radar)" }, botoes),
    lista,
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
    resultados,
  ];
}

// ---------------------------------------------------------------- bairros e pedidos repetidos

/** Aviso obrigatório em toda tela que junta pedidos por local ou tema (princípio 5 do projeto). */
/** Aviso obrigatório sobre pedidos repetidos (princípio 5). Fica no rodapé de todas as páginas, em letra
 * pequena, e como parágrafo comum na página Sobre. Texto único: não repita esta redação em outro lugar. */
function avisoRepeticao() {
  return [
    h("strong", {}, "Pedido repetido não é prova de omissão."),
    " Pedidos repetidos não significam, necessariamente, omissão da Prefeitura (Poder Executivo). ",
    "Um pedido pode voltar porque o serviço está em andamento ou depende de orçamento, licitação ou outro órgão; ",
    "porque vereadores diferentes pediram a mesma coisa; ou porque o problema reapareceu depois de resolvido. ",
    "O Radar mostra apenas os pedidos registrados nas atas da Câmara. Ele não tem informação sobre o atendimento.",
  ];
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

/** Filtro por tema (cálculo do Radar): quantos pedidos têm cada tema, do mais frequente ao menos. */
function chipsTemas(ativo) {
  const pedidos = D.materias.filter((m) => TIPOS_DE_PEDIDO.includes(m.tipo));
  const temas = D.temas.map((t) => ({ t, n: pedidos.filter((m) => (m.temas || []).includes(t.id)).length }))
    .filter((x) => x.n).sort((a, b) => b.n - a.n || a.t.nome.localeCompare(b.t.nome, "pt-BR"));
  const chip = (href, texto, n, atual) => h("li", {}, h("a", { class: "chip", href, "aria-current": atual ? "true" : null },
    texto, h("span", { class: "chip-n" }, String(n))));
  return [
    h("ul", { class: "chips", "aria-label": "Filtrar por tema (número de pedidos, contagem do Radar)" },
      chip("#/bairros", "Todos os temas", pedidos.length, !ativo),
      temas.map(({ t, n }) => chip(`#/bairros?tema=${t.id}`, t.nome, n, ativo === t.id))),
    h("p", { class: "calculo" }, "Número de indicações e requerimentos com cada tema, identificado pelo Radar no texto da ata. ",
      "Um pedido pode ter mais de um tema."),
  ];
}

function telaBairros(qInicial, temaInicial) {
  const resultados = h("div", { "aria-live": "polite" });
  const tema = temaPorId.get(temaInicial) ? temaInicial : null;
  const bairros = D.locais.filter((l) => l.tipo === "bairro");
  const vias = D.locais.filter((l) => l.tipo === "via");

  function desenhar(q) {
    const termos = sem(q).split(/\s+/).filter(Boolean);
    if (sem(q).trim().length < 3 && tema) {
      const nome = temaPorId.get(tema).nome;
      const doTema = D.materias.filter((m) => TIPOS_DE_PEDIDO.includes(m.tipo) && (m.temas || []).includes(tema));
      const bloco = blocoGrupos(doTema, { comAutor: true, prefixoId: "tema-grupo" });
      bloco[1].querySelectorAll("details.grupo").forEach((d) => { d.open = d.querySelector(".grupo-qtd").textContent !== "0"; });
      preencher(resultados,
        h("h2", {}, `Tema: ${nome}`),
        chipsTemas(tema),
        h("h3", {}, "Pedidos repetidos com este tema"),
        listaOuVazio(D.recorrencias.filter((r) => r.tema === tema).map((r) => cardRecorrencia(r, { comLocal: true })),
          "Nenhum pedido repetido com este tema no período."),
        h("h3", {}, `Todos os pedidos com este tema (${doTema.length})`),
        bloco);
      return;
    }
    if (sem(q).trim().length < 3) {
      preencher(resultados,
        h("h2", {}, "O que mais pedem"),
        chipsTemas(null),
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
      "Não há notas nem opiniões: apenas os dados e o link para o documento de origem."),

    h("h2", {}, "De onde vêm os dados"),
    h("ul", {},
      h("li", {}, "Vereadores e sessões: ", fonte(D.fonte_base, "sistema de processo legislativo (SAPL) da Câmara"), "."),
      h("li", {}, "Presença, indicações, requerimentos, moções, projetos e votações nominais: texto das atas das sessões, em PDF, publicadas no mesmo sistema.")),

    h("h2", { id: "numeros" }, "O que significam os números"),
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
    h("p", {}, avisoRepeticao()),

    h("h2", { id: "ordenacao" }, "Ordenar a lista de vereadores"),
    h("p", {}, "A lista abre em ordem alfabética. Quem usa o site pode reordená-la por uma das contagens do Radar ",
      "(sessões com presença, propostas de cada grupo ou votos nominais dados), do maior número para o menor; empates ficam em ordem alfabética."),
    h("p", {}, "Ordenar por um número não é avaliação de desempenho. Uma indicação pode pedir um buraco tapado ou uma obra grande; ",
      "um projeto de lei pode ter sido escrito pelo vereador ou só apresentado por ele; a presença conta só a chamada do início da Ordem do Dia. ",
      "O site não usa cores para indicar números \"bons\" ou \"ruins\"."),

    h("h2", { id: "subsidio" }, "Subsídio"),
    h("p", {}, "O valor vem da página \"Subsídios de Vereadores e Presidente\", no site da Câmara, lida pelo robô a cada atualização. ",
      "O Radar copia a lista de anos e valores como está publicada: não calcula reajustes nem estima anos que a página não traz. ",
      "Se a página sair do ar, o site mantém o último valor lido e o robô registra um alerta."),
    D.subsidio ? h("p", { class: "fonte" }, fonte(D.subsidio.fonte, "Página de subsídios no site da Câmara")) : null,

    h("h2", {}, "Limites desta versão"),
    h("ul", {},
      h("li", {}, `Versão de teste: cobre ${D.sessoes.length} sessões, de ${D.periodo.inicio} a ${D.periodo.fim}.`),
      h("li", {}, "As atas são lidas por um programa. Erros de digitação na ata ou na leitura do PDF podem gerar erros aqui. Em caso de dúvida, vale o documento oficial."),
      h("li", {}, "O sistema da Câmara é acessado por http (sem cadeado), porque o certificado de segurança do endereço https não é reconhecido. Os links para a fonte usam o mesmo endereço que o site da Câmara publica.")),

    h("h2", { id: "correcoes" }, "Encontrou um erro?"),
    contato,

    h("h2", { id: "visitas" }, "Contagem de visitas"),
    h("p", {}, "O número de visitas no rodapé vem do ",
      h("a", { href: "https://www.goatcounter.com/", target: "_blank", rel: "noopener" }, "GoatCounter"),
      ", um serviço de estatísticas de código aberto. Ele não usa cookies e não guarda dados que identifiquem quem visita. ",
      "O Radar envia só o endereço da tela aberta (por exemplo, a página de um vereador); o que é digitado na busca não é enviado."),
    h("p", {}, "O número é aproximado: bloqueadores de anúncio impedem a contagem, e acessos de robôs conhecidos são descartados pelo serviço."),

    h("h2", {}, "Quem faz"),
    h("p", {}, "Projeto independente, sem vínculo com a Câmara Municipal de Itupeva, com a Prefeitura ou com partidos."),
  ];
}

// ---------------------------------------------------------------- contagem de visitas (GoatCounter)

/** Conta a tela atual. Só o caminho da rota é enviado (ex.: /vereador/30): o texto digitado
 * na busca (?q=...) fica de fora. Se o script do GoatCounter for bloqueado, nada acontece. */
function contarVisita(caminho) {
  const enviar = () => window.goatcounter.count({ path: caminho || "/", title: document.title });
  if (window.goatcounter && window.goatcounter.count) { enviar(); return; }
  const script = document.getElementById("goatcounter");
  if (script) script.addEventListener("load", enviar, { once: true });
}

/** Total de visitas no rodapé, lido do contador público do GoatCounter. Se falhar, o rodapé segue sem ele. */
async function mostrarVisitas() {
  try {
    const resp = await fetch(`${CONTADOR_VISITAS}/counter/TOTAL.json`);
    if (!resp.ok) return;
    const { count } = await resp.json();
    if (!count) return;
    const p = document.getElementById("rodape-visitas");
    preencher(p, `Visitas ao site: ${count} (contagem do GoatCounter; `,
      h("a", { href: "#/sobre/visitas" }, "como é feita"), ").");
    p.hidden = false;
  } catch (e) { /* contador fora do ar ou bloqueado */ }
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
  else if (partes[0] === "bairros") { tela = telaBairros(params.get("q"), params.get("tema")); rota = "bairros"; }
  else if (partes[0] === "local") { tela = telaLocal(decodeURIComponent(partes[1] || "")); rota = "bairros"; }
  else if (partes[0] === "grupo") { tela = telaGrupo(partes[1]); rota = "vereadores"; }
  else if (partes[0] === "sobre") { tela = telaSobre(); rota = "sobre"; secao = partes[1]; }
  else if (partes.length === 0) { tela = telaVereadores(); rota = "vereadores"; }
  else { tela = telaNaoEncontrada(); }

  preencher(main, tela);
  main.classList.toggle("larga", partes.length === 0);  // a página inicial usa a largura toda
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
  contarVisita(caminho);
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
    faixa.append(h("p", {}, `Dados de ${D.sessoes.length} sessões, de ${D.periodo.inicio} a ${D.periodo.fim}.`));
    faixa.hidden = false;
  }
  const gerado = new Date(D.gerado_em);
  document.getElementById("rodape-atualizacao").textContent =
    `Dados coletados em ${gerado.toLocaleDateString("pt-BR")}.`;
  preencher(document.getElementById("rodape-aviso"), avisoRepeticao());  // princípio 5, em todas as páginas
  if (CONTATO_CORRECOES.url) {  // princípio 6: o contato para correções aparece em todas as páginas
    preencher(document.getElementById("rodape-contato"), "Encontrou um erro? Avise na ",
      h("a", { href: CONTATO_CORRECOES.url, target: "_blank", rel: "noopener" }, CONTATO_CORRECOES.texto), ".");
  }

  window.addEventListener("hashchange", rotear);
  rotear();
  mostrarVisitas();
}

iniciar();
