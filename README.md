# MicroCraft — Minimal Voice-to-Order Bakery AI Agent

A lean, linear Telegram & Web Console voice-to-order assistant for Jordanian home bakeries.

## Architecture

- **Linear Tool-Calling Agent (`src/agent.py`, `src/tools.py`)**: Single native OpenAI-compatible tool-calling loop with 6 flat customer tools (`get_menu`, `check_delivery_zone`, `quote_order`, `submit_order_for_approval`, `escalate_to_owner`, `get_order_status`) plus 1 owner-only tool (`get_owner_summary`).
- **Deterministic Python Engine (`src/engine.py`)**: Pure Python `Decimal` JOD pricing & 30% deposit calculation, Arabic/English fuzzy menu & zone matching, recipe BOM stock checks, and `Asia/Amman` 2-hour oven capacity scheduling. Zero LLM arithmetic.
- **Atomic Owner HITL (`src/store.py`, `src/telegram.py`, `src/invoice.py`)**: The LLM has zero write authority. Submitting an order or escalation creates a pending approval card in SQLite and dispatches inline Approve/Reject buttons to the Owner on Telegram (synced with the Web Console). Only on explicit Owner approval does Python commit the order, deduct BOM inventory, book the oven slot, generate an Arabic RTL PDF invoice, and send confirmation + PDF to the customer on Telegram.
- **Strict Error Handling (`src/llm.py`, `src/stt.py`, `src/telegram.py`)**: Single configured LLM provider, ElevenLabs Scribe v2 STT, and real Telegram Bot API. Zero offline fallbacks, mock mirrors, or silent retries.

## Quick Start

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/console` for the workbench UI.

### Required `.env` Keys

- **LLM** (explicit overrides OR selected `LLM_PRIMARY_PROVIDER`):
  - `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` *(or `LLM_PRIMARY_PROVIDER=sandbase` with `SANDBASE_API_KEY`, `SANDBASE_BASE_URL`, `SANDBASE_MODEL`)*
- **Telegram**:
  - `TELEGRAM_BOT_TOKEN` (`TELEGRAM_MODE=polling` by default)
  - `OWNER_TELEGRAM_CHAT_ID` (Owner's Telegram chat ID for inline Approve/Reject HITL cards)
- **Voice (optional, required for voice notes)**:
  - `ELEVENLABS_API_KEY` (`ELEVENLABS_SCRIBE_MODEL=scribe_v2`)

## Tests & Lint

```powershell
python -m pytest -v
python -m ruff check .
```
