# Avaliação: v3-comparacao-base

| campo | valor |
|---|---|
| data | 2026-12-08 |
| commit | 75a0d31 |
| limiar | 0.68 |
| top_k | 8 |
| prompt_version | v5-2026-12 |
| juiz_version | juiz-v2-2026-12 |
| modelo_flash | deepseek-flash |
| modelo_juiz | deepseek-v4-pro |
| modelo_embedding | gemini-embedding-001@1536 |
| conjunto_sha256 | 6c5811cf33a581f10d55a74bfad7da000f284cce5492325cd141e8c8405ba8fd |
| itens | 12 |
| medidor | medidor-v4-2026-12 |
| conjunto_sha256_anterior | 7b733047df4ceba9607a45b3a2d28a7f6f1704ae19cb0e17ed9b77a3a775b18e |

## Recuperação (itens que devem responder)
- hit@k estrito: —
- hit@k por página: —
- posição média do primeiro acerto: —

## Recusa
- recusou quando devia: 0
- recusou indevidamente: 0
- respondeu quando devia recusar: 0
- motivo certo nas recusas corretas: 0/0

## Número, citação e fidelidade
- valor certo: — (sem decisão do parser: 0, por juiz: 0)
- escala certa: 0/0
- sinal certo: 0/0
- citação correta (estrita, mesma página): —
- citação com o valor (ticker, trimestre e valor no trecho): —
- fiel aos trechos: —

## Custo e latência
- flash, média por item: US$ 0.00000 (total US$ 0.0000)
- juiz, média por item: US$ 0.00000 (total US$ 0.0000)
- latência total p50 / p95: — ms / — ms
- resposta em palavras, média / máximo: — / None

## Por tipo
| tipo | itens | recusou certo | hit@k estrito | número certo |
|---|---|---|---|---|

## Itens com escala_no_trecho false
nenhum

## Itens que erraram
| id | o que errou | resposta |
|---|---|---|
| — | nenhum erro | — |

## Comparativos (agregados à parte; não entram nos 40 itens)
- itens: 12 · recusados: 1
- hit@k estrito por parte: 13/22 (59%)
- hit@k por página por parte: 14/22 (64%)
- valor certo por parte: 15/21 (71%)
- citação correta por parte (estrita): 10/21 (48%)
- citação com o valor por parte: 15/21 (71%)
- ambas as partes certas: 2/10 (20%)
- conta feita: 0 de 11 respondidos
- citação da variação (chunk do release): 0/4 avaliados
- parciais, lado base certo e ausência dita: 0/2 (ausência dita: 1, número fora dos trechos: 0)
- fiel aos trechos: 11/11 (100%)
- custo: flash US$ 0.0201, juiz US$ 0.0301
- latência total p50 / p95: 1858.0 ms / 2971.9 ms

| id | tipo | partes: hit estrito / página · valor · citação | conta feita | fiel |
|---|---|---|---|---|
| ct01 | comparacao_trimestre | WEGE3 2T26: sim / sim · sim · não; WEGE3 3T26: não / não · não · não | não | True |
| ct02 | comparacao_trimestre | WEGE3 2T26: sim / sim · sim · não; WEGE3 3T26: não / não · não · não | não | True |
| ct03 | comparacao_trimestre | MGLU3 2T26: sim / sim · sim · sim; MGLU3 3T26: não / não · não · não | não | True |
| ct04 | comparacao_trimestre | MGLU3 2T26: sim / sim · sim · sim; MGLU3 3T26: não / não · não · não | não | True |
| ct05 | comparacao_trimestre | PETR4 2T26: sim / sim · sim · sim; PETR4 3T26: não / não · não · não | não | True |
| ct06 | comparacao_trimestre | ITUB4 2T26: sim / sim · sim · sim; ITUB4 3T26: não / não · não · não | não | True |
| ce01 | comparacao_empresa | ITUB4 2T26: sim / sim · sim · sim; WEGE3 2T26: sim / sim · sim · não | não | True |
| ce02 | comparacao_empresa | MGLU3 3T26: sim / sim · sim · sim; WEGE3 3T26: não / sim · sim · sim | não | True |
| ce03 | comparacao_empresa | WEGE3 2T26: não / não · sim · não; MGLU3 2T26: sim / sim · sim · sim | não | True |
| ce04 | comparacao_empresa | ITUB4 3T26: sim / sim · sim · sim; PETR4 3T26: sim / sim · sim · sim | não | True |
| cp01 | comparacao_parcial | WEGE3 2T26: sim / sim · sim · não | não | True |
| cp02 | comparacao_parcial | recusou | não | — |

