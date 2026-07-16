"""Agent 2 — LinkedIn Intelligence Agent: scrape or import LinkedIn profile."""

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from app.core import llm
from app.models.user import Profile

logger = logging.getLogger(__name__)


class LinkedInIntelligenceAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, linkedin_url: str) -> Profile:
        try:
            raw_json = await self._scrape(linkedin_url)
        except Exception as e:
            logger.warning(f"LinkedIn scrape failed: {e}. User should use manual export.")
            raw_json = {"error": str(e), "url": linkedin_url}

        return await self._save(linkedin_url, raw_json)

    async def run_from_export(self, export_bytes: bytes, filename: str) -> Profile:
        """Parse a LinkedIn data export (ZIP or JSON)."""
        raw_json = self._parse_export(export_bytes, filename)
        return await self._save(None, raw_json)

    async def _scrape(self, url: str) -> dict:
        """Playwright-based scraper. Requires authenticated LinkedIn session."""
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )
            page = await context.new_page()
            await page.goto(url, wait_until="networkidle", timeout=30000)

            # Extract key sections
            data: dict = {"url": url}
            try:
                data["headline"] = await page.text_content("h2.text-heading-xlarge", timeout=5000)
            except Exception:
                data["headline"] = ""

            try:
                about = await page.text_content("#about ~ div.display-flex span", timeout=5000)
                data["about"] = about or ""
            except Exception:
                data["about"] = ""

            await browser.close()
            return data

    def _parse_export(self, export_bytes: bytes, filename: str) -> dict:
        import zipfile, io
        if filename.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(export_bytes)) as z:
                names = z.namelist()
                profile_file = next((n for n in names if "Profile.csv" in n), None)
                if profile_file:
                    return {"csv_profile": z.read(profile_file).decode("utf-8", errors="ignore")}
                # Try to find any JSON
                json_file = next((n for n in names if n.endswith(".json")), None)
                if json_file:
                    return json.loads(z.read(json_file))
        elif filename.endswith(".json"):
            return json.loads(export_bytes)
        return {}

    async def _save(self, linkedin_url: str | None, raw_json: dict) -> Profile:
        from sqlalchemy import select
        result = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile = result.scalar_one_or_none()

        if profile is None:
            profile = Profile(user_id=self.user_id)
            self.db.add(profile)

        if linkedin_url:
            profile.linkedin_url = linkedin_url
        profile.linkedin_raw_json = raw_json

        # Parse endorsements / skills from raw data if available
        if "skills" in raw_json:
            existing_names = {
                s.get("name", s) if isinstance(s, dict) else s
                for s in (profile.skills or [])
            }
            new_skills = [
                {"name": s, "confidence": 0.9, "years": None}
                for s in raw_json["skills"]
                if s not in existing_names
            ]
            profile.skills = (profile.skills or []) + new_skills

        await self.db.flush()
        return profile
