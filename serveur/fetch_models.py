"""Télécharge les modèles du moteur vocal Sauti depuis Hugging Face (une seule fois).

Variables :
  SAUTI_MODELS  dossier de destination (défaut /models)
  SAUTI_ASR     1b (défaut, le plus précis, 1,03 Go) ou 300m (rapide, 365 Mo)
  SAUTI_MT      none (défaut), nllb-600m (0,6 Go) ou nllb-1.3b (1,4 Go)
                Attention : NLLB-200 est publié sous licence CC BY-NC 4.0 (usage non commercial).
"""
import os
import sys

from huggingface_hub import hf_hub_download

ROOT = os.environ.get("SAUTI_MODELS", "/models")
ASR = {
    "1b": ("csukuangfj2/sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-v2-int8-2026-02-05", "omnilingual-asr-1B-ctc-v2-int8"),
    "300m": ("csukuangfj/sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12", "omnilingual-asr-300M-ctc-int8"),
}
MT = {
    "nllb-600m": ("JustFrederik/nllb-200-distilled-600M-ct2-int8", "nllb-200-distilled-600M"),
    "nllb-1.3b": ("JustFrederik/nllb-200-distilled-1.3B-ct2-int8", "nllb-200-distilled-1.3B"),
}


def fetch(repo: str, files: list[str], dest: str, name: str):
    os.makedirs(dest, exist_ok=True)
    for f in files:
        if not os.path.exists(os.path.join(dest, f)):
            print(f"téléchargement {repo}/{f} …", flush=True)
            hf_hub_download(repo, f, local_dir=dest)
    with open(os.path.join(dest, "NAME"), "w", encoding="utf-8") as fh:
        fh.write(name)


def main():
    asr = os.environ.get("SAUTI_ASR", "1b").lower()
    mt = os.environ.get("SAUTI_MT", "none").lower()
    if asr not in ASR:
        sys.exit(f"SAUTI_ASR inconnu : {asr} (1b ou 300m)")
    repo, name = ASR[asr]
    fetch(repo, ["model.int8.onnx", "tokens.txt"], os.path.join(ROOT, "asr"), name)
    if mt != "none":
        if mt not in MT:
            sys.exit(f"SAUTI_MT inconnu : {mt} (none, nllb-600m ou nllb-1.3b)")
        repo, name = MT[mt]
        fetch(repo, ["model.bin", "sentencepiece.bpe.model", "shared_vocabulary.txt", "config.json"], os.path.join(ROOT, "mt"), name)
    print("modèles prêts dans", ROOT)


if __name__ == "__main__":
    main()
