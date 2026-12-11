"""Submit one reviewed Scientific AI stage and verify its owner artifacts."""

import base64
import binascii
import hashlib
from html import unescape
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import sys
import time
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import unquote_to_bytes, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID


class Transient(Exception):
    pass


class ArtifactForbidden(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


def https_url(value, *, origin=False):
    parts = urlsplit(value)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.fragment
            or origin and (parts.path not in ("", "/") or parts.query)):
        raise ValueError("Use an authorized HTTPS URL")
    return value.rstrip("/") if origin else value


def token():
    file = os.environ.get("SCIENTIFIC_AI_TOKEN_FILE")
    value = Path(file).read_text().strip() if file else os.environ.get("SCIENTIFIC_AI_TOKEN", "")
    if not value or not re.fullmatch(r"[A-Za-z0-9_.~+/-]+={0,2}", value):
        raise ValueError("Load the approved Scientific AI bearer or rotating token file")
    return value


def open_request(request, *, refresh_link=False, api_error=False):
    try:
        return build_opener(NoRedirect).open(request, timeout=45)
    except HTTPError as error:
        code = error.code
        transient = code in {408, 425, 429, 500, 502, 503, 504}
        fields = {}
        with error:
            content_type = (error.headers or {}).get("Content-Type", "").split(";", 1)[0].strip().lower()
            if (api_error and (transient or code in {409, 422}) and error.geturl() == request.full_url
                    and content_type == "application/json"):
                try:
                    raw = error.read((16 << 10) + 1)
                    if len(raw) <= 16 << 10:
                        body = json.loads(raw)
                        if isinstance(body, dict):
                            fields = error_fields(body.get("error"))
                except (OSError, ValueError, RecursionError, http.client.HTTPException):
                    pass
        if refresh_link and code == 403:
            raise ArtifactForbidden from None
        if transient and fields.get("retryable") is not False:
            raise Transient(f"Temporary HTTP {code}") from None
        message = f"Request rejected with HTTP {code}"
        if fields:
            message += " " + json.dumps(fields, separators=(",", ":"))
        raise ValueError(message) from None
    except URLError as error:
        if isinstance(error.reason, ssl.SSLError):
            raise ValueError("HTTPS certificate or protocol validation failed") from None
        raise Transient("Service connection failed") from None


