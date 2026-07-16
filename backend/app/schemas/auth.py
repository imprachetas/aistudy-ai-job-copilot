"""
Pydantic v2 schemas for all API request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


# ── Shared ────────────────────────────────────────────────────────────────────

class OKResponse(BaseModel):
    ok: bool = True
    message: str = "success"


# ── Auth ──────────────────────────────────────────────────────────────────────

class TokenPayload(BaseModel):
    sub: str
    role: str
    exp: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = None
    gdpr_consent: bool = Field(..., description="Must be True to register")

    @field_validator("gdpr_consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("GDPR consent is required")
        return v


# ── Profile ───────────────────────────────────────────────────────────────────

class SkillEntry(BaseModel):
    name: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    years: float | None = None


class ExperienceEntry(BaseModel):
    company: str
    role: str
    years: float
    domain: str | None = None
    description: str | None = None


class ProfileResponse(BaseModel):
    id: str
    user_id: str
    skills: list[SkillEntry]
    experience: list[ExperienceEntry]
    education: list[dict]
    certifications: list[dict]
    seniority_level: str | None
    domains: list[str]
    total_years_exp: float
    linkedin_url: str | None
    updated_at: datetime | None

    class Config:
        from_attributes = True


class ProfileUpdateRequest(BaseModel):
    skills: list[SkillEntry] | None = None
    seniority_level: str | None = None
    domains: list[str] | None = None
    linkedin_url: str | None = None
    preferences: dict[str, Any] | None = None


# ── Resume ────────────────────────────────────────────────────────────────────

class ResumeResponse(BaseModel):
    id: str
    version: int
    label: str
    created_for_job_id: str | None
    keyword_changes: list[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ── Jobs ──────────────────────────────────────────────────────────────────────

class JobResponse(BaseModel):
    id: str
    source: str
    title: str
    company: str
    location: str | None
    is_remote: bool
    salary_min: int | None
    salary_max: int | None
    salary_currency: str
    jd_summary: str | None
    required_skills: list[str]
    seniority_level: str | None
    domain: str | None
    tech_stack: list[str]
    posted_at: datetime | None
    crawled_at: datetime
    source_url: str | None

    class Config:
        from_attributes = True


class JobWithScoreResponse(JobResponse):
    match_score: float | None = None
    rank: int | None = None
    why_match: str | None = None
    missing_skills: list[str] = []
    upskilling_suggestions: list[str] = []


class JobListResponse(BaseModel):
    items: list[JobWithScoreResponse]
    total: int
    page: int
    page_size: int


class JobDiscoverRequest(BaseModel):
    sources: list[str] | None = None  # None = all sources
    keywords: list[str] | None = None
    location: str | None = None
    max_per_source: int = Field(default=50, le=200)


# ── Job Scores ────────────────────────────────────────────────────────────────

class ScoreBreakdown(BaseModel):
    skills_score: float
    experience_score: float
    domain_score: float
    seniority_score: float
    ai_exp_score: float
    salary_score: float
    location_score: float
    architecture_score: float


class JobScoreResponse(BaseModel):
    job_id: str
    match_score: float
    rank: int | None
    why_match: str
    missing_skills: list[str]
    upskilling_suggestions: list[str]
    breakdown: ScoreBreakdown
    computed_at: datetime

    class Config:
        from_attributes = True


# ── Applications ──────────────────────────────────────────────────────────────

class ApplicationResponse(BaseModel):
    id: str
    job_id: str
    status: str
    email_subject: str | None
    recruiter_email: str | None
    approval_notified_at: datetime | None
    approved_at: datetime | None
    submitted_at: datetime | None
    follow_up_due_at: datetime | None
    interview_date: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True


class ApplicationApproveRequest(BaseModel):
    edits: dict[str, Any] | None = Field(
        default=None,
        description="Optional edits: {resume_content, cover_letter, email_body, email_subject}"
    )


class ApplicationRejectRequest(BaseModel):
    reason: str | None = None
    learn: bool = True


class ApplicationStatusUpdateRequest(BaseModel):
    status: str
    notes: str | None = None
    interview_date: datetime | None = None
    offer_amount: int | None = None


# ── Cover Letter ──────────────────────────────────────────────────────────────

class CoverLetterResponse(BaseModel):
    id: str
    job_id: str
    content: str
    tone: str | None
    version: int
    created_at: datetime

    class Config:
        from_attributes = True


class CoverLetterGenerateRequest(BaseModel):
    job_id: str
    tone: str | None = None      # if None — auto-detected from company culture
    custom_notes: str | None = None


class CoverLetterRegenerateRequest(BaseModel):
    feedback: str | None = None  # user feedback on previous version
    tone: str | None = None


# ── Recruiter Outreach ────────────────────────────────────────────────────────

class OutreachResponse(BaseModel):
    id: str
    job_id: str
    channel: str
    subject_variants: list[str]
    body: str
    created_at: datetime

    class Config:
        from_attributes = True


# ── Interview Prep ────────────────────────────────────────────────────────────

class InterviewPrepResponse(BaseModel):
    application_id: str
    company_summary: str
    product_summary: str
    tech_stack_analysis: str
    interview_questions: list[str]
    system_design_questions: list[str]
    mock_interview_plan: str
    salary_benchmarks: dict[str, Any]
    generated_at: datetime


# ── Salary Negotiation ────────────────────────────────────────────────────────

class SalaryNegotiationResponse(BaseModel):
    application_id: str
    market_min: int | None
    market_median: int | None
    market_max: int | None
    recommended_ask: int | None
    counter_offer_script: str
    batna_notes: str
    currency: str
    generated_at: datetime


# ── Notifications ─────────────────────────────────────────────────────────────

class NotificationPrefsRequest(BaseModel):
    channels: list[str]   # ["email", "whatsapp", "web"]


# ── Analytics ─────────────────────────────────────────────────────────────────

class AnalyticsSummaryResponse(BaseModel):
    total_jobs_discovered: int
    total_applications: int
    applications_this_week: int
    response_rate: float
    avg_match_score: float
    top_source: str | None
    status_breakdown: dict[str, int]


# ── Learning / Feedback ───────────────────────────────────────────────────────

class FeedbackRequest(BaseModel):
    job_id: str | None = None
    application_id: str | None = None
    action: str = Field(..., description="approved | rejected | archived | not_relevant")
    reason: str | None = None
    learn: bool = True


# ── GDPR ─────────────────────────────────────────────────────────────────────

class GDPRExportResponse(BaseModel):
    user_id: str
    exported_at: datetime
    profile: dict | None
    applications: list[dict]
    feedback: list[dict]
    audit_logs: list[dict]
