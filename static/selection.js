(() => {
    const storageKey = "open-science-datasets.selection.v1";
    const controls = document.getElementById("selection-controls");
    if (!controls) return;

    const list = document.getElementById("selection-list");
    const count = document.getElementById("selection-count");
    const empty = document.getElementById("selection-empty");
    const clearButton = document.getElementById("selection-clear");
    const compareButton = document.getElementById("selection-compare");
    const status = document.getElementById("selection-status");
    const error = document.getElementById("selection-error");
    let selected = [];
    let readable = true;

    function key(item) {
        return `${item.source}:${item.identifier}`;
    }

    function validItem(item) {
        return item && ["Zenodo", "OpenAIRE"].includes(item.source) &&
            typeof item.identifier === "string" &&
            (item.source === "Zenodo" ? /^[0-9]{1,20}$/.test(item.identifier) && /[1-9]/.test(item.identifier) : /^[A-Za-z0-9_.:-]{1,200}$/.test(item.identifier)) &&
            typeof item.title === "string" && typeof item.doi === "string";
    }

    function showError(message) {
        error.textContent = message;
        error.hidden = false;
        status.textContent = "";
        syncFeedback();
    }

    function syncFeedback() {
        const feedback = document.querySelector("#dataset-dialog [data-selection-feedback]");
        if (feedback) {
            feedback.hidden = error.hidden;
            feedback.setAttribute("role", "alert");
            feedback.textContent = error.hidden ? "" : error.textContent;
        }
    }

    function readSelection() {
        try {
            const raw = localStorage.getItem(storageKey);
            const stored = raw === null ? [] : JSON.parse(raw);
            if (!Array.isArray(stored) || !stored.every(validItem)) {
                throw new Error("Invalid selection");
            }
            selected = [...new Map(stored.map((item) => [key(item), item])).values()];
            readable = true;
            error.hidden = true;
        } catch {
            selected = [];
            readable = false;
            showError("Não foi possível ler a seleção guardada. Verifica se o armazenamento está permitido neste navegador. Podes tentar limpar a seleção guardada para recomeçar.");
        }
    }

    function saveSelection(next, message) {
        try {
            if (next.length) {
                localStorage.setItem(storageKey, JSON.stringify(next));
            } else {
                localStorage.removeItem(storageKey);
            }
        } catch {
            showError("Não foi possível guardar a alteração. A seleção anterior mantém-se. Verifica o espaço e as permissões de armazenamento do navegador.");
            return;
        }
        selected = next;
        readable = true;
        error.hidden = true;
        render();
        status.textContent = message;
    }

    function syncButtons() {
        document.querySelectorAll("[data-selection-toggle]").forEach((button) => {
            button.hidden = false;
            button.disabled = !readable;
            const active = selected.some((item) => key(item) === key(button.dataset));
            button.setAttribute("aria-pressed", String(active));
            button.textContent = active ? "Remover da seleção" : "Adicionar à seleção";
            button.setAttribute("aria-label", `${button.textContent}: ${button.dataset.title || 'dataset ' + button.dataset.identifier}`);
        });
        syncFeedback();
    }

    function render() {
        controls.hidden = false;
        count.textContent = readable ? `(${selected.length})` : "";
        empty.hidden = !readable || selected.length > 0;
        clearButton.hidden = readable && selected.length === 0;
        if (compareButton) compareButton.disabled = !readable || selected.length < 2;
        const items = selected.map((item) => {
            const row = document.createElement("li");
            const details = document.createElement("div");
            const link = document.createElement("a");
            link.href = `/datasets/${item.source === "Zenodo" ? "zenodo" : "openaire"}/${encodeURIComponent(item.identifier)}${window.location.search}`;
            link.textContent = item.title || `Dataset ${item.identifier}`;
            if (document.getElementById("dataset-dialog")) {
                link.dataset.datasetDetail = "";
                link.setAttribute("aria-haspopup", "dialog");
                link.setAttribute("aria-controls", "dataset-dialog");
            }
            const metadata = document.createElement("p");
            metadata.className = "notice";
            metadata.textContent = `${item.source} · ${item.doi || 'DOI não disponibilizado.'}`;
            details.append(link, metadata);
            const remove = document.createElement("button");
            remove.type = "button";
            remove.className = "secondary";
            remove.textContent = "Remover";
            remove.dataset.selectionRemove = key(item);
            remove.setAttribute("aria-label", `Remover da seleção: ${item.title || item.identifier}`);
            row.append(details, remove);
            return row;
        });
        list.replaceChildren(...items);
        syncButtons();
        announceSelection();
    }

    function announceSelection() {
        document.dispatchEvent(new CustomEvent("dataset-selection-changed", {
            detail: {items: selected.map((item) => ({...item})), readable},
        }));
    }

    document.addEventListener("dataset-selection-request", announceSelection);
    compareButton?.addEventListener("click", () => {
        readSelection();
        render();
        if (!readable || selected.length < 2) return;
        const url = new URL(compareButton.dataset.url, location.origin);
        if (selected.length <= 4) selected.forEach((item) => url.searchParams.append("id", item.source === "Zenodo" ? item.identifier : "openaire:" + item.identifier));
        location.assign(url);
    });

    document.addEventListener("click", (event) => {
        const toggle = event.target.closest("[data-selection-toggle]");
        const remove = event.target.closest("[data-selection-remove]");
        if (!readable || (!toggle && !remove)) return;

        // Recarregar antes de escrever preserva alterações feitas noutro separador.
        readSelection();
        if (!readable) {
            render();
            return;
        }
        const identifier = remove ? remove.dataset.selectionRemove : key(toggle.dataset);
        if (selected.some((item) => key(item) === identifier)) {
            const remaining = selected.filter((item) => key(item) !== identifier);
            const position = remove ? [...list.children].indexOf(remove.closest("li")) : -1;
            saveSelection(remaining, "Dataset removido da seleção.");
            if (remove && error.hidden) {
                const next = list.children[Math.min(position, list.children.length - 1)];
                (next?.querySelector("button") || document.getElementById("query") ||
                    document.querySelector("[data-selection-toggle]") ||
                    document.querySelector("main a"))?.focus();
            }
        } else if (toggle) {
            const item = {
                source: toggle.dataset.source,
                identifier: toggle.dataset.identifier,
                title: toggle.dataset.title,
                doi: toggle.dataset.doi,
            };
            if (validItem(item)) {
                saveSelection([...selected, item], "Dataset adicionado à seleção.");
            }
        }
    });

    clearButton.addEventListener("click", () => {
        saveSelection([], "Seleção removida deste navegador.");
        if (error.hidden) {
            (document.getElementById("query") || document.querySelector("[data-selection-toggle]") ||
                document.querySelector("main a"))?.focus();
        }
    });
    document.addEventListener("dataset-detail-loaded", syncButtons);
    window.addEventListener("storage", (event) => {
        if (event.key === storageKey || event.key === null) {
            readSelection();
            render();
        }
    });
    readSelection();
    render();
})();
