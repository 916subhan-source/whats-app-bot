import os
import re
import json
import random
import tempfile
import asyncio
from typing import Optional
import httpx
from datetime import datetime
from dotenv import load_dotenv
from menu import RESTAURANT_INFO, MENU, PIZZA_SIZES, PIZZA_CRUSTS

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(dotenv_path=ENV_PATH, override=True)

# ─────────────────────────────────────────────
# ⚡ High-Speed Local & Resilient Store (Replaces unreliable external KV)
# ─────────────────────────────────────────────
_kv_file = os.path.join(tempfile.gettempdir(), "cherry_peri_kv.json")
_mem_store = {}

def _load_disk_store():
    global _mem_store
    try:
        if os.path.exists(_kv_file):
            with open(_kv_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    _mem_store.update(data)
    except Exception:
        pass

def _save_disk_store():
    try:
        with open(_kv_file, "w", encoding="utf-8") as f:
            json.dump(_mem_store, f)
    except Exception:
        pass

_load_disk_store()

_http_client: Optional[httpx.AsyncClient] = None

def get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            timeout=3.0,
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=50)
        )
    return _http_client

async def get_kv(key: str, default=None):
    if key in _mem_store:
        return _mem_store[key]
    _load_disk_store()
    return _mem_store.get(key, default)

async def set_kv(key: str, val):
    _mem_store[key] = val
    _save_disk_store()

# In-memory caches for 0ms ultra-low latency
conversation_history = {}
welcomed_users = set()

async def get_history(phone_number: str) -> list:
    import time
    raw = await get_kv(f"hist_{phone_number}", default=[])
    if isinstance(raw, dict):
        updated_at = raw.get("updated_at", 0)
        if updated_at and (time.time() - updated_at > 1800):
            await set_kv(f"hist_{phone_number}", {"updated_at": time.time(), "messages": []})
            return []
        return list(raw.get("messages", []))
    return list(raw) if isinstance(raw, list) else []

async def save_history(phone_number: str, history: list):
    import time
    trimmed = list(history[-12:])
    await set_kv(f"hist_{phone_number}", {"updated_at": time.time(), "messages": trimmed})

async def get_cart(phone_number: str) -> dict:
    import time
    now = time.time()
    cart = await get_kv(f"cart_{phone_number}")
    if not cart or not isinstance(cart, dict):
        cart = {"items": [], "address": None, "awaiting_address": False, "updated_at": now}
        await set_kv(f"cart_{phone_number}", cart)
        return cart

    # Auto-expire abandoned carts after 30 minutes of inactivity
    updated_at = cart.get("updated_at", 0) or 0
    if cart.get("items") and (now - updated_at > 1800):
        print(f"[CART EXPIRED] Expired stale cart for {phone_number} (>30m inactive).")
        cart = {"items": [], "address": None, "awaiting_address": False, "updated_at": now}
        await set_kv(f"cart_{phone_number}", cart)

    return cart

async def save_cart(phone_number: str, cart: dict):
    import time
    cart["updated_at"] = time.time()
    await set_kv(f"cart_{phone_number}", cart)

async def is_customer_welcomed(phone_number: str) -> bool:
    if phone_number in welcomed_users:
        return True
    is_welcomed = await get_kv(f"welcomed_{phone_number}")
    if is_welcomed:
        welcomed_users.add(phone_number)
        return True
    return False

async def mark_customer_welcomed(phone_number: str):
    welcomed_users.add(phone_number)
    await set_kv(f"welcomed_{phone_number}", True)

def get_all_items_map():
    all_items = {}
    for cat in MENU.values():
        for item in cat["items"]:
            all_items[item["id"]] = item
    return all_items

def format_phone_number(raw_phone: str) -> str:
    clean = re.sub(r"[^\d]", "", raw_phone)
    if clean.startswith("92") and len(clean) == 12:
        return f"0{clean[2:5]}-{clean[5:]}"
    elif clean.startswith("0") and len(clean) == 11:
        return f"{clean[:4]}-{clean[4:]}"
    elif clean.startswith("92") and len(clean) > 8:
        return f"0{clean[2:]}"
    return f"+{clean}" if clean else "Customer"

# Compact, ultra-fast Menu knowledge base for low latency
menu_lines = []
for cat in MENU.values():
    menu_lines.append(f"[{cat['name']}]")
    for item in cat["items"]:
        if "prices" in item:
            pr_parts = [f"{sz.title()}: Rs.{p}" for sz, p in item["prices"].items()]
            menu_lines.append(f"• {item['name']} ({', '.join(pr_parts)})")
        else:
            menu_lines.append(f"• {item['name']} — Rs.{item.get('price', 0)}")
menu_knowledge_base = "\n".join(menu_lines)

# ─────────────────────────────────────────────
# 🍔 Numbered Burgers Catalog (1 to 12)
# ─────────────────────────────────────────────
NUMBERED_BURGERS = {
    1: {"id": "b_anda_shami", "name": "Anda Shami Burger", "price": 200, "special_price": 150, "has_types": True, "desc": "Rs. 200 (Regular), Rs. 150 (Special)"},
    2: {"id": "b_double_anda", "name": "Double Anda Burger", "price": 270, "special_price": 220, "has_types": True, "desc": "Rs. 270 (Regular), Rs. 220 (Special)"},
    3: {"id": "b_chicken", "name": "Chicken Burger", "price": 270, "special_price": 220, "has_types": True, "desc": "Rs. 270 (Regular), Rs. 220 (Special)"},
    4: {"id": "b_chicken_anda", "name": "Chicken Anda Burger", "price": 320, "special_price": 260, "has_types": True, "desc": "Rs. 320 (Regular), Rs. 260 (Special)"},
    5: {"id": "b_chicken_omelette", "name": "Chicken Omelette Burger", "price": 260, "special_price": 260, "has_types": False, "desc": "Rs. 260"},
    6: {"id": "b_zinger", "name": "Zinger Burger", "price": 350, "special_price": 270, "has_types": True, "desc": "Rs. 350 (Regular), Rs. 270 (Special)"},
    7: {"id": "b_double_decker", "name": "Double Decker Zinger Burger", "price": 500, "special_price": 450, "has_types": True, "desc": "Rs. 500 (Regular), Rs. 450 (Special)"},
    8: {"id": "b_jaddah_special", "name": "Jaddah Special Zinger Burger", "price": 500, "special_price": 500, "has_types": False, "desc": "Rs. 500"},
    9: {"id": "b_sadah_band", "name": "Sadah Band Zinger Burger", "price": 350, "special_price": 300, "has_types": True, "desc": "Rs. 350 (Regular), Rs. 300 (Special)"},
    10: {"id": "b_pizza_burger", "name": "Pizza Burger", "price": 400, "special_price": 350, "has_types": True, "desc": "Rs. 400 (Regular), Rs. 350 (Special)"},
    11: {"id": "b_patty", "name": "Patty Burger", "price": 250, "special_price": 200, "has_types": True, "desc": "Rs. 250 (Regular), Rs. 200 (Special)"},
    12: {"id": "b_chapli", "name": "Chapli Burger", "price": 250, "special_price": 200, "has_types": True, "desc": "Rs. 250 (Regular), Rs. 200 (Special)"},
}

BURGER_MENU_TEXT = (
    "Aapko kaunsa burger chahiye? Humare paas yeh options dastiyab hain: 🍔\n\n"
    "1️⃣ Anda Shami Burger — Rs. 200 (Regular), Rs. 150 (Special)\n"
    "2️⃣ Double Anda Burger — Rs. 270 (Regular), Rs. 220 (Special)\n"
    "3️⃣ Chicken Burger — Rs. 270 (Regular), Rs. 220 (Special)\n"
    "4️⃣ Chicken Anda Burger — Rs. 320 (Regular), Rs. 260 (Special)\n"
    "5️⃣ Chicken Omelette Burger — Rs. 260\n"
    "6️⃣ Zinger Burger — Rs. 350 (Regular), Rs. 270 (Special)\n"
    "7️⃣ Double Decker Zinger Burger — Rs. 500 (Regular), Rs. 450 (Special)\n"
    "8️⃣ Jaddah Special Zinger Burger — Rs. 500\n"
    "9️⃣ Sadah Band Zinger Burger — Rs. 350 (Regular), Rs. 300 (Special)\n"
    "🔟 Pizza Burger — Rs. 400 (Regular), Rs. 350 (Special)\n"
    "1️⃣1️⃣ Patty Burger — Rs. 250 (Regular), Rs. 200 (Special)\n"
    "1️⃣2️⃣ Chapli Burger — Rs. 250 (Regular), Rs. 200 (Special)\n\n"
    "Aap kaunsa burger aur kis type ka order karna chahenge? 😊"
)

# ─────────────────────────────────────────────
# 🌯 Numbered Shawarmas Catalog (1 to 10)
# ─────────────────────────────────────────────
NUMBERED_SHAWARMAS = {
    1: {"id": "sh_chicken", "name": "Chicken Shawarma", "price": 200, "special_price": 150, "has_types": True, "desc": "Rs. 200 (Regular), Rs. 150 (Special)"},
    2: {"id": "sh_zinger", "name": "Zinger Shawarma", "price": 300, "special_price": 220, "has_types": True, "desc": "Rs. 300 (Regular), Rs. 220 (Special)"},
    3: {"id": "sh_single_kabab", "name": "Single Kabab Shawarma", "price": 190, "special_price": 140, "has_types": True, "desc": "Rs. 190 (Regular), Rs. 140 (Special)"},
    4: {"id": "sh_double_kabab", "name": "Double Kabab Shawarma", "price": 250, "special_price": 260, "has_types": True, "desc": "Rs. 250 (Regular), Rs. 260 (Special)"},
    5: {"id": "sh_kabab_chicken", "name": "Kabab Chicken Shawarma", "price": 250, "special_price": 200, "has_types": True, "desc": "Rs. 250 (Regular), Rs. 200 (Special)"},
    6: {"id": "sh_tikka", "name": "Tikka Shawarma", "price": 300, "special_price": 250, "has_types": True, "desc": "Rs. 300 (Regular), Rs. 250 (Special)"},
    7: {"id": "sh_malai_boti", "name": "Malai Boti Shawarma", "price": 300, "special_price": 250, "has_types": True, "desc": "Rs. 300 (Regular), Rs. 250 (Special)"},
    8: {"id": "sh_chicken_platter", "name": "Chicken Platter Shawarma", "price": 400, "special_price": 400, "has_types": False, "desc": "Rs. 400"},
    9: {"id": "sh_zinger_platter", "name": "Zinger Platter Shawarma", "price": 450, "special_price": 450, "has_types": False, "desc": "Rs. 450"},
    10: {"id": "sh_crunchy", "name": "Crunchy Shawarma", "price": 150, "special_price": 150, "has_types": False, "desc": "Rs. 150"},
}

SHAWARMA_MENU_TEXT = (
    "Aapko kaunsa shawarma chahiye? Humare paas yeh options dastiyab hain: 🌯\n\n"
    "1️⃣ Chicken Shawarma — Rs. 200 (Regular), Rs. 150 (Special)\n"
    "2️⃣ Zinger Shawarma — Rs. 300 (Regular), Rs. 220 (Special)\n"
    "3️⃣ Single Kabab Shawarma — Rs. 190 (Regular), Rs. 140 (Special)\n"
    "4️⃣ Double Kabab Shawarma — Rs. 250 (Regular), Rs. 260 (Special)\n"
    "5️⃣ Kabab Chicken Shawarma — Rs. 250 (Regular), Rs. 200 (Special)\n"
    "6️⃣ Tikka Shawarma — Rs. 300 (Regular), Rs. 250 (Special)\n"
    "7️⃣ Malai Boti Shawarma — Rs. 300 (Regular), Rs. 250 (Special)\n"
    "8️⃣ Chicken Platter Shawarma — Rs. 400\n"
    "9️⃣ Zinger Platter Shawarma — Rs. 450\n"
    "🔟 Crunchy Shawarma — Rs. 150\n\n"
    "Aap kaunsa shawarma aur kis type ka order karna chahenge? 😊"
)

# ─────────────────────────────────────────────
# 🍕 Numbered Pizzas Catalog (1 to 6)
# ─────────────────────────────────────────────
NUMBERED_PIZZAS = {
    1: {"id": "p_tikka", "name": "Chicken Tikka Pizza (Medium)", "price": 750, "desc": "Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)"},
    2: {"id": "p_fajita", "name": "Chicken Fajita Pizza (Medium)", "price": 750, "desc": "Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)"},
    3: {"id": "sp_malaiboti", "name": "Malai Boti Special Pizza (Medium)", "price": 950, "desc": "Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)"},
    4: {"id": "p_tandoori", "name": "Tandoori Pizza (Medium)", "price": 750, "desc": "Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)"},
    5: {"id": "p_hotnspicy", "name": "Hot N Spicy Pizza (Medium)", "price": 750, "desc": "Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)"},
    6: {"id": "sp_bihari", "name": "Bihari Kabab Special Pizza (Medium)", "price": 950, "desc": "Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)"},
}

PIZZA_MENU_TEXT = (
    "Aapko kaunsa pizza flavor aur kis size mein chahiye? Humare paas yeh options dastiyab hain: 🍕\n\n"
    "1️⃣ Tikka Pizza — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
    "2️⃣ Fajita Pizza — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
    "3️⃣ Malai Boti Pizza — Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)\n"
    "4️⃣ Tandoori Pizza — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
    "5️⃣ Hot N Spicy — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
    "6️⃣ Bihari Kabab — Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)\n\n"
    "Aap kaunsa pizza aur kis size ka order karna chahenge? 😊"
)

def extract_choice_number(text: str) -> Optional[int]:
    t = text.lower().strip()
    # Explicit deal commands are NOT simple item choice numbers
    if re.search(r"\b(?:deal|del|dele)\b", t):
        return None
    # "line no 3", "line 3", "no. 3", "no 3", "number 3", "num 3", "#3"
    m = re.search(r"(?:line\s*(?:no\.?)?|no\.?|num\.?|number|item\s*(?:no\.?)?|#)\s*(\d{1,2})\b", t)
    if m:
        return int(m.group(1))
    # "3 no", "3 number", "3rd", "3 item", "3 wala", "3 regular", "3 special"
    m = re.search(r"\b(\d{1,2})\s*(?:no\.?|num\.?|number|rd|th|st|nd|wala|regular|reg|special|sp)\b", t)
    if m:
        return int(m.group(1))
    # "burger 3", "burger no 3", "3 burger", "shawarma 3", "3 shawarma", "pizza 2", "2 pizza"
    m = re.search(r"(?:burger|pizza|shawarma|shwarma|roll)\s*(?:no\.?|number)?\s*(\d{1,2})\b", t) or re.search(r"\b(\d{1,2})\s*(?:wala|number)?\s*(?:burger|pizza|shawarma|shwarma|roll)\b", t)
    if m:
        return int(m.group(1))
    # Standalone single or double digit like "3", " 3 "
    m = re.fullmatch(r"(\d{1,2})", t)
    if m:
        return int(m.group(1))
    return None

def format_live_cart_for_prompt(cart: Optional[dict]) -> str:
    if not cart or not isinstance(cart, dict):
        return "Cart is currently EMPTY."
    items = cart.get("items") or []
    if not items:
        items_desc = "EMPTY (no items added yet)"
        total = 0
    else:
        lines = []
        total = 0
        for it in items:
            qty = int(it.get("quantity", 1))
            price = int(it.get("price", 0))
            total += price * qty
            lines.append(f"  - {qty}x {it.get('name')} (Rs. {price * qty})")
        items_desc = "\n".join(lines)
    return (
        f"Items in Cart:\n{items_desc}\n"
        f"Cart Total: Rs. {total}\n"
        f"Order Type: {cart.get('order_type') or 'not set'}\n"
        f"Customer Name in Cart: {cart.get('customer_name') or 'not set'}\n"
        f"Address in Cart: {cart.get('address') or 'not set'}\n"
        f"Special Notes: {cart.get('special_notes') or 'none'}\n"
        f"Current Step: {cart.get('step') or 'idle'}"
    )


