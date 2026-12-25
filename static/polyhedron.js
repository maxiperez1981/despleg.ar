
(() => {
  const canvas = document.getElementById("polyhedronMap");
  if (!canvas || !window.GRAPH) return;

  const ctx = canvas.getContext("2d");
  const sheet = document.getElementById("polyhedronSheet");
  const graph = window.GRAPH;
  const sourceNodes = graph.nodes || [];
  const sourceLinks = graph.connections || [];
  const views = graph.layer_views || [];
  const paths = graph.derived_paths || [];
  const confluences = graph.relational_confluences || [];
  const nodeById = new Map(sourceNodes.map(n => [n.id, n]));
  const faceColors = ["#9b2f35", "#315f6f", "#4e7454", "#9b6250", "#6f7069", "#b08a33", "#7b5b7e"];

  const esc = value => String(value || "").replace(/[&<>\"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[ch]));
  const plain = value => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const add = (a,b) => ({x:a.x+b.x,y:a.y+b.y,z:a.z+b.z});
  const mul = (a,k) => ({x:a.x*k,y:a.y*k,z:a.z*k});
  const dot = (a,b) => a.x*b.x+a.y*b.y+a.z*b.z;
  const cross = (a,b) => ({x:a.y*b.z-a.z*b.y,y:a.z*b.x-a.x*b.z,z:a.x*b.y-a.y*b.x});
  const len = a => Math.sqrt(dot(a,a)) || 1;
  const unit = a => mul(a, 1 / len(a));
  const safeId = value => String(value || "x").replace(/[^a-zA-Z0-9_-]/g, "_");
  const short = (text, max = 28) => String(text || "").length > max ? String(text).slice(0, max - 3) + "..." : String(text || "");
  const titleCase = value => String(value || "").replaceAll("_", " ").replace(/\b\w/g, ch => ch.toUpperCase());
  const kindLabel = kind => ({
    persona: "Actor",
    institucion: "Institución",
    organizacion: "Organización",
    lugar: "Lugar",
    herramienta: "Herramienta",
    regla: "Regla",
    documento: "Documento",
    recurso_concreto: "Recurso",
    recurso_financiero: "Recurso",
    proceso: "Proceso",
    modelo: "Modelo",
    riesgo: "Riesgo",
    acontecimiento: "Acontecimiento",
    pregunta: "Pregunta abierta",
    recurso: "Recurso de investigación",
    elemento: "Elemento"
  }[kind] || titleCase(kind || "elemento"));
  const edgeKindLabel = kind => ({
    direct: "Relación directa",
    path: "Camino detectado",
    confluence: "Confluencia",
    reinterpretacion: "Relectura por plano",
    plano: "Punto del plano"
  }[kind] || titleCase(kind || "relación"));
  const relationLabel = label => {
    const key = String(label || "").replaceAll(" ", "_");
    return ({
      podria_vincularse_con: "vínculo por verificar",
      asiste_actualmente_a: "asiste actualmente a",
      considera_como_alternativa: "considera como alternativa",
      esta_cerca_de: "está cerca de",
      recomienda: "referencia/recomendación",
      depende_de: "depende de",
      favorece: "favorece",
      limita: "limita",
      motiva: "motiva",
      integra: "integra",
      condiciona: "condiciona",
      investiga: "investiga",
      valida: "valida"
    }[key] || String(label || "relación").replaceAll("_", " "));
  };
  const pointSummary = p => `<li><strong>${esc(kindLabel(p.kind))}</strong><span>${esc(p.title)}</span></li>`;
  const edgeSummary = e => `<li><strong>${esc(edgeKindLabel(e.kind))}</strong><span>${esc(relationLabel(e.label))}</span></li>`;

  const state = {rx:-0.34, ry:0.64, zoom:1, expand:1, active:null, activeType:null, dragging:false, lastX:0, lastY:0, showLabels:false};
  const faceList = [];
  const pointMap = new Map();
  const edgeList = [];
  const edgeKeys = new Set();
  let hitPoints = [];

  function makeNodePoint(face, raw, i, total, opts = {}) {
    const ring = opts.ring || (face.id === "base" ? 78 : 82);
    const angle = i * Math.PI * 2 / Math.max(total, 1) + (opts.offset || 0);
    return {
      id: opts.id || `${face.id}:p:${i}`,
      ref: opts.ref || raw.ref || raw.id,
      title: raw.title || raw.label || "Elemento",
      body: raw.body || raw.description || "Elemento de la situación.",
      kind: raw.kind || raw.node_type || "elemento",
      transversal: !!raw.is_transversal,
      faceId: face.id,
      angle,
      ring,
      importance: opts.importance || 1,
    };
  }

  function relevantNodesForView(view) {
    const out = [];
    const seen = new Set();
    (view.node_reinterpretations || []).forEach(r => {
      const id = r.node_id || sourceNodes.find(n => n.label === r.node_label)?.id;
      if (id && nodeById.has(id) && !seen.has(id)) {
        const n = nodeById.get(id);
        out.push({id, ref:id, title:n.label || id, body:r.reinterpretation || n.description || "Releido por este plano.", kind:n.node_type || "elemento"});
        seen.add(id);
      }
    });
    if (out.length < 3) {
      const haystack = plain([view.label, view.plane, view.force, view.interest, view.research_focus, view.question].filter(Boolean).join(" "));
      sourceNodes.forEach(n => {
        if (seen.has(n.id)) return;
        if (["persona", "institucion", "organizacion"].includes(n.node_type || "")) return;
        const words = plain(n.label || "").split(/\s+/).filter(w => w.length > 4);
        if (words.some(w => haystack.includes(w))) {
          out.push({id:n.id, ref:n.id, title:n.label || n.id, body:n.description || "Relacionado por texto del plano.", kind:n.node_type || "elemento"});
          seen.add(n.id);
        }
      });
    }
    return out.slice(0, 4);
  }

  function buildFaces() {
    const baseFace = {id:"base", title:"Relato base", subtitle:"actores e instituciones", body:"Actores, instituciones, documentos y recursos concretos antes de reinterpretar.", color:"#171a1c", normal:unit({x:0,y:0,z:1}), tangent:{x:1,y:0,z:0}, bitangent:{x:0,y:1,z:0}, points:[]};
    const baseItems = sourceNodes.slice(0, 12).map(n => ({id:n.id, ref:n.id, title:n.label || "Actor", body:n.description || "Nodo transversal de la situación.", kind:n.node_type || "elemento", is_transversal: !!n.is_transversal}));
    baseFace.points = baseItems.map((n, i) => makeNodePoint(baseFace, n, i, baseItems.length, {id:`base:n:${n.id}`, ref:n.id, ring:92, importance:1.2}));
    faceList.push(baseFace);

    const count = Math.max(views.length, 1);
    views.forEach((view, i) => {
      const angle = -Math.PI / 2 + i * Math.PI * 2 / count;
      const normal = unit({x:Math.cos(angle) * 0.88, y:Math.sin(angle) * 0.88, z:0.48});
      const tangent = unit(cross({x:0,y:0,z:1}, normal));
      const bitangent = unit(cross(normal, tangent));
      const face = {
        id: safeId(view.layer || view.label || `plano_${i}`),
        title: view.label || view.plane || view.layer || `Plano ${i + 1}`,
        subtitle: view.force || view.interest || "fuerza en movimiento",
        body: [view.interest, view.research_focus, view.question].filter(Boolean).join("\n\n"),
        color: faceColors[i % faceColors.length],
        normal, tangent, bitangent,
        points: []
      };
      const concrete = relevantNodesForView(view);
      const questions = (view.research_questions || []).slice(0, 2).map((q, j) => {
        const text = typeof q === "string" ? q : (q.label || q.why || "Pregunta");
        return {id:`q_${face.id}_${j}`, title:text, body:text, kind:"pregunta"};
      });
      const tools = (view.ai_tools || []).slice(0, 2).map((tool, j) => {
        const text = typeof tool === "string" ? tool : (tool.label || tool.why || "Usar IA");
        return {id:`r_${face.id}_${j}`, title:text, body:text, kind:"recurso"};
      });
      const items = [...concrete, ...questions, ...tools].slice(0, 8);
      face.points = items.map((n, j) => makeNodePoint(face, n, j, items.length, {id:`${face.id}:${n.ref ? 'n' : 'x'}:${safeId(n.id || j)}`, ref:n.ref, offset:i*.28, importance:n.ref ? 1.2 : .75}));
      faceList.push(face);
    });
  }

  function pushEdge(a, b, kind, label, strength = 1) {
    if (!a || !b || a === b) return;
    const key = [a,b,kind,label].join("|");
    const rev = [b,a,kind,label].join("|");
    if (edgeKeys.has(key) || edgeKeys.has(rev)) return;
    edgeKeys.add(key);
    edgeList.push({a,b,kind,label,strength});
  }

  function buildEdges() {
    const basePointByRef = new Map(faceList[0].points.map(p => [p.ref, p.id]));
    sourceLinks.forEach(c => pushEdge(basePointByRef.get(c.source_node_id), basePointByRef.get(c.target_node_id), "direct", (c.relation_type || "relación").replaceAll("_", " "), 1.25));
    paths.slice(0, 28).forEach(p => pushEdge(basePointByRef.get(p.source_node_id), basePointByRef.get(p.target_node_id), "path", p.relation_chain || "camino", .75));
    confluences.slice(0, 22).forEach(c => {
      pushEdge(basePointByRef.get(c.node_a_id), basePointByRef.get(c.meeting_node_id), "confluence", "confluye", .66);
      pushEdge(basePointByRef.get(c.node_b_id), basePointByRef.get(c.meeting_node_id), "confluence", "confluye", .66);
    });
    faceList.slice(1).forEach(face => {
      face.points.forEach(p => {
        if (p.ref && basePointByRef.has(p.ref)) pushEdge(p.id, basePointByRef.get(p.ref), "reinterpretacion", face.title, .58);
      });
      const anchor = face.points.find(p => p.kind !== "pregunta" && p.kind !== "recurso") || face.points[0];
      face.points.forEach(p => { if (anchor && p.id !== anchor.id) pushEdge(anchor.id, p.id, "plano", face.title, .42); });
    });
  }

  buildFaces();
  buildEdges();

  function pointPosition(point) {
    const face = faceList.find(f => f.id === point.faceId) || faceList[0];
    const depth = face.id === "base" ? 52 : 188 * state.expand;
    const local = add(mul(face.tangent, Math.cos(point.angle) * point.ring), mul(face.bitangent, Math.sin(point.angle) * point.ring));
    return add(mul(face.normal, depth), local);
  }
  function rebuildPoints() {
    pointMap.clear();
    faceList.forEach(face => face.points.forEach(p => pointMap.set(p.id, {...pointPosition(p), node:p, face})));
  }
  rebuildPoints();

  let viewW = canvas.clientWidth || 1100, viewH = canvas.clientHeight || 720;
  function resizeCanvas() {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    viewW = Math.max(1, Math.round(rect.width));
    viewH = Math.max(1, Math.round(rect.height));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(viewW * dpr);
    canvas.height = Math.round(viewH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resizeCanvas();
  window.addEventListener("resize", resizeCanvas);
  window.addEventListener("orientationchange", resizeCanvas);
  if (window.ResizeObserver) new ResizeObserver(resizeCanvas).observe(canvas);

  function rotate(p) {
    const cy = Math.cos(state.ry), sy = Math.sin(state.ry);
    const cx = Math.cos(state.rx), sx = Math.sin(state.rx);
    const x1 = p.x * cy + p.z * sy;
    const z1 = -p.x * sy + p.z * cy;
    const y2 = p.y * cx - z1 * sx;
    const z2 = p.y * sx + z1 * cx;
    return {x:x1,y:y2,z:z2};
  }
  function project(p) {
    const r = rotate(p);
    const depth = 760;
    const scale = depth / (depth - r.z) * state.zoom;
    return {x:viewW/2 + r.x * scale, y:viewH/2 + r.y * scale, z:r.z, scale};
  }
  function faceCenter(face) { return mul(face.normal, face.id === "base" ? 36 : 188 * state.expand); }
  function facePoly(face) {
    const size = face.id === "base" ? 118 : 126;
    const center = faceCenter(face);
    return [
      add(center, add(mul(face.tangent,-size), mul(face.bitangent,-size*.7))),
      add(center, add(mul(face.tangent,size), mul(face.bitangent,-size*.7))),
      add(center, add(mul(face.tangent,size*.86), mul(face.bitangent,size*.78))),
      add(center, add(mul(face.tangent,-size*.86), mul(face.bitangent,size*.78))),
    ];
  }
  function activeFace() {
    if (!state.active) return null;
    if (state.activeType === "face") return faceList.find(f => f.id === state.active);
    const point = pointMap.get(state.active);
    return point?.face || null;
  }
  function activeRefs() {
    const face = activeFace();
    if (!face) return new Set();
    return new Set(face.points.map(p => p.ref).filter(Boolean));
  }
  function edgeIsActive(edge) {
    if (!state.active) return true;
    if (edge.a === state.active || edge.b === state.active) return true;
    const refs = activeRefs();
    const a = pointMap.get(edge.a)?.node?.ref;
    const b = pointMap.get(edge.b)?.node?.ref;
    return (a && refs.has(a)) || (b && refs.has(b));
  }
  function pointIsActive(point) {
    if (!state.active) return true;
    if (point.node.id === state.active || point.face.id === state.active) return true;
    const refs = activeRefs();
    return point.node.ref && refs.has(point.node.ref);
  }

  function roundedLabel(text, x, y, color, alpha = .96, max = 26) {
    const label = short(text, max);
    ctx.font = "800 13px Georgia";
    const w = ctx.measureText(label).width + 12;
    const h = 20;
    ctx.globalAlpha = alpha;
    ctx.fillStyle = "rgba(255,250,240,.78)";
    ctx.fillRect(x - w/2, y - h + 4, w, h);
    ctx.fillStyle = color;
    ctx.textAlign = "center";
    ctx.fillText(label, x, y);
    ctx.globalAlpha = 1;
  }
  function drawFace(face) {
    const poly = facePoly(face).map(project);
    const center = project(faceCenter(face));
    const front = center.z > -160;
    const active = state.active === face.id || activeFace()?.id === face.id;
    ctx.beginPath();
    poly.forEach((p,i)=> i ? ctx.lineTo(p.x,p.y) : ctx.moveTo(p.x,p.y));
    ctx.closePath();
    ctx.fillStyle = active ? "rgba(155,47,53,.16)" : "rgba(255,250,240,.42)";
    ctx.strokeStyle = face.color;
    ctx.globalAlpha = active ? .86 : Math.max(.12, Math.min(.46, .32 + center.z / 900));
    ctx.lineWidth = active ? 2.5 : 1.15;
    ctx.fill(); ctx.stroke();
    ctx.globalAlpha = 1;
    if (front || active || state.showLabels) roundedLabel(face.title, center.x, center.y - 86 * center.scale, face.color, active ? 1 : .72, 24);
  }
  function drawCurve(a, b, edge) {
    const pa = project(a), pb = project(b);
    const on = edgeIsActive(edge);
    const mx = (pa.x + pb.x) / 2, my = (pa.y + pb.y) / 2;
    const lift = edge.kind === "direct" ? -18 : edge.kind === "path" ? -38 : -28;
    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.quadraticCurveTo(mx, my + lift * state.zoom, pb.x, pb.y);
    ctx.strokeStyle = edge.kind === "direct" ? "rgba(31,37,40,.62)" : edge.kind === "path" ? "rgba(47,111,115,.42)" : edge.kind === "confluence" ? "rgba(155,47,53,.44)" : "rgba(138,129,115,.28)";
    ctx.setLineDash(edge.kind === "direct" ? [] : edge.kind === "path" ? [8,7] : edge.kind === "confluence" ? [2,8] : [5,8]);
    ctx.globalAlpha = on ? 1 : .08;
    ctx.lineWidth = (edge.kind === "direct" ? 1.65 : 1.05) * (edge.strength || 1) * (on ? 1.25 : .7);
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.setLineDash([]);
  }
  function drawPoint(item, labelBudget) {
    const p = project(item);
    const active = pointIsActive(item);
    const front = p.z > -120;
    const kind = item.node.kind;
    const r = (kind === "pregunta" ? 6.3 : kind === "recurso" ? 7.2 : 9.2) * Math.max(.72, p.scale);
    ctx.globalAlpha = active ? .96 : .16;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r + (active ? 4 : 2), 0, Math.PI * 2);
    ctx.fillStyle = "rgba(31,37,40,.08)";
    ctx.fill();
    ctx.beginPath();
    ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
    ctx.fillStyle = kind === "pregunta" ? "#9b2f35" : kind === "recurso" ? "#4e7454" : item.face.color;
    ctx.fill();
    ctx.strokeStyle = "#fffaf0";
    ctx.lineWidth = active ? 3 : 1.6;
    ctx.stroke();
    ctx.globalAlpha = 1;
    const shouldLabel = state.showLabels || state.active === item.node.id || state.active === item.face.id || (active && front && labelBudget.count < labelBudget.max && item.node.importance > .9);
    if (shouldLabel) {
      labelBudget.count += 1;
      roundedLabel(item.node.title, p.x, p.y + r + 18, active ? "#171a1c" : "#5f6864", active ? 1 : .62, active ? 30 : 20);
    }
    return {...p, r, item};
  }

  function renderSheet(target) {
    if (!sheet || !target) return;
    const isPoint = !!target.node;
    const face = isPoint ? target.face : target;
    const id = isPoint ? target.node.id : target.id;
    const relatedEdges = edgeList.filter(edge => {
      if (isPoint) return edge.a === id || edge.b === id;
      const refs = new Set(face.points.map(p => p.ref).filter(Boolean));
      const a = pointMap.get(edge.a)?.node?.ref;
      const b = pointMap.get(edge.b)?.node?.ref;
      return pointMap.get(edge.a)?.face?.id === face.id || pointMap.get(edge.b)?.face?.id === face.id || (a && refs.has(a)) || (b && refs.has(b));
    }).slice(0, 10);
    const title = isPoint ? target.node.title : face.title;
    const kind = isPoint ? target.node.kind : "plano";
    const body = isPoint ? target.node.body : face.body || face.subtitle || "Plano de lectura.";
    const subtitle = isPoint ? face.title : (face.subtitle || "");
    const pointList = face.points.slice(0, 8).map(pointSummary).join("");
    const edgeListHtml = relatedEdges.length ? relatedEdges.map(edgeSummary).join("") : "<small>Sin conexiones visibles en esta cara.</small>";
    const bodyHtml = body ? `<div class="sheet-body">${esc(body).replace(/\n/g,"<br>")}</div>` : "";
    sheet.innerHTML = `
      <p class="eyebrow">${esc(kindLabel(kind))}</p>
      <h3>${esc(title)}</h3>
      ${subtitle && subtitle !== title ? `<p class="sheet-meta">${esc(subtitle)}</p>` : ""}
      ${bodyHtml}
      ${!isPoint ? `<h4>Puntos de esta cara</h4><ul class="sheet-list">${pointList}</ul>` : ""}
      <h4>Conexiones</h4><ul class="sheet-list">${edgeListHtml}</ul>`;
  }

  function draw() {
    rebuildPoints();
    ctx.clearRect(0,0,viewW,viewH);
    const grd = ctx.createRadialGradient(viewW*.5, viewH*.48, 40, viewW*.5, viewH*.52, viewW*.62);
    grd.addColorStop(0,"#fffaf0"); grd.addColorStop(1,"#efe7d6");
    ctx.fillStyle = grd; ctx.fillRect(0,0,viewW,viewH);
    [...faceList].sort((a,b)=>project(faceCenter(a)).z-project(faceCenter(b)).z).forEach(drawFace);
    edgeList.forEach(e => {
      const a = pointMap.get(e.a), b = pointMap.get(e.b);
      if (a && b) drawCurve(a,b,e);
    });
    const budget = {count:0, max: state.active ? 36 : 18};
    hitPoints = [...pointMap.values()].sort((a,b)=>project(a).z-project(b).z).map(p => drawPoint(p, budget));
  }
  function animate() {
    if (!state.dragging) state.ry += 0.0013;
    draw();
    requestAnimationFrame(animate);
  }
  function hit(x,y) {
    for (let i = hitPoints.length - 1; i >= 0; i--) {
      const h = hitPoints[i];
      const dx = x - h.x, dy = y - h.y;
      if (dx*dx + dy*dy <= (h.r + 10) * (h.r + 10)) return h.item;
    }
    let best = null, score = Infinity;
    faceList.forEach(face => {
      const c = project(faceCenter(face));
      const d = (x-c.x)*(x-c.x)+(y-c.y)*(y-c.y);
      if (d < score) { score = d; best = face; }
    });
    return score < 22000 ? best : null;
  }
  function eventPoint(evt) {
    const rect = canvas.getBoundingClientRect();
    return {x:evt.clientX-rect.left, y:evt.clientY-rect.top};
  }
  canvas.addEventListener("pointerdown", evt => { state.dragging = true; state.lastX = evt.clientX; state.lastY = evt.clientY; canvas.setPointerCapture(evt.pointerId); });
  canvas.addEventListener("pointermove", evt => {
    if (!state.dragging) return;
    state.ry += (evt.clientX - state.lastX) * 0.006;
    state.rx += (evt.clientY - state.lastY) * 0.006;
    state.rx = Math.max(-1.28, Math.min(1.28, state.rx));
    state.lastX = evt.clientX; state.lastY = evt.clientY;
  });
  canvas.addEventListener("pointerup", evt => {
    state.dragging = false;
    const p = eventPoint(evt);
    const target = hit(p.x,p.y);
    if (target) { state.active = target.node?.id || target.id; state.activeType = target.node ? "point" : "face"; renderSheet(target); }
    try { canvas.releasePointerCapture(evt.pointerId); } catch (_) {}
  });
  canvas.addEventListener("wheel", evt => { evt.preventDefault(); state.zoom = Math.max(.52, Math.min(2.5, state.zoom * (evt.deltaY < 0 ? 1.1 : .9))); }, {passive:false});
  document.querySelectorAll("[data-poly-action]").forEach(btn => btn.addEventListener("click", () => {
    const action = btn.dataset.polyAction;
    if (action === "zoom-in") state.zoom = Math.min(2.5, state.zoom * 1.14);
    if (action === "zoom-out") state.zoom = Math.max(.52, state.zoom * .86);
    if (action === "expand") { state.expand = state.expand > 1.12 ? .74 : 1.38; btn.textContent = state.expand > 1 ? "contraer" : "expandir"; }
    if (action === "labels") { state.showLabels = !state.showLabels; btn.textContent = state.showLabels ? "limpiar" : "nombres"; }
    if (action === "reset") { state.rx = -0.34; state.ry = .64; state.zoom = 1; state.expand = 1; state.active = null; state.activeType = null; renderSheet({title:"Poliedro de planos", subtitle:"memoria 3D", body:"Cada cara es un plano; cada punto, un elemento recorrible; cada curva, una relación que puede cruzar planos.", points:[]}); }
  }));
  renderSheet({title:"Poliedro de planos", subtitle:"memoria 3D", body:"Cada cara es un plano; cada punto, un elemento recorrible; cada curva, una relación que puede cruzar planos.", points:[]});
  animate();
})();
