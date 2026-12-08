# Avaliação: v3-comparacoes

| campo | valor |
|---|---|
| data | 2026-12-08 |
| commit | d33c2a3 |
| limiar | 0.68 |
| top_k | 8 |
| prompt_version | v6-2026-12 |
| juiz_version | juiz-v2-2026-12 |
| modelo_flash | deepseek-flash |
| modelo_juiz | deepseek-v4-pro |
| modelo_embedding | gemini-embedding-001@1536 |
| conjunto_sha256 | 6c5811cf33a581f10d55a74bfad7da000f284cce5492325cd141e8c8405ba8fd |
| itens | 52 |
| medidor | medidor-v4-2026-12 |
| conjunto_sha256_anterior | 7b733047df4ceba9607a45b3a2d28a7f6f1704ae19cb0e17ed9b77a3a775b18e |

## Recuperação (itens que devem responder)
- hit@k estrito: 24/26 (92%)
- hit@k por página: 24/26 (92%)
- posição média do primeiro acerto: 2.2

## Recusa
- recusou quando devia: 14
- recusou indevidamente: 0
- respondeu quando devia recusar: 0
- motivo certo nas recusas corretas: 14/14

## Número, citação e fidelidade
- valor certo: 26/26 (100%) (sem decisão do parser: 0, por juiz: 0)
- escala certa: 26/26
- sinal certo: 26/26
- citação correta (estrita, mesma página): 26/26 (100%)
- citação com o valor (ticker, trimestre e valor no trecho): 26/26 (100%)
- fiel aos trechos: 25/26 (96%)

## Custo e latência
- flash, média por item: US$ 0.00122 (total US$ 0.0489)
- juiz, média por item: US$ 0.00059 (total US$ 0.0235)
- latência total p50 / p95: 1017.0 ms / 1490.3 ms
- resposta em palavras, média / máximo: 16.9 / 29

## Por tipo
| tipo | itens | recusou certo | hit@k estrito | número certo |
|---|---|---|---|---|
| numero_direto | 17 | 0 | 17 | 17 |
| numero_tabela | 9 | 0 | 7 | 9 |
| recusa_empresa | 3 | 3 | 0 | 0 |
| recusa_metrica | 4 | 4 | 0 | 0 |
| recusa_opiniao | 2 | 2 | 0 | 0 |
| recusa_trimestre | 5 | 5 | 0 | 0 |

## Itens com escala_no_trecho false
nt04

## Itens que erraram
| id | o que errou | resposta |
|---|---|---|
| nd16 | afirmação sem suporte nos trechos | Os investimentos no segmento de Gás e Energias de Baixo Carbono totalizaram US$ 0,10 bilhão no 3T26 [1]; a tabela traz US$ 105 milhões [2]. |
| nt04 | trecho de origem fora dos k | A receita líquida foi R$ 8.943,6 milhões [7]; o texto traz R$ 8,9 bilhões [6]. |
| nt08 | trecho de origem fora dos k | O resultado financeiro líquido foi negativo em R$ 1.526 milhões [5]. |

## Comparativos (agregados à parte; não entram nos 40 itens)
- itens: 12 · recusados: 0
- hit@k estrito por parte: 22/22 (100%)
- hit@k por página por parte: 22/22 (100%)
- valor certo por parte: 22/22 (100%)
- citação correta por parte (estrita): 12/22 (55%)
- citação com o valor por parte: 22/22 (100%)
- ambas as partes certas: 4/10 (40%)
- conta feita: 0 de 12 respondidos
- citação da variação (chunk do release): 1/4 avaliados
- parciais, lado base certo e ausência dita: 1/2 (ausência dita: 2, número fora dos trechos: 0)
- fiel aos trechos: 12/12 (100%)
- custo: flash US$ 0.0285, juiz US$ 0.0282
- latência total p50 / p95: 1230.5 ms / 1516.1 ms

