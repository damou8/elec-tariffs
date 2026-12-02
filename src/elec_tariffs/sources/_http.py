"""Read HTTP answers up to a size, so a server can't fill the memory."""

import json
from typing import Any, Final

import aiohttp

MAX_BODY: Final = 8 * 1024 * 1024
"""The largest answer read, in bytes. The largest file, the CRE's spreadsheet,
is well under a megabyte."""

_CHUNK: Final = 64 * 1024


class BodyTooLargeError(ValueError):
    """An answer is larger than `MAX_BODY`."""


async def read_body(response: aiohttp.ClientResponse) -> bytes:
    """Return the body of an answer; raise BodyTooLargeError beyond `MAX_BODY`."""
    limit = MAX_BODY
    too_large = f"The answer is larger than {limit // (1024 * 1024)} MB"
    if response.content_length is not None and response.content_length > limit:
        raise BodyTooLargeError(too_large)
    body = bytearray()
    # Without a length, or with a false one, stop reading past the limit.
    async for chunk in response.content.iter_chunked(_CHUNK):
        body += chunk
        if len(body) > limit:
            raise BodyTooLargeError(too_large)
    return bytes(body)


async def read_json(response: aiohttp.ClientResponse) -> Any:
    """Return the JSON of an answer; raise ValueError if it isn't JSON or too large."""
    return json.loads(await read_body(response))