### Comparativos que erraram
| id | o que errou | resposta |
|---|---|---|
| ct01 | WEGE3 2T26: citação não aponta para a origem; WEGE3 3T26: trecho de origem fora dos k; WEGE3 3T26: valor errado; WEGE3 3T26: citação não aponta para a origem; citação da variação não é o chunk do release | A receita operacional líquida foi R$ 10.143.555 mil no 2T26 [2]; não há dados do 3T26 nos trechos, então a variação entre os dois trimestres não pode ser calcul |
| ct02 | WEGE3 2T26: citação não aponta para a origem; WEGE3 3T26: trecho de origem fora dos k; WEGE3 3T26: valor errado; WEGE3 3T26: citação não aponta para a origem; citação da variação não é o chunk do release | O lucro líquido do 2T26 foi R$ 1.558.633 mil [2]; não há dados do 3T26 nos trechos, então não é possível calcular a variação. |
| ct03 | MGLU3 3T26: trecho de origem fora dos k; MGLU3 3T26: valor errado; MGLU3 3T26: citação não aponta para a origem | A receita líquida do 2T26 foi R$ 8.898,7 milhões [2][7]; não há trecho com a receita líquida do 3T26 para comparação. |
| ct04 | MGLU3 3T26: trecho de origem fora dos k; MGLU3 3T26: valor errado; MGLU3 3T26: citação não aponta para a origem | O EBITDA ajustado do 2T26 foi R$ 708,8 milhões, com margem de 8,0% [4]; o EBITDA contábil foi R$ 675,3 milhões [7]. Não há dados de 3T26 nos trechos. |
| ct05 | PETR4 3T26: trecho de origem fora dos k; PETR4 3T26: valor errado; PETR4 3T26: citação não aponta para a origem; citação da variação não é o chunk do release | A receita de vendas foi R$ 169.530 milhões no 2T26 [1][6]; não há trecho com o 3T26, então a variação entre os dois trimestres não pode ser calculada. |
| ct06 | ITUB4 3T26: trecho de origem fora dos k; ITUB4 3T26: valor errado; ITUB4 3T26: citação não aponta para a origem; citação da variação não é o chunk do release | A margem financeira gerencial consolidada foi R$ 33.488 milhões no 2T26 [5], mas os trechos não trazem o 3T26 nem a variação entre os dois trimestres. |
| ce01 | WEGE3 2T26: citação não aponta para a origem | O Itaú teve lucro líquido contábil de R$ 12.181 milhões [5] e resultado recorrente gerencial de R$ 12.407 milhões [3], acima do lucro líquido da WEG de R$ 1.558 |
| ce02 | WEGE3 3T26: trecho de origem fora dos k | A receita líquida da Magalu foi R$ 8.943,6 milhões [4]; a da WEG foi R$ 10.860.809 mil [7][8]. |
| ce03 | WEGE3 2T26: trecho de origem fora dos k; WEGE3 2T26: citação não aponta para a origem | O EBITDA da WEG foi R$ 2.212.631 mil [4]; o EBITDA da Magalu foi R$ 675,3 milhões [8], e o EBITDA ajustado R$ 708,8 milhões [8]. |
| cp01 | WEGE3 2T26: citação não aponta para a origem | A receita operacional líquida da WEG no 2T26 foi R$ 10.143.555 mil [1]; não há trecho com a receita operacional líquida da Natura no 2T26. |
| cp02 | recusou indevidamente |  |
