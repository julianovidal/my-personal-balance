"""Register and login calls shared by the auth API tests."""


def register(client, password: str, email: str = "ana@example.com", name: str = "Ana"):
    return client.post("/api/auth/register", json={"name": name, "email": email, "password": password})


def login(client, password: str, email: str = "ana@example.com"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def activate(db, email: str = "ana@example.com") -> None:
    """Mark a registered user ACTIVE, as a confirmed link would."""
    from sqlalchemy import update

    from app.models.user import USER_STATUS_ACTIVE, User

    db.execute(update(User).where(User.email == email).values(status=USER_STATUS_ACTIVE))
    db.commit()
