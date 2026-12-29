"""Ejecuta funciones cortas (como la vista previa) en el QThreadPool.

`on_done` y `on_failed` deben ser métodos de un QObject que viva en el hilo de
la interfaz (por ejemplo, la ventana principal): así Qt entrega la señal en ese
hilo. Cada tarea lleva una etiqueta (`tag`) para descartar respuestas viejas.
"""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object, object)  # tag, resultado
    failed = Signal(object, str)  # tag, mensaje


class FunctionTask(QRunnable):
    def __init__(self, tag: Any, fn: Callable[[], Any]):
        super().__init__()
        self.tag = tag
        self.fn = fn
        self.signals = _Signals()
        self.finished = False

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:
            self.signals.failed.emit(self.tag, str(exc))
        else:
            self.signals.done.emit(self.tag, result)
        finally:
            self.finished = True


_running: set[FunctionTask] = set()  # evita que Python libere la tarea antes de tiempo


def run_in_background(tag: Any, fn: Callable[[], Any],
                      on_done: Callable[[Any, Any], None],
                      on_failed: Callable[[Any, str], None]) -> None:
    # Se limpian aquí (hilo de la interfaz) las tareas que ya terminaron
    for old in [t for t in _running if t.finished]:
        _running.discard(old)
    task = FunctionTask(tag, fn)
    task.setAutoDelete(False)
    task.signals.done.connect(on_done)
    task.signals.failed.connect(on_failed)
    _running.add(task)
    QThreadPool.globalInstance().start(task)
