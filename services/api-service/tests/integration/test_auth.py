"""Who may sign in, create users and change a password."""
import pytest

NEW_USER = {"username": "eve", "password": "long-enough", "role": "admin"}


@pytest.mark.asyncio
async def test_a_stranger_cannot_create_an_admin(client):
    assert (await client.post("/api/v1/auth/register", json=NEW_USER)).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("role, status", [("viewer", 403), ("operator", 403), ("admin", 201)])
async def test_only_an_admin_creates_users(client, sign_in, role, status):
    response = await client.post("/api/v1/auth/register", json=NEW_USER, headers=await sign_in(role))
    assert response.status_code == status


@pytest.mark.asyncio
async def test_an_unknown_role_is_refused(client, sign_in):
    response = await client.post(
        "/api/v1/auth/register", json={**NEW_USER, "role": "root"}, headers=await sign_in("admin")
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_a_refresh_token_does_not_open_the_api(client, sign_in):
    await sign_in("viewer", password="correct-horse")
    tokens = (await client.post(
        "/api/v1/auth/login", json={"username": "viewer", "password": "correct-horse"}
    )).json()
    codes = [
        (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens[name]}"})).status_code
        for name in ("access_token", "refresh_token")
    ]
    assert codes == [200, 401]


@pytest.mark.asyncio
async def test_a_signed_out_token_is_refused(client, sign_in):
    headers = await sign_in("viewer")
    assert (await client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401


@pytest.mark.asyncio
async def test_changing_the_password(client, sign_in):
    headers = await sign_in("viewer", password="correct-horse")

    async def change(current, new):
        return (await client.post(
            "/api/v1/auth/change-password", headers=headers,
            json={"current_password": current, "new_password": new},
        )).status_code

    async def login(password):
        return (await client.post(
            "/api/v1/auth/login", json={"username": "viewer", "password": password}
        )).status_code

    assert await change("wrong", "battery-staple") == 400
    assert await change("correct-horse", "short") == 422
    assert await change("correct-horse", "battery-staple") == 204
    assert (await login("correct-horse"), await login("battery-staple")) == (401, 200)


@pytest.mark.asyncio
@pytest.mark.parametrize("username, password", [("no\0body", "wrong"), ("viewer", "wr\0ng")])
async def test_a_zero_byte_is_refused_before_it_reaches_the_database(client, sign_in, username, password):
    await sign_in("viewer")
    response = await client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_an_email_belongs_to_one_user(client, sign_in):
    headers = await sign_in("admin")
    codes = [
        (await client.post("/api/v1/auth/register", json={**NEW_USER, **who}, headers=headers)).status_code
        for who in (
            {"username": "eve", "email": "eve@example.com"}, {"username": "eva", "email": "eve@example.com"},
            {"username": "ann", "email": ""}, {"username": "bob", "email": ""},
        )
    ]
    assert codes == [201, 409, 201, 201]
