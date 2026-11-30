(() => {
    const selects = [...document.querySelectorAll('#relation-create [data-relation-choice]')];
    const options = selects.map(select => [...select.options].map(option => option.cloneNode(true)));
    document.addEventListener('dataset-selection-changed', event => {
        const ids = new Set(event.detail.items.map(item => item.source === 'Zenodo' ? item.identifier : 'openaire:' + item.identifier));
        selects.forEach((select, index) => {
            const value = select.value;
            select.replaceChildren(...options[index].filter(option => !option.value || ids.has(option.value)).map(option => option.cloneNode(true)));
            select.value = value;
        });
        const notice = document.getElementById('relation-selection-notice');
        const available = selects[0].options.length - 1;
        notice.textContent = available >= 2 ? 'Escolhe os datasets da tua seleção e indica o tipo de relação.' : 'Seleciona pelo menos dois datasets. Se já estão selecionados, abre os seus detalhes para guardar os metadados no catálogo desta instalação.';
    });
    document.dispatchEvent(new Event('dataset-selection-request'));
})();
