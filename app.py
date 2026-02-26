from flask import Flask, request
import requests
import re

app = Flask(__name__)

# ─── CONFIG ────────────────────────────────────────────────────────────────────
ACCESS_TOKEN = "EAAMNwqozioQBQwohgwbZAol5AJbj84BcIjZClMLM1bo0vUuMNfVsF6UwxggYRW10UYlK4dy3wZAa1nOzJ3CNlgTyvwVDI5OtoEyf1SCr5OeluU5ot0k4fOqcYFrDuvxrMJ2fmtclLptl4KtsmDkSwG5vZALVgh1ZAygRrfGRqnQ53b6PekZC6hZCsY7WyR4GMuW02RN2jGhAbGGh4sU7ZAoMMG5OrR2OTPx3tu7p3nCRxb7zZBrri79vHHUGoYZCJXrZASqOQ6WtCvzEyxx70KrZA7XWWMyM"
PHONE_NUMBER_ID = "1035622649633259"
VERIFY_TOKEN = "mytoken123"
SALES_NUMBER = "+263718766312"

OFFICE_ADDRESS = "49 Afgate House, Corner 4th and George Silundika"
WEBSITE = "www.royenosolartech.co.zw"
CONTACT_NUMBER = "0774161316"

# ─── SOLAR PACKAGES ────────────────────────────────────────────────────────────
SOLAR_PACKAGES = {
    "1kva": {
        "label": "1KVA Solar Package",
        "price": "$580",
        "components": "1x 440W panel, 100Ah 12.8V lithium battery, 1kVA hybrid inverter",
        "best_for": "lights and device charging",
    },
    "3.5kva": {
        "label": "3.5KVA Solar Package",
        "price": "$1,200",
        "components": "4x 440W panels, 100Ah 25.6V lithium battery, 3.5kVA hybrid inverter",
        "best_for": "lights, fridge, TV, and a small pump",
    },
    "6.2kva": {
        "label": "6.2KVA Solar Package",
        "price": "$1,800",
        "components": "6x 440W panels, 100Ah 51.2V lithium battery, 6.2kVA hybrid inverter",
        "best_for": "multiple appliances",
    },
    "11.2kva": {
        "label": "11.2KVA Solar Package",
        "price": "$3,900",
        "components": "12x 450W panels, 200Ah 51.2V lithium battery, 11.2kVA hybrid inverter",
        "best_for": "heavy usage and businesses",
    },
}

STARLINK_PACKAGES = {
    "mini": {
        "label": "Starlink Mini",
        "hardware": "$300",
        "installation": "$100",
        "monthly_harare": "$60",
        "monthly_outside": "$35",
    },
    "standard": {
        "label": "Starlink Standard",
        "hardware": "$500",
        "installation": "$100",
        "monthly_harare": "$60",
        "monthly_outside": "$35",
    },
}

BOREHOLE_PACKAGES = {
    "harare": {
        "label": "Borehole Drilling — Harare",
        "price": "$800",
        "depth": "40 metres",
    },
    "outside": {
        "label": "Borehole Drilling — Outside Harare",
        "price": "$1,100",
        "depth": "100 metres",
    },
}

# ─── SESSION STORE ─────────────────────────────────────────────────────────────
sessions = {}

def new_session():
    return {
        "greeted": False,
        "service": None,
        "stage": None,
        "quote_step": 0,
        "quote_data": {},
        "selected_package": None,
        "selected_package_details": {},
        "awaiting_confirm": False,
    }

def reset_to_menu(session):
    """Reset conversation state but keep greeted=True."""
    session["service"] = None
    session["stage"] = None
    session["quote_step"] = 0
    session["quote_data"] = {}
    session["selected_package"] = None
    session["selected_package_details"] = {}
    session["awaiting_confirm"] = False

# ─── HELPERS ───────────────────────────────────────────────────────────────────
def contains(msg, *keywords):
    return any(k in msg for k in keywords)

