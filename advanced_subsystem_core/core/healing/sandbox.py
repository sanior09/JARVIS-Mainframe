import ast
import logging
import traceback
from typing import Dict, Any, List
from ...domain.models import SynthesizedPatch
from ...domain.interfaces import SandboxObserverInterface
from ...exceptions import SandboxExecutionError

logger = logging.getLogger(__name__)

_FORBIDDEN_IMPORTS = {
    "os", "sys", "subprocess", "shutil", "socket", "ctypes",
    "importlib", "builtins", "pickle", "marshal", "pty", "winreg",
}
_FORBIDDEN_CALLS = {
    "eval", "exec", "compile", "open", "__import__",
    "getattr", "setattr", "delattr", "globals", "locals", "vars", "input", "breakpoint",
}
_SAFE_BUILTINS = {
    "Exception": Exception,
    "ValueError": ValueError,
    "TypeError": TypeError,
    "KeyError": KeyError,
    "IndexError": IndexError,
    "RuntimeError": RuntimeError,
    "ZeroDivisionError": ZeroDivisionError,
    "ArithmeticError": ArithmeticError,
    "AssertionError": AssertionError,
    "len": len,
    "range": range,
    "min": min,
    "max": max,
    "sum": sum,
    "abs": abs,
    "round": round,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "dict": dict,
    "list": list,
    "set": set,
    "tuple": tuple,
    "enumerate": enumerate,
    "zip": zip,
    "isinstance": isinstance,
    "print": print,
}


def _validate_patch_ast(code: str) -> None:
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_IMPORTS:
                    raise SandboxExecutionError(f"Forbidden import in sandbox: '{root}'")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _FORBIDDEN_IMPORTS:
                raise SandboxExecutionError(f"Forbidden import in sandbox: '{root}'")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
                raise SandboxExecutionError(f"Forbidden call in sandbox: '{node.func.id}'")
            elif isinstance(node.func, ast.Attribute) and node.func.attr.startswith("__"):
                raise SandboxExecutionError(f"Forbidden dunder call in sandbox: '{node.func.attr}'")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise SandboxExecutionError(f"Forbidden dunder attribute access in sandbox: '{node.attr}'")


class IsolatedSandbox:
    """Provides an isolated environment to test generated code patches."""
    
    def __init__(self):
        self._observers: List[SandboxObserverInterface] = []
        
    def attach(self, observer: SandboxObserverInterface):
        self._observers.append(observer)
        
    def detach(self, observer: SandboxObserverInterface):
        self._observers.remove(observer)
        
    def notify_success(self, patch: SynthesizedPatch, results: Dict[str, Any]):
        for observer in self._observers:
            observer.on_patch_success(patch, results)
            
    def notify_failure(self, patch: SynthesizedPatch, error: str):
        for observer in self._observers:
            observer.on_patch_failure(patch, error)

    def run_patch(self, patch: SynthesizedPatch, global_context: Dict[str, Any] = None) -> bool:
        """
        Attempts to execute the proposed AST block in a restricted context
        with explicit safe __builtins__ and AST guardrails.
        """
        logger.info(f"[Sandbox] Executing patch {patch.patch_id} for {patch.target_file}...")
        restricted_globals: Dict[str, Any] = dict(global_context) if global_context else {}
        restricted_globals["__builtins__"] = dict(_SAFE_BUILTINS)
        local_context: Dict[str, Any] = {}

        try:
            _validate_patch_ast(patch.proposed_code_snippet)
            exec(patch.proposed_code_snippet, restricted_globals, local_context)  # nosec B102
            logger.info(f"[Sandbox] Patch {patch.patch_id} executed successfully.")
            self.notify_success(patch, {"locals": str(local_context.keys())})
            return True
        except Exception as e:
            error_details = traceback.format_exc()
            logger.error(f"[Sandbox] Patch {patch.patch_id} failed execution:\n{error_details}")
            self.notify_failure(patch, str(e))
            raise SandboxExecutionError(f"Sandboxed patch failed: {e}")
