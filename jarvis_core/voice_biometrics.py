import os
import logging
import json
import time

logger = logging.getLogger("JarvisVoiceBio")

class VoiceBiometricsEngine:
    """
    JARVIS Cyber-Defense Layer: Voice Biometrics & Identity Access Control
    Verifies if the voice print or user identifier matches the system owner.
    """
    def __init__(self, owner_name: str = "Admin"):
        self.owner_name = owner_name
        self.whitelisted_users = [owner_name]
        self.is_voice_locked = True
        
    def verify_voice_print(self, audio_data=None, user_identifier: str = "") -> bool:
        """
        Checks explicit user_identifier whitelist when provided.
        Note: Neural acoustic voiceprint verification is not yet active; does not fabricate match scores.
        """
        if user_identifier and user_identifier not in self.whitelisted_users:
            logger.warning(f"[SECURITY ALERT] Unrecognized identity detected: {user_identifier}")
            return False

        if os.getenv("JARVIS_REQUIRE_VOICE_ID", "false").lower() in ("true", "1", "yes") and not user_identifier:
            logger.warning("[SECURITY ALERT] Explicit identity required by JARVIS_REQUIRE_VOICE_ID, but none supplied.")
            return False

        logger.debug("[SECURITY] Voice biometric embedding not configured; relying on local session context.")
        return True

    def enforce_voice_lockdown(self, query: str, user_identifier: str = "") -> str:
        """
        Checks if the system is voice-locked and the user is authenticated.
        Returns an error message if blocked, or empty string if allowed.
        """
        if not self.is_voice_locked:
            return "" # System is open
            
        if not self.verify_voice_print(user_identifier=user_identifier):
            return "⚠️ [SECURITY WARNING] ACCESS DENIED: ไม่สามารถยืนยันตัวตนผ่านโครงสร้างเสียงได้ (Voice Print Mismatch) สิทธิ์การเข้าถึงถูกปฏิเสธ"
            
        return ""

voice_biometrics = VoiceBiometricsEngine()
