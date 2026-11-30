# Esquemas de normas incluídos

Incluímos cópias integrais dos JSON Schemas oficiais Frictionless Data v1 em `table-schema.json` e `data-package.json`, obtidas em 29 de novembro de 2026:

- https://specs.frictionlessdata.io/schemas/table-schema.json
- https://specs.frictionlessdata.io/schemas/data-package.json

Usamos `jsonschema.Draft4Validator` para validar os descritores localmente, sem pedidos à rede durante a exportação. Mantivemos os esquemas oficiais sem alterações. O esquema Data Package valida o descritor global; o esquema Table Schema valida separadamente os campos do recurso. Acrescentámos a validação dos tipos de todos os valores, da unicidade dos nomes e dos papéis de IA, com o âmbito documentado em [normas.md](../docs/normas.md).

Os campos adicionais `ml`, `mlRole`, `provenance` e `licenseStatus` são extensões da aplicação permitidas pelas normas; não são campos nativos Frictionless. As especificações e esquemas originais estão disponíveis no [projeto Frictionless Data](https://github.com/frictionlessdata/specs).

O projeto original distribui estes artefactos sob a [Unlicense](LICENSE.md), incluída sem alterações.
