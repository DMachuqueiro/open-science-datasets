(() => {
    const form = document.getElementById("inspection-form");
    const status = document.getElementById("inspection-status");
    const controls = form ? AnalysisControls.bind(form, () => {
        document.querySelector(".profile-report")?.setAttribute("hidden", "");
        status.textContent = "Pede uma nova análise para o ficheiro e as opções escolhidos.";
    }) : null;
    form?.addEventListener("submit", (event) => {
        if (!controls.supported()) { event.preventDefault(); return; }
        status.textContent = "A ler e analisar o ficheiro. Aguarda pela conclusão…";
        form.setAttribute("aria-busy", "true");
        form.querySelector('button[type="submit"]').disabled = true;
    });
    window.addEventListener("pageshow", () => {
        if (form) { form.removeAttribute("aria-busy"); controls.refresh(); status.textContent = ""; }
    });
    const data = document.getElementById("inspection-report");
    const download = document.getElementById("download-profile");
    if (data && download) {
        download.hidden = false;
        download.addEventListener("click", () => {
            const report = JSON.parse(data.textContent);
            const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: "application/json"}));
            const link = document.createElement("a");
            link.href = url;
            link.download = "perfil-dataset.json";
            document.body.append(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
        });
    }
})();