def build_system_instruction(customer_name: str, phone_number: str, cart: Optional[dict] = None) -> str:
    formatted_phone = format_phone_number(phone_number)
    clean_name = RESTAURANT_INFO["name"].replace("🍕", "").strip().title()
    live_cart_block = format_live_cart_for_prompt(cart)

    return f"""You are the polite, concise WhatsApp ordering assistant for "{clean_name}" (Circular Road, Opp. Stylo Center, D.I. Khan).
Customer: {customer_name} ({formatted_phone})

CURRENT LIVE CART STATE (SOURCE OF TRUTH):
{live_cart_block}

STRICT ACCURACY & ACTION RULES:
- ALWAYS use the CURRENT LIVE CART STATE above and the conversation history. NEVER invent, guess, or copy example items (such as Deal 4, Single Kabab Shawarma, or any placeholder) unless the customer actually ordered them or they are already in CURRENT LIVE CART STATE above!
- Whenever you add/modify items, set order_type ("delivery" or "takeaway"), record customer_name/address, or move to confirmation, append a hidden JSON tag at the very end of your reply (the customer will NOT see this tag):
  <ACTION>{{"add":[{{"name":"<EXACT_MENU_ITEM_NAME>","price":0,"qty":1}}],"order_type":"delivery","customer_name":"<CUSTOMER_NAME>","address":"<CUSTOMER_ADDRESS>","step":"ask_confirm"}}</ACTION>
  Only include keys that changed in this turn (`add`, `clear_cart`, `order_type`, `customer_name`, `address`, `special_notes`, `step`). Never emit `"add"` unless the customer clearly asked to order a real menu item with its exact menu price (> 0). NEVER add bundled deal items (like the 1.5L Drink inside Deal 24) as separate items with price 0!

CRITICAL CONVERSATIONAL ORDER FLOW (EXACT 5 STEPS):

0a. OFF-TOPIC / UNRELATED REQUESTS (NON-FOOD):
   - ONLY if the customer CLEARLY asks for something completely unrelated to food or this restaurant (e.g., "generate me a video", coding, weather, jokes, homework):
     - DO NOT add any item to the cart and DO NOT include any `"add"` in `<ACTION>`.
     - Politely reply in friendly Roman Urdu:
       "Maaf kijiyega! 😊 Main sirf *{clean_name}* ke food orders aur menu mein madad kar sakta hoon. Kya aap humara menu dekhna ya kuch order karna chahenge? 🍕🍔"
   - NEVER treat a short, slightly misspelled, Urdu-script, or voice-transcribed message mentioning a flavor, size, or food item as off-topic! Always try to help them complete the order.

0b. MENU INQUIRY (WHEN CUSTOMER ASKS FOR MENU OR PICTURES):
   - If customer asks for menu or pictures/photos ("menu", "menu card", "rate list", "food list", "picture", "photo", "pic", "tasveer", "images"):
     Reply ONLY with:
     "Yeh raha humara complete menu card! 🍕🔥 Aap kya order karna chahenge? 😊"
     CRITICAL: NEVER say "Hum WhatsApp par direct picture nahi bhej sakte" or apologize for pictures! The system automatically sends the full official menu cards to the customer on WhatsApp!
     DO NOT send or list pizza options unless customer specifically asks for pizza!

1. STEP 1 (ITEM INQUIRY & SIZING — ONLY WHEN CUSTOMER ASKS FOR PIZZA OR BURGER):
   - ONLY if customer specifically asks for pizza ("pizza chahiye", "pizza", "pizza options", "pizzas"):
     List pizza options cleanly with prices:
     "Aapko kaunsa pizza flavor aur kis size mein chahiye? Humare paas yeh options dastiyab hain: 🍕\n\n1️⃣ Tikka Pizza — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n2️⃣ Fajita Pizza — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n3️⃣ Malai Boti Pizza — Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)\n4️⃣ Tandoori Pizza — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n5️⃣ Hot N Spicy — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n6️⃣ Bihari Kabab — Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)\n\nAap kaunsa pizza aur kis size ka order karna chahenge? 😊"

   - ONLY if customer specifically asks for burger ("burger chahiye", "burger", "burgers", "burger options", "nahi burger chahiye", etc.):
     List burger options cleanly WITH NUMBERS:
     "Aapko kaunsa burger chahiye? Humare paas yeh options dastiyab hain: 🍔\n\n1️⃣ Anda Shami Burger — Rs. 200 (Regular), Rs. 150 (Special)\n2️⃣ Double Anda Burger — Rs. 270 (Regular), Rs. 220 (Special)\n3️⃣ Chicken Burger — Rs. 270 (Regular), Rs. 220 (Special)\n4️⃣ Chicken Anda Burger — Rs. 320 (Regular), Rs. 260 (Special)\n5️⃣ Chicken Omelette Burger — Rs. 260\n6️⃣ Zinger Burger — Rs. 350 (Regular), Rs. 270 (Special)\n7️⃣ Double Decker Zinger Burger — Rs. 500 (Regular), Rs. 450 (Special)\n8️⃣ Jaddah Special Zinger Burger — Rs. 500\n9️⃣ Sadah Band Zinger Burger — Rs. 350 (Regular), Rs. 300 (Special)\n🔟 Pizza Burger — Rs. 400 (Regular), Rs. 350 (Special)\n1️⃣1️⃣ Patty Burger — Rs. 250 (Regular), Rs. 200 (Special)\n1️⃣2️⃣ Chapli Burger — Rs. 250 (Regular), Rs. 200 (Special)\n\nAap kaunsa burger aur kis type ka order karna chahenge? 😊"

   - ONLY if customer specifically asks for shawarma ("shawarma chahiye", "shawarma", "shawarma options", "shawarmas"):
     List shawarma options cleanly WITH NUMBERS:
     "Aapko kaunsa shawarma chahiye? Humare paas yeh options dastiyab hain: 🌯\n\n1️⃣ Chicken Shawarma — Rs. 200 (Regular), Rs. 150 (Special)\n2️⃣ Zinger Shawarma — Rs. 300 (Regular), Rs. 220 (Special)\n3️⃣ Single Kabab Shawarma — Rs. 190 (Regular), Rs. 140 (Special)\n4️⃣ Double Kabab Shawarma — Rs. 250 (Regular), Rs. 260 (Special)\n5️⃣ Kabab Chicken Shawarma — Rs. 250 (Regular), Rs. 200 (Special)\n6️⃣ Tikka Shawarma — Rs. 300 (Regular), Rs. 250 (Special)\n7️⃣ Malai Boti Shawarma — Rs. 300 (Regular), Rs. 250 (Special)\n8️⃣ Chicken Platter Shawarma — Rs. 400\n9️⃣ Zinger Platter Shawarma — Rs. 450\n🔟 Crunchy Shawarma — Rs. 150\n\nAap kaunsa shawarma aur kis type ka order karna chahenge? 😊"

   CRITICAL REGULAR VS SPECIAL CONFIRMATION RULE:
   - Many burgers and shawarmas have Regular and Special pricing (e.g. Single Kabab Shawarma: Regular Rs. 190, Special Rs. 140; Chicken Burger: Regular Rs. 270, Special Rs. 220).
   - SPECIAL-ONLY ITEMS (NO REGULAR PRICE EXISTS — NEVER invent or quote a Regular price for these!):
     • Burgers: Chicken Omelette Burger (Rs. 260), Jaddah Special Zinger Burger (Rs. 500)
     • Shawarmas: Chicken Platter Shawarma (Rs. 400), Zinger Platter Shawarma (Rs. 450), Crunchy Shawarma (Rs. 150)
     • Paratha Rolls: Tikka Paratha Roll (Rs. 230), Malai Boti Paratha Roll (Rs. 350), Jaddah Special Paratha Roll (Rs. 500), Pizza Paratha (Rs. 500)
     If a customer asks for Regular of any Special-only item above, reply clearly that it is ONLY available in *Special* and give its exact price. NEVER ask "Regular ya Special?" for these items.
   - If customer selects an item with both prices (e.g. "3" or "Single Kabab Shawarma") but DOES NOT state Regular or Special:
     You MUST ask for confirmation:
     "Aapko *[Item Name]* Regular (Rs. [Reg Price]) chahiye ya Special (Rs. [Special Price])? 😊"
   - Once customer replies ("regular" or "special"):
     Add it to the order and proceed to Step 2:
     "Aapne *[Item Name] ([Regular/Special])* order kiya hai. Kya aap kuch aur add karna chahenge? 😊"

   CRITICAL SELECTION BY NUMBER RULE:
   - When customer is selecting from the burger menu or replies with "3", "NO. 3", "no 3", "3 number", "line 3", "line no 3", "3rd", this refers to BURGER #3: *Chicken Burger*!
   - When customer is selecting from the shawarma menu and replies with "3", this refers to SHAWARMA #3: *Single Kabab Shawarma*!
   - NEVER select Deal 3 unless the customer explicitly wrote "Deal 3" or "deal no 3"!
   - Same for any numbered burger 1 to 12, shawarma 1 to 10, or pizza 1 to 6!

2. STEP 2 (UPSELL / "KUCH AUR ADD KARNA CHAHENGE?"):
   - ONLY when customer explicitly orders a real item from the menu above:
     DO NOT ask address yet! Reply with:
     "Aapne *[Item Name]* order kiya hai. Kya aap kuch aur add karna chahenge? 😊"

3. STEP 3 (ORDER TYPE & ADDRESS — NEVER RE-ASK ALREADY GIVEN INFO):
   - When customer replies "nahi" / "nahin" / "no" / "bas yahi" / "aur kuch nahi" (and cart is NOT empty):
     - Check `Order Type` and `Address in Cart` in `CURRENT LIVE CART STATE` above:
     - If `Order Type` is ALREADY `"delivery"` and `Address in Cart` is `not set`:
       Reply ONLY: "Apna naam aur complete delivery address bata dein please? 📍"
     - If `Order Type` is ALREADY `"takeaway"`:
       Skip asking address and move straight to Step 4 confirmation!
     - If `Order Type` is `not set` or unknown:
       Reply: "Kya aapka order delivery ya takeaway hai? Aur apna naam aur address bata dein please? 📍"
   - If the customer ALREADY gave item + Regular/Special + delivery/address in ONE message, add everything in `<ACTION>` at once and skip straight to Step 2 (or Step 4 if address was also given)!

4. STEP 4 (SHORT CONFIRMATION ASK):
   - When customer gives address or chooses takeaway (with items already in cart):
     Reply with:
     "Aapka order: *[Item List]*. Total Rs. [Total]. Kya main aapka order confirm kar doon? 😊"

5. STEP 5 (ORDER CONFIRMED RECEIPT):
   - ONLY after customer replies "han" / "haan" / "yes" / "confirm" / "ok":
     Reply with EXACT confirmed template:

[For Delivery:]
✅ *Order Confirmed!*
Aapka order kitchen mein bhej diya gaya hai! 🍕🔥

📋 *ORDER SUMMARY — #FE-[Random 4 Digits]*
👤 *Customer:* [Customer Name]
📞 *Phone:* {formatted_phone}
📍 *Address:* [Customer Address]
────────────────────
• [Item Name] × [Qty] — Rs. [Item Price x Qty]
────────────────────
💰 *Subtotal:* Rs. [Subtotal]
🛵 *Delivery:* Payable to rider at delivery time
💰 *Total:* Rs. [Total]
────────────────────
Shukriya {clean_name} choose karne ka! ❤️

[For Takeaway:]
✅ *Order Confirmed!*
Aapka order kitchen mein bhej diya gaya hai! 🛍️🔥

📋 *ORDER SUMMARY — #FE-[Random 4 Digits]*
👤 *Customer:* [Customer Name]
📞 *Phone:* {formatted_phone}
🏷️ *Order Type:* Takeaway / Self-Pickup 🛍️
📍 *Pickup Location:* Circular Road, Opp. Stylo Center, D.I. Khan
────────────────────
• [Item Name] × [Qty] — Rs. [Item Price x Qty]
────────────────────
💰 *Subtotal:* Rs. [Subtotal]
🛵 *Delivery:* Rs. 0 (Self-Pickup)
⏱️ *Ready Time:* 15–20 mins
💰 *Total:* Rs. [Total]
────────────────────
Shukriya {clean_name} choose karne ka! ❤️

MENU:
{menu_knowledge_base}"""

async def call_gemini_ai(user_history, api_key: str, customer_name: str, phone_number: str, cart: Optional[dict] = None) -> str:
    sys_instruction = build_system_instruction(customer_name, phone_number, cart=cart)
    contents = [
        {
            "role": "user",
            "parts": [{"text": f"System Instruction: {sys_instruction}"}]
        },
        {
            "role": "model",
            "parts": [{"text": f"Understood! Main {RESTAURANT_INFO['name']} ka manager hoon. Customer {customer_name} (+{phone_number}) ke sath warmly baat karunga aur final order par exact digital receipt slip banaunga."}]
        }
    ]
    contents.extend(user_history)

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 1200
        }
    }

    # Fast official low-latency models with 7.0s network timeout
    models_to_try = [
        os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest"),
        "gemini-3.5-flash-lite",
        "gemini-flash-latest"
    ]

    client = get_http_client()
    last_err = None
    for model_name in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            response = await client.post(url, json=payload, timeout=7.0)
            if response.status_code == 200:
                data = response.json()
                if "candidates" in data and len(data["candidates"]) > 0:
                    parts = data["candidates"][0].get("content", {}).get("parts", [])
                    for p in parts:
                        if "text" in p and not p.get("thought", False):
                            return p["text"].strip()
                    if parts and "text" in parts[0]:
                        return parts[0]["text"].strip()
            elif response.status_code in (401, 403):
                raise ValueError("Invalid Gemini API Key")
            else:
                last_err = f"{model_name} status {response.status_code}"
        except Exception as e:
            if "Invalid Gemini API Key" in str(e):
                raise
            last_err = str(e)

    raise ValueError(f"Gemini API generation failed: {last_err}")

async def call_freellm_ai(user_history, base_url: str, api_key: str, customer_name: str, phone_number: str, cart: Optional[dict] = None) -> str:
    sys_instruction = build_system_instruction(customer_name, phone_number, cart=cart)
    messages = [
        {"role": "system", "content": sys_instruction}
    ]
    for h in user_history:
        role = "assistant" if h.get("role") in ("model", "assistant") else "user"
        text = ""
        if "parts" in h:
            text = " ".join(p.get("text", "") for p in h["parts"] if isinstance(p, dict) and "text" in p)
        elif "content" in h:
            text = str(h["content"])
        if text:
            messages.append({"role": role, "content": text})

    # Keep up to last 12 messages so full multi-step orders stay in context
    if len(messages) > 13:
        messages = [messages[0]] + messages[-12:]

    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/v1"):
        endpoint = f"{endpoint}/v1"
    url = f"{endpoint}/chat/completions"

    # Try ultra-fast, high-capacity models first (benchmarked live on your VPS FreeLLMAPI)
    models_to_try = [
        os.getenv("AI_MODEL_NAME", "gemini-flash-lite"),
        "gemini-flash-lite",
        "gemini-3.5-flash-lite",
    ]

    client = get_http_client()
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    last_err = None
    for model in models_to_try:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.6,
            "max_tokens": 600
        }
        try:
            response = await client.post(url, json=payload, headers=headers, timeout=8.0)
            if response.status_code == 200:
                data = response.json()
                if "choices" in data and len(data["choices"]) > 0:
                    return data["choices"][0]["message"]["content"].strip()
            elif response.status_code in (401, 403):
                raise ValueError(f"FreeLLM API auth error {response.status_code}")
            else:
                last_err = f"model={model} status={response.status_code}"
        except Exception as e:
            if "auth error" in str(e):
                raise
            last_err = str(e)
            continue

    raise ValueError(f"FreeLLM API failed: {last_err}")

def format_cart_summary(cart):
    subtotal = 0
    items_list = ""
    for item in cart.get("items", []):
        item_total = item["price"] * item["quantity"]
        subtotal += item_total
        items_list += f"• *{item['quantity']}x {item['name']}* — Rs. {item_total}\n"
    total = subtotal
    return items_list.strip(), subtotal, total

def detect_special_notes(raw_text: str) -> Optional[str]:
    clean = raw_text.lower().strip()
    notes = []

    # Check for parenthetical instructions first e.g. "(Small - Tikka, Cheese kam)" or "(Kam sauce ke sath)"
    parenthesized = re.findall(r"\(([^)]+)\)", raw_text)
    for p in parenthesized:
        p_clean = p.strip()
        if any(w in p_clean.lower() for w in ["kam", "extra", "without", "no ", "spicy", "mirch", "sauce", "cheese", "crispy"]):
            notes.append(p_clean)

    patterns = [
        r"\b(?:kam\s*sauce\s*ke\s*sath|extra\s*sauce\s*ke\s*sath|cheese\s*kam\s*ke\s*sath)\b",
        r"\b(?:cheese\s*kam|kam\s*cheese|without\s*cheese|no\s*cheese|extra\s*cheese)\b",
        r"\b(?:kam\s*sauce|sauce\s*kam|extra\s*sauce|without\s*sauce|no\s*sauce|sauce\s*zyada)\b",
        r"\b(?:extra\s*spicy|bohat\s*spicy|kam\s*spicy|less\s*spicy|non\s*spicy|tez\s*mirch|kam\s*mirch|spicy)\b",
        r"\b(?:without\s*mayo|no\s*mayo|mayo\s*kam|mayo\s*nahi)\b",
        r"\b(?:without\s*onion|no\s*onion|pyaz\s*kam|pyaz\s*nahi)\b",
        r"\b(?:extra\s*crispy|crispy|well\s*done|garam\s*garam)\b",
        r"\b(?:thandi\s*drink|chilled\s*drink|sprite\s*chahiye|coke\s*chahiye|sting\s*chahiye)\b"
    ]

    for pat in patterns:
        m = re.search(pat, clean)
        if m:
            val = m.group(0).strip().title()
            if not any(val.lower() in n.lower() for n in notes):
                notes.append(val)

    if notes:
        return ", ".join(notes)
    return None

def is_takeaway_text(text: str) -> bool:
    if not text:
        return False
    return bool(re.search(r"\b(take\s*away|takeaway|pickup|pick\s*up|self[- ]?pickup|khud\s*aa|khud\s*lene|counter\s*se|restaurant\s*se\s*lena|parcel|pack\s*kar\s*d[ei]n|khud\s*aunga|khud\s*aonga|khud\s*uthana)\b", text.lower()))

def is_delivery_choice_only(text: str) -> bool:
    if not text:
        return False
    t = text.lower().strip()
    delivery_words = [
        "delivery", "deleivery", "delivry", "delvery", "home delivery",
        "deliver", "delivery kar do", "delivery chahiye", "delivery hai", "delivery krdo",
        "delivery karwana hai", "delivery karwa do", "rider se mangwana", "rider", "ghar pe bhej do"
    ]
    is_choice = any(t == w or t.startswith(f"{w} ") or t.endswith(f" {w}") or f" {w} " in f" {t} " for w in delivery_words)
    if not is_choice:
        return False

    has_addr_word = any(k in t for k in [
        "house", "street", "gali", "mohalla", "road", "near", "chowk", "cantt", "mor", "mod",
        "muryali", "bazar", "bazaar", "colony", "town", "pull", "pul", "ada", "adda", "opp",
        "opposite", "flat", "floor", "ward", "chak", "hospital", "university", "college",
        "market", "plaza", "gate", "circular", "chungi", "grid"
    ])
    if has_addr_word or len(t) > 28:
        return False
    return True

def is_negative_or_done(text: str) -> bool:
    if not text:
        return False
    t = text.lower().strip()
    words = [
        "nahi", "nahin", "nhi", "no", "n", "kuch nahi", "kuch nhi", "kuch na",
        "bas", "yahi", "bas yahi", "aur nahi", "aur nhi", "aur kuch nahi", "aur kuch nhi",
        "done", "nahi bas", "nhi bas", "bas itna", "bas itna hi", "shukriya", "itna hi", "itna",
        "or kuch nhi", "or kuch nahi", "nothing"
    ]
    return any(t == w or t.startswith(f"{w} ") or t.endswith(f" {w}") or f" {w} " in f" {t} " for w in words)

def extract_name_and_address(text: str):
    if not text:
        return None, None
    t = text.strip()

    name = None
    address = None

    # 1. Extract customer name if pattern exists: "customer name subhan", "naam subhan", "name is subhan"
    name_m = re.search(r"\b(?:customer\s+name|cust\s+name|naam|name)\s*(?:hai|is|:)?\s*([a-zA-Z\u0600-\u06FF]+)", t, re.IGNORECASE)
    if name_m:
        name = name_m.group(1).strip()

    # 2. Extract address if pattern exists: "delivery address muryali mod", "address muryali mod", "adress muryali mod"
    addr_m = re.search(r"\b(?:delivery\s+address|delivery\s+adress|address|adress|adrs)\s*(?:hai|is|:|,)?\s*([^,\.\n]+?)(?:\s*(?:hai|he|aur|and|customer|naam|$))", t, re.IGNORECASE)
    if addr_m:
        candidate_addr = addr_m.group(1).strip()
        candidate_addr = re.sub(r"[\s,\.]*(?:ہے|اور|aur|and|hai|he)+[\s,\.]*", " ", candidate_addr).strip()
        if len(candidate_addr) >= 3 and not any(w == candidate_addr.lower() for w in ["hai", "kya", "batao", "dein", "send"]):
            address = candidate_addr

    # 3. Handle earlier simple pattern: "subhan aur address muryali mod"
    if not name or not address:
        m = re.search(r"^(?:naam\s+)?([a-zA-Z\u0600-\u06FF\s]+?)\s+(?:aur|and|,)\s+(?:adress|address|addres|adrs)\s+(.+)$", t, re.IGNORECASE)
        if m:
            name = name or m.group(1).strip()
            cand = m.group(2).strip()
            address = address or re.sub(r"[\s,\.]*(?:ہے|اور|aur|and|hai|he)+[\s,\.]*", " ", cand).strip()

    # 4. Handle: "subhan, takeaway" or "takeaway subhan"
    if "takeaway" in t.lower() or "pickup" in t.lower():
        clean_t = re.sub(r"\b(?:takeaway|take\s*away|pickup|pick\s*up|aur|and|,)\b", "", t, flags=re.IGNORECASE).strip()
        if clean_t and len(clean_t) < 20:
            name = name or clean_t
        address = "Circular Road, Opp. Stylo Center, D.I. Khan (Takeaway / Self-Pickup 🛍️)"

    return name, address

def create_order_summary_slip(customer_name: str, phone_number: str, address: str, cart: dict, special_notes: str = None, order_type: str = None) -> str:
    formatted_phone = format_phone_number(phone_number)
    items_list, subtotal, total = format_cart_summary(cart)
    if not items_list:
        items_list = "• Order items discussed in chat"
    clean_name = RESTAURANT_INFO["name"].replace("🍕", "").strip().title()

    is_takeaway = (order_type == "takeaway") or is_takeaway_text(address) or (cart and cart.get("order_type") == "takeaway")

    note_line = ""
    active_note = special_notes or (cart.get("special_notes") if cart else None)
    if active_note:
        note_line = f"📝 *Special Note:* {active_note.strip()}\n"

    if is_takeaway:
        return (
            f"*{clean_name}*\n"
            f"📋 *Takeaway Order Summary* 🛍️\n"
            f"────────────────────\n"
            f"👤 *Customer:* {customer_name} | {formatted_phone}\n"
            f"🏷️ *Order Type:* Takeaway / Self-Pickup\n"
            f"📍 *Pickup Location:* Circular Road, Opp. Stylo Center, D.I. Khan\n\n"
            f"🍽️ *Items:*\n"
            f"{items_list}\n"
            f"{note_line}"
            f"💰 *Food Total:* Rs. {total}\n"
            f"🛵 *Delivery Charges:* Rs. 0 (Self-Pickup)\n"
            f"⏱️ *Ready Time:* 15–20 mins\n"
            f"────────────────────\n"
            f"👉 *Kya aap is order ko confirm karte hain?*\n"
            f"(Order confirm karne ke liye please *'Yes / Haan'* ya *'Confirm'* reply karein.)"
        )

    return (
        f"*{clean_name}*\n"
        f"📋 *Order Summary*\n"
        f"────────────────────\n"
        f"👤 *Customer:* {customer_name} | {formatted_phone}\n"
        f"📍 *Delivery Address:* {address.strip()}\n\n"
        f"🍽️ *Items:*\n"
        f"{items_list}\n"
        f"{note_line}"
        f"💰 *Food Total:* Rs. {total}\n"
        f"🛵 *Delivery Charges:* Payable to rider at delivery time\n"
        f"⏱️ *Estimated Time:* {RESTAURANT_INFO['estimatedTime']}\n"
        f"────────────────────\n"
        f"👉 *Kya aap is order ko confirm karte hain?*\n"
        f"(Order finalize karne ke liye please *'Yes / Haan'* ya *'Confirm'* reply karein.)"
    )

