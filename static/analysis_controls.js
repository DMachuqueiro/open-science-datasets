window.AnalysisControls = {
    bind(form, onChange = () => {}) {
        const select = form.querySelector('[data-file-picker]');
        const options = form.querySelector('[data-csv-options]');
        const warning = form.querySelector('[data-unsupported-file]');
        const buttons = form.querySelectorAll('button[type="submit"]');
        const kind = () => select.selectedOptions[0]?.dataset.format;
        const supported = () => kind() === "csv" || kind() === "json";
        function refresh() {
            options.hidden = kind() !== "csv";
            options.querySelectorAll('input,select').forEach(input => { input.disabled = kind() !== "csv"; });
            warning.hidden = !select.value || supported();
            buttons.forEach(button => { button.disabled = !supported() || form.getAttribute('aria-busy') === 'true'; });
        }
        form.addEventListener('change', () => { refresh(); onChange(); });
        refresh();
        return {refresh, supported};
    }
};
