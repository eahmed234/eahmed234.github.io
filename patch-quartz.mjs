import fs from "fs";
import path from "path";

// Support being executed from either vault root or .quartz
const prefix = fs.existsSync("node_modules") ? "" : ".quartz/";

// 1. Patch files containing slugifyPath to use pure ASCII transliteration folding
const targetFiles = [
  `${prefix}node_modules/@quartz-community/crawl-links/dist/index.js`,
  `${prefix}node_modules/@quartz-community/bases-page/dist/chunk-Y4KGLVLV.js`,
  `${prefix}node_modules/@quartz-community/utils/dist/index.js`,
  `${prefix}node_modules/@quartz-community/utils/dist/path.js`,
  `${prefix}node_modules/@quartz-community/canvas-page/dist/index.js`,
  `${prefix}node_modules/@quartz-community/canvas-page/dist/components/index.js`,
  `${prefix}node_modules/@quartz-community/obsidian-flavored-markdown/dist/index.js`,
  `${prefix}node_modules/@quartz-community/note-properties/dist/index.js`,
  `${prefix}node_modules/@quartz-community/note-properties/dist/components/index.js`
];

const slugRegex = /function slugifyPath\([a-zA-Z0-9_]*\)\s*\{[\s\S]*?\n\}/g;

let patchedCount = 0;
for (const file of targetFiles) {
  if (!fs.existsSync(file)) {
    console.warn(`File not found: ${file}`);
    continue;
  }
  let text = fs.readFileSync(file, "utf8");
  if (slugRegex.test(text)) {
    text = text.replace(slugRegex, (match) => {
      const param = match.match(/function slugifyPath\(([a-zA-Z0-9_]*)\)/)[1];
      return `function slugifyPath(${param}) {
  return ${param}
    .normalize("NFD")
    .replace(/[\\u0300-\\u036f]/g, "")
    .replace(/[ʿʻʾʽ\`\\u02BF\\u02BE\\u2018\\u2019]/g, "")
    .replace(/[\\u0600-\\u06FF]/g, "")
    .split("/")
    .map(
      (segment) => segment.replace(/\\s+/g, "-").replace(/&/g, "-and-").replace(/%/g, "-percent").replace(/\\?/g, "").replace(/#/g, "").replace(/[<>:"|*]/g, "").toLowerCase()
    ).join("/").replace(/\\/$/, "");
}`;
    });
    fs.writeFileSync(file, text);
    patchedCount++;
  }
}
console.log(`Patched ${patchedCount} files with ASCII slugifyPath.`);

// 2. Patch alias-redirects
const aliasFile = `${prefix}node_modules/@quartz-community/alias-redirects/dist/index.js`;
if (fs.existsSync(aliasFile)) {
  let text = fs.readFileSync(aliasFile, "utf8");
  if (!text.includes("function slugifyAlias")) {
  let text = fs.readFileSync(aliasFile, "utf8");

  const oldEndsWith = `function endsWith(s2, suffix) {
  return s2 === suffix || s2.endsWith("/" + suffix);
}`;
  const newEndsWith = `function endsWith(s2, suffix) {
  if (typeof s2 !== "string") return false;
  return s2 === suffix || s2.endsWith("/" + suffix);
}`;
  text = text.replace(oldEndsWith, newEndsWith);

  const oldPathToRoot = `function pathToRoot(slug2) {
  let rootPath = slug2.split("/").filter((x2) => x2 !== "").slice(0, -1).map((_2) => "..").join("/");
  if (rootPath.length === 0) {
    rootPath = ".";
  }
  return rootPath;
}`;
  const newPathToRoot = `function pathToRoot(slug2) {
  if (!slug2 || typeof slug2 !== "string") return ".";
  let rootPath = slug2.split("/").filter((x2) => x2 !== "").slice(0, -1).map((_2) => "..").join("/");
  if (rootPath.length === 0) {
    rootPath = ".";
  }
  return rootPath;
}`;
  text = text.replace(oldPathToRoot, newPathToRoot);

  const newProcess = `function slugifyAlias(s) {
  if (!s || typeof s !== "string") return "";
  const cleaned = s
    .normalize("NFD")
    .replace(/[\\u0300-\\u036f]/g, "")
    .replace(/[ʿʻʾʽ\`\\u02BF\\u02BE\\u2018\\u2019]/g, "")
    .replace(/[\\u0600-\\u06FF]/g, "")
    .split("/")
    .map(
      (segment) => segment.replace(/\\s+/g, "-").replace(/&/g, "-and-").replace(/%/g, "-percent").replace(/\\?/g, "").replace(/#/g, "").replace(/[<>:"|*]/g, "").toLowerCase()
    ).join("/").replace(/\\/$/, "");
  return cleaned;
}

function* processAliases(ctx, file, emittedPaths) {
  if (!file?.data?.slug) return;
  const ogSlug = simplifySlug(String(file.data.slug));
  for (const rawAlias of file.data.aliases ?? []) {
    if (!rawAlias || typeof rawAlias !== "string") continue;
    const aliasTarget = slugifyAlias(rawAlias);
    if (!aliasTarget || aliasTarget === ogSlug) continue;
    const aliasTargetSlug = isRelativeURL(aliasTarget) ? path.normalize(path.join(ogSlug, "..", aliasTarget)) : aliasTarget;
    if (!aliasTargetSlug || typeof aliasTargetSlug !== "string" || emittedPaths.has(aliasTargetSlug)) continue;
    emittedPaths.add(aliasTargetSlug);
    const redirUrl = resolveRelative(aliasTargetSlug, ogSlug);
    yield write(ctx, aliasTargetSlug, ".html", redirectHtml(ogSlug, redirUrl));
  }
}`;
  text = text.replace(/function\* processAliases\(ctx, file, emittedPaths\) \{[\s\S]*?\n\}/, newProcess);
  fs.writeFileSync(aliasFile, text);
  console.log("Patched alias-redirects successfully.");
  }
} else {
  console.warn(`AliasRedirects file not found: ${aliasFile}`);
}


