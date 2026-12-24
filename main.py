"""
OpsPulse AI — Backend REST API (FastAPI + SQLite)
=================================================
Autor: Alejandro Arcila (Ingeniería de Sistemas)

¿Qué hace este archivo en lenguaje simple?
1. Crea y maneja una base de datos real en SQLite (`opspulse.db`) para guardar
   las operaciones/clientes incluso si apagas la computadora.
2. Ejecuta el "Motor de Lead Scoring & SLA" en Python para puntuar cada cliente
   del 0 al 100 y detectar automáticamente atrasos (cuellos de botella).
3. Expone una API REST profesional con documentación interactiva automática
   en `/docs` (Swagger UI), algo que los líderes técnicos siempre revisan.
4. Incluye un Copiloto Operativo Bilingüe (ES/EN) y exportación real a CSV.
5. Sirve directamente la interfaz visual (`opspulse_ai.html`) en `http://localhost:8000`.

Cómo ejecutarlo en tu computadora:
    pip install fastapi uvicorn
    uvicorn main:app --reload
"""

from contextlib import asynccontextmanager
import csv
import io
import json
import logging
import os
from pathlib import Path
import random
import sqlite3
from typing import Any, Dict, List, Literal, Optional
import urllib.error
import urllib.request

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

# =============================================================================
# 1. CONFIGURACIÓN GENERAL Y LOGGING
# =============================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("opspulse.api")

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "opspulse.db"

StageType = Literal["lead", "negotiation", "active", "closed"]
LangType = Literal["es", "en"]
ToneType = Literal["executive", "consultative", "urgent"]

# =============================================================================
# 2. DATOS DEMO INICIALES (SEED DATA PARA CERO FRICCIÓN)
# =============================================================================
INITIAL_SEED_OPERATIONS: List[Dict[str, Any]] = [
    {
        "id": "OPS-1042",
        "company": "Vanguard Cloud Systems",
        "contact": "Elena Rostova",
        "email": "elena.rostova@vanguardcloud.io",
        "value": 38500,
        "stage": "negotiation",
        "daysInactive": 6,
        "owner": "Alejandro Arcila",
        "tag": "Cloud Ops",
        "notes": (
            "Awaiting legal sign-off on DPA and SLA uptime guarantees (99.9%). "
            "CFO requested quarterly billing breakdown before Friday."
        ),
    },
    {
        "id": "OPS-1045",
        "company": "Nordic Logistics Group",
        "contact": "Henrik Lindqvist",
        "email": "h.lindqvist@nordiclogistics.se",
        "value": 24000,
        "stage": "active",
        "daysInactive": 9,
        "owner": "Alejandro Arcila",
        "tag": "Supply Chain",
        "notes": (
            "CRM automation pipeline live in staging, but webhook sync with ERP "
            "stalled due to missing API token from their IT team."
        ),
    },
    {
        "id": "OPS-1048",
        "company": "Meridian FinTech Corp",
        "contact": "Marcus Vance",
        "email": "mvance@meridianfin.com",
        "value": 46000,
        "stage": "active",
        "daysInactive": 1,
        "owner": "Sofia Mendez",
        "tag": "FinTech",
        "notes": (
            "Onboarding 14 remote support specialists. KPI dashboards validated; "
            "weekly executive sync scheduled for Thursday."
        ),
    },
    {
        "id": "OPS-1051",
        "company": "Solara Health Tech",
        "contact": "Dra. Camila Herrera",
        "email": "cherrera@solarahealth.co",
        "value": 16500,
        "stage": "lead",
        "daysInactive": 2,
        "owner": "Alejandro Arcila",
        "tag": "HealthTech",
        "notes": (
            "Inbound enterprise inquiry from LinkedIn. Looking to centralize "
            "bilingual patient support tickets and reduce response times by 40%."
        ),
    },
    {
        "id": "OPS-1053",
        "company": "Kinetix AI Labs",
        "contact": "Liam O'Connor",
        "email": "liam@kinetixlabs.ai",
        "value": 29000,
        "stage": "negotiation",
        "daysInactive": 2,
        "owner": "Sofia Mendez",
        "tag": "AI SaaS",
        "notes": (
            "Technical discovery passed with flying colors. Comparing annual vs. "
            "semi-annual retainer for 24/7 bilingual operations coverage."
        ),
    },
    {
        "id": "OPS-1056",
        "company": "BlueWave E-Commerce",
        "contact": "Rachel Kim",
        "email": "rkim@bluewavecommerce.us",
        "value": 11200,
        "stage": "lead",
        "daysInactive": 5,
        "owner": "Alejandro Arcila",
        "tag": "E-Commerce",
        "notes": (
            "Requested proposal for Q1 customer operations audit and HubSpot "
            "cleanup. No reply since initial pricing deck was sent."
        ),
    },
    {
        "id": "OPS-1039",
        "company": "Apex Remote Staffing",
        "contact": "David Thorne",
        "email": "d.thorne@apexstaffing.co.uk",
        "value": 32000,
        "stage": "closed",
        "daysInactive": 0,
        "owner": "Alejandro Arcila",
        "tag": "Staffing",
        "notes": (
            "Annual contract signed! Kickoff completed, first milestone invoice "
            "settled, and reporting automation running smoothly."
        ),
    },
]


