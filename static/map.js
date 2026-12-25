const wrap = document.getElementById("map");
if (wrap) {
  const allNodes = GRAPH.nodes || [];
  const allLinks = GRAPH.connections || [];
  const layerViews = GRAPH.layer_views || [];
  const entries = GRAPH.entries || [];
  const w = 1400, h = 1400, cx = w / 2, cy = h / 2;
  const layerColors = {
    base:"#2f3538", economica:"#9b6250", educativa:"#315f6f", laboral:"#53656f", vincular:"#4e7454",
    infraestructura:"#2f6f5f", bienestar:"#9b2f35", contrato:"#2f3538",
    poder:"#9b2f35", genero_machismo:"#815c73", maduracion:"#655285"
  };
  const layerLabels = {
    base:"Relato base",
    economica:"Costos / recursos",
    educativa:"Educación / escuela",
    laboral:"Trabajo / tiempos",
    vincular:"Vínculos / familia",
    infraestructura:"Infraestructura",
    bienestar:"Calma / cuerpo",
    contrato:"Contrato / reglas",
    poder:"Poder",
    genero_machismo:"Machismo",
    maduracion:"Maduración",
    inteligencia_artificial:"Inteligencia artificial"
  };
  const stateMix = {
    estable:.56, emergente:.28, debilitandose:.45, incierto:.38,
    bloqueado:.1, en_transformacion:0, potencialmente_relevante:0
  };
  const pos = {};
  const elements = { groups:{} };
  let view = { x:0, y:0, scale:1 };
  let activeLayer = "";

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
  }
  function compact(text, max=34) {
    const s = String(text || "").replace(/\s+/g, " ").trim();
    if (s.length <= max) return s;
    const cut = s.slice(0, max + 1);
    const at = Math.max(cut.lastIndexOf(" "), max - 8);
    return cut.slice(0, at).trim() + "...";
  }
  function lines(text, max=18, limit=2) {
    const words = String(text || "").split(/\s+/).filter(Boolean);
    const out = []; let line = "";
    words.forEach((word) => {
      const next = line ? line + " " + word : word;
      if (next.length > max && line) { out.push(line); line = word; }
      else line = next;
    });
    if (line) out.push(line);
    const clipped = out.slice(0, limit);
    if (out.length > limit) clipped[limit - 1] = compact(clipped[limit - 1], max);
    return clipped.length ? clipped : [""];
  }
  function setText(el, content, dy=14) {
    el.textContent = "";
    lines(content).forEach((line, i) => {
      const t = document.createElementNS(svg.namespaceURI, "tspan");
      t.setAttribute("x", "0");
      t.setAttribute("dy", i ? String(dy) : "0");
      t.textContent = line;
      el.appendChild(t);
    });
  }
  function hexToRgb(hex){ const s=String(hex).replace("#",""); return {r:parseInt(s.slice(0,2),16),g:parseInt(s.slice(2,4),16),b:parseInt(s.slice(4,6),16)}; }
  function rgbToHex(c){ return "#" + [c.r,c.g,c.b].map(v=>Math.max(0,Math.min(255,Math.round(v))).toString(16).padStart(2,"0")).join(""); }
  function mix(a,b,t){ const x=hexToRgb(a), y=hexToRgb(b); return rgbToHex({r:x.r+(y.r-x.r)*t,g:x.g+(y.g-x.g)*t,b:x.b+(y.b-x.b)*t}); }
  function color(layer, state) {
    const base = layerColors[layer] || "#75756e";
    const amount = stateMix[state] ?? .28;
    return mix(base, "#f7efe3", amount);
  }
  function nodeById(id){ return allNodes.find(n => n.id === id); }
  function readingFor(layer, nodeId) {
    const view = layerViews.find(v => v.layer === layer);
    return (view?.node_reinterpretations || []).find(r => r.node_id === nodeId);
  }
  function layerOrder() {
    const seen = ["base"];
    layerViews.forEach(v => {
      const has = (v.node_reinterpretations || []).length || (v.relation_reinterpretations || []).length || (v.possible_new_actors || []).length;
      if (has && !seen.includes(v.layer)) seen.push(v.layer);
    });
    return seen;
  }
  function baseNodes() {
    const reIds = new Set();
    layerViews.forEach(v => (v.node_reinterpretations || []).forEach(r => reIds.add(r.node_id)));
    const important = allNodes.filter(n => !reIds.has(n.id)).slice(0, 40);
    return important.length ? important : allNodes.slice(0, 40);
  }
  function layerNodes(layer) {
    if (layer === "base") return baseNodes().map(n => ({node:n, layer, reading:null}));
    const view = layerViews.find(v => v.layer === layer);
    const items = (view?.node_reinterpretations || []).map(r => ({node:nodeById(r.node_id), layer, reading:r})).filter(x => x.node);
    if (items.length) return items;
    return [];
  }

  function clearSelectionClass(kind) {
    const panel = document.getElementById("node-detail");
    if (!panel) return;
    panel.classList.remove("force-detail", "confluence-detail", "node-edit-detail", "node-read-detail");
    if (kind) panel.classList.add(kind);
  }

  function forceResearch(layer) {
    const view = layerViews.find(v => v.layer === layer) || {};
    const nodes = layerNodes(layer).map(x => x.node);
    const nodeIds = new Set(nodes.map(n => n.id));
    const linked = allLinks.filter(l => nodeIds.has(l.source_node_id) || nodeIds.has(l.target_node_id));
    const cross = linked.filter(l => {
      const otherId = nodeIds.has(l.source_node_id) ? l.target_node_id : l.source_node_id;
      return !nodeIds.has(otherId);
    });
    const stages = entries.map((entry, i) => {
      const touched = nodes.some(n => (n.source_entry_ids || []).includes(entry.id));
      const text = entry.change_summary || entry.raw_text || `Momento ${i + 1}`;
      return {idx:i + 1, text, touched};
    });
    const movements = [];
    (view.node_reinterpretations || []).slice(0, 4).forEach(r => {
      const n = nodeById(r.node_id);
      if (n) movements.push(`${n.label}: ${r.reinterpretation}`);
    });
    const checks = (view.possible_new_actors || []).slice(0, 4).map(a => `${a.label}${a.why ? ": " + a.why : ""}`);
    return {view, nodes, linked, cross, stages, movements, checks};
  }

  function selectLayer(layer) {
    activeLayer = activeLayer === layer ? "" : layer;
    render();
    if (activeLayer) showLayerEvolution(activeLayer);
    else {
      const panel = document.getElementById("node-detail");
      if (panel) panel.hidden = true;
    }
  }

  function showLayerEvolution(layer) {
    const panel = document.getElementById("node-detail");
    if (!panel) return;
    clearSelectionClass("force-detail");
    panel.hidden = false;
    const evo = forceResearch(layer);
    const layerText = document.getElementById("node-layers");
    const reading = document.getElementById("node-layer-reading");
    if (layerText) {
      layerText.innerHTML = `<strong>${layerLabels[layer] || layer}</strong><br><small>Agenda de investigación</small>`;
    }
    if (reading) {
      const activeStages = evo.stages.filter(s => s.touched);
      const stageHtml = (activeStages.length ? activeStages : evo.stages).map(s => `<li><span>Etapa ${s.idx}</span>${esc(s.text)}</li>`).join("");
      const movementHtml = evo.movements.length ? evo.movements.map(m => `<li>${esc(m)}</li>`).join("") : "<li>Todavía falta relato para detectar qué actor o institución conviene investigar.</li>";
      const questions = (evo.view.research_questions || []).concat(evo.checks || []).slice(0, 5);
      const checksHtml = questions.length ? questions.map(c => `<li>${esc(typeof c === "string" ? c : (c.label || c.why || ""))}</li>`).join("") : "<li>Identificar una fuente concreta para reemplazar supuesto por evidencia.</li>";
      const tools = (evo.view.ai_tools || []).slice(0, 4);
      const toolsHtml = tools.length ? tools.map(t => `<li>${esc(typeof t === "string" ? t : (t.label || t.why || ""))}</li>`).join("") : "<li>Usar IA para resumir fuentes, comparar opciones, preparar preguntas o revisar documentos.</li>";
      reading.classList.add("active");
      const interestHtml = evo.view.interest ? `<h3>Interés asociado</h3><p>${esc(evo.view.interest)}</p>` : "";
      reading.innerHTML = `
        <div class="force-evolution">
          <p>${esc(evo.view.question || "Esta fuerza se lee por sus nodos, sus cruces y su ritmo de maduración.")}</p>
          ${interestHtml}
          <h3>Nodos de esta fuerza</h3>
          <p>${evo.nodes.length} nodos visibles · ${evo.cross.length} puntos de conexión con otras fuerzas</p>
          <h3>Cómo viene moviéndose</h3>
          <ol>${stageHtml}</ol>
          <h3>Qué cambia la lectura</h3>
          <ul>${movementHtml}</ul>
          <h3>Qué conviene confirmar</h3>
          <ul>${checksHtml}</ul>
        </div>`;
    }
  }

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Dimensiones de fuerza desplegándose desde el relato base");
  const defs = document.createElementNS(svg.namespaceURI, "defs");
  defs.innerHTML = `<filter id="nodeGlow"><feDropShadow dx="0" dy="8" stdDeviation="7" flood-color="#171a1c" flood-opacity="0.14"/></filter>`;
  svg.appendChild(defs);
  const viewport = document.createElementNS(svg.namespaceURI, "g");
  svg.appendChild(viewport);

  function applyView(){
    viewport.setAttribute("transform", `translate(${view.x} ${view.y}) scale(${view.scale})`);
    wrap.classList.toggle("zoomed", view.scale > 1.02);
  }
  function rawPoint(evt){ const p=svg.createSVGPoint(); p.x=evt.clientX; p.y=evt.clientY; return p.matrixTransform(svg.getScreenCTM().inverse()); }
  function svgPoint(evt){ const p=rawPoint(evt); return {x:(p.x-view.x)/view.scale, y:(p.y-view.y)/view.scale}; }
  function zoomAt(factor, clientX, clientY){
    const pt = svgPoint({clientX:clientX ?? svg.getBoundingClientRect().left + svg.clientWidth/2, clientY:clientY ?? svg.getBoundingClientRect().top + svg.clientHeight/2});
    const old = view.scale, next = Math.max(.45, Math.min(2.8, old * factor));
    view.x = pt.x - (pt.x - view.x) * (next / old);
    view.y = pt.y - (pt.y - view.y) * (next / old);
    view.scale = next; applyView();
  }
  window.desplegarZoomIn = () => zoomAt(1.16);
  window.desplegarZoomOut = () => zoomAt(.86);
  window.desplegarResetZoom = () => { view = {x:0,y:0,scale:1}; applyView(); centerMap(); };

  function centerMap(){
    requestAnimationFrame(() => {
      const box = wrap.getBoundingClientRect();
      wrap.scrollLeft = Math.max(0, (wrap.scrollWidth - box.width) / 2);
      wrap.scrollTop = Math.max(0, (wrap.scrollHeight - box.height) / 2);
    });
  }

  function renderLegend(layers) {
    const legend = document.getElementById("layerLegend");
    const active = document.getElementById("activeLayerLabel");
    const question = document.getElementById("layerQuestion");
    if (!legend) return;
    legend.innerHTML = "";
    layers.forEach(layer => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `layer-chip ${activeLayer === layer ? "active" : ""}`;
      btn.style.setProperty("--layer-color", layerColors[layer] || "#75756e");
      btn.textContent = layerLabels[layer] || layer;
      btn.onclick = () => selectLayer(layer);
      legend.appendChild(btn);
    });
    const view = layerViews.find(v => v.layer === activeLayer);
    if (active) active.textContent = activeLayer ? `Fuerza activa: ${layerLabels[activeLayer] || activeLayer}` : "Todas las fuerzas";
    if (question) {
      const interest = view?.interest ? `Interés asociado: ${view.interest}` : "";
      question.textContent = activeLayer && interest ? interest : (view?.question || "1. Elegí una fuerza. 2. Mirá actores e instituciones. 3. Tocá vínculos. 4. Usá la ficha como agenda de investigación.");
    }
  }

  function selectInstance(item) {
    const panel = document.getElementById("node-detail");
    const form = document.getElementById("node-form");
    if (!panel || !form) return;
    clearSelectionClass("node-read-detail");
    panel.hidden = false;
    form.action = UPDATE_NODE_BASE.replace("NODE_ID", item.node.id);
    document.getElementById("node-label").value = item.node.label || "";
    document.getElementById("node-type").value = item.node.node_type || "ambiguo";
    document.getElementById("node-state").value = item.node.state || "emergente";
    document.getElementById("node-description").value = item.node.description || "";
    const layerText = document.getElementById("node-layers");
    const stateLabels = {estable:"estable", emergente:"aparece", debilitandose:"pierde fuerza", incierto:"incierto", bloqueado:"bloqueado", en_transformacion:"cambiando", potencialmente_relevante:"relevante"};
    const typeLabels = {persona:"actor", institucion:"institución", organizacion:"organización", lugar:"lugar", herramienta:"herramienta", regla:"regla", documento:"documento", recurso_concreto:"recurso", acontecimiento:"acontecimiento", ambiguo:"elemento"};
    const stateText = stateLabels[item.node.state] || String(item.node.state || "emergente").replaceAll("_", " ");
    const typeText = typeLabels[item.node.node_type] || String(item.node.node_type || "elemento").replaceAll("_", " ");
    if (layerText) {
      layerText.innerHTML = `
        <span class="sheet-kicker">${esc(layerLabels[item.layer] || item.layer)}</span>
        <strong>${esc(item.node.label || "Nodo")}</strong>
        <span class="sheet-meta">${esc(typeText)} · ${esc(stateText)}</span>
        <p>${esc(item.node.description || "Todavía falta describir qué lugar ocupa este recurso en la situación.")}</p>`;
    }
    const reading = document.getElementById("node-layer-reading");
    if (reading) {
      reading.classList.add("active");
      const interp = item.reading?.reinterpretation || "Este actor o institución forma parte del mapa base. Elegí una fuerza para ver qué conviene investigar sobre él.";
      reading.innerHTML = `
        <div class="node-reading">
          <h3>Cómo leerlo</h3>
          <p>${esc(interp)}</p>
          <h3>Qué es</h3>
          <p>Este punto es un elemento de la situación: puede ser recurso, restricción, dato o pregunta.</p>
          <h3>Qué mirar ahora</h3>
          <p>Lo importante es ver qué datos faltan sobre este actor, con qué otros puntos se conecta y si esa conexión abre una posibilidad aprovechable.</p>
        </div>`;
    }
    document.querySelectorAll(".node.selected").forEach(n => n.classList.remove("selected"));
    elements.groups[`${item.layer}:${item.node.id}`]?.classList.add("selected");
  }

  function render() {
    while (viewport.firstChild) viewport.removeChild(viewport.firstChild);
    Object.keys(elements.groups).forEach(k => delete elements.groups[k]);
    const layers = layerOrder();
    renderLegend(layers);
    const maxR = Math.min(w, h) * .34;
    const step = maxR / Math.max(1, layers.length);

    const nodeOnlyMode = layerViews.length === 0;
    const center = document.createElementNS(svg.namespaceURI, "g");
    center.setAttribute("class", "radial-center");
    center.innerHTML = `<circle cx="${cx}" cy="${cy}" r="54"></circle><text x="${cx}" y="${cy - 4}" text-anchor="middle">${nodeOnlyMode ? "Actores" : "Relato"}</text><text x="${cx}" y="${cy + 17}" text-anchor="middle">${nodeOnlyMode ? "base" : "base"}</text>`;
    viewport.appendChild(center);

    const ringCount = Math.max(4, entries.length || 4);
    const ringStep = maxR / ringCount;
    if (!nodeOnlyMode) {
      for (let i = ringCount; i >= 1; i -= 1) {
        const outer = 72 + i * ringStep;
        const inner = i === 1 ? 64 : 72 + (i - 1) * ringStep;
        const area = document.createElementNS(svg.namespaceURI, "circle");
        area.setAttribute("class", `stage-area stage-area-${i}`);
        area.setAttribute("cx", cx);
        area.setAttribute("cy", cy);
        area.setAttribute("r", outer);
        area.style.setProperty("--stage-opacity", String(0.045 + i * 0.012));
        viewport.appendChild(area);
        const cut = document.createElementNS(svg.namespaceURI, "circle");
        cut.setAttribute("class", "stage-area-cut");
        cut.setAttribute("cx", cx);
        cut.setAttribute("cy", cy);
        cut.setAttribute("r", inner);
        viewport.appendChild(cut);
      }
    }

    const sectorLayers = layers.filter((layer) => layer !== "base");
    const sectorCount = Math.max(1, sectorLayers.length);
    const startAngle = -Math.PI / 2;
    const full = Math.PI * 2;
    sectorLayers.forEach((layer, i) => {
      const a0 = startAngle + (i / sectorCount) * full;
      const a1 = startAngle + ((i + 1) / sectorCount) * full;
      const amid = (a0 + a1) / 2;
      const outer = 72 + ringCount * ringStep + 22;
      const x1 = cx + Math.cos(a0) * 70, y1 = cy + Math.sin(a0) * 70;
      const x2 = cx + Math.cos(a0) * outer, y2 = cy + Math.sin(a0) * outer;
      const sector = document.createElementNS(svg.namespaceURI, "g");
      sector.setAttribute("class", `layer-sector ${activeLayer && activeLayer !== layer ? "muted-ring" : ""}`);
      sector.style.setProperty("--ring-color", layerColors[layer] || "#75756e");
      sector.innerHTML = `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"></line><text x="${cx + Math.cos(amid) * (outer + 6)}" y="${cy + Math.sin(amid) * (outer + 6)}" text-anchor="middle">${esc(layerLabels[layer] || layer)}</text>`;
      sector.addEventListener("click", (evt) => { evt.stopPropagation(); selectLayer(layer); });
      viewport.appendChild(sector);
    });

    // Base nodes: first step, actors only.
    const onlyActors = sectorLayers.length === 0;
    layerNodes("base").forEach((item, idx, arr) => {
      const angle = startAngle + (idx / Math.max(1, arr.length)) * full;
      const rr = onlyActors ? 210 + (idx % 3) * 115 : 108 + (idx % 2) * 22;
      placeNode(item, "base", angle, rr);
    });

    sectorLayers.forEach((layer, i) => {
      const a0 = startAngle + (i / sectorCount) * full;
      const a1 = startAngle + ((i + 1) / sectorCount) * full;
      const items = layerNodes(layer);
      items.forEach((item, idx) => {
        const t = items.length === 1 ? .5 : (idx + .5) / items.length;
        const angle = a0 + t * (a1 - a0);
        const stage = Math.min(ringCount, 2 + Math.floor(idx / Math.max(1, Math.ceil(items.length / Math.max(1, ringCount - 1)))));
        const rawR = 72 + stage * ringStep + (idx % 2 ? 18 : -12);
        const rr = Math.min(rawR, 72 + ringCount * ringStep - 58);
        placeNode(item, layer, angle, rr);
      });
    });

    function placeNode(item, layer, angle, rr) {
      const x = cx + Math.cos(angle) * rr;
      const y = cy + Math.sin(angle) * rr;
      const key = `${layer}:${item.node.id}`;
      pos[key] = {x,y};
      const r = 18 + Math.min(10, Math.max(0, Number(item.node.confidence || .5) * 10));
      const g = document.createElementNS(svg.namespaceURI, "g");
      g.setAttribute("class", `node radial-node ${activeLayer && activeLayer !== layer ? "dimmed" : ""}`);
      g.setAttribute("transform", `translate(${x} ${y})`);
      g.style.setProperty("--node-color", color(layer, item.node.state));
      g.innerHTML = `<circle class="node-halo" r="${r + 12}"></circle><circle class="node-core" r="${r}" filter="url(#nodeGlow)"></circle><circle class="node-dot" cx="${r*.34}" cy="${-r*.34}" r="3.5"></circle><text y="${r + 21}" text-anchor="middle" class="node-label"></text>`;
      setText(g.querySelector(".node-label"), item.node.label, 16);
      g.addEventListener("click", () => selectInstance(item));
      viewport.appendChild(g);
      elements.groups[key] = g;
    }

    function bestInstance(nodeId, otherLayer="") {
      const keys = Object.keys(pos).filter(k => k.endsWith(`:${nodeId}`));
      if (!keys.length) return null;
      return keys.find(k => !k.startsWith("base:") && k.split(":")[0] !== otherLayer) || keys.find(k => !k.startsWith("base:")) || keys[0];
    }

    // Confluencias: puntos donde dos fuerzas se tocan, se tensionan o se habilitan.
    allLinks.slice(0, 42).forEach(link => {
      const aKey = bestInstance(link.source_node_id);
      const aLayer = aKey ? aKey.split(":")[0] : "";
      const bKey = bestInstance(link.target_node_id, aLayer);
      if (!aKey || !bKey || aKey === bKey) return;
      const bLayer = bKey.split(":")[0];
      const a = pos[aKey], b = pos[bKey];
      const mx = (a.x + b.x) / 2;
      const my = (a.y + b.y) / 2 - 28;
      const path = document.createElementNS(svg.namespaceURI, "path");
      const crossRiver = aLayer !== bLayer;
      const visibleForLayer = !activeLayer || activeLayer === aLayer || activeLayer === bLayer;
      const sameRiver = aLayer === bLayer && aLayer !== "base";
      path.setAttribute("class", `radial-memory-link node-connection ${crossRiver ? "cross-river-link" : ""} ${sameRiver ? "same-river-link" : ""} ${visibleForLayer ? "visible-link" : "hidden-link"}`);
      path.setAttribute("d", `M ${a.x} ${a.y} Q ${mx} ${my} ${b.x} ${b.y}`);
      viewport.appendChild(path);
      if (!crossRiver || aLayer === "base" && bLayer === "base") return;
      if (!activeLayer || (activeLayer !== aLayer && activeLayer !== bLayer)) return;

      const point = document.createElementNS(svg.namespaceURI, "g");
      point.setAttribute("class", `confluence confluence-${link.relation_type || "relacion"}`);
      point.setAttribute("transform", `translate(${mx} ${my})`);
      point.innerHTML = `<circle r="10"></circle><circle class="confluence-core" r="4"></circle><text y="25" text-anchor="middle"></text>`;
      const label = link.relation_type === "limita" || link.relation_type === "debilita" ? "cruce: tension" :
        link.relation_type === "habilita" || link.relation_type === "favorece" ? "cruce: recurso" :
        link.relation_type === "depende_de" || link.relation_type === "afecta" ? "cruce: seguir" : "cruce";
      point.querySelector("text").textContent = label;
      point.addEventListener("click", () => {
        const panel = document.getElementById("node-detail");
        if (!panel) return;
        panel.hidden = false;
        const layerText = document.getElementById("node-layers");
        const reading = document.getElementById("node-layer-reading");
        clearSelectionClass("confluence-detail");
        if (layerText) layerText.innerHTML = `<strong>Cruce entre fuerzas</strong><br><small>${esc(layerLabels[aLayer] || aLayer)} + ${esc(layerLabels[bLayer] || bLayer)}</small>`;
        if (reading) {
          reading.classList.add("active");
          reading.textContent = link.description || "Dos fuerzas se tocan: conviene mirar si acá hay un recurso disponible, una tensión o un dato que cambia la oportunidad.";
        }
      });
      viewport.appendChild(point);
    });
  }

  let panning = false, start = null;
  svg.addEventListener("wheel", (evt) => { evt.preventDefault(); zoomAt(evt.deltaY < 0 ? 1.12 : .9, evt.clientX, evt.clientY); }, {passive:false});
  svg.addEventListener("pointerdown", (evt) => { if (evt.target.closest && evt.target.closest(".node")) return; panning = true; start = {x:evt.clientX,y:evt.clientY,vx:view.x,vy:view.y}; svg.setPointerCapture(evt.pointerId); });
  svg.addEventListener("pointermove", (evt) => { if (!panning) return; view.x = start.vx + evt.clientX - start.x; view.y = start.vy + evt.clientY - start.y; applyView(); });
  svg.addEventListener("pointerup", (evt) => { if (!panning) return; panning = false; svg.releasePointerCapture(evt.pointerId); });

  wrap.innerHTML = "";
  wrap.appendChild(svg);
  render();
  applyView();
  centerMap();
}
