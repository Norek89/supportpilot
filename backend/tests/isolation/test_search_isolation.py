"""Search and notifications never show data of another company."""

from tests.conftest import Api
from tests.isolation.conftest import Tenants


async def test_search_never_returns_other_company(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    # Each company has an FAQ "Geheimfrage von Firma X?", a document, a conversation and a ticket.
    data = (await api.get("/api/v1/search?q=Geheimfrage")).json()
    titles = [hit["title"] for group in data.values() for hit in group]
    snippets = [hit["snippet"] or "" for group in data.values() for hit in group]
    assert titles
    assert all("Firma B" not in value for value in titles + snippets)
    assert any("Firma A" in value for value in titles + snippets)
    # Identical text in both companies: only the own ticket is found.
    tickets = (await api.get("/api/v1/search?q=Bitcoin")).json()["tickets"]
    assert len(tickets) == 1
    documents = (await api.get("/api/v1/search?q=hotline")).json()["documents"]
    assert len(documents) == 1


async def test_notifications_only_for_own_company(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    items = (await api.get("/api/v1/notifications")).json()["items"]
    # Both companies have exactly one waiting handover; only A's is listed.
    assert [i["kind"] for i in items] == ["handover"]
    conversation_ids = {i["conversation_id"] for i in items}
    assert len(conversation_ids) == 1
