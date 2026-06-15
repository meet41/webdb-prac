import hashlib
import hmac as hmac_lib
import base64
from fastapi import Request, HTTPException
from app.modules.sources.models import Source


async def validate_source_auth(request: Request, source: Source, raw_body: bytes):
    auth_type = source.auth_type or "none"
    auth_config = source.auth_config or {}

    if auth_type == "none":
        return

    elif auth_type == "secret_key":
        incoming = request.headers.get("X-Webhook-Secret", "")
        if not incoming or not hmac_lib.compare_digest(incoming, auth_config.get("secret", "")):
            raise HTTPException(status_code=401,detail="Invalid secret key")

    elif auth_type == "hmac":
        algorithm   = auth_config.get("algorithm", "sha256")
        header_name = auth_config.get("header", "X-Signature")
        incoming_sig = request.headers.get(header_name, "")
        if not incoming_sig:
            raise HTTPException(status_code=401,detail=f"Missing signature header '{header_name}'")

        digest_map = {"sha256": hashlib.sha256, "sha1": hashlib.sha1, "sha512": hashlib.sha512}
        digest_fn  = digest_map.get(algorithm)
        if not digest_fn:
            raise HTTPException(status_code=401,detail="Unsupported HMAC algorithm configured on source")

        expected     = hmac_lib.new(auth_config["secret"].encode(), raw_body, digest_fn).hexdigest()
        clean_incoming = incoming_sig.split("=", 1)[-1] if "=" in incoming_sig else incoming_sig
        if not hmac_lib.compare_digest(expected, clean_incoming):
            raise HTTPException(status_code=401,detail="HMAC signature mismatch")

    elif auth_type == "basic_auth":
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.lower().startswith("basic "):
            raise HTTPException(status_code=401,detail="Missing or invalid Basic Auth header")
        try:
            decoded  = base64.b64decode(auth_header[6:]).decode()
            username, password = decoded.split(":", 1)
        except Exception:
            raise HTTPException(status_code=401,detail="Malformed Basic Auth header")
        if not hmac_lib.compare_digest(username, auth_config.get("username", "")) or not hmac_lib.compare_digest(password, auth_config.get("password", "")):
            raise HTTPException(status_code=401,detail="Invalid Basic Auth credentials")

    elif auth_type == "bearer_token":
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.lower().startswith("bearer "):
            raise HTTPException(status_code=401,detail="Missing or invalid Bearer token")
        token = auth_header[7:]
        if not hmac_lib.compare_digest(token, auth_config.get("token", "")):
           raise HTTPException(status_code=401,detail="Invalid bearer token")

    elif auth_type == "api_key":
        header_name = auth_config.get("header", "X-Api-Key")
        incoming    = request.headers.get(header_name, "")
        if not incoming or not hmac_lib.compare_digest(incoming, auth_config.get("value", "")):
            raise HTTPException(status_code=401,detail=f"Invalid API key in header '{header_name}'")

    else:
        raise HTTPException(status_code=401,detail=f"Unknown auth_type '{auth_type}'")
