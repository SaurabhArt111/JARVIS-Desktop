# -*- coding: utf-8 -*-
"""Image generation through the Hugging Face inference API (called on demand)."""
import asyncio
import os
import re
from random import randint

import requests
from PIL import Image

from Backend import Config
from Backend.Config import DATA_DIR, log

API_URL = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
IMAGE_FOLDER = DATA_DIR / "Images"
IMAGE_FOLDER.mkdir(parents=True, exist_ok=True)


async def _query(payload):
    headers = {"Authorization": f"Bearer {Config.get('HuggingFaceAPIKey')}"}
    try:
        r = await asyncio.to_thread(requests.post, API_URL, headers=headers, json=payload, timeout=90)
        r.raise_for_status()
        return r.content
    except Exception as e:
        log.warning("image API error: %s", e)
        return None


async def _generate(prompt):
    fmt = f"{prompt}, 4K, sharp, ultra high detail, high resolution"
    blobs = await asyncio.gather(*[_query({"inputs": f"{fmt}, seed={randint(0, 10**6)}"}) for _ in range(4)])
    safe = re.sub(r"[^\w\-]+", "_", prompt)[:50]
    paths = []
    for i, b in enumerate(blobs, 1):
        if b:
            p = IMAGE_FOLDER / f"{safe}_{randint(1000, 9999)}_{i}.jpg"   # unique name, never overwrite
            p.write_bytes(b)
            paths.append(p)
    return paths


def GenerateImages(prompt: str):
    paths = asyncio.run(_generate(prompt))
    for p in paths:
        try:
            Image.open(p).show()
        except Exception as e:
            log.warning("cannot show %s: %s", p, e)
    return paths
