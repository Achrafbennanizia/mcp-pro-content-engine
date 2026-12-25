"""Small stdlib HTTP helper. Redirects are not followed, so tokens never reach another host."""
import json, urllib.error, urllib.parse, urllib.request

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

_opener = urllib.request.build_opener(_NoRedirect)

def call(method, url, headers=None, body=None, form=None, json_body=None, timeout=600):
    """Returns (headers, parsed JSON or {}). Error messages never include the URL or headers."""
    headers = dict(headers or {})
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if json_body is not None:
        body = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json; charset=UTF-8"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with _opener.open(request, timeout=timeout) as response:
            raw, status, got = response.read(), response.status, response.headers
    except urllib.error.HTTPError as error:
        raw, status, got = error.read(), error.code, error.headers
    host = urllib.parse.urlsplit(url).hostname
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    # 201 done, 206 chunk accepted (TikTok)
    if status not in (200, 201, 206):
        raise RuntimeError(f"{host} answered {status}: {raw[:300].decode(errors='replace')}")
    return got, data

def upload_url(url, allowed_suffixes):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(allowed_suffixes):
        raise RuntimeError(f"refusing to upload to unexpected host {parts.hostname}")
    return url
