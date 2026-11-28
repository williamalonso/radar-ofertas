# Monitor de Ofertas PS5

Monitor local de mensagens do Telegram que identifica possíveis ofertas de Marvel's Wolverine, Ghost of Yōtei e controles Sony DualSense para PS5 e envia alertas para Mensagens Salvas.

Ao iniciar, recupera mensagens recentes dos grupos e canais acessíveis pela conta. Depois, continua acompanhando mensagens novas em tempo real. Não consulta lojas nem confirma disponibilidade de ofertas.

## Como funciona

- **Histórico e tempo real:** consulta mensagens dentro da janela configurada e mantém o listener ativo durante a recuperação. Mensagens recebidas nesse intervalo não geram alertas duplicados.
- **Categorias:** mantém filtros existentes de Marvel's Wolverine e Ghost of Yōtei. Também reconhece controles DualSense padrão, cores e edições especiais, incluindo Wolverine.
- **Preço do DualSense:** envia alerta somente com preço confiável inferior ao limite configurado. Exclui DualSense Edge, controles de terceiros, usados, recondicionados, defeituosos e acessórios avulsos.
- **Alertas:** envia categoria, produto, preço mencionado, grupo, data e links para Mensagens Salvas. Cada alerta indica se veio do histórico ou do monitoramento em tempo real.
- **Deduplicação:** usa o SQLite existente e a chave chat, mensagem e jogo. Dados anteriores são preservados.
- **Limites e falhas:** consulta um grupo por vez, respeita `FloodWait` e registra falhas por grupo antes de continuar.
- **Privacidade:** não consulta conversas privadas individuais nem Mensagens Salvas. Proteja `.env`, sessão do Telegram e `data/monitor.db`.

## Desenvolvimento

Requer Python 3.11 ou superior.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp config.example.json config.json
```

Crie API ID e API hash em [my.telegram.org](https://my.telegram.org) e substitua os placeholders no `.env`. Nunca publique nem compartilhe `.env`, credenciais ou arquivos de sessão do Telegram: sessão autenticada permite acesso à conta. Inicie o monitor:

```bash
.venv/bin/python main.py
```

Na primeira execução, informe telefone, código de acesso e, se solicitada, senha de verificação em duas etapas no terminal. A sessão fica em `data/telegram.session` por padrão. Pare com `Ctrl+C`.

### Configuração

| Variável ou arquivo | Para que serve |
|---|---|
| `TELEGRAM_API_ID` | Credencial da API do Telegram |
| `TELEGRAM_API_HASH` | Credencial da API do Telegram |
| `HISTORY_HOURS` | Janela de recuperação em horas; padrão `24`, máximo `8760` |
| `DUALSENSE_MAX_PRICE` | Limite de preço do controle; padrão `350`, alerta exige valor estritamente menor |
| `TELEGRAM_SESSION_PATH` | Caminho opcional para a sessão; padrão `data/telegram` |
| `config.json` | Jogos, variações, contexto, tamanho do alerta e regra de preço |

Edite aliases, termos e contexto em `config.json` para ajustar os filtros dos jogos. Wolverine e Ghost of Yōtei continuam sem limite de preço. DualSense exige preço identificado sem ambiguidade; valores de frete, cupom, desconto, parcelamento e anúncios com múltiplos preços não geram alerta quando não é possível atribuí-los ao controle.

### Recuperação na prática

1. Confirme `HISTORY_HOURS=24` no `.env` e execute `python main.py`.
2. Aguarde `Recuperação concluída`. O resumo informa grupos consultados, mensagens analisadas, correspondências, alertas enviados e falhas.
3. Ofertas de jogos e controles publicadas antes da inicialização aparecem em Mensagens Salvas com `Detecção: histórico`; mensagens novas indicam `Detecção: tempo real`. Alertas de controle exibem `Categoria: Controle DualSense`.
4. Reinicie o monitor. Alertas já enviados não devem se repetir.

Para validar uma oferta real de controle, mantenha o monitor ligado com `DUALSENSE_MAX_PRICE=350` e aguarde anúncio de controle Sony DualSense padrão por preço explícito abaixo de R$ 350, sem valor ambíguo. Confira categoria, preço, grupo, data e link no alerta de Mensagens Salvas. R$ 350,00 ou mais não deve gerar alerta de controle.

### Comandos

| Comando | Para que serve |
|---|---|
| `python main.py` | Inicia recuperação e monitoramento |
| `python -m pytest -q` | Executa testes automatizados sem autenticar no Telegram ou enviar alertas reais |

## Estrutura

```text
main.py                 configuração e inicialização
monitor/
  telegram_client.py    listener, recuperação e processamento de mensagens
  matcher.py            filtros dos jogos
  dualsense.py          identificação do controle e validação do preço
  price_parser.py       extração de preços
  formatting.py         links e formatação dos alertas
  notifier.py           envio e repetição de alertas pendentes
  storage.py            deduplicação e persistência SQLite
  config.py             validação da configuração
tests/                  testes locais com cliente simulado
data/                   sessão Telegram e banco SQLite locais
```

## Stack

Python, Telethon, SQLite, python-dotenv e pytest.
