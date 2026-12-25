# mcp-booking-reservation

Servidor MCP (Python, SDK `mcp` 2.x) que deixa a Claude encontrar e reservar salas pela
`go-reservation-api`. É um projeto de estudo do curso
[Build an MCP server](https://academy.claude.com/courses/build-an-mcp-server).
Responda em português; código, testes e documentação também têm textos em português.

- `README.md`: como usar e testar.
- `ESTRATEGIA.md`: decisões, diferenças em relação ao curso, exercícios e links das lições.

## Comandos

```sh
go run .                 # na pasta go-reservation-api: sobe a API em http://127.0.0.1:8080
uv run pytest            # testes, com API simulada (não precisa da API no ar)
npx @modelcontextprotocol/inspector --protocol-era modern uv run server.py
```

- Use `uv run`: não há comando `python` no PATH desta máquina.
- `ROOMS_API_URL` troca o endereço da API.
- `--protocol-era modern` é opção do Inspector (geração nova do protocolo, `2026-07-28`).
  Sem ela, o padrão é `legacy`. O que vem depois, `uv run server.py`, é o comando com que o
  próprio Inspector inicia o servidor por stdio; não é preciso iniciá-lo à parte.

Para testar sem a tela web do Inspector:

```sh
npx @modelcontextprotocol/inspector --cli --protocol-era modern uv run server.py \
  --method tools/call --tool-name find_available_rooms \
  --tool-arg day=2027-03-10 --tool-arg hour=14 --tool-arg people=6

npx @modelcontextprotocol/inspector --cli --protocol-era modern uv run server.py \
  --method resources/read --uri rooms://list

npx @modelcontextprotocol/inspector --cli --protocol-era modern uv run server.py \
  --method prompts/get --prompt-name book_team_meeting --prompt-args day=2027-03-01
```

## O que o servidor oferece

| Nome | Tipo | O que faz |
| --- | --- | --- |
| `find_available_rooms` | Tool, só leitura | Salas livres por uma hora para N pessoas |
| `book_room` | Tool, altera dados | Reserva uma sala por uma hora |
| `rooms://list` | Resource (`room_list`) | Todas as salas; a pessoa anexa com `@` |
| `book_team_meeting` | Prompt | Pede a reserva da reunião de equipe; a pessoa escolhe com `/` e informa `day` |

A disponibilidade é tool porque depende do dia e da hora; a lista de salas é resource porque
muda pouco.

## Cuidados

- `book_room` grava uma reserva real no `data.json` da API, inclusive pelo Inspector, e não há
  tool para cancelar. Para testes manuais, prefira a busca ou o resource.
- `/mcp__rooms__book_team_meeting` no Claude Code leva a uma reserva real. O `prompts/get` do
  Inspector só mostra o texto. Valores de argumentos de prompt não podem ter espaços.
- Nunca use `print()` no `server.py`: a saída padrão transporta as mensagens MCP. Use `logger`.
- Depois de mudar o `server.py`, abra uma nova sessão do Claude Code para carregar a versão nova.
- Se um resource falha, o Claude Code envia a mensagem sem ele e sem avisar. A linha
  `Read MCP resource` no terminal confirma a leitura.

## Situação em 2026-12-25

- Lições 1 a 9 implementadas. A próxima é a 10,
  [Dar uma URL ao servidor](https://academy.claude.com/courses/build-an-mcp-server/run-a-server-over-http).
- O prompt `book_team_meeting` foi adicionado com teste: 17 testes passando, e `prompts/list` e
  `prompts/get` funcionaram no Inspector CLI. Falta usá-lo pelo menu `/` do Claude Code.
- O resource `rooms://list` foi adicionado com teste, e a leitura pelo
  Inspector CLI com a API real funcionou. A leitura pelo `@` do
  Claude Code também foi conferida (2026-12-25).
- A busca para 6 pessoas em 2027-03-10 às 14h ficou "em looping" para o usuário, que estava
  usando o Inspector. Não foi reproduzido: API, `server.py`, tool no Claude Code e Inspector CLI
  (`modern` e `legacy`) responderam normalmente. A suspeita, não confirmada, é a tela web do
  Inspector; a sugestão foi reiniciá-lo e usar uma aba nova. Resultado ainda desconhecido.
- Reserva feita a pedido do usuário: ID 2, sala Maracanã, 2027-03-09, das 14h às 15h,
  "Reunião de trabalho". O pedido foi repetido e não gerou uma segunda reserva.
- No início dessa conversa, quase todo o projeto ainda estava fora do git; nenhum commit foi
  feito nela. Confira com `git status`.
