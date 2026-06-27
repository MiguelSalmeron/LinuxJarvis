import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Callable

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google.auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from core.base_action import BaseAction, action_registry

SCOPES = ["https://www.googleapis.com/auth/calendar"]

def _get_paths():
    base_dir = Path(__file__).resolve().parent.parent
    config_dir = base_dir / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    token_path = config_dir / "calendar_token.json"
    creds_path = config_dir / "credentials.json"
    return token_path, creds_path

def _get_calendar_credentials() -> Any:
    token_path, creds_path = _get_paths()
    creds = None

    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        except Exception as e:
            print(f"[CalendarSync] Error loading token: {e}")

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                with open(token_path, "w", encoding="utf-8") as token_file:
                    token_file.write(creds.to_json())
            except Exception as e:
                print(f"[CalendarSync] Error refreshing token: {e}")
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

    return creds

def get_upcoming_events(hours: int = 24) -> str:
    """Helper function to fetch upcoming events for JARVIS system context."""
    try:
        creds = _get_calendar_credentials()
        service = build("calendar", "v3", credentials=creds)
        
        now = datetime.utcnow()
        time_min = now.isoformat() + "Z"
        time_max = (now + timedelta(hours=hours)).isoformat() + "Z"
        
        events_result = service.events().list(
            calendarId="primary",
            timeMin=time_min,
            timeMax=time_max,
            singleEvents=True,
            orderBy="startTime"
        ).execute()
        
        events = events_result.get("items", [])
        if not events:
            return ""
            
        lines = []
        for event in events:
            start = event["start"].get("dateTime", event["start"].get("date"))
            summary = event.get("summary", "Sin título")
            lines.append(f"- {start}: {summary}")
            
        return "\n".join(lines)
    except Exception as e:
        print(f"[CalendarSync] Failed to fetch context events: {e}")
        return ""

