"""Argos Translate based translation module."""
import subprocess
import sys
from pathlib import Path

from argostranslate import package, translate

from core.logger import get_logger
from common.interfaces import TranslationModule


class ArgosTranslator(TranslationModule):
    def __init__(
        self,
        auto_install: bool = True,
        auto_install_timeout_s: float = 180.0,
        local_model_path: str | None = None,
    ):
        """
        auto_install: if True, will attempt to download language pair if missing.
        """
        self.auto_install = auto_install
        self.auto_install_timeout_s = auto_install_timeout_s
        self.local_model_path = local_model_path
        self._install_failed_pairs: set[tuple[str, str]] = set()

    def _install_local_model_via_subprocess(self, model_path: str) -> None:
        """
        Install argos model from a local .argosmodel file in a separate Python process with a timeout.
        """
        code = (
            "import argostranslate.package as package\n"
            f"package.install_from_path({model_path!r})\n"
        )
        try:
            get_logger().info(
                "argos",
                f"Installing local argos model from {model_path!r} (timeout {self.auto_install_timeout_s:.0f}s) ...",
            )
            subprocess.run(
                [sys.executable, "-c", code],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.auto_install_timeout_s,
            )
            get_logger().info("argos", f"Local argos model installed from {model_path!r}.")
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Argos local install timed out after {self.auto_install_timeout_s:.0f}s "
                f"for model file {model_path!r}. "
                "Рекомендуется установить argos-модель заранее (один раз) или увеличить таймаут."
            ) from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or "").strip()
            raise RuntimeError(
                f"Argos local install failed for model file {model_path!r}. {details}"
            ) from exc

    def _install_via_subprocess(self, source_lang: str, target_lang: str) -> None:
        """
        Install argos package in a separate Python process with a timeout.

        Argos internal download may hang on network; running it in a subprocess lets us
        enforce a hard timeout and keep the main app responsive.
        """
        code = (
            "import argostranslate.package as package\n"
            f"from_code={source_lang!r}\n"
            f"to_code={target_lang!r}\n"
            "package.update_package_index()\n"
            "available=package.get_available_packages()\n"
            "pkg=next(p for p in available if p.from_code==from_code and p.to_code==to_code)\n"
            "path=pkg.download()\n"
            "package.install_from_path(path)\n"
        )
        try:
            get_logger().info(
                "argos",
                f"Installing package {source_lang}->{target_lang} (timeout {self.auto_install_timeout_s:.0f}s) ...",
            )
            subprocess.run(
                [sys.executable, "-c", code],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.auto_install_timeout_s,
            )
            get_logger().info("argos", f"Package {source_lang}->{target_lang} installed.")
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Argos auto-install timed out after {self.auto_install_timeout_s:.0f}s "
                f"for {source_lang}->{target_lang}. "
                "Рекомендуется установить argos-модель заранее (один раз) или отключить auto_install."
            ) from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or "").strip()
            raise RuntimeError(
                f"Argos auto-install failed for {source_lang}->{target_lang}. {details}"
            ) from exc

    def _ensure_package(self, source_lang: str, target_lang: str):
        """Ensure translation package for the pair is installed."""
        for pkg in package.get_installed_packages():
            if pkg.from_code == source_lang and pkg.to_code == target_lang:
                return pkg

        if (source_lang, target_lang) in self._install_failed_pairs:
            raise RuntimeError(
                f"Argos auto-install previously failed for {source_lang}->{target_lang}. "
                "Не повторяю попытку в рамках текущего запуска."
            )

        # If local model path is configured, install from it (offline) instead of downloading.
        if self.local_model_path:
            model_path = Path(self.local_model_path).expanduser()
            if not model_path.is_file():
                raise RuntimeError(
                    f"Argos model file not found: {str(model_path)!r}. "
                    "Проверьте настройку AppConfig.argos_model_path."
                )
            try:
                self._install_local_model_via_subprocess(str(model_path))
            except Exception:
                self._install_failed_pairs.add((source_lang, target_lang))
                raise
        else:
            if not self.auto_install:
                raise RuntimeError(
                    f"Argos package for {source_lang}->{target_lang} not installed."
                )

            # Avoid hanging the main app on network downloads: do installation in subprocess with timeout.
            try:
                self._install_via_subprocess(source_lang, target_lang)
            except Exception:
                self._install_failed_pairs.add((source_lang, target_lang))
                raise

        # Re-check installed packages after install.
        for pkg in package.get_installed_packages():
            if pkg.from_code == source_lang and pkg.to_code == target_lang:
                return pkg

        if self.local_model_path:
            raise RuntimeError(
                f"Argos package for {source_lang}->{target_lang} is still not installed after local install "
                f"from {str(Path(self.local_model_path).expanduser())!r}. "
                "Возможно, файл модели предназначен для другой пары языков."
            )
        raise RuntimeError(
            f"Argos package for {source_lang}->{target_lang} still not installed after auto-install."
        )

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



