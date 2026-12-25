// Recorre la demostración dentro de un marco del ancho pedido y deja el resultado en la página.
(function () {
  var marco = document.getElementById("marco"), res = { pasos: [], errores: [], recursos: [], desbordes: [] };
  marco.onload = function () {
    var w = marco.contentWindow, d = marco.contentDocument;
    w.onerror = function (m) { res.errores.push(String(m)); };
    function $(s) { return d.querySelector(s); }
    function botones(texto) { return [].filter.call(d.querySelectorAll("#paso button"), function (b) { return b.textContent === texto; }); }
    function medir(nombre) {
      [].forEach.call(d.querySelectorAll("details"), function (x) { x.open = true; });
      if (d.documentElement.scrollWidth > w.innerWidth) res.desbordes.push(nombre + ":" + d.documentElement.scrollWidth);
    }
    try {
      var T = w.DEMO.t;
      w.sessionStorage.clear();
      $("#reiniciar").click();
      res.cartel = $("#cartel").textContent;
      res.pie = $("#pie").textContent;
      res.enlaces = [].map.call(d.querySelectorAll("a"), function (a) { return a.href; });
      for (var i = 0; i < 9; i++) {
        var titulo = $("#paso h1").textContent;
        res.pasos.push(titulo);
        medir(titulo);
        if (i === 2) { res.ocultas_antes = d.querySelectorAll("#paso .caja").length; botones(T.pasos.amplitud.amplio)[0].click(); res.visibles_despues = d.querySelectorAll("#paso .caja").length; }
        if (i === 3) { $("#aporte").value = "<img src=x onerror=alert(1)> texto propio"; botones(T.pasos.base.sumar)[0].click(); res.inyectado = d.querySelectorAll("#paso img").length; res.propio = $("#paso").textContent.indexOf("<img src=x") >= 0; }
        if (i === 4) { res.lecturas_antes = d.querySelectorAll("#paso .caja").length; botones(T.pasos.lecturas.publicar)[0].click(); res.sin_publicar = d.querySelectorAll("#paso .caja").length; botones(T.pasos.lecturas.frases[0])[0].click(); botones(T.pasos.lecturas.publicar)[0].click(); res.lecturas_despues = d.querySelectorAll("#paso .caja").length; }
        if (i === 6) {
          res.apagadas = botones(T.pasos.funciones.encender).length;
          res.ia_apagadas = d.querySelectorAll("#paso .ia").length;
          while (botones(T.pasos.funciones.encender).length) botones(T.pasos.funciones.encender)[0].click();
          res.ia_encendidas = d.querySelectorAll("#paso .ia").length;
          res.rotulos = [].filter.call(d.querySelectorAll("#paso .ia"), function (c) { return c.textContent.indexOf(T.rotulo_ia) >= 0 && c.textContent.indexOf("Ejemplo generado el") >= 0 && c.textContent.indexOf(T.sin_revisar) >= 0; }).length;
          botones(T.tres.incorrecto)[0].click();
          res.revisado = $("#paso").textContent.indexOf("«" + T.tres.incorrecto + "»") >= 0;
          medir(titulo + " (encendidas)");
        }
        if (i === 7) { botones(T.pasos.decision.opciones[2])[0].click(); botones(T.pasos.decision.ver)[0].click(); res.decision = $("#paso").textContent.indexOf(w.DEMO.caso.decano.porque) >= 0; }
        if (i < 8) $("#siguiente").click();
      }
      res.guardado = w.sessionStorage.length;
      $("#reiniciar").click();
      res.tras_reiniciar = w.sessionStorage.length;
      res.cookies = d.cookie;
      res.local = w.localStorage.length;
      res.recursos = w.performance.getEntriesByType("resource").map(function (r) { return r.name.replace(w.location.origin, ""); });
    } catch (e) { res.errores.push(String(e)); }
    document.getElementById("res").textContent = JSON.stringify(res);
  };
  marco.style.width = (new URLSearchParams(location.search).get("ancho") || "390") + "px";
  marco.src = "/demo/index.html";
})();
