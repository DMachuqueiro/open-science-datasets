/* Cenários executados exclusivamente pelo servidor isolado de check_browser.py. */
(async () => {
    const storageKey = "open-science-datasets.selection.v1";
    const name = new URLSearchParams(location.search).get("_case");
    const assert = (condition, message) => {
        if (!condition) throw new Error(message);
    };
    const saved = () => JSON.parse(localStorage.getItem(storageKey) || "[]");
    const buttons = () => [...document.querySelectorAll("main article [data-selection-toggle]")];
    const count = () => document.querySelectorAll("#selection-list > li").length;
    const refresh = () => window.dispatchEvent(new StorageEvent("storage", {key: storageKey}));
    const openDetails = () => new Promise((resolve, reject) => {
        document.addEventListener("dataset-detail-loaded", resolve, {once: true});
        document.querySelector("article [data-dataset-detail]").click();
        setTimeout(() => reject(new Error("O pop-up não carregou.")), 5000);
    });
    const result = document.createElement("pre");
    result.id = "browser-result";
    try {
        if (name === "add") {
            localStorage.removeItem(storageKey);
            refresh();
            assert(count() === 0, "Seleção inicial vazia");
            buttons()[0].click();
            buttons()[1].click();
            assert(count() === 2 && saved().length === 2, "Guardar dois datasets");
            assert(buttons().every((b) => b.getAttribute("aria-pressed") === "true"), "Estado dos botões");
            assert(!document.querySelector("#selection-list img") && !window.injected, "Título tratado como texto");
            await openDetails();
            const modalButton = document.querySelector("dialog [data-selection-toggle]");
            assert(modalButton.getAttribute("aria-pressed") === "true", "Pop-up reconhece seleção existente");
            modalButton.click();
            assert(count() === 1 && buttons()[0].getAttribute("aria-pressed") === "false", "Remoção sincronizada no pop-up");
            modalButton.click();
            assert(count() === 2 && saved().length === 2, "Repor sem duplicados");
            const originalSet = Storage.prototype.setItem;
            Storage.prototype.setItem = () => { throw new Error("QuotaExceededError"); };
            modalButton.click();
            assert(count() === 2 && modalButton.getAttribute("aria-pressed") === "true", "Falha de escrita conserva a seleção");
            assert(!document.querySelector("dialog [data-selection-feedback]").hidden, "Erro visível dentro do pop-up");
            Storage.prototype.setItem = originalSet;
            document.getElementById("close-dataset-dialog").click();
        } else if (name === "reload") {
            assert(count() === 2 && saved().length === 2, "Recuperar após carregar outra pesquisa");
            assert(buttons().every((b) => b.getAttribute("aria-pressed") === "true"), "Botões recuperados");
            await openDetails();
            assert(document.querySelector("dialog [data-selection-toggle]").getAttribute("aria-pressed") === "true", "Estado recuperado no pop-up");
        } else if (name === "direct") {
            assert(count() === 2, "Persistência na página direta");
            const toggle = document.querySelector("main [data-selection-toggle]");
            assert(toggle.getAttribute("aria-pressed") === "true", "Estado na página direta");
            toggle.click();
            assert(count() === 1, "Remover pela página direta");
            toggle.click();
            assert(count() === 2, "Adicionar pela página direta");
            const back = document.querySelector("main > p a");
            assert(back.href.includes("license=cc-by-4.0") && back.href.includes("page=2"), "Contexto de regresso");
        } else if (name === "remove") {
            document.querySelector("[data-selection-remove]").click();
            assert(count() === 1 && saved().length === 1, "Remover pelo painel");
            assert(document.activeElement.matches("[data-selection-remove]"), "Conservar foco após remover");
            document.getElementById("selection-clear").click();
            assert(count() === 0 && !localStorage.getItem(storageKey), "Limpar armazenamento");
        } else if (name === "empty") {
            assert(count() === 0 && !document.getElementById("selection-empty").hidden, "Recuperar seleção vazia");
        } else if (name === "storage") {
            const item = {source: "Zenodo", identifier: "123", title: "Guardado noutro separador", doi: ""};
            localStorage.setItem(storageKey, JSON.stringify([item, item]));
            refresh();
            assert(count() === 1 && buttons()[0].getAttribute("aria-pressed") === "true", "Sincronização e deduplicação");
            localStorage.removeItem(storageKey);
            // A leitura antes da escrita deve recuperar esta mudança externa.
            buttons()[1].click();
            assert(count() === 1 && saved()[0].identifier === "456", "Não repor seleção antiga de outro separador");
            localStorage.setItem(storageKey, JSON.stringify([{
                source: "Zenodo", identifier: "123", title: '<img src=x onerror="window.injected=true">', doi: "javascript:alert(1)",
            }]));
            refresh();
            assert(count() === 1 && !document.querySelector("#selection-list img"), "Armazenamento tratado como texto");
            assert(!document.querySelector('#selection-list a[href^="javascript:"]'), "Destino do detalhe controlado");
            document.getElementById("selection-clear").click();
        } else if (name === "corrupt") {
            for (const value of ['{broken', '{}', '[{"source":"Other","identifier":"../../evil","title":"x","doi":""}]']) {
                localStorage.setItem(storageKey, value);
                refresh();
                assert(!document.getElementById("selection-error").hidden, "Erro de leitura comunicado");
                assert(buttons().every((b) => b.disabled), "Não sobrescrever seleção ilegível");
                document.getElementById("selection-clear").click();
                assert(!localStorage.getItem(storageKey) && buttons().every((b) => !b.disabled), "Recuperação explícita");
            }
        } else if (name === "blocked") {
            const originalGet = Storage.prototype.getItem;
            Storage.prototype.getItem = () => { throw new Error("SecurityError"); };
            refresh();
            assert(!document.getElementById("selection-error").hidden && buttons()[0].disabled, "Armazenamento bloqueado comunicado");
            Storage.prototype.getItem = originalGet;
            refresh();
            buttons()[0].click();
            const originalRemove = Storage.prototype.removeItem;
            Storage.prototype.removeItem = () => { throw new Error("SecurityError"); };
            document.getElementById("selection-clear").click();
            assert(count() === 1 && saved().length === 1, "Limpeza falhada preserva seleção");
            Storage.prototype.removeItem = originalRemove;
            document.getElementById("selection-clear").click();
        } else if (name === "filters") {
            assert(document.getElementById("license").value === "cc-by-4.0", "Licença preenchida");
            for (const link of document.querySelectorAll('a[rel="next"], article a[data-dataset-detail]')) {
                assert(link.href.includes("license=cc-by-4.0") && link.href.includes("file_format=csv"), "Conservar filtros nas ligações");
            }
            const form = document.querySelector("form");
            const params = new URLSearchParams(new FormData(form));
            assert(!params.has("page"), "Alterar filtros reinicia a paginação");
            assert(!document.querySelector('a[href*="_case=filters"]'), "Ignorar parâmetros desconhecidos");
        } else if (name === "filters-invalid") {
            assert(document.getElementById("date_from").getAttribute("aria-invalid") === "true", "Data inválida assinalada");
            assert(!document.querySelector("main article"), "Não apresentar resultados com filtros inválidos");
        } else {
            throw new Error("Cenário desconhecido");
        }
        result.dataset.browserResult = "passed";
        result.textContent = `PASS: ${name}`;
    } catch (error) {
        result.dataset.browserResult = "failed";
        result.textContent = `FAIL: ${name}: ${error.stack}`;
    }
    document.body.append(result);
})();
