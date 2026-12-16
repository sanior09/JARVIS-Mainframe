import os
import logging
from cryptography.fernet import Fernet

logger = logging.getLogger("JarvisCrypto")

_DEFAULT_KEY_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    ".jarvis_crypto.key",
)

class JarvisCryptoManager:
    """
    JARVIS Cyber-Defense Layer: Data Encryption
    Handles AES encryption for chat history, logs, and sensitive data.
    """
    def __init__(self, key_path: str | None = None):
        self.key_path = key_path or os.getenv("JARVIS_CRYPTO_KEY_PATH") or _DEFAULT_KEY_PATH
        self.fernet = self._load_or_generate_key()

    def _load_or_generate_key(self) -> Fernet:
        if not os.path.exists(os.path.dirname(self.key_path)):
            os.makedirs(os.path.dirname(self.key_path), exist_ok=True)
            
        if os.path.exists(self.key_path):
            with open(self.key_path, "rb") as key_file:
                key = key_file.read()
        else:
            key = Fernet.generate_key()
            with open(self.key_path, "wb") as key_file:
                key_file.write(key)
            logger.info("[SECURITY] Generated new AES Encryption Key for JARVIS Data.")
        return Fernet(key)

    def encrypt_data(self, data: str) -> str:
        """Encrypt string data. Raises RuntimeError rather than silently returning plaintext."""
        if not data:
            return ""
        try:
            return self.fernet.encrypt(data.encode('utf-8')).decode('utf-8')
        except Exception as e:
            logger.error(f"[CRYPTO ERROR] Encryption failed: {e}")
            raise RuntimeError(f"JarvisCryptoManager encryption failed: {e}") from e

    def decrypt_data(self, encrypted_data: str) -> str:
        """Decrypt string data."""
        if not encrypted_data: return ""
        try:
            return self.fernet.decrypt(encrypted_data.encode('utf-8')).decode('utf-8')
        except Exception as e:
            logger.error(f"[CRYPTO ERROR] Decryption failed: {e}")
            return encrypted_data

crypto_manager = JarvisCryptoManager()
