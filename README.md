# Radar de Ofertas

Radar de Ofertas é um monitor local de anúncios no mercado brasileiro. Hoje, acompanha grupos e canais acessíveis pela conta do Telegram, identifica ofertas de um conjunto definido de produtos e envia alertas para Mensagens Salvas.

O projeto identifica anúncios publicados nas conversas monitoradas. Não consulta lojas nem confirma disponibilidade, validade de cupons ou preços atuais.

## Produtos monitorados atualmente

- **Marvel's Wolverine** e **Ghost of Yōtei**, jogos para PlayStation 5 (PS5).
- **Controles Sony DualSense para PS5**, incluindo cores e edições especiais.

Esses filtros são os produtos implementados hoje. O projeto não oferece cadastro genérico de qualquer produto: a configuração de jogos depende de regras comuns de correspondência e de filtros para distinguir jogos de acessórios. A identificação de DualSense usa lógica específica no código.

## Fonte e funcionamento

A única fonte atualmente suportada é o Telegram. O monitor recupera mensagens do histórico dentro da janela configurada e acompanha novas mensagens em tempo real nos grupos e canais acessíveis pela conta. Conversas privadas individuais e Mensagens Salvas não são usadas como fontes.

Filtros locais procuram os produtos monitorados. O programa extrai preços quando consegue interpretá-los com segurança, grava alertas e estado de envio em SQLite e envia os alertas para Mensagens Salvas. A deduplicação usa a chave **chat, mensagem e identificador do produto/jogo**; portanto, não é deduplicação global entre produtos ou categorias.

Para jogos, anúncios sem preço também podem gerar alerta, conforme `alert_without_price`. Para DualSense, o monitor exige preço identificável sem ambiguidade e abaixo do limite configurado. Anúncios com vários preços ou valores associados a frete, cupom, desconto e parcelamento podem ser descartados quando não é possível atribuir um preço ao produto.

## Limites da configuração

`config.json` permite ajustar a lista de jogos e os termos usados pelos filtros. Cada item de `games` precisa ter `id`, `name` e `term` não vazios e únicos; `aliases` e `context` também precisam ser listas não vazias de textos. Um jogo corresponde quando encontra um alias ou quando encontra `term` junto com um termo de `context`. Regras compartilhadas ainda filtram anúncios que parecem vender acessórios em vez do jogo.

As opções `alert_without_price` e `max_message_chars` são obrigatórias. A primeira deve ser booleana; a segunda aceita inteiro de `1` a `3000` caracteres. O exemplo usa `true` e `700`. `scan_history_on_start`, se presente, é validado como booleano, mas não altera o fluxo atual: o histórico é recuperado na inicialização.

Os critérios de DualSense não são configuráveis por `config.json`: o código procura termos de controle/DualSense, exclui DualSense Edge, marcas de terceiros, produtos usados ou danificados e acessórios avulsos, e recusa preços ambíguos. O limite de preço vem de `DUALSENSE_MAX_PRICE`.

## Instalação

Requer Python 3.11 ou superior. No Linux, crie o ambiente virtual e instale dependências sem precisar ativá-lo:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
cp config.example.json config.json
```

Crie seu API ID e API hash em [my.telegram.org](https://my.telegram.org) e substitua os placeholders no `.env`. Na primeira execução, o Telethon solicitará telefone, código de acesso e, se necessário, senha de verificação em duas etapas no terminal.

```bash
.venv/bin/python main.py
```

A sessão autenticada fica em `data/telegram.session` por padrão. Encerre o monitor com `Ctrl+C`.

## Variáveis e arquivos de configuração

| Nome | Uso | Padrão ou limite |
|---|---|---|
| `TELEGRAM_API_ID` | API ID da sua conta Telegram | Obrigatório |
| `TELEGRAM_API_HASH` | API hash da sua conta Telegram | Obrigatório |
| `HISTORY_HOURS` | Janela de recuperação de histórico | `24`; maior que `0` e até `8760` horas |
| `DUALSENSE_MAX_PRICE` | Limite de preço para alertas de DualSense | `350`; valor positivo, alerta exige preço menor que o limite |
| `TELEGRAM_SESSION_PATH` | Caminho-base opcional da sessão Telethon | `data/telegram`; o Telethon acrescenta `.session` |
| `config.json` | Jogos, aliases, contexto e opções de alerta | Copie de `config.example.json` |

`HISTORY_HOURS` e `DUALSENSE_MAX_PRICE` são lidos do `.env`. Edite `config.json` para ajustar termos dos jogos existentes ou adicionar outros jogos compatíveis com os mesmos filtros. Isso não adiciona suporte genérico a produtos nem a novas fontes.

## Segurança e privacidade

Nunca publique ou compartilhe `.env`, `config.json`, arquivos de sessão do Telethon ou o banco `data/monitor.db`. O arquivo de sessão contém autenticação da conta; o banco pode conter mensagens usadas em alertas, identificadores de chats e estado de envio. Esses arquivos são ignorados pelo Git. Mantenha `.env.example` apenas com placeholders e valores não sensíveis.

## Testes

Execute os testes locais com:

```bash
.venv/bin/python -m pytest -q
```

Os testes usam clientes simulados e banco temporário; não precisam autenticar no Telegram nem enviar alertas reais.

## Estrutura

```text
main.py                 configuração e inicialização
monitor/
  telegram_client.py    listener, recuperação e processamento de mensagens
  matcher.py            correspondência de jogos
  product_filter.py     distinção entre jogos e acessórios
  dualsense.py          identificação de DualSense e validação de preço
  price_parser.py       extração de preços
  formatting.py         links e formatação dos alertas
  notifier.py           envio e repetição de alertas pendentes
  storage.py            deduplicação e persistência SQLite
  config.py             validação de config.json
tests/                  testes locais com clientes simulados
data/                   sessão Telegram e banco SQLite locais
```

## Stack

Python, Telethon, SQLite, python-dotenv e pytest.

## Possibilidades futuras

Novas categorias de produtos e fontes externas podem ser exploradas no futuro. Hoje, elas não são recursos disponíveis; Telegram e produtos listados acima definem o escopo implementado.
