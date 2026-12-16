import ast
import logging

logger = logging.getLogger("JarvisSandbox")

RESTRICTED_IMPORTS = {
    "subprocess", "ctypes", "pickle", "marshal", "pty", "winreg", "builtins", "importlib",
}
RESTRICTED_CALL_NAMES = {
    "eval", "exec", "compile", "__import__", "breakpoint",
}
RESTRICTED_ATTR_CALLS = {
    "system", "popen", "remove", "unlink", "rmdir", "rmtree", "removedirs",
}


def run_sandbox_test(code_string: str) -> bool:
    """
    ตรวจสอบความปลอดภัยและไวยากรณ์ของโค้ด Python ด้วย AST Static Analysis & Bytecode Compile
    โดยไม่รัน exec() ในโปรเซสหลักของ Mainframe เพื่อป้องกัน Side-effect และการเข้าถึงข้อมูลลับ
    """
    if not code_string or not isinstance(code_string, str):
        return False

    try:
        tree = ast.parse(code_string, filename="<sandbox>")

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in RESTRICTED_IMPORTS:
                        raise ImportError(f"[SANDBOX BLOCKED] Module '{root_mod}' is restricted for safety.")
            elif isinstance(node, ast.ImportFrom):
                root_mod = (node.module or "").split(".")[0]
                if root_mod in RESTRICTED_IMPORTS:
                    raise ImportError(f"[SANDBOX BLOCKED] Module '{root_mod}' is restricted for safety.")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in RESTRICTED_CALL_NAMES:
                    raise PermissionError(f"[SANDBOX BLOCKED] Call '{node.func.id}' is restricted.")
                elif isinstance(node.func, ast.Attribute) and node.func.attr in RESTRICTED_ATTR_CALLS:
                    raise PermissionError(f"[SANDBOX BLOCKED] Method '.{node.func.attr}()' is restricted.")
            elif isinstance(node, ast.Attribute) and node.attr in ("__subclasses__", "__bases__", "__globals__", "__builtins__"):
                raise PermissionError(f"[SANDBOX BLOCKED] Dunder attribute '{node.attr}' is restricted.")

        compile(tree, "<sandbox>", "exec")
        return True

    except (ImportError, PermissionError) as e:
        logger.warning(f"Sandbox Rejection (Security Violation): {e}")
        return False
    except Exception as e:
        logger.error(f"Sandbox Rejection (Syntax/Compile Error): {e}")
        return False
