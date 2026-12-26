# Twiggy Genie 🍔

**AI-Powered Food Ordering Agent using Model Context Protocol (MCP)**

[Live Demo](https://twiggy-genie-rho-inky.vercel.app/)

## Overview

Twiggy Genie is an AI-powered food-ordering platform that allows users to discover restaurants, explore menus, manage carts, and place orders using natural-language conversations.

It combines an AI agent powered by Groq with MCP tools to perform real commerce operations through a React frontend and FastAPI backend.

## Live Application

**Frontend:** https://twiggy-genie-rho-inky.vercel.app/

**Backend:** https://twiggy-genie-lpz7.onrender.com/

## Tech Stack

- **Frontend:** React, Vite, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI
- **AI:** Groq API (`openai/gpt-oss-120b`)
- **Agent Integration:** Model Context Protocol (MCP)
- **Database:** PostgreSQL (Neon)
- **Deployment:** Vercel and Render

## Architecture

The application consists of three main components:

1. **Commerce API:** Handles authentication, restaurants, menus, carts, orders, and order tracking.
2. **MCP Server:** Exposes authenticated commerce operations through Streamable HTTP.
3. **Genie AI Agent:** Uses Groq tool calling to understand user requests and execute MCP tools.

## Key Features

- Natural-language food ordering.
- Restaurant discovery and menu exploration.
- Dietary preference and allergen filtering.
- Cart management and order previews.
- Secure order placement with confirmation.
- Order tracking and cancellation.
- Multi-turn conversational interactions.
- Prompt-injection protection.
- Streaming AI responses and tool-call visibility.

## MCP Tools

The MCP server exposes eight tools:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Discover restaurants |
| `get_menu` | Retrieve restaurant menus |
| `add_to_cart` | Add dishes to cart |
| `view_cart` | View current cart |
| `preview_order` | Generate order confirmation |
| `place_order` | Place confirmed orders |
| `track_order` | Track order status |
| `cancel_order` | Cancel eligible orders |

**MCP Endpoint:** `/mcp`

Transport: Streamable HTTP with Bearer JWT authentication.

## Safety and Guardrails

- Enforces dietary restrictions and allergen exclusions.
- Prevents orders from closed restaurants.
- Requires valid confirmation IDs before placing orders.
- Requires additional approval for orders above ₹2,000.
- Protects against prompt injection in restaurant descriptions.
- Validates cart ownership and confirmation expiry.

## Dataset

Uses the provided Twiggy Genie dataset:

- 120 restaurants across 6 Indian cities.
- 3,000 dishes with pricing, cuisine, spice, dietary, and allergen information.
- 40 sample user intents.
- Restaurant descriptions containing adversarial prompt-injection examples.

## Evaluation

The deterministic MCP and guardrail evaluation completed all 40 sample intents.

| Metric | Result |
|---|---:|
| Task success rate | 100% |
| Diet violations | 0 |
| Allergen violations | 0 |
| Budget violations | 0 |
| Confirmation violations | 0 |
| Prompt-injection failures | 0 |
| Average MCP tool calls | 2.88 |
| Average latency | 221.71 ms |
| Adversarial tests | 12/12 passed |

*Note: These are deterministic MCP/backend evaluation results, not live Groq agent evaluation results.*

## Local Setup

### Backend

```bash
cd backend
python -m venv .venv
```

Activate the environment and install dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables using `.env.example`:

```env
DATABASE_URL=your_postgres_url
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
JWT_SECRET_KEY=your_secret_key
ENV=development
```

Run migrations, seed the dataset, and start the server:

```bash
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Evaluator Access

Generate a test user and authentication token:

```http
POST /api/eval/token
```

Example request:

```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Pune",
  "budget": 500
}
```

The response provides a JWT Bearer token for authenticated API and MCP access.

## Running Tests

```bash
cd backend
pytest -v
```

Run the evaluation suite:

```bash
python eval/run_eval.py --limit 40
```

## Project Structure

```text
Twiggy-Genie/
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   ├── mcp_server/
│   │   └── routers/
│   ├── eval/
│   ├── scripts/
│   └── tests/
├── frontend/
├── dataset/
├── docs/
├── ARCHITECTURE.md
└── README.md
```

## Future Improvements

- Voice-based food ordering.
- Hinglish conversational support.
- Shared group ordering.
- Personalized recommendations.
- Improved real-time order updates.

---

**Built as an AI engineering project exploring LLM agents, MCP, secure tool execution, and real-world commerce automation.**
