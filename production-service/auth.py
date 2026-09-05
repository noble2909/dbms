import base64
import hmac
import hashlib
import json
import time
from functools import wraps
from flask import request, jsonify, g
from config import Config

# Sample users matching schema.sql
SAMPLE_USERS = [
    {"user_id": 1, "name": "Alice Johnson", "email": "alice.manager@carplant.com", "role": "manager"},
    {"user_id": 2, "name": "Bob Smith", "email": "bob.sales@autoprime.com", "role": "salesperson"},
    {"user_id": 3, "name": "Carol White", "email": "carol.sales@drivezone.com", "role": "salesperson"},
    {"user_id": 4, "name": "David Brown", "email": "david.worker@carplant.com", "role": "factory_worker"},
    {"user_id": 5, "name": "Eva Green", "email": "eva.worker@carplant.com", "role": "factory_worker"},
    {"user_id": 6, "name": "Frank Lee", "email": "frank.worker@carplant.com", "role": "factory_worker"},
]

def _b64url_encode(data: bytes) -> str:
    """Base64 URL-safe encoding without padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("utf-8")

def _b64url_decode(data: str) -> bytes:
    """Base64 URL-safe decoding with padding restored."""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("utf-8"))

def generate_jwt(user: dict) -> str:
    """Generate a standard HS256 signed JWT token."""
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    exp = now + (Config.JWT_EXPIRATION_HOURS * 3600)

    payload = {
        "user_id": user["user_id"],
        "name": user.get("name", ""),
        "email": user["email"],
        "role": user["role"].lower().replace(" ", "_"),
        "iat": now,
        "exp": exp
    }

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")

    signature = hmac.new(
        Config.JWT_SECRET_KEY.encode("utf-8"),
        signing_input,
        hashlib.sha256
    ).digest()

    sig_b64 = _b64url_encode(signature)
    return f"{header_b64}.{payload_b64}.{sig_b64}"

def decode_jwt(token: str) -> dict:
    """Decode and verify a standard HS256 JWT token."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid JWT token format.")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")

    expected_sig = hmac.new(
        Config.JWT_SECRET_KEY.encode("utf-8"),
        signing_input,
        hashlib.sha256
    ).digest()

    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Invalid JWT signature.")

    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    now = int(time.time())
    if payload.get("exp") and payload["exp"] < now:
        raise ValueError("JWT token has expired.")

    return payload

def find_user(identifier: str):
    """Find a test user by email or role."""
    ident = identifier.strip().lower()
    for u in SAMPLE_USERS:
        if u["email"].lower() == ident:
            return u
        if u["role"].lower() == ident:
            return u
        if u["name"].lower() == ident:
            return u
    return None

def jwt_required(fn):
    """Decorator to enforce a valid JWT Bearer token in the request header."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Missing or invalid Authorization header. Format: 'Bearer <token>'"}), 401

        token = auth_header[7:].strip()
        try:
            payload = decode_jwt(token)
            g.current_user = payload
        except Exception as exc:
            return jsonify({"error": "Unauthorized", "detail": str(exc)}), 401

        return fn(*args, **kwargs)
    return wrapper

def roles_required(*allowed_roles):
    """Decorator to enforce role-based access control."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = getattr(g, "current_user", None)
            if not user:
                return jsonify({"error": "Unauthorized", "detail": "User context not found."}), 401

            user_role = user.get("role", "").lower().replace(" ", "_")
            normalized_allowed = [r.lower().replace(" ", "_") for r in allowed_roles]

            if user_role not in normalized_allowed:
                return jsonify({
                    "error": "Forbidden",
                    "detail": f"User with role '{user_role}' is not authorized. Allowed roles: {', '.join(normalized_allowed)}"
                }), 403

            return fn(*args, **kwargs)
        return wrapper
    return decorator
