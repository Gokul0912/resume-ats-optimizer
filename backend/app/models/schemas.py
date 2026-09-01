from enum import Enum
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ParseWarningLevel(str, Enum):
    info = "info"
    warning = "warning"
    hard_warning = "hard_warning"


class ParseWarning(BaseModel):
    code: str
    message: str
    level: ParseWarningLevel = ParseWarningLevel.warning


class ContactInfo(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    links: list[str] = Field(default_factory=list)


class ResumeBullet(BaseModel):
    id: str
    text: str
    verb: str | None = None
    has_metric: bool = False
    metric: str | None = None
    tags: list[str] = Field(default_factory=list)


class ExperienceItem(BaseModel):
    company: str | None = None
    title: str | None = None
    start: str | None = None
    end: str | None = None
    bullets: list[ResumeBullet] = Field(default_factory=list)


class ProjectItem(BaseModel):
    id: str | None = None
    name: str | None = None
    description: str | None = None
    domain: str | None = None
    repo_url: str | None = None
    demo_url: str | None = None
    tech: list[str] = Field(default_factory=list)
    bullets: list[ResumeBullet] = Field(default_factory=list)


class EducationItem(BaseModel):
    school: str | None = None
    degree: str | None = None
    year: str | None = None


class StructuredResume(BaseModel):
    contact: ContactInfo = Field(default_factory=ContactInfo)
    summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)


class ResumeParseResult(BaseModel):
    raw_text: str
    structured: StructuredResume
    parse_confidence: float = Field(ge=0, le=1)
    warnings: list[ParseWarning] = Field(default_factory=list)


class RankedKeyword(BaseModel):
    term: str
    weight: float = Field(ge=0, le=1)
    frequency: int = Field(ge=1)
    category: str | None = None


class StructuredJobDescription(BaseModel):
    company_name: str | None = None
    role_title: str | None = None
    hard_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    seniority_level: str | None = None
    keywords_ranked: list[RankedKeyword] = Field(default_factory=list)


class JDParseRequest(BaseModel):
    raw_text: str = Field(min_length=20)
    source_url: HttpUrl | None = None
    allow_remote: bool = False


class JDParseResult(BaseModel):
    raw_text: str
    structured: StructuredJobDescription
    removed_boilerplate: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResumeUnit(BaseModel):
    id: str
    kind: str
    text: str


class RequirementMatch(BaseModel):
    term: str
    weight: float = Field(ge=0, le=1)
    category: str | None = None
    best_match_score: float = Field(ge=0, le=1)
    best_match_source: ResumeUnit | None = None
    exact_match: bool = False


class GapReport(BaseModel):
    covered: list[RequirementMatch] = Field(default_factory=list)
    partial: list[RequirementMatch] = Field(default_factory=list)
    missing: list[RequirementMatch] = Field(default_factory=list)


class TailoringGapEntry(BaseModel):
    term: str
    tier: int = Field(ge=1, le=3)
    evidence: str | None = None
    suggestion: str | None = None
    added_to: list[str] = Field(default_factory=list)


class TailorRequest(BaseModel):
    resume: StructuredResume
    job_description: StructuredJobDescription


class TailorResult(BaseModel):
    tailored_resume: StructuredResume
    gap_report: list[TailoringGapEntry] = Field(default_factory=list)


class MatchRequest(BaseModel):
    resume: StructuredResume
    job_description: StructuredJobDescription


class MatchResult(BaseModel):
    gap_report: GapReport
    exact_keyword_coverage: float = Field(ge=0, le=1)
    semantic_coverage: float = Field(ge=0, le=1)
    resume_units: list[ResumeUnit] = Field(default_factory=list)


class AtsRuleStatus(str, Enum):
    passed = "passed"
    warning = "warning"
    failed = "failed"


class AtsRuleCheck(BaseModel):
    code: str
    title: str
    status: AtsRuleStatus
    message: str
    suggestion: str | None = None


class AtsCheckRequest(BaseModel):
    raw_text: str = ""
    resume: StructuredResume | None = None
    parser_warnings: list[ParseWarning] = Field(default_factory=list)
    filename: str | None = None


class AtsCheckResult(BaseModel):
    checks: list[AtsRuleCheck]
    format_compliance_score: float = Field(ge=0, le=1)
    failed_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)


class ScoreBreakdown(BaseModel):
    keyword_coverage: float = Field(ge=0, le=1)
    semantic_relevance: float = Field(ge=0, le=1)
    format_compliance: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)