def is_greeting(msg):
    greetings = ["hello", "hi", "hey", "good morning", "good afternoon", "good evening",
                 "howzit", "hie", "ndeipi", "helo", "heya", "sup", "yo"]
    stripped = msg.strip()
    return stripped in greetings or any(stripped.startswith(g + " ") or stripped == g for g in greetings)

def get_solar_package_from_msg(msg):
    for key in SOLAR_PACKAGES:
        if key in msg:
            return key
    m = re.search(r"(\d+\.?\d*)\s*kva", msg)
    if m:
        val = m.group(1)
        for key in SOLAR_PACKAGES:
            if key.startswith(val):
                return key
    return None

def recommend_solar(msg):
    """Recommend based only on what the business doc describes."""
    if contains(msg, "business", "factory", "office", "commercial", "heavy"):
        return "11.2kva"
    if contains(msg, "fridge", "freezer", "tv", "television", "geyser", "pump", "multiple"):
        return "3.5kva"
    if contains(msg, "light", "charging", "phone", "laptop", "small", "basic"):
        return "1kva"
    return None

def infer_borehole_location(address):
    """Infer Harare vs outside from the address — no extra question needed."""
    addr = address.lower()
    harare_suburbs = [
        "harare", "borrowdale", "avondale", "mabelreign", "highfield", "glen view",
        "budiriro", "chitungwiza", "epworth", "marlborough", "kuwadzana", "dzivarasekwa",
        "glen norah", "waterfalls", "mufakose", "msasa", "greendale", "mount pleasant",
        "eastlea", "belgravia", "highlands", "hatfield", "westgate", "dzivaresekwa"
    ]
    for suburb in harare_suburbs:
        if suburb in addr:
            return "harare"
    return "outside"

def menu_text():
    return (
        "We offer:\n"
        "  ☀️ Solar Systems\n"
        "  💧 Borehole Drilling\n"
        "  🌐 Starlink Internet\n"
        "  🌿 Irrigation Solutions\n\n"
        "Which service are you interested in?"
    )

# ─── WEBHOOK ───────────────────────────────────────────────────────────────────
@app.route("/webhook", methods=["GET"])
def verify():
    if request.args.get("hub.verify_token") == VERIFY_TOKEN:
        return request.args.get("hub.challenge")
    return "error", 403

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json
    try:
        value = data["entry"][0]["changes"][0]["value"]
        if "messages" not in value:
            return "ok", 200
        msg_obj = value["messages"][0]
        sender = msg_obj["from"]

        if msg_obj["type"] == "text":
            message = msg_obj["text"]["body"].strip()
        elif msg_obj["type"] == "interactive":
            interactive = msg_obj["interactive"]
            if interactive["type"] == "button_reply":
                message = interactive["button_reply"]["title"]
            elif interactive["type"] == "list_reply":
                message = interactive["list_reply"]["title"]
            else:
                message = "hello"
        else:
            message = "hello"

        if sender not in sessions:
            sessions[sender] = new_session()

        reply = generate_reply(sender, message)
        send_message(sender, reply)

    except Exception as e:
        print(f"Webhook error: {e}")

    return "ok", 200

