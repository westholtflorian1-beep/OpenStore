"""Launch installed applications without invoking a shell."""
from PySide6.QtCore import QProcess
from core.models import Application

def launch_application(app: Application) -> tuple[bool, str]:
    if not app.launch_argv:
        return False, "No launch command is available for this application."
    try:
        result = QProcess.startDetached(app.launch_argv[0], list(app.launch_argv[1:]))
        started = result[0] if isinstance(result, tuple) else bool(result)
        return (True, "Application launched.") if started else (False, "Qt could not start the application.")
    except (OSError, RuntimeError) as exc:
        return False, str(exc)
