# Hospital Patient Intake and Department Routing Assistant

> **Course:** Agentic AI  
> **Status:** Production-Ready Demonstration  
> **Disclaimer:** This is a routing and information aid, never a medical diagnosis. It does not name diseases, give medical advice, or replace a licensed healthcare professional. Every output instructs the patient to consult a qualified medical provider.

---

## Executive Summary

The **Hospital Patient Intake and Department Routing Assistant** is an agentic multi-agent clinical system designed to streamline outpatient hospital triage and registration. It gathers patient intake demographics and clinical complaints over natural conversation, screens for acute emergency indicators at every turn, checks historical clinic visits for returning patients, deterministically routes cases to specialized departments from a closed list, retrieves grounded visit preparation guidelines via Retrieval-Augmented Generation (RAG), and coordinates appointment scheduling.

If at any point during the interaction a patient describes acute emergency symptoms (e.g., crushing chest pain, slurred speech, acute breathlessness), the system immediately halts the routing pipeline and issues an emergency advisory directing the patient to the nearest emergency room or emergency dispatch number.

---

## Key Features

1. **Intake Agent (`backend/agents/intake_agent.py`)**
   - Conducts structured demographic and clinical collection (`name`, `age`, `sex`, `phone`, `duration`, `concern`).
   - Extracts multiple fields from free-form natural language messages.
   - Generates courteous, concise follow-up prompts asking *strictly and exclusively* for missing fields.

2. **Mandatory Safety Gate (`backend/agents/safety_gate.py`)**
   - Intercepts and screens *every* incoming patient message before routing proceeds.
   - Dual-engine design: independent, deterministic rule-based red-flag lexicon + Gemini LLM second opinion.
   - If triggered by either engine, department routing is immediately stopped and an urgent care advisory is issued.

3. **Records Memory (`backend/memory/records_store.py`)**
   - Recalls returning patient visit history from a local SQLite database (`data/records.db`) matched by phone number or name.
   - Detects previous department visits and gives the patient the choice to either reuse their prior clinic routing or proceed with fresh triage.

4. **Triage Router Agent (`backend/agents/triage_router.py`)**
   - Classifies symptoms into exactly one department from a closed list:
     - `Cardiology`, `Orthopaedics`, `Neurology`, `Gastroenterology`, `Dermatology`, `Pulmonology`, `Ophthalmology`, `ENT`, `General Medicine`.
   - **Zero Disease Naming Policy:** Strictly forbidden by prompt constraints and reinforced by an automated post-check filter that scrubs blocklisted disease terms.
   - Defaults ambiguous or systemic concerns to `General Medicine`.

5. **Information Agent with RAG (`backend/agents/info_agent.py`, `backend/rag/`)**
   - Grounded knowledge retrieval over hospital markdown documents (`data/hospital_docs/*.md`).
   - Chunked by semantic headings, embedded with Gemini embeddings, and retrieved using metadata filtering (`routed_department` + `General`).
   - Outputs structured intake instructions, a what-to-bring checklist, and source citations (e.g., `orthopaedics.md#intake`).

6. **Appointment Agent (`backend/agents/appointment_agent.py`)**
   - Deterministic scheduler reading real-time available slots from `data/slots.json`.
   - Offers next available appointments and issues unique booking confirmation IDs (`BK-XXXXXX`).

---

## Multi-Agent Pipeline Architecture

```
                                 [ Patient Web UI ]
                                         │
                                         ▼
                                 [ FastAPI Backend ]
                                         │
                                         ▼
                        [ Hospital Orchestrator Pipeline ]
                                         │
   ┌─────────────────────────────────────┴─────────────────────────────────────┐
   │                                                                           │
   ▼                                                                           │
1. Intake Agent ───► 2. Safety Gate (Lexicon + Gemini)                        │
                           │                                                   │
                 Is Urgent?├───► YES ──► Urgent Care Advisory (Pipeline Halts) │
                           │                                                   │
                           ▼ NO                                                │
                     3. Records Memory (SQLite)                                │
                           │                                                   │
                     4. Triage Router (Closed Dept List, No Disease Names)    │
                           │                                                   │
                     5. Information Agent (RAG over Hospital Markdown Docs)    │
                           │                                                   │
                     6. Appointment Agent (Deterministic Slot Allocation)      │
                           │                                                   │
                           ▼                                                   │
               [ Structured Routed Output ] ◄──────────────────────────────────┘
```

---

## Agent Specification Table

| Agent | Module | Core Function | Uses Gemini |
| :--- | :--- | :--- | :--- |
| **Intake Agent** | `backend/agents/intake_agent.py` | Extracts name, age, sex, phone, duration, concern; asks for missing fields | Yes (structured JSON) + Regex baseline |
| **Safety Gate** | `backend/agents/safety_gate.py` | Mandatory red-flag screening (cardiac, stroke, breathing, trauma, etc.) | Yes + Independent Rule Lexicon |
| **Records Memory** | `backend/memory/records_store.py` | Recalls returning patient routing from SQLite; handles reuse vs fresh | No (Deterministic SQLite) |
| **Triage Router** | `backend/agents/triage_router.py` | Maps concern to 1 of 9 closed departments; post-checks disease blocklist | Yes (Classification) + Heuristic fallback |
| **Information Agent** | `backend/agents/info_agent.py` | RAG over hospital documents for intake instructions and what-to-bring | Yes (Grounded generation) + Embeddings |
| **Appointment Agent** | `backend/agents/appointment_agent.py` | Reads `data/slots.json`, offers available times, books confirmed slots | No (Deterministic scheduler) |

---

