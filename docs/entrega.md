# Verificação de entrega — 30 de novembro de 2026

Implementámos o fluxo definido no enunciado: descoberta no ecossistema OpenAIRE/EOSC, navegação nos metadados, filtros, seleção, comparação, relações e preparação para IA. Incluímos um catálogo pesquisável em SQL, a análise do conteúdo dos ficheiros e a exportação com normas existentes.

Definimos o âmbito dos ficheiros para **CSV e JSON remotos, sem uploads locais**. Integrámos a leitura de ficheiros com o Zenodo. O OpenAIRE fornece descoberta e metadados de várias fontes e encaminha instâncias Zenodo para análise. Usamos o re3data para identificar repositórios e consultar os seus detalhes e serviços.

## Requisitos funcionais

| Código | Resultado implementado | Evidência |
|---|---|---|
| RF01 | Pesquisa conjunta na homepage, APIs em paralelo, resultados intercalados, duplicados da página agrupados, paginação e falhas independentes | `test_discovery.py`, `test_search.py`, `check_live.py`; navegador: `federated`, `multi-source` |
| RF02 | Modelo comum, metadados disponíveis, detalhe direto e pop-up | `test_search.py`, `test_detail.py`, navegador: `add`, `direct` |
| RF03 | Datas e língua nas duas APIs; tipo de ficheiro no índice Zenodo e nos metadados da página OpenAIRE, com cobertura explícita; filtros também na pesquisa SQL | `test_filters.py`, `test_search_options.py`; navegador: `filters`, `filters-invalid`, `search-options` |
| RF04 | Seleção de ambas as fontes, persistência, remoção, limpeza, sincronização e falhas de armazenamento | Navegador: `add`, `reload`, `multi-source`, `direct`, `remove`, `empty`, `storage`, `corrupt`, `blocked` |
| RF05 | Comparação alinhada de 2–4 datasets e perfis de CSV/JSON escolhidos; comparação mista de fontes | `test_comparison.py`, `test_delivery.py`; navegador: `compare-picker`, `compare-content`, `compare-error` |
| RF06 | Criar, listar, editar e eliminar relações com tipo/descrição, distintas das relações da fonte | `test_delivery.py`; navegador: `relation-crud` |
| RF07 | Seleção de colunas, pré-visualização, tratamento de ausências/duplicados/espaços, tipos explícitos; CSV e JSON | `test_delivery.py`; navegador: `preparation-flow` |
| RF08 | ZIP com dados preparados, original, descrição, origem, licença, transformações, anotações e hashes | `test_delivery.py`, `check_live.py`; navegador: `preparation-flow` |
| RF09 | API real OpenAIRE Graph v3, filtro por língua, normalização e detalhes de datasets | `test_delivery.py`, `test_search_options.py`, `check_live.py` |
| RF10 | Índice re3data com fallback indicado, detalhes 4.0, temas/URLs; API Zenodo integrada | `test_delivery.py`, `check_live.py`, `test_search.py` |
| RF11 | Navegação por ligações de autores/recursos associados e instâncias; relação local acessível separadamente | `test_search.py`, `test_detail.py`, `test_delivery.py` |
| RF12 | Registo original, ficheiros públicos, informação de acesso e bloqueio de restrições explícitas | `test_detail.py`, `test_file_access.py` |
| RF13 | Botão Análise interna, dropdown dos ficheiros, CSV/JSON, formatos recusados e ausência de upload | `test_inspection.py`, `test_file_access.py`; navegador: `inspect-json`, `inspect-remote`, `unsupported` |
| RF14 | Finalidade, tarefa, significado, nome, tipo e papel de cada campo; validação das escolhas | `test_delivery.py`; navegador: `preparation-flow` |
| RF15 | Frictionless Data Package / Table Schema v1, JSON Schemas oficiais e validação de tipos/papéis | `preparation.py`, `schemas/`, `docs/normas.md`, `test_delivery.py` |
| RF16 | Original imutável, transformações reproduzíveis, histórico com contagens e pré-visualização, desfazer/repor | `test_delivery.py`; navegador: `preparation-flow` |
| RF17 | Conteúdo completo dentro dos limites: campos/tipos, ausências, distintos, duplicados, intervalos, exemplos e inventário JSON aninhado | `test_profiling.py`, `test_json_profiling.py`, `test_inspection.py`; navegador: `compare-content`, `inspect-json` |
| RF18 | SQLite persistente, pesquisa SQL parametrizada no mesmo formulário, secção de metadados guardados, datas/paginação e consulta local | `test_delivery.py`; navegador: `catalog-sql`; `test_discovery.py` |

