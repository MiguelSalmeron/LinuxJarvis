import os
import json
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator

def get_base_dir() -> Path:
    # Retorna la ruta raíz de Mark-XXXIX
    return Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    """
    Configuración centralizada de J.A.R.V.I.S.
    Carga variables desde el entorno, de un archivo .env o de un archivo JSON fallback de forma segura.
    """
    
    gemini_api_key: str = Field(
        default="",
        alias="GEMINI_API_KEY",
        description="API Key de Gemini para el agente"
    )
    
    # Permitir configuraciones desde archivo .env de forma transparente
    model_config = SettingsConfigDict(
        env_file=str(get_base_dir() / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def load_fallback_keys(cls, v: str) -> str:
        """Si la clave está vacía, intenta cargarla desde config/api_keys.json para fallback legacy."""
        if v:
            return v
            
        base_dir = get_base_dir()
        json_path = base_dir / "config" / "api_keys.json"
        
        if json_path.exists():
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("gemini_api_key", "")
            except Exception as e:
                print(f"[Settings] ⚠️ Error leyendo fallback config/api_keys.json: {e}")
                
        return v

# Instancia única global de la configuración
settings = Settings()
