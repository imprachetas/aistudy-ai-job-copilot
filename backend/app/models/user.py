"""
Database models — AI Job Copilot
10 tables: users, profiles, resumes, jobs, job_scores,
           applications, cover_letters, outreach_msgs, feedback, audit_logs
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Enum, Float,
    ForeignKey, Index, Integer, JSON, String, Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())

def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Enums ─────────────────────────────────────────────────────────────────────

class UserRole(str, enum.Enum):
    USER = "user"
    ADMIN = "admin"

class ApplicationStatus(str, enum.Enum):
    DISCOVERED = "discovered"
    SCORED = "scored"
    DRAFT_READY = "draft_ready"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    SCREENING = "screening"
    INTERVIEW_SCHEDULED = "interview_scheduled"
    OFFER_RECEIVED = "offer_received"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    ARCHIVED = "archived"

class JobSource(str, enum.Enum):
    LINKEDIN = "linkedin"
    NAUKRI = "naukri"
    INDEED = "indeed"
    WELLFOUND = "wellfound"
    GLASSDOOR = "glassdoor"
    FOUNDIT = "foundit"
    COMPANY_PORTAL = "company_portal"
    MANUAL = "manual"


# ── Users ─────────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id                   = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    email                = Column(String(255), unique=True, nullable=False, index=True)
    password_hash        = Column(String(255), nullable=False)
    full_name            = Column(String(255))
    role                 = Column(Enum(UserRole), default=UserRole.USER, nullable=False)
    is_active            = Column(Boolean, default=True, nullable=False)
    gdpr_consent_at      = Column(DateTime(timezone=True))
    notification_channels = Column(JSON, default=lambda: ["email", "web"])
    preferences          = Column(JSON, default=dict)
    created_at           = Column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at           = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    profile      = relationship("Profile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    resumes      = relationship("Resume", back_populates="user", cascade="all, delete-orphan")
    applications = relationship("Application", back_populates="user", cascade="all, delete-orphan")
    feedback     = relationship("Feedback", back_populates="user", cascade="all, delete-orphan")
    audit_logs   = relationship("AuditLog", back_populates="user")


# ── Profiles ──────────────────────────────────────────────────────────────────

class Profile(Base):
    __tablename__ = "profiles"

    id                = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id           = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    raw_resume_text   = Column(Text)
    linkedin_url      = Column(String(512))
    linkedin_raw_json = Column(JSON)
    structured_json   = Column(JSON)
    skills            = Column(JSON, default=list)
    experience        = Column(JSON, default=list)
    education         = Column(JSON, default=list)
    certifications    = Column(JSON, default=list)
    seniority_level   = Column(String(50))
    domains           = Column(JSON, default=list)
    total_years_exp   = Column(Float, default=0.0)
    qdrant_point_id   = Column(String(64))
    last_resume_hash  = Column(String(64))
    created_at        = Column(DateTime(timezone=True), default=_now)
    updated_at        = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    user = relationship("User", back_populates="profile")


# ── Resumes ───────────────────────────────────────────────────────────────────

class Resume(Base):
    __tablename__ = "resumes"

    id                  = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id             = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"))
    version             = Column(Integer, default=1)
    label               = Column(String(255), default="original")
    content_encrypted   = Column(Text)
    created_for_job_id  = Column(UUID(as_uuid=False), ForeignKey("jobs.id"), nullable=True)
    keyword_changes     = Column(JSON, default=list)
    created_at          = Column(DateTime(timezone=True), default=_now)

    user = relationship("User", back_populates="resumes")
    job  = relationship("Job", foreign_keys=[created_for_job_id])


# ── Jobs ──────────────────────────────────────────────────────────────────────

class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_source_hash", "source", "content_hash", unique=True),)

    id               = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    source           = Column(Enum(JobSource), nullable=False, default=JobSource.MANUAL)
    source_url       = Column(String(1024))
    source_job_id    = Column(String(255))
    content_hash     = Column(String(64), nullable=False)
    title            = Column(String(512), nullable=False)
    company          = Column(String(512), nullable=False)
    location         = Column(String(512))
    is_remote        = Column(Boolean, default=False)
    salary_min       = Column(BigInteger)
    salary_max       = Column(BigInteger)
    salary_currency  = Column(String(10), default="INR")
    jd_text          = Column(Text)
    jd_summary       = Column(Text)
    required_skills  = Column(JSON, default=list)
    required_years_exp = Column(Float)
    seniority_level  = Column(String(50))
    domain           = Column(String(255))
    tech_stack       = Column(JSON, default=list)
    qdrant_point_id  = Column(String(64))
    posted_at        = Column(DateTime(timezone=True))
    crawled_at       = Column(DateTime(timezone=True), default=_now)
    is_active        = Column(Boolean, default=True)

    scores       = relationship("JobScore", back_populates="job", cascade="all, delete-orphan")
    applications = relationship("Application", back_populates="job")


# ── Job Scores ────────────────────────────────────────────────────────────────

class JobScore(Base):
    __tablename__ = "job_scores"
    __table_args__ = (Index("ix_job_scores_user_job", "user_id", "job_id", unique=True),)

    id                    = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    job_id                = Column(UUID(as_uuid=False), ForeignKey("jobs.id", ondelete="CASCADE"))
    user_id               = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"))
    match_score           = Column(Float, nullable=False, default=0.0)
    skills_score          = Column(Float, default=0.0)
    experience_score      = Column(Float, default=0.0)
    domain_score          = Column(Float, default=0.0)
    seniority_score       = Column(Float, default=0.0)
    ai_exp_score          = Column(Float, default=0.0)
    salary_score          = Column(Float, default=0.0)
    location_score        = Column(Float, default=0.0)
    architecture_score    = Column(Float, default=0.0)
    why_match             = Column(Text)
    missing_skills        = Column(JSON, default=list)
    upskilling_suggestions = Column(JSON, default=list)
    rank                  = Column(Integer)
    rank_score            = Column(Float, default=0.0)
    computed_at           = Column(DateTime(timezone=True), default=_now)

    job = relationship("Job", back_populates="scores")


# ── Applications ──────────────────────────────────────────────────────────────

class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (Index("ix_applications_user_status", "user_id", "status"),)

    id                      = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id                 = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"))
    job_id                  = Column(UUID(as_uuid=False), ForeignKey("jobs.id"))
    resume_id               = Column(UUID(as_uuid=False), ForeignKey("resumes.id"), nullable=True)
    cover_letter_id         = Column(UUID(as_uuid=False), ForeignKey("cover_letters.id"), nullable=True)
    status                  = Column(Enum(ApplicationStatus), default=ApplicationStatus.DISCOVERED, nullable=False)
    email_draft             = Column(Text)
    email_subject           = Column(String(512))
    recruiter_email         = Column(String(255))
    recruiter_name          = Column(String(255))
    outreach_msg_id         = Column(UUID(as_uuid=False), ForeignKey("outreach_msgs.id"), nullable=True)
    approval_notified_at    = Column(DateTime(timezone=True))
    approved_at             = Column(DateTime(timezone=True))
    rejected_at             = Column(DateTime(timezone=True))
    rejection_reason        = Column(Text)
    submitted_at            = Column(DateTime(timezone=True))
    submission_confirmation = Column(Text)
    follow_up_due_at        = Column(DateTime(timezone=True))
    interview_date          = Column(DateTime(timezone=True))
    offer_amount            = Column(BigInteger)
    offer_currency          = Column(String(10))
    notes                   = Column(Text)
    created_at              = Column(DateTime(timezone=True), default=_now)
    updated_at              = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    user         = relationship("User", back_populates="applications")
    job          = relationship("Job", back_populates="applications")
    resume       = relationship("Resume", foreign_keys=[resume_id])
    cover_letter = relationship("CoverLetter", foreign_keys=[cover_letter_id])
    feedback     = relationship("Feedback", back_populates="application")


# ── Cover Letters ─────────────────────────────────────────────────────────────

class CoverLetter(Base):
    __tablename__ = "cover_letters"

    id         = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id    = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"))
    job_id     = Column(UUID(as_uuid=False), ForeignKey("jobs.id"))
    content    = Column(Text, nullable=False)
    tone       = Column(String(50))
    version    = Column(Integer, default=1)
    created_at = Column(DateTime(timezone=True), default=_now)


# ── Outreach Messages ─────────────────────────────────────────────────────────

class OutreachMsg(Base):
    __tablename__ = "outreach_msgs"

    id               = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id          = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"))
    job_id           = Column(UUID(as_uuid=False), ForeignKey("jobs.id"))
    channel          = Column(String(50))
    subject_variants = Column(JSON, default=list)
    body             = Column(Text)
    created_at       = Column(DateTime(timezone=True), default=_now)


# ── Feedback ──────────────────────────────────────────────────────────────────

class Feedback(Base):
    __tablename__ = "feedback"

    id             = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id        = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"))
    application_id = Column(UUID(as_uuid=False), ForeignKey("applications.id"), nullable=True)
    job_id         = Column(UUID(as_uuid=False), ForeignKey("jobs.id"), nullable=True)
    action         = Column(String(50), nullable=False)
    reason         = Column(Text)
    learn          = Column(Boolean, default=True)
    created_at     = Column(DateTime(timezone=True), default=_now)

    user        = relationship("User", back_populates="feedback")
    application = relationship("Application", back_populates="feedback")


# ── Audit Logs ────────────────────────────────────────────────────────────────

class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_user_created", "user_id", "created_at"),)

    id            = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id       = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
    action        = Column(String(255), nullable=False)
    resource_type = Column(String(100))
    resource_id   = Column(String(64))
    ip_address    = Column(String(45))
    user_agent    = Column(String(512))
    extra         = Column(JSON, default=dict)
    created_at    = Column(DateTime(timezone=True), default=_now, nullable=False)

    user = relationship("User", back_populates="audit_logs")