class ScoreRequest(BaseModel):
    resume: StructuredResume
    match_result: MatchResult
    ats_result: AtsCheckResult


class ScoreResult(BaseModel):
    overall: float = Field(ge=0, le=100)
    breakdown: ScoreBreakdown
    weights: dict[str, float]
    recommendations: list[str] = Field(default_factory=list)


class LlmProviderStatus(str, Enum):
    success = "success"
    skipped = "skipped"
    failed = "failed"


class LlmAttempt(BaseModel):
    provider: str
    status: LlmProviderStatus
    message: str | None = None


class LlmGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    output_schema: dict[str, Any] | None = Field(default=None, alias="schema")
    allow_remote: bool = False

    model_config = ConfigDict(populate_by_name=True)


class LlmGenerateResult(BaseModel):
    text: str
    provider: str
    cached: bool = False
    attempts: list[LlmAttempt] = Field(default_factory=list)


class RewriteTarget(BaseModel):
    id: str
    text: str
    kind: str = "bullet"
    relevant_keywords: list[str] = Field(default_factory=list)


class RewriteRequest(BaseModel):
    targets: list[RewriteTarget]
    used_verbs: list[str] = Field(default_factory=list)
    allow_remote: bool = False


class RewriteSuggestion(BaseModel):
    target_id: str
    before: str
    after: str
    changed_terms: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    provider: str = "deterministic"
    accepted: bool | None = None
    warnings: list[str] = Field(default_factory=list)


class RewriteResult(BaseModel):
    suggestions: list[RewriteSuggestion]


class FabricationSeverity(str, Enum):
    info = "info"
    warning = "warning"
    hard_warning = "hard_warning"


class FabricationFinding(BaseModel):
    term: str
    severity: FabricationSeverity
    message: str


class FabricationCheckRequest(BaseModel):
    source_text: str
    rewritten_text: str
    allowed_terms: list[str] = Field(default_factory=list)


class FabricationCheckResult(BaseModel):
    safe: bool
    findings: list[FabricationFinding] = Field(default_factory=list)
    added_terms: list[str] = Field(default_factory=list)


class ExportRequest(BaseModel):
    resume: StructuredResume
    template_name: str = "ats_single_column"


class ExportArtifact(BaseModel):
    filename: str
    mime_type: str
    base64_content: str
    size_bytes: int = Field(ge=0)


class ExportResult(BaseModel):
    docx: ExportArtifact
    pdf: ExportArtifact
    raw_text: str
    self_check: AtsCheckResult


class CoverLetterRequest(BaseModel):
    resume: StructuredResume
    job_description: StructuredJobDescription
    gap_report: list[TailoringGapEntry] = Field(default_factory=list)
    company_name: str | None = None
    role_title: str | None = None


class CoverLetterResult(BaseModel):
    docx: ExportArtifact
    pdf: ExportArtifact
    raw_text: str


class MasterResumeBank(BaseModel):
    version: int = 1
    updated_at: datetime | None = None
    skills: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "languages": [],
            "tools": [],
            "frameworks": [],
            "domains": [],
            "soft_skills": [],
        }
    )
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    source_notes: list[str] = Field(default_factory=list)


class MasterBankImportRequest(BaseModel):
    resume: StructuredResume
    merge: bool = True


class MasterBankProjectRequest(BaseModel):
    project: ProjectItem


class ApplicationStatus(str, Enum):
    saved = "saved"
    applied = "applied"
    phone_screen = "phone_screen"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"
    withdrawn = "withdrawn"


class ApplicationRecord(BaseModel):
    id: int
    company: str
    role: str
    status: ApplicationStatus = ApplicationStatus.saved
    date_applied: date | None = None
    follow_up_date: date | None = None
    keyword_score: float | None = Field(default=None, ge=0, le=100)
    jd_source_url: str | None = None
    jd_text: str | None = None
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    next_action: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationCreateRequest(BaseModel):
    company: str = Field(min_length=1, max_length=160)
    role: str = Field(min_length=1, max_length=180)
    status: ApplicationStatus = ApplicationStatus.saved
    date_applied: date | None = None
    follow_up_date: date | None = None
    keyword_score: float | None = Field(default=None, ge=0, le=100)
    jd_source_url: str | None = None
    jd_text: str | None = None
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    next_action: str | None = None
    notes: str | None = None