# =============================================================================
# 3. ESQUEMAS PYDANTIC (VALIDACIÓN ESTRICTA DE ENTRADA Y SALIDA)
# =============================================================================
class OperationBase(BaseModel):
    """Campos base de una operación comercial/operativa."""

    company: str = Field(..., min_length=1, max_length=120, examples=["Acme Cloud LLC"])
    contact: str = Field(..., min_length=1, max_length=120, examples=["Sarah Jenkins"])
    email: str = Field(default="contact@client.io", max_length=160)
    value: float = Field(..., ge=0, description="Valor estimado en USD")
    stage: StageType = Field(default="lead")
    daysInactive: int = Field(default=0, ge=0, le=365)
    owner: str = Field(default="Alejandro Arcila", max_length=100)
    tag: str = Field(default="Enterprise", max_length=60)
    notes: str = Field(default="", max_length=2000)


class OperationCreate(OperationBase):
    """Payload para crear una nueva operación (ID opcional)."""

    id: Optional[str] = Field(default=None, max_length=32)


class OperationUpdate(BaseModel):
    """Payload parcial para actualizar una operación (PATCH)."""

    company: Optional[str] = Field(default=None, min_length=1, max_length=120)
    contact: Optional[str] = Field(default=None, min_length=1, max_length=120)
    email: Optional[str] = Field(default=None, max_length=160)
    value: Optional[float] = Field(default=None, ge=0)
    stage: Optional[StageType] = None
    daysInactive: Optional[int] = Field(default=None, ge=0, le=365)
    owner: Optional[str] = Field(default=None, max_length=100)
    tag: Optional[str] = Field(default=None, max_length=60)
    notes: Optional[str] = Field(default=None, max_length=2000)


class OperationOut(OperationBase):
    """Operación enriquecida con los cálculos del motor de Scoring y SLA."""

    id: str
    score: int = Field(..., ge=0, le=100)
    slaStatus: Literal["ok", "warning", "critical"]
    isAtRisk: bool


class KPIsOut(BaseModel):
    """Métricas ejecutivas agregadas del tablero."""

    activePipelineValue: float
    closedValue: float
    avgTicket: int
    bottleneckCount: int
    healthPct: int
    avgScore: int
    winRate: int


class OperationsListResponse(BaseModel):
    """Respuesta estructurada de GET /api/v1/operations."""

    status: str = "ok"
    service: str = "opspulse-fastapi-backend"
    version: str = "1.0.0"
    kpis: KPIsOut
    count: int
    data: List[OperationOut]


class CopilotRequest(BaseModel):
    """Solicitud al Copiloto Operativo Bilingüe."""

    operation_id: str
    output_lang: LangType = "en"
    tone: ToneType = "executive"


class CopilotResponse(BaseModel):
    """Diagnóstico y correo generado por el Copiloto."""

    summary: str
    nextAction: str
    emailSubject: str
    emailBody: str
    engine: str


