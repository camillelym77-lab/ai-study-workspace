"""Fetch and verify the exact GGUF blobs used in the local acceptance."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

MODELS = {
    "qwen.gguf": ("ai/qwen3", "bc20a678e17fd8065b2d6663bc9bb33edd54b8042a9768132b48c3b8f9e1fb87"),
    "nomic.gguf": ("ai/nomic-embed-text-v1.5", "f7af6f66802f4df86eda10fe9bbcfc75c39562bed48ef6ace719a251cf1c2fdb"),
}


def download(directory, filename, repository, digest):
    query = urlencode({"service": "registry.docker.io", "scope": f"repository:{repository}:pull"})
    with urlopen(f"https://auth.docker.io/token?{query}", timeout=30) as response:
        token = json.load(response)["token"]
    url = f"https://registry-1.docker.io/v2/{repository}/blobs/sha256:{digest}"
    request = Request(url)
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    temp = directory / (filename + ".partial")
    sha = hashlib.sha256()
    try:
        with urlopen(request, timeout=60) as response, temp.open("wb") as output:
            while block := response.read(1024 * 1024):
                sha.update(block)
                output.write(block)
        if sha.hexdigest() != digest:
            raise RuntimeError(f"Unexpected digest for {filename}")
        target = directory / filename
        os.replace(temp, target)
        target.chmod(0o644)
        print(f"{filename}: verified")
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    models = Path(__file__).resolve().parent / "models"
    models.mkdir(mode=0o755, exist_ok=True)
    for name, (repo, digest) in MODELS.items():
        download(models, name, repo, digest)
