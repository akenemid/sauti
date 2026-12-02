"""Identification de la langue d'un texte transcrit (Sauti).

Modèle bayésien naïf sur n-grammes de caractères (1 à 4), entraîné sur les
phrases FLORES-200 (CC BY-SA 4.0). Conçu pour des transcriptions automatiques :
texte en minuscules, sans ponctuation ni chiffres, avec ou sans diacritiques.
Aucune dépendance en dehors de numpy.
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np

_KEEP = re.compile(r"[^\w\s]|[\d_]", re.UNICODE)
_WS = re.compile(r"\s+")
NGRAM_MAX = 4


def normalize(text: str) -> str:
    """Minuscules, sans ponctuation ni chiffres, espaces réduits, forme NFC."""
    t = unicodedata.normalize("NFC", text or "").lower()
    t = t.replace("’", " ").replace("'", " ").replace("-", " ")
    t = _KEEP.sub(" ", t)
    return " " + _WS.sub(" ", t).strip() + " "


def strip_marks(text: str) -> str:
    """Retire les signes diacritiques combinants (tons, nasales notées par tilde)."""
    d = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(c for c in d if unicodedata.category(c) != "Mn"))


def ngrams(norm: str):
    n_chars = len(norm)
    for n in range(1, NGRAM_MAX + 1):
        for i in range(n_chars - n + 1):
            yield norm[i:i + n]


class LanguageId:
    def __init__(self, path: str):
        z = np.load(path, allow_pickle=False)
        self.labels = [str(x) for x in z["labels"]]            # codes NLLB
        self.sauti = [str(x) for x in z["sauti"]]              # codes Sauti correspondants
        self.pos = {c: i for i, c in enumerate(self.sauti)}
        self.logp = z["logp"].astype(np.float32)          # (V, C)
        self.unk = z["unk"].astype(np.float32)            # (C,)
        self.index = {g: i for i, g in enumerate(str(z["vocab"].item()).split("\x1f"))}
        self.mu = z["mu"].astype(np.float32) if "mu" in z.files else None
        self.sd = z["sd"].astype(np.float32) if "sd" in z.files else None

    def fit(self, text: str, sauti_code: str) -> float | None:
        """Écart entre la vraisemblance du texte et celle d'un texte normal de cette langue (en écarts types).

        Proche de 0 : le texte ressemble à la langue. Très négatif : suite de lettres qui ne
        ressemble à aucun texte réel de cette langue (transcription abîmée par le bruit).
        """
        i = self.pos.get(sauti_code)
        if i is None or self.mu is None:
            return None
        return float((self.scores(text)[i] - self.mu[i]) / max(self.sd[i], 1e-3))

    def scores(self, text: str) -> np.ndarray:
        norm = normalize(text)
        idx, miss = [], 0
        for g in ngrams(norm):
            i = self.index.get(g)
            if i is None:
                miss += 1
            else:
                idx.append(i)
        total = self.logp[idx].sum(axis=0) if idx else np.zeros(len(self.labels), np.float32)
        total = total + miss * self.unk
        n = max(1, len(idx) + miss)
        return total / n                                   # log-vraisemblance moyenne par n-gramme

    def predict(self, text: str, top: int = 3, prefer=(), previous: str | None = None, among=()):
        """Renvoie [(code NLLB, probabilité)] ; la probabilité compare les langues entre elles.

        prefer   : codes Sauti des langues attendues par l'utilisateur (léger avantage) ;
        previous : code Sauti de la langue entendue juste avant (avantage plus net :
                   dans une conversation, l'interlocuteur change rarement de langue) ;
        among    : si l'utilisateur a fixé les langues de l'échange, on choisit parmi elles seulement.
        """
        norm = normalize(text)
        letters = len(norm.replace(" ", ""))
        if letters < 6:
            return []
        s = self.scores(text)
        # Température proportionnelle à la longueur : un texte court reste incertain.
        z = (s - s.max()) * min(letters, 120) * 0.35
        for code in prefer or ():
            i = self.pos.get(code)
            if i is not None:
                z[i] += 2.0
        if previous and previous in self.pos:
            z[self.pos[previous]] += 3.0
        keep = [self.pos[c] for c in among or () if c in self.pos]
        if len(keep) >= 2:
            mask = np.full(len(z), -np.inf, dtype=z.dtype)
            mask[keep] = 0.0
            z = z + mask
        z = z - z.max()
        p = np.exp(z)
        p = p / p.sum()
        order = np.argsort(-p)[:top]
        return [(self.labels[i], float(p[i])) for i in order if p[i] > 0]
