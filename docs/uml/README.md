# Modelos do projeto

Modelámos os casos de uso, os componentes e o processo de descoberta e preparação para documentar a organização do projeto. Incluímos os ficheiros editáveis no repositório, junto do código.

| Modelo | Artefacto | Como abrir |
|---|---|---|
| UML de casos de uso | [casos-de-uso.drawio](casos-de-uso.drawio) | diagrams.net / draw.io Desktop: File → Open from → Device |
| UML de componentes | [componentes.puml](componentes.puml) | PlantUML ou extensão PlantUML do editor |
| Processo BPMN 2.0 | [descoberta-preparacao.bpmn](descoberta-preparacao.bpmn) | Camunda Modeler ou outro editor BPMN compatível |

O diagrama de casos de uso apresenta o ator Utilizador e os casos de uso RF01–RF08, RF17 e RF18. RF09/RF10 são realizados pelos adaptadores que suportam a descoberta. RF13/RF14/RF15/RF16 detalham análise, anotação, normas e histórico da preparação/exportação.

No diagrama de componentes, separámos a interface, as rotas, os adaptadores, o modelo comum, o transporte, a análise, a preparação, a persistência SQLite e os esquemas normativos. As relações e preparações pertencem à identidade do navegador; o catálogo de metadados públicos é comum à instalação. Guardamos a seleção em localStorage.

O processo BPMN inclui eventos de início/fim, tarefas de utilizador e serviço, decisões exclusivas e fluxos de sequência. Representa pesquisa, consulta das fontes, seleção/comparação/relações, escolha do ficheiro, verificação do âmbito, download limitado, análise, preparação, anotações, validação e exportação. O ramo de formato/acesso não suportado informa o utilizador. O ramo de validação inválida regressa às anotações/tratamentos. O modelo é descritivo, com `isExecutable=false`.

## Vista rápida dos componentes

```mermaid
flowchart LR
    UI[Interface Jinja / JavaScript / CSS] --> F[Rotas Flask]
    F --> U[Pesquisa conjunta em paralelo]
    U --> A[Adaptadores Zenodo / OpenAIRE / re3data]
    A --> E[APIs externas]
    F --> S[SQLite e sessão]
    F --> D[Download validado]
    D --> Z[Ficheiros públicos Zenodo]
    F --> P[Análise CSV / JSON]
    F --> T[Preparação e anotações]
    T --> P
    T --> N[Validação Frictionless v1]
    T --> ZIP[ZIP: dados, original e descrição]
```

Esta vista Mermaid é um resumo de navegação; o ficheiro PlantUML contém o modelo UML de componentes. O BPMN é fornecido em XML com o respetivo diagrama BPMN DI. As anotações e o histórico não alteram os ficheiros originais nas fontes. Não há entrada de ficheiros locais.

A navegação principal inclui Pesquisa em todas as fontes, Pesquisa de repositórios, As minhas preparações para IA, A minha coleção, Comparação e Relações. A homepage consulta Zenodo e OpenAIRE em paralelo, agrupa duplicados da mesma página e apresenta falhas por fonte. Datas e língua são aplicadas nas APIs; o formato OpenAIRE é verificado nos metadados da página, com cobertura identificada. O catálogo SQL aparece nos resultados como Metadados já guardados.

A [matriz de entrega](../entrega.md) identifica a evidência de cada requisito.