# =============================================================================
# 4. MOTOR DE SCORING & DETECCIÓN DE CUELLOS DE BOTELLA (LÓGICA DE NEGOCIO)
# =============================================================================
class ScoringEngine:
    """
    Motor determinístico en Python que evalúa cada operación de 0 a 100:
    - Valor económico (0 a 45 pts)
    - Avance de etapa en el embudo (15 a 40 pts)
    - Frescura de actividad (0 a 15 pts)
    - Penalización SLA por días sin movimiento (-5/-6 pts por día pasado el umbral)
    """

    STAGE_WEIGHTS: Dict[str, int] = {
        "lead": 15,
        "negotiation": 28,
        "active": 36,
        "closed": 40,
    }

    @classmethod
    def evaluate(cls, raw_op: Dict[str, Any]) -> Dict[str, Any]:
        """Calcula score, slaStatus e isAtRisk para una operación."""
        value = float(raw_op.get("value", 0))
        stage = str(raw_op.get("stage", "lead"))
        days = max(0, int(raw_op.get("daysInactive", 0)))

        # 1. Peso económico (máximo 45 puntos para contratos >= $45,000)
        value_points = min(45, round((value / 45000.0) * 45))

        # 2. Peso por etapa del pipeline
        stage_points = cls.STAGE_WEIGHTS.get(stage, 15)

        # 3. Bono de actividad reciente vs. penalización por estancamiento SLA
        freshness_points = 15
        sla_penalty = 0
        sla_status: Literal["ok", "warning", "critical"] = "ok"

        if stage != "closed":
            freshness_points = max(0, 15 - (days * 2))
            if days > 7:
                sla_status = "critical"
                sla_penalty = (days - 4) * 6
            elif days > 4:
                sla_status = "warning"
                sla_penalty = (days - 4) * 5

        raw_score = value_points + stage_points + freshness_points - sla_penalty
        final_score = max(5, min(100, int(raw_score)))

        return {
            **raw_op,
            "score": final_score,
            "slaStatus": sla_status,
            "isAtRisk": sla_status in ("warning", "critical"),
        }

    @classmethod
    def compute_kpis(cls, evaluated_ops: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calcula los indicadores globales (KPIs) para el dashboard superior."""
        active_ops = [op for op in evaluated_ops if op["stage"] != "closed"]
        closed_ops = [op for op in evaluated_ops if op["stage"] == "closed"]

        active_pipeline_val = sum(float(op["value"]) for op in active_ops)
        closed_val = sum(float(op["value"]) for op in closed_ops)
        total_count = len(evaluated_ops)

        avg_ticket = (
            round((active_pipeline_val + closed_val) / total_count)
            if total_count > 0
            else 0
        )

        bottlenecks = [op for op in active_ops if op["isAtRisk"]]
        health_pct = (
            round(((len(active_ops) - len(bottlenecks)) / len(active_ops)) * 100)
            if len(active_ops) > 0
            else 100
        )

        avg_score = (
            round(sum(int(op["score"]) for op in evaluated_ops) / total_count)
            if total_count > 0
            else 0
        )

        win_rate = (
            round((len(closed_ops) / total_count) * 100) if total_count > 0 else 0
        )

        return {
            "activePipelineValue": active_pipeline_val,
            "closedValue": closed_val,
            "avgTicket": avg_ticket,
            "bottleneckCount": len(bottlenecks),
            "healthPct": health_pct,
            "avgScore": avg_score,
            "winRate": win_rate,
        }


# =============================================================================
# 5. CAPA DE BASE DE DATOS (SQLITE PERSISTENTE)
# =============================================================================
class DatabaseManager:
    """Encapsula todas las consultas SQL seguras contra inyección SQL."""

    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        """Crea la tabla si no existe y carga los datos demo si está vacía."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS operations (
                    id TEXT PRIMARY KEY,
                    company TEXT NOT NULL,
                    contact TEXT NOT NULL,
                    email TEXT NOT NULL,
                    value REAL NOT NULL DEFAULT 0,
                    stage TEXT NOT NULL DEFAULT 'lead',
                    days_inactive INTEGER NOT NULL DEFAULT 0,
                    owner TEXT NOT NULL DEFAULT 'Alejandro Arcila',
                    tag TEXT NOT NULL DEFAULT 'Enterprise',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor = conn.execute("SELECT COUNT(*) AS total FROM operations")
            count = cursor.fetchone()["total"]
            if count == 0:
                self._seed_rows(conn)
                logger.info("Base de datos SQLite inicializada con datos demo.")

    def _seed_rows(self, conn: sqlite3.Connection) -> None:
        """Inserta las 7 operaciones internacionales de ejemplo."""
        for op in INITIAL_SEED_OPERATIONS:
            conn.execute(
                """
                INSERT INTO operations
                (id, company, contact, email, value, stage, days_inactive, owner, tag, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    op["id"],
                    op["company"],
                    op["contact"],
                    op["email"],
                    op["value"],
                    op["stage"],
                    op["daysInactive"],
                    op["owner"],
                    op["tag"],
                    op["notes"],
                ),
            )
        conn.commit()

    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        """Convierte una fila SQLite al contrato JSON del frontend."""
        return {
            "id": row["id"],
            "company": row["company"],
            "contact": row["contact"],
            "email": row["email"],
            "value": row["value"],
            "stage": row["stage"],
            "daysInactive": row["days_inactive"],
            "owner": row["owner"],
            "tag": row["tag"],
            "notes": row["notes"],
        }

    def list_all(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM operations ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
            return [self._row_to_dict(r) for r in rows]

    def get_by_id(self, op_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM operations WHERE id = ?", (op_id,)
            ).fetchone()
            return self._row_to_dict(row) if row else None

    def create(self, payload: OperationCreate) -> Dict[str, Any]:
        op_id = payload.id or f"OPS-{random.randint(1060, 9999)}"
        with self._connect() as conn:
            # Evita colisiones de ID en caso poco probable de repetición aleatoria
            while conn.execute("SELECT 1 FROM operations WHERE id = ?", (op_id,)).fetchone():
                op_id = f"OPS-{random.randint(1060, 9999)}"

            conn.execute(
                """
                INSERT INTO operations
                (id, company, contact, email, value, stage, days_inactive, owner, tag, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    op_id,
                    payload.company.strip(),
                    payload.contact.strip(),
                    payload.email.strip() or "contact@client.io",
                    float(payload.value),
                    payload.stage,
                    int(payload.daysInactive),
                    payload.owner.strip() or "Alejandro Arcila",
                    payload.tag.strip() or "Enterprise",
                    payload.notes.strip(),
                ),
            )
            conn.commit()
        created = self.get_by_id(op_id)
        if not created:
            raise RuntimeError("No se pudo recuperar la operación recién creada.")
        return created

    def update(self, op_id: str, payload: OperationUpdate) -> Optional[Dict[str, Any]]:
        existing = self.get_by_id(op_id)
        if not existing:
            return None

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return existing

        # Regla de negocio: al cerrar una venta ganada, el estancamiento vuelve a 0 días
        if updates.get("stage") == "closed" and "daysInactive" not in updates:
            updates["daysInactive"] = 0

        column_map = {
            "company": "company",
            "contact": "contact",
            "email": "email",
            "value": "value",
            "stage": "stage",
            "daysInactive": "days_inactive",
            "owner": "owner",
            "tag": "tag",
            "notes": "notes",
        }

        set_clauses: List[str] = []
        values: List[Any] = []
        for field_name, field_value in updates.items():
            db_col = column_map.get(field_name)
            if db_col:
                set_clauses.append(f"{db_col} = ?")
                values.append(field_value)

        if not set_clauses:
            return existing

        values.append(op_id)
        query = f"UPDATE operations SET {', '.join(set_clauses)} WHERE id = ?"
        with self._connect() as conn:
            conn.execute(query, values)
            conn.commit()

        return self.get_by_id(op_id)

    def delete(self, op_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM operations WHERE id = ?", (op_id,))
            conn.commit()
            return cursor.rowcount > 0

    def reset_demo(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            conn.execute("DELETE FROM operations")
            self._seed_rows(conn)
        return self.list_all()


db = DatabaseManager(DB_PATH)


# =============================================================================
# 6. COPILOTO OPERATIVO BILINGÜE (GEMINI API OPCIONAL + MOTOR PYTHON AUTÓNOMO)
# =============================================================================
class CopilotEngine:
    """
    Genera análisis ejecutivo y correos de seguimiento en Inglés o Español.
    - Si defines la variable de entorno `GEMINI_API_KEY`, consulta a Gemini AI.
    - Si no hay API Key (o falla la red), responde con un motor inteligente
      en Python sin depender de servicios externos (100% disponibilidad).
    """

    @classmethod
    def analyze(
        cls, evaluated_op: Dict[str, Any], output_lang: LangType, tone: ToneType
    ) -> Dict[str, str]:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if api_key:
            ai_result = cls._call_gemini(evaluated_op, output_lang, tone, api_key)
            if ai_result:
                return ai_result

        return cls._python_rule_engine(evaluated_op, output_lang, tone)

    @classmethod
    def _call_gemini(
        cls,
        deal: Dict[str, Any],
        output_lang: LangType,
        tone: ToneType,
        api_key: str,
    ) -> Optional[Dict[str, str]]:
        """Llama a la API REST de Gemini usando solo librería estándar de Python."""
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={api_key}"
        )
        lang_label = "English" if output_lang == "en" else "Spanish"
        prompt = (
            f"You are OpsPulse AI, an elite B2B Operations Copilot. Respond ONLY with valid JSON "
            f"having keys: summary, nextAction, emailSubject, emailBody. "
            f"Language: {lang_label}. Tone: {tone}.\n"
            f"Operation: {deal['company']} | Contact: {deal['contact']} | Value: ${deal['value']:,.0f} | "
            f"Stage: {deal['stage']} | Days Inactive: {deal['daysInactive']} | "
            f"Score: {deal['score']}/100 | SLA: {deal['slaStatus']} | "
            f"Owner: {deal['owner']} | Notes: {deal['notes']}"
        )

        body = json.dumps(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw_text)
                if all(
                    k in parsed
                    for k in ("summary", "nextAction", "emailSubject", "emailBody")
                ):
                    parsed["engine"] = "Python + Gemini AI"
                    return parsed
        except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError) as exc:
            logger.warning("Fallback a motor Python local (Gemini no disponible): %s", exc)
        return None

    @classmethod
    def _python_rule_engine(
        cls, deal: Dict[str, Any], output_lang: LangType, tone: ToneType
    ) -> Dict[str, str]:
        """Motor autónomo bilingüe basado en reglas operativas y telemetría SLA."""
        val_str = f"${float(deal['value']):,.0f}"
        first_name = (deal.get("contact") or "Team").split(" ")[0]
        is_risk = bool(deal.get("isAtRisk"))
        days = int(deal.get("daysInactive", 0))
        notes_preview = (deal.get("notes") or "aligning on next milestones")[:120]

        if output_lang == "en":
            summary = (
                f"{deal['company']} ({val_str}) is flagged as {deal['slaStatus'].upper()} SLA risk "
                f"after {days} days without activity (Lead Score: {deal['score']}/100). "
                "Immediate unblocking action is recommended to protect revenue velocity."
                if is_risk
                else f"{deal['company']} ({val_str}) is progressing smoothly in the '{deal['stage']}' "
                f"stage with a Lead Score of {deal['score']}/100 and healthy SLA compliance."
            )
            next_action = (
                f"Reach out to {deal['contact']} today proposing a focused 10-minute call to unblock pending items."
                if is_risk
                else f"Confirm upcoming milestone dates with {deal['contact']} and log the next touchpoint."
            )

            if tone == "urgent":
                subject = f"Priority Check-in: Unblocking {deal['company']} next steps"
                opener = "I want to make sure we resolve any pending blockers quickly so we stay aligned on our target timeline."
            elif tone == "consultative":
                subject = f"Ideas & next steps for {deal['company']}"
                opener = "I was reviewing our recent progress together and wanted to share a quick check-in to keep everything effortless on your end."
            else:
                subject = f"Quick sync on {deal['company']} — Next Steps"
                opener = "Hope your week is going smoothly. Following up briefly on our active workstream to ensure full alignment."

            email_body = (
                f"Hi {first_name},\n\n"
                f"{opener}\n\n"
                f"Regarding our {deal.get('tag', 'Operations')} initiative ({val_str}) — specifically: "
                f"\"{notes_preview}\" — please let me know if there is anything needed from our side.\n\n"
                f"Would a quick 10-minute sync tomorrow work to confirm our next step?\n\n"
                f"Best regards,\n{deal['owner']}\nOperations & Client Delivery"
            )
            return {
                "summary": summary,
                "nextAction": next_action,
                "emailSubject": subject,
                "emailBody": email_body,
                "engine": "Python FastAPI Engine",
            }

        # Salida en Español
        summary = (
            f"{deal['company']} ({val_str}) presenta alerta de riesgo SLA ({days} días sin actividad, "
            f"Lead Score: {deal['score']}/100). Se recomienda intervención proactiva hoy para destrabar el avance."
            if is_risk
            else f"{deal['company']} ({val_str}) avanza de forma saludable en la etapa '{deal['stage']}' "
            f"con un Lead Score de {deal['score']}/100 y cumplimiento óptimo de SLA."
        )
        next_action = (
            f"Contactar hoy a {deal['contact']} proponiendo una llamada breve de 10 minutos para resolver el bloqueo actual."
            if is_risk
            else f"Validar el próximo entregable clave con {deal['contact']} y dejar agendada la siguiente revisión."
        )

        if tone == "urgent":
            subject = f"Prioridad: Destrabemos los próximos pasos con {deal['company']}"
            opener = "Quiero asegurarme de que resolvamos rápidamente cualquier punto pendiente para no afectar el cronograma acordado."
        elif tone == "consultative":
            subject = f"Seguimiento y próximos pasos para {deal['company']}"
            opener = "Estuve revisando el avance de nuestra iniciativa y quería escribirte brevemente para asegurarme de que todo fluya sin fricción."
        else:
            subject = f"Seguimiento rápido — Próximos pasos con {deal['company']}"
            opener = "Espero que estés teniendo una excelente semana. Te escribo brevemente para confirmar la alineación de nuestros próximos pasos."

        email_body = (
            f"Hola {first_name},\n\n"
            f"{opener}\n\n"
            f"Sobre nuestra iniciativa de {deal.get('tag', 'Operaciones')} ({val_str}) —en particular: "
            f"\"{notes_preview}\"—, avísame si requieren algún insumo adicional de nuestro equipo.\n\n"
            f"¿Te vendría bien una llamada rápida de 10 minutos mañana para alinear y avanzar?\n\n"
            f"Un saludo cordial,\n{deal['owner']}\nOperaciones & Gestión de Clientes"
        )
        return {
            "summary": summary,
            "nextAction": next_action,
            "emailSubject": subject,
            "emailBody": email_body,
            "engine": "Python FastAPI Engine",
        }


# =============================================================================
# 7. APLICACIÓN FASTAPI Y CICLO DE VIDA
# =============================================================================
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inicializa la base de datos SQLite al arrancar el servidor."""
    db.init_db()
    yield


app = FastAPI(
    title="OpsPulse AI — Operations & CRM API",
    description=(
        "Backend REST en Python (FastAPI + SQLite) con Motor Determinístico de Lead Scoring, "
        "Radar de Cuellos de Botella SLA, Copiloto Bilingüe y Exportación CSV."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Permite peticiones desde cualquier origen en desarrollo local o despliegues separados
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# 8. ENDPOINTS DE LA API REST (/api/v1/...)
# =============================================================================
@app.get("/api/v1/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    """Verifica que el servidor Python y SQLite estén activos."""
    return {
        "status": "ok",
        "service": "opspulse-fastapi-backend",
        "engine": "python-fastapi-sqlite",
        "version": "1.0.0",
        "database": str(DB_PATH.name),
    }


@app.get(
    "/api/v1/operations",
    response_model=OperationsListResponse,
    tags=["Operations"],
)
def list_operations(
    stage: Optional[StageType] = Query(default=None, description="Filtrar por etapa"),
    only_risk: bool = Query(default=False, description="Mostrar solo alertas SLA"),
    search: Optional[str] = Query(default=None, description="Buscar por empresa/contacto/tag"),
) -> Dict[str, Any]:
    """
    Devuelve todas las operaciones con Lead Score y SLA calculados en vivo por Python,
    junto con los KPIs ejecutivos globales.
    """
    try:
        raw_ops = db.list_all()
        evaluated_all = [ScoringEngine.evaluate(op) for op in raw_ops]
        kpis = ScoringEngine.compute_kpis(evaluated_all)

        filtered = evaluated_all
        if stage:
            filtered = [op for op in filtered if op["stage"] == stage]
        if only_risk:
            filtered = [op for op in filtered if op["isAtRisk"]]
        if search:
            q = search.strip().lower()
            filtered = [
                op
                for op in filtered
                if q in op["company"].lower()
                or q in op["contact"].lower()
                or q in op["tag"].lower()
                or q in op["id"].lower()
            ]

        return {
            "status": "ok",
            "service": "opspulse-fastapi-backend",
            "version": "1.0.0",
            "kpis": kpis,
            "count": len(filtered),
            "data": filtered,
        }
    except Exception as exc:
        logger.exception("Error listando operaciones")
        raise HTTPException(status_code=500, detail=f"Database error: {exc}") from exc


@app.post(
    "/api/v1/operations",
    response_model=OperationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Operations"],
)
def create_operation(payload: OperationCreate) -> Dict[str, Any]:
    """Crea una nueva operación en SQLite y devuelve su Lead Score inicial."""
    try:
        created = db.create(payload)
        return ScoringEngine.evaluate(created)
    except Exception as exc:
        logger.exception("Error creando operación")
        raise HTTPException(status_code=500, detail=f"Could not create operation: {exc}") from exc


@app.patch(
    "/api/v1/operations/{op_id}",
    response_model=OperationOut,
    tags=["Operations"],
)
def update_operation(op_id: str, payload: OperationUpdate) -> Dict[str, Any]:
    """Actualiza campos parciales (etapa, días sin actividad, valor, notas) y recalcula score."""
    updated = db.update(op_id, payload)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Operation '{op_id}' not found",
        )
    return ScoringEngine.evaluate(updated)


@app.delete("/api/v1/operations/{op_id}", tags=["Operations"])
def delete_operation(op_id: str) -> Dict[str, Any]:
    """Elimina una operación de SQLite."""
    deleted = db.delete(op_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Operation '{op_id}' not found",
        )
    return {"status": "deleted", "id": op_id}


@app.post(
    "/api/v1/operations/reset",
    response_model=OperationsListResponse,
    tags=["Operations"],
)
def reset_demo_operations() -> Dict[str, Any]:
    """Restaura las 7 operaciones internacionales demo en SQLite."""
    raw_ops = db.reset_demo()
    evaluated = [ScoringEngine.evaluate(op) for op in raw_ops]
    return {
        "status": "ok",
        "service": "opspulse-fastapi-backend",
        "version": "1.0.0",
        "kpis": ScoringEngine.compute_kpis(evaluated),
        "count": len(evaluated),
        "data": evaluated,
    }


@app.post(
    "/api/v1/copilot/analyze",
    response_model=CopilotResponse,
    tags=["AI Copilot"],
)
def analyze_with_copilot(req: CopilotRequest) -> Dict[str, str]:
    """Ejecuta el Copiloto Operativo Bilingüe sobre una operación almacenada en SQLite."""
    raw_op = db.get_by_id(req.operation_id)
    if not raw_op:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Operation '{req.operation_id}' not found",
        )
    evaluated = ScoringEngine.evaluate(raw_op)
    return CopilotEngine.analyze(evaluated, req.output_lang, req.tone)


@app.get("/api/v1/reports/export.csv", tags=["Reports"])
def export_operations_csv() -> StreamingResponse:
    """Genera y descarga en streaming un reporte CSV real desde Python."""
    raw_ops = db.list_all()
    evaluated = [ScoringEngine.evaluate(op) for op in raw_ops]

    output = io.StringIO()
    # BOM UTF-8 para que Excel abra tildes y eñes correctamente
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(
        [
            "ID",
            "Company",
            "Contact",
            "Email",
            "Stage",
            "Value_USD",
            "Days_Inactive",
            "Lead_Score",
            "SLA_Status",
            "Owner",
            "Category",
            "Notes",
        ]
    )
    for op in evaluated:
        writer.writerow(
            [
                op["id"],
                op["company"],
                op["contact"],
                op["email"],
                op["stage"],
                op["value"],
                op["daysInactive"],
                op["score"],
                op["slaStatus"],
                op["owner"],
                op["tag"],
                op["notes"],
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="opspulse_python_report.csv"'
        },
    )


# =============================================================================
# 9. SERVIR LA INTERFAZ WEB DESDE PYTHON (FULL-STACK EN UN SOLO SERVIDOR)
# =============================================================================
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def serve_frontend():
    """
    Busca `opspulse_ai.html` (o `static/index.html` / `index.html`) en la carpeta
    del proyecto y lo sirve directamente en http://localhost:8000/.
    """
    candidates = [
        BASE_DIR / "opspulse_ai.html",
        BASE_DIR / "static" / "index.html",
        BASE_DIR / "index.html",
    ]
    for path in candidates:
        if path.exists():
            return FileResponse(path)

    return HTMLResponse(
        content="""
        <html>
          <body style="font-family: system-ui, sans-serif; background:#0f172a; color:#f8fafc; padding:3rem;">
            <h1>OpsPulse AI — Python FastAPI Backend Activo 🚀</h1>
            <p>El servidor está corriendo correctamente, pero aún no se encontró <code>opspulse_ai.html</code> en esta carpeta.</p>
            <p>Mientras tanto, puedes probar toda la API interactiva en <a href="/docs" style="color:#818cf8;">Swagger UI (/docs)</a>.</p>
          </body>
        </html>
        """,
        status_code=200,
    )


# =============================================================================
# 10. PUNTO DE ENTRADA DIRECTO (`python main.py`)
# =============================================================================
if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)