// 3. Ensure Noto Naskh Arabic is fetched alongside Noto Serif
const themeFile = `${prefix}quartz/util/theme.ts`;
if (fs.existsSync(themeFile)) {
  let text = fs.readFileSync(themeFile, "utf8");
  if (!text.includes("Noto+Naskh+Arabic")) {
    text = text.replace(
      "return `https://fonts.googleapis.com/css2?family=${headerFont}&family=${bodyFont}&family=${codeFont}&display=swap`",
      "return `https://fonts.googleapis.com/css2?family=${headerFont}&family=${bodyFont}&family=${codeFont}&family=Noto+Naskh+Arabic:wght@400;600;700&display=swap`"
    );
    fs.writeFileSync(themeFile, text);
    console.log("Patched googleFontHref in theme.ts to include Noto Naskh Arabic.");
  }
}


// 4. Match Obsidian dynamic graph behavior (interactive hover-revealed labels, direct pointerover, crisp text)
const graphFiles = [
  `${prefix}node_modules/@quartz-community/graph/dist/index.js`,
  `${prefix}node_modules/@quartz-community/graph/dist/components/index.js`
];

for (const graphFile of graphFiles) {
  if (!fs.existsSync(graphFile)) continue;
  let text = fs.readFileSync(graphFile, "utf8");

  // A. Generous hitArea on bubbles so hover is immediate and accurate
  const oldCircle = "var U=new o.Graphics;U.circle(0,0,Tu),U.fill({color:De?He:le}),De&&U.stroke({width:2,color:ue}),U.eventMode=\"static\",U.cursor=\"pointer\",U.label=ie,";
  const newCircle = "var U=new o.Graphics;U.circle(0,0,Tu),U.fill({color:De?He:le}),De&&U.stroke({width:2,color:ue}),U.hitArea=new o.Circle(0,0,Math.max(Tu+10,16)),U.eventMode=\"static\",U.cursor=\"pointer\",U.label=ie,";
  if (text.includes(oldCircle)) {
    text = text.replace(oldCircle, newCircle);
  }

  // B. Obsidian typography: clean font with contrast outline stroke, crisp resolution
  const oldText = "style:{fontSize:We*15,fill:ze,fontFamily:Ne},resolution:window.devicePixelRatio*4";
  const newText = "style:{fontSize:Math.max(We*16,12),fill:ze,fontFamily:Ne,stroke:{color:He,width:3},padding:4},resolution:window.devicePixelRatio*4";
  if (text.includes(oldText)) {
    text = text.replace(oldText, newText);
  }

  // C. Immediate hover trigger with pointerenter
  const oldPointer = "A.on(\"pointerover\",function(N){Wu(F.id),j=v.alpha,Eu||Au()}),A.on(\"pointerleave\",function(){Wu(null),v.alpha=j,Eu||Au()})";
  const newPointer = "A.on(\"pointerenter\",function(N){Wu(F.id),Au()}),A.on(\"pointerleave\",function(){Wu(null),Au()})";
  if (text.includes(oldPointer)) {
    text = text.replace(oldPointer, newPointer);
  }

  // D. Dynamic label visibility matching Obsidian:
  //    - Idle: labels are 100% hidden (clean, uncluttered graph)
  //    - Hovered node: label is 100% visible, scaled up, and elevated to top
  //    - Neighbor nodes: labels become visible (0.9 alpha) so you see connections!
  const newQe = "function qe(){for(var i=1/qu,l=i*1.2,F=0;F<L.length;F++){var A=L[F];if(_u===A.simulationData.id){A.label.alpha=1;A.label.scale.set(l);vu.addChild(A.label)}else if(_u!==null&&A.active){A.label.alpha=0.9;A.label.scale.set(i);vu.addChild(A.label)}else{A.label.scale.set(i);A.label.alpha=0}}}";
  text = text.replace(/function qe\(\)\{[\s\S]*?\}\}\}/g, newQe);

  // E. Zoom label updates: maintain dynamic hover visibility while zooming
  const newUt = "for(var v=0;v<vu.children.length;v++){var j=vu.children[v];if(A.indexOf(j)===-1){j.alpha=0}}";
  text = text.replace(/for\(var v=0;v<vu\.children\.length;v\+\+\)\{var j=vu\.children\[v\];A\.indexOf\(j\)===-1&&\(j\.alpha=F\)\}/g, newUt);
  text = text.replace(/for\(var v=0;v<vu\.children\.length;v\+\+\)\{var j=vu\.children\[v\];if\(A\.indexOf\(j\)===-1\)\{j\.alpha=_u===null\?[\s\S]*?:0\)\}\}/g, newUt);

  // F. Smooth elastic physics (damping 0.35)
  const oldSim = "var au=a.forceSimulation(nu)";
  const newSim = "var au=a.forceSimulation(nu).velocityDecay(0.35)";
  if (text.includes(oldSim) && !text.includes(newSim)) {
    text = text.replace(oldSim, newSim);
  }

  // G. Homepage "/" and "index" resolution to "the-sirah"
  const oldM = "var m=Fu(w);m===\"\"&&(m=\"index\");";
  const newM = "var m=Fu(w);(m===\"\"||m===\"/\")&&(m=\"the-sirah\");m===\"index\"&&(m=\"the-sirah\");";
  if (text.includes(oldM)) {
    text = text.replace(oldM, newM);
  }

  // H. Generous drag hit tolerance (20px instead of 5px)
  const oldJe = "var Je=function(i){for(var l=(i.x-P.x)/P.k,F=(i.y-P.y)/P.k,A=0;A<nu.length;A++){var v=nu[A],j=l-v.x-R/2,N=F-v.y-O/2,K=Math.sqrt(j*j+N*N),gu=ae(v);if(K<gu+5)return v}return null}";
  const newJe = "var Je=function(i){for(var l=(i.x-P.x)/P.k,F=(i.y-P.y)/P.k,A=0;A<nu.length;A++){var v=nu[A],j=l-v.x-R/2,N=F-v.y-O/2,K=Math.sqrt(j*j+N*N),gu=Math.max(ae(v)+12,20);if(K<gu)return v}return null}";
  if (text.includes(oldJe)) {
    text = text.replace(oldJe, newJe);
  }

  // I. Full canvas-level pointermove hit detection (guarantees 100% of dots respond on hover without pixel-hunting)
  const oldDrag = "Qe=a.drag().container(Z.canvas).subject(Je).on(\"start\",Xe).on(\"drag\",Ye).on(\"end\",Ze);a.select(Z.canvas).call(Qe)";
  const newDrag = "Qe=a.drag().container(Z.canvas).subject(Je).on(\"start\",Xe).on(\"drag\",Ye).on(\"end\",Ze);a.select(Z.canvas).call(Qe);Z.canvas.addEventListener(\"pointermove\",function(ev){var rect=Z.canvas.getBoundingClientRect();var sx=ev.clientX-rect.left,sy=ev.clientY-rect.top;var wx=(sx-P.x)/P.k-R/2,wy=(sy-P.y)/P.k-O/2;var hit=null,minDist=Infinity;for(var ai=0;ai<nu.length;ai++){var node=nu[ai];var dx=wx-node.x,dy=wy-node.y;var dist=Math.sqrt(dx*dx+dy*dy);var rHit=Math.max(ae(node)+10,18);if(dist<rHit&&dist<minDist){minDist=dist;hit=node;}}if(hit){if(_u!==hit.id){Wu(hit.id);Au();Z.canvas.style.cursor=\"pointer\";}}else{if(_u!==null&&!Eu){Wu(null);Au();Z.canvas.style.cursor=\"default\";}}});Z.canvas.addEventListener(\"pointerleave\",function(){if(!Eu&&_u!==null){Wu(null);Au();Z.canvas.style.cursor=\"default\";}});";
  if (text.includes(oldDrag) && !text.includes("Z.canvas.addEventListener(\"pointermove\"")) {
    text = text.replace(oldDrag, newDrag);
  }

  fs.writeFileSync(graphFile, text);
  console.log(`Patched graph component in ${graphFile} for dynamic Obsidian-style labels, 100% reliable canvas hover, and smooth physics.`);
}


