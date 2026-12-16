async def test_hotel_permissions(client, owner, auth, hotel_id):
    path = f"manager/hotels/{hotel_id}"
    url = path + "/managers"
    assert (await client.get("hotels")).json()["total"] == 1
    assert (await client.get(f"hotels/{hotel_id}")).json()["name"] == "Волна"
    assert (await client.get("manager/hotels", headers=owner)).json()["items"][
        0
    ]["is_owner"]
    assert (await client.get(url, headers=auth)).status_code == 403
    for login, status in [
        ("owner", 409),
        ("missing", 404),
        ("guest", 201),
        ("guest", 409),
    ]:
        response = await client.post(url, headers=owner, json={"login": login})
        assert response.status_code == status
    user = (await client.get(url, headers=owner)).json()["items"][0]
    assert user["login"] == "guest"
    assert not (await client.get("manager/hotels", headers=auth)).json()[
        "items"
    ][0]["is_owner"]
    assert (await client.delete(path, headers=auth)).status_code == 403
    assert (
        await client.post(url, headers=auth, json={"login": "owner"})
    ).status_code == 403
    change = {"name": "Парк"}
    assert (
        await client.patch(path, headers=auth, json=change)
    ).status_code == 200
    for status in (204, 404):
        result = await client.delete(f"{url}/{user['id']}", headers=owner)
        assert result.status_code == status
    assert (await client.get(url, headers=owner)).json()["items"] == []
    assert (
        await client.patch(path, headers=auth, json=change)
    ).status_code == 403
    assert (await client.delete(path, headers=owner)).status_code == 204
    assert (await client.get(f"hotels/{hotel_id}")).status_code == 404
    assert (await client.get("hotels")).json()["total"] == 0


async def test_unknown_timezone(client, owner, hotel_data):
    data = hotel_data | {"timezone": "Europe/Unknown"}
    result = await client.post("hotels", headers=owner, json=data)
    assert result.status_code == 422
    assert result.json()["detail"][0]["loc"] == ["body", "timezone"]
    assert (await client.get("hotels")).json()["total"] == 0


async def test_hotel_validation(client, owner, hotel_id):
    assert (await client.get("hotels?limit=101")).status_code == 422
    for data in ({}, {"name": None}, {"owner_id": 2}):
        result = await client.patch(
            f"manager/hotels/{hotel_id}", headers=owner, json=data
        )
        assert result.status_code == 422
