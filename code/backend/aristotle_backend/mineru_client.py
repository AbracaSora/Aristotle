"""MinerU v4. One explicitly approved file per batch. No uploads on retry."""

import asyncio
import json
import os
import re
from uuid import uuid4

import httpx
from fastapi import HTTPException

from .job_lifecycle import MINERU_REQUEST_TIMEOUT, MINERU_TIMEOUT

API = "https://mineru.net/api/v4"
UPLOAD = "mineru.oss-cn-shanghai.aliyuncs.com"
DOWNLOAD = "cdn-mineru.openxlab.org.cn"
INTERVAL = 3
MAX_ZIP = 64 * 1024 * 1024
ENGINE = "mineru-pipeline"


def token():
    return os.getenv("ARISTOTLE_MINERU_TOKEN", "").strip()


def checked_url(value, host):
    url = httpx.URL(value)
    if url.scheme != "https" or url.host != host or url.port is not None:
        raise ValueError("unexpected storage location")
    if url.userinfo or url.fragment:
        raise ValueError("unexpected URL fields")
    return url


async def exchange(transport, request, limit):
    # Direct transport avoids client INFO logs containing presigned storage URLs.
    async with asyncio.timeout(MINERU_REQUEST_TIMEOUT):
        response = await transport.handle_async_request(request)
        try:
            if response.status_code == 429:
                raise HTTPException(429, "MinerU 请求过于频繁，请稍后再试")
            if not response.is_success:
                raise HTTPException(502, "MinerU 请求失败，请检查服务配置或改用本地解析")
            return await read_bounded(response, limit)
        finally:
            await response.aclose()


async def read_bounded(response, limit):
    result = bytearray()
    async for chunk in response.aiter_bytes():
        if len(result) + len(chunk) > limit:
            raise HTTPException(413, "MinerU 返回数据超过限制")
        result.extend(chunk)
    return result


async def control(transport, path, payload=None):
    headers = {"Authorization": "Bearer " + token()}
    request = httpx.Request("POST" if payload else "GET", API + path, json=payload, headers=headers)
    result = json.loads(await exchange(transport, request, 128 * 1024))
    if result["code"] != 0:
        raise HTTPException(502, "MinerU 未接受请求，请检查授权和解析额度")
    return result["data"]


async def poll(transport, batch, identity):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", batch):
        raise ValueError("invalid batch")
    while True:
        data = await control(transport, "/extract-results/batch/" + batch)
        (row,) = data["extract_result"]
        state = row["state"]
        if state == "done":
            if row["data_id"] != identity:
                raise ValueError("unexpected result")
            url = checked_url(row["full_zip_url"], DOWNLOAD)
            return await exchange(transport, httpx.Request("GET", url), MAX_ZIP)
        if state not in ("waiting-file", "pending", "running", "converting"):
            raise HTTPException(502, "MinerU 解析失败，请检查文件或改用本地解析")
        await asyncio.sleep(INTERVAL)


async def transfer(pdf):
    identity = uuid4().hex
    body = {
        "files": [{"name": "notes.pdf", "data_id": identity, "is_ocr": False}],
        "model_version": "pipeline",
        "enable_table": True,
        "enable_formula": True,
        "language": "ch",
    }
    async with asyncio.timeout(MINERU_TIMEOUT), httpx.AsyncHTTPTransport(trust_env=False) as transport:
        grant = await control(transport, "/file-urls/batch", body)
        (link,) = grant["file_urls"]
        url = checked_url(link, UPLOAD)
        await exchange(transport, httpx.Request("PUT", url, content=pdf), 65536)
        return await poll(transport, grant["batch_id"], identity)


def download(pdf):
    if not token():
        raise HTTPException(503, "导入服务未配置 MinerU，请改用本地解析")
    try:
        return asyncio.run(transfer(pdf))
    except (TimeoutError, httpx.TimeoutException):
        raise HTTPException(408, "MinerU 请求超时，请稍后重试或改用本地解析") from None
    except (httpx.HTTPError, httpx.InvalidURL, KeyError, TypeError, ValueError):
        raise HTTPException(502, "MinerU 连接或响应异常，未保存资料") from None
