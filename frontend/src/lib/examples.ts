export interface ExampleQuestion {
  ticker: string;
  question: string;
}

// Consultas sugeridas no estado vazio. A resposta vem da API: nenhum valor é fixo aqui.
export const EXAMPLE_QUESTIONS: readonly ExampleQuestion[] = [
  { ticker: "WEGE3", question: "Qual a receita operacional líquida da WEG no 3T26?" },
  { ticker: "ITUB4", question: "Qual o lucro líquido do Itaú no 3T26?" },
  { ticker: "PETR4", question: "Qual a produção de óleo e gás da Petrobras no 3T26?" },
  { ticker: "MGLU3", question: "Qual a receita líquida da Magalu no 2T26?" },
  { ticker: "WEGE3", question: "Compare a receita líquida da WEG no 2T26 e no 3T26" },
];
