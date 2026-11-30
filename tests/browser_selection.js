/* Cenários executados exclusivamente pelo servidor isolado de check_browser.py. */
(async () => {
    const storageKey = "open-science-datasets.selection.v1";
    const name = new URLSearchParams(location.search).get("_case") || (/^\/workspaces\/[a-f0-9]+$/.test(location.pathname) ? sessionStorage.getItem('preparation-case') : null);
    const assert = (condition, message) => {
        if (!condition) throw new Error(message);
    };
    const saved = () => JSON.parse(localStorage.getItem(storageKey) || "[]");
    const buttons = () => [...document.querySelectorAll("main article:not(.cached-card) [data-selection-toggle]")];
    const count = () => document.querySelectorAll("#selection-list > li").length;
    const refresh = () => window.dispatchEvent(new StorageEvent("storage", {key: storageKey}));
    const waitFor = (predicate) => new Promise((resolve, reject) => {
        let attempts = 0;
        const timer = setInterval(() => {
            if (predicate()) { clearInterval(timer); resolve(); }
            else if (++attempts > 200) { clearInterval(timer); reject(new Error("A operação não ficou concluída.")); }
        }, 20);
    });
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
            assert(back.href.includes("date_from=2020-01-01") && back.href.includes("page=2"), "Contexto de regresso");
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
            assert(document.getElementById("date_from").value === "2020-01-01", "Data preenchida");
            for (const link of document.querySelectorAll('a[rel="next"], article a[data-dataset-detail]')) {
                assert(link.href.includes("date_from=2020-01-01"), "Conservar filtros nas ligações");
            }
            const form = document.querySelector("form");
            const params = new URLSearchParams(new FormData(form));
            assert(!params.has("page"), "Alterar filtros reinicia a paginação");
            assert(!document.querySelector('a[href*="_case=filters"]'), "Ignorar parâmetros desconhecidos");
        } else if (name === "filters-invalid") {
            assert(document.getElementById("date_from").getAttribute("aria-invalid") === "true", "Data inválida assinalada");
            assert(!document.querySelector("main article"), "Não apresentar resultados com filtros inválidos");
        } else if (name === "compare-picker") {
            const items = ["123", "456", "789", "888", "999"].map((identifier) => ({source: "Zenodo", identifier, title: `Dataset ${identifier}`, doi: ""}));
            localStorage.setItem(storageKey, JSON.stringify(items));
            refresh();
            const inputs = [...document.querySelectorAll('#comparison-choices input')];
            assert(inputs.length === 5, "Mostrar toda a seleção sem a truncar");
            inputs.forEach((input) => { input.checked = false; });
            for (const input of inputs.slice(0, 2)) input.checked = true;
            document.getElementById("comparison-picker").dispatchEvent(new Event("change"));
            assert(!document.getElementById("comparison-submit").disabled, "Dois escolhidos são válidos");
            assert(saved().length === 5, "Escolher subconjunto não remove datasets");
            const params = new FormData(document.getElementById("comparison-picker"));
            assert(params.getAll("id").join(",") === "123,456", "Enviar os identificadores escolhidos");
            inputs.forEach((input) => { input.checked = true; });
            document.getElementById("comparison-picker").dispatchEvent(new Event("change"));
            assert(document.getElementById("comparison-submit").disabled, "Impedir mais de quatro colunas");
            document.getElementById("selection-clear").click();
        } else if (name === "compare-content") {
            const forms = [...document.querySelectorAll(".comparison-inspect-form")];
            assert(forms.length === 2, "Duas colunas de comparação");
            forms.forEach((form, index) => { form.elements.file.value = index ? "data.json" : "data.csv"; form.elements.file.dispatchEvent(new Event("change", {bubbles:true})); form.requestSubmit(); });
            await waitFor(() => document.querySelectorAll("[data-comparison-profile] h3").length === 2);
            const first = document.querySelector('[data-comparison-profile="123"]');
            assert(first.textContent.includes("Linhas3") && first.textContent.includes("Colunas2"), "Comparar linhas e colunas observadas");
            assert(first.textContent.includes("Linhas duplicadas1"), "Comparar duplicados");
            assert(first.textContent.includes("id · Texto"), "Mostrar nomes e tipos inferidos");
            const second = document.querySelector('[data-comparison-profile="456"]');
            assert(second.textContent.includes("Campos e tipos nativos") && second.textContent.includes("Estrutura JSON aninhada"), "Comparar CSV e JSON");
            assert(document.getElementById("schema-overlap").textContent.includes("Colunas com nome coincidente: id."), "Identificar nomes de colunas comuns");
            assert(document.getElementById("schema-overlap").textContent.includes("não comprova"), "Não inferir equivalência semântica");
            forms[0].elements.file.value = "data.json";
            forms[0].elements.file.dispatchEvent(new Event("change", {bubbles:true}));
            assert(!document.querySelector('[data-comparison-profile="123"] h3'), "Não conservar perfil do ficheiro anterior");
            assert(forms[0].closest('td').querySelector('a.text-link').href.includes('file=data.json'), "A análise completa acompanha a nova escolha");
        } else if (name === "compare-error") {
            const form = document.querySelector(".comparison-inspect-form");
            const absent = new Option("Desaparecido", "missing.csv");
            absent.dataset.format = "csv";
            form.elements.file.add(absent);
            form.elements.file.value = "missing.csv";
            form.requestSubmit();
            await waitFor(() => form.querySelector('[role="alert"]'));
            assert(form.querySelector('[role="alert"]').textContent.includes("Escolhe um ficheiro"), "Apresentar erro do ficheiro na coluna respetiva");
            assert(document.querySelectorAll(".comparison-inspect-form").length === 2, "Conservar a comparação após erro");
            assert(!form.querySelector('button[type="submit"]').disabled, "Permitir nova tentativa");
            const originalFetch = window.fetch;
            window.fetch = () => Promise.reject(new TypeError("Failed to fetch"));
            try {
                form.elements.file.value = "data.csv";
                form.requestSubmit();
                await waitFor(() => form.querySelector('[role="alert"]')?.textContent.includes("Verifica a ligação"));
            } finally { window.fetch = originalFetch; }
            assert(!form.querySelector('button[type="submit"]').disabled, "Recuperar também após falha de rede");
        } else if (name === "catalog-sql") {
            assert(document.querySelectorAll('.cached-card').length === 1, 'Pesquisa SQL filtra os metadados guardados');
            assert(document.querySelector('.cached-card').textContent.includes('Oceanos'), 'Resultado persistido entre pedidos');
            assert(document.querySelector('form[role="search"]').elements.q.value === 'Oceanos', 'Termo recuperado no formulário');
            assert(document.querySelector('#main-navigation a[href="/workspaces"]'), 'Navegação permite abrir preparações');
        } else if (name === "relation-crud") {
            localStorage.setItem(storageKey, JSON.stringify(['123','456'].map(identifier => ({source:'Zenodo',identifier,title:'Dataset '+identifier,doi:''}))));
            refresh();
            const create = document.getElementById('relation-create');
            assert(create.elements.origin.options.length === 3, 'Relações usam os datasets selecionados');
            const data = new FormData(create);
            data.set('origin','123'); data.set('target','456'); data.set('description','Relação de teste no navegador');
            const response = await fetch('/relations', {method:'POST',body:data});
            assert(response.ok && (await response.text()).includes('Relação de teste no navegador'), 'Guardar relação em SQLite');
            const page = new DOMParser().parseFromString(await (await fetch('/relations')).text(),'text/html');
            const edit = page.querySelector('details form');
            const update = new FormData(edit); update.set('description','Relação atualizada');
            assert((await fetch('/relations',{method:'POST',body:update})).ok,'Editar relação');
            update.set('action','delete');
            const deleted = await fetch('/relations',{method:'POST',body:update});
            assert(!(await deleted.text()).includes('Relação atualizada'),'Eliminar relação');
        } else if (name === "preparation-flow") {
            const form = document.getElementById('inspection-form');
            if (form) {
                assert(!sessionStorage.getItem('preparation-case'),'A criação deve concluir');
                const prepare = form.querySelector('button[formaction]');
                assert(prepare && !prepare.disabled,'Preparar para IA disponível no ficheiro escolhido');
                sessionStorage.setItem('preparation-case','preparation-flow');
                form.requestSubmit(prepare);
                return;
            }
            assert(/\/workspaces\/[a-f0-9]+$/.test(location.pathname),'Formulário cria preparação por POST e redirecionamento');
            const workspaceUrl = location.href;
            let page = document;
            assert(page.querySelectorAll('.preview-table tbody tr').length===3,'Pré-visualização inicial');
            const transformForm = page.querySelector('button[value="deduplicate"]').form;
            const transform = new FormData(transformForm); transform.set('action','deduplicate');
            let resultPage = await fetch(workspaceUrl,{method:'POST',body:transform});
            page = new DOMParser().parseFromString(await resultPage.text(),'text/html');
            assert(page.querySelectorAll('.preview-table tbody tr').length===2,'Remover duplicados e atualizar pré-visualização');
            const annotations = page.querySelector('button[value="annotate"]').form;
            const data = new FormData(annotations); data.set('action','annotate'); data.set('purpose','Análise do clima'); data.set('task','regression'); data.set('c1_type','number'); data.set('c1_role','target');
            resultPage = await fetch(workspaceUrl,{method:'POST',body:data});
            assert(resultPage.ok,'Guardar anotações e validar dados');
            const exported = await fetch(workspaceUrl+'/export');
            assert(exported.ok && exported.headers.get('Content-Type').includes('application/zip'),'Exportar pacote validado');
            const bytes = new Uint8Array(await exported.arrayBuffer());
            assert(bytes[0]===80&&bytes[1]===75,'Download contém um ZIP');
            const reloaded = await (await fetch(workspaceUrl)).text();
            assert(reloaded.includes('Análise do clima') && reloaded.includes('deduplicate'),'Persistência de anotações e histórico');
            sessionStorage.removeItem('preparation-case');
        } else if (name === "multi-source") {
            localStorage.setItem(storageKey, JSON.stringify([{source:'Zenodo',identifier:'123',title:'Clima Zenodo',doi:''}]));
            refresh();
            const toggle = document.querySelector('.result-list [data-source="OpenAIRE"]');
            assert(toggle && !toggle.hidden,'Seleção disponível em resultados OpenAIRE');
            toggle.click();
            assert(count()===2 && saved().some(item=>item.source==='OpenAIRE'),'Guardar as duas fontes na mesma seleção');
            assert(document.querySelector('#selection-list a[href^="/datasets/openaire/"]'),'Destino interno corresponde à fonte');
            const response = await fetch('/compare?id=123&id=openaire:doi_________::browser123');
            const page = new DOMParser().parseFromString(await response.text(),'text/html');
            assert(response.ok && page.querySelectorAll('.comparison-table thead th').length===3,'Comparar metadados de fontes diferentes');
            assert(page.querySelector('a[href^="/datasets/openaire/"]'),'Ligações de comparação mantêm a fonte');
            assert(page.querySelector('.comparison-table').textContent.includes('text/csv'),'Conservar formatos declarados pelo agregador');
            assert(document.querySelector('#saved-results').textContent.includes('Clima OpenAIRE'),'Guardar metadados OpenAIRE na pesquisa SQL');
        } else if (name === "federated") {
            const articles = [...document.querySelectorAll('article:not(.cached-card)')];
            assert(articles.length === 3, 'Resultados das duas APIs numa lista');
            const oa = articles.find(article => article.textContent.includes('Clima OpenAIRE'));
            assert(oa.querySelector('a[data-dataset-detail]').href.includes('/datasets/openaire/'), 'Detalhe corresponde à fonte');
            oa.querySelector('a[data-dataset-detail]').click();
            await waitFor(() => document.querySelector('#dataset-dialog-content h1')?.textContent==='Clima OpenAIRE');
            assert(document.querySelector('#dataset-dialog-content [data-selection-toggle]'),'Pop-up OpenAIRE permite selecionar');
            document.getElementById('close-dataset-dialog').click();
            assert(!document.getElementById('dataset-dialog').open,'Fechar pop-up da segunda fonte');
        } else if (name === "navigation") {
            const nav = document.getElementById('main-navigation');
            const button = document.querySelector('.navigation-toggle');
            assert(nav.querySelectorAll('a').length===6,'Seis separadores principais');
            assert(!document.querySelector('.nav-more'),'Menu Ferramentas removido');
            if (!button.hidden) {
                button.click();
                assert(button.getAttribute('aria-expanded')==='true' && getComputedStyle(nav).display!=='none','Abrir menu móvel');
                assert([...nav.querySelectorAll('a > span')].every(span=>span.getBoundingClientRect().width>10),'Texto dos seis separadores visível no menu móvel');
                nav.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
                assert(button.getAttribute('aria-expanded')==='false' && document.activeElement===button,'Fechar menu com Escape e recuperar foco');
            }
            for (const path of ['/workspaces','/collection','/relations','/compare','/repositories?q=Zenodo']) {
                const response=await fetch(path);
                assert(response.ok,'Navegar para '+path);
                const page=new DOMParser().parseFromString(await response.text(),'text/html');
                assert(page.querySelector('#main-navigation')?.textContent.includes('As minhas preparações para IA'),'Menu consistente nas páginas internas');
            }
        } else if (name === "search-options") {
            const form = document.querySelector('form[role="search"]');
            assert(form.elements.file_format.value==='csv','Recuperar filtro de tipo de ficheiro');
            assert(form.elements.language.value==='eng','Recuperar filtro por língua');
            assert(form.elements.language.selectedOptions[0].textContent==='Inglês','Língua apresentada em português');
            assert(document.querySelector('.source-status').textContent.includes('antes do filtro de formato'),'Explicar o total OpenAIRE antes da filtragem local');
            for (const link of document.querySelectorAll('a[rel="next"], article:not(.cached-card) a[data-dataset-detail]')) {
                assert(link.href.includes('file_format=csv')&&link.href.includes('language=eng'),'Conservar formato e língua nas ligações');
            }
            assert(new FormData(form).get('language')==='eng','Enviar a língua escolhida');
        } else if (name === "collection") {
            localStorage.setItem(storageKey, JSON.stringify(['123','456'].map(identifier=>({source:'Zenodo',identifier,title:'Dataset '+identifier,doi:''}))));
            refresh();
            assert(document.querySelector('h1').textContent==='A minha coleção','Página própria da coleção');
            assert(document.querySelector('#main-navigation a[aria-current="page"]').getAttribute('href')==='/collection','Separador ativo da coleção');
            assert(count()===2&&!document.getElementById('selection-compare').disabled,'Recuperar coleção e permitir comparar');
            document.querySelector('[data-selection-remove]').click();
            assert(count()===1&&saved().length===1,'Remover dataset pela coleção');
            document.getElementById('selection-clear').click();
            assert(count()===0,'Limpar coleção');
        } else if (name === "unsupported") {
            const form = document.getElementById("inspection-form");
            assert(!form.querySelector("[data-unsupported-file]").hidden, "Explicar o formato não suportado");
            assert(form.querySelector('button[type="submit"]').disabled, "Não iniciar leitura de ZIP");
            assert(form.querySelector('button[formaction]').disabled, 'Não preparar formato não suportado');
            form.elements.file.value = "data.json";
            form.elements.file.dispatchEvent(new Event("change", {bubbles:true}));
            assert(form.querySelector("[data-csv-options]").hidden, "Ocultar opções CSV para JSON");
            assert(!form.querySelector('button[type="submit"]').disabled, "Permitir JSON");
            form.elements.file.value = "data.csv";
            form.elements.file.dispatchEvent(new Event("change", {bubbles:true}));
            assert(!form.querySelector("[data-csv-options]").hidden, "Recuperar opções CSV");
        } else if (name === "inspect-json") {
            if (!document.getElementById("inspection-report")) {
                assert(sessionStorage.getItem("json-submitted") !== "yes", "A análise JSON deve concluir");
                const form = document.getElementById("inspection-form");
                assert(form.querySelector("[data-csv-options]").hidden, "JSON não usa separador ou cabeçalho");
                sessionStorage.setItem("json-submitted", "yes");
                form.requestSubmit();
                return;
            }
            const profile = JSON.parse(document.getElementById("inspection-report").textContent);
            assert(profile.format === "json" && profile.summary.row_count === 2, "Mostrar os registos JSON");
            assert(document.getElementById("json-structure-heading"), "Mostrar objetos aninhados");
            assert(profile.source.kind === "zenodo", "Usar a origem do dataset");
            sessionStorage.removeItem("json-submitted");
        } else if (name === "inspect-remote") {
            if (!document.getElementById("inspection-report")) {
                assert(sessionStorage.getItem("remote-submitted") !== "yes", "A análise remota deve devolver um relatório");
                const form = document.getElementById("inspection-form");
                assert(form.elements.file.value === "data.csv", "Pré-selecionar o ficheiro pedido");
                sessionStorage.setItem("remote-submitted", "yes");
                form.requestSubmit();
                return;
            }
            const profile = JSON.parse(document.getElementById("inspection-report").textContent);
            assert(profile.source.kind === "zenodo" && profile.source.record_id === "123", "Conservar proveniência do ficheiro remoto");
            assert(profile.summary.row_count === 3, "Mostrar o interior do ficheiro remoto");
            sessionStorage.removeItem("remote-submitted");
        } else if (name === "profile-export") {
            let blob;
            const create = URL.createObjectURL;
            const click = HTMLAnchorElement.prototype.click;
            URL.createObjectURL = (value) => { blob = value; return create(value); };
            HTMLAnchorElement.prototype.click = function () {};
            try { document.getElementById("download-profile").click(); }
            finally { URL.createObjectURL = create; HTMLAnchorElement.prototype.click = click; }
            assert(blob && blob.type === "application/json", "Criar relatório JSON descarregável");
            const profile = JSON.parse(await blob.text());
            assert(profile.summary.column_count === 2 && profile.summary.duplicate_rows === 1, "Exportar estatísticas observadas");
            assert(profile.source.kind === "zenodo" && profile.file.sha256.length === 64, "Exportar origem e hash do ficheiro");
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