# ─── MAIN LOGIC ────────────────────────────────────────────────────────────────
def generate_reply(sender, message):
    session = sessions[sender]
    msg = message.lower().strip()

    yes = msg in ["yes", "y", "yeah", "yep", "sure", "ok", "okay", "yea", "please", "proceed", "go ahead"]
    no  = msg in ["no", "n", "nope", "nah", "not really", "no thanks", "cancel"]

    # ── VERY FIRST MESSAGE ────────────────────────────────────────────────────
    if not session["greeted"]:
        session["greeted"] = True
        return (
            "Welcome to Royeno SolarTech, the leading provider of solar systems, "
            "borehole services, Starlink, and irrigation solutions.\n\n"
            + menu_text()
        )

    # ── GREETING MID-CONVERSATION → BACK TO MENU ─────────────────────────────
    if is_greeting(msg):
        reset_to_menu(session)
        return "Hello! 👋\n\n" + menu_text()

    # ── ACTIVE QUOTE FLOW — takes priority ───────────────────────────────────
    if session["stage"] == "quote":
        return handle_quote_flow(sender, message, session)

    # ── AWAITING YES/NO ───────────────────────────────────────────────────────
    if session["awaiting_confirm"]:
        if yes:
            session["awaiting_confirm"] = False
            session["stage"] = "quote"
            session["quote_step"] = 1
            session["quote_data"] = {}
            return "Perfect! Let's get your quotation started.\n\nPlease provide your *full name*."
        elif no:
            reset_to_menu(session)
            return "No problem.\n\n" + menu_text()
        else:
            return "Please reply *Yes* to proceed with a quotation or *No* to go back to the menu."

    # ── PAYMENT ───────────────────────────────────────────────────────────────
    if contains(msg, "payment", "installment", "instalment", "deposit", "finance", "layby", "lay-by"):
        return (
            "We offer flexible payment arrangements to suit your budget. "
            "Our sales team will walk you through the options during your consultation.\n\n"
            "Would you like to request a quotation? (Yes/No)"
        )

    # ── CONTACT / OFFICE ─────────────────────────────────────────────────────
    if contains(msg, "contact", "address", "office", "where are you", "find you", "visit", "locate"):
        return (
            f"📍 *Office:* {OFFICE_ADDRESS}\n"
            f"🌐 *Website:* {WEBSITE}\n"
            f"📞 *Phone:* {CONTACT_NUMBER}\n\n"
            "Would you like a quotation for any of our services?"
        )

    # ── SOLAR ─────────────────────────────────────────────────────────────────
    if contains(msg, "solar", "panel", "inverter", "battery", "power", "electricity",
                "load shedding", "zesa", "eskom", "off grid", "off-grid", "backup power", "energy"):
        session["service"] = "solar"
        pkg_key = get_solar_package_from_msg(msg)
        if pkg_key:
            return present_solar_package(session, pkg_key)
        rec = recommend_solar(msg)
        if rec:
            return present_solar_package(session, rec)
        text = "Here are our solar packages — *all prices include full professional installation:*\n\n"
        for pkg in SOLAR_PACKAGES.values():
            text += f"*{pkg['label']}* — {pkg['price']}\n📦 {pkg['components']}\n✅ Best for: {pkg['best_for']}\n\n"
        text += "Which package interests you, or describe your needs and I'll recommend the right one."
        return text

    # Bare package name after solar context set
    pkg_key = get_solar_package_from_msg(msg)
    if pkg_key and session["service"] == "solar":
        return present_solar_package(session, pkg_key)

    # ── STARLINK ──────────────────────────────────────────────────────────────
    if contains(msg, "starlink", "internet", "wifi", "wi-fi", "satellite", "fibre", "fiber", "broadband"):
        session["service"] = "starlink"
        if contains(msg, "mini"):
            return present_starlink_package(session, "mini")
        if contains(msg, "standard"):
            return present_starlink_package(session, "standard")
        return (
            "Here are our *Starlink Internet* packages:\n\n"
            "📡 *Starlink Mini* — $300 hardware + $100 installation\n"
            "📡 *Starlink Standard* — $500 hardware + $100 installation\n"
            "📅 Monthly: Harare $60 | Outside Harare $35\n\n"
            "Which package are you interested in — *Mini* or *Standard*?"
        )

    if session["service"] == "starlink":
        if contains(msg, "mini"):
            return present_starlink_package(session, "mini")
        if contains(msg, "standard"):
            return present_starlink_package(session, "standard")

    # ── BOREHOLE ─────────────────────────────────────────────────────────────
    if contains(msg, "borehole", "drill", "drilling", "well", "reticulation", "sinking"):
        session["service"] = "borehole"
        session["selected_package"] = "Borehole Drilling"
        session["selected_package_details"] = {}
        session["awaiting_confirm"] = True
        return (
            "Here are our *Borehole Drilling* packages:\n\n"
            "📍 *Harare* — 40 metres for *$800*\n"
            "📍 *Outside Harare* — 100 metres for *$1,100*\n\n"
            "Services include site siting, pump installation, water reticulation & irrigation.\n\n"
            "Would you like to request a quotation? (Yes/No)"
        )

    # ── IRRIGATION ────────────────────────────────────────────────────────────
    if contains(msg, "irrigation", "drip", "sprinkler", "garden", "crop", "field", "watering", "farm"):
        session["service"] = "irrigation"
        session["selected_package"] = "Irrigation Solution"
        session["selected_package_details"] = {"label": "Irrigation Solution", "price": "Custom"}
        session["awaiting_confirm"] = True
        return (
            "We design and install professional irrigation systems including drip irrigation, "
            "sprinkler systems, and full water reticulation. Pricing is customised to your project.\n\n"
            "Would you like us to prepare a quotation? (Yes/No)"
        )

    # ── COMMERCIAL ────────────────────────────────────────────────────────────
    if contains(msg, "commercial", "factory", "industry", "large scale", "big project", "estate"):
        session["service"] = "commercial"
        session["selected_package"] = "Commercial / Custom Project"
        session["selected_package_details"] = {"label": "Commercial / Custom Project", "price": "Custom Quote"}
        session["awaiting_confirm"] = True
        return (
            "We handle large-scale commercial solar, borehole, and irrigation projects across Zimbabwe. "
            "A specialist will be assigned to your project.\n\n"
            "Would you like a specialist to contact you? (Yes/No)"
        )

    # ── PRICING ───────────────────────────────────────────────────────────────
    if contains(msg, "price", "cost", "how much", "charges", "rate", "pricing", "affordable", "cheap", "quote"):
        return (
            "Here's a summary of our pricing:\n\n"
            "☀️ *Solar Systems (installation included):*\n"
            "  • 1KVA — $580\n"
            "  • 3.5KVA — $1,200\n"
            "  • 6.2KVA — $1,800\n"
            "  • 11.2KVA — $3,900\n\n"
            "🌐 *Starlink Internet:*\n"
            "  • Mini — $300 | Standard — $500 | Installation — $100\n"
            "  • Monthly: Harare $60 | Outside Harare $35\n\n"
            "💧 *Borehole Drilling:*\n"
            "  • Harare (40m) — $800\n"
            "  • Outside Harare (100m) — $1,100\n\n"
            "Which service would you like a quotation for?"
        )

    # ── THANKS / BYE ─────────────────────────────────────────────────────────
    if contains(msg, "thank", "thanks", "great", "awesome", "perfect", "appreciate"):
        return "You're most welcome! 😊 Is there anything else we can help you with?"

    if contains(msg, "bye", "goodbye", "later", "talk soon", "see you"):
        return "Thank you for reaching out to Royeno SolarTech! Have a great day! 👋"

    # ── FALLBACK ─────────────────────────────────────────────────────────────
    return "We'd love to help.\n\n" + menu_text()


