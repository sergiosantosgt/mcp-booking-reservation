"""Testa as tools, o resource e o prompt pelo protocolo MCP, com uma API falsa no lugar da real."""

import asyncio
import json

import httpx2
import pytest
from mcp import Client

import server

ROOMS = [
    {"id": "small", "name": "Small", "capacity": 4},
    {"id": "big", "name": "Big", "capacity": 20},
]


def use_api(monkeypatch, handler):
    monkeypatch.setattr(
        server,
        "api_client",
        lambda: httpx2.AsyncClient(
            base_url="http://api.test", transport=httpx2.MockTransport(handler)
        ),
    )


def call(monkeypatch, handler, tool, **args):
    use_api(monkeypatch, handler)

    async def run():
        async with Client(server.mcp) as client:
            return await client.call_tool(tool, args)

    return asyncio.run(run())


def search_api(bookings):
    def handler(request):
        if request.url.path == "/rooms":
            return httpx2.Response(200, json=ROOMS)
        assert request.url.params["day"] == "2027-03-02"
        return httpx2.Response(200, json=bookings)

    return handler


@pytest.mark.parametrize(
    "start, end, hour, people, expected",
    [
        ("09:00", "10:00", 9, 1, ["big"]),
        ("09:30", "10:30", 9, 1, ["big"]),  # sobreposição parcial
        ("09:00", "10:00", 10, 1, ["small", "big"]),  # logo em seguida
        ("09:00", "10:00", 10, 6, ["big"]),
        ("09:00", "10:00", 10, 50, []),
    ],
)
def test_find(monkeypatch, start, end, hour, people, expected):
    api = search_api([{"room_id": "small", "start": start, "end": end}])
    result = call(
        monkeypatch, api, "find_available_rooms", day="2027-03-02", hour=hour, people=people
    )
    assert not result.is_error
    assert [r["room_id"] for r in result.structured_content["available_rooms"]] == expected


@pytest.mark.parametrize("hour, start, end", [(9, "09:00", "10:00"), (23, "23:00", "23:59")])
def test_book(monkeypatch, hour, start, end):
    def api(request):
        body = json.loads(request.content)
        assert (body["start"], body["end"]) == (start, end)
        return httpx2.Response(201, json={"id": 7, **body})

    result = call(monkeypatch, api, "book_room", room_id="small", day="2027-03-02", hour=hour)
    assert not result.is_error
    assert result.structured_content["booking_id"] == 7


@pytest.mark.parametrize(
    "outcome, message",
    [
        (404, "Não existe sala"),
        (409, "já está ocupada"),
        (400, "recusou o pedido"),
        (500, "pode ou não ter sido feita"),
        (httpx2.ReadTimeout("x"), "pode ou não ter sido feita"),
        (httpx2.ConnectError("x"), "nada foi reservado"),
    ],
)
def test_book_errors(monkeypatch, outcome, message):
    def api(request):
        if isinstance(outcome, Exception):
            raise outcome
        return httpx2.Response(outcome, json={"error": "x"})

    result = call(monkeypatch, api, "book_room", room_id="small", day="2027-03-02", hour=9)
    assert result.is_error
    assert message in result.content[0].text


@pytest.mark.parametrize("args", [{"day": "amanhã", "hour": 9}, {"day": "2027-03-02", "hour": 24}])
def test_invalid_input_never_reaches_api(monkeypatch, args):
    def api(request):
        raise AssertionError("a API não deveria ser chamada")

    assert call(monkeypatch, api, "find_available_rooms", **args).is_error


def test_room_list_resource(monkeypatch):
    rooms = list(ROOMS)

    def api(request):
        assert request.url.path == "/rooms"
        return httpx2.Response(200, json=rooms)

    use_api(monkeypatch, api)

    async def run():
        async with Client(server.mcp) as client:
            listed = (await client.list_resources()).resources
            first = (await client.read_resource("rooms://list")).contents[0]
            rooms.append({"id": "new", "name": "New", "capacity": 8})
            second = (await client.read_resource("rooms://list")).contents[0]
            return listed, first, second

    listed, first, second = asyncio.run(run())
    assert [str(r.uri) for r in listed] == ["rooms://list"]
    assert first.mime_type == "application/json"
    assert json.loads(first.text) == ROOMS
    assert json.loads(second.text) == rooms  # cada leitura busca os dados de novo


def test_team_meeting_prompt():
    async def run():
        async with Client(server.mcp) as client:
            listed = (await client.list_prompts()).prompts
            result = await client.get_prompt("book_team_meeting", {"day": "2027-03-01"})
            return listed, result

    listed, result = asyncio.run(run())
    assert [p.name for p in listed] == ["book_team_meeting"]
    assert [(a.name, a.required) for a in listed[0].arguments] == [("day", True)]
    assert "AAAA-MM-DD" in listed[0].description
    assert [m.role for m in result.messages] == ["user"]
    assert "2027-03-01" in result.messages[0].content.text
