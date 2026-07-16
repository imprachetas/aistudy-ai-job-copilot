"""
Real job source adapters.

Approach:
  1. Naukri   — Playwright with stealth (runs in your Docker with real internet)  
  2. LinkedIn — Playwright public listing page
  3. Indeed   — Playwright India site
  4. Wellfound— Playwright  
  5. Glassdoor— Playwright

All adapters log exactly what they fetched so you can see real vs 0 results.
No silent mock fallback — if scraping fails, returns [] so you know it failed.
"""

import json
import logging
import re
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


# ── Location normalizer ────────────────────────────────────────────────────────

# Maps common city names → Naukri/Indeed URL-friendly slugs
CITY_SLUGS = {
    "bangalore":   "bangalore",
    "bengaluru":   "bangalore",
    "hyderabad":   "hyderabad",
    "mumbai":      "mumbai",
    "bombay":      "mumbai",
    "pune":        "pune",
    "chennai":     "chennai",
    "madras":      "chennai",
    "delhi":       "delhi",
    "new delhi":   "delhi",
    "noida":       "noida",
    "gurgaon":     "gurgaon",
    "gurugram":    "gurgaon",
    "kolkata":     "kolkata",
    "calcutta":    "kolkata",
    "ahmedabad":   "ahmedabad",
    "jaipur":      "jaipur",
    "kochi":       "kochi",
    "cochin":      "kochi",
    "remote":      "remote",
    "india":       "india",
}

def _normalize_location(loc: str) -> str:
    """Return URL-safe location slug."""
    key = loc.strip().lower()
    return CITY_SLUGS.get(key, key.replace(" ", "-"))

def _display_location(loc: str) -> str:
    """Return display-friendly location (title case)."""
    key = loc.strip().lower()
    mapped = CITY_SLUGS.get(key, key)
    return mapped.replace("-", " ").title()


class JobSourceAdapter(ABC):
    source_name: str = "manual"

    @abstractmethod
    async def fetch(self, keywords: list[str], location: str, max_results: int = 20) -> list[dict]:
        ...

    def _make(self, **kw) -> dict:
        return {
            "source":          self.source_name,
            "title":           (kw.get("title") or "").strip(),
            "company":         (kw.get("company") or "").strip(),
            "location":        (kw.get("location") or "").strip(),
            "is_remote":       kw.get("is_remote", False),
            "salary_min":      kw.get("salary_min"),
            "salary_max":      kw.get("salary_max"),
            "salary_currency": "INR",
            "jd_text":         kw.get("jd_text", ""),
            "jd_summary":      (kw.get("jd_summary") or kw.get("jd_text",""))[:400],
            "required_skills": kw.get("required_skills") or [],
            "tech_stack":      kw.get("tech_stack") or [],
            "seniority_level": kw.get("seniority_level") or _infer_seniority(kw.get("title","")),
            "domain":          kw.get("domain") or _infer_domain(kw.get("title","") + " " + kw.get("jd_text","")),
            "source_url":      kw.get("source_url", ""),
            "source_job_id":   kw.get("source_job_id") or uuid.uuid4().hex[:12],
            "posted_at":       kw.get("posted_at") or datetime.now(timezone.utc),
        }

    @staticmethod
    def _parse_salary(text: str):
        if not text:
            return None, None
        m = re.search(r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)", text)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2))
            # detect if already in rupees or lakhs
            if hi < 1000:  # likely LPA
                return int(lo * 100000), int(hi * 100000)
            return int(lo), int(hi)
        return None, None

    @staticmethod
    def _extract_skills(text: str) -> list[str]:
        SKILLS = ["Java","Python","JavaScript","TypeScript","Kotlin","Scala","Go",
            "Spring Boot","Spring Cloud","Hibernate","React","Angular","Vue","Node.js",
            "AWS","Azure","GCP","Docker","Kubernetes","Kafka","RabbitMQ","Redis",
            "PostgreSQL","MySQL","Oracle","MongoDB","Cassandra","Elasticsearch",
            "Microservices","REST","GraphQL","gRPC","LangChain","LangGraph",
            "LLM","RAG","Qdrant","GenAI","Terraform","Jenkins","MLOps",
            "Spring","JPA","Hibernate","Maven","Gradle","JUnit","CI/CD"]
        found, tl = [], text.lower()
        for s in SKILLS:
            if re.search(r'\b' + re.escape(s.lower()) + r'\b', tl):
                found.append(s)
        return found[:15]


