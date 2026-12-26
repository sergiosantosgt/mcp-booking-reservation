# mcp-booking-reservation

Servidor MCP que deixa a Claude encontrar e reservar salas, usando a
[go-reservation-api](https://github.com/sergiosantosgt/go-reservation-api).
Projeto de estudo do curso [Build an MCP server](https://academy.claude.com/courses/build-an-mcp-server).

Para entender as decisões, leia [ESTRATEGIA.md](ESTRATEGIA.md).

## Usar no Claude Code

1. Em um terminal, suba a API: `go run .` na pasta `go-reservation-api`.
2. Em outro, abra `claude` na raiz deste repositório e aprove o servidor `rooms`
   (já configurado no `.mcp.json`). O comando `/mcp` mostra se ele conectou.
3. Peça: "reserve uma sala para 6 pessoas em 2 de março de 2027 às 14h".

Para a reunião de equipe (8 pessoas, às 9h, 10h ou 11h), há um prompt pronto. Informe só o dia:

```
/mcp__rooms__book_team_meeting 2027-03-01
```

Ele pede uma reserva de verdade, e o servidor não tem tool para cancelar.

Se a API estiver em outro endereço, defina `ROOMS_API_URL` (padrão: `http://127.0.0.1:8080`).

## Usar por uma URL local

Com a API no ar, suba o servidor em outro terminal e deixe-o aberto:

```sh
uv run server.py --http
```

Ele atende em `http://127.0.0.1:8000/mcp`. O `/mcp` no fim é obrigatório. Em um terceiro terminal:

```sh
claude mcp add --transport http rooms-http http://127.0.0.1:8000/mcp
claude mcp list
```

O nome `rooms-http` evita conflito com o `rooms` do `.mcp.json`, que continua em stdio. Não há
login: não exponha essa porta na rede. Para desfazer: `claude mcp remove rooms-http`.

## Testar

```sh
uv run pytest
```

Para chamar as tools você mesmo, com a API no ar:

```sh
npx @modelcontextprotocol/inspector --protocol-era modern uv run server.py
```

O Inspector faz chamadas reais: `book_room` grava uma reserva no `data.json` da API.
