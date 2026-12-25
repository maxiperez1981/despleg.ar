(() => {
  const panel = document.querySelector('[data-processing-status]');
  if (!panel) return;
  const title = panel.querySelector('[data-processing-title]');
  const message = panel.querySelector('[data-processing-message]');
  const link = panel.querySelector('[data-processing-link]');
  let checks = 0;
  let failures = 0;
  async function check() {
    if (document.hidden) { window.setTimeout(check, 5000); return; }
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(panel.dataset.processingStatus, {
        credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
        headers: {Accept: 'application/json'}
      });
      if (!response.ok || response.redirected) throw new Error('status-unavailable');
      const state = await response.json();
      if (!['procesando', 'procesada', 'pendiente', 'error'].every(key => Number.isInteger(state[key]) && state[key] >= 0)) throw new Error('invalid-status');
      failures = 0;
      if (state.procesando === 0) {
        title.textContent = state.error ? 'El análisis necesita un reintento' : state.pendiente ? 'Hay entradas pendientes' : 'La lectura está lista para revisar';
        message.textContent = 'La página no se recargó para conservar lo que estás escribiendo. Guardá tu cambio antes de abrir el resultado.';
        link.textContent = state.error ? 'Ver el estado y reintentar' : 'Ver lectura actualizada';
        return;
      }
      message.textContent = `Entradas en proceso: ${state.procesando}. Tu relato está guardado; podés seguir escribiendo.`;
    } catch (_) {
      failures += 1;
      if (failures >= 3) {
        title.textContent = 'No pudimos consultar el avance';
        message.textContent = 'Esto no confirma que el análisis haya fallado. Guardá lo que estés escribiendo y consultá el estado con el enlace.';
        return;
      }
    } finally {
      window.clearTimeout(timeout);
    }
    checks += 1;
    if (checks < 120) window.setTimeout(check, 5000);
    else message.textContent = 'El análisis tarda más de lo esperado. Guardá tu cambio y consultá el estado con el enlace.';
  }
  window.setTimeout(check, 3000);
})();
