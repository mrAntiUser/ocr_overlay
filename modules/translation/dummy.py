
"""Dummy translation implementation."""
from common.interfaces import TranslationModule

class DummyTranslator(TranslationModule):
    def translate_batch(self, texts, source_lang, target_lang):
        return texts
