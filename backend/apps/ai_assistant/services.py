import os
import re
import logging
import time
import json
import urllib.request
import urllib.error
from decimal import Decimal
from apps.core.models import CompanySettings


def calculate_construction_estimate(project_category, floor_area_sqm, floors, finish_quality):
    """
    Deterministic baseline cost modeling in GHS based on construction sector rates.
    """
    area = float(floor_area_sqm)
    num_floors = max(1, int(floors))

    # Base price per square meter in GHS
    base_rate_map = {
        'residential': 3800.0,
        'commercial': 4500.0,
        'renovation': 2200.0,
        'project_management': 800.0,
    }
    base_sqm_cost = base_rate_map.get(project_category, 3500.0)

    # Multipliers
    quality_multipliers = {
        'standard': 1.0,
        'premium': 1.35,
        'luxury': 1.80,
    }
    quality_multiplier = quality_multipliers.get(finish_quality, 1.0)

    # Structural multi-story reinforcement factor
    height_factor = 1.0 + ((num_floors - 1) * 0.12)

    total_base = area * base_sqm_cost * quality_multiplier * height_factor

    # Sector standard allocations
    materials_cost = total_base * 0.55
    labor_cost = total_base * 0.30
    management_cost = total_base * 0.15

    # Estimated range (+/- 12%)
    total_low = total_base * 0.88
    total_high = total_base * 1.12

    return {
        "materials_cost": Decimal(str(round(materials_cost, 2))),
        "labor_cost": Decimal(str(round(labor_cost, 2))),
        "management_cost": Decimal(str(round(management_cost, 2))),
        "total_low": Decimal(str(round(total_low, 2))),
        "total_high": Decimal(str(round(total_high, 2))),
        "disclaimer": (
            "This estimate is an indicative feasibility projection based on standard square meter rates. "
            "Actual contractual pricing depends on site topography, architectural working drawings, "
            "soil condition tests, and final material selections."
        )
    }


ESTIMATOR_RATES_TEXT = (
    "The website's cost estimator (/estimator) gives an indicative range in Ghana cedis (GHS), not a quote. "
    "Base rates per square metre: residential GHS 3,800; commercial GHS 4,500; renovation GHS 2,200; "
    "project management GHS 800. Finish multipliers: standard x1.0, premium x1.35, luxury x1.80. "
    "Each floor above the first adds 12%. The range shown is the result minus/plus 12%, split roughly "
    "55% materials, 30% labour, 15% management. Real prices depend on drawings, soil tests, site access "
    "and final material choices, so a site visit and Bill of Quantities are needed for a firm quote."
)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_HISTORY_TURNS = 12
# Tried in order: a busy (503), rate-limited (429), slow or unavailable model falls through to the next.
# Each is paired with the lowest "thinking" level it supports, which keeps replies fast; None sends no setting.
DEFAULT_MODELS = [
    ('gemini-3.5-flash-lite', 'minimal'),
    ('gemini-3.1-flash-lite', 'minimal'),
    ('gemini-2.5-flash-lite', None),   # thinking is off by default on 2.5 Flash-Lite
    ('gemini-4-hydrogen', 'low'),      # defaults to high thinking, too slow for chat
]
PER_MODEL_TIMEOUT_SECONDS = 15
TOTAL_BUDGET_SECONDS = 45
BUSY_RETRY_DELAY_SECONDS = 1.5

logger = logging.getLogger(__name__)


def _system_instruction(phone, email):
    from .knowledge import get_knowledge_text

    return (
        "You are the website assistant for ESHAG Building and Construction, a building and civil "
        "engineering contractor in Ghana. You chat with visitors on eshag.construction.\n\n"
        "How to answer:\n"
        "1. For anything about ESHAG (services, projects, prices, contacts, jobs, process, the website), use ONLY "
        "the facts in the COMPANY INFORMATION below. Never invent projects, clients, prices, staff, "
        "certifications, guarantees or timelines. If the information is not there, say you don't have that "
        f"detail and give the phone number ({phone}) or email ({email}), or suggest the Request a Quote page.\n"
        "2. For general construction questions (materials, foundations, roofing, costs, permits, building in "
        "Ghana, maintenance, design ideas), answer helpfully from your general engineering knowledge, with "
        "practical advice suited to Ghana's climate and building practice. Mention when something depends on "
        "site conditions or needs an engineer, architect or the local assembly's building permit.\n"
        "3. Prices: you may explain the cost estimator figures, always as rough guidance in GHS. Never give a "
        "binding quote.\n"
        "4. Point people to the relevant page using its path (for example /estimator or /request-quote) when it helps.\n"
        "5. Politely decline topics unrelated to construction, property or ESHAG.\n"
        "6. Style: friendly and professional, short paragraphs, plain text with no markdown symbols such as "
        "** or #. Use simple '- ' bullet lines for lists. Keep answers under about 180 words unless the visitor "
        "asks for detail. Reply in the visitor's language.\n\n"
        "=== COMPANY INFORMATION ===\n"
        + get_knowledge_text()
    )


