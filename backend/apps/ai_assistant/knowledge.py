"""
Builds the text the website chatbot is grounded on, straight from the database,
so whatever is published through the Django admin is what the assistant knows.
"""
from django.core.cache import cache

CACHE_KEY = 'ai_assistant:knowledge:v1'
CACHE_SECONDS = 300
MAX_BLOG_CHARS = 6000  # per article, keeps the prompt a sensible size

SITE_PAGES = [
    ('Home', '/'),
    ('About us', '/about'),
    ('Services', '/services'),
    ('Projects / portfolio', '/projects'),
    ('Cost estimator (instant price range)', '/estimator'),
    ('Blog', '/blog'),
    ('Careers / job openings', '/careers'),
    ('Contact', '/contact'),
    ('Request a quote', '/request-quote'),
]


def _clip(text, limit):
    text = (text or '').strip()
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + ' …'


def _section(title, lines):
    lines = [l for l in lines if l]
    return f"## {title}\n" + "\n".join(lines) if lines else ''


def build_knowledge_text():
    from apps.core.models import CompanySettings, FAQ, SiteStatistic, TeamMember
    from apps.services.models import Service
    from apps.projects.models import Project
    from apps.blog.models import BlogPost
    from apps.careers.models import JobPosting
    from apps.testimonials.models import Testimonial
    from .models import KnowledgeEntry
    from .services import ESTIMATOR_RATES_TEXT

    parts = []
    published = 'published'

    c = CompanySettings.objects.first()
    if c:
        parts.append(_section('Company details', [
            f"Name: {c.company_name} (brand: {c.brand_name})",
            f"Tagline: {c.tagline}",
            f"Website: {c.primary_domain}",
            f"Phone: {c.primary_phone}" + (f", {c.secondary_phone}" if c.secondary_phone else ''),
            f"WhatsApp: {c.whatsapp_number}" if c.whatsapp_number else '',
            f"Email: {c.email}" if c.email else '',
            "Location: " + ", ".join(x for x in [c.address, c.city, c.region, c.country] if x),
            f"Business hours: {c.business_hours}" if c.business_hours else '',
            "Social media: " + ", ".join(x for x in [
                c.instagram_url and f"Instagram {c.instagram_handle} ({c.instagram_url})",
                c.tiktok_url and f"TikTok {c.tiktok_handle} ({c.tiktok_url})",
                c.youtube_url and f"YouTube {c.youtube_handle} ({c.youtube_url})",
                c.facebook_url and f"Facebook ({c.facebook_url})",
                c.linkedin_url and f"LinkedIn ({c.linkedin_url})",
            ] if x),
            f"About: {c.footer_text}" if c.footer_text else '',
        ]))

    parts.append(_section('Website pages', [f"- {name}: {path}" for name, path in SITE_PAGES]))

    stats = SiteStatistic.objects.filter(is_active=True).order_by('display_order')
    parts.append(_section('Company statistics', [f"- {s.label}: {s.value}{s.suffix}" for s in stats]))

    lines = []
    for s in Service.objects.filter(status=published).prefetch_related('features').order_by('display_order'):
        lines.append(f"### {s.name} (page: /services/{s.slug})\n{s.short_description}\n{_clip(s.description, 2500)}")
        for f in s.features.all().order_by('display_order'):
            lines.append(f"- {f.title}" + (f": {f.description}" if f.description else ''))
    parts.append(_section('Services offered', lines))

    entries = KnowledgeEntry.objects.filter(is_active=True)
    parts.append(_section('Company knowledge base (written by ESHAG staff)', [
        f"### {e.title} ({e.get_category_display()})\n{e.content.strip()}" for e in entries
    ]))

    faqs = FAQ.objects.filter(is_active=True).order_by('display_order')
    parts.append(_section('Frequently asked questions', [f"Q: {f.question}\nA: {f.answer}" for f in faqs]))

    parts.append(_section('Online cost estimator', [ESTIMATOR_RATES_TEXT]))

    lines = []
    for p in Project.objects.filter(status=published).order_by('display_order')[:30]:
        lines.append(
            f"- {p.title} (page: /projects/{p.slug}) — {p.get_project_type_display()}, "
            f"{p.get_project_status_display()}, {p.location}. {p.short_description}"
        )
    parts.append(_section('Projects / portfolio', lines))

    team = TeamMember.objects.filter(is_active=True).order_by('display_order')
    parts.append(_section('Team', [f"- {t.name}, {t.role}" + (f": {_clip(t.bio, 300)}" if t.bio else '') for t in team]))

    jobs = JobPosting.objects.filter(status=published, is_active=True)
    parts.append(_section('Open job positions (apply at /careers)', [
        f"- {j.title} ({j.department}, {j.location}, {j.get_employment_type_display()})"
        + (f", apply by {j.application_deadline:%d %B %Y}" if j.application_deadline else '')
        for j in jobs
    ]) or "## Open job positions\nThere are no open positions listed right now; candidates can check /careers later.")

    reviews = Testimonial.objects.filter(is_approved=True)[:10]
    parts.append(_section('Client testimonials', [
        f"- {t.client_name}" + (f" ({t.client_title})" if t.client_title else '') + f": \"{_clip(t.quote, 400)}\""
        for t in reviews
    ]))

    lines = []
    for b in BlogPost.objects.filter(status=published).order_by('-published_at')[:15]:
        lines.append(f"### {b.title} (article: /blog/{b.slug})\n{_clip(b.content, MAX_BLOG_CHARS)}")
    parts.append(_section('Blog articles written by ESHAG', lines))

    return "\n\n".join(p for p in parts if p)


def get_knowledge_text():
    text = cache.get(CACHE_KEY)
    if text is None:
        text = build_knowledge_text()
        cache.set(CACHE_KEY, text, CACHE_SECONDS)
    return text
