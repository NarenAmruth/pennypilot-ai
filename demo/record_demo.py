import subprocess, time, os, sys
from datetime import date
from playwright.sync_api import sync_playwright

PORT = 5057
BASE = f"http://127.0.0.1:{PORT}"
SHOTS = "/home/claude/deliver/screens"
env = {k: v for k, v in os.environ.items() if k not in ("GROQ_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER")}
server = subprocess.Popen(
    [sys.executable, "-c", "import app; app.init_db(); app.app.run(port=%d, debug=False)" % PORT],
    cwd="/home/claude/demo_run", env=env,
    stdout=open("/home/claude/rec/server.log", "w"), stderr=subprocess.STDOUT)
time.sleep(2.5)

# Offline stand-in for Chart.js (the CDN is unreachable in this sandbox): draws the same doughnut.
SHIM = """
window.Chart = function(canvas, cfg){
  const c = canvas.getContext('2d'); canvas.width = 420; canvas.height = 220;
  const vals = cfg.data.datasets[0].data, labels = cfg.data.labels, tot = vals.reduce((a,b)=>a+b,0);
  const cols = ['#176b4b','#e2a23b','#3b82c4','#c4503b','#7b5ea7','#2aa198','#999'];
  let a0 = -Math.PI/2; const cx = 110, cy = 110, R = 95, r = 58;
  vals.forEach((v,i)=>{ const a1 = a0 + v/tot*2*Math.PI; c.beginPath(); c.arc(cx,cy,R,a0,a1); c.arc(cx,cy,r,a1,a0,true); c.closePath(); c.fillStyle = cols[i%cols.length]; c.fill(); a0 = a1; });
  c.font = '13px sans-serif'; labels.forEach((l,i)=>{ c.fillStyle = cols[i%cols.length]; c.fillRect(250, 40+i*24, 12, 12); c.fillStyle = '#555'; c.fillText(l + ' ' + Math.round(vals[i]/tot*100) + '%', 270, 51+i*24); });
};
"""
INIT = """
(function(){
  function cur(){
    if(document.getElementById('__cur')) return;
    var c=document.createElement('div'); c.id='__cur';
    c.innerHTML='<svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.6-7.9L21 10.5z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    var p=JSON.parse(localStorage.getItem('__pos')||'[40,40]');
    c.style.cssText='position:fixed;left:'+p[0]+'px;top:'+p[1]+'px;z-index:100000;pointer-events:none;margin:-3px 0 0 -3px;filter:drop-shadow(0 2px 3px rgba(0,0,0,.4))';
    document.body.appendChild(c);
  }
  document.addEventListener('DOMContentLoaded', cur);
  document.addEventListener('mousemove', function(e){ cur(); var c=document.getElementById('__cur'); c.style.left=e.clientX+'px'; c.style.top=e.clientY+'px'; localStorage.setItem('__pos', JSON.stringify([e.clientX,e.clientY])); }, true);
  document.addEventListener('mousedown', function(e){
    var r=document.createElement('div');
    r.style.cssText='position:fixed;left:'+(e.clientX-18)+'px;top:'+(e.clientY-18)+'px;width:36px;height:36px;border-radius:50%;border:3px solid #e2a23b;z-index:99999;pointer-events:none;transition:transform .45s ease-out,opacity .45s ease-out';
    document.body.appendChild(r); requestAnimationFrame(function(){ r.style.transform='scale(1.9)'; r.style.opacity='0'; }); setTimeout(function(){ r.remove(); },500);
  }, true);
  function draw(){
    var t = localStorage.getItem('__cap'); var old = document.getElementById('__cap'); if(old) old.remove();
    if(!t) return;
    var d = document.createElement('div'); d.id='__cap'; d.textContent = t;
    d.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);max-width:82%;background:rgba(15,23,20,.92);color:#fff;font:600 19px/1.35 system-ui,sans-serif;padding:12px 20px;border-radius:10px;z-index:99999;text-align:center;box-shadow:0 6px 24px rgba(0,0,0,.35)';
    document.body.appendChild(d);
  }
  document.addEventListener('DOMContentLoaded', draw);
  window.__drawCap = draw;
})();
"""