class CalendarSyncAction(BaseAction):
    @property
    def name(self) -> str:
        return "calendar_sync"

    @property
    def description(self) -> str:
        return "Gestiona Google Calendar: ver eventos, crear, modificar, eliminar."

    def execute(self, parameters: Dict[str, Any], player: Any = None, speak: Callable | None = None, **kwargs) -> str:
        action = parameters.get("action")
        if not action:
            return "Error: Falta el parámetro 'action'."

        try:
            creds = _get_calendar_credentials()
            service = build("calendar", "v3", credentials=creds)
        except FileNotFoundError as e:
            return f"Error de Configuración: {str(e)}"
        except Exception as e:
            return f"Error de Autenticación con Google Calendar API: {str(e)}"

        try:
            if action in ["today", "tomorrow", "week"]:
                return self._list_events(service, action, parameters)
            elif action == "next_event":
                return self._get_next_event(service)
            elif action == "create":
                return self._create_event(service, parameters)
            elif action == "delete":
                return self._delete_event(service, parameters)
            elif action == "update":
                return self._update_event(service, parameters)
            else:
                return f"Acción '{action}' no reconocida en calendar_sync."
        except Exception as e:
            return f"Error ejecutando acción de calendario '{action}': {str(e)}"

    def _list_events(self, service, timeframe: str, parameters: Dict[str, Any]) -> str:
        now = datetime.utcnow()
        custom_date_str = parameters.get("date")
        
        if custom_date_str:
            try:
                base_date = datetime.strptime(custom_date_str, "%Y-%m-%d")
            except ValueError:
                return "Error: Formato de fecha 'date' inválido. Debe ser YYYY-MM-DD."
        else:
            base_date = now

        if timeframe == "today":
            start_dt = base_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_dt = base_date.replace(hour=23, minute=59, second=59, microsecond=999999)
            title = f"eventos para hoy ({start_dt.strftime('%Y-%m-%d')})"
        elif timeframe == "tomorrow":
            start_dt = (base_date + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            end_dt = start_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            title = f"eventos para mañana ({start_dt.strftime('%Y-%m-%d')})"
        else: # week
            start_dt = base_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_dt = start_dt + timedelta(days=7)
            title = f"eventos para los próximos 7 días"

        time_min = start_dt.isoformat() + "Z"
        time_max = end_dt.isoformat() + "Z"

        events_result = service.events().list(
            calendarId="primary",
            timeMin=time_min,
            timeMax=time_max,
            singleEvents=True,
            orderBy="startTime"
        ).execute()

        events = events_result.get("items", [])
        if not events:
            return f"No hay {title}."

        lines = [f"=== {title.upper()} ==="]
        for event in events:
            start = event["start"].get("dateTime", event["start"].get("date"))
            # Format nicely
            if "T" in start:
                dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
                time_str = dt.strftime("%Y-%m-%d %H:%M")
            else:
                time_str = f"{start} (Todo el día)"
                
            summary = event.get("summary", "Sin título")
            desc = f" - {event.get('description')}" if event.get('description') else ""
            lines.append(f"- [ID: {event['id']}] {time_str}: {summary}{desc}")

        return "\n".join(lines)

    def _get_next_event(self, service) -> str:
        now = datetime.utcnow().isoformat() + "Z"
        events_result = service.events().list(
            calendarId="primary",
            timeMin=now,
            maxResults=1,
            singleEvents=True,
            orderBy="startTime"
        ).execute()

        events = events_result.get("items", [])
        if not events:
            return "No tienes próximos eventos programados."

        event = events[0]
        start = event["start"].get("dateTime", event["start"].get("date"))
        if "T" in start:
            dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
            time_str = dt.strftime("%Y-%m-%d %H:%M")
        else:
            time_str = f"{start} (Todo el día)"

        return f"Próximo evento: {event.get('summary', 'Sin título')} programado para {time_str}. ID: {event['id']}"

    def _create_event(self, service, parameters: Dict[str, Any]) -> str:
        title = parameters.get("title")
        start_time_str = parameters.get("start_time") # "HH:MM"
        end_time_str = parameters.get("end_time") # "HH:MM"
        date_str = parameters.get("date") # "YYYY-MM-DD"

        if not title or not start_time_str or not date_str:
            return "Error: Se requieren los parámetros 'title', 'start_time' y 'date' para crear un evento."

        # Parse date and start time
        try:
            start_dt = datetime.strptime(f"{date_str} {start_time_str}", "%Y-%m-%d %H:%M")
        except ValueError:
            return "Error: Formato inválido. 'date' debe ser YYYY-MM-DD y 'start_time' HH:MM."

        # If end time not specified, default to 1 hour after start
        if end_time_str:
            try:
                end_dt = datetime.strptime(f"{date_str} {end_time_str}", "%Y-%m-%d %H:%M")
            except ValueError:
                return "Error: Formato inválido para 'end_time'. Debe ser HH:MM."
        else:
            end_dt = start_dt + timedelta(hours=1)

        # Set time zones (using local system or custom)
        # For simplicity, we use local time offset in the ISO format
        start_iso = start_dt.astimezone().isoformat()
        end_iso = end_dt.astimezone().isoformat()

        event_body = {
            "summary": title,
            "location": parameters.get("location", ""),
            "description": parameters.get("description", ""),
            "start": {
                "dateTime": start_iso,
                "timeZone": str(datetime.now().astimezone().tzinfo),
            },
            "end": {
                "dateTime": end_iso,
                "timeZone": str(datetime.now().astimezone().tzinfo),
            }
        }

        # Handle reminders
        reminder_minutes = parameters.get("reminder_minutes")
        if reminder_minutes:
            event_body["reminders"] = {
                "useDefault": False,
                "overrides": [
                    {"method": "popup", "minutes": int(reminder_minutes)},
                    {"method": "email", "minutes": int(reminder_minutes)}
                ]
            }

        event = service.events().insert(calendarId="primary", body=event_body).execute()
        return f"Evento creado con éxito: '{title}'. ID: {event.get('id')}."

    def _delete_event(self, service, parameters: Dict[str, Any]) -> str:
        event_id = parameters.get("event_id")
        if not event_id:
            return "Error: Se requiere el parámetro 'event_id' para eliminar un evento."

        service.events().delete(calendarId="primary", eventId=event_id).execute()
        return f"Evento con ID '{event_id}' eliminado con éxito."

    def _update_event(self, service, parameters: Dict[str, Any]) -> str:
        event_id = parameters.get("event_id")
        if not event_id:
            return "Error: Se requiere el parámetro 'event_id' para actualizar un evento."

        # Fetch original event
        event = service.events().get(calendarId="primary", eventId=event_id).execute()

        # Update fields if provided
        title = parameters.get("title")
        if title:
            event["summary"] = title
            
        location = parameters.get("location")
        if location:
            event["location"] = location

        description = parameters.get("description")
        if description:
            event["description"] = description

        date_str = parameters.get("date")
        start_time_str = parameters.get("start_time")
        if date_str or start_time_str:
            # We need to compute new times. Use existing date/time as fallback.
            orig_start = event["start"].get("dateTime", event["start"].get("date"))
            # Parse original start to datetime
            if "T" in orig_start:
                orig_dt = datetime.fromisoformat(orig_start)
            else:
                orig_dt = datetime.strptime(orig_start, "%Y-%m-%d")

            new_date = date_str if date_str else orig_dt.strftime("%Y-%m-%d")
            new_time = start_time_str if start_time_str else orig_dt.strftime("%H:%M")

            try:
                start_dt = datetime.strptime(f"{new_date} {new_time}", "%Y-%m-%d %H:%M")
            except ValueError:
                return "Error: Formato de fecha o hora inválido."

            end_time_str = parameters.get("end_time")
            if end_time_str:
                try:
                    end_dt = datetime.strptime(f"{new_date} {end_time_str}", "%Y-%m-%d %H:%M")
                except ValueError:
                    return "Error: Formato de 'end_time' inválido."
            else:
                # Keep original duration
                orig_end = event["end"].get("dateTime", event["end"].get("date"))
                if "T" in orig_end:
                    orig_end_dt = datetime.fromisoformat(orig_end)
                    duration = orig_end_dt - orig_dt
                else:
                    duration = timedelta(hours=1)
                end_dt = start_dt + duration

            event["start"] = {
                "dateTime": start_dt.astimezone().isoformat(),
                "timeZone": str(datetime.now().astimezone().tzinfo),
            }
            event["end"] = {
                "dateTime": end_dt.astimezone().isoformat(),
                "timeZone": str(datetime.now().astimezone().tzinfo),
            }

        updated_event = service.events().update(calendarId="primary", eventId=event_id, body=event).execute()
        return f"Evento '{updated_event.get('summary')}' (ID: {event_id}) actualizado con éxito."

action_registry.register(CalendarSyncAction)
