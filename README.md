# Open Science Datasets

**Find, compare and prepare research datasets for machine learning.** Our team built a Flask application that searches Zenodo and OpenAIRE in parallel, looks up repositories through re3data and indexes metadata in SQLite.

A researcher can compare up to four datasets, inspect missing values and duplicate rows, then export a prepared dataset with a record of the transformations. See the [sample files](examples/) and [validation matrix](docs/entrega.md).

| Engineering task | Start here |
| --- | --- |
| Search across sources | [Discovery](discovery.py) and [integrations](integrations.py) |
| Check data quality | [CSV profiling](profiling.py) and [JSON profiling](json_profiling.py) |
| Prepare an export | [Preparation](preparation.py) and [schemas](schemas/) |

### Run the Python tests

From the repository root in an activated virtual environment, run the following commands. The suite includes 181 tests covering search, inspection, comparison and other application features.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

## Documentação em português

Desenvolvemos uma aplicação web em Flask para descobrir, selecionar, comparar, relacionar e preparar datasets científicos para inteligência artificial. Integrámos as APIs do **Zenodo**, **OpenAIRE Graph** e **re3data** e criámos um catálogo pesquisável em **SQLite**.

## Funcionalidades

Implementámos as seguintes funcionalidades:

- Pesquisa unificada no Zenodo e no OpenAIRE, consultados em paralelo na homepage, com paginação e identificação das fontes.
- Filtros de datas, tipo de ficheiro e língua declarada, com indicação das diferenças de filtragem entre as fontes, e eliminação de duplicados da mesma página por DOI ou ligação Zenodo.
- Pesquisa SQL dos metadados guardados, integrada na mesma página e com o mesmo termo e datas, incluindo acesso às cópias locais.
- Detalhes em página ou pop-up, autores, DOI, licença, acesso, ficheiros e recursos associados.
- Seleção persistente no navegador e comparação de 2 a 4 datasets, incluindo seleção mista Zenodo/OpenAIRE.
- Relações criadas pelo utilizador: criar, consultar, editar e eliminar, com tipo e descrição.
- **Análise interna** de ficheiros **CSV e JSON do próprio dataset**: dropdown dos ficheiros, formatos não suportados assinalados, colunas/campos, tipos, ausências, duplicados, exemplos e estrutura JSON aninhada.
- Preparação para IA: escolher colunas, remover linhas incompletas e duplicados, preencher ausências, aparar espaços, anotar nomes/significado/tipos/papéis e indicar finalidade/tarefa.
- Pré-visualização, histórico, desfazer transformação, repor original e guardar preparações.
- Exportação ZIP com CSV, JSON, original, proveniência e descritores **Frictionless Data Package / Table Schema v1**, validados antes da descarga.
- Descoberta de repositórios no re3data, respetivos temas, descrição e ligações.

Optámos por analisar e preparar **CSV e JSON públicos do Zenodo**, escolhidos diretamente nos ficheiros de cada dataset. Os registos OpenAIRE com ligação a uma instância Zenodo encaminham para essa análise; nos restantes casos, apresentamos os metadados e as ligações disponíveis. Não incluímos upload de ficheiros locais.

Relacionámos os requisitos com a implementação e os testes na [matriz de validação](docs/entrega.md). Em [normas e mapeamento dos campos](docs/normas.md), documentámos as versões adotadas e o respetivo suporte.

## Instalar e executar

O projeto requer **Python 3.10 ou superior**, SQLite incluído no Python e ligação à Internet para instalar as dependências e consultar as fontes. Testámos a aplicação com Python 3.14. Usámos Flask, requests e jsonschema como dependências de execução.

### Windows / PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run
```

### Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app app run
```

Abrir **http://127.0.0.1:5000/**. Para parar, usar **Ctrl+C**. O comando inicia o servidor local de desenvolvimento Flask.

Escolhemos SQLite para simplificar a instalação. A aplicação cria as tabelas na primeira utilização, sem configuração manual de SQL. A pasta `instance/`, excluída do Git, contém:

- `catalog.sqlite3`: metadados públicos consultados, relações e preparações.
- `session.key`: chave local para assinar a identidade do navegador; é criada automaticamente e conservada entre reinícios.