// 5. Search: fold diacritics and split on punctuation, so that "Abu Bakr" finds "Abū Bakr al-Ṣiddīq",
//    "khattab" finds "al-Khaṭṭāb" and "aisha" finds "ʿĀʾishah". Quartz's own tokenizer only lower-cases
//    and splits on spaces. The same folding is applied to the result snippet and its highlighting.
//    A "names" field is also added to the index, so that "Omar" or "Battle of Uhud" — names that
//    site_search.py supplies, and that are not in the title — rank as title matches do.
//    The search script is stored inside a template literal, so the injected code must not contain
//    backslashes, backticks or "${".
//    If Quartz changes and a pattern below is not found, the build FAILS on purpose: a site whose
//    search cannot find "Abu Bakr" should not be deployed silently. (build.sh pins the Quartz commit,
//    so this can only happen when QUARTZ_REF is raised.)
const searchFiles = [
  `${prefix}node_modules/@quartz-community/search/dist/index.js`,
  `${prefix}node_modules/@quartz-community/search/dist/components/index.js`
];
const SEARCH_MARK = "__nwFold";
const searchHelpers =
  'var __nwFold=function(s){var o="";for(var ch of String(s).normalize("NFD")){var k=ch.codePointAt(0);' +
  // combining marks; modifier letters incl. the IJMES ʿayn / hamzah; curly and straight apostrophes;
  // backtick; Arabic tashkīl, dagger alif and taṭwīl
  'if(k>=768&&k<=879||k>=697&&k<=703||k===8216||k===8217||k===39||k===96||k>=1611&&k<=1631||k===1648||k===1600)continue;' +
  'o+=ch}return o.toLowerCase()},' +
  // ASCII punctuation, general punctuation, guillemets, Arabic punctuation and ﷺ become spaces
  '__nwTok=function(s){var o="";for(var ch of __nwFold(s)){var k=ch.codePointAt(0);' +
  'o+=(k<128&&!(k>=48&&k<=57||k>=97&&k<=122)||k>=8192&&k<=8303||k===171||k===187||k===183||k===1548||k===1563||k===1567||k===65018)?" ":ch}return o},' +
  // does word w contain a token starting with query term q?
  '__nwHit=function(w,q){q=__nwTok(q).trim();return q!==""&&(" "+__nwTok(w)).includes(" "+q)};';
