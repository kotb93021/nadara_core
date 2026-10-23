"""Critical auth path: register → verify email → login, forgot → reset."""

from __future__ import annotations

from tests.helpers import (
    login_user,
    register_user,
    user_by_email,
)


def test_register_verify_login_flow(client, session):
    email = "auth.flow@example.com"
    password = "SecurePass1!"

    created = register_user(client, email=email, password=password)
    assert created["user_id"] > 0
    assert created["email"] == email
    assert created["email_verified"] is False

    user = user_by_email(session, email)
    assert user.verification_token is not None
    assert len(user.verification_token) >= 10
    token = user.verification_token

    verify = client.get(f"/auth/verify-email?token={token}")
    assert verify.status_code == 200
    assert "تم تأكيد" in verify.text or "Ciloria" in verify.text

    session.refresh(user)
    assert user.email_verified is True
    assert user.verification_token is None

    access = login_user(client, email=email, password=password)
    assert isinstance(access, str) and len(access) > 20

    me = client.get(
        "/auth/verification-status",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == email
    assert body["email_verified"] is True


def test_forgot_password_known_email_sets_token(client, session):
    email = "forgot.known@example.com"
    register_user(client, email=email, password="OldPass12!")

    response = client.post("/auth/forgot-password", json={"email": email})
    assert response.status_code == 200
    assert "الاستعادة" in response.json()["message"]

    user = user_by_email(session, email)
    assert user.reset_password_token is not None
    assert len(user.reset_password_token) >= 10
    assert user.reset_password_token_expiry is not None


def test_forgot_password_unknown_email_still_200(client):
    """Must not 500 or reveal whether the email exists (forgot_password regression)."""
    response = client.post(
        "/auth/forgot-password",
        json={"email": "nobody.exists@example.com"},
    )
    assert response.status_code == 200
    assert response.json().get("ok") is True


def test_reset_password_then_login_with_new_password(client, session):
    email = "reset.flow@example.com"
    old_password = "OldPass12!"
    new_password = "NewPass99!"

    register_user(client, email=email, password=old_password)
    forgot = client.post("/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200

    user = user_by_email(session, email)
    reset_token = user.reset_password_token
    assert reset_token

    reset = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "new_password": new_password},
    )
    assert reset.status_code == 200

    session.refresh(user)
    assert user.reset_password_token is None

    bad = client.post(
        "/login",
        json={"email": email, "password": old_password},
    )
    assert bad.status_code == 401

    access = login_user(client, email=email, password=new_password)
    assert access


def test_login_rejects_wrong_password(client):
    email = "wrong.pass@example.com"
    register_user(client, email=email, password="RightPass1!")
    response = client.post(
        "/login",
        json={"email": email, "password": "WrongPass1!"},
    )
    assert response.status_code == 401
