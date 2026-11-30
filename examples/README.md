# Exemplos de apoio à entrega

Criámos os ficheiros sintéticos `clima_a.csv`, `clima_b.csv` e `clima.json` para testar a análise e a preparação. São dados de exemplo, sem correspondência com observações científicas reais.

Em `preparacao/`, incluímos o conteúdo de um pacote que exportámos a partir de `clima_a.csv`, com as seguintes operações:

1. Remover o registo duplicado.
2. Preencher a temperatura ausente com a constante demonstrativa `13.5`.
3. Anotar finalidade de classificação, campos de entrada, campo alvo `classe` e campos de contexto.
4. Validar e exportar o pacote Frictionless v1, com original, esquema e proveniência.

Resultado: quatro registos, seis campos, códigos `001`–`004` preservados como texto. O URL `example.org` é um endereço ilustrativo reservado; não é apresentado como um registo real de um repositório. A licença permanece explicitamente desconhecida neste exemplo. As constantes e os papéis são escolhas didáticas, sem demonstrar adequação científica para treino.

Para testar o fluxo com uma fonte real, incluímos `tests/check_live.py` e o exemplo Iris descrito no README principal. A interface utiliza ficheiros dos repositórios, sem upload local.
