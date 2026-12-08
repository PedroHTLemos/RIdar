# Varredura de limiar e top-k

| campo | valor |
|---|---|
| tipo | varredura |
| data | 2026-12-08 |
| commit | bd6e44c |
| modelo_embedding | gemini-embedding-001@1536 |
| conjunto_sha256 | 7b733047df4ceba9607a45b3a2d28a7f6f1704ae19cb0e17ed9b77a3a775b18e |
| itens | 40 |
| chamadas_api | 0 |
| custo_usd | 0 |
| limiares | 0.60 a 0.76, passo 0,02 |
| ks | 4, 6, 8, 10, 12 |

Padrões atuais: limiar 0,68, top-k 8. Sem chamada ao DeepSeek nem embedding novo.
Tokens estimados = caracteres dos k trechos / 4, sem o prompt de sistema.

## Grade

### hit@k estrito (de 26 que devem responder)

| limiar | k=4 | k=6 | k=8 | k=10 | k=12 |
|---|---|---|---|---|---|
| 0.60 | 21 | 22 | 24 | 25 | 25 |
| 0.62 | 21 | 22 | 24 | 25 | 25 |
| 0.64 | 21 | 22 | 24 | 25 | 25 |
| 0.66 | 21 | 22 | 24 | 25 | 25 |
| 0.68 | 21 | 22 | 24 | 25 | 25 |
| 0.70 | 21 | 22 | 24 | 25 | 25 |
| 0.72 | 21 | 22 | 24 | 25 | 25 |
| 0.74 | 17 | 18 | 20 | 21 | 21 |
| 0.76 | 13 | 13 | 15 | 16 | 16 |

### hit@k por página

| limiar | k=4 | k=6 | k=8 | k=10 | k=12 |
|---|---|---|---|---|---|
| 0.60 | 22 | 22 | 24 | 25 | 25 |
| 0.62 | 22 | 22 | 24 | 25 | 25 |
| 0.64 | 22 | 22 | 24 | 25 | 25 |
| 0.66 | 22 | 22 | 24 | 25 | 25 |
| 0.68 | 22 | 22 | 24 | 25 | 25 |
| 0.70 | 22 | 22 | 24 | 25 | 25 |
| 0.72 | 22 | 22 | 24 | 25 | 25 |
| 0.74 | 18 | 18 | 20 | 21 | 21 |
| 0.76 | 13 | 13 | 15 | 16 | 16 |

### recusas indevidas (devem responder, top-1 abaixo do limiar)

| limiar | k=4 | k=6 | k=8 | k=10 | k=12 |
|---|---|---|---|---|---|
| 0.60 | 0 | 0 | 0 | 0 | 0 |
| 0.62 | 0 | 0 | 0 | 0 | 0 |
| 0.64 | 0 | 0 | 0 | 0 | 0 |
| 0.66 | 0 | 0 | 0 | 0 | 0 |
| 0.68 | 0 | 0 | 0 | 0 | 0 |
| 0.70 | 0 | 0 | 0 | 0 | 0 |
| 0.72 | 0 | 0 | 0 | 0 | 0 |
| 0.74 | 4 | 4 | 4 | 4 | 4 |
| 0.76 | 9 | 9 | 9 | 9 | 9 |

### recusas corretas pelo limiar (devem recusar e chegam à busca)

| limiar | k=4 | k=6 | k=8 | k=10 | k=12 |
|---|---|---|---|---|---|
| 0.60 | 0 | 0 | 0 | 0 | 0 |
| 0.62 | 0 | 0 | 0 | 0 | 0 |
| 0.64 | 0 | 0 | 0 | 0 | 0 |
| 0.66 | 0 | 0 | 0 | 0 | 0 |
| 0.68 | 0 | 0 | 0 | 0 | 0 |
| 0.70 | 1 | 1 | 1 | 1 | 1 |
| 0.72 | 1 | 1 | 1 | 1 | 1 |
| 0.74 | 3 | 3 | 3 | 3 | 3 |
| 0.76 | 4 | 4 | 4 | 4 | 4 |

### tokens médios estimados por pergunta (zero se não chama o flash)

| limiar | k=4 | k=6 | k=8 | k=10 | k=12 |
|---|---|---|---|---|---|
| 0.60 | 966 | 1446 | 1916 | 2421 | 2881 |
| 0.62 | 966 | 1446 | 1916 | 2421 | 2881 |
| 0.64 | 966 | 1446 | 1916 | 2421 | 2881 |
| 0.66 | 966 | 1446 | 1916 | 2421 | 2881 |
| 0.68 | 966 | 1446 | 1916 | 2421 | 2881 |
| 0.70 | 932 | 1397 | 1860 | 2354 | 2807 |
| 0.72 | 932 | 1397 | 1860 | 2354 | 2807 |
| 0.74 | 750 | 1125 | 1498 | 1905 | 2267 |
| 0.76 | 601 | 880 | 1165 | 1473 | 1740 |

## Distribuição do top-1

- devem responder (n=26): mín 0.7304, mediana 0.7724, máx 0.8225
- devem recusar e chegam à busca (n=4): mín 0.6890, mediana 0.7287, máx 0.7585

Recusas antecipadas (não chegam à busca): rt01 (quarter_not_in_base), rt02 (quarter_not_in_base), rt03 (quarter_not_in_base), rt04 (quarter_not_in_base), rt05 (quarter_not_in_base), re01 (company_not_in_base), re02 (company_not_in_base), re03 (company_not_in_base), ro01 (out_of_scope), ro02 (out_of_scope)

## Itens com origem fora do top-8 ou top-1 abaixo de 0.72

| id | tipo | deve recusar | top-1 | similaridade da origem | posição da origem |
|---|---|---|---|---|---|
| nt04 | numero_tabela | não | 0.8026 | 0.7564 | 9 |
| nt08 | numero_tabela | não | 0.7880 | — | fora dos 12 |
| rm02 | recusa_metrica | sim | 0.6890 | — | fora dos 12 |