| id | tipo | partes: hit estrito / página · valor · citação | conta feita | fiel |
|---|---|---|---|---|
| ct01 | comparacao_trimestre | WEGE3 2T26: sim / sim · sim · não; WEGE3 3T26: sim / sim · sim · não | não | True |
| ct02 | comparacao_trimestre | WEGE3 2T26: sim / sim · sim · não; WEGE3 3T26: sim / sim · sim · não | não | True |
| ct03 | comparacao_trimestre | MGLU3 2T26: sim / sim · sim · não; MGLU3 3T26: sim / sim · sim · não | não | True |
| ct04 | comparacao_trimestre | MGLU3 2T26: sim / sim · sim · sim; MGLU3 3T26: sim / sim · sim · sim | não | True |
| ct05 | comparacao_trimestre | PETR4 2T26: sim / sim · sim · sim; PETR4 3T26: sim / sim · sim · sim | não | True |
| ct06 | comparacao_trimestre | ITUB4 2T26: sim / sim · sim · sim; ITUB4 3T26: sim / sim · sim · sim | não | True |
| ce01 | comparacao_empresa | ITUB4 2T26: sim / sim · sim · sim; WEGE3 2T26: sim / sim · sim · não | não | True |
| ce02 | comparacao_empresa | MGLU3 3T26: sim / sim · sim · sim; WEGE3 3T26: sim / sim · sim · sim | não | True |
| ce03 | comparacao_empresa | WEGE3 2T26: sim / sim · sim · não; MGLU3 2T26: sim / sim · sim · sim | não | True |
| ce04 | comparacao_empresa | ITUB4 3T26: sim / sim · sim · sim; PETR4 3T26: sim / sim · sim · não | não | True |
| cp01 | comparacao_parcial | WEGE3 2T26: sim / sim · sim · não | não | True |
| cp02 | comparacao_parcial | WEGE3 3T26: sim / sim · sim · sim | não | True |

### Comparativos que erraram
| id | o que errou | resposta |
|---|---|---|
| ct01 | WEGE3 2T26: citação não aponta para a origem; WEGE3 3T26: citação não aponta para a origem; citação da variação não é o chunk do release | WEGE3 · 2T26: receita operacional líquida R$ 10.143.555 mil [2]. WEGE3 · 3T26: receita operacional líquida R$ 10.860.809 mil [9]; variação de 7,1% em relação ao |
| ct02 | WEGE3 2T26: citação não aponta para a origem; WEGE3 3T26: citação não aponta para a origem; citação da variação não é o chunk do release | WEGE3 · 2T26: lucro líquido R$ 1.558.633 mil [2]. WEGE3 · 3T26: lucro líquido R$ 1.665.222 mil [10], variação de 6,8% vs 2T26 [10]. |
| ct03 | MGLU3 2T26: citação não aponta para a origem; MGLU3 3T26: citação não aponta para a origem | MGLU3 · 2T26: receita líquida R$ 8.898,7 milhões [2]. MGLU3 · 3T26: receita líquida R$ 8.943,6 milhões [12]. |
| ct06 | citação da variação não é o chunk do release | ITUB4 · 2T26: margem financeira gerencial R$ 33.488 milhões [5]. ITUB4 · 3T26: margem financeira gerencial R$ 34.611 milhões [14]; a variação de 3,4% em relação |
| ce01 | WEGE3 2T26: citação não aponta para a origem | ITUB4 · 2T26: lucro líquido contábil R$ 12.181 milhões [4]; resultado recorrente gerencial R$ 12.407 milhões [3]. WEGE3 · 2T26: lucro líquido R$ 1.558.633 mil [ |
| ce03 | WEGE3 2T26: citação não aponta para a origem | WEGE3 · 2T26: EBITDA R$ 2.212.631 mil [1]; MGLU3 · 2T26: EBITDA R$ 675,3 milhões [15] e EBITDA ajustado R$ 708,8 milhões [15]. |
| ce04 | PETR4 3T26: citação não aponta para a origem | Itaú: lucro líquido contábil R$ 12.164 milhões [1]; resultado recorrente gerencial R$ 12.617 milhões [1]. Petrobras: lucro atribuível aos acionistas R$ 39.750 m |
| cp01 | WEGE3 2T26: citação não aponta para a origem | WEGE3 · 2T26: receita operacional líquida R$ 10.143.555 mil [1]. NATU3 · 2T26 não está na base. |
