import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Callable
from core.base_action import BaseAction, action_registry

class TaskManagerAction(BaseAction):
    @property
    def name(self) -> str:
        return "task_manager"

    @property
    def description(self) -> str:
        return "Gestiona tareas personales: añadir, completar, listar, eliminar."

    def _get_tasks_file(self) -> Path:
        base_dir = Path(__file__).resolve().parent.parent
        tasks_file = base_dir / "data" / "tasks.json"
        tasks_file.parent.mkdir(parents=True, exist_ok=True)
        return tasks_file

    def _load_tasks(self) -> list:
        file_path = self._get_tasks_file()
        if not file_path.exists():
            return []
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[TaskManager] Error loading tasks: {e}")
            return []

    def _save_tasks(self, tasks: list):
        file_path = self._get_tasks_file()
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(tasks, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"[TaskManager] Error saving tasks: {e}")

    def execute(self, parameters: Dict[str, Any], player: Any = None, speak: Callable | None = None, **kwargs) -> str:
        action = parameters.get("action")
        if not action:
            return "Error: Falta el parámetro 'action'."

        if action == "add":
            task_desc = parameters.get("task")
            if not task_desc:
                return "Error: Para añadir una tarea se requiere el parámetro 'task'."
            
            priority = parameters.get("priority", "medium").lower()
            if priority not in ["low", "medium", "high"]:
                priority = "medium"
                
            due_date = parameters.get("due_date", "")
            
            tasks = self._load_tasks()
            task_id = str(uuid.uuid4())[:8]
            
            new_task = {
                "id": task_id,
                "task": task_desc,
                "priority": priority,
                "due_date": due_date,
                "completed": False,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "completed_at": None
            }
            tasks.append(new_task)
            self._save_tasks(tasks)
            
            msg = f"Tarea añadida con éxito. ID: {task_id}. Prioridad: {priority}."
            if due_date:
                msg += f" Fecha límite: {due_date}."
            return msg

        elif action == "complete":
            task_id = parameters.get("task_id")
            if not task_id:
                return "Error: Para completar una tarea se requiere el parámetro 'task_id'."
                
            tasks = self._load_tasks()
            found = False
            for t in tasks:
                if t["id"] == task_id:
                    if t["completed"]:
                        return f"La tarea con ID '{task_id}' ya está completada."
                    t["completed"] = True
                    t["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    found = True
                    break
            
            if not found:
                return f"No se encontró ninguna tarea con el ID '{task_id}'."
                
            self._save_tasks(tasks)
            return f"Tarea '{task_id}' completada con éxito."

        elif action == "list":
            tasks = self._load_tasks()
            if not tasks:
                return "No hay tareas registradas."
                
            pending_tasks = [t for t in tasks if not t["completed"]]
            completed_tasks = [t for t in tasks if t["completed"]]
            
            result_lines = []
            if pending_tasks:
                result_lines.append("=== TAREAS PENDIENTES ===")
                for t in pending_tasks:
                    due = f" (Límite: {t['due_date']})" if t.get("due_date") else ""
                    result_lines.append(f"[{t['priority'].upper()}] ID: {t['id']} - {t['task']}{due}")
            else:
                result_lines.append("No hay tareas pendientes.")
                
            if completed_tasks:
                result_lines.append("\n=== TAREAS COMPLETADAS ===")
                for t in completed_tasks[:10]:
                    result_lines.append(f"✓ ID: {t['id']} - {t['task']}")
                    
            return "\n".join(result_lines)

        elif action == "delete":
            task_id = parameters.get("task_id")
            if not task_id:
                return "Error: Para eliminar una tarea se requiere el parámetro 'task_id'."
                
            tasks = self._load_tasks()
            initial_len = len(tasks)
            tasks = [t for t in tasks if t["id"] != task_id]
            
            if len(tasks) == initial_len:
                return f"No se encontró ninguna tarea con el ID '{task_id}'."
                
            self._save_tasks(tasks)
            return f"Tarea '{task_id}' eliminada con éxito."

        elif action == "pending_count":
            tasks = self._load_tasks()
            pending = sum(1 for t in tasks if not t["completed"])
            return f"Tienes {pending} tarea(s) pendiente(s)."

        else:
            return f"Acción '{action}' no reconocida en task_manager."

action_registry.register(TaskManagerAction)