O catálogo começa vazio e é preenchido automaticamente com os metadados das pesquisas e dos detalhes consultados no Zenodo e no OpenAIRE. Guarda os registos consultados, em vez de uma cópia integral desses serviços.

### Configuração opcional

| Variável de ambiente | Função |
|---|---|
| `DATABASE_PATH` | Caminho de um ficheiro SQLite alternativo; o diretório deve existir e permitir escrita. |
| `SECRET_KEY` | Chave de sessão definida pelo administrador; se ausente, usa a chave local persistente. |
| `OPENAIRE_TOKEN` | Token Bearer para o OpenAIRE, caso a fonte exija autenticação ou atribua limites específicos. |

Exemplo PowerShell, antes de iniciar o servidor:

```powershell
New-Item -ItemType Directory -Force -Path .\instance | Out-Null
$env:DATABASE_PATH = Join-Path (Get-Location) "instance\catalogo.sqlite3"
```

Usamos variáveis de ambiente para manter a configuração e as credenciais fora do código. Verificámos as consultas públicas sem token. Para conservar os trabalhos ao mudar de instalação, é necessário manter a base de dados e a chave de sessão. As cópias de segurança devem ser feitas com o servidor parado.

## Como utilizar

1. Em **Pesquisa em todas as fontes**, pesquisar um tema, como `iris` ou `climate`. A homepage consulta simultaneamente o Zenodo e o OpenAIRE. Aplicar datas, tipo de ficheiro ou língua e abrir um título para consultar os detalhes em pop-up ou página.
2. Usar **Adicionar à seleção**. Consultar os datasets guardados em **A minha coleção** e abrir **Comparação** para comparar entre dois e quatro.
3. Em **Pesquisa de repositórios**, procurar repositórios no re3data e consultar as suas áreas e serviços.
4. Na página de pesquisa, expandir **Metadados já guardados** para consultar os resultados da base de dados local. Os títulos dessa secção abrem as cópias locais.
5. Em **Relações**, escolher dois datasets da coleção e registar a ligação. Os formulários permitem editar ou eliminar relações. O painel da coleção mantém também os atalhos de comparação e relações.
6. No detalhe de um dataset Zenodo, abrir **Análise interna**, escolher um CSV/JSON e usar **Analisar ficheiro**.
7. Escolher **Preparar para IA** para criar uma cópia de trabalho. Aplicar tratamentos e consultar a pré-visualização.
8. Guardar finalidade, tarefa e anotações dos campos. Para classificação/regressão, indicar um alvo e pelo menos uma entrada.
9. Usar **Validar e exportar ZIP**. Reabrir trabalhos em **As minhas preparações para IA**.

Testámos o fluxo com o registo Zenodo `1319069`, ficheiro `iris.csv`, e com o registo `15631696`, ficheiro `event_galaxies_MS250610m.json`. A disponibilidade destes ficheiros depende das fontes. No `iris_train.csv` do registo `1404173`, escolher **Sem cabeçalho**.

Incluímos em `examples/` dados sintéticos para os testes e um pacote de preparação exportado, com os respetivos descritores e proveniência.

## Pesquisa e metadados

Unificámos a pesquisa numa única página e num único formulário. Cada pedido consulta em paralelo uma página do Zenodo e uma página do OpenAIRE. Na integração Zenodo, enviamos `type=dataset`, `size=20`, `page` e o termo combinado com as datas de publicação, `filetype` e `language`, quando escolhidos. Cada API interpreta o termo segundo a sua própria sintaxe de pesquisa.

Para o OpenAIRE Graph, usamos `/graph/v3/research-products`, `type=dataset`, `search`, `page`, `pageSize=20`, `fromPublicationDate`, `toPublicationDate` e `language`. Adotámos a API v3 para suportar a filtragem por língua. Normalizamos os campos disponíveis para o mesmo modelo de dados. Mantemos as ligações às instâncias do dataset e assinalamos licenças contraditórias.

Intercalamos os resultados das duas fontes, até 40 registos por página antes da eliminação de duplicados. DOI equivalentes e ligações explícitas ao mesmo registo Zenodo são agrupados **dentro da página**, com preferência pelo registo Zenodo e indicação da outra fonte. Não associamos datasets apenas pelo título. Os totais são apresentados por fonte; não são somados como um total de datasets únicos. Há página seguinte enquanto pelo menos uma API a indicar. Uma falha de uma fonte é apresentada sem ocultar os resultados da outra.

