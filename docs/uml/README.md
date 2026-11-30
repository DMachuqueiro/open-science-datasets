# Diagramas UML — Open Science Datasets

Atualizámos estes modelos de acordo com a implementação atual e com os requisitos RF01–RF18.

Para consultar os diagramas, abrir **Diagramas_UML.pdf**. O PDF tem quatro páginas:

1. Casos de uso de descoberta e avaliação: pesquisa conjunta, filtros, metadados,
   coleção, comparação, relações, pesquisa SQL e repositórios.
2. Casos de uso de análise e preparação: CSV/JSON remotos, tratamentos, anotações,
   histórico, validação e exportação. A exportação inclui obrigatoriamente a validação.
3. Componentes: interface, rotas Flask, pesquisa paralela, adaptadores, modelo comum,
   transporte validado, análise, preparação, SQLite, esquemas e ZIP.
4. Persistência: tabelas reais datasets, relations e workspaces, campos, duas chaves
   estrangeiras e restrições. Usámos classes UML com o estereótipo «tabela SQLite».

Os ficheiros `.drawio` podem ser editados no diagrams.net ou draw.io Desktop.
O ficheiro de casos de uso contém dois separadores, correspondentes às duas vistas.
Os `.puml` são versões PlantUML dos mesmos modelos, com disposição automática.
A pasta `imagens/` contém PNG para consulta e SVG vetorial para impressão/ampliação.
No draw.io, as formas, os textos e os conectores são elementos editáveis individuais.

## Correspondência com a implementação

| Área | Código / modelo |
|---|---|
| Pesquisa conjunta e filtros | app.py, discovery.py, filters.py — RF01/RF03/RF09 |
| Detalhes e ligações da fonte | app.py, integrations.py, models.py, metadata.py — RF02/RF11/RF12 |
| Coleção e comparação | static/selection.js, comparison.py — RF04/RF05 |
| Relações manuais | catalog.py, storage.py — RF06 |
| Repositórios | repositories.py, integrations.py — RF10 |
| Análise interna | inspection.py, file_access.py, profiling.py, json_profiling.py — RF13/RF17 |
| Preparação, anotações e histórico | workspaces.py, preparation.py — RF07/RF14/RF16 |
| Validação e exportação | preparation.py, schemas/ — RF08/RF15 |
| Pesquisa SQL | storage.py, app.py, catalog.py — RF18 |

## Decisões representadas

- Os atores API representam serviços externos; não representam utilizadores com conta.
- A coleção fica em localStorage. As relações e preparações ficam em SQLite e usam
  uma identidade assinada do navegador, sem uma tabela de utilizadores.
- As duas associações datasets–relations representam origin e target. Uma linha de
  relations tem exatamente uma origem e um destino; um dataset pode participar em várias relações.
- workspaces não tem uma FK para datasets: a origem e as anotações estão no JSON state.
- O catálogo começa vazio e é preenchido por consultas; as preparações conservam o original.
- A comparação de conteúdos é opcional. Não se modelou uma análise obrigatória para comparar metadados.
- A análise/preparação suporta apenas CSV/JSON públicos do Zenodo. OpenAIRE encaminha
  instâncias Zenodo explícitas. Não existe upload local nem treino de modelos.
- Datas e língua declarada são filtradas nas APIs. No OpenAIRE, o formato é verificado
  nos metadados de cada página; os totais e as falhas permanecem identificados por fonte.
- As dependências do diagrama de componentes representam utilização, não a ordem temporal
  de execução nem a obrigação de todos os módulos participarem em todos os pedidos.
- O re3data usa detalhes 4.0 e pode recorrer ao índice v1 se o índice 4.0 falhar.

No repositório, mantemos também descoberta-preparacao.bpmn, um processo BPMN 2.0
descritivo, separado dos diagramas UML. O relatório é entregue à parte.