## Requisitos não funcionais e artefactos

| Código | Implementação / verificação |
|---|---|
| RNF01 | Carregamento na análise/pop-up/comparação, mensagens de erro, vazios, confirmação de gravação e preview atualizado; testes de rotas e navegador. |
| RNF02 | Timeouts e erros HTTP/rate limit nas fontes; alternativa re3data explícita; falha SQLite com HTTP 503; testes de adaptadores. |
| RNF03 | `models.py`, normalização Zenodo/OpenAIRE, campos ausentes assinalados, identificação da fonte, licenças contraditórias conservadas. |
| RNF04 | Validação de formato, acesso, URL/redirecionamento, tamanho real e limites de CSV/JSON; conteúdo escapado e sem execução. |
| RNF05 | Configuração por ambiente, chave automática em `instance/`; `.gitignore` exclui bases, chaves, ambientes e caches. |
| RNF06 | DOI/URL/repositório/licença e hashes no pacote; licença ausente explícita, sem atribuição inventada. |
| RNF07 | 20 datasets por página nas APIs e SQL. re3data fornece índice sem paginação; só esse índice é carregado e fica em cache, com detalhes pedidos individualmente. |
| RNF08 | Adaptadores, persistência, análise pura, preparação, rotas e interface em módulos separados. |
| RD01 | Reunimos o código, as dependências, os exemplos sintéticos, os testes, as normas e os diagramas no repositório. Os conteúdos e as chaves locais estão excluídos do Git. |
| RD02 | Casos de uso UML (`.drawio`), componentes UML (`.puml`) e processo BPMN 2.0 (`.bpmn`), com documentação em `docs/uml/`. |
| RD03 | Documentámos no README a instalação, a configuração, os fluxos de utilização, as dependências, as APIs, os limites e os exemplos de demonstração. |
| RD04 | `docs/normas.md`: normas/versões, cobertura, mapeamento, extensões e validação. |
| RD05 | Esta matriz, testes automatizados e comandos reproduzíveis no README. |

## Resultados e limites práticos

- Executámos **181 testes Python, todos com sucesso**: pesquisa paralela, duplicados, falhas parciais, redirecionamentos, normalização, formato/língua, perfil CSV/JSON, transporte remoto, comparação, SQL, persistência, relações, sessões, CSRF, preparação e exportação.
- Testámos **25 cenários no Edge, todos com sucesso**, com APIs simuladas, base SQLite e perfil temporários. Incluímos a comunicação dos formulários com o Flask e o SQLite, o pop-up OpenAIRE, os seis separadores, a página da coleção e os filtros de formato/língua.
- Verificámos a integração com as APIs reais: Zenodo, catálogo SQL, OpenAIRE Graph, re3data, Iris CSV (150 linhas/5 colunas), preparação/anotações/exportação e JSON remoto (14 registos).
- Testámos a interface em computador e telemóvel, incluindo a deslocação das tabelas dentro do seu contentor. Corrigimos o transbordo provocado pelas etiquetas acessíveis da tabela de anotações.
- Validámos o processo BPMN 2.0 com o XSD oficial da OMG e verificámos os descritores e os hashes do exemplo exportado.
- Validámos as descrições exportadas com os esquemas oficiais locais. O suporte abrange o subconjunto produzido pela aplicação, documentado em `normas.md`; os campos de finalidade e papel de IA são extensões permitidas.

Preparámos o projeto para demonstração académica local. As consultas remotas dependem da disponibilidade e dos limites das fontes. Nos testes, o índice re3data 4.0 estava indisponível e verificámos o funcionamento da alternativa pública v1, com essa informação na interface. A análise respeita os formatos e repositórios documentados; o treino de modelos fica fora do âmbito.
