"""Argos Translate based translation module."""
import tempfile
from pathlib import Path

from argostranslate import package, translate

from common.interfaces import TranslationModule


class ArgosTranslator(TranslationModule):
    def __init__(self, auto_install: bool = True):
        """
        auto_install: if True, will attempt to download language pair if missing.
        """
        self.auto_install = auto_install

    def _ensure_package(self, source_lang: str, target_lang: str):
        """Ensure translation package for the pair is installed."""
        for pkg in package.get_installed_packages():
            if pkg.from_code == source_lang and pkg.to_code == target_lang:
                return pkg

        if not self.auto_install:
            raise RuntimeError(
                f"Argos package for {source_lang}->{target_lang} not installed."
            )

        package.update_package_index()
        available = package.get_available_packages()
        matches = [p for p in available if p.from_code == source_lang and p.to_code == target_lang]
        if not matches:
            raise RuntimeError(f"No Argos package found for {source_lang}->{target_lang}")

        best = matches[0]
        tmp_dir = Path(tempfile.mkdtemp())
        pkg_path = best.download(destination_dir=tmp_dir)
        package.install_from_path(pkg_path)
        return best

    def translate_batch(self, texts, source_lang, target_lang):
        if not texts:
            return []

        src = source_lang or "en"
        tgt = target_lang

        self._ensure_package(src, tgt)
        translated = []
        for text in texts:
            try:
                translated.append(translate.translate(text, src, tgt))
            except Exception:  # noqa: BLE001
                translated.append(text)
        return translated