# ─── PACKAGE PRESENTERS ────────────────────────────────────────────────────────
def present_solar_package(session, pkg_key):
    pkg = SOLAR_PACKAGES[pkg_key]
    session["service"] = "solar"
    session["selected_package"] = pkg["label"]
    session["selected_package_details"] = pkg
    session["awaiting_confirm"] = True
    return (
        f"*{pkg['label']}*\n\n"
        f"💰 *Price:* {pkg['price']} _(full professional installation & accessories included)_\n"
        f"📦 *Components:* {pkg['components']}\n"
        f"✅ *Best for:* {pkg['best_for']}\n\n"
        "Would you like a quotation for this package? (Yes/No)"
    )

def present_starlink_package(session, pkg_key):
    pkg = STARLINK_PACKAGES[pkg_key]
    session["selected_package"] = pkg["label"]
    session["selected_package_details"] = pkg
    session["awaiting_confirm"] = True
    return (
        f"*{pkg['label']}*\n\n"
        f"📡 *Hardware:* {pkg['hardware']}\n"
        f"🔧 *Installation:* {pkg['installation']}\n"
        f"📅 *Monthly (Harare):* {pkg['monthly_harare']}\n"
        f"📅 *Monthly (Outside Harare):* {pkg['monthly_outside']}\n\n"
        "Would you like a quotation for this package? (Yes/No)"
    )


