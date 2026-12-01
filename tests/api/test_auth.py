from sqlalchemy import select

from app.models import User, UserSession


async def test_auth(client, auth, db):
    me = await client.get("users/me", headers=auth)
    assert me.status_code == 200
    user = await db.scalar(select(User))
    assert me.json() == {
        "id": user.id,
        "login": "guest",
        "first_name": "Иван",
        "last_name": "Котов",
    }
    assert user.password_hash.startswith("$argon2")
    session = await db.scalar(select(UserSession))
    assert len(session.token_hash) == 64
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        assert (
            await client.get("users/me", headers=headers)
        ).status_code == 401


async def test_registration_errors(client, auth):
    data = dict(
        login="guest", first_name="А", last_name="Б", password="test-pass"
    )
    assert (await client.post("auth/register", json=data)).status_code == 409
    data["password"] = "abc123"
    result = await client.post("auth/register", json=data)
    assert result.status_code == 422 and "abc123" not in result.text
    for login in ("guest", "' OR 1=1 --"):
        result = await client.post(
            "auth/login", json=dict(login=login, password="other-pass")
        )
        assert result.status_code == 401