async def _stealth_page(p, user_agent: str = None):
    """Create a Playwright page with bot-detection evasion."""
    ua = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    browser = await p.chromium.launch(
        headless=True,
        args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--disable-infobars",
            "--window-size=1366,768",
        ],
    )
    ctx = await browser.new_context(
        user_agent=ua,
        viewport={"width": 1366, "height": 768},
        locale="en-IN",
        timezone_id="Asia/Kolkata",
        extra_http_headers={
            "Accept-Language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
            "sec-ch-ua": '"Not A(Brand";v="99", "Google Chrome";v="121", "Chromium";v="121"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
        },
    )
    await ctx.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
        window.chrome = {runtime: {}};
    """)
    page = await ctx.new_page()
    return browser, page


# ── Naukri ─────────────────────────────────────────────────────────────────────

class NaukriAdapter(JobSourceAdapter):
    source_name = "naukri"

    async def fetch(self, keywords: list[str], location: str, max_results: int = 20) -> list[dict]:
        from playwright.async_api import async_playwright
        kw      = " ".join(keywords[:3])
        loc_slug = _normalize_location(location)
        kw_slug  = "-".join(k.lower() for k in keywords[:2])
        url = f"https://www.naukri.com/{kw_slug}-jobs-in-{loc_slug}?k={kw}&l={loc_slug}&nignbevent_src=jobsearchDeskGNB"
        logger.info(f"Naukri URL: {url}")
        jobs = []

        logger.info(f"Naukri: scraping {url}")
        async with async_playwright() as p:
            browser, page = await _stealth_page(p)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(4000)

                # Dismiss any popups
                for sel in ["button#dismiss-button", ".close-btn", "[aria-label='Close']"]:
                    try:
                        btn = await page.query_selector(sel)
                        if btn and await btn.is_visible():
                            await btn.click()
                            await page.wait_for_timeout(500)
                    except Exception:
                        pass

                # Try multiple card selectors
                selectors = [
                    "article.jobTuple",
                    "div.srp-jobtuple-wrapper",
                    ".job-container",
                    "[data-job-id]",
                    ".cust-job-tuple",
                ]
                cards = []
                for sel in selectors:
                    cards = await page.query_selector_all(sel)
                    if cards:
                        logger.info(f"Naukri: found {len(cards)} cards with selector '{sel}'")
                        break

                if not cards:
                    # Try getting job data from page JSON
                    content = await page.content()
                    jobs = self._parse_from_html(content, location)
                    logger.info(f"Naukri: parsed {len(jobs)} jobs from HTML")
                else:
                    for card in cards[:max_results]:
                        try:
                            job = await self._parse_card(card, location)
                            if job:
                                jobs.append(job)
                        except Exception as e:
                            logger.debug(f"Naukri card parse error: {e}")

                logger.info(f"Naukri: total {len(jobs)} jobs scraped")
            except Exception as e:
                logger.warning(f"Naukri Playwright error: {type(e).__name__}: {e}")
            finally:
                await browser.close()
        return jobs

    async def _parse_card(self, card, location: str) -> dict | None:
        title_selectors   = [".title", "a.title", ".job-title", "h2 a", ".jobTitle a"]
        company_selectors = [".subTitle", ".comp-name", ".company-name", ".companyInfo a"]
        sal_selectors     = [".salary", ".sal-wrap .ni-job-tuple-icon-srp-rupee + span", ".sal"]
        skill_selectors   = [".tags-gt li", ".skill-block span", ".tech-stack li"]
        loc_selectors     = [".locWdth", ".location", ".loc"]

        title = company = sal_text = loc_text = ""
        skills = []

        for sel in title_selectors:
            el = await card.query_selector(sel)
            if el:
                title = (await el.inner_text()).strip()
                if title:
                    break

        for sel in company_selectors:
            el = await card.query_selector(sel)
            if el:
                company = (await el.inner_text()).strip()
                if company:
                    break

        if not title or not company:
            return None

        for sel in sal_selectors:
            el = await card.query_selector(sel)
            if el:
                sal_text = (await el.inner_text()).strip()
                if sal_text:
                    break

        for sel in skill_selectors:
            els = await card.query_selector_all(sel)
            if els:
                skills = [(await e.inner_text()).strip() for e in els[:10]]
                skills = [s for s in skills if s]
                if skills:
                    break

        for sel in loc_selectors:
            el = await card.query_selector(sel)
            if el:
                loc_text = (await el.inner_text()).strip()
                if loc_text:
                    break

        sal_min, sal_max = self._parse_salary(sal_text)
        if not skills:
            skills = self._extract_skills(title)

        link_el  = await card.query_selector("a.title, a.jobTitle, h2 a")
        href     = await link_el.get_attribute("href") if link_el else ""
        full_url = href if href.startswith("http") else f"https://www.naukri.com{href}"

        return self._make(
            title=title, company=company,
            location=loc_text or location,
            salary_min=sal_min, salary_max=sal_max,
            required_skills=skills, tech_stack=skills,
            source_url=full_url,
            is_remote="remote" in (loc_text or "").lower(),
        )

    def _parse_from_html(self, html: str, location: str) -> list[dict]:
        """Parse job data from page HTML when card selectors fail."""
        jobs = []
        # Look for JSON data embedded in page
        matches = re.findall(r'"title"\s*:\s*"([^"]+)".*?"companyName"\s*:\s*"([^"]+)"', html)
        for title, company in matches[:20]:
            if title and company and len(title) > 5:
                jobs.append(self._make(title=title, company=company, location=location))
        return jobs


# ── LinkedIn ───────────────────────────────────────────────────────────────────

class LinkedInAdapter(JobSourceAdapter):
    source_name = "linkedin"

    async def fetch(self, keywords: list[str], location: str, max_results: int = 20) -> list[dict]:
        from playwright.async_api import async_playwright
        kw       = "%20".join(keywords[:3])
        loc_disp = _display_location(location)   # LinkedIn needs display name not slug
        url = (
            f"https://www.linkedin.com/jobs/search/?"
            f"keywords={kw}&location={loc_disp}&f_TPR=r86400&position=1&pageNum=0"
        )
        logger.info(f"LinkedIn: scraping {url}")
        jobs = []
        async with async_playwright() as p:
            browser, page = await _stealth_page(p)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)

                # Scroll to load more
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
                await page.wait_for_timeout(1500)

                cards = await page.query_selector_all(".job-search-card, .base-card")
                logger.info(f"LinkedIn: found {len(cards)} cards")

                for card in cards[:max_results]:
                    try:
                        t_el = await card.query_selector(".base-search-card__title, h3")
                        c_el = await card.query_selector(".base-search-card__subtitle, h4")
                        l_el = await card.query_selector(".job-search-card__location")
                        a_el = await card.query_selector("a.base-card__full-link, a")

                        t = (await t_el.text_content()).strip() if t_el else ""
                        c = (await c_el.text_content()).strip() if c_el else ""
                        l = (await l_el.text_content()).strip() if l_el else location
                        h = await a_el.get_attribute("href")   if a_el else ""

                        if t and c:
                            jobs.append(self._make(
                                title=t, company=c, location=l, source_url=h or "",
                            ))
                    except Exception:
                        continue
                logger.info(f"LinkedIn: {len(jobs)} jobs scraped")
            except Exception as e:
                logger.warning(f"LinkedIn error: {type(e).__name__}: {e}")
            finally:
                await browser.close()
        return jobs


# ── Indeed ─────────────────────────────────────────────────────────────────────

class IndeedAdapter(JobSourceAdapter):
    source_name = "indeed"

    async def fetch(self, keywords: list[str], location: str, max_results: int = 20) -> list[dict]:
        from playwright.async_api import async_playwright
        q        = "+".join(keywords[:3])
        loc_slug = _normalize_location(location)
        url = f"https://in.indeed.com/jobs?q={q}&l={loc_slug}&sort=date&fromage=7"
        logger.info(f"Indeed: scraping {url}")
        jobs = []
        async with async_playwright() as p:
            browser, page = await _stealth_page(p)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                await page.wait_for_timeout(2500)

                cards = await page.query_selector_all(".job_seen_beacon, .tapItem, .jobCard")
                logger.info(f"Indeed: found {len(cards)} cards")

                for card in cards[:max_results]:
                    try:
                        t_el = await card.query_selector("h2.jobTitle, [data-testid='jobTitle'] span, .jobTitle span")
                        c_el = await card.query_selector("[data-testid='company-name'], .companyName span")
                        l_el = await card.query_selector("[data-testid='text-location'], .companyLocation")
                        s_el = await card.query_selector(".salary-snippet-container, [data-testid='attribute_snippet_testid']")
                        a_el = await card.query_selector("h2 a, a.jcs-JobTitle, a[id^='job_']")

                        t = (await t_el.inner_text()).strip() if t_el else ""
                        c = (await c_el.inner_text()).strip() if c_el else ""
                        l = (await l_el.inner_text()).strip() if l_el else location
                        s = (await s_el.inner_text()).strip() if s_el else ""
                        h = await a_el.get_attribute("href")  if a_el else ""

                        if t and c:
                            sal_min, sal_max = self._parse_salary(s)
                            full = f"https://in.indeed.com{h}" if h and h.startswith("/") else h
                            jobs.append(self._make(
                                title=t, company=c, location=l,
                                salary_min=sal_min, salary_max=sal_max,
                                source_url=full or "",
                                is_remote="remote" in l.lower(),
                            ))
                    except Exception:
                        continue
                logger.info(f"Indeed: {len(jobs)} jobs scraped")
            except Exception as e:
                logger.warning(f"Indeed error: {type(e).__name__}: {e}")
            finally:
                await browser.close()
        return jobs


# ── Wellfound ──────────────────────────────────────────────────────────────────

class WellfoundAdapter(JobSourceAdapter):
    source_name = "wellfound"

    async def fetch(self, keywords: list[str], location: str, max_results: int = 20) -> list[dict]:
        from playwright.async_api import async_playwright
        kw       = "%20".join(keywords[:3])
        loc_disp = _display_location(location)
        url = f"https://wellfound.com/jobs?q={kw}&l={loc_disp}&remote=true"
        logger.info(f"Wellfound: scraping {url}")
        jobs = []
        async with async_playwright() as p:
            browser, page = await _stealth_page(p)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                await page.wait_for_timeout(3000)

                # Scroll to trigger lazy load
                await page.evaluate("window.scrollTo(0, 600)")
                await page.wait_for_timeout(1500)

                cards = await page.query_selector_all(
                    "[data-test='StartupResult'], .styles_jobResult__ZnYiS, "
                    ".base-result, [class*='JobResult']"
                )
                logger.info(f"Wellfound: found {len(cards)} cards")

                for card in cards[:max_results]:
                    try:
                        t_el = await card.query_selector(
                            "a[data-test='job-title'], [class*='title'], h3 a"
                        )
                        c_el = await card.query_selector(
                            "a[data-test='startup-link'], [class*='startup'], h2 a"
                        )
                        t = (await t_el.inner_text()).strip() if t_el else ""
                        c = (await c_el.inner_text()).strip() if c_el else ""
                        h = await t_el.get_attribute("href")  if t_el else ""

                        if t and c:
                            full = f"https://wellfound.com{h}" if h and h.startswith("/") else h
                            jobs.append(self._make(
                                title=t, company=c, location=location,
                                is_remote=True, source_url=full or "",
                            ))
                    except Exception:
                        continue
                logger.info(f"Wellfound: {len(jobs)} jobs scraped")
            except Exception as e:
                logger.warning(f"Wellfound error: {type(e).__name__}: {e}")
            finally:
                await browser.close()
        return jobs


# ── Glassdoor ──────────────────────────────────────────────────────────────────

class GlassdoorAdapter(JobSourceAdapter):
    source_name = "glassdoor"

    async def fetch(self, keywords: list[str], location: str, max_results: int = 20) -> list[dict]:
        from playwright.async_api import async_playwright
        kw  = "-".join(keywords[:2]).lower()
        url = f"https://www.glassdoor.co.in/Jobs/{kw}-jobs-SRCH_KO0,{len(kw)}.htm"
        logger.info(f"Glassdoor: scraping {url}")
        jobs = []
        async with async_playwright() as p:
            browser, page = await _stealth_page(p)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                await page.wait_for_timeout(3000)

                cards = await page.query_selector_all(
                    "[data-test='jobListing'], .react-job-listing, .JobsList_jobListItem__JBBUV"
                )
                logger.info(f"Glassdoor: found {len(cards)} cards")

                for card in cards[:max_results]:
                    try:
                        t_el = await card.query_selector(
                            "[data-test='job-title'], .jobLink, .JobCard_jobTitle__GLyJ1"
                        )
                        c_el = await card.query_selector(
                            "[data-test='employer-short-name'], .EmployerProfile_employerName__Xemli"
                        )
                        t = (await t_el.inner_text()).strip() if t_el else ""
                        c = (await c_el.inner_text()).strip() if c_el else ""
                        if t and c:
                            jobs.append(self._make(title=t, company=c, location=location))
                    except Exception:
                        continue
                logger.info(f"Glassdoor: {len(jobs)} jobs scraped")
            except Exception as e:
                logger.warning(f"Glassdoor error: {type(e).__name__}: {e}")
            finally:
                await browser.close()
        return jobs


# ── Helpers ────────────────────────────────────────────────────────────────────

def _infer_domain(text: str) -> str:
    t = text.lower()
    if any(x in t for x in ["bank","bfsi","finance","insurance","fintech","payment","lending","wealth","trading"]):
        return "BFSI/Fintech"
    if any(x in t for x in ["health","medical","pharma","hospital","clinical"]):
        return "Healthcare"
    if any(x in t for x in ["ecommerce","retail","shop","marketplace","logistics","supply","delivery"]):
        return "E-commerce/Logistics"
    if any(x in t for x in ["ai","ml","machine learning","genai","llm","data science","agentic"]):
        return "AI/ML"
    return "Technology"

def _infer_seniority(title: str) -> str:
    t = title.lower()
    if any(x in t for x in ["principal","staff","distinguished","fellow","vp","director"]):
        return "principal"
    if any(x in t for x in ["architect","lead","manager","head of","tech lead"]):
        return "lead"
    if any(x in t for x in ["senior","sr.","sr "]):
        return "senior"
    if any(x in t for x in ["junior","jr.","associate","entry","fresher","graduate"]):
        return "junior"
    return "mid"


# ── Registry ───────────────────────────────────────────────────────────────────

_ADAPTERS: dict[str, type[JobSourceAdapter]] = {
    "naukri":    NaukriAdapter,
    "linkedin":  LinkedInAdapter,
    "indeed":    IndeedAdapter,
    "wellfound": WellfoundAdapter,
    "glassdoor": GlassdoorAdapter,
}

def get_all_adapters(sources: list[str]) -> list[JobSourceAdapter]:
    return [_ADAPTERS[s]() for s in sources if s in _ADAPTERS]

def get_adapter(source: str) -> JobSourceAdapter | None:
    cls = _ADAPTERS.get(source)
    return cls() if cls else None