# ─── QUOTE FLOW ────────────────────────────────────────────────────────────────
# Collects ONLY what the business doc specifies:
# full name → contact number → installation location → preferred date
def handle_quote_flow(sender, message, session):
    step = session["quote_step"]
    d = session["quote_data"]

    if step == 1:
        if len(message.strip()) < 2:
            return "Please provide your *full name* to continue."
        d["name"] = message.strip()
        session["quote_step"] = 2
        return "Thank you! 📞 Please provide your *contact number*."

    if step == 2:
        digits = re.sub(r"\D", "", message)
        if len(digits) < 7:
            return "Please provide a valid *contact number*."
        d["contact"] = message.strip()
        session["quote_step"] = 3
        return "📍 What is the *installation location*? (suburb and city or town)"

    if step == 3:
        if len(message.strip()) < 2:
            return "Please provide the *installation location*."
        d["location"] = message.strip()

        # Auto-set borehole package from address — no extra question needed
        if session["service"] == "borehole":
            loc_type = infer_borehole_location(d["location"])
            pkg = BOREHOLE_PACKAGES[loc_type]
            session["selected_package"] = pkg["label"]
            session["selected_package_details"] = pkg

        session["quote_step"] = 4
        return "📅 What is your *preferred installation date*?"

    if step == 4:
        if len(message.strip()) < 2:
            return "Please provide a *preferred installation date*."
        d["date"] = message.strip()

        forward_lead(
            d,
            session.get("selected_package", "General Enquiry"),
            session.get("selected_package_details", {}),
            session.get("service", "general"),
        )

        reset_to_menu(session)
        return (
            "✅ *Quotation request received!*\n\n"
            "Our team will contact you shortly to confirm and provide your full quotation.\n\n"
            f"📍 *Office:* {OFFICE_ADDRESS}\n"
            f"🌐 *Website:* {WEBSITE}\n"
            f"📞 *Direct line:* {CONTACT_NUMBER}\n\n"
            "Is there anything else we can assist you with?"
        )

    return "Something went wrong. Please provide your *full name* to restart."


# ─── FORWARD LEAD ──────────────────────────────────────────────────────────────
def forward_lead(data, package_name, package_details, service):
    pkg_block = ""
    if package_details:
        if "components" in package_details:  # Solar
            pkg_block = (
                f"  Price:       {package_details.get('price')} (incl. installation)\n"
                f"  Components:  {package_details.get('components')}\n"
                f"  Best For:    {package_details.get('best_for')}\n"
            )
        elif "hardware" in package_details:  # Starlink
            pkg_block = (
                f"  Hardware:    {package_details.get('hardware')}\n"
                f"  Installation:{package_details.get('installation')}\n"
                f"  Monthly (Harare):  {package_details.get('monthly_harare')}\n"
                f"  Monthly (Outside): {package_details.get('monthly_outside')}\n"
            )
        elif "depth" in package_details:  # Borehole
            pkg_block = (
                f"  Price:       {package_details.get('price')} for {package_details.get('depth')}\n"
            )
        elif "price" in package_details:  # Irrigation / Commercial
            pkg_block = f"  Price:       {package_details.get('price')}\n"

    message = (
        "🔆 NEW QUOTATION REQUEST — Royeno SolarTech\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 SERVICE:   {package_name}\n"
        f"{pkg_block}"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "👤 CUSTOMER\n"
        f"  Name:      {data.get('name', 'N/A')}\n"
        f"  Contact:   {data.get('contact', 'N/A')}\n"
        f"  Location:  {data.get('location', 'N/A')}\n"
        f"  Date:      {data.get('date', 'N/A')}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )
    send_message(SALES_NUMBER, message)


# ─── SEND MESSAGE ──────────────────────────────────────────────────────────────
def send_message(to, message):
    if len(message) > 4096:
        message = message[:4090] + "..."
    url = f"https://graph.facebook.com/v18.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message},
    }
    r = requests.post(url, headers=headers, json=payload)
    if not r.ok:
        print(f"WhatsApp send error: {r.status_code} {r.text}")
    return r


# ─── RUN ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(port=5000, debug=False)