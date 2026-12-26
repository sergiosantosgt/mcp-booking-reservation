# A estratégia do curso, aplicada neste projeto

Guia de estudo do curso [Build an MCP server](https://academy.claude.com/courses/build-an-mcp-server).
Resume as lições com outras palavras e aponta onde cada ideia aparece no código.
O que é decisão deste projeto, e não do curso, está na seção "Diferenças em relação ao curso".

## A ideia central

**Crie uma tool para cada tarefa que as pessoas pedem, não uma para cada endpoint.**

A API tem quatro endpoints, mas as pessoas pedem só duas coisas: "tem sala livre?" e
"reserve esta sala".

| Endpoint | `find_available_rooms` | `book_room` |
| --- | --- | --- |
| `GET /rooms` | usa | |
| `GET /bookings?day=` | usa | |
| `POST /bookings` | | usa |
| `DELETE /bookings/{id}` | | |

Com uma tool por endpoint, a Claude teria que listar as salas, listar as reservas e cruzar
os horários sozinha. São mais chamadas, mais texto no contexto e mais chance de erro. Aqui
esse cruzamento é código comum, dentro de `find_available_rooms`.

O `DELETE` ficou de fora porque nenhuma das duas tarefas precisa dele.

### Por que não uma tool só?

Porque buscar só lê, e reservar altera dados. Separadas, a pessoa pode liberar a busca para
sempre e continuar confirmando cada reserva.

## O caminho de um pedido

"Reserve uma sala para 6 pessoas em 2 de março de 2027 às 14h":

1. A Claude lê as descrições das tools e escolhe `find_available_rooms(day="2027-03-02", hour=14, people=6)`.
2. O servidor chama os dois `GET`, descarta salas ocupadas ou pequenas e devolve
   Copacabana (8 lugares) e Maracanã (20).
3. A Claude escolhe uma, ou pergunta, e chama `book_room(room_id="copacabana", ...)`.
4. O servidor faz o `POST` e devolve o número da reserva.

## As decisões, uma a uma

### 1. Escreva nomes, descrições e tipos para a Claude

A Claude nunca vê o código Python. Ela só vê a definição que o SDK monta a partir dele:

| No Python | Na definição da tool |
| --- | --- |
| Nome da função | `name` |
| Docstring | `description` |
| Parâmetros, tipos e `Field` | `inputSchema` |

Uma boa descrição diz **o que a tool faz**, **quando usar** (e quando usar outra) e **o que
ela não faz**. Por isso a busca avisa que não informa equipamentos: sem isso, a Claude poderia
supor que uma sala tem projetor.

Descreva também cada entrada. `hour: int` não diz se 2 da tarde é `2` ou `14`. O erro seria
silencioso: a reserva sairia para as 2 da manhã. Os limites `ge=0, le=23` aparecem para a
Claude e são verificados pelo SDK antes de o código rodar.

### 2. Devolva só o necessário

Tudo que a tool devolve ocupa o contexto da Claude. A busca devolve ID, nome e lugares; não
devolve as reservas dos outros.

### 3. Faça o erro dizer o próximo passo

A mensagem é a única pista que a Claude tem. Diga o que falhou e o que fazer. Para decidir o
próximo passo, pergunte **quem pode resolver**:

| Falha em `book_room` | Quem resolve | O que a mensagem orienta |
| --- | --- | --- |
| Sala não existe (404) | A Claude | Buscar o ID correto |
| Horário ocupado (409) | A pessoa | Ver outras opções e perguntar |
| API fora do ar | Ninguém agora | Tentar mais tarde |
| Sem resposta, ou erro 500 | A pessoa | **Não repetir**; verificar no sistema |

Dois detalhes:

- Use `raise ToolError(...)`. Ele marca o resultado com `isError: true`. Um texto devolvido
  com `return` pareceria sucesso.
- Escreva a mensagem você mesmo. O texto original de uma exceção pode conter o endereço
  completo da API e até uma chave.

### 4. Cuidado ao repetir o que altera dados

Repetir uma busca é inofensivo. Repetir uma reserva pode duplicá-la: se a API gravou, mas a
resposta se perdeu, o servidor não tem como saber. Por isso a mensagem diz que a reserva
"pode ou não ter sido feita" e pede para não tentar de novo.

### 5. Anote o que cada tool faz

| Tool | Anotação | Significado |
| --- | --- | --- |
| `find_available_rooms` | `read_only_hint=True` | Só lê |
| `book_room` | `read_only_hint=False`, `destructive_hint=False` | Altera, mas só acrescenta |

Uma tool de cancelamento usaria `destructive_hint=True`. Anotações são **dicas** para o
aplicativo, não proteção: a validação de verdade continua no servidor e na API.

### 6. Não use `print()`

No transporte stdio, a saída padrão carrega as mensagens do protocolo. Use `logging`, que
escreve na saída de erro.

### 7. Teste antes de conectar à Claude

No [Inspector](https://academy.claude.com/courses/build-an-mcp-server/test-a-server-in-the-inspector),
você vê o que a Claude veria. A ordem sugerida: conferir a lista de tools, fazer chamadas
realistas, provocar falhas de propósito e olhar os logs.

## Tool, resource ou prompt?

A diferença é **quem decide usar**:

| Tipo | Quem decide | Exemplo com salas |
| --- | --- | --- |
| Tool | A Claude, durante a tarefa | Buscar e reservar |
| Resource | A pessoa, anexando com `@` | A lista de salas (`rooms://list`) |
| Prompt | A pessoa, escolhendo com `/` | Reservar a reunião de equipe (`book_team_meeting`) |

A disponibilidade muda o dia todo, então é uma tool: cada chamada traz dados novos. A lista
de salas muda pouco, então é um resource.

### O prompt `book_team_meeting`

O pedido da reunião de equipe é sempre igual; só o dia muda. O prompt guarda o texto e recebe
o dia como argumento. Ele não chama a API: devolve uma mensagem, que entra na conversa como se
a pessoa a tivesse digitado, e a Claude então usa as tools.

- Sem valor padrão, `day` é obrigatório.
- O Claude Code separa os argumentos por espaço: `next Monday` chegaria só como `next`. Por
  isso a descrição mostra o formato `AAAA-MM-DD`.
- O prompt não valida a data. Quem valida são as tools, quando a Claude as chama.

## stdio ou HTTP?

As tools, o resource e o prompt são os mesmos. Muda só quem inicia o servidor e como se chega a ele:

| | stdio (padrão) | HTTP (`--http`) |
| --- | --- | --- |
| Quem inicia | O Claude Code, um por sessão | Você, uma vez |
| Endereço | O comando no `.mcp.json` | `http://127.0.0.1:8000/mcp` |
| Depois de mudar o código | Abrir nova sessão | Reiniciar o servidor e reconectar |

O servidor escuta só em `127.0.0.1`, o padrão do SDK, porque ainda não há login: quem alcançasse
a URL poderia reservar salas. Para publicar, a ordem do curso é login, depois
`host="0.0.0.0"` com `allowed_hosts`, e então hospedagem com HTTPS. O aplicativo da Claude
conecta pela nuvem, então não alcança uma URL local.

## Diferenças em relação ao curso

- **`MCPServer` no lugar de `FastMCP`.** Aqui o curso é igual; quem difere é o projeto
  `claude-academy-mcp`, que usa o SDK 1.x. A versão 2 renomeou a classe.
- **Início e fim.** As tools recebem só `hour`, como no curso. A nossa API guarda `start` e
  `end`, e a função `slot` converte. Das 23h, a reserva vai até 23:59, porque a API não
  aceita 24:00.
- **`title` opcional.** A nossa API exige um título. Se a pessoa não disser o motivo, vai "Reserva".
- **API fora do ar não é "talvez".** Quando nem a conexão abre, o pedido não chegou à API,
  então a mensagem afirma que nada foi reservado.
- **Título no prompt.** O texto pede o título "Reunião de equipe"; sem isso, iria "Reserva".
- **Opção `--http`.** O curso troca o transporte direto no `mcp.run()`. Aqui o stdio continua
  sendo o padrão, para o `.mcp.json` não parar de funcionar.
- **`uv run server.py`** no `.mcp.json`, em vez do `uvx` da lição, porque o projeto já tem
  suas dependências travadas no `uv.lock`.

## O que falta para uso real

O curso cita quatro proteções antes de abrir o servidor para outras pessoas. Aqui só a
primeira existe, o que basta para estudo local:

- [x] Validar as entradas
- [ ] Controlar quem pode reservar
- [ ] Limitar a quantidade de chamadas
- [ ] Tratar os dados que vêm da API (um nome de sala poderia conter instruções para a Claude)

## Exercícios

1. Apague da descrição de `find_available_rooms` a frase sobre equipamentos e pergunte à
   Claude por uma sala com projetor. O que muda?
2. Pare a API e peça uma reserva. A Claude explica bem o problema?
3. Crie `cancel_booking`. De onde a Claude tiraria o ID da reserva? Que anotação usar?
4. Crie um segundo prompt, `book_room_today`, que recebe a hora. Como descrever o formato do argumento?

## Lições do curso

1. [Escolher entre API direta, CLI e servidor MCP](https://academy.claude.com/courses/build-an-mcp-server/choose-how-claude-reaches-your-system)
2. [Tools em torno de tarefas](https://academy.claude.com/courses/build-an-mcp-server/turn-an-apis-operations-into-tools): `server.py`
3. [Testar no Inspector](https://academy.claude.com/courses/build-an-mcp-server/test-a-server-in-the-inspector): comando no `README.md`
4. [Conectar ao Claude Code](https://academy.claude.com/courses/build-an-mcp-server/add-a-server-to-claude-code): `.mcp.json`
5. [Descrições](https://academy.claude.com/courses/build-an-mcp-server/write-a-tool-description): docstrings e `Field`
6. [Mensagens de erro](https://academy.claude.com/courses/build-an-mcp-server/return-errors-claude-can-act-on): cada `ToolError`
7. [Tool, resource ou prompt](https://academy.claude.com/courses/build-an-mcp-server/choose-a-tool-a-resource-or-a-prompt)
8. [Adicionar um resource](https://academy.claude.com/courses/build-an-mcp-server/add-a-resource): `room_list` no `server.py`
9. [Adicionar um prompt](https://academy.claude.com/courses/build-an-mcp-server/add-a-prompt): `book_team_meeting` no `server.py`
10. [Dar uma URL ao servidor](https://academy.claude.com/courses/build-an-mcp-server/run-a-server-over-http): opção `--http` no `server.py`, só local
11. [Login](https://academy.claude.com/courses/build-an-mcp-server/choose-how-people-sign-in)
12. [Passar dados entre tools](https://academy.claude.com/courses/build-an-mcp-server/keep-state-without-a-session)
13. [Tools demoradas](https://academy.claude.com/courses/build-an-mcp-server/report-progress-from-a-long-running-tool)

As lições 11 a 13, e a hospedagem pública da 10, não foram implementadas aqui.
