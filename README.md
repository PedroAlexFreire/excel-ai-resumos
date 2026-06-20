# Excel AI Resumos

Uma aplicação Streamlit para criar resumos Excel sem programação. O modo simples permite gerar um **Resumo de despesas por árbitro** em cinco passos; o modo avançado permite ver os dados, editar o plano JSON e gerar planos com IA.

Todos os cálculos são feitos localmente com pandas. A IA, quando configurada, só interpreta o pedido e propõe um plano — nunca calcula os valores finais.

## Funcionalidades

- Carregamento de ficheiros `.xlsx` e `.xls`.
- Escolha da folha a resumir.
- Modo simples guiado, pensado para utilizadores finais.
- Template **Resumo de despesas por árbitro**.
- Validação clara das colunas `Árbitro`, `Rubrica` e `Valor`.
- Tolerância a espaços extra nas rubricas, por exemplo `  Kilómetros  `.
- Exportação de um novo Excel com filtros, cabeçalho formatado e larguras ajustadas.
- Modo avançado com perfil das colunas, editor JSON e geração opcional por IA.

## Instalação local

Requer Python 3.10 ou superior.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Abra o endereço indicado pelo Streamlit. Não é necessária uma chave API para utilizar o modo simples.

## Como utilizar o modo simples

1. Carregue o ficheiro Excel.
2. Escolha a folha com os pagamentos.
3. Selecione **Usar template “Resumo de despesas por árbitro”**.
4. Selecione **Gerar resumo de despesas por árbitro**.
5. Selecione **Descarregar Excel final**.

O template usa as colunas `Árbitro`, `Rubrica` e `Valor`, mesmo que estejam numa ordem diferente. Calcula:

- `Desl`: número de deslocações (`Rubrica = Kilómetros`);
- `€ desl`: valor das deslocações;
- `KMs`: `€ desl / 0.35`;
- `nºpremios` e `€ premios`: prémios de jogo;
- `refeições`;
- `€`: total geral.

Se não existirem linhas para uma destas rubricas, a app avisa e calcula as respetivas colunas a zero.

## Modo avançado e IA

O modo avançado mantém todas as opções de personalização: pré-visualização dos dados, perfil das colunas, template editável, editor JSON e pedido em linguagem natural.

Para ativar a geração de planos com IA localmente:

```powershell
$env:OPENAI_API_KEY="a-sua-chave"
streamlit run app.py
```

Pode também definir `OPENAI_MODEL` para escolher um modelo compatível.

## Publicar no Streamlit Cloud

1. Crie um repositório GitHub com estes ficheiros e envie-o para o GitHub.
2. No Streamlit Cloud, crie uma nova aplicação e escolha esse repositório e a respetiva branch.
3. Defina o ficheiro principal como `app.py`.
4. O Streamlit Cloud instala automaticamente as dependências de `requirements.txt`.
5. Faça o deploy.

O modo simples funciona imediatamente após o deploy. Para ativar a IA no modo avançado, adicione os Secrets da aplicação no Streamlit Cloud:

```toml
OPENAI_API_KEY = "a-sua-chave"
# Opcional
OPENAI_MODEL = "gpt-4.1-mini"
```

Nunca guarde a chave API no repositório ou diretamente no código.

## Testes

As dependências de produção não incluem ferramentas de teste. Para executar a suite completa:

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes cobrem validação do plano, profiler, template de árbitros, ordem variável de colunas e espaços extra nas rubricas.

## Estrutura

```text
app.py                 Interface Streamlit e ponto de entrada
requirements.txt       Dependências de produção/Streamlit Cloud
requirements-dev.txt   Dependências adicionais para testes
src/                   Leitura, perfil, plano, cálculos e exportação
templates/             Template de despesas por árbitro
tests/                 Testes automatizados
```
