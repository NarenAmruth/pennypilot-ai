# PennyPilot AI — HCI End-Semester Project

A responsive personal-finance assistant prototype built with Flask, SQLite, HTML/CSS/JavaScript and Chart.js. It demonstrates HCI principles through a clear dashboard, expense-entry workflow, budgeting, savings goals, visual analytics and a simple conversational assistant.

## Features
- User registration and login (passwords are hashed)
- Add and delete income/expense transactions
- Monthly income, expense and net-cash-flow summary
- Expense category doughnut chart
- Category budgets with progress indicators
- Savings goals and contribution tracking
- Rule-based assistant that answers questions using the signed-in user's recorded transactions
- Responsive layout for mobile and desktop

## Run locally
Requires Python 3.9+.

```bash
# 1. Extract the ZIP and open the project folder
cd ai_personal_finance_assistant

# 2. Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the application
python app.py
```

Open http://127.0.0.1:5000 in your browser and create an account.

The SQLite database `finance.db` is created automatically on first run.

## Example demo
1. Register with a demo email and password.
2. Add income: Salary, ₹40,000.
3. Add expenses: Food ₹5,000; Shopping ₹3,000; Transport ₹2,000.
4. Add a Food budget of ₹6,000.
5. Create a savings goal, e.g. Laptop ₹60,000.
6. Ask the assistant: "How much did I spend this month?"

## HCI evaluation plan
Test with 5–10 participants. Ask each participant to:
1. Register and locate the dashboard.
2. Add an expense transaction.
3. Create a category budget.
4. Ask the assistant for their monthly spending.
5. Create a savings goal.

Record:
- Task completion rate
- Time on task
- Number of errors/help requests
- User satisfaction (1–5)
- System Usability Scale (SUS), if required by the course

### Sample GOMS task: Add an expense
**Goal:** Record a new expense.
**Operators:** Click, select, type, submit.
**Method:** Open dashboard → choose transaction type → choose category → enter amount/date → submit.
**Selection rule:** If the exact category is unavailable, select the closest matching category or "Other".

## Project limitations and safety
- This is an academic prototype, not a regulated financial product.
- It does not connect to banks, UPI, cards or payment networks.
- The assistant is rule-based and only summarizes manually entered data; it does not provide investment, tax or credit advice.
- Do not enter real bank credentials or sensitive financial account details.
- For deployment beyond a local demo, configure a strong `SECRET_KEY`, disable Flask debug mode, add CSRF protection, rate limiting, secure cookies, backups and production hosting.

## Suggested report title
**Design and Development of an AI-Based Personal Finance Assistant Using Human-Computer Interaction Principles**

## Appearance themes
The Appearance menu includes Monkeytype-inspired presets and custom colour controls. When the app is online, it loads the current official Monkeytype theme palette from the public Monkeytype GitHub theme source and maps its background, surface, text, accent and muted colours onto PennyPilot's existing interface. A built-in selection of popular palettes remains available if the theme catalogue cannot be reached. Custom colours and font choices are stored in the browser's local storage.

Theme source: https://github.com/monkeytypegame/monkeytype/blob/master/frontend/src/ts/constants/themes.ts

## AI agent mode (9-step framework)

The assistant is a tool-using agent (see `agent.py`). Choose ONE provider. Set the variables in the same terminal window where you run `python3 app.py`.

### Option A: Groq (free API key, no card, rate limited)
1. Create a free account at console.groq.com and make an API key.
2. `export GROQ_API_KEY="your-key-here"`
3. `python3 app.py`

### Option B: Ollama (free, runs on your own computer, fully private)
1. Install Ollama from ollama.com, then in a terminal: `ollama pull llama3.1`
2. `export LLM_PROVIDER=ollama`
3. `python3 app.py`
Optional: `export LLM_MODEL=llama3.2` for a smaller, faster model.

### Option C: Anthropic Claude (paid)
`export ANTHROPIC_API_KEY="your-key-here"`

With nothing set, or if the AI service is unreachable, the app uses the built-in rule-based assistant. The chat badge shows which mode is active.

Endpoints: `POST /chat` and `POST /api/agent` (JSON `{"message": "..."}`), `GET /agent/report?format=md|json|html`, `POST /agent/forget`.
Never put an API key in the code or commit it to GitHub.