const searchEdits = [
  // helpers, defined once before the search state
  ['var Me="basic"', searchHelpers + 'var Me="basic"'],
  // tokenizer used for both the index and the query
  ["i=t.toLowerCase(),s=0;for(let u of i)", "i=__nwTok(t),s=0;for(let u of i)"],
  // snippet window: count words that match a query term after folding
  ["c.toLowerCase().startsWith(g.toLowerCase())", "__nwHit(c,g)"],
  // highlighting: match after folding …
  ["l.toLowerCase().includes(f.toLowerCase())", "__nwHit(l,f)"],
  // … and when the literal query is not in the word (Abu vs Abū), highlight the whole word
  ["</span>\\`);break}", "</span>\\`);h===l&&(h='<span class=\"highlight\">'+l+'</span>');break}"],
  // when no word of the text matches (the note was found by another name), show its opening, not its end
  ["D>=f&&(f=D,a=c)", "D>f&&(f=D,a=c)"],
  // a third searched field, "names": the other names site_search.py writes into contentIndex.json as
  // `otherNames` (aliases, English names, common spellings). Ranked with the title, ahead of body text.
  ['index:[{field:"title",tokenize:"forward"},', 'index:[{field:"title",tokenize:"forward"},{field:"names",tokenize:"forward"},'],
  ['title:i.title||"",content:i.content||""', 'title:i.title||"",names:i.otherNames||"",content:i.content||""', 2],
  ['index:["title","content"]}', 'index:["title","names","content"]}'],
  ["Nt=[...new Set(h.flatMap(at=>ct(at)))]", 'Nt=[...new Set(h.flatMap(at=>at==="title"?["title","names"]:[at]).flatMap(at=>ct(at)))]'],
];
let searchPatched = 0;
for (const file of searchFiles) {
  if (!fs.existsSync(file)) continue;
  let text = fs.readFileSync(file, "utf8");
  if (text.includes(SEARCH_MARK)) { searchPatched++; continue; }
  for (const [from, to, times = 1] of searchEdits) {
    const n = text.split(from).length - 1;
    if (n !== times) {
      console.error(`Search patch: expected ${times} occurrence(s) of ${JSON.stringify(from)} in ${file}, found ${n}.`);
      console.error("Quartz's search script has changed; update section 5 of patch-quartz.mjs (see CLAUDE.md, Search).");
      process.exit(1);
    }
    text = text.split(from).join(to);
  }
  fs.writeFileSync(file, text);
  searchPatched++;
}
if (searchPatched === 0) {
  console.error("Search patch: @quartz-community/search was not found; refusing to build a site with unfolded search.");
  process.exit(1);
}
console.log(`Patched search in ${searchPatched} file(s): diacritics folded, punctuation split, other names indexed.`);

