"""Servidor MCP de reserva de salas, sobre a go-reservation-api."""

import asyncio
import logging
import os
import sys
from datetime import date
from typing import Annotated, Any

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

API_URL = os.environ.get("ROOMS_API_URL", "http://127.0.0.1:8080")

# No stdio, a saída padrão transporta as mensagens MCP: nunca use print() aqui.
# O logging escreve na saída de erro.
logger = logging.getLogger("rooms")

mcp = MCPServer("rooms")

Day = Annotated[date, Field(description="Data no formato AAAA-MM-DD, por exemplo 2027-03-02.")]
Hour = Annotated[
    int,
    Field(ge=0, le=23, description="Hora de início em relógio de 24 horas (2 da tarde é 14)."),
]


def api_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(base_url=API_URL, timeout=10)


def slot(hour: int) -> tuple[str, str]:
    """Converte a hora no início e fim que a API espera (HH:MM)."""
    # A API não aceita 24:00, então a última hora do dia termina às 23:59.
    end = "23:59" if hour == 23 else f"{hour + 1:02}:00"
    return f"{hour:02}:00", end


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
async def find_available_rooms(
    day: Day,
    hour: Hour,
    people: Annotated[int, Field(ge=1, description="Quantas pessoas a sala precisa comportar.")] = 1,
) -> dict[str, Any]:
    """Encontra salas livres por uma hora que comportam o número de pessoas.

    Use para descobrir o room_id antes de chamar book_room. Uma lista vazia
    significa que nenhuma sala atende: sugira outro horário ou menos pessoas.
    Não mostra quem reservou uma sala nem quais equipamentos ela tem.
    """
    try:
        async with api_client() as api:
            rooms_response, bookings_response = await asyncio.gather(
                api.get("/rooms"),
                api.get("/bookings", params={"day": day.isoformat()}),
            )
        rooms_response.raise_for_status()
        bookings_response.raise_for_status()
    except httpx2.HTTPError as err:
        logger.error("find_available_rooms: %r", err)
        raise ToolError(
            "O sistema de reservas não respondeu à busca. "
            "Avise a pessoa e sugira tentar de novo mais tarde."
        ) from err

    start, end = slot(hour)
    busy = {
        b["room_id"] for b in bookings_response.json() if b["start"] < end and start < b["end"]
    }
    # Devolve só os campos de que a Claude precisa.
    return {
        "available_rooms": [
            {"room_id": r["id"], "name": r["name"], "seats": r["capacity"]}
            for r in rooms_response.json()
            if r["id"] not in busy and r["capacity"] >= people
        ]
    }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
async def book_room(
    room_id: Annotated[
        str, Field(min_length=1, description="ID da sala devolvido por find_available_rooms, não o nome.")
    ],
    day: Day,
    hour: Hour,
    title: Annotated[
        str, Field(pattern=r"\S", description="Motivo da reserva, se a pessoa informar.")
    ] = "Reserva",
) -> dict[str, Any]:
    """Reserva uma sala por uma hora.

    Use quando a pessoa pedir para reservar, depois de obter o room_id com
    find_available_rooms. Para só consultar horários, use find_available_rooms.
    Não cancela nem altera reservas existentes.
    """
    start, end = slot(hour)
    booking = {
        "room_id": room_id,
        "day": day.isoformat(),
        "start": start,
        "end": end,
        "title": title,
    }
    maybe_booked = (
        "A reserva pode ou não ter sido feita. Não tente de novo: "
        "peça para a pessoa verificar no sistema de reservas."
    )
    try:
        async with api_client() as api:
            response = await api.post("/bookings", json=booking)
    except (httpx2.ConnectError, httpx2.ConnectTimeout) as err:
        # Sem conexão, o pedido nem chegou à API.
        logger.error("book_room: %r", err)
        raise ToolError(
            "O sistema de reservas está fora do ar e nada foi reservado. "
            "Avise a pessoa e sugira tentar de novo mais tarde."
        ) from err
    except httpx2.HTTPError as err:
        logger.error("book_room: %r", err)
        raise ToolError(maybe_booked) from err

    if response.status_code == 404:
        raise ToolError(
            f"Não existe sala com o ID {room_id!r} e nada foi reservado. "
            "Use find_available_rooms para obter o ID correto."
        )
    if response.status_code == 409:
        raise ToolError(
            "A sala já está ocupada nesse horário e nada foi reservado. "
            "Use find_available_rooms para ver outras opções e pergunte qual a pessoa prefere."
        )
    if response.status_code >= 500:
        logger.error("book_room: status %s", response.status_code)
        raise ToolError(maybe_booked)
    if response.status_code != 201:
        logger.error("book_room: status %s: %s", response.status_code, response.text)
        raise ToolError(
            "O sistema de reservas recusou o pedido e nada foi reservado. "
            "Não repita com os mesmos dados: avise a pessoa."
        )

    created = response.json()
    return {
        "booking_id": created["id"],
        "room_id": created["room_id"],
        "day": created["day"],
        "start": created["start"],
        "end": created["end"],
    }


@mcp.resource("rooms://list", mime_type="application/json")
async def room_list() -> str:
    """Todas as salas, com ID, nome e capacidade. Não mostra a disponibilidade."""
    # Roda a cada vez que a pessoa anexa o resource, então a lista vem sempre atual.
    try:
        async with api_client() as api:
            response = await api.get("/rooms")
        response.raise_for_status()
    except httpx2.HTTPError as err:
        # O Claude Code não avisa quando um resource falha: o log ajuda a descobrir.
        logger.error("room_list: %r", err)
        raise
    return response.text


@mcp.prompt()
def book_team_meeting(day: str) -> str:
    """Reserva a sala da reunião de equipe. Dia no formato AAAA-MM-DD, por exemplo 2027-03-01."""
    return (
        f"Encontre uma sala para 8 pessoas em {day}, às 9h. "
        "Se não houver, tente às 10h e depois às 11h. "
        'Reserve a primeira que encontrar, com o título "Reunião de equipe", '
        "e me diga a sala e o horário."
    )


if __name__ == "__main__":
    # Sem opção, stdio: o Claude Code inicia o servidor (.mcp.json).
    # Com --http, o servidor fica no ar em http://127.0.0.1:8000/mcp, só para este computador.
    mcp.run(transport="streamable-http" if "--http" in sys.argv[1:] else "stdio")
