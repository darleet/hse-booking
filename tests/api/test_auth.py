import asyncio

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


async def test_rotation_and_logout(client, auth):
    tokens = (
        await client.post(
            "auth/login", json=dict(login="guest", password="test-pass")
        )
    ).json()
    request = {"refresh_token": tokens["refresh_token"]}
    results = await asyncio.gather(
        *(client.post("auth/refresh", json=request) for _ in range(2))
    )
    assert sorted(result.status_code for result in results) == [200, 401]
    rotated = next(result.json() for result in results if result.is_success)
    assert rotated["refresh_token"] != request["refresh_token"]
    headers = {"Authorization": "Bearer " + rotated["access_token"]}
    assert (
        await client.post("auth/logout", headers=headers)
    ).status_code == 204
    assert (await client.get("users/me", headers=headers)).status_code == 401
    result = await client.post(
        "auth/refresh", json={"refresh_token": rotated["refresh_token"]}
    )
    assert result.status_code == 401
    assert (await client.get("users/me", headers=auth)).status_code == 200


async def test_change_password(client, auth):
    credentials = dict(login="guest", password="test-pass")
    other = (await client.post("auth/login", json=credentials)).json()
    for current, expected in [("wrong-pass", 401), ("test-pass", 204)]:
        result = await client.patch(
            "auth/password",
            headers=auth,
            json=dict(current_password=current, new_password="new-password"),
        )
        assert result.status_code == expected
    assert (await client.get("users/me", headers=auth)).status_code == 401
    refresh = await client.post(
        "auth/refresh", json={"refresh_token": other["refresh_token"]}
    )
    assert refresh.status_code == 401
    assert (
        await client.post("auth/login", json=credentials)
    ).status_code == 401
    credentials["password"] = "new-password"
    assert (
        await client.post("auth/login", json=credentials)
    ).status_code == 200
