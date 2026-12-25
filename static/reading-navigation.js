(() => {
  function revealTarget() {
    const id = location.hash.slice(1);
    if (!id) return;
    const target = document.getElementById(id);
    if (!target) return;
    for (let node = target; node; node = node.parentElement) {
      if (node.tagName === 'DETAILS') node.open = true;
    }
    const panel = target.closest('.tab-panel');
    if (panel) {
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p === panel));
      document.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('active', 'tab-' + b.dataset.tab === panel.id));
    }
    target.scrollIntoView({block: 'start'});
  }
  window.addEventListener('hashchange', revealTarget);
  document.querySelectorAll('a[href^="#"]').forEach(link => link.addEventListener('click', () => {
    if (link.hash === location.hash) revealTarget();
  }));
  revealTarget();
})();
