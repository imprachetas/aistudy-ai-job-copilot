"""Agent 1 — Resume Intelligence Agent: parse PDF/DOCX → structured profile JSON."""

import hashlib
import io
import json
import logging
import re

from sqlalchemy.ext.asyncio import AsyncSession
from app.core import llm
from app.models.user import Profile, Resume

logger = logging.getLogger(__name__)


PARSE_PROMPT = """You are an expert resume parser. Extract ALL information from the resume text.
Return ONLY a valid JSON object — no markdown, no backticks, no explanation.

JSON structure:
{
  "skills": [{"name": "Java", "confidence": 0.9, "years": 9}],
  "experience": [{"company": "TCS", "role": "Senior Developer", "years": 3.0, "domain": "BFSI", "description": "Led microservices migration"}],
  "education": [{"institution": "VTU", "degree": "B.E. Computer Science", "year": 2015}],
  "certifications": [{"name": "AWS Solutions Architect", "issuer": "Amazon", "year": 2022}],
  "seniority_level": "senior",
  "total_years_exp": 9.0,
  "domains": ["BFSI", "Fintech"],
  "summary": "Senior Java developer with 9 years experience"
}

Rules:
- seniority_level must be one of: junior, mid, senior, lead, principal, architect
- Extract ALL skills mentioned anywhere in the resume
- total_years_exp = sum of all work experience in years
- Return ONLY the JSON object, nothing else"""


class ResumeIntelligenceAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, file_bytes: bytes, filename: str = "") -> Profile:
        # Step 1: Extract raw text
        text = self._extract_text(file_bytes, filename)
        if not text or len(text.strip()) < 50:
            logger.error(f"Resume text extraction failed or too short: {len(text)} chars")
            text = file_bytes.decode("utf-8", errors="ignore")

        logger.info(f"Extracted {len(text)} chars from {filename}")
        logger.debug(f"Resume text preview: {text[:300]}")

        content_hash = hashlib.sha256(text.encode()).hexdigest()

        # Step 2: Get or create profile
        from sqlalchemy import select
        result = await self.db.execute(
            select(Profile).where(Profile.user_id == self.user_id)
        )
        profile = result.scalar_one_or_none()

        # Step 3: Always re-parse if hash changed OR if skills are empty
        skills_empty = not profile or not profile.skills or len(profile.skills) == 0
        hash_changed = not profile or profile.last_resume_hash != content_hash

        if not hash_changed and not skills_empty:
            logger.info("Resume unchanged and skills populated — skipping re-parse")
            return profile

        if not hash_changed and skills_empty:
            logger.info("Hash unchanged but skills empty — forcing re-parse")

        # Step 4: Try LLM parse first
        parsed = await self._parse_with_llm(text)

        # Step 5: If LLM returned empty skills, use regex fallback
        if not parsed.get("skills"):
            logger.warning("LLM returned empty skills — using regex fallback parser")
            parsed = self._parse_with_regex(text)
            logger.info(f"Regex parser found: {len(parsed.get('skills', []))} skills, "
                       f"{len(parsed.get('experience', []))} experiences")

        # Step 6: Save encrypted resume text
        from app.services.encryption import encrypt_text
        try:
            encrypted = encrypt_text(text)
        except Exception as e:
            logger.warning(f"Encryption failed (storing plain): {e}")
            encrypted = text

        version = await self._next_version()
        resume = Resume(
            user_id=self.user_id,
            version=version,
            label="original",
            content_encrypted=encrypted,
        )
        self.db.add(resume)
        await self.db.flush()

        # Step 7: Upsert profile
        if profile is None:
            profile = Profile(user_id=self.user_id)
            self.db.add(profile)

        profile.raw_resume_text  = text[:50000]   # cap at 50k chars
        profile.skills           = parsed.get("skills", [])
        profile.experience       = parsed.get("experience", [])
        profile.education        = parsed.get("education", [])
        profile.certifications   = parsed.get("certifications", [])
        profile.seniority_level  = parsed.get("seniority_level") or "senior"
        profile.total_years_exp  = float(parsed.get("total_years_exp") or 0)
        profile.domains          = parsed.get("domains", [])
        profile.structured_json  = parsed
        profile.last_resume_hash = content_hash

        logger.info(
            f"Profile saved: {len(profile.skills)} skills, "
            f"{len(profile.experience)} experiences, "
            f"seniority={profile.seniority_level}, "
            f"years={profile.total_years_exp}"
        )

        await self.db.flush()

        # Step 8: Embed into Qdrant
        try:
            from app.services.qdrant_service import upsert_profile_embedding
            point_id = await upsert_profile_embedding(profile)
            profile.qdrant_point_id = point_id
            logger.info(f"Qdrant embed OK: {point_id}")
        except Exception as e:
            logger.warning(f"Qdrant embed failed (non-fatal): {e}")

        # Step 9: Update Neo4j skills graph
        try:
            from app.services.neo4j_service import upsert_user_skills
            await upsert_user_skills(str(self.user_id), profile.skills)
        except Exception as e:
            logger.warning(f"Neo4j upsert failed (non-fatal): {e}")

        return profile

    # ── Text extraction ───────────────────────────────────────────────────────

    def _extract_text(self, file_bytes: bytes, filename: str) -> str:
        fname = filename.lower()
        if fname.endswith(".pdf"):
            try:
                return self._extract_pdf(file_bytes)
            except Exception as e:
                logger.warning(f"PDF extraction failed: {e}")
                return ""
        elif fname.endswith(".docx"):
            try:
                return self._extract_docx(file_bytes)
            except Exception as e:
                logger.warning(f"DOCX extraction failed: {e}")
                return ""
        # Unknown extension — try PDF then raw text
        try:
            return self._extract_pdf(file_bytes)
        except Exception:
            return file_bytes.decode("utf-8", errors="ignore")

    def _extract_pdf(self, file_bytes: bytes) -> str:
        import pdfplumber
        parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    parts.append(t)
        return "\n".join(parts)

    def _extract_docx(self, file_bytes: bytes) -> str:
        from docx import Document
        doc = Document(io.BytesIO(file_bytes))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    # ── LLM parser ────────────────────────────────────────────────────────────

    async def _parse_with_llm(self, text: str) -> dict:
        try:
            response = await llm.complete(
                messages=[
                    llm.system(PARSE_PROMPT),
                    llm.user(f"Parse this resume:\n\n{text[:6000]}"),
                ],
                agent="resume",
                temperature=0.1,
                json_mode=True,
            )
            logger.info(f"LLM response length: {len(response)} chars")
            logger.debug(f"LLM raw response: {response[:500]}")

            # Strip markdown code fences if present
            clean = response.strip()
            if clean.startswith("```"):
                clean = re.sub(r"^```(?:json)?\s*", "", clean)
                clean = re.sub(r"\s*```$", "", clean)

            parsed = json.loads(clean)
            logger.info(
                f"LLM parsed: {len(parsed.get('skills', []))} skills, "
                f"{len(parsed.get('experience', []))} experiences"
            )
            return parsed

        except json.JSONDecodeError as e:
            logger.error(f"LLM JSON parse error: {e} | response was: {response[:300] if 'response' in dir() else 'N/A'}")
            return {}
        except Exception as e:
            logger.error(f"LLM call failed: {type(e).__name__}: {e}")
            return {}

    # ── Regex fallback parser (works without any LLM) ─────────────────────────

    def _parse_with_regex(self, text: str) -> dict:
        """
        Rule-based parser — extracts skills, experience, and education
        from raw resume text using keyword matching and regex patterns.
        Runs when LLM is unavailable or returns empty results.
        """
        skills    = self._extract_skills_regex(text)
        exp_years = self._extract_years_exp(text)
        experience= self._extract_experience_regex(text)
        education = self._extract_education_regex(text)
        domains   = self._extract_domains(text)
        seniority = self._classify_seniority(exp_years)

        return {
            "skills":          skills,
            "experience":      experience,
            "education":       education,
            "certifications":  self._extract_certifications(text),
            "seniority_level": seniority,
            "total_years_exp": exp_years,
            "domains":         domains,
            "summary":         f"{seniority.title()} developer with {exp_years:.0f} years experience",
        }

    def _extract_skills_regex(self, text: str) -> list[dict]:
        # Comprehensive tech skills keyword list
        SKILL_KEYWORDS = [
            # Languages
            "Java","Python","JavaScript","TypeScript","Kotlin","Scala","Go","Golang",
            "C++","C#","Ruby","PHP","Swift","Rust","R","COBOL","Groovy",
            # Frameworks
            "Spring Boot","Spring","Spring MVC","Spring Cloud","Hibernate","JPA",
            "React","Angular","Vue","Next.js","Node.js","Express","Django","Flask",
            "FastAPI","Quarkus","Micronaut","Vert.x","Struts","JSF",
            # Cloud & DevOps
            "AWS","Azure","GCP","Google Cloud","Kubernetes","Docker","Helm",
            "Terraform","Ansible","Jenkins","GitLab CI","GitHub Actions","ArgoCD",
            "CI/CD","DevOps","SRE","Linux","Bash","Shell",
            # Databases
            "PostgreSQL","MySQL","Oracle","MongoDB","Redis","Cassandra","DynamoDB",
            "Elasticsearch","Neo4j","InfluxDB","MariaDB","SQLite","DB2","Sybase",
            "SQL","NoSQL","JDBC","JPA","Hibernate",
            # Messaging / Streaming
            "Kafka","RabbitMQ","ActiveMQ","IBM MQ","SQS","Kinesis","Pulsar","NATS",
            # AI / ML
            "LangChain","LangGraph","LlamaIndex","Ollama","OpenAI","LLM","RAG",
            "Qdrant","Pinecone","Weaviate","Vector Database","Machine Learning",
            "Deep Learning","TensorFlow","PyTorch","scikit-learn","Hugging Face",
            "Agentic AI","GenAI","NLP","MLOps",
            # Architecture
            "Microservices","REST","GraphQL","gRPC","SOAP","WebSocket","API Gateway",
            "Event-Driven","CQRS","Event Sourcing","Domain-Driven Design","DDD",
            "Saga Pattern","Circuit Breaker","Service Mesh","Istio",
            # Tools
            "Git","Maven","Gradle","npm","pip","IntelliJ","VS Code","Postman",
            "Swagger","OpenAPI","Jira","Confluence","Sonar","Splunk","Datadog",
            "Prometheus","Grafana","ELK Stack","Kibana","Logstash","Dynatrace",
            # Testing
            "JUnit","Mockito","TestNG","Selenium","Cypress","Jest","Pytest",
            "TDD","BDD","Cucumber",
        ]

        text_lower = text.lower()
        found = []
        seen  = set()

        for skill in SKILL_KEYWORDS:
            key = skill.lower()
            # Match whole word
            pattern = r'\b' + re.escape(key) + r'\b'
            if re.search(pattern, text_lower):
                if key not in seen:
                    seen.add(key)
                    # Estimate years from context (simple heuristic)
                    years = self._estimate_skill_years(text_lower, key)
                    found.append({
                        "name": skill,
                        "confidence": 0.85,
                        "years": years,
                    })

        logger.info(f"Regex found {len(found)} skills")
        return found

    def _estimate_skill_years(self, text: str, skill: str) -> float | None:
        """Try to find 'X years of <skill>' pattern near the skill mention."""
        pattern = r'(\d+(?:\.\d+)?)\s*\+?\s*years?\s+(?:of\s+)?(?:experience\s+(?:with|in)\s+)?' + re.escape(skill)
        m = re.search(pattern, text)
        if m:
            return float(m.group(1))
        return None

    def _extract_years_exp(self, text: str) -> float:
        """Extract total years of experience."""
        patterns = [
            r'(\d+)\+?\s*years?\s+of\s+(?:total\s+)?(?:work\s+)?experience',
            r'(\d+)\+?\s*years?\s+(?:of\s+)?(?:professional\s+)?experience',
            r'experience\s+of\s+(\d+)\+?\s*years?',
            r'(\d+)\+?\s*years?\s+in\s+(?:the\s+)?(?:software|IT|technology)',
        ]
        for pattern in patterns:
            m = re.search(pattern, text.lower())
            if m:
                return float(m.group(1))

        # Fallback: count year ranges in experience sections like "2015 - 2024"
        year_ranges = re.findall(r'(20\d{2}|19\d{2})\s*[-–to]+\s*(20\d{2}|present|current|now)', text.lower())
        if year_ranges:
            import datetime
            current_year = datetime.datetime.now().year
            total = 0.0
            for start, end in year_ranges:
                s = int(start)
                e = current_year if end in ("present", "current", "now") else int(end)
                total += max(0, e - s)
            if total > 0:
                return min(total, 40.0)

        return 0.0

    def _extract_experience_regex(self, text: str) -> list[dict]:
        """Extract work experience entries."""
        entries = []
        # Pattern: Company name near year ranges
        pattern = r'([A-Z][A-Za-z\s&.,]+(?:Ltd|Inc|Corp|Technologies|Solutions|Systems|Services|Pvt)?\.?)\s*[\|•·]?\s*(20\d{2}|19\d{2})\s*[-–]\s*(20\d{2}|Present|Current)'
        matches = re.findall(pattern, text)

        for company, start, end in matches[:10]:
            company = company.strip(" .,|")
            if len(company) < 2:
                continue
            import datetime
            s = int(start)
            e = datetime.datetime.now().year if end.lower() in ("present", "current") else int(end)
            entries.append({
                "company":     company,
                "role":        "Software Developer",
                "years":       float(max(0, e - s)),
                "domain":      "",
                "description": "",
            })

        return entries

    def _extract_education_regex(self, text: str) -> list[dict]:
        """Extract education entries."""
        entries = []
        degrees = [
            "B.E.", "B.Tech", "M.Tech", "M.E.", "MCA", "BCA", "B.Sc", "M.Sc",
            "MBA", "B.Com", "Ph.D", "PhD", "Bachelor", "Master", "Diploma",
        ]
        text_lines = text.split("\n")
        for line in text_lines:
            for degree in degrees:
                if degree.lower() in line.lower():
                    year_match = re.search(r'(20\d{2}|19\d{2})', line)
                    entries.append({
                        "institution": "",
                        "degree":      line.strip()[:100],
                        "year":        int(year_match.group(1)) if year_match else None,
                    })
                    break
        return entries[:5]

    def _extract_certifications(self, text: str) -> list[dict]:
        cert_keywords = [
            "AWS Certified", "Azure Certified", "GCP Professional",
            "Oracle Certified", "Kubernetes CKA", "CKAD", "CKS",
            "PMP", "Scrum Master", "TOGAF", "ITIL",
            "Google Cloud", "Terraform Associate",
        ]
        found = []
        for cert in cert_keywords:
            if cert.lower() in text.lower():
                year_match = re.search(r'(20\d{2})', text[text.lower().find(cert.lower()):text.lower().find(cert.lower())+100])
                found.append({
                    "name":   cert,
                    "issuer": cert.split()[0],
                    "year":   int(year_match.group(1)) if year_match else None,
                })
        return found

    def _extract_domains(self, text: str) -> list[str]:
        DOMAIN_MAP = {
            "BFSI":          ["bank", "banking", "finance", "financial", "insurance", "bfsi", "wealth", "trading", "payment"],
            "Fintech":       ["fintech", "payments", "wallet", "upi", "razorpay", "paytm", "phonepe"],
            "Healthcare":    ["health", "hospital", "clinical", "pharma", "medical", "patient", "ehr"],
            "E-commerce":    ["e-commerce", "ecommerce", "retail", "shopping", "marketplace", "amazon", "flipkart"],
            "Telecom":       ["telecom", "telco", "network", "subscriber", "airtel", "jio"],
            "Logistics":     ["logistics", "supply chain", "warehouse", "shipping", "fleet"],
            "EdTech":        ["education", "edtech", "learning", "student", "course", "lms"],
        }
        text_lower = text.lower()
        found = []
        for domain, keywords in DOMAIN_MAP.items():
            if any(kw in text_lower for kw in keywords):
                found.append(domain)
        return found

    def _classify_seniority(self, years: float) -> str:
        if years < 2:  return "junior"
        if years < 4:  return "mid"
        if years < 7:  return "senior"
        if years < 11: return "lead"
        return "principal"

    async def _next_version(self) -> int:
        from sqlalchemy import select, func
        result = await self.db.execute(
            select(func.count()).select_from(Resume).where(Resume.user_id == self.user_id)
        )
        return (result.scalar_one() or 0) + 1