def card(page, title, sub):
    page.set_content(f"""<body style="margin:0;height:100vh;display:grid;place-items:center;background:#0f1714;color:#fff;font-family:system-ui,sans-serif;text-align:center">
    <div><div style="font-size:54px;font-weight:800;letter-spacing:-1px">{title}</div>
    <div style="margin-top:18px;font-size:22px;color:#9fb8ad;max-width:900px;line-height:1.5">{sub}</div></div></body>""")


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 720}, record_video_dir="/home/claude/rec",
                        record_video_size={"width": 1280, "height": 720})
    ctx.add_init_script(INIT)
    ctx.route("**/cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="application/javascript", body=SHIM))
    ctx.route("**/raw.githubusercontent.com/**", lambda r: r.abort())
    page = ctx.new_page()
    page.on("dialog", lambda d: d.accept())


    def ev(js):
        for _ in range(8):
            try:
                page.wait_for_load_state('load')
                return page.evaluate(js)
            except Exception:
                time.sleep(0.5)

    def cap(text, wait=3.2):
        time.sleep(min(wait, 3.0) * 0.55)

    def shot(name):
        page.wait_for_load_state("domcontentloaded")
        page.screenshot(path=f"{SHOTS}/{name}.png")

    def typ(sel, text, delay=55):
        page.click(sel)
        page.type(sel, text, delay=delay)


    import random
    random.seed(7)

    def move_to(sel):
        loc = page.locator(sel).first
        try:
            loc.scroll_into_view_if_needed(timeout=6000)
        except Exception:
            page.screenshot(path='/home/claude/rec/fail.png'); print('FAIL URL', page.url, flush=True); raise
        time.sleep(0.25)
        box = loc.bounding_box()
        x = box["x"] + box["width"] * random.uniform(0.35, 0.65)
        y = box["y"] + box["height"] * random.uniform(0.35, 0.65)
        page.mouse.move(x, y, steps=random.randint(22, 34))
        time.sleep(random.uniform(0.2, 0.45))

    def hclick(sel):
        move_to(sel)
        page.mouse.down(); time.sleep(0.08); page.mouse.up()
        time.sleep(random.uniform(0.6, 0.9))
        page.wait_for_load_state("domcontentloaded")

    def htype(sel, text, typo=None):
        hclick(sel)
        for i, ch in enumerate(text):
            if typo and i == typo[0]:
                page.keyboard.type(typo[1]); time.sleep(0.35)
                page.keyboard.press("Backspace"); time.sleep(0.25)
            page.keyboard.type(ch)
            time.sleep(random.uniform(0.05, 0.17) + (0.25 if ch in " ," and random.random() < 0.3 else 0))
        time.sleep(random.uniform(0.3, 0.6))

    def hselect(sel, value):
        move_to(sel)
        page.select_option(sel, value)
        time.sleep(random.uniform(0.4, 0.7))

    # title card (needs a real origin for localStorage later, so load the site afterwards)

    page.goto(BASE)
    cap("This is PennyPilot. One clear message and one button to get started.")
    shot("01_landing")

    page.goto(BASE + "/register")
    cap("Signing up takes three fields. Behind the scenes the password is hashed before it is stored.", 2.2)
    htype("input[name=name]", "Asha Rao", typo=(3, "s"))
    htype("input[name=email]", "asha@example.com")
    htype("input[name=password]", "secret123")
    shot("02_register")
    hclick("button[type=submit]")
    page.wait_for_load_state()
    cap("Fresh account, so the dashboard is empty and tells me what to do first.", 3.5)
    shot("03_dashboard_empty")

    F = "form[action='/transactions/add']"

    def add(kind, cat, amt, note):
        hselect(f"{F} select[name=kind]", kind)
        hselect(f"{F} select[name=category]", cat)
        htype(f"{F} input[name=amount]", str(amt))
        htype(f"{F} input[name=note]", note)
        hclick(f"{F} button[type=submit]")
        page.wait_for_load_state()

    cap("Let's add some income first: a ₹40,000 stipend.", 1.2)
    add("income", "Salary", 40000, "Stipend")
    cap("A banner confirms it saved, so I'm never left guessing.", 2.4)
    shot("04_income_added")
    cap("Now three expenses: food, shopping and transport.", 1.2)
    add("expense", "Food", 5000, "Canteen and groceries")
    add("expense", "Shopping", 3000, "Clothes")
    add("expense", "Transport", 2000, "Metro pass")
    cap("The cards, chart and table all update straight away.", 3.2)
    shot("05_expenses_added")

    cap("Next, a ₹6,000 monthly budget for Food.", 1.2)
    htype("form[action='/budgets/add'] input[name=category]", "Food")
    htype("form[action='/budgets/add'] input[name=monthly_limit]", "6000")
    hclick("form[action='/budgets/add'] button[type=submit]")
    page.wait_for_load_state()
    ev("window.scrollTo(0, document.body.scrollHeight*0.45)")
    cap("Food is already at 83% of the limit, so the bar warns me early.", 3.2)
    shot("06_budget")

    cap("And a savings goal: a ₹60,000 laptop, with ₹5,000 put aside.", 1.2)
    htype("form[action='/goals/add'] input[name=title]", "Laptop")
    htype("form[action='/goals/add'] input[name=target]", "60000")
    hclick("form[action='/goals/add'] button")
    page.wait_for_load_state()
    htype("form.inline-form input[name=amount]", "5000")
    hclick("form.inline-form button")
    page.wait_for_load_state()
    ev("window.scrollTo(0, document.body.scrollHeight)")
    cap("Progress is visible at a glance.", 3.0)
    shot("07_goal")

    def ask(q, wait=2.6):
        htype("#chatInput", q)
        page.keyboard.press("Enter")
        time.sleep(wait + 0.8)
        ev("document.getElementById('chatLog').scrollTop = 99999")

    ev("document.querySelector('.assistant').scrollIntoView({block:'start'})")
    cap("Now the assistant. The badge says basic mode, because I haven't set an AI key for this demo.", 3.0)
    ask("How much did I spend this month?")
    cap("It answers from my own numbers, nobody else's.", 2.0)
    shot("08_chat_spend")
    ask("Am I over budget?")
    cap("It also spots that Food is close to its limit.", 2.0)
    ask("Can I afford ₹2000?")
    cap("I can ask whether I can afford something.", 2.0)
    ask("What is the 50/30/20 rule?")
    cap("It explains general money ideas too, without giving investment advice.", 2.4)
    shot("09_chat_faq")
    ask("Should I buy a particular stock?")
    cap("Asking for stock tips: basic mode doesn't give any, it just shows where I stand.", 3.4)
    shot("10_chat_safety")

    page.goto(BASE + "/agent/report?format=html")
    cap("Here's the printable monthly report. It also comes as Markdown or JSON.", 3.5)
    shot("11_report")
    page.goto(BASE + "/agent/report?format=json")
    cap("Same data as JSON, for other programs to read.", 3.0)

    page.goto(BASE + "/dashboard")
    hclick("summary:has-text('Appearance')")
    cap("People can change colours and fonts, so the user stays in control.", 3.5)
    shot("12_appearance")
    hclick("#close-appearance")

    page.set_viewport_size({"width": 390, "height": 720})
    page.goto(BASE + "/dashboard")
    cap("And it adapts to a phone-sized screen.", 3.5)
    shot("13_mobile")
    page.set_viewport_size({"width": 1280, "height": 720})

    page.goto(BASE + "/logout")
    page.goto(BASE + "/dashboard")
    cap("Finally, logged out, the dashboard sends me back to the login page.", 3.0)
    
    time.sleep(1.5)
    vid = page.video.path()
    ctx.close()
    b.close()
    print(vid)
server.terminate()