As datas e a língua são aplicadas nas duas APIs antes da paginação. O seletor de língua inclui Português, Inglês, Espanhol, Francês, Alemão, Italiano, Neerlandês, Russo, Chinês, Japonês e Árabe; usamos códigos ISO 639-3, com equivalências para códigos de duas letras. A língua é a declarada nos metadados do dataset, sem deteção automática do conteúdo dos ficheiros. Registos sem língua conhecida ficam excluídos quando se escolhe uma língua.

O filtro **Tipo de ficheiro** aceita extensões, como `csv`, `json`, `parquet` ou `xlsx`. No Zenodo, é aplicado na API antes da paginação. No OpenAIRE, que não disponibiliza esse parâmetro, verificamos os formatos declarados nos metadados de cada página; registos sem formato conhecido ficam excluídos. A navegação continua a permitir consultar as páginas seguintes e o total OpenAIRE é identificado como anterior ao filtro de formato. Não procuramos extensões no título nem descarregamos ficheiros para filtrar. Esta diferença é explicada junto dos filtros. Remover filtros conserva o termo e reinicia a paginação; valores inválidos apresentam HTTP 400 sem consultar as APIs.

A secção **Metadados já guardados** usa a mesma pesquisa para consultar título, descrição, autores, DOI, identificador e palavras-chave na **base de dados local**. Usa SQL parametrizado, palavras combinadas com AND e os mesmos filtros de datas, formato e língua, com paginação própria de 20 registos. As cópias locais são identificadas e a sua consulta não depende de pedidos à fonte. Os metadados antigos sem língua declarada continuam acessíveis sem esse filtro e são atualizados ao voltar a consultar a fonte.

Os endereços antigos `/openaire` e `/catalog` redirecionam para a pesquisa conjunta, conservando o termo e os filtros. A navegação principal inclui **Pesquisa em todas as fontes**, **Pesquisa de repositórios**, **As minhas preparações para IA**, **A minha coleção**, **Comparação** e **Relações**. A coleção tem uma página própria em `/collection`, recuperando os datasets guardados no navegador. Em ecrãs pequenos, os seis acessos ficam num menu expansível; sem JavaScript, mantêm-se visíveis.

No re3data, consultamos o índice 4.0 e recorremos ao índice v1 se o primeiro falhar, indicando essa situação na interface. A pesquisa por nome aplica-se a esse índice, guardado em memória durante 15 minutos e apresentado em páginas de 20. Obtemos os detalhes individualmente no esquema **4.0**. Nos testes de 29 de novembro de 2026, o índice 4.0 devolveu HTTP 500 e verificámos o funcionamento da alternativa v1.

Metadados ausentes são assinalados. Descrições HTML são convertidas em texto; dados das fontes são escapados nos templates e no JavaScript. Erros de rede, timeouts, limites de pedidos e falhas da base de dados têm mensagens próprias.

## Análise interna e comparação

O botão **Análise interna** aparece nos detalhes, incluindo o pop-up. O dropdown lista todos os ficheiros disponibilizados, com formato e tamanho conhecidos. Abrir a página não descarrega conteúdos. Ficheiros não suportados são assinalados; o servidor recusa-os com HTTP 415 antes do download. ZIP, Parquet, Excel, JSON Lines, imagens e outros formatos não são analisados.

CSV: escolha de separador, codificação, cabeçalho e marcadores de ausência. Por defeito, só células vazias ou compostas por espaços contam como ausências; marcadores adicionais ignoram maiúsculas e espaços exteriores. Tipos são inferidos sem converter valores; códigos como `001` conservam-se texto. Decimais com vírgula e datas ambíguas permanecem texto. Cabeçalhos repetidos ou vazios são assinalados, sem fundir colunas. Duplicados usam os valores originais; linhas em branco são ignoradas e contadas.