// 6. Fetch static/contentIndex.json (the text of every note) only when it is first needed, not on every
//    page view. Quartz's page script starts the fetch at once and its search script indexes the result
//    before it even wires up the search button. Here fetchData becomes a promise-like object that fetches
//    on first use, and the search script wires up first and loads the index when search is opened or
//    typed into, showing a line while it waits. Kept apart from section 5, so that a .quartz already
//    carrying that patch still gets this one. As above, a pattern that is not found FAILS the build.
//    (Link prefetching, which also reads the index on every page, is off: prefetch in quartz.config.yaml.)
function applyEdits(file, mark, edits, what) {
  let text = fs.readFileSync(file, "utf8");
  if (text.includes(mark)) return;
  for (const [from, to] of edits) {
    const n = text.split(from).length - 1;
    if (n !== 1) {
      console.error(`${what} patch: expected 1 occurrence of ${JSON.stringify(from)} in ${file}, found ${n}.`);
      console.error("Quartz has changed; update section 6 of patch-quartz.mjs.");
      process.exit(1);
    }
    text = text.split(from).join(to);
  }
  fs.writeFileSync(file, text);
}

const renderPageFile = `${prefix}quartz/components/renderPage.tsx`;
if (!fs.existsSync(renderPageFile)) {
  console.error(`Lazy index patch: ${renderPageFile} not found.`);
  process.exit(1);
}
applyEdits(renderPageFile, "__nwLazy", [
  [
    '`const fetchData = fetch("${contentIndexPath}")` +',
    '`const fetchData = (function __nwLazy() { var p; function load() { return p || (p = fetch("${contentIndexPath}")` +',
  ],
  [
    '`.catch(e => { console.warn("[Quartz] Could not load ${contentIndexPath} (" + e.message + "); is configuration.contentIndex disabled?"); return {} });` +',
    '`.catch(e => { p = null; console.warn("[Quartz] Could not load ${contentIndexPath} (" + e.message + ")"); throw e })) }` +\n' +
      '    `return { then: (a, b) => load().then(a, b), catch: (b) => load().catch(b) } })();` +',
  ],
], "Lazy index");

