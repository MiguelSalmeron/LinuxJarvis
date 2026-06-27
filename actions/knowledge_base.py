import os
from pathlib import Path
from typing import Any, Dict, List, Callable

from core.base_action import BaseAction, action_registry

# Handle optional imports gracefully to prevent JARVIS crashing at startup
CHROMA_AVAILABLE = False
try:
    import chromadb
    from sentence_transformers import SentenceTransformer
    CHROMA_AVAILABLE = True
except ImportError:
    pass

class KnowledgeBaseAction(BaseAction):
    def __init__(self):
        self._client = None
        self._collection = None
        self._model = None

    @property
    def name(self) -> str:
        return "knowledge_base"

    @property
    def description(self) -> str:
        return "Busca en documentos del usuario: PDFs, notas, código, páginas guardadas utilizando RAG."

    def _init_db(self):
        if not CHROMA_AVAILABLE:
            raise ImportError(
                "ChromaDB o SentenceTransformers no están instalados. "
                "Ejecuta 'pip install chromadb sentence-transformers' para habilitar RAG."
            )
        
        if self._client is None:
            base_dir = Path(__file__).resolve().parent.parent
            persist_dir = base_dir / "knowledge" / "chroma_db"
            persist_dir.parent.mkdir(parents=True, exist_ok=True)
            
            self._client = chromadb.PersistentClient(path=str(persist_dir))
            self._collection = self._client.get_or_create_collection("jarvis_knowledge")
            # Load standard lightweight model
            self._model = SentenceTransformer("all-MiniLM-L6-v2")

    def execute(self, parameters: Dict[str, Any], player: Any = None, speak: Callable | None = None, **kwargs) -> str:
        action = parameters.get("action")
        if not action:
            return "Error: Falta el parámetro 'action'."

        try:
            self._init_db()
        except ImportError as e:
            return f"Error de Configuración: {str(e)}"
        except Exception as e:
            return f"Error inicializando ChromaDB local: {str(e)}"

        try:
            if action == "index_file":
                return self._index_file_action(parameters)
            elif action == "index_folder":
                return self._index_folder_action(parameters)
            elif action == "search":
                return self._search_action(parameters)
            elif action == "list_sources":
                return self._list_sources_action()
            elif action == "stats":
                return self._stats_action()
            else:
                return f"Acción '{action}' no es reconocida en knowledge_base."
        except Exception as e:
            return f"Error ejecutando acción de RAG '{action}': {str(e)}"

    def _chunk_text(self, text: str, chunk_size: int = 600, overlap: int = 120) -> List[str]:
        chunks = []
        if not text:
            return chunks
        
        words = text.split()
        current_chunk = []
        current_len = 0
        
        for word in words:
            current_chunk.append(word)
            current_len += len(word) + 1
            if current_len >= chunk_size:
                chunks.append(" ".join(current_chunk))
                # Keep overlap
                overlap_words = current_chunk[-max(1, int(overlap / 6)):]
                current_chunk = overlap_words
                current_len = sum(len(w) + 1 for w in current_chunk)
                
        if current_chunk:
            chunks.append(" ".join(current_chunk))
            
        return chunks

    def _read_file_content(self, path: Path, source_type: str) -> str:
        # Standard txt, md, py, js files
        if source_type in ["markdown", "code", "obsidian"] or path.suffix in [".txt", ".md", ".py", ".js", ".json", ".html", ".css"]:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        elif path.suffix == ".pdf":
            try:
                import pypdf
                reader = pypdf.PdfReader(path)
                text = []
                for page in reader.pages:
                    text.append(page.extract_text() or "")
                return "\n".join(text)
            except ImportError:
                raise ImportError("Se requiere el paquete 'pypdf' para indexar archivos PDF. Ejecuta 'pip install pypdf'.")
        else:
            # Fallback text reading
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()

    def _index_file_action(self, parameters: Dict[str, Any]) -> str:
        path_str = parameters.get("path")
        if not path_str:
            return "Error: Se requiere el parámetro 'path' para indexar."
            
        source_type = parameters.get("source_type", "auto").lower()
        file_path = Path(path_str).resolve()
        
        if not file_path.exists() or not file_path.is_file():
            return f"Error: El archivo en la ruta '{path_str}' no existe o no es un archivo válido."

        content = self._read_file_content(file_path, source_type)
        if not content.strip():
            return "El archivo está vacío, no se indexó nada."

        chunks = self._chunk_text(content)
        if not chunks:
            return "No se generaron fragmentos para indexar."

        embeddings = self._model.encode(chunks)
        
        # Prepare lists for Chroma
        documents = chunks
        metadatas = []
        ids = []
        
        for i, chunk in enumerate(chunks):
            metadatas.append({
                "source": str(file_path),
                "filename": file_path.name,
                "type": source_type if source_type != "auto" else file_path.suffix.replace(".", ""),
                "chunk_index": i
            })
            ids.append(f"{file_path.name}_{i}_{file_path.stat().st_mtime}")

        # Add to collection
        self._collection.add(
            documents=documents,
            embeddings=embeddings.tolist(),
            metadatas=metadatas,
            ids=ids
        )
        
        return f"Éxito: Indexados {len(chunks)} fragmentos del archivo '{file_path.name}'."

    def _index_folder_action(self, parameters: Dict[str, Any]) -> str:
        path_str = parameters.get("path")
        if not path_str:
            return "Error: Se requiere el parámetro 'path' para indexar la carpeta."
            
        source_type = parameters.get("source_type", "auto").lower()
        folder_path = Path(path_str).resolve()
        
        if not folder_path.exists() or not folder_path.is_dir():
            return f"Error: La ruta '{path_str}' no existe o no es una carpeta."

        allowed_extensions = {".txt", ".md", ".py", ".js", ".json", ".pdf", ".html", ".css", ".csv"}
        indexed_count = 0
        total_chunks = 0

        for root, _, files in os.walk(folder_path):
            for file in files:
                file_path = Path(root) / file
                if file_path.suffix in allowed_extensions:
                    try:
                        content = self._read_file_content(file_path, source_type)
                        if not content.strip():
                            continue
                            
                        chunks = self._chunk_text(content)
                        if not chunks:
                            continue
                            
                        embeddings = self._model.encode(chunks)
                        metadatas = [{
                            "source": str(file_path),
                            "filename": file_path.name,
                            "type": source_type if source_type != "auto" else file_path.suffix.replace(".", ""),
                            "chunk_index": i
                        } for i in range(len(chunks))]
                        
                        ids = [f"{file_path.name}_{i}_{file_path.stat().st_mtime}" for i in range(len(chunks))]
                        
                        self._collection.add(
                            documents=chunks,
                            embeddings=embeddings.tolist(),
                            metadatas=metadatas,
                            ids=ids
                        )
                        indexed_count += 1
                        total_chunks += len(chunks)
                    except Exception as e:
                        print(f"[KnowledgeBase] Error indexando '{file_path.name}': {e}")

        return f"Éxito: Indexados {indexed_count} archivos de la carpeta '{folder_path.name}' con un total de {total_chunks} fragmentos."

    def _search_action(self, parameters: Dict[str, Any]) -> str:
        query = parameters.get("query")
        if not query:
            return "Error: Se requiere el parámetro 'query' para realizar la búsqueda."
            
        max_results = parameters.get("max_results", 3)
        embedding = self._model.encode([query]).tolist()
        
        results = self._collection.query(
            query_embeddings=embedding,
            n_results=max_results
        )

        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        if not documents:
            return f"No se encontraron fragmentos relevantes para: '{query}'."

        output = [f"=== Resultados RAG para: '{query}' ==="]
        for doc, meta, dist in zip(documents, metadatas, distances):
            score = round(1 - dist, 4) if dist is not None else "N/A"
            filename = meta.get("filename", "Desconocido")
            chunk_idx = meta.get("chunk_index", 0)
            output.append(f"\n[Fuente: {filename} (Chunk {chunk_idx}) | Similitud: {score}]")
            output.append(f"Content: {doc}")
            
        return "\n".join(output)

    def _list_sources_action(self) -> str:
        data = self._collection.get()
        metadatas = data.get("metadatas", [])
        if not metadatas:
            return "La base de conocimientos está vacía."

        sources = set()
        for meta in metadatas:
            sources.add(meta.get("filename", "Desconocido"))

        return f"Archivos indexados en la base de conocimientos:\n- " + "\n- ".join(sources)

    def _stats_action(self) -> str:
        count = self._collection.count()
        return f"Base de conocimientos de J.A.R.V.I.S activa. Fragmentos vectoriales indexados actualmente: {count}."

# Try self-registering if chroma is pre-installed, or register anyways to ensure Executor sees the class
action_registry.register(KnowledgeBaseAction)
