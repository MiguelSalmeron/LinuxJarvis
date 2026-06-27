from abc import ABC, abstractmethod
from typing import Any, Callable, Dict

class BaseAction(ABC):
    """
    Clase base abstracta para todas las acciones (plugins) del agente.
    Impone una interfaz estandarizada para facilitar la mantenibilidad y el registro dinámico.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """El identificador único de la acción (ej. 'web_search')."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Descripción concisa de lo que hace la acción."""
        pass

    @abstractmethod
    def execute(self, parameters: Dict[str, Any], player: Any = None, speak: Callable | None = None, **kwargs) -> str:
        """
        Método central de ejecución.
        
        Args:
            parameters: Diccionario con los parámetros pasados por el Planner.
            player: Instancia opcional (ej. para logging o estado de UI).
            speak: Función opcional para respuesta de voz.
            kwargs: Argumentos adicionales de contexto.
            
        Returns:
            str: El resultado de la acción.
        """
        pass

class ActionRegistry:
    """
    Registro dinámico de acciones. Permite registrar y recuperar plugins sin modificar el core.
    """
    def __init__(self):
        self._actions: Dict[str, BaseAction] = {}

    def register(self, action_class: type[BaseAction]):
        """Registra una clase de acción instanciándola."""
        action = action_class()
        if action.name in self._actions:
            raise ValueError(f"La acción '{action.name}' ya está registrada.")
        self._actions[action.name] = action

    def get_action(self, name: str) -> BaseAction | None:
        """Recupera una acción por su nombre."""
        return self._actions.get(name)

    def execute_action(self, name: str, parameters: Dict[str, Any], player: Any = None, speak: Callable | None = None, **kwargs) -> str:
        """Encuentra y ejecuta la acción, manejando los fallos."""
        action = self.get_action(name)
        if not action:
            raise ValueError(f"Tool '{name}' no encontrado en el registro.")
        return action.execute(parameters, player=player, speak=speak, **kwargs)

# Instancia global del registro para facilitar el uso en todo el sistema.
action_registry = ActionRegistry()
