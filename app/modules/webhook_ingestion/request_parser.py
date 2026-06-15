import json
from fastapi import Request

async def parse_request(request: Request):
    headers = dict(request.headers)
    raw_body = await request.body()
    content_type = headers.get("content-type", "")
    try:
        if "application/json" in content_type:
            payload = json.loads(raw_body)
        else:
            try:
                payload = json.loads(raw_body)
            except Exception:
                payload = raw_body.decode(errors="replace")
    except Exception:
        payload = raw_body.decode(errors="replace")

    return headers, raw_body, payload