def api(method, path, payload=None, key=None, *, asynchronous=False):
    base = https_url(os.environ["SCIENTIFIC_AI_URL"], origin=True)
    headers = {"Authorization": "Bearer " + token(), "Accept": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    if asynchronous:
        headers["Prefer"] = "respond-async"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(payload, allow_nan=False).encode()
    with open_request(Request(base + path, method=method, headers=headers, data=payload), api_error=True) as response:
        raw = response.read((64 << 20) + 1)
    if len(raw) > 64 << 20:
        raise ValueError("The result manifest exceeds the expected size")
    return json.loads(raw)


def run_id(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("The service did not return a canonical Scientific AI run ID")
    return value


def wait(identifier, seconds, *, interactive=False):
    deadline = time.monotonic() + seconds
    poll = min(60, max(1, int(os.environ.get("SCIENTIFIC_AI_POLL_SECONDS", "15"))))
    path = f"/v1/{'interactive' if interactive else 'runs'}/{identifier}"
    while time.monotonic() < deadline:
        try:
            status = api("GET", path)
        except Transient:
            pass
        else:
            if status["run_id"] != identifier:
                raise ValueError("Status belongs to another run")
            if status["phase"] in {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT", "PAUSED"}:
                return status
        time.sleep(min(poll, max(0, deadline - time.monotonic())))
    raise ValueError("Wait limit reached. Reattach with the original submission key to check the remote run")


URL = re.compile(
    rb"""(?:\b[a-z][a-z0-9+.-]{0,31}:|(?<![a-z0-9/\\]))(?:\\?/){2}(?:\\u[0-9a-f]{4}|\\/|[^\\\s"'<>`])+""", re.IGNORECASE
)
LOCATION = re.compile(
    rb"""(?im)((?<![a-z0-9_-])(?:[<>][ \t]*)?(?:content-)?location[ \t]*:[ \t]*|["'](?:content-)?location["']\s*:\s*["'])([^\s"'<>\x60]+)"""
)
SEPARATOR = re.compile(rb"\?|#(?![0-9]+;|x[0-9a-f]+;)|\\u003[fF]|\\u0023", re.IGNORECASE)
ENCODED_SEPARATOR = re.compile(rb"\\u(0023|0026|003d|003f)", re.IGNORECASE)
DIAGNOSTIC_ADDRESS = re.compile(r"""(?:\\?/){2}|(?<![a-z0-9_-])(?:content-)?location(?:\\?["'])?\s*:""", re.IGNORECASE)
DIAGNOSTIC_WHITESPACE = re.compile(r"\s+|\\(?:[nrt]|u000[9ad])|%0[9ad]", re.IGNORECASE)
SECRET_KEY = re.compile(rb"(?:^|[-_])(?:signature|sig|token|jwt|sas|credential)(?:$|[-_])")
SECRET_KEYS = {b"apikey", b"api_key", b"api-key", b"authorization", b"awsaccesskeyid",
               b"googleaccessid", b"private_token", b"accesstoken", b"idtoken",
               b"authtoken", b"securitytoken", b"sessiontoken", b"refreshtoken"}
JWT_CANDIDATE = re.compile(
    rb"(?<![a-zA-Z0-9_.-])([a-zA-Z0-9_-]{2,2048})(?:\.[a-zA-Z0-9_-]*){2,4}(?![a-zA-Z0-9_.-])"
)


def has_jwt(query):
    for token in JWT_CANDIDATE.finditer(query):
        header = token[1]
        try:
            claims = json.loads(base64.urlsafe_b64decode(header + b"=" * (-len(header) % 4)))
        except (binascii.Error, ValueError, RecursionError):
            continue
        if isinstance(claims, dict) and isinstance(claims.get("alg"), str):
            return True
    return False


def redact_address(url):
    separator = SEPARATOR.search(url)
    if separator is None:
        return url
    query = ENCODED_SEPARATOR.sub(lambda item: bytes([int(item[1], 16)]), url[separator.start():])
    query = unquote_to_bytes(query)
    for separator_text in (b"&amp;", b"&#38;", b"&#x26;"):
        query = query.replace(separator_text, b"&")
    keys = (part.partition(b"=")[0] for part in re.split(rb"[?&#;]", query.lower()) if b"=" in part)
    if any(key in SECRET_KEYS or SECRET_KEY.search(key) for key in keys) or has_jwt(query):
        return url[:separator.start()]
    return url


def redact(data):
    # A wrapped credential can extend beyond the URL or Location match. Use the
    # folded field only to detect it and omit the original field before output.
    decoded = unescape(data.decode("utf-8", errors="surrogatepass"))
    address = DIAGNOSTIC_ADDRESS.search(decoded)
    tail = decoded[address.start():] if address else decoded
    folded = DIAGNOSTIC_WHITESPACE.sub("", tail)
    if folded != tail and DIAGNOSTIC_ADDRESS.search(folded):
        probe = folded.encode("utf-8", errors="surrogatepass")
        if redact_address(probe) != probe:
            return b"Authenticated URL diagnostic omitted"
    data = URL.sub(lambda match: redact_address(match[0]), data)
    return LOCATION.sub(lambda match: match[1] + redact_address(match[2]), data)


def diagnostic_text(value):
    return redact(value.encode("utf-8", errors="surrogatepass")).decode("utf-8", errors="surrogatepass")


def error_fields(detail):
    if not isinstance(detail, dict):
        return {}
    text_fields = ("code", "message", "next_action", "field", "rule", "stage_id", "correlation_id")
    public = {name: diagnostic_text(detail[name])[:2048] for name in text_fields
              if isinstance(detail.get(name), str)}
    if "retryable" in detail and (detail["retryable"] is None or type(detail["retryable"]) is bool):
        public["retryable"] = detail["retryable"]
    return public


def terminal_diagnostic(status):
    summary = f"Scientific AI run {status['run_id']} ended in {status['phase']}"
    fields = error_fields(status.get("error"))
    return f"{summary} {json.dumps(fields, separators=(',', ':'))}" if fields else summary


def stage_request(spec):
    if set(spec) != {"runtime", "request", "outputs"} or spec["runtime"] not in {"batch", "inference", "interactive"}:
        raise ValueError("Declare the stage runtime, versioned request and exact outputs")
    body = spec["request"]
    if any(not isinstance(body[field], str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", body[field])
           for field in ("model", "workflow")) or not isinstance(body["version"], str) or not body["version"]:
        raise ValueError("Declare a model, workflow and exact version")
    outputs = spec["outputs"]
    if (not isinstance(outputs, list) or not outputs or any(
            not isinstance(name, str) or not re.fullmatch(r"data/(?:[\w.-]+/)*[\w.-]+", name, re.ASCII)
            or {".", ".."}.intersection(name.split("/")) for name in outputs)
            or len(outputs) != len(set(outputs))):
        raise ValueError("Declare distinct, safe owner-artifact paths under data/")
    return spec["runtime"], body, set(outputs)


def artifact_identity(item):
    expected, size = item["sha256"], item["size_bytes"]
    if not re.fullmatch("[a-f0-9]{64}", expected) or type(size) is not int or size < 0:
        raise ValueError("Invalid artifact checksum or size")
    if ("media_type" in item and (not isinstance(item["media_type"], str) or not re.fullmatch(
            r"[!#$%&'*+.^_`|~0-9A-Za-z-]+/[!#$%&'*+.^_`|~0-9A-Za-z-]+", item["media_type"]))):
        raise ValueError("Invalid artifact media type")
    return expected, size


def artifact_descriptor(item):
    """Stable owner-file metadata, without its short-lived download credential."""
    expected, size = artifact_identity(item)
    return {"path": item["path"], "sha256": expected, "size_bytes": size,
            **({"media_type": item["media_type"]} if "media_type" in item else {})}


def check_artifact(source, expected, size, target=None):
    digest, count = hashlib.sha256(), 0
    while block := source.read(1 << 20):
        count += len(block)
        if count > size:
            raise ValueError("Artifact byte count mismatch")
        digest.update(block)
        if target is not None:
            target.write(block)
    if target is not None and count < size and source.headers.get("Content-Length") == str(size):
        raise Transient("Artifact transfer ended before the verified size")
    if count != size or digest.hexdigest() != expected:
        raise ValueError("Artifact checksum or byte count mismatch")


def download(item, destination, *, refresh_link=False):
    expected, size = artifact_identity(item)
    temporary = None
    try:
        # This is a signed owner URL; never send the Scientific AI bearer.
        request = Request(https_url(item["download_url"]))
        with open_request(request, refresh_link=refresh_link) as source, NamedTemporaryFile(dir=destination.parent, delete=False) as target:
            temporary = Path(target.name)
            check_artifact(source, expected, size, target)
        temporary.replace(destination)
        return artifact_descriptor(item)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def artifact_manifest(identifier, expected):
    result = api("GET", f"/v1/runs/{identifier}/artifacts")
    if result["run_id"] != identifier:
        raise ValueError("Artifacts do not belong to the submitted run")
    selected = [item for item in result["files"] if item["path"] in expected]
    if len(selected) != len(expected) or {item["path"] for item in selected} != expected:
        raise ValueError("Missing or duplicate scientific output in the verified artifact manifest")
    return {item["path"]: item for item in selected}


def verify(request_file):
    _, _, expected = stage_request(json.loads(request_file.read_text()))
    identifier = run_id(Path("sciai-run-id.txt").read_text().strip())
    manifest = json.loads(Path("verified-manifest.json").read_text())
    if manifest["run_id"] != identifier:
        raise ValueError("Cached manifest belongs to another run")
    files = manifest["files"]
    directory = Path("outputs")
    paths = {path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file()}
    if len(files) != len(expected) or {file["path"] for file in files} != expected or paths != expected:
        raise ValueError("Cached scientific outputs do not match the declared files")
    for item in files:
        with (directory / item["path"]).open("rb") as source:
            check_artifact(source, *artifact_identity(item))


def run(request_file):
    runtime, body, expected = stage_request(json.loads(request_file.read_text()))
    key = os.environ["SCIENTIFIC_AI_SUBMISSION_KEY"]
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", key):
        raise ValueError("Provide a stable submission key of 1–200 letters, digits, or ._:-")
    if runtime == "batch":
        submitted = api("POST", "/v1/runs", body, key)
    else:
        model, workflow = body.pop("model"), body.pop("workflow")
        if runtime == "interactive":
            submitted = api("POST", f"/v1/interactive/{model}/{workflow}/start", body, key)
        else:
            submitted = api("POST", f"/v1/inference/{model}/{workflow}", body, key, asynchronous=True)["run"]
    identifier = run_id(submitted["run_id"])
    Path("sciai-run-id.txt").write_text(identifier + "\n")
    if runtime == "interactive":
        print(f"Scientific AI session {identifier}", flush=True)
    status = wait(identifier, 14 * 24 * 60 * 60 + 600, interactive=runtime == "interactive")
    if status["phase"] != "SUCCEEDED":
        raise ValueError(terminal_diagnostic(status))
    selected = artifact_manifest(identifier, expected)
    destination = Path("outputs")
    destination.mkdir(exist_ok=True)
    verified = []
    for name in tuple(selected):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            downloaded = download(selected[name], path, refresh_link=True)
        except ArtifactForbidden:
            refreshed = artifact_manifest(identifier, expected)
            if any(artifact_descriptor(refreshed[key]) != artifact_descriptor(selected[key]) for key in expected):
                raise ValueError("Scientific output changed while refreshing its download link")
            selected = refreshed
            downloaded = download(selected[name], path)
        verified.append(downloaded)
    Path("verified-manifest.json").write_text(json.dumps({"run_id": identifier, "files": verified}) + "\n")


def cancel(identifier_file, *, interactive=False):
    identifier = run_id(identifier_file.read_text().strip())
    if interactive:
        result = api("DELETE", f"/v1/interactive/{identifier}")
    else:
        result = api("POST", f"/v1/runs/{identifier}/cancel")
    if result["run_id"] != identifier:
        raise ValueError("Cancellation response belongs to another run")
    status = wait(identifier, 600, interactive=interactive)
    if status["phase"] != "CANCELLED":
        raise ValueError(f"{terminal_diagnostic(status)} while cancellation was requested")


if __name__ == "__main__":
    os.umask(0o077)
    arguments = sys.argv[1:]
    if arguments == ["preflight-origin"]:
        try:
            origin = https_url(os.environ.get("SCIENTIFIC_AI_URL", ""), origin=True)
            parts = urlsplit(origin)
            host = parts.hostname
            authority = f"[{host}]" if parts.netloc.startswith("[") else host
            if parts.port is not None:
                authority += ":" + parts.netloc.rsplit(":", 1)[1]
            if (origin.lower() != f"https://{authority}" or not origin.isprintable()
                    or re.search(r"[%\\\s]", origin)):
                raise ValueError
        except ValueError:
            print("Set SCIENTIFIC_AI_URL to a bare HTTPS origin", file=sys.stderr)
            sys.exit(65)
        print(origin)
        sys.exit(0)
    if len(arguments) != 2 or arguments[0] not in {"run", "verify", "cancel", "cancel-interactive"}:
        sys.exit("Usage: client.py preflight-origin | {run,verify} REQUEST_JSON | {cancel,cancel-interactive} RUN_ID_FILE")
    try:
        command, path = arguments[0], Path(arguments[1])
        if command == "run":
            run(path)
        elif command == "verify":
            verify(path)
        else:
            cancel(path, interactive=command == "cancel-interactive")
    except Transient as error:
        print(diagnostic_text(str(error)), file=sys.stderr)
        sys.exit(75)
    except (TimeoutError, ConnectionError, http.client.HTTPException):
        print("Temporary service transport failure", file=sys.stderr)
        sys.exit(75)
    except (OSError, ValueError, KeyError, TypeError) as error:
        message = str(error) if type(error) is ValueError else "Invalid run request, response, or local file"
        print(diagnostic_text(message), file=sys.stderr)
        sys.exit(65)
