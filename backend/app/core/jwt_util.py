import jwt

from app.core.config import Settings


def verify_jwt_secret(settings: Settings) -> None:
    """Round-trip encode/decode to ensure JWT_SECRET is usable (PyJWT in stack)."""
    token = jwt.encode({"v": 1}, settings.jwt_secret, algorithm="HS256")
    jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