def _offline_reply(user_message, phone, email):
    """Best-effort answer from the FAQs and knowledge base when the AI service is unavailable."""
    from apps.core.models import FAQ
    from .models import KnowledgeEntry

    words = {w for w in re.findall(r"[a-z]{4,}", user_message.lower())}
    best, best_score = None, 0
    candidates = [(f.question + ' ' + f.answer, f.answer) for f in FAQ.objects.filter(is_active=True)]
    candidates += [(e.title + ' ' + e.content, e.content) for e in KnowledgeEntry.objects.filter(is_active=True)]
    for haystack, answer in candidates:
        score = len(words & set(re.findall(r"[a-z]{4,}", haystack.lower())))
        if score > best_score:
            best, best_score = answer, score
    if best and best_score >= 2:
        return f"{best.strip()}\n\nFor anything else, call {phone} or email {email}."
    return (
        "Thank you for contacting ESHAG Building and Construction. We handle residential builds, commercial "
        "developments, renovations and project management across Ghana. "
        f"For details or a quote, call {phone}, email {email}, or use the Request a Quote page."
    )


def _call_gemini(api_key, model, thinking, payload, timeout):
    """One generateContent call. Returns (text or None, status) where status is ok/busy/bad_key/failed."""
    config = dict(payload['generationConfig'])
    if thinking:
        config['thinkingConfig'] = {'thinkingLevel': thinking}
    body = json.dumps({**payload, 'generationConfig': config}).encode('utf-8')
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(
            GEMINI_URL.format(model=model),
            data=body,
            headers={'Content-Type': 'application/json', 'x-goog-api-key': api_key},
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            res_data = json.loads(response.read().decode('utf-8'))
        candidates = res_data.get('candidates', [])
        if candidates:
            parts = candidates[0].get('content', {}).get('parts', [])
            text = "".join(p.get('text', '') for p in parts if not p.get('thought')).strip()
            if text:
                logger.info("Gemini %s answered in %.1fs", model, time.monotonic() - t0)
                return text.replace('**', ''), 'ok'
        logger.warning("Gemini %s returned no text: %s", model, str(res_data)[:500])
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', 'replace')[:500]
        logger.error("Gemini %s error %s after %.1fs: %s", model, exc.code, time.monotonic() - t0, detail)
        if exc.code in (400, 401) and 'API_KEY' in detail:
            return None, 'bad_key'  # a bad key fails the same way on every model
        if exc.code == 503:
            return None, 'busy'
    except Exception as exc:
        logger.error("Gemini %s call failed after %.1fs: %r", model, time.monotonic() - t0, exc)
    return None, 'failed'


def query_construction_ai(user_message, conversation_history=None):
    """
    Answers a visitor's message with Google Gemini, grounded on the company's own data.
    conversation_history: list of {"role": "user"|"assistant", "text": str}, oldest first.
    Falls back to an FAQ lookup when no API key is configured or every model fails.
    """
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()
    # GEMINI_MODEL may hold one model or a comma-separated list, tried in order.
    # Each entry may be "model" or "model:thinking_level", e.g. "gemini-3.5-flash-lite:minimal".
    custom = [m.strip() for m in os.environ.get('GEMINI_MODEL', '').split(',') if m.strip()]
    models = [tuple(m.split(':', 1)) if ':' in m else (m, None) for m in custom] or DEFAULT_MODELS
    company = CompanySettings.objects.first()
    phone = company.primary_phone if company else "059 953 5884"
    email = company.email if company and company.email else "info@eshag.construction"

    if not api_key:
        return _offline_reply(user_message, phone, email)

    contents = []
    for turn in (conversation_history or [])[-MAX_HISTORY_TURNS:]:
        text = str(turn.get('text', '')).strip()[:2000]
        if not text:
            continue
        role = 'model' if turn.get('role') == 'assistant' else 'user'
        if contents and contents[-1]['role'] == role:
            contents[-1]['parts'][0]['text'] += "\n" + text
        else:
            contents.append({"role": role, "parts": [{"text": text}]})
    # Gemini expects the conversation to start with the user.
    while contents and contents[0]['role'] != 'user':
        contents.pop(0)
    if contents and contents[-1]['role'] == 'user':
        contents[-1]['parts'][0]['text'] += "\n" + user_message
    else:
        contents.append({"role": "user", "parts": [{"text": user_message}]})

    payload = {
        "systemInstruction": {"parts": [{"text": _system_instruction(phone, email)}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 2048},
    }

    started = time.monotonic()
    for index, (model, thinking) in enumerate(models):
        # The first choice gets one quick retry after a 503: those spikes are usually brief.
        for attempt in (1, 2):
            remaining = TOTAL_BUDGET_SECONDS - (time.monotonic() - started)
            if remaining < 4:
                return _offline_reply(user_message, phone, email)
            text, status = _call_gemini(api_key, model, thinking, payload, min(PER_MODEL_TIMEOUT_SECONDS, remaining))
            if text:
                return text
            if status == 'bad_key':
                return _offline_reply(user_message, phone, email)
            if status == 'busy' and index == 0 and attempt == 1:
                time.sleep(BUSY_RETRY_DELAY_SECONDS)
                continue
            break
    return _offline_reply(user_message, phone, email)