JSON: tipos nativos e precisão decimal conservados. Uma lista de objetos usa a união das propriedades como campos; um objeto raiz é um único registo. Listas mistas, escalares e objetos vazios usam uma coluna sintética `valor`; lista vazia tem zero registos. Propriedades ausentes e null contam como ausência; `""`, false e 0 são valores presentes. O inventário inclui objetos/listas aninhados, caminhos, tipos, ocorrências, nulos, comprimentos e exemplos. Propriedades repetidas, JSON inválido, NaN/Infinity e Unicode inválido são recusados.

Cada perfil inclui contagens, distintos, duplicados, intervalos numéricos quando aplicáveis e pré-visualização de 10 registos. Exemplos acima de 160 caracteres são abreviados; as estatísticas usam os valores completos. O relatório JSON próprio inclui SHA-256, origem, licença e opções efetivas.

A comparação apresenta metadados de 2 a 4 datasets e os perfis dos CSV/JSON escolhidos nos registos Zenodo. Compara CSV/CSV, JSON/JSON ou CSV/JSON. Campos com nome coincidente ignoram maiúsculas e excluem campos sintéticos; essa coincidência não prova igualdade de significado ou unidades. Alterar ficheiro/opções invalida o perfil anterior. A comparação mista com OpenAIRE mantém os metadados e o acesso às instâncias, sem inventar ficheiros não publicados pelo agregador.

### Limites de leitura

- Ficheiro remoto: **5 MiB**; vista tabular: **50 000 registos e 200 campos**.
- Texto por célula JSON/CSV: **16 384 caracteres**.
- JSON: profundidade 32, até 200 000 valores e 2 000 caminhos; números com até 1 000 caracteres e expoente absoluto 10 000.
- Formulários HTTP: **64 KiB**, separados do limite do download remoto.

O download aceita apenas ficheiros públicos do registo, em URLs HTTPS de ficheiros Zenodo, sem URLs arbitrárias. Valida até três redirecionamentos, tipo de resposta e tamanho real, mesmo se o tamanho declarado estiver incorreto. Timeouts: ligação 5 segundos, leitura 10; orçamento de 20 segundos verificado entre pedidos/blocos. Não é um prazo global rigoroso para uma leitura bloqueada. Um limite excedido gera erro, sem apresentar uma análise parcial como completa.

## Preparação, anotações e exportação

Ao criar uma preparação, a aplicação volta a ler o ficheiro remoto, valida-o e conserva os bytes em SQLite. Cada trabalho guarda origem, licença, opções, operações, anotações e histórico. A análise simples não conserva uma cópia permanente do conteúdo.

As transformações são explícitas: manter colunas, remover registos com alguma ausência nas colunas ativas, preencher ausências de uma coluna com constante, aparar texto e eliminar duplicados nas colunas ativas. Duplicados respeitam os tipos anotados. Há até 20 transformações ativas e 100 ações por preparação; cada navegador pode guardar 30 preparações e eliminá-las individualmente. Desfazer remove a última transformação; repor original retira transformações e anotações dos campos e conserva o histórico e o contexto de utilização.

CSV começa como texto, salvo ausências explicitamente reconhecidas. JSON mantém valores nativos; propriedades ausentes normalizam-se para null na vista de preparação. Cabeçalhos repetidos recebem nomes de exportação únicos; a correspondência original é preservada. Tipos escolhidos pelo utilizador são validados sobre todos os valores. Alterações incompatíveis não são guardadas.

O ZIP contém `data.csv`, `data.json`, `original.csv/json`, `datapackage.json`, `table-schema.json`, `provenance.json` e instruções. A descrição inclui fontes, licença, campos, finalidade/papéis de IA, histórico e hashes. Um marcador de ausência sem colisões mantém a distinção entre texto vazio e null no CSV. Textos são preservados, incluindo os que uma folha de cálculo possa interpretar como fórmulas; importar o CSV como texto ou usar o JSON.

Adotámos as normas e regras de validação descritas em [docs/normas.md](docs/normas.md). Deixámos o significado das colunas, as unidades e a finalidade de treino a cargo do utilizador, em vez de os inferir automaticamente.

## Persistência e identidade do navegador

Guardamos a seleção em `localStorage`, na chave `open-science-datasets.selection.v1`, apenas com fonte, identificador, título e DOI. A seleção persiste até ser limpa pelo utilizador/navegador, sincroniza separadores da mesma origem e comunica falhas de leitura/escrita. Os conteúdos dos ficheiros e as anotações ficam fora deste armazenamento.

