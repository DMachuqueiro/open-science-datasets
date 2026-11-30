(() => {
    const picker = document.getElementById("comparison-picker");
    const choices = document.getElementById("comparison-choices");
    const empty = document.getElementById("comparison-selection-empty");
    const submit = document.getElementById("comparison-submit");
    const pickerStatus = document.getElementById("comparison-picker-status");
    let chosen = new Set(JSON.parse(picker.dataset.initialIds));
    let initial = true;

    function updatePicker() {
        chosen = new Set([...choices.querySelectorAll('input:checked')].map((input) => input.value));
        submit.disabled = chosen.size < 2 || chosen.size > 4;
        pickerStatus.textContent = `${chosen.size} escolhidos. Seleciona entre 2 e 4 datasets.`;
    }

    document.addEventListener("dataset-selection-changed", (event) => {
        const {items, readable} = event.detail;
        picker.hidden = !readable || items.length === 0;
        empty.hidden = readable && items.length > 0;
        const reference = item => item.source === 'Zenodo' ? item.identifier : 'openaire:' + item.identifier;
        if (initial && chosen.size === 0 && items.length <= 4) chosen = new Set(items.map(reference));
        initial = false;
        const labels = items.map((item) => {
            const label = document.createElement("label");
            label.className = "comparison-choice";
            const input = document.createElement("input");
            input.type = "checkbox";
            input.name = "id";
            input.value = reference(item);
            input.checked = chosen.has(reference(item));
            const title = document.createElement("span");
            title.textContent = item.title || `Dataset ${item.identifier}`;
            label.append(input, title);
            return label;
        });
        choices.replaceChildren(...labels);
        updatePicker();
    });
    picker.addEventListener("change", updatePicker);
    picker.addEventListener("submit", (event) => {
        updatePicker();
        if (submit.disabled) event.preventDefault();
    });
    document.dispatchEvent(new Event("dataset-selection-request"));

    const profiles = new Map();
    const overlap = document.getElementById("schema-overlap");
    function updateOverlap() {
        if (!overlap) return;
        if (profiles.size < 2) {
            overlap.textContent = "Analisa CSV ou JSON de pelo menos dois datasets para identificar colunas com nomes coincidentes.";
            return;
        }
        const values = [...profiles.values()];
        const names = values.map((profile) => new Set(profile.columns.filter((column) => !column.synthetic && column.name.trim()).map((column) => column.name.trim().toLowerCase())));
        const common = [...names[0]].filter((name) => names.every((set) => set.has(name)));
        overlap.textContent = `Comparação de ${profiles.size} ficheiros analisados. ` +
            (common.length ? `Colunas com nome coincidente: ${common.join(", ")}. ` : "Não existem nomes de colunas comuns a todos os ficheiros. ") +
            "A correspondência ignora maiúsculas e não comprova que as colunas tenham o mesmo significado, unidades ou distribuição.";
    }

    function appendMetric(parent, label, value) {
        const term = document.createElement("dt");
        term.textContent = label;
        const description = document.createElement("dd");
        description.textContent = String(value);
        parent.append(term, description);
    }

    function renderProfile(container, profile) {
        const heading = document.createElement("h3");
        heading.textContent = profile.file.name;
        const summary = document.createElement("dl");
        summary.className = "comparison-profile-metrics";
        appendMetric(summary, profile.format === "json" ? "Registos" : "Linhas", profile.summary.row_count);
        appendMetric(summary, profile.format === "json" ? "Campos" : "Colunas", profile.summary.column_count);
        appendMetric(summary, "Células em falta", `${profile.summary.missing_cells} (${profile.summary.missing_percent}%)`);
        appendMetric(summary, profile.format === "json" ? "Registos duplicados" : "Linhas duplicadas", profile.summary.duplicate_rows);
        const details = document.createElement("details");
        details.open = true;
        const caption = document.createElement("summary");
        caption.textContent = profile.format === "json" ? "Campos e tipos nativos" : "Colunas e tipos inferidos";
        const columns = document.createElement("ul");
        columns.className = "comparison-schema";
        profile.columns.forEach((column) => {
            const item = document.createElement("li");
            item.textContent = `${column.index}. ${column.name} · ${column.type_label} · ${column.missing_count} em falta`;
            columns.append(item);
        });
        details.append(caption, columns);
        container.replaceChildren(heading, summary, details);
        if (profile.format === "json") {
            const info = document.createElement("p");
            info.className = "form-help";
            info.textContent = `JSON · Raiz: ${profile.root_type}. ${profile.record_description}`;
            const nested = document.createElement("details");
            const title = document.createElement("summary");
            title.textContent = "Estrutura JSON aninhada";
            const list = document.createElement("ul");
            list.className = "comparison-schema";
            profile.structure.forEach((field) => {
                const row = document.createElement("li");
                row.textContent = `${field.path} · ${field.type_labels} · ${field.occurrences} ocorrências`;
                list.append(row);
            });
            nested.append(title, list);
            container.append(info, nested);
        }
        if (profile.warnings.length) {
            const warnings = document.createElement("p");
            warnings.className = "form-help";
            warnings.textContent = profile.warnings.join(" ");
            container.append(warnings);
        }
    }

    document.querySelectorAll(".comparison-inspect-form").forEach((form) => {
        const identifier = form.dataset.recordId;
        const status = form.querySelector(".comparison-analysis-status");
        const cell = form.closest("td");
        const container = cell.querySelector("[data-comparison-profile]");
        const link = cell.querySelector("a.text-link");
        function updateFullLink(data) {
            const url = new URL(link.href);
            for (const name of ["file", "delimiter", "encoding", "has_header", "missing_values"]) {
                if (data.has(name)) url.searchParams.set(name, data.get(name));
                else url.searchParams.delete(name);
            }
            link.href = url;
        }
        const controls = AnalysisControls.bind(form, () => {
            profiles.delete(identifier);
            container.replaceChildren();
            status.textContent = "Conteúdo ainda não analisado para esta escolha.";
            status.setAttribute("role", "status");
            updateOverlap();
            updateFullLink(new FormData(form));
        });
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (!controls.supported()) return;
            const submitted = new FormData(form);
            [...form.elements].forEach((input) => { input.disabled = true; });
            form.setAttribute("aria-busy", "true");
            status.setAttribute("role", "status");
            status.textContent = "A analisar o ficheiro completo…";
            profiles.delete(identifier);
            container.replaceChildren();
            updateOverlap();
            try {
                const response = await fetch(form.dataset.apiUrl, {method: "POST", body: submitted});
                if (!response.headers.get("Content-Type")?.includes("application/json")) throw new Error("Não foi possível ler a resposta da análise.");
                const profile = await response.json();
                if (!response.ok) throw new Error(profile.error || "Não foi possível analisar o ficheiro.");
                renderProfile(container, profile);
                profiles.set(identifier, profile);
                status.textContent = "Análise completa do ficheiro escolhido.";
                updateFullLink(submitted);
                updateOverlap();
            } catch (error) {
                status.setAttribute("role", "alert");
                status.textContent = error instanceof TypeError || error instanceof SyntaxError
                    ? "Não foi possível concluir a análise. Verifica a ligação e tenta novamente."
                    : error.message || "Não foi possível analisar o ficheiro. Tenta novamente.";
            } finally {
                [...form.elements].forEach((input) => { input.disabled = false; });
                form.removeAttribute("aria-busy");
                controls.refresh();
            }
        });
    });
})();
