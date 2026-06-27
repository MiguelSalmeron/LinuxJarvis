import os
import sys
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

logger = logging.getLogger("Jarvis.ChromaMemory")

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()

class ChromaMemoryDB:
    """
    Maneja la base de datos vectorial local utilizando ChromaDB.
    Se encarga de almacenar y realizar búsquedas de similitud semántica (RAG) 
    para la Memoria Episódica, Notas y Documentos indexados.
    """
    def __init__(self, persist_directory: Optional[str] = None):
        if persist_directory is None:
            persist_directory = str(BASE_DIR / "data" / "chroma_db")
        
        # Asegurar que el directorio de persistencia existe
        os.makedirs(persist_directory, exist_ok=True)
        
        try:
            import chromadb
            from chromadb.config import Settings
            
            self.client = chromadb.PersistentClient(
                path=persist_directory,
                settings=Settings(anonymized_telemetry=False)
            )
            
            # Crear o recuperar colección para memorias generales
            self.collection = self.client.get_or_create_collection(
                name="jarvis_memories",
                metadata={"hnsw:space": "cosine"} # Usar similitud de coseno
            )
            logger.info("📦 Base de datos vectorial ChromaDB inicializada exitosamente.")
        except Exception as e:
            logger.error(f"Error al inicializar ChromaDB: {e}")
            self.collection = None

    def upsert_memory(self, text: str, category: str, key: str, metadata: Optional[Dict[str, Any]] = None):
        """Guarda o actualiza una memoria en la base vectorial con metadatos."""
        if self.collection is None:
            return
            
        if not metadata:
            metadata = {}
            
        metadata.update({
            "category": category,
            "key": key,
            "updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
        # ID único basado en la categoría y la clave de la memoria
        doc_id = f"{category}_{key}"
        
        try:
            self.collection.upsert(
                documents=[text],
                metadatas=[metadata],
                ids=[doc_id]
            )
            logger.info(f"💾 [ChromaDB] Upsert: {doc_id} = '{text[:60]}...'")
        except Exception as e:
            logger.error(f"Error al guardar memoria en ChromaDB: {e}")

    def delete_memory(self, category: str, key: str):
        """Elimina una memoria de la base vectorial."""
        if self.collection is None:
            return
            
        doc_id = f"{category}_{key}"
        try:
            self.collection.delete(ids=[doc_id])
            logger.info(f"🗑️ [ChromaDB] Delete: {doc_id}")
        except Exception as e:
            logger.error(f"Error al eliminar memoria en ChromaDB: {e}")

    def query_semantic_memories(self, query_text: str, n_results: int = 5) -> List[Dict[str, Any]]:
        """Busca memorias relevantes semánticamente según un texto de consulta."""
        if self.collection is None or not query_text.strip():
            return []
            
        try:
            results = self.collection.query(
                query_texts=[query_text],
                n_results=n_results
            )
            
            formatted_results = []
            if results and results["documents"] and len(results["documents"][0]) > 0:
                documents = results["documents"][0]
                metadatas = results["metadatas"][0]
                distances = results["distances"][0] if "distances" in results else [0.0]*len(documents)
                
                for doc, meta, dist in zip(documents, metadatas, distances):
                    formatted_results.append({
                        "text": doc,
                        "category": meta.get("category"),
                        "key": meta.get("key"),
                        "updated": meta.get("updated"),
                        "distance": dist
                    })
            return formatted_results
        except Exception as e:
            logger.error(f"Error al realizar consulta semántica en ChromaDB: {e}")
            return []

    def peek_recent_memories(self, limit: int = 5) -> List[Dict[str, Any]]:
        """Devuelve las memorias más recientes guardadas en la base de datos."""
        if self.collection is None:
            return []
            
        try:
            results = self.collection.peek(limit=limit)
            formatted_results = []
            if results and results["documents"]:
                for doc, meta in zip(results["documents"], results["metadatas"]):
                    formatted_results.append({
                        "text": doc,
                        "category": meta.get("category"),
                        "key": meta.get("key"),
                        "updated": meta.get("updated")
                    })
            return formatted_results
        except Exception as e:
            logger.error(f"Error al peeker ChromaDB: {e}")
            return []