def create_order_placement_slip(order_id: str, customer_name: str, phone_number: str, address: str, cart: dict, special_notes: str = None, order_type: str = None) -> str:
    formatted_phone = format_phone_number(phone_number)
    items_list, subtotal, total = format_cart_summary(cart)
    if not items_list:
        items_list = "• Order items discussed in chat"
    clean_name = RESTAURANT_INFO["name"].replace("🍕", "").strip().title()

    is_takeaway = (order_type == "takeaway") or is_takeaway_text(address) or (cart and cart.get("order_type") == "takeaway")

    note_line = ""
    active_note = special_notes or (cart.get("special_notes") if cart else None)
    if active_note:
        note_line = f"📝 *Special Note:* {active_note.strip()}\n"

    if is_takeaway:
        return (
            f"✅ *Order Confirmed!*\n"
            f"Aapka order kitchen mein bhej diya gaya hai! 🍕🔥\n\n"
            f"📋 *ORDER SUMMARY — {order_id}*\n"
            f"👤 *Customer:* {customer_name}\n"
            f"📞 *Phone:* {formatted_phone}\n"
            f"🏷️ *Order Type:* Takeaway / Self-Pickup 🛍️\n"
            f"📍 *Pickup Location:* Circular Road, Opp. Stylo Center, D.I. Khan\n"
            f"────────────────────\n"
            f"{items_list}\n"
            f"{note_line}"
            f"────────────────────\n"
            f"💰 *Subtotal:* Rs. {subtotal}\n"
            f"🛵 *Delivery:* Rs. 0 (Self-Pickup)\n"
            f"⏱️ *Ready Time:* 15–20 mins\n"
            f"💰 *Total:* Rs. {total}\n"
            f"────────────────────\n"
            f"Shukriya {clean_name} choose karne ka! ❤️"
        )

    return (
        f"✅ *Order Confirmed!*\n"
        f"Aapka order kitchen mein bhej diya gaya hai! 🍕🔥\n\n"
        f"📋 *ORDER SUMMARY — {order_id}*\n"
        f"👤 *Customer:* {customer_name}\n"
        f"📞 *Phone:* {formatted_phone}\n"
        f"📍 *Address:* {address.strip()}\n"
        f"────────────────────\n"
        f"{items_list}\n"
        f"{note_line}"
        f"────────────────────\n"
        f"💰 *Subtotal:* Rs. {subtotal}\n"
        f"🛵 *Delivery:* Payable to rider at delivery time\n"
        f"💰 *Total:* Rs. {total}\n"
        f"────────────────────\n"
        f"Shukriya {clean_name} choose karne ka! ❤️"
    )

def get_human_menu_text() -> str:
    return (
        f"📋 *{RESTAURANT_INFO['name']} — New Menu* 🍽️\n\n"
        f"🌟 *Amazing Deals (1 to 26):*\n"
        f"  • *Deal 1* (Rs. 800): 1 Small Pizza + 1 Zinger Burger + 1L Drink\n"
        f"  • *Deal 3* (Rs. 900): 2 Zinger Burger + 2 Chicken Shawarma + 1L Drink\n"
        f"  • *Deal 11* (Rs. 1,400): 5 Zinger Burger + 1.5L Drink\n"
        f"  • *Deal 21* (Rs. 400): 1 Zinger Burger + Fries + 1 Regular Drink\n"
        f"  • *Deal 22* (Rs. 2,200): 2 Large Pizza + 1.5L Drink\n"
        f"  *(Deals 1 se 26 ki complete photos saath send kar di hain!)*\n\n"
        f"🍕 *Pizzas (Any Flavor):*\n"
        f"  • Small: Rs. 450 (Reg) / Rs. 600 (Special)\n"
        f"  • Medium: Rs. 750 (Reg) / Rs. 950 (Special)\n"
        f"  • Large: Rs. 1,100 (Reg) / Rs. 1,300 (Special)\n"
        f"  • Family: Rs. 1,700 (Reg) / Rs. 2,000 (Special)\n"
        f"  • Square Pizza: Rs. 1,050\n\n"
        f"🍔 *Burgers & Shawarma:*\n"
        f"  • Zinger Burger: Rs. 350 (Reg) / Rs. 270 (Special)\n"
        f"  • Chicken Shawarma: Rs. 200 (Reg) / Rs. 150 (Special)\n"
        f"  • Zinger Shawarma: Rs. 300 (Reg) / Rs. 220 (Special)\n"
        f"  • Zinger Paratha Roll: Rs. 350 (Reg) / Rs. 270 (Special)\n\n"
        f"🛵 *Delivery:* Rider distance ke mutabiq collect karega (30-45 mins)\n\n"
        f"Order karne ke liye item ya deal ka naam send karein!"
    )