// Injected into a template literal, like section 5: no backslashes, backticks or "${" in these strings.
const lazyEdits = [
  // one load however many callers; a failed one can be tried again
  [
    "async function Si(){Rt||(Z=await bi(),await ki(),Rt=!0)}",
    "var __nwLoad=null;function Si(){return Rt?Promise.resolve():__nwLoad||(__nwLoad=(async()=>{Z=await bi(),await ki(),Rt=!0})()" +
      ".catch(e=>{__nwLoad=null;throw e}))}" +
      // show a line while loading, and say so if it fails
      'function __nwWait(box){if(Rt)return Promise.resolve(!0);__nwSay(box,"Loading search…");' +
      'return Si().then(()=>(__nwSay(box,""),!0),()=>(__nwSay(box,"Search could not load. Check the connection and type again."),!1))}' +
      'function __nwSay(box,msg){let el=box.querySelector(".search-status");' +
      'if(!el){el=document.createElement("div");el.className="search-status";el.setAttribute("role","status");box.insertBefore(el,box.querySelector(".search-layout"))}' +
      "el.textContent=msg;el.hidden=!msg}",
  ],
  // wire up the page without waiting for the index
  ["async function Mn(){Ai(),await Si(),await wi(),Li()}", "async function Mn(){Ai(),await wi(),Li()}"],
  // opening the search starts the load
  ['r.setAttribute("aria-expanded","true"),i.focus()}', 'r.setAttribute("aria-expanded","true"),i.focus(),__nwWait(s.parentElement)}'],
  // text typed before the index arrives is searched when it does (only for what is in the box by then)
  ["let A=_.target.value;bt=A;", "let A=_.target.value;bt=A;if(!Rt&&A.trim()){if(!await __nwWait(s.parentElement)||i.value!==A)return}"],
];
let lazyPatched = 0;
for (const file of searchFiles) {
  if (!fs.existsSync(file)) continue;
  applyEdits(file, "__nwLoad", lazyEdits, "Lazy search");
  lazyPatched++;
}
if (lazyPatched === 0) {
  console.error("Lazy search patch: @quartz-community/search was not found.");
  process.exit(1);
}
console.log(`Content index loads on first use (search script patched in ${lazyPatched} file(s)).`);

// 7. Page descriptions (search engines, link previews, the feed). The plugin takes the page's text from the
//    title on and ends a sentence at every ". ", so "Waraqah b. Nawfal" ended there, and footnote numbers ran
//    into the words. Take the lead paragraph instead (the first that is not the italic line under the title),
//    without footnote numbers, and do not end a sentence at an abbreviation.
const descriptionFile = `${prefix}node_modules/@quartz-community/description/dist/index.js`;
if (!fs.existsSync(descriptionFile)) {
  console.error(`Description patch: ${descriptionFile} not found.`);
  process.exit(1);
}
applyEdits(descriptionFile, "__nwLead", [
  [
    "// src/transformer.ts\n",
    `function __nwText(node) {
  if (node.type === "text") return node.value;
  if (node.tagName === "sup" || !("children" in node)) return "";
  return node.children.map(__nwText).join("");
}
function __nwLead(tree) {
  for (const p of tree.children ?? []) {
    if (p.tagName !== "p") continue;
    const inside = p.children.filter((c) => c.tagName !== "sup" && !(c.type === "text" && !c.value.trim()));
    const text = __nwText(p).replace(/\\s+/g, " ").trim();
    if (text && !(inside.length === 1 && inside[0].tagName === "em")) return text;
  }
  return "";
}
function __nwSentences(text) {
  const out = [];
  let from = 0;
  for (const m of text.matchAll(/[.!?]["”’)»]*\\s+/g)) {
    const before = text.slice(from, m.index + 1);
    if (/(^|[\\s(])(b|bt|c|d|ca|no|nos|vol|vols|p|pp|n|v|r|cf|ed)\\.$/i.test(before)) continue;
    out.push(text.slice(from, m.index + m[0].length).trim());
    from = m.index + m[0].length;
  }
  if (from < text.length) out.push(text.slice(from).trim());
  return out;
}

// src/transformer.ts
`,
  ],
  ["const desc = text;", "const lead = __nwLead(tree);\n            const desc = lead ? escapeHTML(lead) : text;"],
  ['const sentences = desc.replace(/\\s+/g, " ").split(/\\.\\s/);', 'const sentences = __nwSentences(desc.replace(/\\s+/g, " "));'],
  ['const currentSentence = sentence.endsWith(".") ? sentence : sentence + ".";', "const currentSentence = sentence;"],
  // a first sentence like "Fadak was a village at Khaybar." says too little alone: take the next one too
  ["nextLength <= opts.descriptionLength || sentenceIdx === 0", "nextLength <= opts.descriptionLength || finalDesc.length < 80"],
  [
    'finalDesc.slice(0, opts.maxDescriptionLength) + "..."',
    'finalDesc.slice(0, opts.maxDescriptionLength).replace(/[\\s,;:—–-]+\\S*$/, "") + "…"',
  ],
], "Description");
console.log("Page descriptions are taken from the lead paragraph.");

console.log("Quartz node_modules patched successfully for clean ASCII slugs!");
