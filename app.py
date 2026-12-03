from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash, Response
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os, re, calendar, random
from datetime import date, datetime, timedelta
from collections import defaultdict
import agent as pp_agent

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
DB = os.path.join(os.path.dirname(__file__), "finance.db")

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, monthly_income REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS transactions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, kind TEXT NOT NULL,
            category TEXT NOT NULL, amount REAL NOT NULL,
            note TEXT DEFAULT '', txn_date TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS budgets(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, category TEXT NOT NULL,
            monthly_limit REAL NOT NULL,
            UNIQUE(user_id, category)
        );
        CREATE TABLE IF NOT EXISTS goals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, title TEXT NOT NULL,
            target REAL NOT NULL, saved REAL DEFAULT 0
        );
        """)
    pp_agent.init_tables(db)

def current_user():
    if "user_id" not in session:
        return None
    with db() as con:
        return con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

def month_filter():
    return date.today().strftime("%Y-%m")

@app.route("/")
def index():
    if current_user():
        return redirect(url_for("dashboard"))
    return render_template("landing.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name","").strip()
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "error")
            return redirect(url_for("register"))
        try:
            with db() as con:
                cur = con.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                                  (name,email,generate_password_hash(password, method="pbkdf2:sha256")))
                session["user_id"] = cur.lastrowid
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.", "error")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/dashboard")
def dashboard():
    user = current_user()
    if not user: return redirect(url_for("login"))
    month = month_filter()
    with db() as con:
        rows = con.execute("""SELECT * FROM transactions WHERE user_id=? AND substr(txn_date,1,7)=?
                              ORDER BY txn_date DESC,id DESC""", (user["id"],month)).fetchall()
        budgets = con.execute("SELECT * FROM budgets WHERE user_id=?", (user["id"],)).fetchall()
        goals = con.execute("SELECT * FROM goals WHERE user_id=?", (user["id"],)).fetchall()
    income = sum(r["amount"] for r in rows if r["kind"]=="income")
    expenses = sum(r["amount"] for r in rows if r["kind"]=="expense")
    categories = defaultdict(float)
    for r in rows:
        if r["kind"]=="expense": categories[r["category"]] += r["amount"]
    return render_template("dashboard.html", user=user, rows=rows, income=income,
        expenses=expenses, balance=income-expenses, categories=dict(categories),
        budgets=budgets, goals=goals, month=month, agent_mode="ai" if pp_agent.ai_enabled() else "rules", agent_label=pp_agent.ai_label())

@app.route("/transactions/add", methods=["POST"])
def add_transaction():
    user = current_user()
    if not user: return redirect(url_for("login"))
    kind = request.form.get("kind")
    category = request.form.get("category","Other").strip()
    try:
        amount = float(request.form.get("amount","0"))
        txn_date = request.form.get("txn_date") or date.today().isoformat()
        if kind not in ("income","expense") or amount <= 0: raise ValueError()
        datetime.strptime(txn_date, "%Y-%m-%d")
    except ValueError:
        flash("Enter a valid transaction amount and date.", "error")
        return redirect(url_for("dashboard"))
    with db() as con:
        con.execute("INSERT INTO transactions(user_id,kind,category,amount,note,txn_date) VALUES(?,?,?,?,?,?)",
                    (user["id"],kind,category,amount,request.form.get("note","").strip(),txn_date))
    flash("Transaction added.", "success")
    return redirect(url_for("dashboard"))

@app.route("/budgets/add", methods=["POST"])
def add_budget():
    user = current_user()
    if not user: return redirect(url_for("login"))
    category = request.form.get("category","").strip()
    try: limit = float(request.form.get("monthly_limit","0"))
    except ValueError: limit = 0
    if not category or limit <= 0:
        flash("Enter a category and positive budget.", "error")
    else:
        with db() as con:
            con.execute("""INSERT INTO budgets(user_id,category,monthly_limit) VALUES(?,?,?)
                ON CONFLICT(user_id,category) DO UPDATE SET monthly_limit=excluded.monthly_limit""",
                (user["id"],category,limit))
        flash("Budget saved.", "success")
    return redirect(url_for("dashboard"))

@app.route("/goals/add", methods=["POST"])
def add_goal():
    user = current_user()
    if not user: return redirect(url_for("login"))
    title = request.form.get("title","").strip()
    try: target = float(request.form.get("target","0"))
    except ValueError: target = 0
    if title and target > 0:
        with db() as con:
            con.execute("INSERT INTO goals(user_id,title,target) VALUES(?,?,?)",(user["id"],title,target))
        flash("Savings goal created.", "success")
    else: flash("Enter a goal name and positive target.", "error")
    return redirect(url_for("dashboard"))

@app.route("/goals/<int:goal_id>/add", methods=["POST"])
def add_savings(goal_id):
    user = current_user()
    if not user: return redirect(url_for("login"))
    try: amount = float(request.form.get("amount","0"))
    except ValueError: amount = 0
    if amount > 0:
        with db() as con:
            con.execute("UPDATE goals SET saved=MIN(target,saved+?) WHERE id=? AND user_id=?",
                        (amount,goal_id,user["id"]))
    return redirect(url_for("dashboard"))

# ---------------------------------------------------------------------------
# PennyPilot AI assistant: rule-based, answers only from the user's own data
# ---------------------------------------------------------------------------
def inr(x):
    return f"₹{x:,.2f}"

CATEGORY_WORDS = {
    "Food": ["food", "eat", "eating", "restaurant", "lunch", "dinner", "breakfast", "grocery",
             "groceries", "snack", "swiggy", "zomato", "coffee", "tea", "canteen"],
    "Shopping": ["shopping", "shop", "clothes", "amazon", "flipkart", "myntra", "bought", "purchase"],
    "Transport": ["transport", "travel", "petrol", "fuel", "uber", "ola", "rapido", "bus", "metro",
                  "auto", "cab", "train", "commute"],
    "Entertainment": ["entertainment", "movie", "netflix", "game", "gaming", "fun", "party", "outing", "spotify"],
    "Education": ["education", "study", "fee", "tuition", "book", "course", "exam", "college"],
    "Rent": ["rent", "hostel", "pg", "accommodation"],
    "Bills": ["bill", "electricity", "wifi", "internet", "recharge", "phone", "subscription", "water"],
    "Salary": ["salary", "stipend", "pay", "paycheck"],
    "Other": ["other", "misc", "miscellaneous"],
}

FAQ = [
    (("50/30/20", "503020"),
     "The 50/30/20 rule splits your take-home income into 50% needs (rent, food, bills), 30% wants "
     "(entertainment, shopping) and 20% savings or debt repayment. It is a starting point, so adjust it to your situation."),
    (("emergency fund", "emergency"),
     "An emergency fund is money kept aside for surprises like medical bills or a lost income. A common target is "
     "3 to 6 months of essential expenses. Start small, even one month of expenses, and build up."),
    (("budget",),
     "A budget is a plan for your money: how much you expect to earn, how much you will spend on each category, "
     "and how much you will save. In PennyPilot, set category limits in the Plan ahead panel and watch the progress bars."),
    (("sip", "mutual fund", "mutual"),
     "A SIP (Systematic Investment Plan) invests a fixed amount at regular intervals into a mutual fund. "
     "I can explain the idea, but I cannot recommend specific investments. Please speak to a registered advisor for that."),
    (("inflation",),
     "Inflation is the general rise in prices over time, so the same money buys less later. It is one reason "
     "savings should ideally earn at least as much as inflation."),
    (("compound", "compounding"),
     "Compound interest means you earn interest on your earlier interest too. Money left to grow for longer "
     "grows faster, which is why starting early matters."),
    (("credit score", "cibil"),
     "A credit score (like CIBIL in India) summarises how reliably you repay loans and cards. Paying on time, "
     "keeping card usage low and avoiding too many loan applications usually helps."),
    (("fixed deposit", "fd", "rd", "recurring deposit"),
     "A fixed deposit (FD) locks a lump sum for a set period at a fixed interest rate. A recurring deposit (RD) "
     "does the same with monthly instalments. Both are low-risk, but check the current rates yourself."),
    (("net cash flow", "cash flow", "cashflow"),
     "Net cash flow is income minus expenses for the month. Positive means you kept money, negative means you spent more than you recorded as income."),
    (("savings rate", "saving rate"),
     "Savings rate is the share of your income that you keep: (income - expenses) / income. Many people aim for 20% or more."),
    (("needs", "wants"),
     "Needs are things you must pay for (rent, food, transport, bills). Wants are optional (outings, subscriptions, shopping). "
     "Separating them makes cutting back easier."),
]

HOWTO = [
    (("add", "record", "enter", "log"), ("transaction", "expense", "income", "spending"),
     "To add a transaction, use the Add transaction form on the dashboard: choose Expense or Income, pick a category, "
     "enter the amount and date, and press save."),
    (("set", "create", "make", "add"), ("budget", "limit"),
     "To set a budget, go to the Plan ahead panel, choose a category, enter the monthly limit and save. "
     "Saving the same category again updates its limit."),
    (("set", "create", "make", "add", "start"), ("goal", "target"),
     "To create a savings goal, enter a title and target amount in the goals panel. Then use the add-savings box on the goal to record contributions."),
    (("delete", "remove", "undo", "wrong"), ("transaction", "entry", "expense", "income", "mistake"),
     "To remove a wrong entry, use the delete button next to it in the transactions list."),
    (("change", "customise", "customize", "set", "switch"), ("theme", "color", "colour", "font", "dark", "appearance"),
     "Open the Appearance menu at the top to choose a theme preset, change colours or pick a font. Use Reset to go back to the default."),
]

SUGGESTIONS = [
    "Try: “Summary of this month”", "Try: “Where am I spending the most?”",
    "Try: “How much did I spend on food?”", "Try: “Am I over budget?”",
    "Try: “Show my last 5 transactions”", "Try: “How are my goals going?”",
    "Try: “Can I afford ₹2000?”", "Try: “Give me saving tips”",
    "Try: “Compare with last month”", "Try: “What is the 50/30/20 rule?”",
]

def chat_reply(user, question):
    q = re.sub(r"[^a-z0-9₹./,\s]", " ", question.lower()).strip()
    tokens = set(re.findall(r"[a-z]+", q))
    tokens |= {t[:-1] for t in tokens if t.endswith("s") and len(t) > 3}

    def has(*terms):
        return any((t in q) if (" " in t or "/" in t) else (t in tokens) for t in terms)

    today = date.today()
    month = today.strftime("%Y-%m")
    prev_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    with db() as con:
        rows = con.execute(
            """SELECT kind,category,amount,note,txn_date FROM transactions
               WHERE user_id=? AND substr(txn_date,1,7) IN (?,?) ORDER BY txn_date DESC,id DESC""",
            (user["id"], month, prev_month)).fetchall()
        budgets = con.execute("SELECT category,monthly_limit FROM budgets WHERE user_id=?", (user["id"],)).fetchall()
        goals = con.execute("SELECT title,target,saved FROM goals WHERE user_id=?", (user["id"],)).fetchall()

    cur = [r for r in rows if r["txn_date"][:7] == month]
    prev = [r for r in rows if r["txn_date"][:7] == prev_month]
    income = sum(r["amount"] for r in cur if r["kind"] == "income")
    expenses = sum(r["amount"] for r in cur if r["kind"] == "expense")
    balance = income - expenses
    by_cat = defaultdict(float)
    for r in cur:
        if r["kind"] == "expense":
            by_cat[r["category"]] += r["amount"]
    prev_income = sum(r["amount"] for r in prev if r["kind"] == "income")
    prev_expenses = sum(r["amount"] for r in prev if r["kind"] == "expense")
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    first_name = user["name"].split(" ")[0]
    nudge = random.choice(SUGGESTIONS)
    amounts = [float(a.replace(",", "")) for a in re.findall(r"\d[\d,]*\.?\d*", q) if a.replace(",", "").replace(".", "").isdigit()]

    # category mentioned?
    known = {r["category"] for r in rows} | {b["category"] for b in budgets}
    cat = next((c for c in known if c.lower() in q), None)
    if not cat:
        cat = next((c for c, words in CATEGORY_WORDS.items() if has(*words)), None)

    def summary():
        if not cur:
            return (f"No transactions recorded for {today.strftime('%B %Y')} yet. "
                    "Add your first income or expense and I can start giving insights.")
        top = max(by_cat, key=by_cat.get) if by_cat else None
        s = (f"{today.strftime('%B %Y')} so far: income {inr(income)}, expenses {inr(expenses)}, "
             f"net {inr(balance)}.")
        if top:
            s += f" Biggest spending category: {top} ({inr(by_cat[top])})."
        if income > 0:
            s += f" You are saving {balance / income * 100:.0f}% of your recorded income."
        return s

    # ---- small talk -------------------------------------------------------
    if has("hi", "hello", "hey", "hii", "namaste", "hola") or has("good morning", "good evening", "good afternoon"):
        reply = f"Hi {first_name}! 👋 Nice to see you. {summary()}"
    elif has("thanks", "thank", "thx", "great", "awesome", "nice", "cool", "perfect", "good job", "well done"):
        reply = "You're welcome! Happy to help. Keep tracking and your picture gets clearer every week."
    elif has("bye", "goodbye", "see you", "later"):
        reply = f"Bye {first_name}! Come back whenever you spend or save something new."
    elif has("how are you", "how r you", "whats up", "what's up", "sup"):
        reply = "I'm doing great, thanks for asking! Ready to look at your money. What would you like to know?"
    elif has("who are you", "your name", "what are you", "are you ai", "are you a bot", "are you real"):
        reply = ("I'm PennyPilot AI, a rule-based finance assistant. I read only the transactions, budgets and goals "
                 "you have entered here, and I never give investment advice.")
    elif has("what can you do", "help", "options", "commands", "features", "how to use"):
        reply = ("I can: summarise your month, show spending by category, answer 'how much on food?', show recent or "
                 "biggest transactions, check budgets and goals, compare with last month, estimate month-end spending, "
                 "check if you can afford something, give saving tips and explain finance terms like SIP or the 50/30/20 rule.")
    # ---- how-to questions about the app --------------------------------------
    elif any(has(*a) and has(*b) for a, b, _ in HOWTO) and has("how", "where", "can i", "way to", "steps"):
        reply = next(r for a, b, r in HOWTO if has(*a) and has(*b))
    # ---- finance education ---------------------------------------------------
    elif has("what is", "what are", "what's", "explain", "meaning", "define", "difference", "tell me about", "what does") \
            and any(has(*terms) for terms, _ in FAQ):
        reply = next(a for terms, a in FAQ if has(*terms))
    # ---- affordability -----------------------------------------------------------
    elif has("afford", "buy", "purchase", "worth it", "should i spend") and amounts:
        price = amounts[0]
        if balance >= price * 2:
            reply = (f"You have {inr(balance)} left this month, so {inr(price)} looks comfortable. "
                     f"It would leave about {inr(balance - price)}.")
        elif balance >= price:
            reply = (f"You can technically afford {inr(price)}, but it would leave only {inr(balance - price)} "
                     "for the rest of the month. Check your upcoming bills first.")
        else:
            reply = (f"Based on your recorded data you have {inr(balance)} left, so {inr(price)} would put you "
                     f"{inr(price - balance)} over. Consider waiting or saving towards it as a goal. This is not financial advice.")
    # ---- time-based -----------------------------------------------------------------
    elif has("today"):
        t = [r for r in cur if r["txn_date"] == today.isoformat() and r["kind"] == "expense"]
        reply = (f"Today you have spent {inr(sum(r['amount'] for r in t))} across {len(t)} transaction(s)."
                 if t else "No expenses recorded for today yet.")
    elif has("yesterday"):
        y = (today - timedelta(days=1)).isoformat()
        t = [r for r in rows if r["txn_date"] == y and r["kind"] == "expense"]
        reply = (f"Yesterday you spent {inr(sum(r['amount'] for r in t))} across {len(t)} transaction(s)."
                 if t else "No expenses were recorded for yesterday.")
    elif has("week", "7 days", "weekly"):
        start = (today - timedelta(days=6)).isoformat()
        t = [r for r in rows if r["txn_date"] >= start and r["kind"] == "expense"]
        reply = f"In the last 7 days you spent {inr(sum(r['amount'] for r in t))} across {len(t)} transaction(s)."
    elif has("last month", "previous month", "compare", "compared", "vs last", "than last"):
        if not prev:
            reply = "I don't have any transactions for last month, so there is nothing to compare yet."
        else:
            diff = expenses - prev_expenses
            word = "more" if diff > 0 else "less"
            reply = (f"Last month you spent {inr(prev_expenses)} and earned {inr(prev_income)}. This month so far: "
                     f"{inr(expenses)} spent, which is {inr(abs(diff))} {word} than last month's total.")
    elif has("project", "forecast", "predict", "end of month", "month end", "month-end", "by the end"):
        if expenses == 0:
            reply = "I need some expenses recorded first before I can estimate your month-end total."
        else:
            per_day = expenses / max(today.day, 1)
            est = per_day * days_in_month
            reply = (f"You are spending about {inr(per_day)} per day. At this pace you would spend roughly {inr(est)} "
                     f"by the end of the month. This is an estimate based on your entries.")
    elif has("average", "avg", "per day", "daily"):
        reply = (f"Your average spending is about {inr(expenses / max(today.day, 1))} per day this month."
                 if expenses else "No expenses recorded yet, so I can't calculate an average.")
    # ---- transactions ---------------------------------------------------------------------
    elif has("last", "recent", "latest", "history", "transactions", "list") and not has("month", "year"):
        n = next((int(a) for a in re.findall(r"\b\d{1,2}\b", q)), 5)
        recent = cur[:max(1, min(n, 10))]
        if not recent:
            reply = "You have no transactions this month yet."
        else:
            lines = [f"• {r['txn_date']}  {r['category']}  {'+' if r['kind'] == 'income' else '-'}{inr(r['amount'])}"
                     + (f" ({r['note']})" if r["note"] else "") for r in recent]
            reply = "Your latest transactions:\n" + "\n".join(lines)
    elif has("biggest", "largest", "highest", "maximum", "most expensive") and not has("category"):
        exp = [r for r in cur if r["kind"] == "expense"]
        if exp:
            m = max(exp, key=lambda r: r["amount"])
            reply = f"Your biggest single expense this month is {inr(m['amount'])} on {m['category']} ({m['txn_date']})."
        else:
            reply = "No expenses recorded yet this month."
    # ---- budgets -----------------------------------------------------------------------------
    elif has("over budget", "overspend", "overspent", "exceed", "limit", "budgets") or (has("budget") and has("my", "am i", "status", "left", "check")):
        if not budgets:
            reply = "You haven't set any category budgets yet. Add one in the Plan ahead panel and I'll track it for you."
        else:
            lines, over = [], []
            for b in budgets:
                used = by_cat.get(b["category"], 0.0)
                pct = used / b["monthly_limit"] * 100 if b["monthly_limit"] else 0
                flag = "⚠️ over" if used > b["monthly_limit"] else ("near limit" if pct >= 80 else "ok")
                if used > b["monthly_limit"]:
                    over.append(b["category"])
                lines.append(f"• {b['category']}: {inr(used)} of {inr(b['monthly_limit'])} ({pct:.0f}%), {flag}")
            head = (f"You are over budget in: {', '.join(over)}." if over else "You are within all your budgets so far.")
            reply = head + "\n" + "\n".join(lines)
    # ---- goals ----------------------------------------------------------------------------------
    elif has("goal", "target", "saving goal", "goals"):
        if not goals:
            reply = "You have no savings goals yet. Create one (like a new laptop) and I'll track your progress."
        else:
            lines = []
            for g in goals:
                pct = g["saved"] / g["target"] * 100 if g["target"] else 0
                lines.append(f"• {g['title']}: {inr(g['saved'])} of {inr(g['target'])} ({pct:.0f}%), {inr(max(g['target'] - g['saved'], 0))} to go")
            reply = "Your goals:\n" + "\n".join(lines)
    # ---- tips ---------------------------------------------------------------------------------------
    elif has("tip", "tips", "advice", "suggest", "suggestion", "reduce", "cut", "lower", "less", "improve") \
            or (has("save", "saving", "saved") and has("how", "ways", "can i", "should", "more")):
        tips = ["Review your top category first; trimming 10% there usually has the biggest impact.",
                "Set a budget for your top category so you get a clear limit.",
                "Pay yourself first: move savings into a goal right after income arrives.",
                "Wait 24 hours before non-essential purchases."]
        if by_cat:
            top = max(by_cat, key=by_cat.get)
            reply = (f"Your biggest category is {top} at {inr(by_cat[top])}. Cutting 10% there would save about "
                     f"{inr(by_cat[top] * 0.1)} a month. " + random.choice(tips) + " This is a budgeting suggestion, not investment advice.")
        else:
            reply = "Add a few expenses first and I can give tailored tips. In general: " + random.choice(tips)
    elif has("save", "saving", "saved", "savings", "saving rate", "savings rate"):
        if income > 0:
            reply = (f"This month you have kept {inr(balance)}, a savings rate of {balance / income * 100:.0f}% of "
                     f"your {inr(income)} income. Many people aim for 20% or more.")
        else:
            reply = f"You have recorded no income yet this month, so I can't calculate a savings rate. Expenses so far: {inr(expenses)}."
    # ---- summary / report ----------------------------------------------------------------------
    elif has("summary", "overview", "report", "status", "snapshot", "how am i doing", "how is my", "doing"):
        reply = summary()
    # ---- single category ----------------------------------------------------------------------
    elif cat and (has("spent", "spend", "spending", "expense", "cost", "on", "much", "how", "total", "pay", "paid", "money") or len(tokens) <= 3):
        if cat in ("Salary",) or (has("earn", "earned", "income", "received") and not has("spent", "spend")):
            inc_cat = sum(r["amount"] for r in cur if r["kind"] == "income" and r["category"] == cat)
            reply = f"Income recorded under {cat} this month is {inr(inc_cat)}."
        else:
            amt = by_cat.get(cat, 0.0)
            if amt:
                share = amt / expenses * 100 if expenses else 0
                reply = f"You spent {inr(amt)} on {cat} this month, which is {share:.0f}% of your total spending."
                b = next((b for b in budgets if b["category"] == cat), None)
                if b:
                    reply += f" Your {cat} budget is {inr(b['monthly_limit'])}, so {inr(abs(b['monthly_limit'] - amt))} {'remains' if amt <= b['monthly_limit'] else 'over the limit'}."
            else:
                reply = f"I don't see any {cat} spending recorded this month."
    # ---- top category -------------------------------------------------------------------------
    elif has("most", "highest", "top", "biggest", "where") and has("spend", "spending", "spent", "category", "money", "going"):
        if by_cat:
            ranked = sorted(by_cat.items(), key=lambda kv: -kv[1])[:3]
            lines = [f"{i + 1}. {c}: {inr(v)}" for i, (c, v) in enumerate(ranked)]
            reply = "Your top spending categories this month:\n" + "\n".join(lines)
        else:
            reply = "No expenses recorded yet, so there's no top category."
    elif has("category", "categories", "breakdown", "split", "distribution"):
        if by_cat:
            lines = [f"• {c}: {inr(v)} ({v / expenses * 100:.0f}%)" for c, v in sorted(by_cat.items(), key=lambda kv: -kv[1])]
            reply = "Spending by category:\n" + "\n".join(lines)
        else:
            reply = "No expenses recorded yet this month."
    # ---- core totals -------------------------------------------------------------------------------
    elif has("spent", "spend", "spending", "expense", "expenses", "paid", "cost"):
        if by_cat:
            top = max(by_cat, key=by_cat.get)
            reply = f"You have spent {inr(expenses)} this month. Your highest category is {top} ({inr(by_cat[top])})."
        else:
            reply = "There are no expenses recorded for this month yet. Add a transaction to get spending insights."
    elif has("income", "earn", "earned", "earning", "received", "salary", "stipend"):
        reply = f"Your recorded income this month is {inr(income)}." if income else "No income recorded this month yet."
    elif has("balance", "left", "remaining", "remain", "net", "cash", "have"):
        reply = (f"Income minus expenses for this month is {inr(balance)} "
                 f"({inr(income)} earned, {inr(expenses)} spent).")
    elif has("total", "money", "finance", "finances", "wallet"):
        reply = summary()
    elif has("joke", "funny", "laugh"):
        reply = random.choice([
            "Why did the budget go to therapy? It had too many issues with spending.",
            "My savings and I have a lot in common: we both keep promising to grow.",
            "Money talks, but mine mostly says goodbye."]) + " Now, shall we look at your real numbers?"
    # ---- fallback: never a dead end -------------------------------------------------------------
    else:
        reply = (f"I'm not sure I understood that, {first_name}, but here's where you stand. {summary()} "
                 "You can also ask me about budgets, goals, categories, tips or finance terms.")
    return reply + ("\n\n💡 " + nudge if len(reply) < 400 and random.random() < 0.5 else "")

@app.route("/chat", methods=["POST"])
@app.route("/api/agent", methods=["POST"])
def chat():
    """Chat endpoint used by the dashboard and available as a JSON API (login required)."""
    user = current_user()
    if not user:
        return jsonify({"reply": "Please log in first.", "mode": "none", "tools_used": []}), 401
    question = (request.get_json(silent=True) or {}).get("message", "")
    return jsonify(pp_agent.run_agent(user, question, db, chat_reply))

@app.route("/agent/report")
def agent_report():
    """Step 8: monthly report as Markdown (default), JSON, or printable HTML."""
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    month = request.args.get("month")
    data = pp_agent.report_data(db, user, month)
    fmt = request.args.get("format", "md")
    name = f"PennyPilot_Report_{data['summary']['month']}"
    if fmt == "json":
        return jsonify(data)
    if fmt == "html":
        return Response(pp_agent.report_html(data), mimetype="text/html")
    return Response(pp_agent.report_markdown(data), mimetype="text/markdown",
                    headers={"Content-Disposition": f"attachment; filename={name}.md"})

@app.route("/agent/forget", methods=["POST"])
def agent_forget():
    """Let the user erase the assistant's memory of their conversation and saved notes."""
    user = current_user()
    if not user:
        return jsonify({"ok": False}), 401
    pp_agent.forget(db, user["id"])
    return jsonify({"ok": True})

@app.route("/transactions/<int:txn_id>/delete", methods=["POST"])
def delete_transaction(txn_id):
    user = current_user()
    if not user: return redirect(url_for("login"))
    with db() as con:
        con.execute("DELETE FROM transactions WHERE id=? AND user_id=?",(txn_id,user["id"]))
    flash("Transaction deleted.", "success")
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
