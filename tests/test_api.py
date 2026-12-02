"""
Tests for FastAPI Endpoints
Uses httpx ASGITransport to test HTTP routing and payloads.
"""

import asyncio
import httpx
from backend.main import app


def test_api_health():
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/health")
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "healthy"
            assert "vector_store_chunks" in data
            assert data["vector_store_chunks"] > 0
    asyncio.run(run())


def test_api_docs_list():
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/docs/list")
            assert res.status_code == 200
            docs = res.json().get("documents", [])
            assert len(docs) >= 9
    asyncio.run(run())


def test_api_records():
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/records")
            assert res.status_code == 200
            data = res.json()
            assert "patients" in data
            assert "appointments" in data
            assert len(data["patients"]) > 0
    asyncio.run(run())


def test_api_chat_and_booking():
    async def run():
        import uuid
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            session_id = f"api_test_session_{uuid.uuid4().hex[:6]}"
            unique_phone = f"92{uuid.uuid4().int % 100000000:08d}"
            # Chat
            res_chat = await client.post("/api/chat", json={
                "session_id": session_id,
                "message": f"My name is Fiona Gallagher, 33F, phone {unique_phone}. I have had an itchy facial rash for 1 week."
            })
            assert res_chat.status_code == 200
            chat_data = res_chat.json()
            assert chat_data["status"] == "routed"
            assert chat_data["department"] == "Dermatology"
            assert chat_data["offered_slot"] is not None

            # Book
            slot_id = chat_data["offered_slot"]["slot_id"]
            res_book = await client.post("/api/book", json={
                "session_id": session_id,
                "slot_id": slot_id
            })
            assert res_book.status_code == 200
            book_data = res_book.json()
            assert book_data["status"] == "booked"
            assert "booking_reference" in book_data["booked_slot"]
    asyncio.run(run())