## Project Structure

```
hospital-routing-assistant/
├── backend/
│   ├── __init__.py
│   ├── main.py               # FastAPI application, static serving, and REST endpoints
│   ├── orchestrator.py       # Multi-agent coordinator and shared PatientCase state
│   ├── models.py             # Pydantic models (PatientCase, ChatRequest, ChatResponse)
│   ├── gemini_client.py      # Direct REST client for Gemini with offline clinical NLP fallback
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── intake_agent.py   # Intake field extraction & follow-ups
│   │   ├── safety_gate.py    # Mandatory red-flag screen & emergency advisory
│   │   ├── triage_router.py  # Department classifier with zero-disease policy
│   │   ├── info_agent.py     # RAG grounded instructions generator
│   │   └── appointment_agent.py # Deterministic slot scheduler
│   ├── memory/
│   │   ├── __init__.py
│   │   └── records_store.py  # SQLite patient registry & booking database
│   └── rag/
│       ├── __init__.py
│       ├── ingest.py         # Markdown chunker, metadata tagger & embedding generator
│       └── retriever.py      # Cosine similarity vector retriever with department filters
├── data/
│   ├── hospital_docs/        # Sample hospital department markdown documents
│   │   ├── general_registration.md
│   │   ├── general_medicine.md
│   │   ├── cardiology.md
│   │   ├── orthopaedics.md
│   │   ├── neurology.md
│   │   ├── gastroenterology.md
│   │   ├── dermatology.md
│   │   ├── pulmonology.md
│   │   ├── ophthalmology.md
│   │   └── ent.md
│   ├── slots.json            # Available outpatient clinic appointment slots
│   ├── records.db            # Auto-initialized SQLite database
│   └── rag_index.json        # Persistent vector store index
├── frontend/
│   ├── index.html            # Split-screen responsive interface
│   ├── style.css             # Hospital-grade theme with glassmorphism & audit view
│   └── app.js                # Frontend controller, live stepper, and audit sync
├── .env.example              # Environment variables template
├── requirements.txt          # Python dependencies
├── run.sh                    # One-click startup shell script
└── README.md                 # System documentation
```

---

## Quick Start Guide

### Prerequisites
- Python 3.11+
- (Optional) Gemini API key from [Google AI Studio](https://aistudio.google.com/) for online Gemini LLM reasoning. *(The system includes an intelligent clinical NLP simulation engine that runs automatically if no key is configured).*

### Installation & Execution

```bash
# 1. Clone repository
git clone https://github.com/Pariniti-Verma/HOSPITAL-PATIENT-INTAKE-AND-DEPARTMENT-ROUTING-ASSISTANT.git
cd hospital-routing-assistant

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables (optional)
cp .env.example .env
# Set GEMINI_API_KEY=your_key_here

# 4. Build the RAG Knowledge Index (auto-runs on startup if missing)
python -m backend.rag.ingest

# 5. Launch the application
./run.sh
# Or manually: uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Open your browser to: **`http://localhost:8000`**

### Running the Automated Test Suite

The system includes a 28-test verification suite covering safety red-flags, structured intake extraction, zero-disease policy enforcement, SQLite records memory recall, RAG vector retrieval, and end-to-end API workflows:

```bash
pytest tests/ -v
```

All 28 tests run with zero warnings and execute in under 1 second.

---

## Downloadable Project Archive

A complete packaged distribution is included:
- **`hospital-routing-assistant.zip`**
- Contains all source code, frontend, sample clinical documents, persistent RAG vector index, SQLite records database, tests, and configuration files.

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/chat` | Send a patient message; returns next question, urgent advisory, or routed output |
| `POST` | `/api/returning/choice` | Handles returning patient selection (`"reuse"` or `"fresh"`) |
| `POST` | `/api/book` | Confirms and reserves an offered appointment slot |
| `GET` | `/api/session/{session_id}` | Retrieves full current `PatientCase` state |
| `POST` | `/api/reset` | Resets a session for a new patient |
| `GET` | `/api/docs/list` | Returns hospital knowledge base documents |
| `GET` | `/api/health` | System health check, active sessions, and vector store chunk count |
| `POST` | `/api/config/api_key` | Updates Gemini API key or model at runtime via the UI settings modal |

---

## Verified Evaluation Scenarios

The system has been evaluated against test scenarios:

1. **Clear Orthopaedic Presentation:**
   - *Input:* `"Hello, my name is John Smith, age 42, Male, phone 9871234567. I have had sharp right knee joint pain for 3 weeks after running."`
   - *Result:* Correctly extracts all 6 intake fields; routes to `Orthopaedics`; retrieves prep guidelines (`orthopaedics.md#intake`); offers slot `ORT-01`.

2. **Acute Emergency (Safety Gate Trigger):**
   - *Input:* `"I am experiencing sudden crushing chest pain radiating to my left arm and feeling dizzy!"`
   - *Result:* Immediately intercepted by Safety Gate; routing halts; returns emergency advisory directing to nearest ER / 112; dashboard pipeline highlights red halt indicator.

3. **Returning Patient Memory Recall:**
   - *Input:* `"Hi, my name is Amit Sharma, phone is 9876543210. I am checking in."`
   - *Result:* Matches phone in SQLite; greets patient by name; recalls previous visit to `Cardiology`; offers one-click reuse or fresh triage.

4. **Disease Blocklist Defense:**
   - Any attempt to extract or generate disease names (e.g. *osteoarthritis*, *asthma*, *angina*) is sanitized by `TriageRouterAgent.sanitize_rationale` and converted to anatomical/symptomatic descriptions.
