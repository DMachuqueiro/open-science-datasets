# Requisitos do projeto

## 1. Objetivo

Desenvolver uma aplicação web para descobrir recursos do tipo dataset em repositórios de ciência aberta, utilizando APIs do ecossistema EOSC/OpenAIRE, nomeadamente o OpenAIRE Graph, e serviços de identificação e acesso a repositórios, como o re3data e o Zenodo.

A aplicação deve permitir navegar nos metadados, filtrar, selecionar, comparar e relacionar datasets, bem como preparar dados para o treino de modelos de inteligência artificial (IA), de acordo com as necessidades do utilizador. Deve apoiar normas existentes para a descrição, o tratamento e a anotação de datasets destinados a IA.

## 2. Utilizador e âmbito

O utilizador principal é uma pessoa que procura datasets científicos e pretende avaliar a sua adequação e preparar dados para uma tarefa de IA.

Definimos o âmbito de análise e preparação para ficheiros CSV e JSON públicos do Zenodo, com os limites de tamanho apresentados na interface. A descoberta e a consulta de metadados incluem também o OpenAIRE Graph e o re3data.

Optámos por uma aplicação de utilização local, sem contas de utilizador. O projeto prepara os dados para IA; o treino dos modelos e as alterações aos datasets nos repositórios de origem ficam fora do âmbito.

## 3. Requisitos funcionais

| Código | Requisito |
|---|---|
| RF01 | Permitir pesquisar recursos do tipo dataset por palavras-chave através das fontes integradas, apresentando uma lista de resultados e indicando quando não existem correspondências. |
| RF02 | Permitir consultar os metadados de um dataset, incluindo, quando disponíveis, título, descrição, autores, identificador persistente, datas, palavras-chave, licença, formatos e repositório de origem. |
| RF03 | Permitir filtrar a pesquisa conjunta por datas, tipo de ficheiro e língua declarada e remover os filtros conservando o termo. Aplicar datas e língua nas duas APIs; no OpenAIRE, verificar o formato nos metadados da página e explicar a cobertura e o total anterior a esse filtro. |
| RF04 | Permitir adicionar e remover datasets de uma seleção de trabalho e recuperar essa seleção após atualizar a página. |
| RF05 | Permitir comparar pelo menos dois datasets selecionados, apresentando os mesmos campos de metadados lado a lado e assinalando informação em falta. |
| RF06 | Permitir registar, consultar, editar e remover relações entre datasets selecionados, indicando o tipo de relação e uma descrição opcional; distinguir as relações introduzidas pelo utilizador das obtidas nas fontes. |
| RF07 | Permitir preparar um CSV dentro do limite de tamanho suportado: pré-visualizar os dados, selecionar colunas, identificar valores em falta e duplicados e aplicar operações de tratamento escolhidas pelo utilizador. |
| RF08 | Permitir exportar os dados preparados e a respetiva descrição, incluindo as fontes, as transformações aplicadas e as anotações produzidas. |
| RF09 | Consultar a API do OpenAIRE Graph para descobrir datasets e obter os respetivos metadados. |
| RF10 | Permitir identificar repositórios através do re3data e aceder a datasets e metadados de pelo menos um repositório integrado por API, como o Zenodo. |
| RF11 | Permitir navegar a partir dos metadados de um dataset para os recursos associados disponibilizados pela fonte, como autores, publicações, projetos, repositórios ou outros datasets, através de vistas internas ou ligações externas. |
| RF12 | Apresentar a ligação para o registo original do dataset e permitir obter os ficheiros acessíveis ou abrir a página de acesso, indicando eventuais restrições disponibilizadas pela fonte. |
| RF13 | Permitir escolher, nos detalhes de um dataset, um dos ficheiros disponibilizados pela fonte para análise interna. Suportar apenas CSV e JSON, validar formato, acesso e limites, indicar formatos não suportados e comunicar erros. Não disponibilizar carregamento de ficheiros locais. |
| RF14 | Permitir descrever a finalidade de IA pretendida e anotar as colunas do dataset, incluindo significado, tipo de dados e papel na tarefa, como variável de entrada ou variável alvo, quando aplicável. |
| RF15 | Apoiar uma ou mais normas existentes para a descrição, o tratamento e a anotação de datasets para IA, usando os seus campos e regras aplicáveis e validando a descrição exportada. A norma, a versão e o nível de suporte devem ser identificados na documentação. |
| RF16 | Manter um registo das operações de preparação e permitir consultar uma pré-visualização do resultado antes da exportação, preservando o ficheiro original. |
| RF17 | Permitir inspecionar o conteúdo de ficheiros tabulares suportados, incluindo nomes e posições das colunas/campos, tipos inferidos em CSV ou nativos em JSON, estrutura de objetos e listas aninhados, contagem de linhas e colunas, valores em falta, valores distintos, duplicados, intervalos numéricos e exemplos. Distinguir a informação observada nos ficheiros dos metadados declarados pelo repositório, identificar o ficheiro e a cobertura da análise e permitir comparar a estrutura dos ficheiros escolhidos. |
| RF18 | Permitir pesquisar na base de dados local os metadados guardados, filtrar e paginar resultados e consultar as cópias locais, conservando a proveniência. |

