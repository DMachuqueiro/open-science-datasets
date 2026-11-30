// Os formulários usam POST e redirecionamento; o feedback acompanha a navegação.
document.querySelectorAll('form[method="post"]:not(.comparison-inspect-form):not(#inspection-form)').forEach(form => {
    form.addEventListener('submit', event => {
        if (form.getAttribute('aria-busy') === 'true') { event.preventDefault(); return; }
        form.setAttribute('aria-busy', 'true');
        const status = document.createElement('p');
        status.setAttribute('role', 'status'); status.textContent = 'A guardar e atualizar os resultados…';
        form.append(status);
    });
});
window.addEventListener('pageshow', () => document.querySelectorAll('form[aria-busy]').forEach(form => form.removeAttribute('aria-busy')));
