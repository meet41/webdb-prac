import hashlib
import hmac as hmac_lib
import base64
import json
import os
from fastapi import FastAPI, Request, HTTPException
from datetime import datetime, timezone
from app.database import webhooks_collection
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Destination App")


# ──────────────────────────────────────────────
# READ AUTH CONFIG FROM .env
# ──────────────────────────────────────────────

AUTH_CONFIG = {
    "auth_type": os.getenv("AUTH_TYPE", "none"),
    "token":     os.getenv("TOKEN"),
    "username":  os.getenv("uname"),
    "password":  os.getenv("PASSWORD"),
    "header":    os.getenv("HEADER"),
    "value":     os.getenv("VALUE"),
    "secret":    os.getenv("SECRET"),
    "algorithm": os.getenv("ALGORITHM", "sha256"),
}


# ──────────────────────────────────────────────
# AUTH VERIFIERS
# ──────────────────────────────────────────────

def verify_basic_auth(request: Request):
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Basic "):
        raise HTTPException(status_code=401, detail="Missing Basic auth header")
    decoded = base64.b64decode(auth_header[6:]).decode()
    username, _, password = decoded.partition(":")
    if username != AUTH_CONFIG.get("username") or password != AUTH_CONFIG.get("password"):
        print(AUTH_CONFIG.get("username"))
        raise HTTPException(status_code=401, detail="Invalid Basic auth credentials")


def verify_bearer_token(request: Request):
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    if auth_header[7:] != AUTH_CONFIG.get("token"):
        raise HTTPException(status_code=401, detail="Invalid Bearer token")


def verify_api_key(request: Request):
    header_name = AUTH_CONFIG.get("header", "X-Api-Key")
    if request.headers.get(header_name) != AUTH_CONFIG.get("value"):
        raise HTTPException(status_code=401, detail=f"Invalid API key in header '{header_name}'")


def verify_custom_header(request: Request):
    header_name = AUTH_CONFIG.get("header")
    if request.headers.get(header_name) != AUTH_CONFIG.get("value"):
        raise HTTPException(status_code=401, detail=f"Invalid custom header '{header_name}'")


def verify_hmac(request: Request, raw_body: bytes):
    algorithm   = AUTH_CONFIG.get("algorithm", "sha256")
    secret      = AUTH_CONFIG.get("secret", "")
    header_name = AUTH_CONFIG.get("header", "X-Signature")
    digest_map  = {"sha256": hashlib.sha256, "sha1": hashlib.sha1, "sha512": hashlib.sha512}
    digest_fn   = digest_map.get(algorithm, hashlib.sha256)
    expected    = f"{algorithm}=" + hmac_lib.new(secret.encode(), raw_body, digest_fn).hexdigest()
    actual      = request.headers.get(header_name, "")
    if not hmac_lib.compare_digest(expected, actual):
        raise HTTPException(status_code=401, detail="HMAC signature mismatch")


def verify_auth(request: Request, raw_body: bytes):
    auth_type = AUTH_CONFIG.get("auth_type", "none")
    if auth_type == "none":
        pass
    elif auth_type == "basic_auth":
        verify_basic_auth(request)
    elif auth_type == "bearer_token":
        verify_bearer_token(request)
    elif auth_type == "api_key":
        verify_api_key(request)
    elif auth_type == "custom_header":
        verify_custom_header(request)
    elif auth_type == "hmac":
        verify_hmac(request, raw_body)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown auth_type: {auth_type}")


# ──────────────────────────────────────────────
# ROUTES
# ──────────────────────────────────────────────

@app.post("/receive")
async def receive_webhook(request: Request):
    print(request.headers)
    raw_body = await request.body()
    print(raw_body)
    # verify auth — raises 401 if it fails
    verify_auth(request, raw_body)
    print(raw_body)
    try:
        payload = json.loads(raw_body)
    except Exception:
        payload = raw_body.decode()

    doc = {
        "received_at": datetime.now(timezone.utc),
        "headers":     dict(request.headers),
        "payload":     payload,
        "auth_type":   AUTH_CONFIG.get("auth_type", "none"),
    }
    result = await webhooks_collection.insert_one(doc)
    return {"status": "stored", "id": str(result.inserted_id)}


@app.get("/received")
async def list_received(limit: int = 20):
    cursor = webhooks_collection.find().sort("received_at", -1).limit(limit)
    items  = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        items.append(doc)
    return {"total": len(items), "items": items}


@app.delete("/received")
async def clear_received():
    result = await webhooks_collection.delete_many({})
    return {"deleted": result.deleted_count}

@app.api_route("/webhooks",methods=["POST"])
async def receive(request:Request):
    print("received")
    return True