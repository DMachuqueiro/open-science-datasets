(() => {
    const header = document.querySelector('.site-header');
    const button = header?.querySelector('.navigation-toggle');
    const nav = document.getElementById('main-navigation');
    if (!button || !nav) return;
    const compact = matchMedia('(max-width: 1279px)');
    header.classList.add('navigation-ready');
    function close() {
        nav.classList.remove('is-open');
        button.setAttribute('aria-expanded', 'false');
    }
    function resize() { button.hidden = !compact.matches; close(); }
    button.addEventListener('click', () => {
        const open = nav.classList.toggle('is-open');
        button.setAttribute('aria-expanded', String(open));
    });
    header.addEventListener('keydown', event => {
        if (event.key === 'Escape' && nav.classList.contains('is-open')) { close(); button.focus(); }
    });
    nav.addEventListener('click', event => { if (event.target.closest('a')) close(); });
    compact.addEventListener('change', resize);
    resize();
})();
