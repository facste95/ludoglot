"""Pinned downloads shared by the installer and the session controller."""

from typing import NamedTuple


class Artifact(NamedTuple):
    name: str
    url: str
    size: int
    sha256: str


OCR_ONLY = "ocr-only"
# The languages of the games, and those of the translations. The same names are in the requests.
SOURCES = {
    "en": "English",
    "ja": "Japanese",
    "zh-Hans": "Simplified Chinese",
    "zh-Hant": "Traditional Chinese",
    "ko": "Korean",
    "ru": "Russian",
    "uk": "Ukrainian",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "pt": "Portuguese",
    "it": "Italian",
    "nl": "Dutch",
    "pl": "Polish",
    "tr": "Turkish",
}
TARGETS = {
    "it": "Italian",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "tr": "Turkish",
    "ru": "Russian",
    "uk": "Ukrainian",
    "ja": "Japanese",
    "ko": "Korean",
    "zh-Hans": "Simplified Chinese",
    "zh-Hant": "Traditional Chinese",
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
# Up to 0.7.0 Gemma could also look at pictures of the screen, through the first file. Up to 0.8.0
# the engine used only the processor.
OBSOLETE = ("gemma-4-E2B-it-mmproj.gguf", "llama-b13604-bin-ubuntu-x64.tar.gz")
# It uses the graphics chip, about three times as fast on a Deck with a game open, and holds the
# libraries for the processor too.
ENGINE = Artifact(
    "llama-b13604-bin-ubuntu-vulkan-x64.tar.gz",
    "https://github.com/ggml-org/llama.cpp/releases/download/b13604/llama-b13604-bin-ubuntu-vulkan-x64.tar.gz",
    29464858,
    "ca16e37f13ef9aa99fc2bfc5cddf6ff9fc69f0168c45d0fbb97624de1733b205",
)
OCR = Artifact(
    "tesseract.x86_64",
    "https://github.com/DanielMYT/tesseract-static/releases/download/tesseract-5.5.6/tesseract.x86_64",
    13318456,
    "887f6ead680ac1a875dea0d9a7afbdef4231ae44af06e8bdad3dbb3e44e3dbd8",
)


FAST = "tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd"
# Larger, and right for about a sixth more of the short Japanese and Chinese texts of a menu.
BEST = "tessdata_best/62367fe704461011109aafb29855b0ebb74b6f3d"


def _reader(name: str, size: int, digest: str, folder: str = FAST) -> Artifact:
    file = f"{name}.traineddata"
    url = f"https://raw.githubusercontent.com/tesseract-ocr/{folder}/{file}"
    return Artifact(file, url, size, digest)


# What Tesseract needs to read each language.
READERS = {
    "en": _reader(
        "eng", 4113088, "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"
    ),
    "ja": _reader(
        "jpn", 14330109, "36bdf9ac823f5911e624c30d0553e890b8abc7c31a65b3ef14da943658c40b79", BEST
    ),
    "zh-Hans": _reader(
        "chi_sim",
        13077423,
        "4fef2d1306c8e87616d4d3e4c6c67faf5d44be3342290cf8f2f0f6e3aa7e735b",
        BEST,
    ),
    "zh-Hant": _reader(
        "chi_tra",
        12985735,
        "1aa60488574cafa69486d919284f079ca9b68fcc7f6ad8dc1ff1b318dfd97028",
        BEST,
    ),
    "ko": _reader(
        "kor", 1677415, "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2"
    ),
    "ru": _reader(
        "rus", 3861738, "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225"
    ),
    "uk": _reader(
        "ukr", 3825102, "d59e53e2bded32f4445f124b4b00240fcac7e8044c003ab822ccb94f0b3db59b"
    ),
    "fr": _reader(
        "fra", 1130365, "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"
    ),
    "de": _reader(
        "deu", 1525436, "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d"
    ),
    "es": _reader(
        "spa", 2294433, "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464"
    ),
    "pt": _reader(
        "por", 1982756, "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb"
    ),
    "it": _reader(
        "ita", 2701314, "b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827"
    ),
    "nl": _reader(
        "nld", 6050296, "ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6"
    ),
    "pl": _reader(
        "pol", 4765518, "c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2"
    ),
    "tr": _reader(
        "tur", 4550554, "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7"
    ),
}

COMMON = (ENGINE, OCR)


def validate(source: str, target: str, model: str) -> None:
    if not all(isinstance(value, str) for value in (source, target, model)):
        raise ValueError("Invalid selection")
    if source not in SOURCES or target not in TARGETS or model not in MODELS:
        raise ValueError("Language or model unavailable")
    if source == target:
        raise ValueError("Choose two different languages")