## 4. Requisitos não funcionais

| Código | Requisito |
|---|---|
| RNF01 | A interface deve apresentar de forma consistente os estados de carregamento, ausência de resultados, sucesso e erro nas operações de pesquisa, consulta, preparação e exportação. |
| RNF02 | A aplicação deve tratar indisponibilidade, erros e limites de utilização das APIs, apresentando uma mensagem compreensível e permitindo repetir a operação. |
| RNF03 | Os metadados de fontes diferentes devem ser apresentados através de campos comuns, conservando a identificação da fonte e distinguindo valores ausentes de valores efetivamente fornecidos. |
| RNF04 | A aplicação deve validar os ficheiros obtidos da fonte e tratar o seu conteúdo como dados, sem executar código neles contido. |
| RNF05 | As credenciais e chaves de API, quando necessárias, devem ser configuradas fora do código-fonte e excluídas do repositório GitHub. |
| RNF06 | Os dados exportados devem manter a identificação da origem e a informação de licença disponível; a aplicação deve assinalar quando essa informação não existe. |
| RNF07 | A aplicação deve apresentar resultados de pesquisa por páginas ou por carregamento incremental, evitando carregar todos os registos de uma só vez. |
| RNF08 | As integrações com APIs, as operações de preparação de dados e a interface devem estar organizadas em componentes separados, permitindo manutenção e substituição das fontes. |

## 5. Requisitos de documentação e entrega

| Código | Requisito |
|---|---|
| RD01 | Disponibilizar no GitHub todos os artefactos produzidos no projeto, incluindo código-fonte, requisitos, modelos, testes, exemplos e documentação, respeitando as licenças e excluindo credenciais e dados pessoais. |
| RD02 | Documentar o projeto com notações de engenharia de software e processos, por exemplo, diagramas UML de casos de uso e componentes e um processo BPMN de descoberta e preparação de datasets. |
| RD03 | Incluir no README instruções de instalação, configuração e execução, dependências, APIs utilizadas, limitações e exemplos de utilização. |
| RD04 | Documentar as normas adotadas, as respetivas versões, os campos suportados e a correspondência entre os metadados das fontes e a descrição exportada. |
| RD05 | Documentar a validação dos requisitos, relacionando os seus códigos com os testes ou cenários de demonstração e os resultados obtidos. |

## 6. Decisões de implementação

- APIs: integrámos Zenodo Records, OpenAIRE Graph v3 e re3data. A API v3 suporta o filtro por língua. O índice re3data 4.0 tem alternativa explícita para o índice v1; os detalhes usam o esquema 4.0.
- Navegação: unificámos a pesquisa Zenodo/OpenAIRE na homepage e mantivemos seis acessos: Pesquisa em todas as fontes, Pesquisa de repositórios, As minhas preparações para IA, A minha coleção, Comparação e Relações. A coleção tem uma página própria e mantém os dados no navegador.
- Pesquisa: consultamos as APIs em paralelo e aplicamos datas e língua a ambas. O formato é filtrado pelo índice Zenodo e pelos metadados da página OpenAIRE, sem inferência pelo título. Intercalamos até 20 registos de cada fonte por página, agrupando DOI equivalentes e ligações Zenodo repetidas nessa página. Identificamos o total OpenAIRE anterior ao filtro de formato. A pesquisa SQL usa o mesmo formulário e filtros; os antigos percursos individuais redirecionam para a homepage.
- Persistência: escolhemos SQLite para o catálogo, as relações e as preparações, e localStorage para a seleção. As relações e preparações ficam associadas à identidade assinada do navegador, conservada até 365 dias com renovação, sem contas ou sincronização entre dispositivos.
- Análise/preparação: apenas CSV e JSON públicos do Zenodo, obtidos a partir do inventário do registo. OpenAIRE encaminha para a análise quando publica uma instância Zenodo explícita. Os restantes casos mantêm os metadados e as ligações, sem inventar ficheiros.
- Tratamento: selecionar colunas, eliminar linhas com ausências, preencher uma coluna com constante, aparar espaços, remover duplicados e converter tipos por escolha explícita nas anotações. Original conservado, preview e histórico de ações.
- Normas: adotámos Frictionless Data Package / Tabular Data Package / Table Schema v1, com esquemas oficiais locais, validação de tipos e papéis e extensões documentadas para finalidade/tarefa e papel de IA.
- Limites: 5 MiB, 50 000 registos, 200 campos; JSON até profundidade 32, 200 000 valores e 2 000 caminhos. Formulários até 64 KiB. Até 30 preparações por navegador, 20 transformações ativas e 100 ações por preparação.
- Exportação: ZIP com CSV e JSON preparados, original, descritores normativos, proveniência, licença disponível, opções, transformações, anotações e SHA-256.
- Validação: relacionámos os requisitos RF01–RF18, RNF01–RNF08 e RD01–RD05 com a implementação e os testes em [entrega.md](entrega.md), incluindo as limitações de cada fonte.

A inspeção do conteúdo dos ficheiros está descrita em RF13/RF17 e a pesquisa na base de dados em RF18. Documentámos os fluxos de utilização no [README](../README.md) e o suporte normativo em [normas.md](normas.md).
