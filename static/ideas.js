
(() => {
  const root = document.getElementById("ideaGraph");
  if (!root || !window.GRAPH) return;

  const GRAPH = window.GRAPH;
  const sourceNodes = GRAPH.nodes || [];
  const sourceLinks = GRAPH.connections || [];
  const views = GRAPH.layer_views || [];
  const entries = GRAPH.entries || [];
  const derivedPaths = GRAPH.derived_paths || [];
  const confluences = GRAPH.relational_confluences || [];
  const byNode = new Map(sourceNodes.map(n => [n.id, n]));
  const storageKey = `desplegar:memory:${location.pathname}:positions`;

  const typeLabels = {
    relato: "Relatos",
    elemento: "Elementos",
    vinculo: "Vinculos",
    lectura: "Lecturas IA",
    pregunta: "Preguntas",
    recurso: "Recursos"
  };
  const typeColors = {
    relato: "#2f3538",
    elemento: "#6f7069",
    vinculo: "#9b6250",
    lectura: "#315f6f",
    pregunta: "#9b2f35",
    recurso: "#4e7454"
  };

  let stored = {};
  try { stored = JSON.parse(localStorage.getItem(storageKey) || "{}"); } catch (_) { stored = {}; }

  const ideas = new Map();
  const edges = [];
  const edgeKeys = new Set();
  const addIdea = idea => {
    if (!idea || !idea.id) return null;
    if (ideas.has(idea.id)) return ideas.get(idea.id);
    const next = { links: [], ...idea };
    ideas.set(next.id, next);
    return next;
  };
  const addEdge = (a, b, label = "", kind = "direct", strength = 1) => {
    if (!a || !b || a === b || !ideas.has(a) || !ideas.has(b)) return;
    const key = [a, b, label, kind].join("|");
    const reverseKey = [b, a, label, kind].join("|");
    if (edgeKeys.has(key) || edgeKeys.has(reverseKey)) return;
    edgeKeys.add(key);
    edges.push({ a, b, label, kind, strength });
    const ia = ideas.get(a), ib = ideas.get(b);
    if (!ia.links.includes(b)) ia.links.push(b);
    if (!ib.links.includes(a)) ib.links.push(a);
  };

  sourceNodes.forEach(n => addIdea({
    id: `n:${n.id}`,
    refId: n.id,
    type: "elemento",
    title: n.label || "Elemento",
    subtitle: (n.node_type || "elemento").replaceAll("_", " "),
    body: n.description || "Elemento concreto de la situación.",
    meta: n.state || "emergente"
  }));

  sourceLinks.forEach(c => {
    const a = byNode.get(c.source_node_id);
    const b = byNode.get(c.target_node_id);
    addIdea({
      id: `c:${c.id}`,
      refId: c.id,
      type: "vinculo",
      title: `${a?.label || "?"} -> ${b?.label || "?"}`,
      subtitle: (c.relation_type || "relación").replaceAll("_", " "),
      body: c.description || "Relación detectada entre elementos de la situación. Esta relación también es una nota recorrible.",
      meta: c.state || "emergente"
    });
    addEdge(`n:${c.source_node_id}`, `c:${c.id}`, c.relation_type || "sale de", "relation-note", 0.85);
    addEdge(`c:${c.id}`, `n:${c.target_node_id}`, "llega a", "relation-note", 0.85);
    addEdge(`n:${c.source_node_id}`, `n:${c.target_node_id}`, (c.relation_type || "relación").replaceAll("_", " "), "direct", 1.35);
  });

  derivedPaths.slice(0, 36).forEach((path, idx) => {
    const a = `n:${path.source_node_id}`;
    const b = `n:${path.target_node_id}`;
    addEdge(a, b, path.relation_chain || "camino de dos pasos", "derived", 0.78);
    (path.via_node_ids || []).forEach(via => addEdge(a, `n:${via}`, "pasa por", "derived", 0.52));
  });

  confluences.slice(0, 36).forEach(conf => {
    const a = `n:${conf.node_a_id}`;
    const b = `n:${conf.node_b_id}`;
    const meeting = `n:${conf.meeting_node_id}`;
    addEdge(a, b, "confluyen", "confluence", 0.7);
    addEdge(a, meeting, "llega a confluencia", "confluence", 0.62);
    addEdge(b, meeting, "llega a confluencia", "confluence", 0.62);
  });

  entries.forEach((e, i) => {
    addIdea({
      id: `e:${e.id}`,
      refId: e.id,
      type: "relato",
      title: e.change_summary || `Relato ${i + 1}`,
      subtitle: (e.created_at || "").slice(0, 10),
      body: e.raw_text || e.assistant_text || "Entrada de conversacion.",
      meta: e.entry_type || "relato"
    });
    sourceNodes.forEach(n => {
      if ((n.source_entry_ids || []).includes(e.id)) addEdge(`e:${e.id}`, `n:${n.id}`, "menciona");
    });
    sourceLinks.forEach(c => {
      if ((c.source_entry_ids || []).includes(e.id)) addEdge(`e:${e.id}`, `c:${c.id}`, "hace visible");
    });
  });

  views.forEach((v, vi) => {
    const viewId = `v:${v.layer || v.label || vi}`;
    addIdea({
      id: viewId,
      type: "lectura",
      title: v.label || (v.layer || "Lectura").replaceAll("_", " "),
      subtitle: "recorrido de IA",
      body: [v.interest, v.research_focus, v.question].filter(Boolean).join("\n\n") || "Lectura interpretativa de la situación.",
      meta: "fuerza recorrida"
    });
    (v.node_reinterpretations || []).forEach(r => {
      const id = r.node_id || sourceNodes.find(n => n.label === r.node_label)?.id;
      addEdge(viewId, `n:${id}`, "relee");
    });
    (v.relation_reinterpretations || []).forEach(r => addEdge(viewId, `c:${r.connection_id}`, "relee vinculo"));
    (v.research_questions || []).slice(0, 8).forEach((q, idx) => {
      const text = typeof q === "string" ? q : (q.label || q.why || "Pregunta");
      const qid = `${viewId}:q:${idx}`;
      addIdea({ id: qid, type: "pregunta", title: text, subtitle: "dato a confirmar", body: text, meta: v.label || v.layer || "lectura" });
      addEdge(viewId, qid, "pregunta");
    });
    (v.ai_tools || []).slice(0, 6).forEach((tool, idx) => {
      const text = typeof tool === "string" ? tool : (tool.label || tool.why || "Usar IA");
      const rid = `${viewId}:r:${idx}`;
      addIdea({ id: rid, type: "recurso", title: text, subtitle: "recurso de investigacion", body: text, meta: v.label || v.layer || "IA" });
      addEdge(viewId, rid, "usa");
    });
  });

  const nodes = [...ideas.values()].map((idea, i) => {
    const saved = stored[idea.id];
    const ring = 150 + (i % 9) * 46;
    const angle = i * 2.399963;
    return {
      ...idea,
      x: saved?.x ?? Math.cos(angle) * ring,
      y: saved?.y ?? Math.sin(angle) * ring,
      vx: 0,
      vy: 0,
      fx: saved?.fixed ? saved.x : null,
      fy: saved?.fixed ? saved.y : null
    };
  });
  const nodeMap = new Map(nodes.map(n => [n.id, n]));
  const edgeList = edges.map(e => ({ ...e, source: nodeMap.get(e.a), target: nodeMap.get(e.b) })).filter(e => e.source && e.target);

  const filters = new Set(Object.keys(typeLabels));
  let activeId = null;
  let query = "";
  let paused = false;
  let transform = { x: 490, y: 360, k: 0.82 };
  let spread = 1.0;
  let draggingNode = null;
  let panning = null;

  root.innerHTML = `
    <div class="obsidian-toolbar" aria-label="Controles del mapa">
      <button type="button" data-action="zoom-in" title="Acercar">+</button>
      <button type="button" data-action="zoom-out" title="Alejar">-</button>
      <button type="button" data-action="center" title="Centrar">centrar</button>
      <button type="button" data-action="expand" title="Separar nodos">separar</button>
      <button type="button" data-action="reflow" title="Reacomodar">reacomodar</button>
      <button type="button" data-action="pause" title="Pausar movimiento">pausar</button>
    </div>
  `;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 980 720");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Memoria grafica de conexiones");
  const layer = document.createElementNS(svg.namespaceURI, "g");
  svg.appendChild(layer);
  root.appendChild(svg);

  function applyTransform() {
    layer.setAttribute("transform", `translate(${transform.x} ${transform.y}) scale(${transform.k})`);
  }
  applyTransform();

  function savePositions() {
    const out = {};
    nodes.forEach(n => { if (n.fx !== null && n.fy !== null) out[n.id] = { x: n.fx, y: n.fy, fixed: true }; });
    try { localStorage.setItem(storageKey, JSON.stringify(out)); } catch (_) {}
  }
  function resetLayout() {
    try { localStorage.removeItem(storageKey); } catch (_) {}
    nodes.forEach((n, i) => {
      const ring = 150 + (i % 9) * 46;
      const angle = i * 2.399963;
      n.x = Math.cos(angle) * ring;
      n.y = Math.sin(angle) * ring;
      n.vx = 0; n.vy = 0; n.fx = null; n.fy = null;
    });
    paused = false;
  }
  function screenToWorld(evt) {
    const rect = svg.getBoundingClientRect();
    const sx = (evt.clientX - rect.left) * 980 / rect.width;
    const sy = (evt.clientY - rect.top) * 720 / rect.height;
    return { x: (sx - transform.x) / transform.k, y: (sy - transform.y) / transform.k, sx, sy };
  }
  function zoomAt(factor, sx = 490, sy = 360) {
    const before = { x: (sx - transform.x) / transform.k, y: (sy - transform.y) / transform.k };
    transform.k = Math.max(0.22, Math.min(4.2, transform.k * factor));
    transform.x = sx - before.x * transform.k;
    transform.y = sy - before.y * transform.k;
    applyTransform();
  }

  root.querySelectorAll(".obsidian-toolbar button").forEach(btn => {
    btn.onclick = () => {
      const action = btn.dataset.action;
      if (action === "zoom-in") zoomAt(1.18);
      if (action === "zoom-out") zoomAt(0.84);
      if (action === "center") { transform = { x: 490, y: 360, k: 0.82 }; applyTransform(); }
      if (action === "expand") { spread = spread > 1.25 ? 0.86 : 1.45; }
      if (action === "reflow") resetLayout();
      if (action === "pause") { paused = !paused; btn.textContent = paused ? "mover" : "pausar"; }
    };
  });

  svg.addEventListener("wheel", evt => {
    evt.preventDefault();
    const rect = svg.getBoundingClientRect();
    const sx = (evt.clientX - rect.left) * 980 / rect.width;
    const sy = (evt.clientY - rect.top) * 720 / rect.height;
    zoomAt(evt.deltaY < 0 ? 1.12 : 0.89, sx, sy);
  }, { passive: false });
  svg.addEventListener("pointerdown", evt => {
    if (evt.target.closest && evt.target.closest(".idea-node")) return;
    panning = { x: evt.clientX, y: evt.clientY, tx: transform.x, ty: transform.y };
    svg.setPointerCapture(evt.pointerId);
  });
  svg.addEventListener("pointermove", evt => {
    if (draggingNode) {
      const p = screenToWorld(evt);
      draggingNode.fx = p.x; draggingNode.fy = p.y;
      draggingNode.x = p.x; draggingNode.y = p.y;
      draggingNode.vx = 0; draggingNode.vy = 0;
      draw();
    } else if (panning) {
      const rect = svg.getBoundingClientRect();
      transform.x = panning.tx + (evt.clientX - panning.x) * 980 / rect.width;
      transform.y = panning.ty + (evt.clientY - panning.y) * 720 / rect.height;
      applyTransform();
    }
  });
  svg.addEventListener("pointerup", evt => {
    if (draggingNode) { savePositions(); draggingNode = null; }
    panning = null;
    try { svg.releasePointerCapture(evt.pointerId); } catch (_) {}
  });

  const filterWrap = document.getElementById("typeFilters");
  function renderFilters() {
    if (!filterWrap) return;
    filterWrap.innerHTML = "";
    Object.entries(typeLabels).forEach(([type, label]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = filters.has(type) ? "active" : "";
      b.style.setProperty("--type-color", typeColors[type]);
      b.textContent = label;
      b.onclick = () => { filters.has(type) ? filters.delete(type) : filters.add(type); renderFilters(); draw(); };
      filterWrap.appendChild(b);
    });
  }
  const search = document.getElementById("ideaSearch");
  if (search) search.addEventListener("input", () => { query = search.value.trim().toLowerCase(); draw(); });

  function visible(n) {
    if (!filters.has(n.type)) return false;
    if (!query) return true;
    return `${n.title} ${n.subtitle} ${n.body} ${n.meta}`.toLowerCase().includes(query);
  }
  function radius(n) {
    if (n.type === "vinculo") return 12;
    if (n.type === "lectura") return 25;
    if (n.type === "relato") return 19;
    return 21;
  }
  const typeAnchors = {
    elemento: { x: 0, y: 0 },
    vinculo: { x: 0, y: 18 },
    relato: { x: -360, y: -230 },
    lectura: { x: 330, y: -240 },
    pregunta: { x: 390, y: 210 },
    recurso: { x: -330, y: 230 }
  };
  function tick() {
    if (paused) return;
    const visibleNodes = nodes.filter(visible);
    visibleNodes.forEach(n => {
      if (n.fx !== null && n.fy !== null) { n.x = n.fx; n.y = n.fy; n.vx = 0; n.vy = 0; return; }
      const anchor = typeAnchors[n.type] || typeAnchors.elemento;
      n.vx += (anchor.x * spread - n.x) * 0.00042;
      n.vy += (anchor.y * spread - n.y) * 0.00042;
      n.vx += Math.sin(Date.now() / 1200 + n.x * 0.01) * 0.004;
      n.vy += Math.cos(Date.now() / 1400 + n.y * 0.01) * 0.004;
    });
    for (let i = 0; i < visibleNodes.length; i++) {
      for (let j = i + 1; j < visibleNodes.length; j++) {
        const a = visibleNodes[i], b = visibleNodes[j];
        let dx = b.x - a.x, dy = b.y - a.y;
        let d2 = dx * dx + dy * dy || 1;
        const min = radius(a) + radius(b) + (a.type === b.type ? 110 : 86) * spread;
        if (d2 < min * min) {
          const d = Math.sqrt(d2);
          const force = (min - d) * 0.010;
          dx /= d; dy /= d;
          if (a.fx === null) { a.vx -= dx * force; a.vy -= dy * force; }
          if (b.fx === null) { b.vx += dx * force; b.vy += dy * force; }
        }
      }
    }
    edgeList.forEach(e => {
      if (!visible(e.source) || !visible(e.target)) return;
      const dx = e.target.x - e.source.x, dy = e.target.y - e.source.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const baseIdeal = e.kind === "derived" ? 230 : (e.kind === "confluence" ? 210 : (e.source.type === "vinculo" || e.target.type === "vinculo" ? 96 : 172));
      const ideal = baseIdeal * spread;
      const f = (d - ideal) * 0.0032 * (e.strength || 1);
      if (e.source.fx === null) { e.source.vx += dx / d * f; e.source.vy += dy / d * f; }
      if (e.target.fx === null) { e.target.vx -= dx / d * f; e.target.vy -= dy / d * f; }
    });
    visibleNodes.forEach(n => {
      if (n.fx !== null) return;
      n.vx *= 0.84; n.vy *= 0.84;
      n.x += n.vx; n.y += n.vy;
    });
  }
  function relatedSet(id) {
    const out = new Set([id]);
    edgeList.forEach(e => { if (e.a === id) out.add(e.b); if (e.b === id) out.add(e.a); });
    return out;
  }
  function esc(s) {
    return String(s || "").replace(/[&<>\"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'\"':"&quot;"}[ch]));
  }
  function edgeKindLabel(kind) {
    if (kind === "derived") return "camino";
    if (kind === "confluence") return "confluencia";
    if (kind === "relation-note") return "nota-relación";
    return "relación";
  }
  function showSheet(node) {
    activeId = node.id;
    const sheet = document.getElementById("ideaSheet");
    if (!sheet) return;
    const rel = edgeList.filter(e => e.a === node.id || e.b === node.id).map(e => {
      const other = e.a === node.id ? e.target : e.source;
      return `<button type="button" data-id="${esc(other.id)}"><span>${esc(edgeKindLabel(e.kind))} ? ${esc(e.label || typeLabels[other.type] || other.type)}</span>${esc(other.title)}</button>`;
    }).join("");
    sheet.innerHTML = `
      <p class="eyebrow">${esc(typeLabels[node.type] || node.type)}</p>
      <h2>${esc(node.title)}</h2>
      <p class="sheet-meta">${esc(node.subtitle)} - ${esc(node.meta)}</p>
      <div class="sheet-body">${esc(node.body).replace(/\n/g, "<br>")}</div>
      <h3>Conecta con</h3>
      <div class="backlinks">${rel || "<p>No hay conexiones visibles con el filtro actual.</p>"}</div>
    `;
    sheet.querySelectorAll("button[data-id]").forEach(btn => btn.onclick = () => {
      const next = nodeMap.get(btn.dataset.id);
      if (next) showSheet(next);
    });
  }
  function curvedPath(e, index) {
    const x1 = e.source.x, y1 = e.source.y, x2 = e.target.x, y2 = e.target.y;
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    const dx = x2 - x1, dy = y2 - y1;
    const len = Math.sqrt(dx * dx + dy * dy) || 1;
    const baseCurve = e.kind === "derived" ? 44 : (e.kind === "confluence" ? 34 : (e.source.type === "vinculo" || e.target.type === "vinculo" ? 18 : 28));
    const curve = ((index % 5) - 2) * 8 + baseCurve;
    const cx = mx - dy / len * curve;
    const cy = my + dx / len * curve;
    return `M ${x1.toFixed(2)} ${y1.toFixed(2)} Q ${cx.toFixed(2)} ${cy.toFixed(2)} ${x2.toFixed(2)} ${y2.toFixed(2)}`;
  }
  function draw() {
    const rel = activeId ? relatedSet(activeId) : null;
    while (layer.firstChild) layer.removeChild(layer.firstChild);
    Object.entries(typeAnchors).forEach(([type, anchor]) => {
      if (!filters.has(type)) return;
      const label = document.createElementNS(svg.namespaceURI, "text");
      label.setAttribute("class", "map-zone-label");
      label.setAttribute("x", anchor.x * spread);
      label.setAttribute("y", anchor.y * spread - 58);
      label.setAttribute("text-anchor", "middle");
      label.textContent = typeLabels[type] || type;
      layer.appendChild(label);
    });
    edgeList.forEach((e, i) => {
      if (!visible(e.source) || !visible(e.target)) return;
      const path = document.createElementNS(svg.namespaceURI, "path");
      const on = !rel || (rel.has(e.a) && rel.has(e.b));
      path.setAttribute("class", `idea-edge ${e.kind || "direct"} ${on ? "on" : "off"}`);
      path.setAttribute("d", curvedPath(e, i));
      path.setAttribute("stroke-width", on ? (0.9 + (e.strength || 1) * 1.35).toFixed(2) : "0.8");
      layer.appendChild(path);
    });
    nodes.filter(visible).forEach(n => {
      const g = document.createElementNS(svg.namespaceURI, "g");
      const on = !rel || rel.has(n.id);
      const r = radius(n);
      const title = esc(n.title.length > 30 ? n.title.slice(0, 28) + "..." : n.title);
      g.setAttribute("class", `idea-node ${n.type} ${n.fx !== null ? "fixed" : ""} ${n.id === activeId ? "active" : ""} ${on ? "on" : "off"}`);
      g.setAttribute("transform", `translate(${n.x} ${n.y})`);
      g.style.setProperty("--type-color", typeColors[n.type] || "#777");
      g.innerHTML = `<circle r="${r}"></circle><text y="${r + 16}" text-anchor="middle">${title}</text>`;
      g.addEventListener("click", evt => { evt.stopPropagation(); showSheet(n); });
      g.addEventListener("pointerdown", evt => {
        evt.stopPropagation();
        draggingNode = n;
        const p = screenToWorld(evt);
        n.fx = p.x; n.fy = p.y; n.x = p.x; n.y = p.y;
        svg.setPointerCapture(evt.pointerId);
      });
      g.addEventListener("dblclick", evt => { evt.stopPropagation(); n.fx = null; n.fy = null; savePositions(); });
      layer.appendChild(g);
    });
  }
  function animate() {
    for (let i = 0; i < 2; i++) tick();
    draw();
    requestAnimationFrame(animate);
  }

  renderFilters();
  if (!nodes.length) {
    root.classList.add("empty-memory");
    document.getElementById("ideaSheet").innerHTML = `<p class="eyebrow">Memoria vacía</p><h2>Todavía no hay notas</h2><p>Cuando converses con la situación, acá van a aparecer actores, relaciones, preguntas y recursos.</p>`;
    return;
  }
  showSheet(nodes.find(n => n.type === "lectura") || nodes[0]);
  animate();
})();
