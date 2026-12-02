"""Traduction locale (NLLB-200 via CTranslate2) pour le serveur Sauti."""
from __future__ import annotations

import os
import re

import ctranslate2
import sentencepiece as spm

# code Sauti -> code NLLB (cibles et sources acceptées par le moteur local)
NLLB = {
    "fr": "fra_Latn", "en": "eng_Latn", "de": "deu_Latn", "es": "spa_Latn", "pt": "por_Latn", "it": "ita_Latn",
    "nl": "nld_Latn", "ru": "rus_Cyrl", "tr": "tur_Latn", "pl": "pol_Latn", "uk": "ukr_Cyrl", "el": "ell_Grek",
    "sv": "swe_Latn", "da": "dan_Latn", "no": "nob_Latn", "fi": "fin_Latn", "ro": "ron_Latn", "cs": "ces_Latn",
    "hu": "hun_Latn", "ar": "arb_Arab", "zh": "zho_Hans", "ja": "jpn_Jpan", "ko": "kor_Hang", "hi": "hin_Deva",
    "id": "ind_Latn", "vi": "vie_Latn", "he": "heb_Hebr", "fa": "pes_Arab", "ur": "urd_Arab",
    "ha": "hau_Latn", "yo": "yor_Latn", "ig": "ibo_Latn", "sw": "swh_Latn", "am": "amh_Ethi", "ti": "tir_Ethi",
    "so": "som_Latn", "zu": "zul_Latn", "xh": "xho_Latn", "ln": "lin_Latn", "af": "afr_Latn",
    "tw": "twi_Latn", "fat": "aka_Latn", "ee": "ewe_Latn", "mos": "mos_Latn", "dyu": "dyu_Latn", "bm": "bam_Latn",
    "fon": "fon_Latn", "wo": "wol_Latn", "ff": "fuv_Latn", "kbp": "kbp_Latn", "kr": "knc_Latn", "tmh": "taq_Latn",
    "bem": "bem_Latn", "ki": "kik_Latn", "rw": "kin_Latn", "rn": "run_Latn", "lg": "lug_Latn", "luo": "luo_Latn",
    "ny": "nya_Latn", "sn": "sna_Latn", "st": "sot_Latn", "nso": "nso_Latn", "tn": "tsn_Latn", "ts": "tso_Latn",
    "ss": "ssw_Latn", "kg": "kon_Latn", "kmb": "kmb_Latn", "umb": "umb_Latn", "lua": "lua_Latn", "sg": "sag_Latn",
    "om": "gaz_Latn", "mg": "plt_Latn", "kab": "kab_Latn", "kea": "kea_Latn", "din": "dik_Latn", "nus": "nus_Latn",
    "kam": "kam_Latn", "tum": "tum_Latn", "cjk": "cjk_Latn",
}
SAUTI = {v: k for k, v in NLLB.items()}
SAUTI["aka_Latn"] = "tw"

_END = re.compile(r"[.!?…:;»\"”)\]]\s*$")


def dress(text: str) -> str:
    """Présente une transcription brute comme une phrase écrite (majuscule, point final).

    Le modèle de traduction a été entraîné sur du texte rédigé ; une transcription
    automatique arrive en minuscules et sans ponctuation.
    """
    t = " ".join((text or "").split())
    if not t:
        return t
    t = t[0].upper() + t[1:]
    if not _END.search(t):
        t += "."
    return t


class LocalTranslator:
    def __init__(self, model_dir: str, threads: int = 2):
        self.dir = model_dir
        self.tr = ctranslate2.Translator(model_dir, device="cpu", compute_type="int8",
                                         inter_threads=1, intra_threads=threads)
        self.sp = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, "sentencepiece.bpe.model"))

    def translate(self, text: str, src: str, tgt: str, beam: int = 4) -> str:
        """src et tgt sont des codes NLLB (ex. mos_Latn, fra_Latn)."""
        pieces = self.sp.encode(text, out_type=str)[:480]
        res = self.tr.translate_batch(
            [[src] + pieces + ["</s>"]], target_prefix=[[tgt]], beam_size=beam,
            max_decoding_length=min(400, 24 + 3 * len(pieces)), no_repeat_ngram_size=4, repetition_penalty=1.05,
        )
        out = res[0].hypotheses[0]
        if out and out[0] == tgt:
            out = out[1:]
        return self.sp.decode(out).strip()
