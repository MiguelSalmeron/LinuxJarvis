import base64
import json
import os
from pathlib import Path
from email.mime.text import MIMEText
from typing import Any, Dict, Callable

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google.auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from core.base_action import BaseAction, action_registry

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify"
]

class EmailManagerAction(BaseAction):
    @property
    def name(self) -> str:
        return "email_manager"

    @property
    def description(self) -> str:
        return "Gestiona emails: leer, buscar, responder, enviar, marcar leídos."

    def _get_paths(self):
        base_dir = Path(__file__).resolve().parent.parent
        config_dir = base_dir / "config"
        config_dir.mkdir(parents=True, exist_ok=True)
        token_path = config_dir / "email_token.json"
        creds_path = config_dir / "credentials.json"
        return token_path, creds_path

    def _get_gmail_service(self) -> Any:
        token_path, creds_path = self._get_paths()
        creds = None

        if token_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
            except Exception as e:
                print(f"[EmailManager] Error al cargar token existente: {e}")

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                    with open(token_path, "w", encoding="utf-8") as token_file:
                        token_file.write(creds.to_json())
                except Exception as e:
                    print(f"[EmailManager] Error al refrescar token: {e}")
                    creds = None
            else:
                if not creds_path.exists():
                    raise FileNotFoundError(
                        f"Falta archivo de credenciales. Por favor descarga 'credentials.json' de Google Cloud Console y colócalo en '{creds_path}'."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
                creds = flow.run_local_server(port=0)
                with open(token_path, "w", encoding="utf-8") as token_file:
                    token_file.write(creds.to_json())

        return build("gmail", "v1", credentials=creds)

    def execute(self, parameters: Dict[str, Any], player: Any = None, speak: Callable | None = None, **kwargs) -> str:
        action = parameters.get("action", "unread_count")
        
        try:
            service = self._get_gmail_service()
        except FileNotFoundError as e:
            return f"Error de Configuración: {str(e)}"
        except Exception as e:
            return f"Error de Autenticación con Google API: {str(e)}"

        try:
            if action == "unread_count":
                return self._get_unread_count(service)
            elif action == "read":
                return self._read_emails(service, parameters)
            elif action == "search":
                return self._search_emails(service, parameters)
            elif action == "send":
                return self._send_email(service, parameters)
            elif action == "reply":
                return self._reply_email(service, parameters)
            elif action == "mark_read":
                return self._mark_read(service, parameters)
            elif action == "list_labels":
                return self._list_labels(service)
            else:
                return f"Acción '{action}' no es soportada en email_manager."
        except Exception as e:
            return f"Error al ejecutar la acción de email '{action}': {str(e)}"

    def _get_unread_count(self, service) -> str:
        results = service.users().messages().list(userId="me", q="is:unread").execute()
        messages = results.get("messages", [])
        return f"Tienes {len(messages)} email(s) no leído(s)."

    def _list_labels(self, service) -> str:
        results = service.users().labels().list(userId="me").execute()
        labels = results.get("labels", [])
        if not labels:
            return "No se encontraron etiquetas."
        names = [label["name"] for label in labels]
        return f"Etiquetas disponibles: {', '.join(names)}"

    def _read_emails(self, service, parameters: Dict[str, Any]) -> str:
        label = parameters.get("label", "INBOX").upper()
        max_results = parameters.get("max_results", 5)
        
        q = f"label:{label}" if label != "ALL" else ""
        results = service.users().messages().list(userId="me", q=q, maxResults=max_results).execute()
        messages = results.get("messages", [])
        
        if not messages:
            return f"No hay emails en {label}."

        output_lines = [f"=== Últimos {len(messages)} emails en {label} ==="]
        for msg in messages:
            msg_data = service.users().messages().get(userId="me", id=msg["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
            headers = msg_data.get("payload", {}).get("headers", [])
            
            subject = "Sin Asunto"
            sender = "Desconocido"
            date = "Desconocida"
            
            for h in headers:
                if h["name"] == "Subject":
                    subject = h["value"]
                elif h["name"] == "From":
                    sender = h["value"]
                elif h["name"] == "Date":
                    date = h["value"]
            
            output_lines.append(f"- [ID: {msg['id']}] De: {sender} | Asunto: {subject} ({date})")
            
        return "\n".join(output_lines)

    def _search_emails(self, service, parameters: Dict[str, Any]) -> str:
        query = parameters.get("query")
        if not query:
            return "Error: Falta el parámetro 'query' para buscar."
        
        max_results = parameters.get("max_results", 5)
        results = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
        messages = results.get("messages", [])
        
        if not messages:
            return f"No se encontraron emails que coincidan con la búsqueda: '{query}'."

        output_lines = [f"=== Resultados de búsqueda para: '{query}' (Máx {max_results}) ==="]
        for msg in messages:
            msg_data = service.users().messages().get(userId="me", id=msg["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
            headers = msg_data.get("payload", {}).get("headers", [])
            
            subject = "Sin Asunto"
            sender = "Desconocido"
            
            for h in headers:
                if h["name"] == "Subject":
                    subject = h["value"]
                elif h["name"] == "From":
                    sender = h["value"]
            
            output_lines.append(f"- [ID: {msg['id']}] De: {sender} | Asunto: {subject}")
            
        return "\n".join(output_lines)

    def _send_email(self, service, parameters: Dict[str, Any]) -> str:
        to = parameters.get("to")
        subject = parameters.get("subject", "Enviado desde JARVIS")
        body = parameters.get("body")
        
        if not to or not body:
            return "Error: Se requieren los parámetros 'to' y 'body' para enviar un email."
            
        message = MIMEText(body)
        message["to"] = to
        message["subject"] = subject
        
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        create_message = {"raw": raw_message}
        
        send_result = service.users().messages().send(userId="me", body=create_message).execute()
        return f"Email enviado con éxito a {to}. ID de mensaje: {send_result.get('id')}."

    def _reply_email(self, service, parameters: Dict[str, Any]) -> str:
        email_id = parameters.get("email_id")
        body = parameters.get("body")
        
        if not email_id or not body:
            return "Error: Se requieren los parámetros 'email_id' y 'body' para responder a un email."
            
        # Get original message to fetch threadId and headers for correct reply structure
        orig = service.users().messages().get(userId="me", id=email_id, format="metadata", metadataHeaders=["Subject", "Message-ID", "From"]).execute()
        thread_id = orig.get("threadId")
        headers = orig.get("payload", {}).get("headers", [])
        
        orig_subject = ""
        orig_msg_id = ""
        orig_from = ""
        
        for h in headers:
            if h["name"] == "Subject":
                orig_subject = h["value"]
            elif h["name"] == "Message-ID":
                orig_msg_id = h["value"]
            elif h["name"] == "From":
                orig_from = h["value"]
                
        # Format "Subject" with "Re: " if not present
        if orig_subject and not orig_subject.lower().startswith("re:"):
            subject = f"Re: {orig_subject}"
        else:
            subject = orig_subject
            
        message = MIMEText(body)
        message["to"] = orig_from
        message["subject"] = subject
        
        if orig_msg_id:
            message["In-Reply-To"] = orig_msg_id
            message["References"] = orig_msg_id
            
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        reply_body = {"raw": raw_message, "threadId": thread_id}
        
        send_result = service.users().messages().send(userId="me", body=reply_body).execute()
        return f"Respuesta enviada con éxito. ID de mensaje: {send_result.get('id')}."

    def _mark_read(self, service, parameters: Dict[str, Any]) -> str:
        email_id = parameters.get("email_id")
        if not email_id:
            return "Error: Se requiere el parámetro 'email_id' para marcar como leído."
            
        service.users().messages().batchModify(
            userId="me",
            body={
                "ids": [email_id],
                "removeLabelIds": ["UNREAD"]
            }
        ).execute()
        return f"Email con ID '{email_id}' marcado como leído."

action_registry.register(EmailManagerAction)