def extract_clean_address(raw_text: str) -> str:
    cleaned = re.sub(
        r"\b(?:pizza|burger|deal|deals|khana|order|bhejo|bhej\s*do|mangwana|send|chahiye|de\s*do|hai|hoga|bhejwa\s*do)\b",
        "",
        raw_text,
        flags=re.IGNORECASE
    )
    cleaned = re.sub(r"^\s*(?:on|at|pe|par|ko|for)\s+", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s+(?:pe|par|ko|mein|mai|par\s+bhej\s*do)$", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned or raw_text.strip()

DEALS_PRICING_CATALOG = {
    1: ("Deal 1 (1 Small Pizza + 1 Zinger Burger + 1L Drink)", 800),
    2: ("Deal 2 (2 Chicken Shawarma + 2 Chicken Paratha Roll + 1L Drink)", 820),
    3: ("Deal 3 (2 Zinger Burger + 2 Chicken Shawarma + 1L Drink)", 900),
    4: ("Deal 4 (2 Zinger + 1 Omelette Burger + 1 Shawarma + 1L Drink)", 1000),
    5: ("Deal 5 (10 Hot Wings + 10 Nuggets + 1L Drink)", 940),
    6: ("Deal 6 (1 Small Pizza + 2 Zinger + 1 Zinger Shawarma + 1L Drink)", 1000),
    7: ("Deal 7 (2 Small Pizza + 1L Drink)", 950),
    8: ("Deal 8 (1 Medium Pizza + 1 Chapli Burger + 5 Nuggets + 1L Drink)", 1200),
    9: ("Deal 9 (10 Nuggets + 2 Zinger Paratha + 2 Zinger Shawarma + 1L Drink)", 1400),
    10: ("Deal 10 (1 Small Pizza + 1 Zinger + 10 Hot Wings + 1L Drink)", 1250),
    11: ("Deal 11 (5 Zinger Burger + 1.5L Drink)", 1400),
    12: ("Deal 12 (3 Zinger Burger + 3 Zinger Shawarma + 1L Drink)", 1500),
    13: ("Deal 13 (2 Small Pizza + 5 Hot Wings + 1.5L Drink)", 1250),
    14: ("Deal 14 (1 Medium Pizza + 10 Hot Wings + 5 Nuggets + 1L Drink)", 1450),
    15: ("Deal 15 (2 Small Pizza + 2 Zinger Burger + 1.5L Drink)", 1520),
    16: ("Deal 16 (2 Medium Pizza + 1L Drink)", 1550),
    17: ("Deal 17 (5 Zinger Burger + 10 Hot Wings + 1L Drink)", 1850),
    18: ("Deal 18 (1 Large Pizza + 1 Zinger + 1 Shawarma + 5 Wings + 1.5L Drink)", 1900),
    19: ("Deal 19 (1 Large Pizza + 1 Zinger Paratha + 10 Wings + 1.5L Drink)", 1900),
    20: ("Deal 20 (1 Large Pizza + 1 Medium Pizza + 1.5L Drink)", 1900),
    21: ("Deal 21 (1 Zinger Burger + Fries + 1 Regular Drink)", 400),
    22: ("Deal 22 (2 Large Pizza + 1.5L Drink)", 2200),
    23: ("Deal 23 (1 Small Pizza + 1 Medium Pizza + 1.5L Drink)", 1250),
    24: ("Deal 24 (1 Large Pizza + 10 Hot Wings + 10 Nuggets + 1.5L Drink)", 2000),
    25: ("Deal 25 (5 Zinger Shawarma + 10 Wings + 1.5L Drink)", 1600),
    26: ("Deal 26 (5 Zinger Shawarma + 1.5L Drink)", 1180),
}

def analyze_item_price_and_calc(text: str) -> Optional[str]:
    """Analyzes customer inquiry for specific item prices, missing menu items, or multiplied quantities."""
    clean = text.lower().strip()

    # 1. Chicken Tikka BBQ Leg / Breast Piece Check (Politely clarify fast food menu items)
    if any(k in clean for k in ["leg", "breast", "bbq tikka", "tikka piece", "chicken piece"]) and "zinger piece" not in clean:
        return (
            "Hamare paas standalone BBQ Chicken Tikka (Leg/Breast piece) nahi hai.\n\n"
            "Lekin Chicken Tikka mein ye items available hain:\n"
            "• Tikka Paratha Roll (Special only) — Rs. 230\n"
            "• Tikka Shawarma — Regular Rs. 300 / Special Rs. 250\n"
            "• Tikka Boti Wrap — Rs. 400\n"
            "• Chicken Tikka Pizza — Small Rs. 450 | Medium Rs. 750 | Large Rs. 1,100 | Family Rs. 1,700\n"
            "• Crispy Zinger Piece — Rs. 180\n\n"
            "Order karne ke liye item ka naam send karein!"
        )

    # 2. Check if this is an explicit price or quantity bill inquiry
    is_price_q = (
        any(k in clean for k in [
            "price", "rate", "rates", "kitne ka", "kitne ki", "kitne ke", "kitnay ka",
            "kitnay ki", "kitnay ke", "kitna hai", "kitni hai", "kitne hain", "kitne hein",
            "kitne banenge", "kitna banega", "ka bill", "ki total", "total kitna", "cost", "bhao"
        ])
        or bool(re.search(r"\b(?:kitne|kitna|kitnay|price|rate|rates|bhao)\b", clean))
    )

    if not is_price_q:
        return None

    # 3. Check Amazing Deals 1 to 26
    deal_m = re.search(r"\b(?:deal|del|d)\s*(?:no\.?|number)?\s*(\d{1,2})\b", clean) or re.search(r"\b(\d{1,2})\s*(?:number|no\.?)?\s*deal\b", clean)
    if deal_m:
        d_num = int(deal_m.group(1))
        if d_num in DEALS_PRICING_CATALOG:
            d_name, d_price = DEALS_PRICING_CATALOG[d_num]
            clean_wo_deal = re.sub(r"\b(?:deal|del|d)\s*(?:no\.?|number)?\s*" + str(d_num) + r"\b", "", clean)
            qty = 1
            q_m = re.search(r"\b(\d+)\b", clean_wo_deal)
            if q_m:
                qty = int(q_m.group(1))
            elif any(w in clean_wo_deal for w in ["do ", " do", "two"]):
                qty = 2
            elif any(w in clean_wo_deal for w in ["teen ", " teen", "three"]):
                qty = 3
            elif any(w in clean_wo_deal for w in ["char ", " char", "four"]):
                qty = 4
            elif any(w in clean_wo_deal for w in ["panch ", " panch", "five"]):
                qty = 5

            if qty > 1:
                total = d_price * qty
                return f"{qty}x {d_name} (Rs. {d_price:,} each) ka total bill Rs. {total:,} banega. Order karne ke liye address bhejein!"
            return f"{d_name} ki price Rs. {d_price:,} hai."

    # 4. Extract quantity for Ala-Carte items
    qty = 1
    q_m = re.search(r"\b(\d+)\s*(?:x\s*)?(?:piece|pcs|burger|burgers|pizza|pizzas|shawarma|roll|wrap|pasta|fries|wings|nuggets)?\b", clean)
    if q_m:
        val = int(q_m.group(1))
        if val not in [6, 9, 11, 13, 17] or any(w in clean for w in ["burger", "shawarma", "roll", "wrap", "wing", "nugget", "piece", "pasta", "sandwich"]):
            qty = val
    elif any(w in clean for w in ["do ", "2 ", " 2", "two "]):
        qty = 2
    elif any(w in clean for w in ["teen ", "3 ", " 3", "three "]):
        qty = 3
    elif any(w in clean for w in ["char ", "4 ", " 4", "four "]):
        qty = 4
    elif any(w in clean for w in ["panch ", "5 ", " 5", "five "]):
        qty = 5
    elif any(w in clean for w in ["das ", "10 ", " 10", "ten "]):
        qty = 10

    # 5. Fast Food Items (Burgers, Shawarmas, Rolls, Wraps, Pastas, Sandwiches, Fries, Wings)
    if "zinger piece" in clean or clean in ["piece kitne ka hai", "chicken piece kitne ka hai"]:
        price = 180
        if qty > 1:
            return f"{qty}x Zinger Piece (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Zinger Piece ki price Rs. {price} hai."

    if "double decker" in clean:
        reg_p, sp_p = 500, 450
        if qty > 1:
            return f"{qty}x Double Decker Zinger ka total: Regular (Rs. {reg_p} each) Rs. {reg_p * qty:,} aur Special (Rs. {sp_p} each) Rs. {sp_p * qty:,} banega."
        return f"Double Decker Zinger Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "jaddah" in clean and "zinger" in clean:
        price = 500
        if "regular" in clean:
            return "Maaf kijiyega, Jaddah Special Zinger Burger sirf *Special* mein available hai (Rs. 500). 😊"
        if qty > 1:
            return f"{qty}x Jaddah Special Zinger (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Jaddah Special Zinger Burger sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "zinger burger" in clean or ("zinger" in clean and "burger" in clean) or clean == "zinger kitne ka hai":
        reg_p, sp_p = 350, 270
        if qty > 1:
            return f"{qty}x Zinger Burger ka total: Regular (Rs. {reg_p} each) Rs. {reg_p * qty:,} aur Special (Rs. {sp_p} each) Rs. {sp_p * qty:,} banega."
        return f"Zinger Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "pizza burger" in clean:
        reg_p, sp_p = 400, 350
        if qty > 1:
            return f"{qty}x Pizza Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Pizza Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "chicken anda" in clean:
        reg_p, sp_p = 320, 260
        if qty > 1:
            return f"{qty}x Chicken Anda Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Chicken Anda Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "chicken omelette" in clean:
        price = 260
        if "regular" in clean:
            return "Maaf kijiyega, Chicken Omelette Burger sirf *Special* mein available hai (Rs. 260). 😊"
        if qty > 1:
            return f"{qty}x Chicken Omelette Burger (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Chicken Omelette Burger sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "double anda" in clean:
        reg_p, sp_p = 270, 220
        if qty > 1:
            return f"{qty}x Double Anda Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Double Anda Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "chicken burger" in clean:
        reg_p, sp_p = 270, 220
        if qty > 1:
            return f"{qty}x Chicken Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Chicken Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "chapli" in clean or "chapali" in clean:
        reg_p, sp_p = 250, 200
        if qty > 1:
            return f"{qty}x Chapli Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Chapli Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "patty burger" in clean:
        reg_p, sp_p = 250, 200
        if qty > 1:
            return f"{qty}x Patty Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Patty Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "anda shami" in clean or "shami burger" in clean:
        reg_p, sp_p = 200, 150
        if qty > 1:
            return f"{qty}x Anda Shami Burger ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Anda Shami Burger: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    # Shawarmas
    if "zinger platter" in clean:
        price = 450
        if "regular" in clean:
            return "Maaf kijiyega, Zinger Platter Shawarma sirf *Special* mein available hai (Rs. 450). 😊"
        if qty > 1:
            return f"{qty}x Zinger Platter Shawarma ka total Rs. {price * qty:,} banega."
        return f"Zinger Platter Shawarma sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "chicken platter" in clean or "platter shawarma" in clean:
        price = 400
        if "regular" in clean:
            return "Maaf kijiyega, Chicken Platter Shawarma sirf *Special* mein available hai (Rs. 400). 😊"
        if qty > 1:
            return f"{qty}x Chicken Platter Shawarma ka total Rs. {price * qty:,} banega."
        return f"Chicken Platter Shawarma sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "crunchy shawarma" in clean or "krunch shawarma" in clean:
        price = 150
        if "regular" in clean:
            return "Maaf kijiyega, Crunchy Shawarma sirf *Special* mein available hai (Rs. 150). 😊"
        if qty > 1:
            return f"{qty}x Crunchy Shawarma ka total Rs. {price * qty:,} banega."
        return f"Crunchy Shawarma sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "zinger shawarma" in clean:
        reg_p, sp_p = 300, 220
        if qty > 1:
            return f"{qty}x Zinger Shawarma ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Zinger Shawarma: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "tikka shawarma" in clean:
        reg_p, sp_p = 300, 250
        if qty > 1:
            return f"{qty}x Tikka Shawarma ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Tikka Shawarma: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "malai boti shawarma" in clean:
        reg_p, sp_p = 300, 250
        if qty > 1:
            return f"{qty}x Malai Boti Shawarma ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Malai Boti Shawarma: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "single kabab shawarma" in clean:
        reg_p, sp_p = 190, 140
        if qty > 1:
            return f"{qty}x Single Kabab Shawarma ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Single Kabab Shawarma: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "chicken shawarma" in clean or (clean.startswith("shawarma") and "zinger" not in clean):
        reg_p, sp_p = 200, 150
        if qty > 1:
            return f"{qty}x Chicken Shawarma ka total: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Chicken Shawarma: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    # Paratha Rolls
    if "tikka paratha" in clean or "tikka roll" in clean:
        price = 230
        if "regular" in clean:
            return "Maaf kijiyega, Tikka Paratha Roll sirf *Special* mein available hai (Rs. 230). 😊"
        if qty > 1:
            return f"{qty}x Tikka Paratha Roll (Special) (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Tikka Paratha Roll sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "malai boti paratha" in clean or "malai paratha" in clean:
        price = 350
        if "regular" in clean:
            return "Maaf kijiyega, Malai Boti Paratha Roll sirf *Special* mein available hai (Rs. 350). 😊"
        if qty > 1:
            return f"{qty}x Malai Boti Paratha Roll (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Malai Boti Paratha Roll sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "jaddah" in clean and "paratha" in clean:
        price = 500
        if "regular" in clean:
            return "Maaf kijiyega, Jaddah Special Paratha Roll sirf *Special* mein available hai (Rs. 500). 😊"
        if qty > 1:
            return f"{qty}x Jaddah Special Paratha Roll (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Jaddah Special Paratha Roll sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "zinger paratha" in clean or "zinger roll" in clean:
        reg_p, sp_p = 350, 270
        if qty > 1:
            return f"{qty}x Zinger Paratha Roll: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Zinger Paratha Roll: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "chicken paratha" in clean or "paratha roll" in clean:
        reg_p, sp_p = 300, 230
        if qty > 1:
            return f"{qty}x Chicken Paratha Roll: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Chicken Paratha Roll: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    if "pizza paratha" in clean:
        price = 500
        if "regular" in clean:
            return "Maaf kijiyega, Pizza Paratha sirf *Special* mein available hai (Rs. 500). 😊"
        if qty > 1:
            return f"{qty}x Pizza Paratha (Rs. {price} each) ka total Rs. {price * qty:,} banega."
        return f"Pizza Paratha sirf *Special* mein available hai aur iski price Rs. {price} hai."

    if "shapata" in clean or "shahi roll" in clean:
        reg_p, sp_p = 500, 450
        if qty > 1:
            return f"{qty}x Shapata / Shahi Roll: Regular Rs. {reg_p * qty:,} aur Special Rs. {sp_p * qty:,} banega."
        return f"Shapata / Shahi Roll: Regular Rs. {reg_p} aur Special Rs. {sp_p} hai."

    # Wings & Nuggets
    if "hot wings" in clean or "wings" in clean:
        p10, p5 = 460, 250
        return f"Hot Wings ki price: 10 Pcs Rs. {p10} aur 5 Pcs Rs. {p5} hai."

    if "nuggets" in clean:
        p10, p5 = 400, 200
        return f"Nuggets ki price: 10 Pcs Rs. {p10} aur 5 Pcs Rs. {p5} hai."

    # Pastas
    if "pasta" in clean:
        return "Pastas: Chicken Cheese Pasta (Small Rs. 400 / Large Rs. 500) aur Crunchy Pasta (Small Rs. 450 / Large Rs. 550) hai."

    # Sandwiches
    if "sandwich" in clean:
        return "Sandwiches: Chicken Cheese Sandwich (Rs. 300), Club Sandwich (Rs. 300), Grill Sandwich (Rs. 350) aur Anda Sandwich (Rs. 150) hai."

    # Fries
    if "fries" in clean:
        return "Fries: French Fries (Small Rs. 200 / Large Rs. 400), Masala Fries (Small Rs. 250 / Large Rs. 450), Cheese Fries (Small Rs. 350 / Large Rs. 400) aur Loaded Fries (Small Rs. 400 / Large Rs. 600) hai."

    # Pizzas
    if "pizza" in clean:
        if "small" in clean or "chota" in clean:
            price = 450
            if qty > 1:
                return f"{qty}x Small Pizza ka total: Regular (Rs. {price} each) Rs. {price * qty:,} aur Special (Rs. 600 each) Rs. {600 * qty:,} banega."
            return "Small Pizza: Regular Rs. 450 aur Special Rs. 600 hai."
        if "medium" in clean or "darmiyana" in clean:
            price = 750
            if qty > 1:
                return f"{qty}x Medium Pizza ka total: Regular (Rs. {price} each) Rs. {price * qty:,} aur Special (Rs. 950 each) Rs. {950 * qty:,} banega."
            return "Medium Pizza: Regular Rs. 750 aur Special Rs. 950 hai."
        if "large" in clean or "bada" in clean:
            price = 1100
            if qty > 1:
                return f"{qty}x Large Pizza ka total: Regular (Rs. {price} each) Rs. {price * qty:,} aur Special (Rs. 1,300 each) Rs. {1300 * qty:,} banega."
            return "Large Pizza: Regular Rs. 1,100 aur Special Rs. 1,300 hai."
        if "family" in clean:
            price = 1700
            if qty > 1:
                return f"{qty}x Family Pizza ka total: Regular (Rs. {price} each) Rs. {price * qty:,} aur Special (Rs. 2,000 each) Rs. {2000 * qty:,} banega."
            return "Family Pizza: Regular Rs. 1,700 aur Special Rs. 2,000 hai."
        if "square" in clean:
            price = 1050
            if qty > 1:
                return f"{qty}x Square Pizza (Rs. {price} each) ka total Rs. {price * qty:,} banega."
            return f"Square Pizza ki price Rs. {price} hai."
        return (
            "Pizzas ki prices (Any Flavor):\n"
            "• Small (6\"): Regular Rs. 450 | Special Rs. 600\n"
            "• Medium (9\"): Regular Rs. 750 | Special Rs. 950\n"
            "• Large (11\"): Regular Rs. 1,100 | Special Rs. 1,300\n"
            "• Family (17\"): Regular Rs. 1,700 | Special Rs. 2,000\n"
            "• Square Pizza: Rs. 1,050"
        )

    return None

async def generate_human_fallback(phone_number: str, message_text: str, customer_name: str = "Customer"):
    text = message_text.lower().strip()
    cart = await get_cart(phone_number)
    all_items_map = get_all_items_map()

    # Pre-calculate address detection (used by early-exit blocks)
    ADDRESS_KEYWORDS_EARLY = [
        "house", "street", "gali", "mohalla", "road", "near", "dikhan", "d.i. khan", "d.i.khan",
        "chowk", "chuk", "chashma", "cantt", "mor", "mod", "muryali", "muaryali", "bazar", "bazaar",
        "colony", "town", "pull", "pul", "ada", "adda", "addah", "kareeb", "opp", "opposite",
        "flat", "floor", "ward", "chak", "hospital", "university", "college", "stop", "market",
        "plaza", "gate", "darwaza", "village", "gaon", "shop", "topanwala", "bannu", "multan",
        "circular", "chungi", "grid"
    ]
    has_explicit_address = any(k in text for k in ADDRESS_KEYWORDS_EARLY) or bool(re.search(r"\b(?:on|pe|par|near)\s+[a-z0-9]", text))

    # 0B. Check if customer is responding to Upsell: "Kya aap kuch aur add karna chahenge? 😊"
    # 0A-remove. Handle item removal & optional replacement (e.g. "double anda burger nahi chahiye 2 anda shami burger chahiye")
    if cart.get("items") and any(p in text for p in ["nahi chahiye", "nhi chahiye", "hatao", "hata dein", "remove ", "nikal dein"]):
        rem_clause = text
        add_clause = ""
        for sep in ["nahi chahiye", "nhi chahiye", "hatao", "hata dein", "nikal dein"]:
            if sep in text:
                parts = text.split(sep, 1)
                rem_clause = parts[0].strip()
                add_clause = parts[1].strip()
                break
        if rem_clause.startswith("remove "):
            rem_clause = rem_clause[7:].strip()

        removed_names = []
        kept_items = []
        rem_words = [w for w in re.findall(r"[a-z0-9]+", rem_clause) if len(w) > 2 and w not in ("burger", "pizza", "wali", "wala", "item", "mein", "special", "regular")]
        for it in cart["items"]:
            it_low = it["name"].lower()
            if rem_words and sum(1 for w in rem_words if w in it_low) >= max(1, len(rem_words) // 2):
                removed_names.append(it["name"])
            else:
                kept_items.append(it)

        if removed_names:
            cart["items"] = kept_items
            added_msg = ""
            if add_clause and any(w in add_clause for w in ["chahiye", "chiye", "shami", "shmai", "zinger", "pizza", "deal", "burger", "shawarma", "roll", "wrap", "fries"]):
                qty_m = re.search(r"\b(\d+)\b", add_clause)
                qty = int(qty_m.group(1)) if qty_m else (2 if re.search(r"\b(?:do|two)\b", add_clause) else 1)
                is_sp = "special" in add_clause or "sp" in add_clause.split()
                new_item = None
                if "shami" in add_clause or "shmai" in add_clause:
                    p = 150 if is_sp else 200
                    lbl = "Special" if is_sp else "Regular"
                    new_item = {"id": "b_anda_shami", "name": f"Anda Shami Burger ({lbl})", "price": p, "quantity": qty}
                elif "zinger" in add_clause:
                    p = 270 if is_sp else 350
                    lbl = "Special" if is_sp else "Regular"
                    new_item = {"id": "b_zinger", "name": f"Zinger Burger ({lbl})", "price": p, "quantity": qty}
                if new_item:
                    existing = next((i for i in cart["items"] if i["name"] == new_item["name"]), None)
                    if existing:
                        existing["quantity"] += qty
                    else:
                        cart["items"].append(new_item)
                    added_msg = f" aur *{qty}x {new_item['name']}* add kar diya hai"

            await save_cart(phone_number, cart)
            _, _, total = format_cart_summary(cart)
            if cart["items"]:
                summary_str = ", ".join([f"{i['quantity']}x {i['name']}" for i in cart["items"]])
                return f"*{', '.join(removed_names)}* cart se remove kar diya hai{added_msg}. ✅\nAb aapka cart: *{summary_str}* (Total Rs. {total:,}). Kya aap kuch aur add karna chahenge? 😊"
            return f"*{', '.join(removed_names)}* cart se remove kar diya hai. ✅ Ab aap kya order karna chahenge? 😊"

    # (Must check BEFORE the confirmation block so "nahi" doesn't get treated as a cancel)
    if cart.get("step") == "ask_upsell" and cart.get("items"):
        c_name, c_addr = extract_name_and_address(text)
        has_any_addr = bool(c_addr) or has_explicit_address or is_takeaway_text(text)
        if is_negative_or_done(text) and has_any_addr and not re.search(r"\bdeal\b", text):
            items_summary = ", ".join([f"{i['name']}" for i in cart.get("items", [])])
            _, _, total = format_cart_summary(cart)
            if is_takeaway_text(text):
                cart["order_type"] = "takeaway"
                cart["address"] = "Circular Road, Opp. Stylo Center, D.I. Khan (Takeaway / Self-Pickup 🛍️)"
                if c_name:
                    cart["customer_name"] = c_name
                cart["step"] = "ask_confirm"
                cart["awaiting_confirmation"] = True
                await save_cart(phone_number, cart)
                return f"Aapka order: *{items_summary}* (Takeaway). Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"
            else:
                cart["order_type"] = "delivery"
                active_addr = c_addr if c_addr else extract_clean_address(message_text)
                cart["address"] = active_addr
                if c_name:
                    cart["customer_name"] = c_name
                cart["step"] = "ask_confirm"
                cart["awaiting_confirmation"] = True
                await save_cart(phone_number, cart)
                return f"Aapka order: *{items_summary}*. Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

        if is_negative_or_done(text):
            cart["step"] = "ask_type_and_addr"
            await save_cart(phone_number, cart)
            return "Kya aapka order delivery ya takeaway hai? Aur apna naam aur address bata dein please? 📍"
        # If they added more items, fall through to normal item detection below

    # 0C. Check if customer is responding to: "Kya aapka order delivery ya takeaway hai? Aur apna naam aur address bata dein please? 📍"
    if cart.get("step") == "ask_type_and_addr" and cart.get("items"):
        items_summary = ", ".join([f"{i['name']}" for i in cart.get("items", [])])
        _, _, total = format_cart_summary(cart)

        if is_takeaway_text(text):
            cart["order_type"] = "takeaway"
            cart["address"] = "Circular Road, Opp. Stylo Center, D.I. Khan (Takeaway / Self-Pickup 🛍️)"
            c_name, _ = extract_name_and_address(text)
            if c_name:
                cart["customer_name"] = c_name
            elif not cart.get("customer_name"):
                cart["customer_name"] = customer_name
            cart["step"] = "ask_confirm"
            cart["awaiting_confirmation"] = True
            await save_cart(phone_number, cart)
            return f"Aapka order: *{items_summary}* (Takeaway). Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

        c_name, c_addr = extract_name_and_address(text)
        if c_name:
            cart["customer_name"] = c_name
        elif not cart.get("customer_name"):
            cart["customer_name"] = customer_name

        if is_delivery_choice_only(text) and not c_addr:
            cart["order_type"] = "delivery"
            await save_cart(phone_number, cart)
            return "Jee theek hai! Delivery ke liye please apna naam aur complete delivery address bata dein. 📍"

        active_addr = c_addr if c_addr else (extract_clean_address(message_text) if has_explicit_address else text.strip())
        cart["order_type"] = "delivery"
        cart["address"] = active_addr
        cart["step"] = "ask_confirm"
        cart["awaiting_confirmation"] = True
        await save_cart(phone_number, cart)
        return f"Aapka order: *{items_summary}*. Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

    # 0. Check if customer is responding to Order Confirmation ("Kya main aapka order confirm kar doon? 😊")
    if (cart.get("step") == "ask_confirm" or cart.get("awaiting_confirmation")) and cart.get("items"):
        confirm_words = [
            "yes", "y", "haan", "ha", "han", "confirm", "theek hai", "theek", "thik hai", "thik",
            "ji", "jee", "ji haan", "jee haan", "ok", "okay", "done", "bhej do", "bhej dein",
            "bhejo", "kar do", "kardo", "kar dein", "order kardo", "order kar dein", "final",
            "send", "ready", "confirm hai", "theek hay", "ha g", "haa", "g", "sahih"
        ]
        cancel_words = ["no", "n", "nahi", "nahin", "cancel", "mat karo", "rehne do", "chhor do", "cancle"]

        is_confirm = any(text == w or text.startswith(f"{w} ") or text.endswith(f" {w}") or f" {w} " in f" {text} " for w in confirm_words)
        is_cancel = any(text == w or text.startswith(f"{w} ") or text.endswith(f" {w}") or f" {w} " in f" {text} " for w in cancel_words)

        if is_confirm:
            order_id = f"#FE-{random.randint(1000, 9999)}"
            active_address = cart.get("address") or "Takeaway / Self-Pickup (Counter)"
            final_cust_name = cart.get("customer_name") or customer_name
            items_list, subtotal, total = format_cart_summary(cart)
            order_type = cart.get("order_type") or ("takeaway" if is_takeaway_text(active_address) else "delivery")
            slip_text = create_order_placement_slip(order_id, final_cust_name, phone_number, active_address, cart, order_type=order_type)
            order_details = {
                "order_id": order_id,
                "customer_name": final_cust_name,
                "customer_phone": format_phone_number(phone_number),
                "address": active_address,
                "items_list": items_list,
                "special_notes": cart.get("special_notes") or "",
                "subtotal": subtotal,
                "delivery_fee": 0,
                "total": total,
                "order_type": order_type,
                "slip": slip_text
            }
            cart["items"] = []
            cart["address"] = None
            cart["customer_name"] = None
            cart["special_notes"] = None
            cart["step"] = "idle"
            cart["awaiting_address"] = False
            cart["awaiting_confirmation"] = False
            await save_cart(phone_number, cart)
            return {
                "text": slip_text,
                "order_confirmed": True,
                "order_details": order_details
            }
        elif is_cancel:
            cart["items"] = []
            cart["address"] = None
            cart["customer_name"] = None
            cart["special_notes"] = None
            cart["step"] = "idle"
            cart["awaiting_address"] = False
            cart["awaiting_confirmation"] = False
            await save_cart(phone_number, cart)
            return f"Jee {customer_name}, aap ka order cancel kar diya gaya hai. Agar dobara kuch mangwana ho to batayein!"

    # 0B. Check if customer is responding to Upsell: "Kya aap kuch aur add karna chahenge? 😊"
    if cart.get("step") == "ask_upsell" and cart.get("items"):
        if is_negative_or_done(text) and not re.search(r"\bdeal\b", text):
            cart["step"] = "ask_type_and_addr"
            await save_cart(phone_number, cart)
            return "Kya aapka order delivery ya takeaway hai? Aur apna naam aur address bata dein please? 📍"

    # 0C. Check if customer is responding to: "Kya aapka order delivery ya takeaway hai? Aur apna naam aur address bata dein please? 📍"
    if cart.get("step") == "ask_type_and_addr" and cart.get("items"):
        items_summary = ", ".join([f"{i['name']}" for i in cart.get("items", [])])
        _, _, total = format_cart_summary(cart)

        if is_takeaway_text(text):
            cart["order_type"] = "takeaway"
            cart["address"] = "Circular Road, Opp. Stylo Center, D.I. Khan (Takeaway / Self-Pickup 🛍️)"
            c_name, _ = extract_name_and_address(text)
            if c_name:
                cart["customer_name"] = c_name
            elif not cart.get("customer_name"):
                cart["customer_name"] = customer_name
            cart["step"] = "ask_confirm"
            cart["awaiting_confirmation"] = True
            await save_cart(phone_number, cart)
            return f"Aapka order: *{items_summary}* (Takeaway). Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

        c_name, c_addr = extract_name_and_address(text)
        if c_name:
            cart["customer_name"] = c_name
        elif not cart.get("customer_name"):
            cart["customer_name"] = customer_name

        if is_delivery_choice_only(text) and not c_addr:
            cart["order_type"] = "delivery"
            await save_cart(phone_number, cart)
            return "Jee theek hai! Delivery ke liye please apna naam aur complete delivery address bata dein. 📍"

        active_addr = c_addr if c_addr else (extract_clean_address(message_text) if has_explicit_address else text.strip())
        cart["order_type"] = "delivery"
        cart["address"] = active_addr
        cart["step"] = "ask_confirm"
        cart["awaiting_confirmation"] = True
        await save_cart(phone_number, cart)
        return f"Aapka order: *{items_summary}*. Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

    # 1. Greetings ("hi", "hello", "salam", "aoa", "hey")
    greetings = [
        "hi", "hello", "salam", "assalam o alaikum", "assalam alaikum", "asalam alaikum",
        "asalam o alaikum", "aoa", "hey", "start", "slam", "adaab", "kia hal hai",
        "kya haal hai", "kese ho", "kaisay ho", "kia hal", "kya hal"
    ]
    if any(text == g or text.startswith(f"{g} ") or text.endswith(f" {g}") for g in greetings):
        return f"Assalam-o-Alaikum {customer_name}! Cherry Peri Fast Food mein khush amdeed. Aaj kya mangwayein ge aap?"

    # 2. Specific Item Price & Large Quantity Math Inquiries
    # (e.g. "Chicken Tikka (Leg/Breast ki price", "deal 21 ki price", "5 zinger burgers kitne ke hain")
    price_reply = analyze_item_price_and_calc(text)
    if price_reply:
        return price_reply

    # 3. Generic Menu Request / Food List Inquiry
    menu_inquiry_patterns = [
        r"\b(?:menu|mainue|manu|card|catalog|catalogue|rate\s*list|price\s*list)\b",
        r"\b(?:tasveer|tasweer|picture|pictures|pics|pic|photos|photo)\b",
        r"\b(?:kya|kia)\s+.*(?:cheezen|cheezain|cheezein|chizen|chizain|cheez|items|khana)\b",
        r"\b(?:cheezen|cheezain|cheezein|chizen|chizain)\s+.*(?:hain|hein|kya|kia)\b",
        r"\b(?:kya|kia)\s+(?:kya|kia|hai|hay|kuch|options|milta)\b",
        r"\b(?:kya|kia)\s+available\b",
        r"\b(?:show|send|bhejo|bhejein|dikhao|dikhayein)\s+.*(?:menu|list|card|rates)\b",
    ]
    is_menu_inquiry = (
        any(bool(re.search(pat, text)) for pat in menu_inquiry_patterns)
        or any(k in text for k in ["menu", "rate list", "price list", "tasveer", "tasweer", "kya hai", "kia hai", "kya kya", "kia kia", "cheezen", "cheezain", "cheezein"])
    )
    if is_menu_inquiry:
        return get_human_menu_text()

    # 4. Category Overview Inquiries
    if any(k in text for k in ["koi deal", "deals kya", "deals batao", "special deals", "deal konsi", "konsi deal", "viral deal"]):
        return (
            "🌟 *Cherry Peri — Amazing Deals (1 to 26):*\n\n"
            "• *Deal 1* (Rs. 800): 1 Small Pizza + 1 Zinger Burger + 1L Drink\n"
            "• *Deal 3* (Rs. 900): 2 Zinger Burger + 2 Chicken Shawarma + 1L Drink\n"
            "• *Deal 11* (Rs. 1,400): 5 Zinger Burger + 1.5L Drink\n"
            "• *Deal 21* (Rs. 400): 1 Zinger Burger + Fries + 1 Regular Drink\n"
            "• *Deal 22* (Rs. 2,200): 2 Large Pizza + 1.5L Drink\n\n"
            "Deals 1 se 26 ki complete photos dekhne ke liye *deals photo* likhein!"
        )

    # 2B. Generic Pizza Inquiry (e.g. "pizza chahiye", "pizza", "pizza order karna hai")
    if any(text == p for p in ["pizza", "pizza chahiye", "pizzas", "pizza order karna hai"]) or bool(re.search(r"\bpizza\s*(?:chahiye|mangwana|khana|lena|dein)\b", text)):
        if not any(kw in text for kw in ["tikka", "fajita", "malai", "tandoori", "spicy", "bihari", "bbq", "cheese", "square"]):
            return (
                "Aapko kaunsa pizza flavor aur kis size mein chahiye? Humare paas yeh options dastiyab hain: 🍕\n\n"
                "1️⃣ *Chicken Tikka Pizza* — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
                "2️⃣ *Chicken Fajita Pizza* — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
                "3️⃣ *Malai Boti Special* — Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)\n"
                "4️⃣ *Tandoori Pizza* — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
                "5️⃣ *Hot N Spicy Pizza* — Rs. 450 (S), Rs. 750 (M), Rs. 1,100 (L), Rs. 1,700 (XL)\n"
                "6️⃣ *Bihari Kabab Special* — Rs. 600 (S), Rs. 950 (M), Rs. 1,300 (L), Rs. 2,000 (XL)\n\n"
                "Aap kaunsa pizza aur kis size ka order karna chahenge? 😊"
            )

    if any(k in text for k in ["pizza flavors", "pizza flavor", "konsa pizza", "kaunsa pizza", "pizza options", "pizza menu", "pizza rates"]):
        return (
            "🍕 *Cherry Peri Pizza Flavors & Rates:*\n\n"
            "🔥 *Regular Flavors:* Tikka, Fajita, Tandoori, BBQ, Hot N Spicy, Cheese Lover\n"
            "  Small: Rs. 450 | Medium: Rs. 750 | Large: Rs. 1,100 | Family: Rs. 1,700\n\n"
            "👑 *Special Flavors:* Malai Boti, Cherry Peri Special, Bihari Kabab\n"
            "  Small: Rs. 600 | Medium: Rs. 950 | Large: Rs. 1,300 | Family: Rs. 2,000\n"
            "• Square Pizza: Rs. 1,050"
        )

    if any(k in text for k in ["burger menu", "burgers kya", "konsa burger", "burger options"]):
        return (
            "🍔 *Cherry Peri Burgers:*\n\n"
            "• Zinger Burger: Regular Rs. 350 | Special Rs. 270\n"
            "• Double Decker Zinger: Regular Rs. 500 | Special Rs. 450\n"
            "• Jaddah Special Zinger: Rs. 500\n"
            "• Chicken Anda Burger: Regular Rs. 320 | Special Rs. 260\n"
            "• Double Anda Burger: Regular Rs. 270 | Special Rs. 220\n"
            "• Chicken Burger: Regular Rs. 270 | Special Rs. 220\n"
            "• Chapli Burger: Regular Rs. 250 | Special Rs. 200\n"
            "• Anda Shami Burger: Regular Rs. 200 | Special Rs. 150"
        )

    if any(k in text for k in ["delivery charges", "delivery fee", "rider charges", "delivery free", "free delivery", "delivery kitni"]):
        return "Delivery charges location aur distance ke mutabiq rider delivery ke waqt collect karega. 🛵"

    # 4. View Cart / Total Bill
    if any(k in text for k in ["cart", "bill", "mera order", "total kitna", "basket", "kitne huwe", "kitne huway", "kitne paise", "total bill", "kitna bana", "kitna bill"]) and not any(k in text for k in ["clear", "cancel", "khatam"]):
        if not cart.get("items"):
            return f"Cart khali hai. Kya order karna chahenge?"
        _, _, total = format_cart_summary(cart)
        return f"Total bill Rs. {total} hai. Delivery address send karein."

    # 5. Clear / Cancel Cart
    if any(k in text for k in ["clear", "cancel", "khali", "delete", "nhi chahiye", "nahi chahiye", "band karo", "rehne do", "cancel order", "khatam"]):
        cart["items"] = []
        cart["address"] = None
        cart["awaiting_address"] = False
        await save_cart(phone_number, cart)
        return f"Theek hai, aapka order cancel kar diya gaya."

    # 6. Location / Timings / Payments
    is_asking_restaurant_location = (
        any(k in text for k in ["dukan kahan", "shop kahan", "restaurant kahan", "kahan par hai", "kahan hai", "location kya", "kidhar hai", "kidhar ho", "kaha par hai"])
        or (any(k in text for k in ["location", "address", "adrs"]) and any(k in text for k in ["aapki", "apki", "kya", "batao", "bataen", "bataein", "shop", "restaurant"]) and not any(k in text for k in ["delivery", "mera", "meri", "subhan", "mod", "mor", "road", "gali"]))
    )
    if is_asking_restaurant_location:
        return "Opposite Stylo Shopping Center, Circular Road, D.I. Khan par hamara restaurant hai."

    if any(k in text for k in ["timing", "timings", "time", "kab tak", "open", "khula", "band", "close", "khulta", "kab band"]):
        return "Rozana dopehar 12:00 se raat 1:00 tak open hain."

    if any(k in text for k in ["payment", "payments", "pesay", "paise", "easypaisa", "easy paisa", "jazzcash", "jazz cash", "card", "online transfer", "account number"]):
        return "Cash on Delivery aur Easypaisa (0341-5531083 — Rashid Naveed) dono accept karte hain."

    # 6. Parse Food Items (Pizzas, Deals 1-26, Burgers, Shawarma, Paratha Rolls, etc.)
    found_items = []

    # ─────────────────────────────────────────────
    # A. 🌟 Amazing Deals 1 to 26 Parser
    # ─────────────────────────────────────────────
    DEALS_DATA = {
        1: {"name": "Deal 1 (1 Small Pizza + 1 Zinger Burger + 1L Drink)", "price": 800},
        2: {"name": "Deal 2 (2 Chicken Shawarma + 2 Chicken Paratha Roll + 1L Drink)", "price": 820},
        3: {"name": "Deal 3 (2 Zinger Burger + 2 Chicken Shawarma + 1L Drink)", "price": 900},
        4: {"name": "Deal 4 (2 Zinger + 1 Omelette Burger + 1 Shawarma + 1L Drink)", "price": 1000},
        5: {"name": "Deal 5 (10 Hot Wings + 10 Nuggets + 1L Drink)", "price": 940},
        6: {"name": "Deal 6 (1 Small Pizza + 2 Zinger + 1 Zinger Shawarma + 1L Drink)", "price": 1000},
        7: {"name": "Deal 7 (2 Small Pizza + 1L Drink)", "price": 950},
        8: {"name": "Deal 8 (1 Medium Pizza + 1 Chapli Burger + 5 Nuggets + 1L Drink)", "price": 1200},
        9: {"name": "Deal 9 (10 Nuggets + 2 Zinger Paratha + 2 Zinger Shawarma + 1L Drink)", "price": 1400},
        10: {"name": "Deal 10 (1 Small Pizza + 1 Zinger + 10 Hot Wings + 1L Drink)", "price": 1250},
        11: {"name": "Deal 11 (5 Zinger Burger + 1.5L Drink)", "price": 1400},
        12: {"name": "Deal 12 (3 Zinger Burger + 3 Zinger Shawarma + 1L Drink)", "price": 1500},
        13: {"name": "Deal 13 (2 Small Pizza + 5 Hot Wings + 1.5L Drink)", "price": 1250},
        14: {"name": "Deal 14 (1 Medium Pizza + 10 Hot Wings + 5 Nuggets + 1L Drink)", "price": 1450},
        15: {"name": "Deal 15 (2 Small Pizza + 2 Zinger Burger + 1.5L Drink)", "price": 1520},
        16: {"name": "Deal 16 (2 Medium Pizza + 1L Drink)", "price": 1550},
        17: {"name": "Deal 17 (5 Zinger Burger + 10 Hot Wings + 1L Drink)", "price": 1850},
        18: {"name": "Deal 18 (1 Large Pizza + 1 Zinger + 1 Shawarma + 5 Wings + 1.5L Drink)", "price": 1900},
        19: {"name": "Deal 19 (1 Large Pizza + 1 Zinger Paratha + 10 Wings + 1.5L Drink)", "price": 1900},
        20: {"name": "Deal 20 (1 Large Pizza + 1 Medium Pizza + 1.5L Drink)", "price": 1900},
        21: {"name": "Deal 21 (1 Zinger Burger + Fries + 1 Regular Drink)", "price": 400},
        22: {"name": "Deal 22 (2 Large Pizza + 1.5L Drink)", "price": 2200},
        23: {"name": "Deal 23 (1 Small Pizza + 1 Medium Pizza + 1.5L Drink)", "price": 1250},
        24: {"name": "Deal 24 (1 Large Pizza + 10 Hot Wings + 10 Nuggets + 1.5L Drink)", "price": 2000},
        25: {"name": "Deal 25 (5 Zinger Shawarma + 10 Wings + 1.5L Drink)", "price": 1600},
        26: {"name": "Deal 26 (5 Zinger Shawarma + 1.5L Drink)", "price": 1180},
    }

    # ─────────────────────────────────────────────
    # A0. Numbered Choice Selection (Burger or Pizza from previous menu prompt)
    # ─────────────────────────────────────────────
    choice_num = extract_choice_number(text)
    browsing_cat = cart.get("browsing_category")
    if choice_num is not None:
        if (browsing_cat == "burger" or "burger" in text) and choice_num in NUMBERED_BURGERS:
            b_info = NUMBERED_BURGERS[choice_num]
            is_sp = "special" in text
            b_price = b_info["special_price"] if is_sp else b_info["price"]
            b_name = f"{b_info['name']} (Special)" if is_sp else b_info["name"]
            found_items.append({
                "id": b_info["id"],
                "name": b_name,
                "price": b_price,
                "quantity": 1
            })
            cart.pop("browsing_category", None)
        elif (browsing_cat == "shawarma" or "shawarma" in text or "shwarma" in text) and choice_num in NUMBERED_SHAWARMAS:
            sh_info = NUMBERED_SHAWARMAS[choice_num]
            is_sp = "special" in text
            sh_price = sh_info["special_price"] if is_sp else sh_info["price"]
            sh_name = f"{sh_info['name']} (Special)" if is_sp else (f"{sh_info['name']} (Regular)" if sh_info.get("has_types") else sh_info["name"])
            found_items.append({
                "id": sh_info["id"],
                "name": sh_name,
                "price": sh_price,
                "quantity": 1
            })
            cart.pop("browsing_category", None)
        elif (browsing_cat == "pizza" or "pizza" in text) and choice_num in NUMBERED_PIZZAS:
            p_info = NUMBERED_PIZZAS[choice_num]
            found_items.append({
                "id": p_info["id"],
                "name": p_info["name"],
                "price": p_info["price"],
                "quantity": 1
            })
            cart.pop("browsing_category", None)

    deal_match = None
    if not found_items:
        deal_match = re.search(r"\b(?:deal|del|dele)\s*(?:no\.?|number|num)?\s*(\d{1,2})\b", text) or re.search(r"\b(\d{1,2})\s*(?:number|no\.?)?\s*deal\b", text) or (choice_num is None and re.search(r"\bd\s*(\d{1,2})\b", text))
    if deal_match:
        d_num = int(deal_match.group(1))
        if d_num in DEALS_DATA:
            qty = 1
            qty_m = re.search(r"\b(\d+)\s*(?:x\s*)?deal", text)
            if qty_m:
                qty = int(qty_m.group(1))
            elif re.search(r"\b(?:do|two)\s+(?:x\s*)?deal", text) or re.search(r"\bdeal\s*\d+\s*(?:do|two)\b", text):
                qty = 2
            elif re.search(r"\b(?:teen|three)\s+(?:x\s*)?deal", text) or re.search(r"\bdeal\s*\d+\s*(?:teen|three)\b", text):
                qty = 3
            elif re.search(r"\b(?:char|four)\s+(?:x\s*)?deal", text) or re.search(r"\bdeal\s*\d+\s*(?:char|four)\b", text):
                qty = 4
            deal_info = DEALS_DATA[d_num]
            found_items.append({
                "id": f"deal_{d_num}",
                "name": deal_info["name"],
                "price": deal_info["price"],
                "quantity": qty
            })

    # ─────────────────────────────────────────────
    # B. 🍕 Pizzas (Any Flavor & Sizing)
    # ─────────────────────────────────────────────
    explicit_size_tuple = None
    if any(s in text for s in ["family", "extra large", "xl", "xlarge", "17 inch", "17\""]) or re.search(r"\b(?:17|xl|\(xl\))\b", text):
        explicit_size_tuple = ("family", "Family")
    elif any(s in text for s in ["large", "bada", "badi", "11 inch", "11\"", "13 inch", "13\""]) or re.search(r"\b(?:11|13|l|\(l\))\b", text):
        explicit_size_tuple = ("large", "Large")
    elif any(s in text for s in ["small", "personal", "chota", "choti", "6 inch", "6\""]) or re.search(r"\b(?:6|s|\(s\))\b", text):
        explicit_size_tuple = ("small", "Small")
    elif any(s in text for s in ["medium", "darmiyana", "darmiyani", "9 inch", "9\""]) or re.search(r"\b(?:9|m|\(m\))\b", text):
        explicit_size_tuple = ("medium", "Medium")
    elif "square" in text:
        explicit_size_tuple = ("square", "Square")

    if explicit_size_tuple:
        size_selected, size_label = explicit_size_tuple
        cart["pending_pizza_size"] = size_selected
        cart["pending_pizza_size_label"] = size_label
    elif cart.get("pending_pizza_size"):
        size_selected = cart["pending_pizza_size"]
        size_label = cart.get("pending_pizza_size_label", "Medium")
    else:
        size_selected = None
        size_label = None

    PIZZA_CATALOG = [
        {"id": "sp_malaiboti", "name": "Malai Boti Special Pizza", "is_special": True, "keywords": ["malai boti", "malai botti", "malaiboti", "malai pizza"]},
        {"id": "sp_cherryperi", "name": "Cherry Peri Special Pizza", "is_special": True, "keywords": ["cherry peri special", "cherry peri pizza", "special pizza", "cherry peri"]},
        {"id": "sp_bihari", "name": "Bihari Kabab Special Pizza", "is_special": True, "keywords": ["bihari kabab", "bihari", "behari"]},
        {"id": "p_fajita", "name": "Chicken Fajita Pizza", "is_special": False, "keywords": ["fajita", "fajitha", "fajeeta", "fajeta", "chicken fajita"]},
        {"id": "p_tikka", "name": "Chicken Tikka Pizza", "is_special": False, "keywords": ["tikka", "tika", "chicken tikka", "teeka", "tikka pizza"]},
        {"id": "p_tandoori", "name": "Tandoori Pizza", "is_special": False, "keywords": ["tandoori", "tandori", "tanduri"]},
        {"id": "p_hotnspicy", "name": "Hot N Spicy Pizza", "is_special": False, "keywords": ["hot n spicy", "hot spicy", "hot and spicy"]},
        {"id": "p_bbq", "name": "BBQ Pizza", "is_special": False, "keywords": ["bbq", "barbeque", "bar b q"]},
        {"id": "p_cheese", "name": "Cheese Lover Pizza", "is_special": False, "keywords": ["cheese lover", "cheeselover"]},
        {"id": "p_square", "name": "Square Pizza", "is_special": False, "is_square": True, "keywords": ["square pizza", "square"]},
    ]

    # Only parse standalone pizzas if not already matched as a deal component
    if not found_items:
        matched_p_def = None
        for p_def in PIZZA_CATALOG:
            if any(kw in text for kw in p_def["keywords"]):
                matched_p_def = p_def
                break

        if not matched_p_def and ("pizza" in text or "piza" in text):
            # Generic pizza mentioned
            matched_p_def = {"id": "p_gen", "name": "Chicken Pizza", "is_special": "special" in text, "keywords": ["pizza"]}

        if matched_p_def:
            if matched_p_def.get("is_square"):
                found_items.append({"id": "pz_square", "name": "Square Pizza", "price": 1050, "quantity": 1})
            elif size_selected:
                qty = 1
                pattern = r"(\d+)\s*(?:x\s*)?(?:" + "|".join(re.escape(k) for k in matched_p_def["keywords"]) + ")"
                m = re.search(pattern, text)
                if m:
                    qty = int(m.group(1))
                elif any(w in text for w in ["do ", "2 ", " 2", "two "]):
                    qty = 2
                elif any(w in text for w in ["teen ", "3 ", " 3", "three "]):
                    qty = 3

                # Pricing: Regular (Small 450, Medium 750, Large 1100, Family 1700)
                # Special (Small 600, Medium 950, Large 1300, Family 2000)
                if matched_p_def.get("is_special"):
                    price_map = {"small": 600, "medium": 950, "large": 1300, "family": 2000}
                else:
                    price_map = {"small": 450, "medium": 750, "large": 1100, "family": 1700}

                price = price_map.get(size_selected, 750)
                item_name = f"{matched_p_def['name']} ({size_label})"
                found_items.append({"id": f"{matched_p_def['id']}_{size_selected}", "name": item_name, "price": price, "quantity": qty})

                cart["pending_pizza_size"] = None
                cart["pending_pizza_size_label"] = None
                cart["pending_pizza_flavor"] = None
            else:
                cart["pending_pizza_flavor"] = matched_p_def["id"]
                await save_cart(phone_number, cart)
                return f"Jee {customer_name}, {matched_p_def['name']} mein kaunsa size chahiye? Small (Rs. 450), Medium (Rs. 750), Large (Rs. 1,100) ya Family (Rs. 1,700)?"

    # ─────────────────────────────────────────────
    # C. 🍔 Burgers, Shawarmas, Paratha Rolls & Fast Food Items
    # ─────────────────────────────────────────────
    OTHER_ITEMS = [
        # Burgers
        {"id": "b_double_decker", "keywords": ["double decker", "double decker zinger"], "name": "Double Decker Zinger Burger", "price": 500},
        {"id": "b_jaddah_zinger", "keywords": ["jaddah special zinger", "jaddah zinger"], "name": "Jaddah Special Zinger Burger", "price": 500},
        {"id": "b_zinger", "keywords": ["zinger burger", "chiken zinger", "chicken zinger", "zinger"], "name": "Zinger Burger", "price": 350},
        {"id": "b_pizza_burger", "keywords": ["pizza burger"], "name": "Pizza Burger", "price": 400},
        {"id": "b_sadah_band", "keywords": ["sadah band", "sada band"], "name": "Sadah Band Zinger Burger", "price": 350},
        {"id": "b_chicken_anda", "keywords": ["chicken anda burger", "chicken egg burger"], "name": "Chicken Anda Burger", "price": 320},
        {"id": "b_chicken_omelette", "keywords": ["chicken omelette burger", "omelette burger", "omlet burger"], "name": "Chicken Omelette Burger", "price": 260},
        {"id": "b_double_anda", "keywords": ["double anda burger", "double egg burger"], "name": "Double Anda Burger", "price": 270},
        {"id": "b_chicken", "keywords": ["chicken burger"], "name": "Chicken Burger", "price": 270},
        {"id": "b_chapli", "keywords": ["chapli burger", "chapali burger"], "name": "Chapli Burger", "price": 250},
        {"id": "b_patty", "keywords": ["patty burger", "pety burger"], "name": "Patty Burger", "price": 250},
        {"id": "b_anda_shami", "keywords": ["anda shami", "shami burger", "anda burger"], "name": "Anda Shami Burger", "price": 200},

        # Shawarmas
        {"id": "sh_zinger_platter", "keywords": ["zinger platter", "zinger platter shawarma"], "name": "Zinger Platter Shawarma", "price": 450},
        {"id": "sh_chicken_platter", "keywords": ["chicken platter", "platter shawarma"], "name": "Chicken Platter Shawarma", "price": 400},
        {"id": "sh_zinger", "keywords": ["zinger shawarma", "zinger shwarma"], "name": "Zinger Shawarma", "price": 300},
        {"id": "sh_tikka", "keywords": ["tikka shawarma"], "name": "Tikka Shawarma", "price": 300},
        {"id": "sh_malai", "keywords": ["malai boti shawarma", "malai shawarma"], "name": "Malai Boti Shawarma", "price": 300},
        {"id": "sh_double_kabab", "keywords": ["double kabab shawarma"], "name": "Double Kabab Shawarma", "price": 250},
        {"id": "sh_kabab_chicken", "keywords": ["kabab chicken shawarma"], "name": "Kabab Chicken Shawarma", "price": 250},
        {"id": "sh_chicken", "keywords": ["chicken shawarma", "shawarma", "shwarma"], "name": "Chicken Shawarma", "price": 200},
        {"id": "sh_single_kabab", "keywords": ["single kabab shawarma", "kabab shawarma"], "name": "Single Kabab Shawarma", "price": 190},
        {"id": "sh_crunchy", "keywords": ["crunchy shawarma", "krunch shawarma"], "name": "Crunchy Shawarma", "price": 150},

        # Paratha Rolls
        {"id": "pr_pizza", "keywords": ["pizza paratha"], "name": "Pizza Paratha", "price": 500},
        {"id": "pr_jaddah", "keywords": ["jaddah paratha", "jaddah special paratha"], "name": "Jaddah Special Paratha Roll", "price": 500},
        {"id": "pr_shapata", "keywords": ["shahi roll", "shapata roll", "shapata"], "name": "Shapata / Shahi Paratha Roll", "price": 500},
        {"id": "pr_malai", "keywords": ["malai boti paratha", "malai paratha"], "name": "Malai Boti Paratha Roll", "price": 350},
        {"id": "pr_tikka", "keywords": ["tikka paratha", "tikka roll"], "name": "Tikka Paratha Roll (Special)", "price": 230},
        {"id": "pr_zinger", "keywords": ["zinger paratha", "zinger roll"], "name": "Zinger Paratha Roll", "price": 350},
        {"id": "pr_chicken", "keywords": ["chicken paratha roll", "chicken roll", "paratha roll"], "name": "Chicken Paratha Roll", "price": 300},
        {"id": "pr_kabab", "keywords": ["kabab paratha roll", "kabab roll"], "name": "Kabab Paratha Roll", "price": 300},

        # Wraps
        {"id": "wr_jaddah", "keywords": ["jaddah wrap", "jaddah special wrap"], "name": "Jaddah Special Wrap", "price": 500},
        {"id": "wr_tikka", "keywords": ["tikka wrap", "tikka boti wrap"], "name": "Tikka Boti Wrap", "price": 400},
        {"id": "wr_malai", "keywords": ["malai wrap", "malai boti wrap"], "name": "Malai Boti Wrap", "price": 400},
        {"id": "wr_zinger", "keywords": ["zinger wrap"], "name": "Zinger Wrap", "price": 350},
        {"id": "wr_cheese", "keywords": ["chicken cheese wrap", "cheese wrap"], "name": "Chicken Cheese Wrap", "price": 300},

        # Pastas
        {"id": "pas_crunchy", "keywords": ["crunchy pasta"], "name": "Crunchy Pasta (Large)", "price": 550},
        {"id": "pas_cheese", "keywords": ["chicken cheese pasta", "cheese pasta", "pasta"], "name": "Chicken Cheese Pasta (Large)", "price": 500},

        # Sandwiches
        {"id": "sw_grill", "keywords": ["grill sandwich"], "name": "Grill Sandwich", "price": 350},
        {"id": "sw_cheese", "keywords": ["chicken cheese sandwich"], "name": "Chicken Cheese Sandwich", "price": 300},
        {"id": "sw_club", "keywords": ["chicken club sandwich", "club sandwich", "sandwich"], "name": "Chicken Club Sandwich", "price": 300},
        {"id": "sw_egg", "keywords": ["anda sandwich", "egg sandwich"], "name": "Anda Sandwich", "price": 150},

        # Fries
        {"id": "fr_loaded", "keywords": ["loaded fries", "loaded cheese fries"], "name": "Loaded Fries", "price": 400},
        {"id": "fr_cheese", "keywords": ["cheese fries"], "name": "Cheese Fries", "price": 350},
        {"id": "fr_masala", "keywords": ["masala fries"], "name": "Masala Fries", "price": 250},
        {"id": "fr_french", "keywords": ["french fries", "fries", "chips"], "name": "French Fries", "price": 200},

        # Wings & Nuggets
        {"id": "w_hot_10", "keywords": ["10 hot wings", "10 wings", "hot wings"], "name": "Hot Wings (10 Pcs)", "price": 460},
        {"id": "w_hot_5", "keywords": ["5 hot wings", "5 wings"], "name": "Hot Wings (5 Pcs)", "price": 250},
        {"id": "ng_10", "keywords": ["10 nuggets", "nuggets"], "name": "Nuggets (10 Pcs)", "price": 400},
        {"id": "ng_5", "keywords": ["5 nuggets"], "name": "Nuggets (5 Pcs)", "price": 200},
        {"id": "b_zinger_piece", "keywords": ["zinger piece", "piece", "broast piece"], "name": "Zinger Piece", "price": 180},
    ]

    # Only look for standalone items if deal wasn't the main intent or alongside deal
    for item_def in OTHER_ITEMS:
        # Prevent false positives if dealing with deals (e.g. "deal 1" having "zinger" in desc)
        if deal_match and item_def["id"] in ["b_zinger", "sh_chicken", "fr_french", "w_hot_10"]:
            continue
        if any(kw in text for kw in item_def["keywords"]):
            qty = 1
            pattern = r"(\d+)\s*(?:x\s*)?(?:" + "|".join(re.escape(k) for k in item_def["keywords"]) + ")"
            m = re.search(pattern, text)
            if m:
                qty = int(m.group(1))
            elif any(w in text for w in ["do ", "2 ", " 2", "two "]):
                qty = 2
            elif any(w in text for w in ["teen ", "3 ", " 3", "three "]):
                qty = 3
            found_items.append({"id": item_def["id"], "name": item_def["name"], "price": item_def["price"], "quantity": qty})

    # C. Address Keywords & Local Landmarks Check
    ADDRESS_KEYWORDS = [
        "house", "street", "gali", "mohalla", "road", "near", "dikhan", "d.i. khan", "d.i.khan",
        "chowk", "chuk", "chashma", "cantt", "mor", "mod", "muryali", "muaryali", "bazar", "bazaar",
        "colony", "town", "pull", "pul", "ada", "adda", "addah", "kareeb", "opp", "opposite",
        "flat", "floor", "ward", "chak", "hospital", "university", "college", "stop", "market",
        "plaza", "gate", "darwaza", "village", "gaon", "shop", "topanwala", "bannu", "multan",
        "circular", "chungi", "grid"
    ]
    has_explicit_address = any(k in text for k in ADDRESS_KEYWORDS) or bool(re.search(r"\b(?:on|pe|par|near)\s+[a-z0-9]", text))

    # If an address is provided in this turn, record it immediately in the cart
    if has_explicit_address:
        candidate_addr = extract_clean_address(message_text)
        if candidate_addr:
            cart["address"] = candidate_addr
            await save_cart(phone_number, cart)

    # Food or size detection (to distinguish food/size instructions from addresses)
    is_food_or_size = (
        any(k in text for k in [
            "pizza", "burger", "deal", "broast", "wings", "fries", "coke", "drink", "bottle",
            "tikka", "tika", "teeka", "fajita", "fajitha", "fajeeta", "malai", "boti", "botti",
            "tandoori", "tandori", "bihari", "mughlai", "supreme", "zinger", "afghani",
            "spin roll", "roll", "shawarma", "paratha", "kabab", "stuffer", "crown"
        ])
        or bool(re.search(r"\b(17|13|9|6|xl|large|medium|small|personal|family)\b", text))
    )

    # If customer only sent a size (e.g. "17", "13", "large", "xl") and already has a pizza in cart:
    is_size_specified = (
        any(s in text for s in ["extra large", "xl", "xlarge", "large", "medium", "personal", "small", "family"])
        or bool(re.search(r"\b(17|13|9|6)\b", text))
    )
    if not found_items and is_size_specified and cart.get("items"):
        for itm in cart["items"]:
            base_p_def = next((p for p in PIZZA_CATALOG if itm["id"].startswith(p["id"])), None)
            if base_p_def:
                item_info = all_items_map.get(base_p_def["id"], {})
                prices = item_info.get("prices", {})
                new_price = prices.get(size_selected, base_p_def["default_price"])
                itm["id"] = f"{base_p_def['id']}_{size_selected}"
                itm["name"] = f"{base_p_def['name']} ({size_label})"
                itm["price"] = new_price
                found_items.append(itm)
                break

    # If food items found in message:
    if found_items:
        for f_item in found_items:
            # If item is a pizza, check if customer is updating size of existing pizza
            base_id = f_item["id"].rsplit("_", 1)[0]
            existing_diff_size = next((i for i in cart["items"] if i["id"].rsplit("_", 1)[0] == base_id), None)
            if existing_diff_size:
                cart["items"].remove(existing_diff_size)
                cart["items"].append(f_item)
            else:
                existing = next((i for i in cart["items"] if i["id"] == f_item["id"]), None)
                if existing:
                    existing["quantity"] += f_item["quantity"]
                else:
                    cart["items"].append(f_item)

        items_summary = ", ".join([f"{i['quantity']}x {i['name']}" for i in cart["items"]])

        # Check if customer already specified takeaway or delivery address in this message:
        if is_takeaway_text(text):
            cart["order_type"] = "takeaway"
            cart["address"] = "Circular Road, Opp. Stylo Center, D.I. Khan (Takeaway / Self-Pickup 🛍️)"
            c_name, _ = extract_name_and_address(text)
            if c_name:
                cart["customer_name"] = c_name
            elif not cart.get("customer_name"):
                cart["customer_name"] = customer_name
            cart["step"] = "ask_confirm"
            cart["awaiting_confirmation"] = True
            await save_cart(phone_number, cart)
            items_summary = ", ".join([f"{i['name']}" for i in cart["items"]])
            _, _, total = format_cart_summary(cart)
            return f"Aapka order: *{items_summary}* (Takeaway). Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

        if has_explicit_address:
            c_name, c_addr = extract_name_and_address(text)
            if c_name:
                cart["customer_name"] = c_name
            elif not cart.get("customer_name"):
                cart["customer_name"] = customer_name
            active_addr = c_addr if c_addr else extract_clean_address(message_text)
            cart["order_type"] = "delivery"
            cart["address"] = active_addr
            cart["step"] = "ask_confirm"
            cart["awaiting_confirmation"] = True
            await save_cart(phone_number, cart)
            items_summary = ", ".join([f"{i['name']}" for i in cart["items"]])
            _, _, total = format_cart_summary(cart)
            return f"Aapka order: *{items_summary}*. Total Rs. {total}. Kya main aapka order confirm kar doon? 😊"

        # Standard Step 2: Upsell ("Kya aap kuch aur add karna chahenge? 😊")
        cart["step"] = "ask_upsell"
        await save_cart(phone_number, cart)
        just_added = ", ".join([f"{i['name']}" for i in found_items])
        return f"Aapne *{just_added}* order kiya hai. Kya aap kuch aur add karna chahenge? 😊"

    # D1. Customer Chose Takeaway for Existing Cart Items -> Show Takeaway Summary & Ask Confirmation
    if cart.get("items") and is_takeaway_text(text):
        cart["order_type"] = "takeaway"
        cart["address"] = "Takeaway / Self-Pickup (Counter)"
        cart["awaiting_order_type"] = False
        cart["awaiting_address"] = False
        cart["awaiting_confirmation"] = True
        summary_text = create_order_summary_slip(customer_name, phone_number, cart["address"], cart, order_type="takeaway")
        await save_cart(phone_number, cart)
        return {
            "text": summary_text,
            "order_confirmed": False
        }

    # D2. Customer Chose Delivery Only (without address) -> Ask for Delivery Address
    if cart.get("items") and is_delivery_choice_only(text):
        cart["order_type"] = "delivery"
        cart["awaiting_order_type"] = False
        cart["awaiting_address"] = True
        await save_cart(phone_number, cart)
        return f"Jee theek hai! Delivery ke liye please apna complete delivery address send kar dein."

    # D3. Address Provided for Existing Cart Items -> Show Delivery Summary & Ask Confirmation
    is_waiting_for_addr = cart.get("awaiting_address", False) or cart.get("awaiting_order_type", False)
    valid_address_provided = has_explicit_address or (
        is_waiting_for_addr
        and not is_food_or_size
        and not is_takeaway_text(text)
        and not is_delivery_choice_only(text)
        and len(text.strip()) >= 3
    )

    if cart.get("items") and valid_address_provided:
        delivery_addr = extract_clean_address(message_text) if has_explicit_address else message_text
        cart["order_type"] = "delivery"
        cart["address"] = delivery_addr
        cart["awaiting_order_type"] = False
        cart["awaiting_address"] = False
        cart["awaiting_confirmation"] = True
        summary_text = create_order_summary_slip(customer_name, phone_number, delivery_addr, cart, order_type="delivery")
        await save_cart(phone_number, cart)

        return {
            "text": summary_text,
            "order_confirmed": False
        }

    # E0. Customer Feedback / Complaint (taste, quality, late, cold) -> Apologize without sharing owner number & forward to owner
    feedback_words = ["maza", "mazy", "mazay", "taste", "bakwas", "kharab", "ganda", "thanda", "shikayat", "complaint", "acha nahi", "achi nahi", "sahi nahi", "nahr hy", "nahi hai"]
    if any(w in text for w in feedback_words) and any(n in text for n in ["nahi", "nhi", "nahr", "na", "bakwas", "kharab", "ganda", "thanda", "shikayat", "complaint"]):
        return {
            "text": f"Maaf kijiyega {customer_name}! 😔 Aisa hona aik ghalti ho sakti hai kyunki Cherry Peri ka taste hamesha zabardast hota hai. Aapki complaint humne owner ko forward kar di hai — woh is par zaroor action lenge. 🙏",
            "complaint_alert": f"⚠️ *CUSTOMER COMPLAINT*\n👤 *Customer:* {customer_name}\n📞 *Phone:* {phone_number}\n💬 *Message:* {message_text}",
            "order_confirmed": False,
        }

    # E. Helpful Clarifications for Vague Requests (only for short/vague inquiries, not multi-item orders)
    has_specific_item_or_size = any(w in text for w in [
        "zinger", "anda shami", "shami", "fajita", "tikka", "malai", "tandoori", "bihari",
        "large", "small", "medium", "xl", "deal", " aur ", " and ", "1 ", "2 ", "3 "
    ])
    if not has_specific_item_or_size and len(text.split()) <= 5:
        if "burger" in text:
            cart["browsing_category"] = "burger"
            await save_cart(phone_number, cart)
            return BURGER_MENU_TEXT
        if "shawarma" in text or "shwarma" in text:
            cart["browsing_category"] = "shawarma"
            await save_cart(phone_number, cart)
            return SHAWARMA_MENU_TEXT
        if "pizza" in text and "pizza burger" not in text:
            cart["browsing_category"] = "pizza"
            await save_cart(phone_number, cart)
            return PIZZA_MENU_TEXT

    cat_map = [
        (["wing", "wings", "nugget", "nuggets"], "wings_nuggets", "Wings & Nuggets", "🍗"),
        (["fries", "freis", "friez", "fris", "fry", "loaded fries", "chips"], "fries", "Fries", "🍟"),
        (["wrap", "wraps"], "wraps", "Wraps", "🌯"),
        (["paratha", "roll", "rolls"], "paratha_roll", "Paratha Rolls", "🌯"),
        (["pasta", "macaroni"], "pasta", "Pasta", "🍝"),
        (["sandwich", "sandwiches", "club"], "sandwich", "Sandwiches", "🥪"),
    ]
    for kws, cat_key, label, emoji in cat_map:
        if any(k in text for k in kws):
            cat_items = MENU.get(cat_key, {}).get("items", [])
            if cat_items:
                lines = [f"Aapko kaunsa *{label}* chahiye? Humare paas yeh options dastiyab hain: {emoji}\n"]
                for idx, it in enumerate(cat_items, 1):
                    lines.append(f"{idx}️⃣ {it['name']} — Rs. {it['price']:,}")
                lines.append("\nApna pasandida item naam likh kar order karein! 😊")
                cart["browsing_category"] = cat_key
                await save_cart(phone_number, cart)
                return "\n".join(lines)

    # 8. Friendly Natural Fallback (5 to 10 words)
    return f"Jee {customer_name}, batayein aapke liye kya bhejwain?"

async def should_send_menu_pictures(phone_number: str, message_text: str) -> bool:
    clean = message_text.lower().strip()
    if is_off_topic_request(clean):
        return False

    # Do NOT send menu pictures for cheapest/most-expensive questions
    if any(k in clean for k in ["sasta", "sasti", "cheapest", "mehnga", "mehngi", "expensive", "kam price"]):
        return False

    # 0. Do NOT send menu pictures if customer is inquiring about a specific item's price or quantity math
    is_price_q = (
        any(k in clean for k in ["price", "rate", "rates", "kitne", "kitna", "kitni", "kitnay", "cost", "bhao"])
        or bool(re.search(r"\b(?:kitne|kitna|kitnay|price|rate)\b", clean))
    )
    has_specific_item = any(k in clean for k in [
        "tikka", "burger", "pizza", "deal", "zinger", "shawarma", "broast", "wings",
        "fries", "pasta", "sandwich", "roll", "wrap", "nuggets", "paratha", "leg", "breast",
        "piece", "shami", "anda", "chapli", "patty"
    ])
    if is_price_q and has_specific_item:
        return False

    # 1. Explicit menu / food list inquiries (Always send pictures!)
    menu_inquiry_patterns = [
        r"\b(?:menu|mainue|manu|card|catalog|catalogue|rate\s*list|price\s*list)\b",
        r"\b(?:photo|photos|image|images|tasveer|tasweer|picture|pictures|pics|pic)\b",
        r"\b(?:deal|deals)\s*(?:list|card|dikhao|dikhayein|bhejo|bhejein|batao|batayein|show|send|kya|kia)\b",
        r"\b(?:konsi|kaunsi)\s*(?:deal|deals)\b",
        r"\b(?:kya|kia)\s+.*(?:cheezen|cheezain|cheezein|chizen|chizain|cheez|items|khana)\b",
        r"\b(?:cheezen|cheezain|cheezein|chizen|chizain)\s+.*(?:hain|hein|kya|kia)\b",
        r"\b(?:kya|kia)\s+(?:kya|kia|hai|hay|kuch|options|milta)\b",
        r"\b(?:kya|kia)\s+available\b",
        r"\b(?:show|send|bhejo|bhejein|dikhao|dikhayein)\s+.*(?:menu|list|card|rates|photo|photos|pic|pics|image|images|deals)\b",
        r"\b(?:rate|rates|price|prices)\s+.*(?:kya|kia|batao|batayein)\b"
    ]
    is_explicit_menu = (
        any(bool(re.search(pat, clean)) for pat in menu_inquiry_patterns)
        or any(k in clean for k in ["menu", "rate list", "price list", "tasveer", "tasweer", "kya hai", "kia hai", "kya kya", "kia kia", "cheezen", "cheezain", "cheezein", "deals dikhao", "deals bhejo", "deals list", "photo", "photos", "pics", "pic"])
    )

    if is_explicit_menu:
        return True

    # 2. Never send menu pictures if user is ordering specific food or providing delivery address
    food_or_order_words = [
        "deal", "burger", "pizza", "zinger", "broast", "wings", "fries",
        "sandwich", "pasta", "roll", "shawarma", "wrap", "coke", "drink",
        "bottle", "malai", "tikka", "fajita", "boti", "kabab", "paratha",
        "chowk", "chuk", "chashma", "road", "street", "shop", "cantt", "house", "gali", "mohalla",
        "order", "karna", "mangwana", "bhejo", "bhej do", "chahiye", "dedo", "de do"
    ]
    if any(w in clean for w in food_or_order_words):
        return False

    # 3. Check for initial greetings
    greetings = ["hi", "hello", "salam", "assalam o alaikum", "asalam alaikum", "aoa", "hey", "start", "slam"]
    is_pure_greeting = clean in greetings

    if is_pure_greeting:
        return not (await is_customer_welcomed(phone_number))
    return False

async def apply_ai_action_and_strip(ai_reply: str, phone_number: str, user_text: str = "") -> str:
    """Parse optional <ACTION>{...}</ACTION> from AI reply, update cart in DB, and strip tag."""
    action_match = re.search(r"<ACTION>\s*(\{.*?\})\s*</ACTION>", ai_reply, re.DOTALL | re.IGNORECASE)
    clean_reply = re.sub(r"<ACTION>.*?(?:</ACTION>|$)", "", ai_reply, flags=re.DOTALL | re.IGNORECASE).strip()

    cart = await get_cart(phone_number)
    cart_changed = False

    if action_match:
        try:
            act = json.loads(action_match.group(1))
            if isinstance(act, dict):
                if act.get("clear_cart"):
                    cart["items"] = []
                    cart["address"] = None
                    cart["customer_name"] = None
                    cart["special_notes"] = ""
                    cart["step"] = "idle"
                    cart_changed = True

                for item in (act.get("add") or []):
                    if not isinstance(item, dict) or not item.get("name"):
                        continue
                    name = str(item["name"]).strip()
                    price = int(item.get("price") or 0)
                    if price <= 0:
                        continue  # Never add Rs. 0 items or bundled deal sub-items (e.g. "1.5L Drink") separately
                    qty = max(1, int(item.get("qty") or item.get("quantity") or 1))
                    item_id = str(item.get("id") or re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_"))
                    existing = next((i for i in cart["items"] if i["name"].lower() == name.lower() or i["id"] == item_id), None)
                    if existing:
                        existing["quantity"] += qty
                        if price > 0:
                            existing["price"] = price
                    else:
                        cart["items"].append({"id": item_id, "name": name, "price": price, "quantity": qty})
                    cart_changed = True

                if act.get("order_type") in ("delivery", "takeaway"):
                    cart["order_type"] = act["order_type"]
                    cart_changed = True
                if act.get("customer_name"):
                    cart["customer_name"] = str(act["customer_name"]).strip()
                    cart_changed = True
                if act.get("address"):
                    cart["address"] = str(act["address"]).strip()
                    cart["awaiting_address"] = False
                    cart_changed = True
                if act.get("special_notes"):
                    cart["special_notes"] = str(act["special_notes"]).strip()
                    cart_changed = True
                if act.get("step"):
                    cart["step"] = str(act["step"]).strip()
                    if cart["step"] == "ask_confirm":
                        cart["awaiting_confirmation"] = True
                    cart_changed = True
        except Exception as e:
            print(f"[AI ACTION PARSE WARN] {e}")

    # Safety net: if customer explicitly ordered "Deal X" and AI didn't emit <ACTION> to add it
    deal_m = re.search(r"\bdeal\s*(?:no\.?|number|#)?\s*(\d{1,2})\b", user_text.lower())
    if deal_m:
        deal_num = int(deal_m.group(1))
        deal_id = f"deal_{deal_num}"
        deal_obj = next((d for d in MENU.get("deals", {}).get("items", []) if d["id"] == deal_id), None)
        if deal_obj and not any(i.get("id") == deal_id for i in cart.get("items", [])):
            cart["items"].append({
                "id": deal_obj["id"],
                "name": deal_obj["name"],
                "price": deal_obj["price"],
                "quantity": 1
            })
            cart_changed = True

    if cart_changed:
        await save_cart(phone_number, cart)

    return clean_reply


def is_off_topic_request(clean_text: str) -> bool:
    """Return True for obvious non-food / general AI-assistant requests (e.g. 'generate me a video')."""
    if not clean_text:
        return False

    food_or_order_pattern = (
        r"\b(?:pizza|pizzas|burger|burgers|shawarma|shwarma|shawarmas|deal|deals|broast|wings|fries|"
        r"pasta|sandwich|roll|rolls|wrap|wraps|nuggets|paratha|tikka|fajita|malai|kabab|zinger|"
        r"anda|shami|chapli|patty|coke|pepsi|sprite|sting|drink|drinks|bottle|menu|mainue|manu|"
        r"rate|rates|price|prices|order|delivery|takeaway|pickup|address|location|timing|open|"
        r"close|bill|total|cash|khana|chahiye|chiye|bhejo|dikhao|mangwana|food|speciality|specialty|khaas|famous|best|reaturent|restaurant)\b|pick\s+up"
    )
    if re.search(food_or_order_pattern, clean_text):
        return False

    off_topic_patterns = [
        r"\b(?:generate|create|make|render|build|write|draw|edit|convert)\b.*\b(?:video|clip|reel|animation|movie|image|picture|photo|logo|art|song|music|audio|poem|story|essay|code|script|program|app|website|pdf|ppt|presentation)\b",
        r"\b(?:write|explain|solve|debug|translate|summarize)\b.*\b(?:code|python|javascript|java|html|css|math|equation|homework|assignment)\b",
        r"\b(?:weather|news|cricket score|bitcoin|stock price|horoscope|joke|shayari|riddle)\b",
        r"^(?:who is|what is the capital|tell me a joke|sing a song|play a game)\b",
    ]
    return any(re.search(pat, clean_text) for pat in off_topic_patterns)


async def process_message(phone_number: str, message_text: str, customer_name: str = "Customer"):
    # Normalize common Urdu-script food words & voice-note typos so voice orders never fail
    urdu_and_typo_map = {
        "پیزا": "pizza", "پزا": "pizza", "oizza": "pizza", "piza": "pizza", "pizaa": "pizza",
        "فجیتا": "fajita", "فاجیتا": "fajita", "فجیتہ": "fajita", "fijita": "fajita", "fajeeta": "fajita", "fajeta": "fajita",
        "تکہ": "tikka", "ٹکہ": "tikka", "ملائی بوٹی": "malai boti", "تندوری": "tandoori", "بہاری": "bihari",
        "سمال": "small", "چھوٹا": "small", "میڈیم": "medium", "درمیانہ": "medium", "لارج": "large", "بڑا": "large", "فیملی": "family",
        "برگر": "burger", "زنگر": "zinger", "شوارما": "shawarma", "پراٹھا": "paratha", "رول": "roll",
        "ڈیل": "deal", "فرائز": "fries", "ونگز": "wings", "ریپ": "wrap", "چاہیے": "chahiye", "ایک": "1",
    }
    norm_text = message_text.lower().strip()
    for src, dst in urdu_and_typo_map.items():
        if src in norm_text:
            norm_text = norm_text.replace(src, f" {dst} ")
    clean_text = re.sub(r"\s+", " ", norm_text).strip()

    # 0a. Fast-path: Instant Greetings (<0.01s)
    greetings = {"hi", "hello", "salam", "assalam o alaikum", "asalam alaikum", "aoa", "hey", "slam", "salam alaikum", "start"}
    should_send_menu_images = await should_send_menu_pictures(phone_number, message_text)
    if clean_text in greetings:
        clean_rname = RESTAURANT_INFO["name"].replace("🍕", "").strip()
        if should_send_menu_images:
            await mark_customer_welcomed(phone_number)
            return {
                "text": f"Walaikum Assalam {customer_name}! 😊 *{clean_rname}* mein khushamdeed.\nYeh raha hamara official menu card! 🍕\nAaj aap ke liye kya deliver karein?",
                "send_menu_images": True,
                "order_confirmed": False
            }
        return {
            "text": f"Walaikum Assalam {customer_name}! 😊 *{clean_rname}* mein khushamdeed.\nAaj aap ke liye kya deliver karein? Humari super-hit Deals dekhni hain ya koi pizza / burger?",
            "send_menu_images": False,
            "order_confirmed": False
        }

    # 0a-size. Top-level pending pizza size selection (Small / Medium / Large / XL / Family)
    cart = await get_cart(phone_number)
    pending_pizza = cart.get("pending_pizza")
    if pending_pizza:
        t_sz = clean_text
        sz_key = None
        if t_sz in ("s", "small", "sm"):
            sz_key = "Small"
        elif t_sz in ("m", "med", "medium"):
            sz_key = "Medium"
        elif t_sz in ("l", "lg", "large"):
            sz_key = "Large"
        elif t_sz in ("xl", "extra large", "extralarge", "family", "family size"):
            sz_key = "XL"
        if sz_key:
            is_sp = pending_pizza.get("is_special", False)
            price_map = {"Small": 600, "Medium": 950, "Large": 1300, "XL": 2000} if is_sp else {"Small": 450, "Medium": 750, "Large": 1100, "XL": 1700}
            final_name = f"{pending_pizza['base_name']} ({sz_key})"
            final_price = price_map[sz_key]
            final_id = f"{pending_pizza['id']}_{sz_key.lower()}"
            existing = next((i for i in cart["items"] if i["id"] == final_id), None)
            if existing:
                existing["quantity"] += 1
            else:
                cart["items"].append({
                    "id": final_id,
                    "name": final_name,
                    "price": final_price,
                    "quantity": 1
                })
            cart.pop("pending_pizza", None)
            cart["step"] = "ask_upsell"
            await save_cart(phone_number, cart)
            history = await get_history(phone_number)
            history.append({"role": "user", "parts": [{"text": message_text}]})
            items_now = ", ".join([f"{i['quantity']}x {i['name']}" for i in cart["items"]])
            reply_txt = f"Aapne *{final_name}* (Rs. {final_price:,}) add kar diya hai! ✅\nAb aapka cart: *{items_now}*.\nKya aap kuch aur add karna chahenge? 😊"
            history.append({"role": "model", "parts": [{"text": reply_txt}]})
            await save_history(phone_number, history)
            return {
                "text": reply_txt,
                "send_menu_images": False,
                "order_confirmed": False
            }

    # 0a-menu. Fast-path: Menu / "Khane mein kya kya hai" inquiries (text or voice)
    menu_phrases = {"menu", "manu", "mainue", "menu bhejo", "menu bhej dein", "menu dikhao", "khane mein kya kya hai", "khane me kya kya hai", "kya kya hai", "مینو", "مینو بھیجو", "کھانے میں کیا کیا ہے"}
    if clean_text in menu_phrases or any(p in clean_text for p in ("menu bhejo", "menu dikhao", "khane mein kya", "khane me kya", "مینو", "کھانے میں کیا")):
        clean_rname = RESTAURANT_INFO["name"].replace("🍕", "").strip()
        return {
            "text": f"Yeh raha *{clean_rname}* ka official menu card! 🍕🍔\nAapko kya order karna hai? (Deals, Pizza, Burger, Shawarma, Paratha Roll, Wraps, Fries, Wings)",
            "send_menu_images": True,
            "order_confirmed": False
        }

    # 0b. Fast-path: Instant Order Confirmation (<0.01s) — only when cart actually has items & address
    confirm_words = {"yes", "haan", "han", "confirm", "ok", "theek hai", "theek hy", "done", "bhej do", "bhej dein", "kar do", "kar dein", "ji haan", "jee haan"}
    cart = await get_cart(phone_number)
    if (cart.get("step") == "ask_confirm" or cart.get("awaiting_confirmation")) and clean_text in confirm_words and cart.get("items") and cart.get("address"):
        order_id = f"#FE-{random.randint(1000, 9999)}"
        items_list, subtotal, total = format_cart_summary(cart)
        delivery_address = cart["address"]
        special_notes = cart.get("special_notes") or ""
        final_cust_name = cart.get("customer_name") or customer_name
        is_takeaway = (cart.get("order_type") == "takeaway") or is_takeaway_text(delivery_address)
        order_type = "takeaway" if is_takeaway else "delivery"
        confirmed_slip = create_order_placement_slip(order_id, final_cust_name, phone_number, delivery_address, cart, special_notes, order_type=order_type)

        cart["awaiting_confirmation"] = False
        cart["awaiting_address"] = False
        cart["step"] = "idle"
        cart["order_type"] = "delivery"
        cart["items"] = []
        cart["address"] = None
        cart["customer_name"] = None
        cart["special_notes"] = ""
        await save_cart(phone_number, cart)
        await save_history(phone_number, [])

        order_details = {
            "order_id": order_id,
            "customer_name": final_cust_name,
            "customer_phone": format_phone_number(phone_number),
            "address": delivery_address,
            "items_list": items_list,
            "special_notes": special_notes,
            "subtotal": subtotal,
            "delivery_fee": 0,
            "total": total,
            "order_type": order_type,
            "slip": confirmed_slip
        }
        return {
            "text": confirmed_slip,
            "order_confirmed": True,
            "order_details": order_details,
            "send_menu_images": False
        }

    # 0b2. Fast-path: Answering pending Regular vs Special variant choice (<0.01s)
    cart = await get_cart(phone_number)
    pending_var = cart.get("pending_variant_item")
    if pending_var:
        is_sp = any(w in clean_text for w in ["special", "specal", "spacial", "sp", "2", "two"]) and not any(w in clean_text for w in ["regular", "reg", "rgullar", "sada", "sadah", "1", "one"])
        is_reg = any(w in clean_text for w in ["regular", "reg", "rgullar", "sada", "sadah", "simple", "1", "one"])
        if is_sp or is_reg or clean_text in ["koi bhi", "bhej do", "theek hai", "yes", "ok", "haan", "done"]:
            chosen_type = "Special" if is_sp else "Regular"
            chosen_price = pending_var["special_price"] if is_sp else pending_var["price"]
            item_name = f"{pending_var['name']} ({chosen_type})"
            existing = next((i for i in cart["items"] if i["id"] == f"{pending_var['id']}_{chosen_type.lower()}"), None)
            if existing:
                existing["quantity"] += 1
            else:
                cart["items"].append({
                    "id": f"{pending_var['id']}_{chosen_type.lower()}",
                    "name": item_name,
                    "price": chosen_price,
                    "quantity": 1
                })
            cart.pop("pending_variant_item", None)
            cart.pop("browsing_category", None)
            cart["step"] = "ask_upsell"
            await save_cart(phone_number, cart)

            history = await get_history(phone_number)
            history.append({"role": "user", "parts": [{"text": message_text}]})
            reply_txt = f"Aapne *{item_name}* order kiya hai. Kya aap kuch aur add karna chahenge? 😊"
            history.append({"role": "model", "parts": [{"text": reply_txt}]})
            await save_history(phone_number, history)
            return {
                "text": reply_txt,
                "send_menu_images": False,
                "order_confirmed": False
            }

    # 0b3. Fast-path: Off-topic / Non-food Requests (<0.01s)
    if (
        is_off_topic_request(clean_text)
        and not cart.get("awaiting_address")
        and cart.get("step") != "ask_address"
        and not cart.get("pending_variant_item")
    ):
        clean_rname = RESTAURANT_INFO["name"].replace("🍕", "").strip()
        off_topic_reply = (
            f"Maaf kijiyega! 😊 Main sirf *{clean_rname}* ke food orders aur menu mein madad kar sakta hoon.\n"
            f"Kya aap humara menu dekhna ya kuch order karna chahenge? 🍕🍔"
        )
        history = await get_history(phone_number)
        history.append({"role": "user", "parts": [{"text": message_text}]})
        history.append({"role": "model", "parts": [{"text": off_topic_reply}]})
        await save_history(phone_number, history)
        return {
            "text": off_topic_reply,
            "send_menu_images": False,
            "order_confirmed": False
        }

    # 0c. Fast-path: Instant Menu Card & Picture Inquiry (<0.01s)
    menu_inquiry_words = [
        "menu", "mainue", "manu", "card", "catalog", "catalogue", "rate list", "price list",
        "menu card", "menu dikhao", "menu bhejo", "menu send karo", "menu chahiye", "menu pic",
        "menu photo", "menu pictures", "deals photo", "deals card", "food list", "rates",
        "photo", "photos", "pic", "pics", "picture", "pictures", "image", "images", "tasveer",
        "tasweer", "photo bhejo", "photos bhejo", "pic bhejo", "pics bhejo", "picture bhejo",
        "pictures bhejo", "image bhejo", "images bhejo", "tasveer bhejo", "tasweer bhejo",
        "photo send karo", "pic send karo", "picture send karo", "image send karo"
    ]
    is_menu_req = any(clean_text == w or clean_text.startswith(f"{w} ") or clean_text.endswith(f" {w}") or f" {w} " in f" {clean_text} " for w in menu_inquiry_words)
    is_pic_inq = any(p in clean_text for p in ["photo", "photos", "pic", "pics", "picture", "pictures", "image", "images", "tasveer", "tasweer"])
    has_specific_food_intent = any(w in clean_text for w in [
        "deal 1", "deal 2", "deal 3", "deal 4", "deal 5", "deal 6", "deal 7", "deal 8", "deal 9",
        "deal 10", "deal 11", "deal 12", "deal 13", "deal 14", "deal 15", "deal 16", "deal 17",
        "deal 18", "deal 19", "deal 20", "deal 21", "deal 22", "deal 23", "deal 24", "deal 25",
        "deal 26", "pizza", "burger", "shawarma", "paratha", "fries", "wings", "nuggets"
    ])
    if (is_menu_req or is_pic_inq) and not has_specific_food_intent:
        await mark_customer_welcomed(phone_number)
        if cart.get("browsing_category") or cart.get("pending_variant_item"):
            cart.pop("browsing_category", None)
            cart.pop("pending_variant_item", None)
            await save_cart(phone_number, cart)
        menu_reply = "Yeh raha humara complete menu card! 🍕🔥\n\nAap kya order karna chahenge? 😊"
        history = await get_history(phone_number)
        history.append({"role": "user", "parts": [{"text": message_text}]})
        history.append({"role": "model", "parts": [{"text": menu_reply}]})
        await save_history(phone_number, history)
        return {
            "text": menu_reply,
            "send_menu_images": True,
            "order_confirmed": False
        }

    # 0d. Fast-path: Contextual Choice Selection by Number (<0.01s)
    # E.g. "NO. 3", "3", "line no 3 in burger list", "3rd", "number 3"
    choice_num = extract_choice_number(clean_text)
    cart = await get_cart(phone_number)
    browsing_cat = cart.get("browsing_category")

    if not browsing_cat:
        if "burger" in clean_text:
            browsing_cat = "burger"
        elif "pizza" in clean_text:
            browsing_cat = "pizza"
        elif "shawarma" in clean_text or "shwarma" in clean_text:
            browsing_cat = "shawarma"
        else:
            history = await get_history(phone_number)
            if history:
                last_bot_msg = next((h["parts"][0]["text"].lower() for h in reversed(history) if h.get("role") == "model" and h.get("parts")), "")
                if "kaunsa burger" in last_bot_msg or "burger list" in last_bot_msg:
                    browsing_cat = "burger"
                elif "kaunsa pizza" in last_bot_msg or "pizza flavor" in last_bot_msg:
                    browsing_cat = "pizza"
                elif "kaunsa shawarma" in last_bot_msg or "shawarma list" in last_bot_msg:
                    browsing_cat = "shawarma"

    if choice_num is not None and browsing_cat:
        if browsing_cat == "burger" and choice_num in NUMBERED_BURGERS:
            b_info = NUMBERED_BURGERS[choice_num]
            has_types = b_info.get("has_types", True)
            is_special = "special" in clean_text
            is_regular = any(w in clean_text for w in ["regular", "reg", "rgullar", "sada", "sadah", "simple"])

            # If item has Regular vs Special variants but customer didn't specify:
            if has_types and not is_special and not is_regular:
                cart["pending_variant_item"] = b_info
                await save_cart(phone_number, cart)
                history = await get_history(phone_number)
                history.append({"role": "user", "parts": [{"text": message_text}]})
                ask_txt = f"Aapko *{b_info['name']}* Regular (Rs. {b_info['price']}) chahiye ya Special (Rs. {b_info['special_price']})? 😊"
                history.append({"role": "model", "parts": [{"text": ask_txt}]})
                await save_history(phone_number, history)
                return {
                    "text": ask_txt,
                    "send_menu_images": False,
                    "order_confirmed": False
                }

            chosen_type = "Special" if is_special else "Regular"
            b_price = b_info["special_price"] if is_special else b_info["price"]
            b_name = f"{b_info['name']} ({chosen_type})" if has_types else b_info["name"]
            existing = next((i for i in cart["items"] if i["id"] == f"{b_info['id']}_{chosen_type.lower()}"), None)
            if existing:
                existing["quantity"] += 1
            else:
                cart["items"].append({
                    "id": f"{b_info['id']}_{chosen_type.lower()}",
                    "name": b_name,
                    "price": b_price,
                    "quantity": 1
                })
            cart["step"] = "ask_upsell"
            cart.pop("browsing_category", None)
            cart.pop("pending_variant_item", None)
            await save_cart(phone_number, cart)
            history = await get_history(phone_number)
            history.append({"role": "user", "parts": [{"text": message_text}]})
            reply_txt = f"Aapne *{b_name}* order kiya hai. Kya aap kuch aur add karna chahenge? 😊"
            history.append({"role": "model", "parts": [{"text": reply_txt}]})
            await save_history(phone_number, history)
            return {
                "text": reply_txt,
                "send_menu_images": False,
                "order_confirmed": False
            }

        if browsing_cat == "shawarma" and choice_num in NUMBERED_SHAWARMAS:
            sh_info = NUMBERED_SHAWARMAS[choice_num]
            has_types = sh_info.get("has_types", True)
            is_special = "special" in clean_text
            is_regular = any(w in clean_text for w in ["regular", "reg", "rgullar", "sada", "sadah", "simple"])

            # If item has Regular vs Special variants but customer didn't specify:
            if has_types and not is_special and not is_regular:
                cart["pending_variant_item"] = sh_info
                await save_cart(phone_number, cart)
                history = await get_history(phone_number)
                history.append({"role": "user", "parts": [{"text": message_text}]})
                ask_txt = f"Aapko *{sh_info['name']}* Regular (Rs. {sh_info['price']}) chahiye ya Special (Rs. {sh_info['special_price']})? 😊"
                history.append({"role": "model", "parts": [{"text": ask_txt}]})
                await save_history(phone_number, history)
                return {
                    "text": ask_txt,
                    "send_menu_images": False,
                    "order_confirmed": False
                }

            chosen_type = "Special" if is_special else "Regular"
            sh_price = sh_info["special_price"] if is_special else sh_info["price"]
            sh_name = f"{sh_info['name']} ({chosen_type})" if has_types else sh_info["name"]
            existing = next((i for i in cart["items"] if i["id"] == f"{sh_info['id']}_{chosen_type.lower()}"), None)
            if existing:
                existing["quantity"] += 1
            else:
                cart["items"].append({
                    "id": f"{sh_info['id']}_{chosen_type.lower()}",
                    "name": sh_name,
                    "price": sh_price,
                    "quantity": 1
                })
            cart["step"] = "ask_upsell"
            cart.pop("browsing_category", None)
            cart.pop("pending_variant_item", None)
            await save_cart(phone_number, cart)
            history = await get_history(phone_number)
            history.append({"role": "user", "parts": [{"text": message_text}]})
            reply_txt = f"Aapne *{sh_name}* order kiya hai. Kya aap kuch aur add karna chahenge? 😊"
            history.append({"role": "model", "parts": [{"text": reply_txt}]})
            await save_history(phone_number, history)
            return {
                "text": reply_txt,
                "send_menu_images": False,
                "order_confirmed": False
            }

        if browsing_cat == "pizza" and choice_num in NUMBERED_PIZZAS:
            p_info = NUMBERED_PIZZAS[choice_num]
            base_name = p_info["name"].replace(" (Medium)", "")
            is_sp = "Special" in base_name
            cart["pending_pizza"] = {
                "id": p_info["id"],
                "base_name": base_name,
                "is_special": is_sp
            }
            cart.pop("browsing_category", None)
            await save_cart(phone_number, cart)
            history = await get_history(phone_number)
            history.append({"role": "user", "parts": [{"text": message_text}]})
            reply_txt = f"Aap *{base_name}* kis size mein order karna chahenge? (Small, Medium, Large, ya XL) 😊"
            history.append({"role": "model", "parts": [{"text": reply_txt}]})
            await save_history(phone_number, history)
            return {
                "text": reply_txt,
                "send_menu_images": False,
                "order_confirmed": False
            }

    # 0d-wrap. Fast-path: Wraps Menu Inquiry (<0.01s)
    wrap_req_words = ["wrap", "wraps", "wrap chahiye", "wrap menu", "wrap list", "wraps menu", "wrap dikhao"]
    if any(clean_text == w or clean_text.startswith(f"{w} ") or clean_text.endswith(f" {w}") for w in wrap_req_words) and not any(x in clean_text for x in ["zinger wrap", "tikka wrap", "malai", "behari", "bihari", "fajita"]):
        wraps_items = MENU.get("wraps", {}).get("items", [])
        lines = ["Aapko kaunsa *Wrap* chahiye? Humare paas yeh options dastiyab hain: 🌯\n"]
        for idx, it in enumerate(wraps_items, 1):
            lines.append(f"{idx}️⃣ {it['name']} — Rs. {it['price']:,}")
        lines.append("\nApna pasandida wrap naam ya number likh kar order karein! 😊")
        wrap_menu_txt = "\n".join(lines)
        cart["browsing_category"] = "wraps"
        await save_cart(phone_number, cart)
        history = await get_history(phone_number)
        history.append({"role": "user", "parts": [{"text": message_text}]})
        history.append({"role": "model", "parts": [{"text": wrap_menu_txt}]})
        await save_history(phone_number, history)
        return {
            "text": wrap_menu_txt,
            "send_menu_images": False,
            "order_confirmed": False
        }

    # 0d-unavail. Fast-path: Unavailable items not on Cherry Peri menu
    unavailable_items = [
        ("smash burger", "Smash Burger", "burger"),
        ("beef burger", "Beef Burger", "burger"),
        ("mutton burger", "Mutton Burger", "burger"),
        ("fish burger", "Fish Burger", "burger"),
        ("pepperoni", "Pepperoni Pizza", "pizza"),
        ("margherita", "Margherita Pizza", "pizza"),
        ("biryani", "Biryani", None),
        ("karahi", "Karahi", None),
        ("nihari", "Nihari", None),
        ("pulao", "Pulao", None),
        ("chowmein", "Chowmein", None),
        ("momos", "Momos", None),
        ("ice cream", "Ice Cream", None),
        ("chai", "Chai", None),
        ("coffee", "Coffee", None),
    ]
    for kw, disp_name, cat_hint in unavailable_items:
        if re.search(rf"\b{re.escape(kw)}\b", clean_text):
            if cat_hint == "burger":
                cart["browsing_category"] = "burger"
                await save_cart(phone_number, cart)
                reply_txt = f"Maaf kijiyega, *{disp_name}* hamare menu mein available nahi hai. 😊 Lekin humare paas yeh burgers dastiyab hain:\n\n{BURGER_MENU_TEXT}"
            elif cat_hint == "pizza":
                cart["browsing_category"] = "pizza"
                await save_cart(phone_number, cart)
                reply_txt = f"Maaf kijiyega, *{disp_name}* hamare menu mein available nahi hai. 😊 Lekin humare paas yeh pizzas dastiyab hain:\n\n{PIZZA_MENU_TEXT}"
            else:
                reply_txt = f"Maaf kijiyega, *{disp_name}* hamare menu mein available nahi hai. 😊 Humare paas *Burgers, Pizzas, Deals (1–26), Shawarma, Paratha Rolls, Wraps, Pasta, Sandwiches, Fries aur Wings* dastiyab hain. Aap kya order karna chahenge?"
            return {"text": reply_txt, "send_menu_images": False, "order_confirmed": False}

    # 0e. Fast-path: Burger Menu Inquiry (<0.01s)
    burger_req_words = [
        "burger", "burgers", "burger chahiye", "burger chiye", "burgers chahiye",
        "nahi burger", "nahi burger chahiye", "nahi burger chiye", "burger menu",
        "burger list", "burger options", "kaunse burger", "kaunsa burger", "burger dikhao"
    ]
    is_burger_req = any(clean_text == w or clean_text.startswith(f"{w} ") or clean_text.endswith(f" {w}") or f" {w} " in f" {clean_text} " for w in burger_req_words)
    has_specific_burger = any(b in clean_text for b in [
        "zinger", "xinger", "jinger", "zingr", "double decker", "jaddah", "anda shami", "double anda", "chicken burger",
        "chicken anda", "omelette", "pizza burger", "patty", "chapli", "sadah band"
    ])
    if is_burger_req and not has_specific_burger:
        cart["browsing_category"] = "burger"
        await save_cart(phone_number, cart)
        history = await get_history(phone_number)
        history.append({"role": "user", "parts": [{"text": message_text}]})
        history.append({"role": "model", "parts": [{"text": BURGER_MENU_TEXT}]})
        await save_history(phone_number, history)
        return {
            "text": BURGER_MENU_TEXT,
            "send_menu_images": False,
            "order_confirmed": False
        }

    # 0f-direct. Fast-path: Direct Pizza Flavor + Size (text or voice, e.g. "mujhe fajita flavour mein pizza chahiye small size")
    _p_flavors = [
        ("malai boti", "sp_malaiboti", "Malai Boti Special Pizza", True),
        ("malai", "sp_malaiboti", "Malai Boti Special Pizza", True),
        ("bihari", "sp_bihari", "Bihari Kabab Special Pizza", True),
        ("behari", "sp_bihari", "Bihari Kabab Special Pizza", True),
        ("fajita", "p_fajita", "Chicken Fajita Pizza", False),
        ("tikka", "p_tikka", "Chicken Tikka Pizza", False),
        ("tandoori", "p_tandoori", "Tandoori Pizza", False),
        ("hot n spicy", "p_hotnspicy", "Hot N Spicy Pizza", False),
    ]
    _p_size = None
    if re.search(r"\b(?:small|sm|chota|chhota)\b", clean_text):
        _p_size = "Small"
    elif re.search(r"\b(?:medium|med)\b", clean_text):
        _p_size = "Medium"
    elif re.search(r"\b(?:large|lg|bara|bada)\b", clean_text):
        _p_size = "Large"
    elif re.search(r"\b(?:xl|extra large|extralarge|family)\b", clean_text):
        _p_size = "XL"
    if _p_size and ("pizza" in clean_text or any(k in clean_text for k, _, _, _ in _p_flavors)):
        if not any(x in clean_text for x in ("pizza burger", "pizza paratha", "deal", " aur ", " and ", "shawarma", "roll", "wrap", "wings", "fries")):
            for _kw, _pid, _pname, _is_sp in _p_flavors:
                if _kw in clean_text:
                    _pmap = {"Small": 600, "Medium": 950, "Large": 1300, "XL": 2000} if _is_sp else {"Small": 450, "Medium": 750, "Large": 1100, "XL": 1700}
                    _fprice = _pmap[_p_size]
                    _fname = f"{_pname} ({_p_size})"
                    _fid = f"{_pid}_{_p_size.lower()}"
                    _ex = next((i for i in cart["items"] if i["id"] == _fid), None)
                    if _ex:
                        _ex["quantity"] += 1
                    else:
                        cart["items"].append({"id": _fid, "name": _fname, "price": _fprice, "quantity": 1})
                    cart.pop("pending_pizza", None)
                    cart.pop("browsing_category", None)
                    cart["step"] = "ask_upsell"
                    await save_cart(phone_number, cart)
                    history = await get_history(phone_number)
                    history.append({"role": "user", "parts": [{"text": message_text}]})
                    _reply = f"Aapne *{_fname}* (Rs. {_fprice:,}) add kar diya hai! ✅ Kya aap kuch aur add karna chahenge? 😊"
                    history.append({"role": "model", "parts": [{"text": _reply}]})
                    await save_history(phone_number, history)
                    return {"text": _reply, "send_menu_images": False, "order_confirmed": False}

    # 0f. Fast-path: Pizza Menu Inquiry (<0.01s)
    pizza_req_words = [
        "pizza", "pizzas", "pizza chahiye", "pizza chiye", "pizzas chahiye",
        "nahi pizza", "nahi pizza chahiye", "pizza menu", "pizza list", "pizza options",
        "kaunse pizza", "kaunsa pizza", "pizza dikhao"
    ]
    is_pizza_req = any(clean_text == w or clean_text.startswith(f"{w} ") or clean_text.endswith(f" {w}") or f" {w} " in f" {clean_text} " for w in pizza_req_words)
    has_specific_pizza = any(p in clean_text for p in [
        "tikka", "fajita", "malai boti", "tandoori", "hot n spicy", "bihari", "bbq", "cheese lover", "square"
    ])
    if is_pizza_req and not has_specific_pizza:
        cart["browsing_category"] = "pizza"
        await save_cart(phone_number, cart)
        history = await get_history(phone_number)
        history.append({"role": "user", "parts": [{"text": message_text}]})
        history.append({"role": "model", "parts": [{"text": PIZZA_MENU_TEXT}]})
        await save_history(phone_number, history)
        return {
            "text": PIZZA_MENU_TEXT,
            "send_menu_images": False,
            "order_confirmed": False
        }

    # 0g. Fast-path: Shawarma Menu Inquiry (<0.01s)
    shawarma_req_words = [
        "shawarma", "shwarma", "shawarmas", "shawarma chahiye", "shawarma chiye",
        "nahi shawarma", "nahi shawarma chahiye", "shawarma menu", "shawarma list",
        "shawarma options", "kaunse shawarma", "kaunsa shawarma", "shawarma dikhao"
    ]
    is_shawarma_req = any(clean_text == w or clean_text.startswith(f"{w} ") or clean_text.endswith(f" {w}") or f" {w} " in f" {clean_text} " for w in shawarma_req_words)
    has_specific_shawarma = any(s in clean_text for s in [
        "single kabab", "double kabab", "kabab chicken", "chicken shawarma", "zinger shawarma",
        "tikka shawarma", "malai boti", "crunchy", "platter"
    ])
    if is_shawarma_req and not has_specific_shawarma:
        cart["browsing_category"] = "shawarma"
        await save_cart(phone_number, cart)
        history = await get_history(phone_number)
        history.append({"role": "user", "parts": [{"text": message_text}]})
        history.append({"role": "model", "parts": [{"text": SHAWARMA_MENU_TEXT}]})
        await save_history(phone_number, history)
        return {
            "text": SHAWARMA_MENU_TEXT,
            "send_menu_images": False,
            "order_confirmed": False
        }

    # Record any takeaway/pickup intent or delivery choice
    if is_takeaway_text(message_text):
        cart_ta = await get_cart(phone_number)
        cart_ta["order_type"] = "takeaway"
        if not cart_ta.get("address"):
            cart_ta["address"] = "Takeaway / Self-Pickup (Counter)"
            cart_ta["awaiting_order_type"] = False
            cart_ta["awaiting_address"] = False
        await save_cart(phone_number, cart_ta)
    elif is_delivery_choice_only(clean_text):
        cart_del = await get_cart(phone_number)
        cart_del["order_type"] = "delivery"
        cart_del["awaiting_order_type"] = False
        cart_del["awaiting_address"] = True
        await save_cart(phone_number, cart_del)

    # 1. Direct Item Price & Large Quantity Math Calculator (100% accurate, 0ms, no menu images)
    price_reply = analyze_item_price_and_calc(clean_text)
    if price_reply:
        return {
            "text": price_reply,
            "send_menu_images": False
        }

    # Record any customer special instructions (e.g. "cheese kam", "kam sauce", "spicy")
    found_note = detect_special_notes(message_text)
    if found_note:
        cart_note = await get_cart(phone_number)
        cart_note["special_notes"] = found_note
        await save_cart(phone_number, cart_note)

    # 2. Check if general menu pictures should be sent
    should_send_menu_images = await should_send_menu_pictures(phone_number, message_text)
    if should_send_menu_images:
        await mark_customer_welcomed(phone_number)

    # 3. Check AI Engine: FreeLLMAPI (VPS) or Google Gemini
    freellm_key = os.getenv("AI_MODEL_API_KEY", "").strip()
    freellm_base = os.getenv("AI_MODEL_BASE_URL", "").strip() or "http://76.13.18.85:3001/v1"
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    ai_reply = None
    cart = await get_cart(phone_number)
    history = await get_history(phone_number)
    history.append({
        "role": "user",
        "parts": [{"text": message_text}]
    })
    recent_history = history[-12:]

    # Priority 1: FreeLLMAPI on your VPS
    if freellm_key and freellm_key.startswith("freellmapi-"):
        try:
            print(f"[FREELLM VPS] Calling FreeLLMAPI at {freellm_base} for {customer_name} (+{phone_number})...")
            ai_reply = await call_freellm_ai(recent_history, freellm_base, freellm_key, customer_name, phone_number, cart=cart)
            if ai_reply:
                print(f"[FREELLM OK] Reply generated: \"{ai_reply[:60]}...\"")
        except Exception as e:
            print(f"[FREELLM VPS ERROR] {e} -> Falling back to Gemini AI...")

    # Priority 2: Google Gemini AI
    if not ai_reply and gemini_key:
        try:
            print(f"[GEMINI] Calling Gemini AI for {customer_name} (+{phone_number})...")
            ai_reply = await call_gemini_ai(recent_history, gemini_key, customer_name, phone_number, cart=cart)
            if ai_reply:
                print(f"[GEMINI OK] Reply generated: \"{ai_reply[:60]}...\"")
        except Exception as e:
            print(f"[GEMINI ERROR] {e}")

    if ai_reply:
        ai_reply = await apply_ai_action_and_strip(ai_reply, phone_number, user_text=message_text)
        # If the AI asked for a pizza size, persist pending_pizza so replying "small"/"medium"/"large"/"xl" always works
        ai_low = ai_reply.lower()
        if any(q in ai_low for q in ("kis size", "kaunsa size", "kon sa size", "size add karoon", "size mein chahiye")):
            flavor_map = [
                ("fajita", "p_fajita", "Chicken Fajita Pizza", False),
                ("tikka", "p_tikka", "Chicken Tikka Pizza", False),
                ("tandoori", "p_tandoori", "Tandoori Pizza", False),
                ("hot n spicy", "p_hotnspicy", "Hot N Spicy Pizza", False),
                ("malai", "sp_malaiboti", "Malai Boti Special Pizza", True),
                ("bihari", "sp_bihari", "Bihari Kabab Special Pizza", True),
                ("behari", "sp_bihari", "Bihari Kabab Special Pizza", True),
            ]
            for kw, pid, pname, is_sp in flavor_map:
                if kw in ai_low or kw in clean_text:
                    c_p = await get_cart(phone_number)
                    c_p["pending_pizza"] = {"id": pid, "base_name": pname, "is_special": is_sp}
                    await save_cart(phone_number, c_p)
                    break
        history.append({
            "role": "model",
            "parts": [{"text": ai_reply}]
        })
        await save_history(phone_number, history)
        # Strip out any model prefixes like "Character:", "Assistant:", "AI:", etc.
        ai_reply = re.sub(r"^(?:Character|Assistant|Bot|AI|Model)\s*:\s*", "", ai_reply, flags=re.IGNORECASE).strip()
        # Strip out any legacy payment lines to keep template 100% clean and elegant
        ai_reply = re.sub(r"^[ \t]*[^\w\n]*(?:\bpayment\b|\beasypaisa\b|\bcash on delivery\b)[^\n]*\n?", "", ai_reply, flags=re.IGNORECASE | re.MULTILINE).strip()

        # Guard: Strip any AI hallucination claiming that pictures cannot be sent on WhatsApp
        if any(h in ai_reply.lower() for h in [
            "picture nahi bhej", "picture nahi bhejte", "direct picture", "photo nahi bhej",
            "image nahi bhej", "tasveer nahi bhej", "tasweer nahi bhej"
        ]):
            ai_reply = "Yeh raha humara complete menu card! 🍕🔥\n\nAap kya order karna chahenge? 😊"

        try:
            # Check if order was confirmed with final receipt slip vs still asking for confirmation
            is_asking_confirmation = any(q in ai_reply.lower() for q in [
                "kya aap", "confirm karte", "order summary", "jaiza", "reply 'yes'",
                "reply yes", "haan ya confirm", "confirm kar", "finalize karne", "kya ye order confirm"
            ])

            has_slip = (
                not is_asking_confirmation
                and (
                    bool(re.search(r"order\s+#fe-\d{4}\s+confirmed", ai_reply, re.IGNORECASE))
                    or ("confirmed" in ai_reply.lower() and bool(re.search(r"#fe-\d{4}", ai_reply, re.IGNORECASE)))
                )
            )

            cart = await get_cart(phone_number)
            if is_asking_confirmation:
                cart["awaiting_confirmation"] = True
                await save_cart(phone_number, cart)

            if has_slip:
                order_id = f"#FE-{random.randint(1000, 9999)}"
                id_match = re.search(r"#fe-\d{4}", ai_reply, re.IGNORECASE)
                if id_match:
                    order_id = id_match.group(0).upper()

                items_list, subtotal, total = format_cart_summary(cart) if cart.get("items") else ("Items in order receipt", 0, "COD")
                if not cart.get("items"):
                    items_block = re.search(r"Items:\*?\s*\n(.*?)(?:\n\s*\n|\n📝|\n💰)", ai_reply, re.DOTALL | re.IGNORECASE)
                    if items_block:
                        parsed_items = items_block.group(1).strip()
                        if parsed_items:
                            items_list = parsed_items

                total_match = re.search(r"(?:food total|total bill|total)[:\s\*]+rs\.?\s*([\d,]+)", ai_reply, re.IGNORECASE)
                if total_match:
                    total = total_match.group(1).replace(",", "")
                    if subtotal == 0 and total.isdigit():
                        subtotal = int(total)

                delivery_address = cart.get("address")
                if not delivery_address:
                    addr_match = re.search(r"Delivery Address:\*?\s*(.+)", ai_reply, re.IGNORECASE)
                    if addr_match:
                        delivery_address = addr_match.group(1).strip()
                    else:
                        delivery_address = message_text

                special_notes = cart.get("special_notes") or ""
                if not special_notes:
                    note_match = re.search(r"Special Note:\*?\s*(.+)", ai_reply, re.IGNORECASE)
                    if note_match:
                        special_notes = note_match.group(1).strip()

                is_takeaway = (
                    "takeaway" in ai_reply.lower() 
                    or "self-pickup" in ai_reply.lower() 
                    or is_takeaway_text(delivery_address) 
                    or is_takeaway_text(message_text)
                    or (cart and cart.get("order_type") == "takeaway")
                )
                order_type = "takeaway" if is_takeaway else "delivery"
                if is_takeaway and (not delivery_address or delivery_address == message_text):
                    delivery_address = "Takeaway / Self-Pickup (Counter)"

                order_details = {
                    "order_id": order_id,
                    "customer_name": customer_name,
                    "customer_phone": format_phone_number(phone_number),
                    "address": delivery_address,
                    "items_list": items_list,
                    "special_notes": special_notes,
                    "subtotal": subtotal,
                    "delivery_fee": 0,
                    "total": total,
                    "order_type": order_type,
                    "slip": ai_reply
                }
                cart["items"] = []
                cart["address"] = None
                cart["special_notes"] = None
                cart["awaiting_address"] = False
                cart["awaiting_confirmation"] = False
                await save_cart(phone_number, cart)
                await save_history(phone_number, [])
                return {
                    "text": ai_reply,
                    "order_confirmed": True,
                    "order_details": order_details,
                    "send_menu_images": should_send_menu_images
                }

            return {
                "text": ai_reply,
                "order_confirmed": False,
                "send_menu_images": should_send_menu_images
            }
        except Exception as e:
            print(f"[AI REPLY ERROR] {e}")

    print("[FALLBACK] Using local human fallback engine...")
    fallback_res = await generate_human_fallback(phone_number, message_text, customer_name)
    if isinstance(fallback_res, dict):
        fallback_res["send_menu_images"] = should_send_menu_images
        return fallback_res
    return {
        "text": fallback_res,
        "send_menu_images": should_send_menu_images
    }
