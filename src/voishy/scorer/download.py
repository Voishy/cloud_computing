"""Fetch the model files while the Docker image is built: python -m voishy.scorer.download"""

from huggingface_hub import hf_hub_download
from voishy_scoring.methods import phoneme
from voishy_scoring.phoneme.weights import fetch

if __name__ == "__main__":
    fetch(phoneme.WEIGHTS_URL, phoneme.WEIGHTS_SHA256, phoneme.CACHE)
    for name in ("config.json", "vocab.json", "pytorch_model.bin"):
        hf_hub_download(phoneme.BASE, name, revision=phoneme.BASE_REVISION)
