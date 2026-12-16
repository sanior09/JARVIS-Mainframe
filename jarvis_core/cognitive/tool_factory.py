"""
jarvis_core/cognitive/tool_factory.py
─────────────────────────────────────────────────────
Autonomous Tool Factory for J.A.R.V.I.S.
Synthesizes, Sandbox-Tests, and Hot-Reloads new AI Tools.
"""

import ast
import logging
import os
import re
import subprocess
import sys
import tempfile
from typing import Dict, Any

logger = logging.getLogger("JARVIS.ToolFactory")

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_DEFAULT_TOOLS_DIR = os.path.join(_BASE_DIR, "dynamic_tools")
_VALID_TOOL_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
_SECRET_ENV_PREFIXES = (
    "GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "DISCORD_TOKEN",
    "LINE_CHANNEL", "HOME_ASSISTANT_TOKEN", "HA_TOKEN", "EMAIL_PASS",
    "APPLE_PASSWORD", "PUSHCUT_SECRET", "DEEPGRAM_API_KEY", "JARVIS_API_TOKEN",
    "JARVIS_SECURITY_TOKEN", "JARVIS_NODE_TOKEN", "LOCKDOWN_PIN",
)


def is_valid_tool_name(tool_name: str) -> bool:
    return bool(tool_name and isinstance(tool_name, str) and _VALID_TOOL_NAME_RE.match(tool_name))


class SandboxValidator:
    @staticmethod
    def validate_ast(code: str) -> bool:
        """
        Check if the code contains dangerous operations, destructive filesystem calls,
        or dynamic code execution primitives.
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            logger.error(f"[ToolFactory] SyntaxError in generated code: {e}")
            return False

        forbidden_calls = {"eval", "exec", "compile", "__import__"}
        forbidden_attrs = {"remove", "rmdir", "unlink", "rmtree", "removedirs", "system", "popen"}
        forbidden_modules = {"ctypes", "pickle", "marshal", "winreg", "pty"}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in forbidden_modules:
                        logger.error(f"[ToolFactory] Security violation: Forbidden module '{alias.name}'.")
                        return False
            elif isinstance(node, ast.ImportFrom):
                if (node.module or "").split(".")[0] in forbidden_modules:
                    logger.error(f"[ToolFactory] Security violation: Forbidden module '{node.module}'.")
                    return False
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
                    logger.error(f"[ToolFactory] Security violation: Found '{node.func.id}' call.")
                    return False
                elif isinstance(node.func, ast.Attribute):
                    if node.func.attr in forbidden_attrs:
                        logger.error(f"[ToolFactory] Security violation: Found '{node.func.attr}' call.")
                        return False
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            logger.error("[ToolFactory] Security violation: subprocess with shell=True.")
                            return False
        return True

    @staticmethod
    def run_unit_tests(code: str, test_code: str) -> bool:
        """
        Write the code and tests to an isolated temporary file and run it in a subprocess
        with sensitive credentials stripped from the child environment.
        """
        if not SandboxValidator.validate_ast(code):
            return False

        fd, test_file_path = tempfile.mkstemp(suffix=".py", prefix="jarvis_tool_test_")
        full_code = f"{code}\n\n{test_code}"

        sanitized_env = {
            k: v for k, v in os.environ.items()
            if not any(k.upper().startswith(pref) for pref in _SECRET_ENV_PREFIXES)
        }

        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(full_code)

            result = subprocess.run(
                [sys.executable, "-I", test_file_path],
                capture_output=True,
                text=True,
                timeout=5.0,
                env=sanitized_env,
                cwd=tempfile.gettempdir(),
            )
            if result.returncode == 0:
                logger.info("[ToolFactory] Sandbox testing passed.")
                return True
            else:
                logger.error(f"[ToolFactory] Sandbox testing failed:\n{result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            logger.error("[ToolFactory] Sandbox testing timed out (5s).")
            return False
        except Exception as e:
            logger.error(f"[ToolFactory] Sandbox error: {e}")
            return False
        finally:
            if os.path.exists(test_file_path):
                try:
                    os.remove(test_file_path)
                except OSError:
                    pass

class RuntimeHotReloader:
    def __init__(self, tools_dir: str | None = None):
        self.tools_dir = os.path.abspath(tools_dir or _DEFAULT_TOOLS_DIR)
        os.makedirs(self.tools_dir, exist_ok=True)
        init_file = os.path.join(self.tools_dir, "__init__.py")
        if not os.path.exists(init_file):
            with open(init_file, "w", encoding="utf-8") as f:
                f.write("")

    def reload_tool(self, tool_name: str, code: str) -> bool:
        """
        Write the tool to the dynamic_tools directory after validating tool_name against path traversal.
        """
        if not is_valid_tool_name(tool_name):
            logger.error(f"[ToolFactory] Invalid or unsafe tool_name rejected: '{tool_name}'")
            return False

        base_real = os.path.realpath(self.tools_dir)
        file_path = os.path.realpath(os.path.join(self.tools_dir, f"{tool_name}.py"))
        if os.path.commonpath([base_real, file_path]) != base_real:
            logger.error(f"[ToolFactory] Path traversal blocked for tool '{tool_name}'")
            return False

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(code)
            logger.info(f"🧪 [ToolFactory] Hot-reloaded tool '{tool_name}' at {file_path}")
            return True
        except Exception as e:
            logger.error(f"[ToolFactory] Failed to write tool '{tool_name}': {e}")
            return False

class ToolSynthesizer:
    def __init__(self):
        self.sandbox = SandboxValidator()
        self.reloader = RuntimeHotReloader()

    def create_tool(self, tool_name: str, objective: str, code: str, test_code: str) -> bool:
        """
        Validate, test, and hot-reload a new tool.
        """
        logger.info(f"🧪 [ToolFactory] Synthesizing new tool: {tool_name}")
        
        if not self.sandbox.validate_ast(code):
            logger.error("[ToolFactory] Tool failed AST Security Validation.")
            return False
            
        if not self.sandbox.run_unit_tests(code, test_code):
            logger.error("[ToolFactory] Tool failed Sandbox Unit Testing.")
            return False
            
        if self.reloader.reload_tool(tool_name, code):
            logger.info(f"🧪 [ToolFactory] Tool '{tool_name}' successfully synthesized and deployed.")
            return True
            
        return False
