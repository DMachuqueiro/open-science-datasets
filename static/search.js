(() => {
    const form = document.querySelector('form[role="search"]');
    const status = document.getElementById('search-status');
    const saved = document.getElementById('saved-results');
    const openSaved = () => { if (saved && location.hash === '#saved-results') saved.open = true; };
    openSaved();
    window.addEventListener('hashchange', openSaved);
    form?.addEventListener('submit', event => {
        if (form.getAttribute('aria-busy') === 'true') { event.preventDefault(); return; }
        form.setAttribute('aria-busy', 'true');
        status.hidden = false;
        status.textContent = 'A pesquisar no Zenodo e no OpenAIRE…';
    });
    window.addEventListener('pageshow', () => {
        form?.removeAttribute('aria-busy');
        if (status) status.hidden = true;
        openSaved();
    });
})();
