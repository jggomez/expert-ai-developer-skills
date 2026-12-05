"""English and Spanish for the desktop app and its alerts. The CLI and the HTML report stay in English.

English is the source text, so it is returned untouched. Spanish insights are written from each
insight's measured evidence, which means translation can never change a figure. Other backend
messages go through a phrase table: text it does not know stays in English instead of breaking.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Final

__all__ = ["DEFAULT_LANGUAGE", "INSIGHT_TEXT", "LANGUAGES", "UI", "localize_budget_line", "localize_insights",
           "money", "translate"]

DEFAULT_LANGUAGE: Final = "en"
LANGUAGES: Final = ("en", "es")
_SPANISH: Final = "es"

UI: Final[Mapping[str, Mapping[str, str]]] = {
    "en": {
        "nav.label": "Screens", "nav.live": "Live", "nav.history": "History", "nav.insights": "Insights",
        "nav.settings": "Settings", "language.label": "Language",
        "status.loading": "Loading…", "status.updating": "Updating data…",
        "status.updating_saved": "Updating data. Showing the last saved figures.",
        "status.updated": "Updated {time}", "status.error": "Could not load data: {message}",
        "level.ok": "On track", "level.warn": "Near limit", "level.over": "Over limit",
        "check.ok": "OK", "check.warn": "WARN", "check.fail": "FAIL",
        "live.today": "Today", "live.month": "This month", "live.forecast": "Month-end forecast",
        "live.forecast_note": "Estimate from the last 7 days", "live.plan": "Plan value",
        "live.plan_note": "List-price usage against your plan", "live.budgets": "Budgets",
        "live.sessions": "Active sessions", "live.no_sessions": "No session has been active in the last 15 minutes.",
        "live.not_set": "Not set", "live.no_budgets": "No budgets yet. Add one in Settings.",
        "live.budget_used": "{spent} of {limit}", "live.percent_used": "{percent}% used",
        "live.tokens": "{count}k tokens", "live.just_now": "Just now", "live.minutes_ago": "{minutes} min ago",
        "common.project": "Project", "common.host": "Host", "common.calls": "Calls", "common.cost": "Cost",
        "common.context": "Context", "common.last_activity": "Last activity", "common.sessions": "Sessions",
        "common.tasks": "Tasks", "common.tokens": "Tokens", "common.share": "Share", "common.date": "Date",
        "common.month": "Month", "common.started": "Started",
        "common.list_price_note": "Costs use API list prices. They are not what your plan charges.",
        "history.title": "History", "history.period": "Period", "history.all_time": "All time",
        "history.last_7": "Last 7 days", "history.last_30": "Last 30 days", "history.last_90": "Last 90 days",
        "history.all_projects": "All projects", "history.spent": "Spent",
        "history.estimated": "{amount} estimated", "history.by_day": "By day", "history.by_month": "By month",
        "history.by_project": "By project", "history.as_table": "View as a table",
        "history.chart_label": "Cost per day", "history.hover_hint": "Hover over a day to see its figures.",
        "history.day_detail": "{date}: {cost}, {calls} calls, {sessions} sessions",
        "history.shown": "Showing the latest {shown} of {total} sessions.", "history.empty": "No activity in this period.",
        "insights.title": "Where to cut", "insights.period": "{from} to {to}. Findings are measured, and savings are estimates.",
        "insights.saving": "About {amount} (estimate)", "insights.no_saving": "No savings estimate",
        "insights.none": "No rule fired in this period.",
        "settings.budgets": "Budgets and alerts", "settings.daily": "Daily budget (USD)",
        "settings.monthly": "Monthly budget (USD)", "settings.plan": "Plan price per month (USD)",
        "settings.no_limit": "No limit", "settings.notifications": "Notifications",
        "settings.notify_auto": "Sessions and long tasks", "settings.notify_session": "Sessions only",
        "settings.notify_long": "Long tasks only", "settings.notify_off": "Off", "settings.save": "Save",
        "settings.collect": "Collect now", "settings.diagnostics": "Diagnostics", "settings.saved": "Saved",
        "settings.collecting": "Collecting…", "settings.collected": "Collected in {seconds} s",
        "settings.collect_busy": "Busy. Try again in a minute.", "settings.collect_failed": "Collect failed",
        "nav.changes": "Changes",
        "changes.title": "Change your AI settings",
        "changes.intro": "Nothing changes until you confirm the preview, and every change can be undone.",
        "changes.current": "Now: {value}",
        "changes.unset": "Now: host default",
        "changes.preview": "Preview",
        "changes.confirm": "Apply change",
        "changes.cancel": "Cancel",
        "changes.same": "That is already the current value.",
        "changes.applied": "Applied. New sessions will use it.",
        "changes.undone": "Undone.",
        "changes.history": "History",
        "changes.none": "No changes yet.",
        "changes.when": "Date",
        "changes.what": "Change",
        "changes.values": "Values",
        "changes.effect": "After the change",
        "changes.undo": "Undo",
        "changes.undone_label": "Undone",
        "changes.effect_wait": "Not enough tasks yet ({tasks} of 5)",
        "changes.effect_figures": "Cost per task {before} → {after}. Retries per task {retries_before} → {retries_after}. Other things may have changed too.",
        "changes.prepare": "Prepare this change",
        "action.claude.model": "Claude Code: default model",
        "action.claude.model.note": "Open and resumed sessions can keep their model. A cheaper model may need more rework, so check the history below.",
        "action.claude.effort.opus": "Claude Code: Opus 5.5 effort",
        "action.claude.effort.opus.note": "Lower effort uses fewer tokens per task, and may need more rework.",
        "action.claude.effort.sonnet": "Claude Code: Sonnet 5.5 effort",
        "action.claude.effort.sonnet.note": "Lower effort uses fewer tokens per task, and may need more rework.",
        "action.claude.autocompact": "Claude Code: compact earlier (% of the window)",
        "action.claude.autocompact.note": "Keeps long sessions cheaper, and summarizes older context sooner. Values above the default have no effect.",
        "action.antigravity.model": "Antigravity CLI: default model",
        "action.antigravity.model.note": "Lists the models you used in the last 30 days. The Antigravity IDE and app are not affected.",
        "history.p50": "P50", "history.p95": "P95", "history.model_speed": "Model response time", "history.model": "Model", "history.estimated_time": "about {value}",
        "history.latency_note": "Claude Code does not record call times, so its figures are estimated from timestamps.",
        "action.claude.statusline": "Spending in the Claude Code status line",
        "action.claude.statusline.note": "Shows the session, today and context. Today's figure updates after each collect. Needs the command line installed.",
        "nav.projects": "Projects", "tray.show": "Show agent-meter", "tray.quit": "Quit",
        "projects.title": "Clients, rates and hours", "projects.intro": "These details feed the billing section of the report.",
        "projects.name": "Project", "projects.client": "Client", "projects.billing": "Billing", "projects.rate": "Hourly rate",
        "projects.fixed_price": "Fixed price", "projects.currency": "Currency (for example USD)", "projects.tag": "Current tag",
        "projects.no_billing": "Not billed", "projects.hourly": "By the hour", "projects.fixed": "Fixed price",
        "projects.edit": "Edit", "projects.save": "Save", "projects.saved": "Saved", "projects.none": "No projects yet. They appear after your first session.",
        "projects.hours": "Manual hours", "projects.hours_note": "Manual hours replace the hours measured for that month.",
        "projects.month": "Month", "projects.hours_value": "Hours", "projects.add_hours": "Save hours", "projects.remove": "Remove",
        "projects.tag_note": "A tag marks this project's next tasks. Tasks already done keep theirs.", "projects.save_tag": "Save tag",
        "rules.title": "Automatic rules", "rules.intro": "Off by default. A rule acts once per period, shows up in the history below and can be undone.",
        "rule.monthly_budget_sonnet": "When the monthly budget is passed, set the Claude Code model to Sonnet",
        "rule.daily_budget_sonnet": "When the daily budget is passed, set the Claude Code model to Sonnet",
        "rule.monthly_budget_sonnet.fired": "Monthly budget passed: Claude Code now uses Sonnet from the next session. You can undo it in Changes.",
        "rule.daily_budget_sonnet.fired": "Daily budget passed: Claude Code now uses Sonnet from the next session. You can undo it in Changes.",
        "settings.updates": "Updates", "settings.check_update": "Check for updates", "settings.checking": "Checking…",
        "settings.up_to_date": "You have the latest version ({current}).", "settings.update_found": "Version {latest} is available. You have {current}.",
        "settings.update_failed": "Could not check for updates. Try again later.", "settings.open_release": "Open the download page",
        "error.busy": "The data is being updated. Try again in a moment.", "error.invalid_amount": "Enter a number of 0 or more.",
        "error.invalid_billing": "That billing type is not available.", "error.invalid_currency": "Use a 3-letter currency code, such as USD.",
        "error.invalid_period": "Choose a month.", "error.projects_file": "projects.yaml has an error, so nothing was saved. Fix it and try again.",
        "error.unknown_project": "This project no longer exists.",
        "error.already_undone": "This change was already undone.",
        "error.changed_since": "That setting was changed again after this change, so it was left as it is.",
        "error.managed": "Your organization manages this setting, so it was not changed.",
        "error.no_change": "That is already the current value.",
        "error.not_installed": "Antigravity CLI settings were not found, so nothing was changed.",
        "error.refused": "That settings file is not safe to edit, so it was left untouched.",
        "error.stale": "The file changed after the preview. Preview again.",
        "error.unknown_action": "This setting cannot be changed here.",
        "error.unknown_change": "This change is no longer in the history.",
        "error.unknown_value": "That value is not available.",
    },
    "es": {
        "nav.label": "Pantallas", "nav.live": "En vivo", "nav.history": "Historial", "nav.insights": "Insights",
        "nav.settings": "Ajustes", "language.label": "Idioma",
        "status.loading": "Cargando…", "status.updating": "Actualizando datos…",
        "status.updating_saved": "Actualizando datos. Se muestran las últimas cifras guardadas.",
        "status.updated": "Actualizado {time}", "status.error": "No se pudieron cargar los datos: {message}",
        "level.ok": "En orden", "level.warn": "Cerca del límite", "level.over": "Límite superado",
        "check.ok": "OK", "check.warn": "AVISO", "check.fail": "FALLO",
        "live.today": "Hoy", "live.month": "Este mes", "live.forecast": "Previsión de fin de mes",
        "live.forecast_note": "Estimación según los últimos 7 días", "live.plan": "Valor del plan",
        "live.plan_note": "Uso a precio de lista frente a tu plan", "live.budgets": "Presupuestos",
        "live.sessions": "Sesiones activas", "live.no_sessions": "Ninguna sesión ha tenido actividad en los últimos 15 minutos.",
        "live.not_set": "Sin definir", "live.no_budgets": "Aún no hay presupuestos. Añade uno en Ajustes.",
        "live.budget_used": "{spent} de {limit}", "live.percent_used": "{percent} % usado",
        "live.tokens": "{count}k tokens", "live.just_now": "Ahora mismo", "live.minutes_ago": "Hace {minutes} min",
        "common.project": "Proyecto", "common.host": "Host", "common.calls": "Llamadas", "common.cost": "Costo",
        "common.context": "Contexto", "common.last_activity": "Última actividad", "common.sessions": "Sesiones",
        "common.tasks": "Tareas", "common.tokens": "Tokens", "common.share": "Parte", "common.date": "Fecha",
        "common.month": "Mes", "common.started": "Inicio",
        "common.list_price_note": "Los costos usan precios de lista de la API. No es lo que cobra tu plan.",
        "history.title": "Historial", "history.period": "Periodo", "history.all_time": "Todo",
        "history.last_7": "Últimos 7 días", "history.last_30": "Últimos 30 días", "history.last_90": "Últimos 90 días",
        "history.all_projects": "Todos los proyectos", "history.spent": "Gastado",
        "history.estimated": "{amount} estimados", "history.by_day": "Por día", "history.by_month": "Por mes",
        "history.by_project": "Por proyecto", "history.as_table": "Ver como tabla",
        "history.chart_label": "Costo por día", "history.hover_hint": "Pasa el cursor por un día para ver sus cifras.",
        "history.day_detail": "{date}: {cost}, {calls} llamadas, {sessions} sesiones",
        "history.shown": "Se muestran las {shown} sesiones más recientes de {total}.", "history.empty": "Sin actividad en este periodo.",
        "insights.title": "Dónde recortar", "insights.period": "Del {from} al {to}. Los hallazgos son medidos y los ahorros, estimaciones.",
        "insights.saving": "Unos {amount} (estimación)", "insights.no_saving": "Sin estimación de ahorro",
        "insights.none": "Ninguna regla se activó en este periodo.",
        "settings.budgets": "Presupuestos y avisos", "settings.daily": "Presupuesto diario (USD)",
        "settings.monthly": "Presupuesto mensual (USD)", "settings.plan": "Precio del plan al mes (USD)",
        "settings.no_limit": "Sin límite", "settings.notifications": "Notificaciones",
        "settings.notify_auto": "Sesiones y tareas largas", "settings.notify_session": "Solo sesiones",
        "settings.notify_long": "Solo tareas largas", "settings.notify_off": "Desactivadas", "settings.save": "Guardar",
        "settings.collect": "Recolectar ahora", "settings.diagnostics": "Diagnóstico", "settings.saved": "Guardado",
        "settings.collecting": "Recolectando…", "settings.collected": "Recolectado en {seconds} s",
        "settings.collect_busy": "Ocupado. Inténtalo de nuevo en un minuto.", "settings.collect_failed": "Falló la recolección",
        "nav.changes": "Cambios",
        "changes.title": "Cambia la configuración de tus IA",
        "changes.intro": "Nada cambia hasta que confirmes la vista previa, y todo cambio se puede deshacer.",
        "changes.current": "Ahora: {value}",
        "changes.unset": "Ahora: valor por defecto",
        "changes.preview": "Vista previa",
        "changes.confirm": "Aplicar cambio",
        "changes.cancel": "Cancelar",
        "changes.same": "Ese ya es el valor actual.",
        "changes.applied": "Aplicado. Las sesiones nuevas lo usarán.",
        "changes.undone": "Deshecho.",
        "changes.history": "Historial",
        "changes.none": "Aún no hay cambios.",
        "changes.when": "Fecha",
        "changes.what": "Cambio",
        "changes.values": "Valores",
        "changes.effect": "Después del cambio",
        "changes.undo": "Deshacer",
        "changes.undone_label": "Deshecho",
        "changes.effect_wait": "Aún no hay suficientes tareas ({tasks} de 5)",
        "changes.effect_figures": "Costo por tarea {before} → {after}. Reintentos por tarea {retries_before} → {retries_after}. También pudieron cambiar otras cosas.",
        "changes.prepare": "Preparar este cambio",
        "action.claude.model": "Claude Code: modelo por defecto",
        "action.claude.model.note": "Las sesiones abiertas o reanudadas pueden conservar su modelo. Un modelo más barato puede requerir más retrabajo: revisa el historial de abajo.",
        "action.claude.effort.opus": "Claude Code: esfuerzo de Opus 5.5",
        "action.claude.effort.opus.note": "Menos esfuerzo gasta menos tokens por tarea, y puede requerir más retrabajo.",
        "action.claude.effort.sonnet": "Claude Code: esfuerzo de Sonnet 5.5",
        "action.claude.effort.sonnet.note": "Menos esfuerzo gasta menos tokens por tarea, y puede requerir más retrabajo.",
        "action.claude.autocompact": "Claude Code: compactar antes (% de la ventana)",
        "action.claude.autocompact.note": "Abarata las sesiones largas y resume antes el contexto antiguo. Los valores por encima del predeterminado no tienen efecto.",
        "action.antigravity.model": "Antigravity CLI: modelo por defecto",
        "action.antigravity.model.note": "Muestra los modelos que usaste en los últimos 30 días. No afecta al IDE ni a la app de Antigravity.",
        "history.p50": "P50", "history.p95": "P95", "history.model_speed": "Tiempo de respuesta del modelo", "history.model": "Modelo", "history.estimated_time": "cerca de {value}",
        "history.latency_note": "Claude Code no registra el tiempo de cada llamada, así que sus cifras se estiman con las marcas de tiempo.",
        "action.claude.statusline": "Gasto en la barra de estado de Claude Code",
        "action.claude.statusline.note": "Muestra la sesión, hoy y el contexto. La cifra de hoy se actualiza tras cada recolección. Necesita la línea de comandos instalada.",
        "nav.projects": "Proyectos", "tray.show": "Mostrar agent-meter", "tray.quit": "Salir",
        "projects.title": "Clientes, tarifas y horas", "projects.intro": "Estos datos alimentan la sección de facturación del informe.",
        "projects.name": "Proyecto", "projects.client": "Cliente", "projects.billing": "Facturación", "projects.rate": "Tarifa por hora",
        "projects.fixed_price": "Precio fijo", "projects.currency": "Moneda (por ejemplo USD)", "projects.tag": "Etiqueta actual",
        "projects.no_billing": "Sin facturar", "projects.hourly": "Por horas", "projects.fixed": "Precio fijo",
        "projects.edit": "Editar", "projects.save": "Guardar", "projects.saved": "Guardado", "projects.none": "Aún no hay proyectos. Aparecen tras tu primera sesión.",
        "projects.hours": "Horas manuales", "projects.hours_note": "Las horas manuales reemplazan las medidas en ese mes.",
        "projects.month": "Mes", "projects.hours_value": "Horas", "projects.add_hours": "Guardar horas", "projects.remove": "Quitar",
        "projects.tag_note": "La etiqueta marca las próximas tareas del proyecto. Las ya hechas conservan la suya.", "projects.save_tag": "Guardar etiqueta",
        "rules.title": "Reglas automáticas", "rules.intro": "Apagadas por defecto. Cada regla actúa una vez por periodo, aparece en el historial de abajo y se puede deshacer.",
        "rule.monthly_budget_sonnet": "Al pasar el presupuesto mensual, poner Sonnet como modelo de Claude Code",
        "rule.daily_budget_sonnet": "Al pasar el presupuesto diario, poner Sonnet como modelo de Claude Code",
        "rule.monthly_budget_sonnet.fired": "Presupuesto mensual superado: Claude Code usará Sonnet desde la próxima sesión. Puedes deshacerlo en Cambios.",
        "rule.daily_budget_sonnet.fired": "Presupuesto diario superado: Claude Code usará Sonnet desde la próxima sesión. Puedes deshacerlo en Cambios.",
        "settings.updates": "Actualizaciones", "settings.check_update": "Buscar actualizaciones", "settings.checking": "Buscando…",
        "settings.up_to_date": "Tienes la última versión ({current}).", "settings.update_found": "Hay una versión {latest}. Tienes la {current}.",
        "settings.update_failed": "No se pudo buscar. Inténtalo más tarde.", "settings.open_release": "Abrir la página de descarga",
        "error.busy": "Los datos se están actualizando. Inténtalo en un momento.", "error.invalid_amount": "Escribe un número igual o mayor que 0.",
        "error.invalid_billing": "Ese tipo de facturación no está disponible.", "error.invalid_currency": "Usa un código de moneda de 3 letras, como USD.",
        "error.invalid_period": "Elige un mes.", "error.projects_file": "projects.yaml tiene un error, así que no se guardó nada. Corrígelo e inténtalo de nuevo.",
        "error.unknown_project": "Este proyecto ya no existe.",
        "error.already_undone": "Este cambio ya se deshizo.",
        "error.changed_since": "Ese ajuste volvió a cambiar después, así que se dejó como está.",
        "error.managed": "Tu organización administra este ajuste, así que no se cambió.",
        "error.no_change": "Ese ya es el valor actual.",
        "error.not_installed": "No se encontró la configuración de Antigravity CLI, así que no se cambió nada.",
        "error.refused": "No es seguro editar ese archivo de configuración, así que no se tocó.",
        "error.stale": "El archivo cambió después de la vista previa. Vuelve a generarla.",
        "error.unknown_action": "Este ajuste no se puede cambiar aquí.",
        "error.unknown_change": "Este cambio ya no está en el historial.",
        "error.unknown_value": "Ese valor no está disponible.",
    },
}

# title, action and saving basis, for each rule in agent_meter.insights
INSIGHT_TEXT: Final[Mapping[str, tuple[str, str, str]]] = {
    "long_session": (
        "{sessions} sesiones superaron {threshold} llamadas y costaron {cost}",
        "Empieza una sesión nueva para cada tarea y guarda las decisiones compartidas en las notas del proyecto.",
        "Cada llamada después de las primeras {baseline} se valora al promedio de esas primeras llamadas.",
    ),
    "stale_cache": (
        "{resumes} reanudaciones tras más de {hours} h de inactividad costaron {cost}",
        "Tras una pausa larga, empieza una sesión nueva o ejecuta /compact antes de seguir.",
        "Cada reanudación se valora al costo promedio de una llamada sin esa pausa.",
    ),
    "repeated_implementers": (
        "{tasks} tareas volvieron a ejecutar un implementador después de que terminara, por {cost}",
        "Revisa si esas tareas tenían especificaciones o criterios de aceptación poco claros. "
        "Las fases planificadas no son retrabajo.",
        "El costo completo de cada repetición secuencial. Es un máximo, porque algunas pueden ser fases planificadas.",
    ),
    "expensive_agent": (
        "{agent} cuesta {average} por ejecución, {ratio} veces lo que cuestan los demás",
        "Revisa las instrucciones, el modelo y el alcance que recibe {agent}.",
        "Cada ejecución se valora a la mediana de los promedios de los demás tipos de agente.",
    ),
    "outlier_tasks": (
        "{top} de {tasks} tareas concentraron el {share} % del costo",
        "Abre las tareas más caras y divide el trabajo similar en tareas más pequeñas.",
        "Sin estimación: esto muestra dónde está el costo, no cuánto se puede evitar.",
    ),
    "model_what_if": (
        "{calls} llamadas a {source} costaron {cost}; con {target} serían {alternative} a precio de lista",
        "Prueba {target} en trabajo rutinario. Esto compara solo el precio, no la calidad.",
        "Los mismos tokens al precio de lista del modelo destino. La calidad y el retrabajo pueden cambiar.",
    ),
    "red_test_loop": (
        "{runs} ejecuciones de agentes fallaron los tests {failures} veces o más y costaron {cost}",
        "Haz que los agentes paren tras 3 ejecuciones en rojo seguidas y expliquen qué los bloquea. "
        "Revisa si a esas tareas les faltaba preparación o una especificación clara.",
        "Sin estimación: algunos fallos son TDD normal, así que no se sabe qué parte se podía evitar.",
    ),
    "untested_implementers": (
        "{runs} de {total} ejecuciones de implementadores cambiaron archivos sin ejecutar ningún test, por {cost}",
        "Da a cada implementador el comando de test que prueba su trabajo, "
        "y considera sin terminar cualquier respuesta que no traiga ese comando y su código de salida.",
        "Sin estimación: esto mide riesgo, no desperdicio. Los cambios sin probar suelen volver como retrabajo.",
    ),
    "rework_rate": (
        "{rework_tasks} de {total_tasks} tareas ({rate} %) necesitaron retrabajo y costaron {cost}",
        "Ajusta los criterios de aceptación y las verificaciones automáticas para que las tareas salgan bien al primer intento.",
        "Sin estimación: esto muestra el costo de las tareas con reintentos o bucles de tests en rojo; "
        "la parte evitable depende de la claridad de la tarea.",
    ),
    "model_routing_roi": (
        "{runs} ejecuciones de subagentes de solo lectura ({calls} llamadas) usaron modelos de frontera y costaron {cost}",
        "Enruta roles de solo lectura o revisión (empezando por {top_agent}) a un nivel más rápido y económico.",
        "Sin estimación: compara el uso de niveles en ejecuciones de solo lectura; el ahorro real depende del modelo de reemplazo.",
    ),
}
_SINGULAR_TITLES: Final[Mapping[str, tuple[str, str]]] = {
    "long_session": ("sessions", "1 sesión superó {threshold} llamadas y costó {cost}"),
    "stale_cache": ("resumes", "1 reanudación tras más de {hours} h de inactividad costó {cost}"),
    "repeated_implementers": ("tasks", "1 tarea volvió a ejecutar un implementador después de que terminara, por {cost}"),
    "outlier_tasks": ("top_tasks", "1 de {tasks} tareas concentró el {share} % del costo"),
    "red_test_loop": ("runs", "1 ejecución de un agente falló los tests {failures} veces o más y costó {cost}"),
    "untested_implementers": ("runs", "1 de {total} ejecuciones de implementadores cambió archivos sin ejecutar "
                                      "ningún test, por {cost}"),
    "rework_rate": ("rework_tasks", "1 de {total_tasks} tareas ({rate} %) necesitó retrabajo y costó {cost}"),
    "model_routing_roi": ("runs", "1 ejecución de subagente de solo lectura ({calls} llamadas) "
                                  "usó modelos de frontera y costó {cost}"),
}
_OVERLAP_NOTE: Final = "Los ahorros son estimaciones y las reglas pueden solaparse, así que no los sumes."
_MONEY_FIELDS: Final = (("cost", "cost_usd"), ("alternative", "alternative_usd"), ("average", "average_usd"))
_COUNT_FIELDS: Final = (("sessions", "sessions"), ("threshold", "threshold_calls"), ("baseline", "baseline_calls"),
                        ("resumes", "resumes"), ("tasks", "tasks"), ("top", "top_tasks"), ("calls", "calls"),
                        ("runs", "runs"), ("failures", "min_failures"), ("total", "implementer_runs"),
                        ("rework_tasks", "rework_tasks"), ("total_tasks", "total_tasks"))
_NUMBER_FIELDS: Final = (("hours", "idle_hours"), ("ratio", "ratio"), ("share", "share_pct"),
                         ("rate", "rework_rate_pct"))
_TEXT_FIELDS: Final = (("agent", "agent_type"), ("source", "source"), ("target", "target"), ("top_agent", "top_agent"))

# Whole messages: short identifiers would be unsafe to replace inside longer text.
_EXACT: Final[Mapping[str, str]] = {
    "config": "configuración", "secret": "secreto", "store": "base de datos", "pricing": "precios",
    "scheduler": "programador", "hosts": "hosts", "All projects": "Todos los proyectos", "today": "hoy",
    "this month": "este mes",
}
_PHRASES: Final[Mapping[str, str]] = {
    "timezone ": "zona horaria ", " · notify ": " · avisos ", "hook registered": "hook registrado",
    "(scheduler-only)": "(solo programador)", "last ingest": "última ingesta", " units": " unidades",
    "earliest transcript": "transcript más antiguo", "format changed: ": "formato cambiado: ",
    "unknown host format(s)": "formato(s) de host desconocido(s)",
    "file(s) skipped or corrupt in 7 days": "archivo(s) omitidos o corruptos en 7 días",
    "no Claude Code or Antigravity data found": "no se encontraron datos de Claude Code ni de Antigravity",
    "pricing.local.yaml invalid: ": "pricing.local.yaml no es válido: ",
    "(previous table in use)": "(se usa la tabla anterior)", "unpriced model: ": "modelo sin precio: ",
    " calls)": " llamadas)", " · fix: ": " · solución: ",
    "models priced · every call priced": "modelos con precio · todas las llamadas tienen precio",
    "not created yet (created on first collect)": "aún no creado (se crea en la primera recolección)",
    "present · mode 0600": "presente · modo 0600", "schema v": "esquema v", "last collect": "última recolección",
    "no data yet — run 'agent-meter collect'": "aún no hay datos: ejecuta 'agent-meter collect'",
    "conversations untracked": "conversaciones sin seguimiento",
    "not loaded (hooks/manual collect only)": "sin cargar (solo hooks o recolección manual)",
    "no supported scheduler on this platform": "este sistema no tiene un programador compatible",
    "loaded, but no scheduled collect has succeeded yet":
        "cargado, pero ninguna recolección programada ha terminado bien todavía",
    "loaded, but the last scheduled collect succeeded": "cargado, pero la última recolección programada terminó bien",
    "loaded (every 15 min)": "cargado (cada 15 min)", "last scheduled collect": "última recolección programada",
    "last sync": "última sincronización", "is not a decimal number": "no es un número decimal",
    "must be a positive decimal, got": "debe ser un decimal positivo, recibido", "must be one of": "debe ser uno de",
    "just now": "ahora mismo", "never": "nunca",
}
_PHRASE_ORDER: Final = tuple(sorted(_PHRASES, key=len, reverse=True))
_AGE: Final = re.compile(r"\b(\d+) (min|h|days) ago\b")
_UNIT: Final[Mapping[str, str]] = {"min": "min", "h": "h", "days": "días"}


def _swap_separators(text: str) -> str:
    return text.translate(str.maketrans(",.", ".,"))


def money(value: Decimal, language: str) -> str:
    text = f"{value.quantize(Decimal('0.01')):,}"
    return f"${_swap_separators(text) if language == _SPANISH else text}"


def _insight_values(evidence: Mapping[str, Any]) -> dict[str, str]:
    values: dict[str, str] = {}
    for name, key in _MONEY_FIELDS:
        if key in evidence:
            values[name] = money(Decimal(str(evidence[key])), _SPANISH)
    for name, key in _COUNT_FIELDS:
        if key in evidence:
            values[name] = _swap_separators(f"{int(evidence[key]):,}")
    for name, key in _NUMBER_FIELDS:
        if key in evidence:
            values[name] = _swap_separators(str(evidence[key]))
    for name, key in _TEXT_FIELDS:
        if key in evidence:
            values[name] = str(evidence[key])
    return values


def _spanish_insight(item: Mapping[str, Any]) -> dict[str, Any]:
    rule = str(item["rule"])
    title, action, basis = INSIGHT_TEXT[rule]
    evidence = item["evidence"]
    if rule in _SINGULAR_TITLES and evidence.get(_SINGULAR_TITLES[rule][0]) == 1:
        title = _SINGULAR_TITLES[rule][1]
    values = _insight_values(evidence)
    return {**item, "title": title.format_map(values), "action": action.format_map(values),
            "saving_basis": basis.format_map(values)}


def localize_insights(document: dict[str, Any], language: str) -> dict[str, Any]:
    if language != _SPANISH:
        return document
    return {**document, "note": _OVERLAP_NOTE, "insights": [_spanish_insight(i) for i in document["insights"]]}


def translate(text: str, language: str) -> str:
    """Spanish for a known backend message. Unknown text is returned as it is."""
    if language != _SPANISH:
        return text
    if text in _EXACT:
        return _EXACT[text]
    for phrase in _PHRASE_ORDER:
        text = text.replace(phrase, _PHRASES[phrase])
    return _AGE.sub(lambda m: f"hace {m[1]} {_UNIT[m[2]]}", text)


def localize_budget_line(line: dict[str, Any], language: str) -> dict[str, Any]:
    return {**line, "label": translate(str(line["label"]), language), "period": translate(str(line["period"]), language)}