class ApplicationUpdateRequest(BaseModel):
    company: str | None = Field(default=None, min_length=1, max_length=160)
    role: str | None = Field(default=None, min_length=1, max_length=180)
    status: ApplicationStatus | None = None
    date_applied: date | None = None
    follow_up_date: date | None = None
    keyword_score: float | None = Field(default=None, ge=0, le=100)
    jd_source_url: str | None = None
    jd_text: str | None = None
    matched_keywords: list[str] | None = None
    missing_keywords: list[str] | None = None
    next_action: str | None = None
    notes: str | None = None


class ApplicationListResult(BaseModel):
    applications: list[ApplicationRecord]


class ApplicationTrackerSummary(BaseModel):
    total: int
    by_status: dict[str, int]
    response_rate: float = Field(ge=0, le=1)
    interview_conversion_rate: float = Field(ge=0, le=1)
    average_days_to_response: float | None = None
    due_follow_ups: list[ApplicationRecord] = Field(default_factory=list)


class FollowUpReminder(BaseModel):
    application: ApplicationRecord
    due_date: date
    days_since_applied: int | None = None
    reason: str


class FollowUpDraftRequest(BaseModel):
    sender_name: str | None = None
    recruiter_name: str | None = None


class FollowUpDraftResult(BaseModel):
    application_id: int
    subject: str
    body: str
    recommended_next_follow_up_date: date


class FollowUpCompleteRequest(BaseModel):
    next_follow_up_date: date | None = None
    note: str | None = None


class InterviewPrepRequest(BaseModel):
    resume: StructuredResume | None = None
    job_description: StructuredJobDescription
    max_behavioral: int = Field(default=5, ge=1, le=12)
    max_technical: int = Field(default=8, ge=1, le=16)


class InterviewEvidence(BaseModel):
    source_id: str
    source_type: str
    text: str
    score: float = Field(ge=0, le=1)


class StarAnswerSkeleton(BaseModel):
    situation: str
    task: str
    action: list[str] = Field(default_factory=list)
    result: str
    evidence: InterviewEvidence | None = None
    warnings: list[str] = Field(default_factory=list)


class InterviewQuestion(BaseModel):
    id: str
    category: str
    question: str
    mapped_terms: list[str] = Field(default_factory=list)
    rationale: str
    answer_skeleton: StarAnswerSkeleton


class InterviewPrepResult(BaseModel):
    role_title: str | None = None
    company_name: str | None = None
    behavioral_questions: list[InterviewQuestion] = Field(default_factory=list)
    technical_questions: list[InterviewQuestion] = Field(default_factory=list)
    focus_areas: list[str] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)


class ProfileOptimizationRequest(BaseModel):
    resume: StructuredResume | None = None
    target_titles: list[str] = Field(default_factory=list)
    job_description: StructuredJobDescription | None = None


class LinkedInProfileSuggestion(BaseModel):
    headline: str
    about: str
    keyword_focus: list[str] = Field(default_factory=list)
    evidence_used: list[InterviewEvidence] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class OutreachMessageRequest(BaseModel):
    resume: StructuredResume | None = None
    job_description: StructuredJobDescription | None = None
    company_name: str
    role_title: str
    recipient_name: str | None = None
    recipient_role: str | None = None
    channel: str = "linkedin"


class OutreachMessageResult(BaseModel):
    subject: str | None = None
    message: str
    evidence_used: list[InterviewEvidence] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class MultiJDGapAnalysisRequest(BaseModel):
    resume: StructuredResume | None = None
    raw_job_descriptions: list[str] = Field(min_length=1, max_length=20)
    allow_remote: bool = False


class KeywordGapAggregate(BaseModel):
    term: str
    category: str | None = None
    missing_count: int = Field(ge=0)
    partial_count: int = Field(ge=0)
    covered_count: int = Field(ge=0)
    average_weight: float = Field(ge=0, le=1)
    priority_score: float = Field(ge=0)
    sample_roles: list[str] = Field(default_factory=list)


class MultiJDGapAnalysisResult(BaseModel):
    analyzed_count: int = Field(ge=0)
    recurring_gaps: list[KeywordGapAggregate] = Field(default_factory=list)
    covered_keywords: list[KeywordGapAggregate] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class WeeklyDashboardResult(BaseModel):
    period_start: date
    period_end: date
    applications_sent: int = Field(ge=0)
    response_rate: float = Field(ge=0, le=1)
    interview_conversion_rate: float = Field(ge=0, le=1)
    average_days_to_response: float | None = None
    due_follow_ups_count: int = Field(ge=0)
    status_counts: dict[str, int] = Field(default_factory=dict)
    diagnosis: list[str] = Field(default_factory=list)
