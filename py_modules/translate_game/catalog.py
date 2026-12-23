"""Pinned downloads shared by the installer and the session controller."""

from typing import NamedTuple


class Artifact(NamedTuple):
    name: str
    url: str
    size: int
    sha256: str


OCR_ONLY = "ocr-only"
VISION_MODEL = "gemma-vision"
SOURCES = {"en": "English"}
TARGETS = {
    "it": "Italian",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "tr": "Turkish",
    "ja": "Japanese",
    "ko": "Korean",
}

MODELS = {
    "hy-mt3": Artifact(
        "Hy-MT3-1.8B-Q4_K_M.gguf",
        "https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf",
        1348432160,
        "bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942",
    ),
    "qwen3": Artifact(
        "Qwen3-0.6B-Q8_0.gguf",
        "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf",
        639446688,
        "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031",
    ),
    "qwen3-1.7b": Artifact(
        "Qwen3-1.7B-Q8_0.gguf",
        "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/90862c4b9d2787eaed51d12237eafdfe7c5f6077/Qwen3-1.7B-Q8_0.gguf",
        1834426016,
        "061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a",
    ),
    "qwen3-4b": Artifact(
        "Qwen3-4B-Q4_K_M.gguf",
        "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf",
        2497280256,
        "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
    ),
    "gemma4-e2b": Artifact(
        "gemma-4-E2B_q4_0-it.gguf",
        "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/675cff42a74c774d6cb76f76d8eacb49b48c9b93/gemma-4-E2B_q4_0-it.gguf",
        3349516256,
        "fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634",
    ),
}
PROJECTOR = Artifact(
    "gemma-4-E2B-it-mmproj.gguf",
    "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/675cff42a74c774d6cb76f76d8eacb49b48c9b93/gemma-4-E2B-it-mmproj.gguf",
    986833664,
    "021059cce659fe7f9170d5599761d7bbaf644b798dab9503aca30dc43e6beb14",
)
# The text model reads images only together with its projector.
VISION = (MODELS["gemma4-e2b"], PROJECTOR)
ENGINE = Artifact(
    "llama-b13604-bin-ubuntu-x64.tar.gz",
    "https://github.com/ggml-org/llama.cpp/releases/download/b13604/llama-b13604-bin-ubuntu-x64.tar.gz",
    24796188,
    "67a0d80fd05b0deaaf26825eeae23508dc96aef8083047dd6e8029b0a859fd49",
)
OCR = Artifact(
    "tesseract.x86_64",
    "https://github.com/DanielMYT/tesseract-static/releases/download/tesseract-5.5.6/tesseract.x86_64",
    13318456,
    "887f6ead680ac1a875dea0d9a7afbdef4231ae44af06e8bdad3dbb3e44e3dbd8",
)
ENGLISH = Artifact(
    "eng.traineddata",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/eng.traineddata",
    4113088,
    "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
)

COMMON = (ENGINE, OCR, ENGLISH)


def validate(source: str, target: str, model: str) -> None:
    if not all(isinstance(value, str) for value in (source, target, model)):
        raise ValueError("Invalid selection")
    if source not in SOURCES or target not in TARGETS or model not in MODELS:
        raise ValueError("Language or model unavailable")
