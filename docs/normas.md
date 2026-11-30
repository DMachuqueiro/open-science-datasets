# Normas de descrição e anotação

Adotámos **Frictionless Data Package v1**, **Tabular Data Package v1** e **Table Schema v1** para descrever e validar os dados preparados. Escolhemos CSV UTF-8 como recurso normativo do pacote e incluímos também JSON com os valores lógicos, o ficheiro original e a proveniência.

Referências oficiais consultadas em 29 de novembro de 2026:

- [Data Package](https://specs.frictionlessdata.io/data-package/)
- [Tabular Data Package](https://specs.frictionlessdata.io/tabular-data-package/)
- [Table Schema](https://specs.frictionlessdata.io/table-schema/)

## Campos e correspondências

| Informação na aplicação / fonte | Exportação |
|---|---|
| Título do dataset | `datapackage.title` e `sources[].title` |
| URL do registo original | `sources[].path`, `provenance.source.record_url` |
| Repositório, identificador e DOI | `provenance.source` |
| Licença disponibilizada | `licenses[].name`, `licenses[].path` quando disponíveis; cópia completa em `provenance.source.license` |
| Licença ausente | `licenseStatus: unknown`, `license: null` na proveniência; não é atribuída uma licença nova |
| Ficheiro preparado | `resources[].path: data.csv`, `format`, `encoding`, `profile` |
| Nomes, significado e tipos dos campos | `resources[].schema.fields[]` e `table-schema.json`: `name`, `description`, `type` |
| Valores em falta | `schema.missingValues`: marcador que não colide com textos existentes |
| Finalidade e tarefa de IA | Extensão `ml.purpose`, `ml.task`, `ml.annotationVersion: 1` |
| Entrada, alvo ou contexto | Extensão de campo `mlRole: input / target / ignore` |
| Origem de cada coluna, incluindo nomes repetidos | `provenance.fieldMapping`, identificadores por posição e nomes originais |
| Opções de leitura, operações ativas e histórico | `provenance.readingOptions`, `operations`, `history` |
| Integridade | SHA-256 do original e do CSV preparado |

Definimos os papéis e o contexto de IA como **extensões da aplicação**, através do mecanismo de extensão das normas. O campo `mlRole` é uma dessas extensões e não pertence ao vocabulário nativo Frictionless. Os campos de contexto continuam no pacote para documentação e devem ser excluídos das variáveis usadas no treino.

## Tipos e validação

Tipos suportados: `string`, `integer`, `number`, `boolean`, `date`, `datetime`, `object`, `array`, `any`. CSV começa como texto para conservar códigos e zeros iniciais. JSON conserva tipos nativos, objetos, listas e precisão decimal; misturas e campos sem valores usam `any`. O utilizador pode escolher outro tipo nas anotações. A conversão é explícita, valida todas as células e é registada no histórico; uma incompatibilidade impede guardar a alteração. Datas exigem `AAAA-MM-DD`; datas/hora exigem um fuso e são normalizadas para UTC. Booleanos aceitam `true` e `false`, sem confundir booleanos e inteiros JSON.

Implementámos a validação do descritor global e do esquema de campos com as cópias oficiais dos JSON Schemas incluídas em `schemas/`. Verificamos também nomes únicos, valores compatíveis com os tipos, finalidade preenchida, pelo menos uma entrada e no máximo um alvo. Classificação e regressão exigem um alvo. O ZIP só é produzido depois de a validação passar. Nos testes, cobrimos descritores inválidos, conversões incompatíveis, papéis e pacotes válidos.

No CSV, null é representado pelo marcador declarado em `missingValues`; texto vazio JSON mantém-se texto vazio. Objetos e listas são escritos como JSON dentro de células CSV. `data.json` mantém os valores lógicos e permite distinguir tipos sem interpretação do CSV. Os perfis da análise interna (`report_version: 2`) são relatórios próprios e mantêm-se separados dos descritores normativos.

Limitámos o suporte à **exportação e validação do subconjunto produzido pela aplicação**. A importação de pacotes arbitrários, a validação de todas as restrições opcionais Table Schema, o treino de modelos e a inferência automática de significado ficam fora do âmbito. A validação estrutural não certifica a adequação científica dos dados para IA.
