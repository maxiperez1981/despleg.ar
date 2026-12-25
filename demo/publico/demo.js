(function () {
  "use strict";
  var D = window.DEMO, T = D.t, C = D.caso, E = D.ej;
  var CLAVE = "despleg-demo", VIDA = 3 * 60 * 60 * 1000;
  var PASOS = ["caso", "relato", "amplitud", "base", "lecturas", "abierto", "funciones", "decision", "cierre"];
  var ROLES = ["coordinacion", "docente", "secretaria"];

  function nueva() { return { creado: Date.now(), paso: 0, aportes: [], prendidas: {}, revisiones: {} }; }
  function cargar() {
    try {
      var e = JSON.parse(sessionStorage.getItem(CLAVE));
      if (e && Date.now() - e.creado < VIDA && e.paso >= 0 && e.paso < PASOS.length) return e;
    } catch (x) { /* copia dañada o sin almacenamiento: se empieza de cero */ }
    return nueva();
  }
  var S = cargar();
  function guardar() { try { sessionStorage.setItem(CLAVE, JSON.stringify(S)); } catch (x) { /* sigue en memoria */ } }

  function h(tag, attrs) {
    var n = document.createElement(tag), i, k;
    for (k in attrs || {}) {
      if (k === "on") n.addEventListener(attrs.on[0], attrs.on[1]);
      else if (k === "texto") n.textContent = attrs.texto;
      else if (attrs[k] !== null && attrs[k] !== undefined && attrs[k] !== false) n.setAttribute(k, attrs[k]);
    }
    for (i = 2; i < arguments.length; i++) sumar(n, arguments[i]);
    return n;
  }
  function sumar(n, c) {
    if (Array.isArray(c)) c.forEach(function (x) { sumar(n, x); });
    else if (c !== null && c !== undefined && c !== false) n.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  function p(texto, clase) { return h("p", { "class": clase, texto: texto }); }
  function caja(clase) { return h("div", { "class": "caja" + (clase ? " " + clase : "") }, [].slice.call(arguments, 1)); }
  function etiqueta(t) { return h("span", { "class": "etiqueta", texto: t }); }
  function formato(s, v) { return s.replace(/\{(\w+)\}/g, function (_, k) { return v[k]; }); }
  function persona(rol) { var x = C.personas[rol]; return x.nombre + " · " + x.rol; }
  function ejemplo(modelo) { return p(formato(T.ejemplo, { fecha: E.fecha, modelo: modelo }), "meta"); }
  function boton(texto, fn, clase, presionado) {
    return h("button", { type: "button", "class": clase, "aria-pressed": presionado === undefined ? null : String(!!presionado), on: ["click", fn], texto: texto });
  }
  function area(id, etiquetaTexto, valor, fn) {
    var t = h("textarea", { id: id, rows: 3, maxlength: 600, on: ["input", function () { fn(t.value); guardar(); }] });
    t.value = valor || "";
    return [h("label", { "for": id, texto: etiquetaTexto }), t];
  }
  function cambiar(fn) { return function () { fn(); guardar(); pintar(false); }; }

  function revision(id) {
    var actual = S.revisiones[id];
    return [h("div", { "class": "fila" }, Object.keys(T.tres).map(function (k) {
      return boton(T.tres[k], cambiar(function () { S.revisiones[id] = k; }), "opcion", actual === k);
    })), p(actual ? formato(T.revision_propia, { r: "«" + T.tres[actual] + "»" }) : T.sin_revisar, "meta")];
  }

  var VISTAS = {
    caso: function (t) {
      return [p(C.universidad + " · " + C.carrera, "meta"), p(C.resumen), h("h2", { texto: t.personas }),
        ROLES.map(function (r) { return caja("", h("h3", { texto: persona(r) }), p(C.personas[r].sabe)); })];
    },
    relato: function (t) {
      var l = E.lectura;
      return [caja("", h("h3", { texto: t.relato }), p(C.relato)),
        caja("ia", etiqueta(T.rotulo_ia), h("h3", { texto: t.lectura }), p(l.observacion), ejemplo(l.modelos.length > 1 ? l.modelos.slice(0, -1).join(", ") + " y " + l.modelos[l.modelos.length - 1] : l.modelos[0])),
        h("details", { "class": "caja ia" }, h("summary", { texto: t.actores }), h("ul", {}, l.actores.map(function (a) { return h("li", { texto: a }); }))),
        h("details", { "class": "caja ia" }, h("summary", { texto: t.planos }), l.planos.map(function (x) { return [h("h3", { texto: x.nombre }), p(x.fuerza)]; })),
        h("details", { "class": "caja ia" }, h("summary", { texto: t.preguntas }), h("ul", {}, l.preguntas.map(function (q) { return h("li", { texto: q }); }))),
        h("details", { "class": "caja ia" }, h("summary", { texto: formato(t.criterios, { criterio: l.criterio.nombre }) }),
          h("h3", { texto: t.dice }), p(l.criterio.dice), h("h3", { texto: t.falta }), p(l.criterio.falta))];
    },
    amplitud: function (t) {
      var v = [h("h2", { texto: t.elegi })];
      ["estrecho", "amplio"].forEach(function (k) {
        v.push(boton(t[k], cambiar(function () { S.amplitud = k; }), "opcion", S.amplitud === k));
      });
      v.push(area("porque", t.porque, S.porque, function (x) { S.porque = x; }), p(T.privado, "nota"));
      if (S.amplitud) {
        v.push(h("h2", { texto: t.ellos }));
        ROLES.forEach(function (r) {
          var a = C.amplitudes[r];
          v.push(caja("", h("h3", { texto: persona(r) }), etiqueta(T.amplitudes[a.valor]), p(a.porque)));
        });
      }
      return v;
    },
    base: function (t) {
      var v = C.aportes.map(function (a) {
        return caja("", etiqueta(T.tipos_aporte[a.tipo]), p(a.texto), p(persona(a.de), "meta"), a.fuente ? p(formato(t.fuente, { fuente: a.fuente }), "meta") : null);
      });
      v.push(p(t.restringido, "nota"));
      S.aportes.forEach(function (a) { v.push(caja("", etiqueta(T.tipos_aporte[a.tipo]), p(a.texto), p(t.tuyo, "meta"))); });
      var tipo = h("select", { id: "tipo" }, Object.keys(T.tipos_aporte).map(function (k) { return h("option", { value: k, texto: T.tipos_aporte[k] }); }));
      var texto = h("textarea", { id: "aporte", rows: 2, maxlength: 600 });
      v.push(h("details", { "class": "caja" }, h("summary", { texto: t.propio }), h("label", { "for": "tipo", texto: t.tipo }), tipo,
        h("label", { "for": "aporte", texto: t.texto }), texto, p(T.privado, "nota"),
        boton(t.sumar, function () {
          if (!texto.value.trim() || S.aportes.length >= 10) return;
          S.aportes.push({ tipo: tipo.value, texto: texto.value.trim() }); guardar(); pintar(false);
        })));
      return v;
    },
    lecturas: function (t) {
      var v = [h("h2", { texto: t.elegi })];
      t.frases.forEach(function (f) {
        v.push(boton(f, cambiar(function () { S.frase = f; }), "opcion", S.frase === f));
      });
      v.push(area("lectura", t.propia, S.lectura, function (x) { S.lectura = x; }), p(T.privado, "nota"),
        boton(t.publicar, function () {
          if (!S.frase && !(S.lectura || "").trim()) return;
          S.publicada = true; guardar(); pintar(false);
        }));
      if (S.publicada) {
        ROLES.forEach(function (r) {
          var l = C.lecturas[r];
          v.push(caja("", h("h3", { texto: persona(r) }), h("p", {}, h("b", { texto: t.interpretacion + ": " }), l.interpretacion),
            h("p", {}, h("b", { texto: t.descartado + ": " }), l.descartado), h("p", {}, h("b", { texto: t.incierto + ": " }), l.incierto)));
        });
      }
      return v;
    },
    abierto: function (t) {
      var d = C.desacuerdo, a = C.aportes.filter(function (x) { return x.id === d.aporte; })[0];
      var v = [caja("", h("h3", { texto: t.aporte }), p(a.texto)), caja("", h("h3", { texto: t.difiere }), p(d.nota)), h("h2", { texto: t.tu_postura })];
      [["coincide", t.coincide], ["difiere", t.difiere_op], ["no_se", t.no_se]].forEach(function (o) {
        v.push(boton(o[1], cambiar(function () { S.postura = o[0]; }), "opcion", S.postura === o[0]));
      });
      v.push(h("h2", { texto: t.dos }));
      ["docente", "secretaria"].forEach(function (r) { v.push(caja("", h("h3", { texto: persona(r) }), p(C.lecturas[r].interpretacion))); });
      return v;
    },
    funciones: function (t) {
      function funcion(id, contenido) {
        var f = t[id], on = !!S.prendidas[id];
        var n = caja("", h("h3", { texto: f.titulo }), etiqueta(on ? t.encendida : t.apagada), p(f.aviso, "nota"),
          boton(on ? t.apagar : t.encender, cambiar(function () { S.prendidas[id] = !on; }), on ? "plano" : ""));
        if (on) { n.appendChild(p(t.aqui, "nota")); contenido(f).forEach(function (c) { n.appendChild(c); }); }
        return n;
      }
      function pie(grupo) { return p(formato(T.seleccion, { n: grupo.lista.length, total: grupo.total }), "meta"); }
      return [
        funcion("vinculos", function () {
          return [pie(E.vinculos)].concat(E.vinculos.lista.map(function (x, i) {
            return caja("ia", etiqueta(T.rotulo_ia), h("h3", { texto: T.vinculo_tipos[x.tipo] }),
              x.partes.map(function (q) { return h("div", { "class": "cita" }, p(q.texto), p(persona(q.de), "meta")); })[0],
              h("div", { "class": "cita" }, p(x.partes[1].texto), p(persona(x.partes[1].de), "meta")), ejemplo(x.modelo), h("div", {}, revision("v" + i)));
          }));
        }),
        funcion("marco", function (f) {
          return [p(C.reglamento.nombre, "meta"), pie(E.marco)].concat(E.marco.lista.map(function (x, i) {
            var titulo = formato(x.tipo === "tension" ? f.tension : f.dato, { doc: x.documento, seccion: x.seccion });
            var cuerpo = x.tipo === "tension"
              ? h("div", {}, h("div", { "class": "cita" }, p(x.texto.texto), p(persona(x.texto.de), "meta")), h("div", { "class": "cita" }, p(x.seccion_texto), p(x.seccion, "meta")))
              : h("div", { "class": "cita" }, p("«" + x.cita + "»"));
            return caja("ia", etiqueta(T.rotulo_ia), h("h3", { texto: titulo }), cuerpo, ejemplo(x.modelo), h("div", {}, revision("m" + i)));
          }));
        }),
        funcion("conexiones", function (f) {
          return [caja("", h("h3", { texto: C.caso_anterior.titulo }), p(C.caso_anterior.relato)), pie(E.conexiones)].concat(E.conexiones.lista.map(function (x, i) {
            return caja("ia", etiqueta(T.rotulo_ia), h("h3", { texto: T.conexion_tipos[x.tipo] || x.tipo }),
              h("div", { "class": "cita" }, p(x.este), p(f.este, "meta")), h("div", { "class": "cita" }, p(x.otro), p(f.otro, "meta")), ejemplo(x.modelo), h("div", {}, revision("c" + i)));
          }));
        })
      ];
    },
    decision: function (t) {
      var d = C.decano;
      var v = [caja("", h("h3", { texto: d.nombre }), h("p", {}, h("b", { texto: t.previa + ": " }), "«" + d.opinion_previa + "»")), h("h2", { texto: t.tu_turno })];
      t.opciones.forEach(function (o) {
        v.push(boton(o, cambiar(function () { S.decision = o; }), "opcion", S.decision === o));
      });
      v.push(area("porque-decision", t.porque, S.porqueDecision, function (x) { S.porqueDecision = x; }), p(T.privado, "nota"),
        boton(t.ver, function () { if (!S.decision) return; S.vio = true; guardar(); pintar(false); }));
      if (S.vio) {
        v.push(caja("", h("h3", { texto: t.tuya }), p(S.decision), S.porqueDecision ? p(S.porqueDecision) : null));
        v.push(caja("", h("h3", { texto: t.decidio }), p(d.decision), h("h3", { texto: t.escribio }), p(d.porque)));
      }
      return v;
    },
    cierre: function (t) {
      return [h("h2", { texto: t.hace_titulo }), h("ul", {}, t.hace.map(function (x) { return h("li", { texto: x }); })),
        h("h2", { texto: t.no_titulo }), h("ul", {}, t.no_hace.map(function (x) { return h("li", { texto: x }); }))];
    }
  };

  var main = document.getElementById("paso");
  function pintar(arriba) {
    var nombre = PASOS[S.paso], t = T.pasos[nombre], y = window.scrollY;
    var abiertos = [].map.call(main.querySelectorAll("details"), function (d) { return d.open; });
    main.textContent = "";
    main.appendChild(h("h1", { texto: t.titulo }));
    main.appendChild(h("div", { "class": "ves" }, h("b", { texto: T.que_ves }), t.ves));
    [].concat.apply([], VISTAS[nombre](t)).forEach(function (n) { if (n) main.appendChild(n); });
    if (!arriba) [].forEach.call(main.querySelectorAll("details"), function (d, i) { d.open = !!abiertos[i]; });
    document.getElementById("anterior").disabled = S.paso === 0;
    var sig = document.getElementById("siguiente");
    sig.textContent = S.paso === 0 ? T.pasos.caso.comenzar : T.siguiente;
    sig.disabled = S.paso === PASOS.length - 1;
    document.getElementById("cuenta").textContent = formato(T.paso, { n: S.paso + 1, total: PASOS.length });
    document.getElementById("avance").style.width = ((S.paso + 1) / PASOS.length * 100) + "%";
    window.scrollTo(0, arriba ? 0 : y);
    if (arriba) main.focus({ preventScroll: true });
  }
  function ir(n) { S.paso = n; guardar(); pintar(true); }
  function descartar() { S = nueva(); try { sessionStorage.removeItem(CLAVE); } catch (x) {} pintar(true); }
  var reloj;
  function vencer() {  // la copia se descarta a las 3 horas aunque la pestaña siga abierta
    clearTimeout(reloj);
    var resta = S.creado + VIDA - Date.now();
    if (resta <= 0) { descartar(); resta = VIDA; }
    reloj = setTimeout(vencer, resta);
  }
  document.addEventListener("visibilitychange", vencer);

  document.getElementById("cartel").textContent = T.cartel;
  document.getElementById("reiniciar").textContent = T.reiniciar;
  document.getElementById("anterior").textContent = T.anterior;
  document.getElementById("reiniciar").addEventListener("click", function () { descartar(); vencer(); });
  document.getElementById("anterior").addEventListener("click", function () { if (S.paso > 0) ir(S.paso - 1); });
  document.getElementById("siguiente").addEventListener("click", function () { if (S.paso < PASOS.length - 1) ir(S.paso + 1); });
  var pie = document.getElementById("pie");
  pie.appendChild(document.createTextNode(T.pie + " · "));
  pie.appendChild(h("a", { href: "https://doi.org/10.5281/zenodo.23988812", rel: "noopener noreferrer", target: "_blank", texto: T.libro }));
  pintar(true);
  vencer();
})();