Relações e preparações ficam no SQLite, separadas por uma identidade aleatória num cookie assinado, HttpOnly e SameSite=Lax, conservado por até 365 dias com renovação. A mesma identidade permite recuperar os trabalhos após reiniciar a aplicação ou o navegador. Limpar cookies, mudar de origem/perfil ou mudar a chave perde o acesso a essa identidade; não existe recuperação por conta ou sincronização entre dispositivos. O catálogo de metadados públicos é comum à instalação. Eliminar uma preparação remove a linha e a cópia lógica do ficheiro; cópias de segurança SQLite são geridas pelo responsável da instalação.

Protegemos os formulários que alteram dados persistentes com um token CSRF. Os pedidos de inspeção são apenas de leitura. As respostas de análise e preparação usam `Cache-Control: no-store`. Definimos o âmbito do projeto para utilização local académica, sem contas de utilizador ou serviço público de produção.

As preparações verificam a versão do formulário antes de guardar, para impedir que um separador antigo sobrescreva alterações de outro separador.

## Testar

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tests/check_browser.py
```

O segundo comando requer Edge ou Chrome e procura o executável automaticamente. O argumento opcional `--browser` permite indicar outro executável instalado. Nos testes de interface, usamos respostas de API simuladas, SQLite e um perfil de navegador temporários. Os cenários cobrem pesquisa, seleção, filtros, detalhe/pop-up, comparação, CSV/JSON remotos, formatos recusados, catálogo SQL, relações e preparação/exportação.

Para verificar a integração com as APIs **reais**, incluímos um teste que requer Internet e usa SQLite temporário:

```powershell
.\.venv\Scripts\python.exe tests/check_live.py
```

Na validação de 30 de novembro de 2026, executámos **181 testes Python** e **25 cenários no navegador**, todos com sucesso. Verificámos também a pesquisa conjunta nas APIs reais com filtros, o re3data, a análise do Iris CSV (150 × 5), a preparação/anotação/exportação e a análise JSON (14 registos). Testámos a interface em computador, tablet e telemóvel, incluindo os seis acessos do menu, a coleção, os filtros e a deslocação das tabelas largas dentro dos painéis. Os cenários de navegador usam uma sessão DevTools persistente para evitar reinícios do Edge entre testes.

## Arquitetura e artefactos

Organizámos o projeto nos seguintes componentes:

| Componente | Responsabilidade |
|---|---|
| `app.py` | Inicialização Flask, pesquisa/detalhe Zenodo e erros comuns |
| `discovery.py` | Pesquisa paralela, combinação de resultados, duplicados e falhas por fonte |
| `zenodo.py`, `sources.py`, `repositories.py` | Adaptadores Zenodo, OpenAIRE Graph e re3data |
| `models.py`, `metadata.py`, `filters.py` | Modelo comum, normalização e filtros |
| `storage.py`, `catalog.py` | SQLite, pesquisa SQL, identidade, CSRF e relações |
| `comparison.py`, `inspection.py`, `file_access.py` | Comparação, coordenação da análise e transporte limitado |
| `profiling.py`, `json_profiling.py` | Análise do conteúdo, sem acesso à rede |
| `preparation.py`, `workspaces.py` | Transformações, validação normativa, exportação e persistência |
| `templates/`, `static/` | Interface Jinja/JavaScript/CSS, sem bibliotecas de UI externas |
| `schemas/` | Cópias locais dos JSON Schemas oficiais |
| `docs/` | Requisitos, normas, matriz de entrega, UML e BPMN |
| `tests/`, `examples/` | Testes automatizados, verificação real e exemplos sintéticos |

[Diagramas UML e processo BPMN](docs/uml/README.md). As integrações externas são de leitura; não são publicados ou alterados registos nas fontes. Os ficheiros originais não são modificados.

Documentação oficial das APIs: [Zenodo](https://developers.zenodo.org/#records), [pesquisa Zenodo](https://help.zenodo.org/guides/search/), [OpenAIRE Graph v3](https://graph.openaire.eu/docs/next/apis/graph-api/research-products/filtering/), [re3data](https://www.re3data.org/api/doc/). As consultas remotas dependem da disponibilidade e dos limites desses serviços.
