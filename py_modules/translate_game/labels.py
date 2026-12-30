"""Small, screen-specific dictionaries for ambiguous stand-alone Italian UI labels."""

import re
from collections.abc import Iterable

from .glossary import fixed, hints

# Match several independent anchors. For instance, DIAMONDS by itself could be a
# suit of cards. Never apply these choices to a dialogue containing the same word.
# The pause column stays visible beside the settings in many games.
_SAVE = {
    "CONTINUE": "CONTINUA",
    "RESUME": "RIPRENDI",
    "SAVE GAME": "SALVA PARTITA",
    "LOAD GAME": "CARICA PARTITA",
    "MAIN MENU": "MENU PRINCIPALE",
    "OPTIONS": "OPZIONI",
    "QUICK SAVE": "SALVATAGGIO RAPIDO",
    "QUICKSAVE": "SALVATAGGIO RAPIDO",
}
_SETTINGS = {
    "SETTINGS": "IMPOSTAZIONI",
    "RESET SETTINGS": "RIPRISTINA IMPOSTAZIONI",
    "CONTROLS": "COMANDI",
    "MENU SIZE": "DIMENSIONE MENU",
    "DIALOGUE TEXT SIZE": "DIMENSIONE TESTO DIALOGHI",
    "RESOLUTION": "RISOLUZIONE",
    "ANTI-ALIASING": "ANTI-ALIASING",
    "ENVIRONMENT FX": "EFFETTI AMBIENTALI",
    "DYNAMIC SHADOWS": "OMBRE DINAMICHE",
    "SHADER QUALITY": "QUALITÀ SHADER",
    "GAMMA CORRECTION": "CORREZIONE GAMMA",
    "UI VOLUME": "VOLUME INTERFACCIA",
    "MUSIC VOLUME": "VOLUME MUSICA",
    "ENVIRONMENT VOLUME": "VOLUME AMBIENTE",
    "WEATHER VOLUME": "VOLUME METEO",
    "VOICEOVER VOLUME": "VOLUME VOCI",
    "VOICE OVER MODE": "MODALITÀ DOPPIAGGIO",
    "DYSLEXIC FONT": "FONT AD ALTA LEGGIBILITÀ",
    "KEYBOARD MAPPING": "MAPPATURA TASTI",
    "On": "Attivo",
    "Off": "Disattivo",
}
_CONTROLS = {
    "CONTROLS": "COMANDI",
    "MOVEMENT": "MOVIMENTO",
    "HELP": "AIUTO",
    "PAUSE MENU": "MENU DI PAUSA",
    "CHARACTER SHEET": "SCHEDA PERSONAGGIO",
    "INVENTORY": "INVENTARIO",
    "JOURNAL": "DIARIO",
    "MAP": "MAPPA",
    "HIGHLIGHT": "EVIDENZIA",
    "ZOOM IN / ZOOM OUT": "INGRANDISCI / RIDUCI",
    "ACTION / INTERACT": "AZIONE / INTERAGISCI",
    "SKILL POINTS": "PUNTI ABILITÀ",
    "THOUGHT CABINET": "ARCHIVIO DEI PENSIERI",
    "QUICKSAVE": "SALVATAGGIO RAPIDO",
    "QUICK SAVE": "SALVATAGGIO RAPIDO",
    "BACK": "INDIETRO",
}
_COLONY = {
    "CELL GRID": "GRIGLIA CELLE",
    "REVIEW LEGACY": "RIVEDI L’EREDITÀ",
    "DIAMONDS": "DIAMANTI",
    "TIDE REACH": "TIDE REACH",
    "•TIDE REACH": "TIDE REACH",
    "BLACK TIDE COMPLETE": "BLACK TIDE COMPLETATA",
    "TITLE / INDEPENDENT": "TITOLO / INDIPENDENTE",
}
# The player among the speakers of a dialogue. Other names stay as the game writes them.
_YOU = {
    "Italian": "TU",
    "Spanish": "TÚ",
    "French": "VOUS",
    "German": "DU",
    "Portuguese": "VOCÊ",
    "Dutch": "JIJ",
    "Polish": "TY",
    "Turkish": "SEN",
    "Japanese": "あなた",
    "Korean": "당신",
    "Russian": "ТЫ",
    "Ukrainian": "ТИ",
    "Simplified Chinese": "你",
    "Traditional Chinese": "你",
}
_BALANCE = re.compile(r"([0-9][0-9., ]*) DIAMONDS")
_UNIT = re.compile(r"DEMO / UNIT-([0-9]+) /")


def menu_labels(texts: Iterable[str], rules: dict[str, str]) -> dict[str, str]:
    """Select exact matches for this reading only. A partial user rule also takes priority."""
    labels = set(texts)
    result: dict[str, str] = {}
    if {"SAVE GAME", "LOAD GAME"} <= labels:
        result.update(_SAVE)
    if "SETTINGS" in labels and labels.intersection(
        {"RESOLUTION", "MUSIC VOLUME", "RESET SETTINGS"}
    ):
        result.update(_SETTINGS)
    if "CONTROLS" in labels and labels.intersection({"MOVEMENT", "PAUSE MENU", "KEY BINDINGS"}):
        result.update(_CONTROLS)
    if {"CELL GRID", "EXPANSION"} <= labels:
        result.update(_COLONY)
        for text in labels:
            if match := _BALANCE.fullmatch(text):
                result[text] = match[1] + " DIAMANTI"
            if match := _UNIT.fullmatch(text):
                result[text] = "DEMO / UNITÀ-" + match[1] + " /"
    return {s: result[s] for s in labels & result.keys() if not hints(s, rules)}


def speaker_label(name: str, language: str, rules: dict[str, str]) -> str:
    """How to show the name of a speaker. Only the rules of the user can change a proper one."""
    if (chosen := fixed(name, rules, language)) is not None:
        return chosen
    return _YOU.get(language, name) if name == "YOU" and not hints(name, rules) else name
