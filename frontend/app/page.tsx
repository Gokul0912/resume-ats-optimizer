"use client";

import { AlertTriangle, BarChart3, Download, FileText, Play, Plus, Save, Send, ShieldCheck, Sparkles, Trash2, Upload } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  addMasterProject,
  analyzeMatch,
  analyzeMultiJdGaps,
  buildCoverLetter,
  buildExport,
  calculateScore,
  checkAts,
  completeFollowUp,
  createApplication,
  deleteApplication,
  deleteMasterProject,
  draftFollowUp,
  fetchApplicationSummary,
  fetchApplications,
  fetchDueFollowUps,
  fetchMasterBank,
  fetchWeeklyDashboard,
  generateOutreachMessage,
  generateInterviewPrep,
  importResumeToMasterBank,
  optimizeLinkedInProfile,
  parseJobDescription,
  parseResume,
  suggestRewrites,
  tailorResume,
  updateApplication
} from "../lib/api";

type Tab = "projects" | "tracker" | "dashboard" | "gaps" | "ats" | "rewrites" | "prep" | "profile" | "export";
type ApplicationStatus = "saved" | "applied" | "phone_screen" | "interview" | "offer" | "rejected" | "withdrawn";

type GapTask = {
  status: "planned" | "in_progress" | "complete";
  targetDate?: string;
  completedEvidence?: string;
};

type ProjectLibraryItem = {
  id: string;
  name: string;
  domain: string;
  description: string;
  repo_url: string;
  demo_url: string;
  tech: string;
  bullets: string;
};

type MasterProjectItem = {
  id?: string | null;
  name?: string | null;
  domain?: string | null;
  description?: string | null;
  repo_url?: string | null;
  demo_url?: string | null;
  tech?: string[];
  bullets?: Array<{ id?: string; text: string; has_metric?: boolean; tags?: string[] }>;
};

type ApplicationRecord = {
  id: number;
  company: string;
  role: string;
  status: ApplicationStatus;
  date_applied?: string | null;
  follow_up_date?: string | null;
  keyword_score?: number | null;
  matched_keywords: string[];
  missing_keywords: string[];
  next_action?: string | null;
  notes?: string | null;
  updated_at: string;
};

type FollowUpReminder = {
  application: ApplicationRecord;
  due_date: string;
  days_since_applied?: number | null;
  reason: string;
};

type FollowUpDraft = {
  application_id: number;
  subject: string;
  body: string;
  recommended_next_follow_up_date: string;
};

type InterviewQuestion = {
  id: string;
  category: string;
  question: string;
  mapped_terms: string[];
  rationale: string;
  answer_skeleton: {
    situation: string;
    task: string;
    action: string[];
    result: string;
    evidence?: { source_id: string; source_type: string; text: string; score: number } | null;
    warnings: string[];
  };
};

type InterviewPrepResult = {
  role_title?: string | null;
  company_name?: string | null;
  behavioral_questions: InterviewQuestion[];
  technical_questions: InterviewQuestion[];
  focus_areas: string[];
  evidence_gaps: string[];
};

type LinkedInSuggestion = {
  headline: string;
  about: string;
  keyword_focus: string[];
  evidence_used: Array<{ source_id: string; source_type: string; text: string; score: number }>;
  warnings: string[];
};

type OutreachResult = {
  subject?: string | null;
  message: string;
  evidence_used: Array<{ source_id: string; source_type: string; text: string; score: number }>;
  warnings: string[];
};

type KeywordGapAggregate = {
  term: string;
  category?: string | null;
  missing_count: number;
  partial_count: number;
  covered_count: number;
  average_weight: number;
  priority_score: number;
  sample_roles: string[];
};

type MultiJdGapResult = {
  analyzed_count: number;
  recurring_gaps: KeywordGapAggregate[];
  covered_keywords: KeywordGapAggregate[];
  recommendations: string[];
};

type ApplicationDraft = {
  company: string;
  role: string;
  status: ApplicationStatus;
  date_applied: string;
  follow_up_date: string;
  next_action: string;
  notes: string;
};

const emptyProjectDraft: ProjectLibraryItem = {
  id: "",
  name: "",
  domain: "",
  description: "",
  repo_url: "",
  demo_url: "",
  tech: "",
  bullets: ""
};

const emptyApplicationDraft: ApplicationDraft = {
  company: "",
  role: "",
  status: "saved",
  date_applied: "",
  follow_up_date: "",
  next_action: "",
  notes: ""
};

function downloadBase64(filename: string, mimeType: string, base64Content: string) {
  const link = document.createElement("a");
  link.href = `data:${mimeType};base64,${base64Content}`;
  link.download = filename;
  link.click();
}

function downloadName(baseName: string, extension: "docx" | "pdf", suffix = "") {
  const cleaned = baseName
    .trim()
    .replace(/\.[a-z0-9]+$/i, "")
    .replace(/[<>:"/\\|?*\x00-\x1F]/g, "-")
    .replace(/\s+/g, " ")
    .replace(/-+/g, "-")
    .slice(0, 120);
  return `${cleaned || "tailored-resume"}${suffix}.${extension}`;
}

function gapClosureSuggestion(term: string, resume: any) {
  const skills = (resume?.skills ?? []).slice(0, 6).join(", ");
  const projectContext = skills ? ` using your existing ${skills} background` : "";
  return `Build a small ${term} proof project${projectContext}: implement one focused feature, write a one-line result, then mark this gap complete so it can be re-evaluated as real resume evidence.`;
}

function isoDate(offsetDays = 0) {
  const value = new Date();
  value.setDate(value.getDate() + offsetDays);
  return value.toISOString().slice(0, 10);
}

export default function HomePage() {
  const [jdText, setJdText] = useState("");
  const [allowRemoteJdExtraction, setAllowRemoteJdExtraction] = useState(false);
  const [resumeFile, setResumeFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("gaps");
  const [state, setState] = useState<any>({});
  const [acceptedRewrites, setAcceptedRewrites] = useState<Record<string, boolean>>({});
  const [gapTasks, setGapTasks] = useState<Record<string, GapTask>>({});
  const [gapEvidence, setGapEvidence] = useState<Record<string, string>>({});
  const [masterBank, setMasterBank] = useState<any>(null);
  const [projectDraft, setProjectDraft] = useState<ProjectLibraryItem>(emptyProjectDraft);
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [applicationSummary, setApplicationSummary] = useState<any>(null);
  const [weeklyDashboard, setWeeklyDashboard] = useState<any>(null);
  const [applicationDraft, setApplicationDraft] = useState<ApplicationDraft>(emptyApplicationDraft);
  const [followUpReminders, setFollowUpReminders] = useState<FollowUpReminder[]>([]);
  const [followUpDrafts, setFollowUpDrafts] = useState<Record<number, FollowUpDraft>>({});
  const [multiJdText, setMultiJdText] = useState("");
  const [multiJdResult, setMultiJdResult] = useState<MultiJdGapResult | null>(null);
  const [interviewPrep, setInterviewPrep] = useState<InterviewPrepResult | null>(null);
  const [targetTitles, setTargetTitles] = useState("Software Engineer, Full Stack Developer");
  const [recipientName, setRecipientName] = useState("");
  const [recipientRole, setRecipientRole] = useState("");
  const [linkedInSuggestion, setLinkedInSuggestion] = useState<LinkedInSuggestion | null>(null);
  const [outreachMessage, setOutreachMessage] = useState<OutreachResult | null>(null);
  const [exportFileName, setExportFileName] = useState("tailored-resume");
  const [companyName, setCompanyName] = useState("");
  const [roleTitle, setRoleTitle] = useState("");
  const activeRunRef = useRef(0);

  const missing = state.match?.gap_report?.missing ?? [];
  const partial = state.match?.gap_report?.partial ?? [];
  const covered = state.match?.gap_report?.covered ?? [];
  const checks = state.ats?.checks ?? [];
  const suggestions = state.rewrites?.suggestions ?? [];
  const privateGapReport = useMemo(
    () =>
      (state.tailoring?.gap_report ?? []).map((item: any) => ({
        ...item,
        suggestion:
          item.tier === 3
            ? item.suggestion ?? gapClosureSuggestion(item.term, state.resume?.structured)
            : item.suggestion
      })),
    [state.tailoring, state.resume]
  );
  const tierThreeGaps = privateGapReport.filter((item: any) => item.tier === 3);
  const projectLibrary: MasterProjectItem[] = masterBank?.projects ?? [];
  const dueFollowUps: ApplicationRecord[] = applicationSummary?.due_follow_ups ?? [];
  const splitMultiJds = useMemo(
    () =>
      multiJdText
        .split(/\n\s*---+\s*\n/g)
        .map((item) => item.trim())
        .filter((item) => item.length >= 20)
        .slice(0, 20),
    [multiJdText]
  );

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem("resume-gap-tasks");
      if (stored) {
        setGapTasks(JSON.parse(stored));
      }
    } catch {
      setGapTasks({});
    }
  }, []);

  useEffect(() => {
    window.localStorage.setItem("resume-gap-tasks", JSON.stringify(gapTasks));
  }, [gapTasks]);

  useEffect(() => {
    fetchMasterBank()
      .then(setMasterBank)
      .catch(() => setMasterBank(null));
    refreshApplications();
  }, []);

  const rewriteTargets = useMemo(() => {
    const weakTerms = [...partial, ...missing].map((item: any) => item.term).slice(0, 8);
    const bullets =
      state.resume?.structured?.experience?.flatMap((job: any) => job.bullets ?? []) ?? [];
    return bullets.slice(0, 5).map((bullet: any) => ({
      id: bullet.id,
      text: bullet.text,
      kind: "bullet",
      relevant_keywords: weakTerms
    }));
  }, [state.resume, partial, missing]);

  async function refreshApplications() {
    try {
      const [listResult, summaryResult, remindersResult, dashboardResult] = await Promise.all([
        fetchApplications(),
        fetchApplicationSummary(),
        fetchDueFollowUps(),
        fetchWeeklyDashboard()
      ]);
      setApplications(listResult.applications ?? []);
      setApplicationSummary(summaryResult);
      setFollowUpReminders(remindersResult ?? []);
      setWeeklyDashboard(dashboardResult);
    } catch {
      setApplications([]);
      setApplicationSummary(null);
      setFollowUpReminders([]);
      setWeeklyDashboard(null);
    }
  }

  async function runMultiJdGapAnalysis() {
    if (!splitMultiJds.length) {
      setError("Paste at least one target JD. Separate multiple JDs with a line containing ---.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await analyzeMultiJdGaps(
        splitMultiJds,
        state.resume?.structured ?? null,
        allowRemoteJdExtraction
      );
      setMultiJdResult(result);
      setTab("dashboard");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not analyze target JDs.");
    } finally {
      setBusy(false);
    }
  }

  function updateApplicationDraft(patch: Partial<ApplicationDraft>) {
    setApplicationDraft((previous) => ({ ...previous, ...patch }));
  }

  function applicationPayloadFromDraft() {
    const dateApplied =
      applicationDraft.date_applied || (applicationDraft.status === "applied" ? isoDate() : null);
    return {
      company: applicationDraft.company.trim(),
      role: applicationDraft.role.trim(),
      status: applicationDraft.status,
      date_applied: dateApplied,
      follow_up_date:
        applicationDraft.follow_up_date ||
        (applicationDraft.status === "applied" ? isoDate(8) : null),
      next_action: applicationDraft.next_action.trim() || null,
      notes: applicationDraft.notes.trim() || null
    };
  }

  async function addManualApplication() {
    const payload = applicationPayloadFromDraft();
    if (!payload.company || !payload.role) {
      setError("Company and role are required.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await createApplication(payload);
      setApplicationDraft(emptyApplicationDraft);
      await refreshApplications();
      setTab("tracker");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save application.");
    } finally {
      setBusy(false);
    }
  }

  async function saveCurrentApplication() {
    if (!state.jd?.structured || !state.match || !state.score) {
      setError("Run analysis before saving this role to the tracker.");
      return;
    }
    const company = companyName || state.jd.structured.company_name || "Unknown company";
    const role = roleTitle || state.jd.structured.role_title || "Target role";
    setBusy(true);
    setError("");
    try {
      await createApplication({
        company,
        role,
        status: "saved",
        keyword_score: state.score.overall,
        jd_text: state.jd.raw_text,
        matched_keywords: [
          ...covered.map((item: any) => item.term),
          ...partial.map((item: any) => item.term)
        ],
        missing_keywords: missing.map((item: any) => item.term),
        next_action: "Apply or customize outreach",
        notes: `ATS keyword coverage ${Math.round(state.match.exact_keyword_coverage * 100)}%.`
      });
      await refreshApplications();
      setTab("tracker");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save application.");
    } finally {
      setBusy(false);
    }
  }

  async function changeApplicationStatus(applicationId: number, status: ApplicationStatus) {
    setBusy(true);
    setError("");
    try {
      await updateApplication(applicationId, {
        status,
        ...(status === "applied" ? { date_applied: isoDate(), follow_up_date: isoDate(8) } : {})
      });
      await refreshApplications();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update application.");
    } finally {
      setBusy(false);
    }
  }

  async function removeApplication(applicationId: number) {
    setBusy(true);
    setError("");
    try {
      await deleteApplication(applicationId);
      await refreshApplications();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete application.");
    } finally {
      setBusy(false);
    }
  }

  async function generateFollowUpDraft(applicationId: number) {
    setBusy(true);
    setError("");
    try {
      const result = await draftFollowUp(applicationId);
      setFollowUpDrafts((previous) => ({ ...previous, [applicationId]: result }));
      setTab("tracker");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not draft follow-up.");
    } finally {
      setBusy(false);
    }
  }

  async function markFollowedUp(applicationId: number) {
    const draft = followUpDrafts[applicationId];
    setBusy(true);
    setError("");
    try {
      await completeFollowUp(applicationId, {
        next_follow_up_date: draft?.recommended_next_follow_up_date ?? isoDate(7),
        note: "Followed up. Check again next week."
      });
      setFollowUpDrafts((previous) => {
        const next = { ...previous };
        delete next[applicationId];
        return next;
      });
      await refreshApplications();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update follow-up.");
    } finally {
      setBusy(false);
    }
  }

  async function buildInterviewPrep() {
    if (!state.jd?.structured) {
      setError("Run analysis before generating interview prep.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await generateInterviewPrep(
        state.jd.structured,
        state.resume?.structured ?? null
      );
      setInterviewPrep(result);
      setTab("prep");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not generate interview prep.");
    } finally {
      setBusy(false);
    }
  }

  async function buildLinkedInProfile() {
    const titles = targetTitles
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    setBusy(true);
    setError("");
    try {
      const result = await optimizeLinkedInProfile(
        titles,
        state.resume?.structured ?? null,
        state.jd?.structured ?? null
      );
      setLinkedInSuggestion(result);
      setTab("profile");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not generate LinkedIn profile.");
    } finally {
      setBusy(false);
    }
  }

  async function buildOutreachMessage() {
    const company = companyName || state.jd?.structured?.company_name || "";
    const role = roleTitle || state.jd?.structured?.role_title || "";
    if (!company || !role) {
      setError("Add company and role before generating outreach.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await generateOutreachMessage({
        resume: state.resume?.structured ?? null,
        job_description: state.jd?.structured ?? null,
        company_name: company,
        role_title: role,
        recipient_name: recipientName || null,
        recipient_role: recipientRole || null,
        channel: "linkedin"
      });
      setOutreachMessage(result);
      setTab("profile");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not generate outreach.");
    } finally {
      setBusy(false);
    }
  }

  async function runPipeline() {
    if (!resumeFile || jdText.trim().length < 20) {
      setError("Add a resume file and a job description with enough detail.");
      return;
    }
    const runId = ++activeRunRef.current;
    const selectedFile = resumeFile;
    const selectedJd = jdText;
    setBusy(true);
    setError("");
    setState({});
    setAcceptedRewrites({});
    setTab("gaps");
    try {
      const [resume, jd] = await Promise.all([
        parseResume(selectedFile),
        parseJobDescription(selectedJd, allowRemoteJdExtraction)
      ]);
      if (activeRunRef.current !== runId) return;
      setCompanyName((current) => current || jd.structured?.company_name || "");
      setRoleTitle((current) => current || jd.structured?.role_title || "");
      const savedBank = await importResumeToMasterBank(resume.structured).catch(() => masterBank);
      if (activeRunRef.current !== runId) return;
      if (savedBank) {
        setMasterBank(savedBank);
      }
      const resumeWithProjects = mergeProjectLibrary(
        resume.structured,
        savedBank?.projects ?? projectLibrary
      );
      const tailoring = await tailorResume(resumeWithProjects, jd.structured);
      if (activeRunRef.current !== runId) return;
      const tailoredResume = tailoring.tailored_resume;
      const match = await analyzeMatch(tailoredResume, jd.structured);
      if (activeRunRef.current !== runId) return;
      const ats = await checkAts(resume.raw_text, tailoredResume, resume.warnings, selectedFile.name);
      if (activeRunRef.current !== runId) return;
      const score = await calculateScore(tailoredResume, match, ats);
      if (activeRunRef.current !== runId) return;
      const rewrites = await suggestRewrites(
        (tailoredResume.experience?.flatMap((job: any) => job.bullets ?? []) ?? [])
          .slice(0, 5)
          .map((bullet: any) => ({
            id: bullet.id,
            text: bullet.text,
            kind: "bullet",
            relevant_keywords: [...match.gap_report.partial, ...match.gap_report.missing]
              .map((item: any) => item.term)
              .slice(0, 8)
          }))
      );
      if (activeRunRef.current !== runId) return;
      setState({
        resume: { ...resume, structured: tailoredResume },
        sourceResume: resumeWithProjects,
        jd,
        tailoring,
        match,
        ats,
        score,
        rewrites
      });
      setInterviewPrep(null);
      setLinkedInSuggestion(null);
      setOutreachMessage(null);
      setAcceptedRewrites({});
      setTab("gaps");
    } catch (caught) {
      if (activeRunRef.current === runId) {
        setError(caught instanceof Error ? caught.message : "Pipeline failed.");
      }
    } finally {
      if (activeRunRef.current === runId) {
        setBusy(false);
      }
    }
  }

  function handleResumeChange(file: File | null) {
    activeRunRef.current += 1;
    setResumeFile(file);
    setState({});
    setAcceptedRewrites({});
    setInterviewPrep(null);
    setLinkedInSuggestion(null);
    setOutreachMessage(null);
    setError("");
    setBusy(false);
    setTab("gaps");
  }

  function handleJdChange(value: string) {
    activeRunRef.current += 1;
    setJdText(value);
    setState({});
    setAcceptedRewrites({});
    setInterviewPrep(null);
    setLinkedInSuggestion(null);
    setOutreachMessage(null);
    setError("");
    setBusy(false);
    setTab("gaps");
  }

  async function exportResume() {
    if (!state.resume?.structured) return;
    setBusy(true);
    setError("");
    try {
      const result = await buildExport(applyAcceptedRewrites(state.resume.structured), resumeFile);
      setState((previous: any) => ({ ...previous, export: result }));
      setTab("export");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Export failed.");
    } finally {
      setBusy(false);
    }
  }

  async function exportCoverLetter() {
    if (!state.resume?.structured || !state.jd?.structured) return;
    setBusy(true);
    setError("");
    try {
      const result = await buildCoverLetter(
        applyAcceptedRewrites(state.resume.structured),
        state.jd.structured,
        state.tailoring?.gap_report ?? [],
        companyName,
        roleTitle
      );
      setState((previous: any) => ({ ...previous, coverLetter: result }));
      setTab("export");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cover letter export failed.");
    } finally {
      setBusy(false);
    }
  }

  function applyAcceptedRewrites(resume: any) {
    const next = structuredClone(resume);
    const acceptedById = new Map(
      suggestions
        .filter((suggestion: any) => acceptedRewrites[suggestion.target_id])
        .map((suggestion: any) => [suggestion.target_id, suggestion.after])
    );

    for (const job of next.experience ?? []) {
      for (const bullet of job.bullets ?? []) {
        const after = acceptedById.get(bullet.id);
        if (after) {
          bullet.text = after;
        }
      }
    }
    for (const project of next.projects ?? []) {
      for (const bullet of project.bullets ?? []) {
        const after = acceptedById.get(bullet.id);
        if (after) {
          bullet.text = after;
        }
      }
    }
    return next;
  }

  function acceptAllSafe() {
    const next: Record<string, boolean> = {};
    for (const suggestion of suggestions) {
      if (!suggestion.warnings?.length && suggestion.confidence >= 0.7) {
        next[suggestion.target_id] = true;
      }
    }
    setAcceptedRewrites(next);
  }

  function gapId(term: string) {
    return term.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }

  function updateGapTask(term: string, patch: Partial<GapTask>) {
    const id = gapId(term);
    setGapTasks((previous) => ({
      ...previous,
      [id]: {
        ...previous[id],
        status: previous[id]?.status ?? "planned",
        ...patch
      }
    }));
  }

  function updateProjectDraft(patch: Partial<ProjectLibraryItem>) {
    setProjectDraft((previous) => ({ ...previous, ...patch }));
  }

  async function addProjectToLibrary() {
    if (!projectDraft.name.trim() || !projectDraft.description.trim()) {
      setError("Project name and description are required.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await addMasterProject({
        id: projectDraft.id || `project_${Date.now()}`,
        name: projectDraft.name.trim(),
        domain: projectDraft.domain.trim() || null,
        description: projectDraft.description.trim(),
        repo_url: projectDraft.repo_url.trim() || null,
        demo_url: projectDraft.demo_url.trim() || null,
        tech: projectDraft.tech
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        bullets: projectDraft.bullets
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean)
          .map((line, index) => ({
            id: `${projectDraft.id || projectDraft.name || "project"}_bullet_${index}`,
            text: line,
            has_metric: /\d/.test(line)
          }))
      });
      setMasterBank(result);
      setProjectDraft(emptyProjectDraft);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save project.");
    } finally {
      setBusy(false);
    }
  }

  async function removeProjectFromLibrary(id: string) {
    setBusy(true);
    setError("");
    try {
      const result = await deleteMasterProject(id);
      setMasterBank(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not remove project.");
    } finally {
      setBusy(false);
    }
  }

  function mergeProjectLibrary(resume: any, projects: any[] = []) {
    const next = structuredClone(resume);
    const existingProjectKeys = new Set(
      (next.projects ?? []).map((project: any) => `${project.name ?? ""}`.trim().toLowerCase())
    );
    const libraryProjects = projects
      .filter((project) => `${project.name ?? ""}`.trim() && `${project.description ?? ""}`.trim())
      .filter((project) => !existingProjectKeys.has(`${project.name ?? ""}`.trim().toLowerCase()))
      .map((project) => ({
        id: project.id,
        name: `${project.name ?? ""}`.trim(),
        description: `${project.description ?? ""}`.trim(),
        domain: `${project.domain ?? ""}`.trim() || null,
        repo_url: `${project.repo_url ?? ""}`.trim() || null,
        demo_url: `${project.demo_url ?? ""}`.trim() || null,
        tech: Array.isArray(project.tech)
          ? project.tech
          : `${project.tech ?? ""}`
              .split(",")
              .map((item) => item.trim())
              .filter(Boolean),
        bullets: Array.isArray(project.bullets)
          ? project.bullets
          : `${project.bullets ?? ""}`
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean)
              .map((line, index) => ({
                id: `${project.id || gapId(project.name)}_bullet_${index}`,
                text: line,
                has_metric: /\d/.test(line)
              }))
      }));
    next.projects = [...(next.projects ?? []), ...libraryProjects];
    return next;
  }

  function updateGapEvidence(term: string, value: string) {
    setGapEvidence((previous) => ({
      ...previous,
      [gapId(term)]: value
    }));
  }

  async function completeGap(term: string, evidenceValue?: string) {
    const evidence = (evidenceValue ?? gapEvidence[gapId(term)] ?? "").trim();
    if (!evidence) {
      setError(`Add one real evidence line before fixing ${term}.`);
      return;
    }
    if (!state.resume?.structured || !state.jd?.structured) return;

    const nextResume = structuredClone(state.resume.structured);
    nextResume.projects = [
      ...(nextResume.projects ?? []),
      {
        name: `${term} Practice Project`,
        description: evidence.trim(),
        tech: [term],
        bullets: [
          {
            id: `gap_${gapId(term)}_${Date.now()}`,
            text: evidence.trim(),
            has_metric: /\d/.test(evidence)
          }
        ]
      }
    ];

    updateGapTask(term, { status: "complete", completedEvidence: evidence.trim() });
    setBusy(true);
    setError("");
    try {
      const tailoring = await tailorResume(nextResume, state.jd.structured);
      const tailoredResume = tailoring.tailored_resume;
      const match = await analyzeMatch(tailoredResume, state.jd.structured);
      const ats = await checkAts(state.resume.raw_text, tailoredResume, state.resume.warnings, resumeFile?.name);
      const score = await calculateScore(tailoredResume, match, ats);
      setState((previous: any) => ({
        ...previous,
        resume: { ...previous.resume, structured: tailoredResume },
        tailoring,
        match,
        ats,
        score
      }));
      setAcceptedRewrites({});
      updateGapEvidence(term, "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not re-run tailoring.");
    } finally {
      setBusy(false);
    }
  }

  async function completeReadyGaps() {
    const readyGaps = tierThreeGaps.filter((item: any) => gapEvidence[gapId(item.term)]?.trim());
    if (!readyGaps.length) {
      setError("Paste evidence for at least one Tier 3 gap first.");
      return;
    }
    if (!state.resume?.structured || !state.jd?.structured) return;

    let nextResume = structuredClone(state.resume.structured);
    for (const item of readyGaps) {
      const evidence = gapEvidence[gapId(item.term)].trim();
      nextResume.projects = [
        ...(nextResume.projects ?? []),
        {
          name: `${item.term} Practice Project`,
          description: evidence,
          tech: [item.term],
          bullets: [
            {
              id: `gap_${gapId(item.term)}_${Date.now()}`,
              text: evidence,
              has_metric: /\d/.test(evidence)
            }
          ]
        }
      ];
      updateGapTask(item.term, { status: "complete", completedEvidence: evidence });
    }

    setBusy(true);
    setError("");
    try {
      const tailoring = await tailorResume(nextResume, state.jd.structured);
      const tailoredResume = tailoring.tailored_resume;
      const match = await analyzeMatch(tailoredResume, state.jd.structured);
      const ats = await checkAts(state.resume.raw_text, tailoredResume, state.resume.warnings, resumeFile?.name);
      const score = await calculateScore(tailoredResume, match, ats);
      setState((previous: any) => ({
        ...previous,
        resume: { ...previous.resume, structured: tailoredResume },
        tailoring,
        match,
        ats,
        score
      }));
      setAcceptedRewrites({});
      setGapEvidence((previous) => {
        const next = { ...previous };
        for (const item of readyGaps) {
          delete next[gapId(item.term)];
        }
        return next;
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not re-run tailoring.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>Resume ATS Optimizer</h1>
          <p>Local-first parsing, matching, scoring, review, and export.</p>
        </div>
        <div className="topbar-actions">
          <button onClick={runPipeline} disabled={busy}>
            <Play size={18} /> {busy ? "Running" : "Analyze"}
          </button>
          <button className="secondary" onClick={buildInterviewPrep} disabled={!state.jd || busy} type="button">
            <FileText size={18} /> Interview prep
          </button>
        </div>
      </header>

      <section className="grid">
        <aside className="stack">
          <div className="panel">
            <h2>Resume</h2>
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              onChange={(event) => handleResumeChange(event.target.files?.[0] ?? null)}
            />
            <p className="muted">
              {resumeFile ? resumeFile.name : "Upload a PDF, DOCX, or TXT resume."}
            </p>
          </div>

          <div className="panel">
            <h2>Job Description</h2>
            <textarea
              value={jdText}
              onChange={(event) => handleJdChange(event.target.value)}
              placeholder="Paste the full job description here."
            />
            <label className="check-field">
              <input
                checked={allowRemoteJdExtraction}
                onChange={(event) => setAllowRemoteJdExtraction(event.target.checked)}
                type="checkbox"
              />
              <span>Use remote LLM extraction</span>
            </label>
          </div>

          {error ? <p className="error">{error}</p> : null}
        </aside>

        <section className="stack">
          <div className="metrics">
            <div className="metric">
              <strong>{state.score ? state.score.overall : "--"}</strong>
              <span>Overall</span>
            </div>
            <div className="metric">
              <strong>{state.match ? Math.round(state.match.exact_keyword_coverage * 100) : "--"}%</strong>
              <span>Keyword</span>
            </div>
            <div className="metric">
              <strong>{state.match ? Math.round(state.match.semantic_coverage * 100) : "--"}%</strong>
              <span>Semantic</span>
            </div>
            <div className="metric">
              <strong>{state.ats ? Math.round(state.ats.format_compliance_score * 100) : "--"}%</strong>
              <span>ATS format</span>
            </div>
          </div>

          <div className="tabs">
            {(["projects", "tracker", "dashboard", "gaps", "ats", "rewrites", "prep", "profile", "export"] as Tab[]).map((item) => (
              <button
                className={`tab ${tab === item ? "active" : ""}`}
                key={item}
                onClick={() => setTab(item)}
              >
                {item}
              </button>
            ))}
          </div>

          {tab === "projects" ? (
            <div className="panel stack">
              <h2><FileText size={16} /> Project Library</h2>
              <p className="muted">
                Add all projects here. On each JD run, the app merges this library with your resume and keeps the most relevant projects in the tailored resume.
              </p>
              <div className="two-fields">
                <label className="field">
                  <span>Project name</span>
                  <input
                    onChange={(event) => updateProjectDraft({ name: event.target.value })}
                    placeholder="Shopify Storefront"
                    type="text"
                    value={projectDraft.name}
                  />
                </label>
                <label className="field">
                  <span>Domain</span>
                  <input
                    onChange={(event) => updateProjectDraft({ domain: event.target.value })}
                    placeholder="E-commerce, AI, SaaS, Fintech"
                    type="text"
                    value={projectDraft.domain}
                  />
                </label>
              </div>
              <label className="field">
                <span>Description</span>
                <textarea
                  className="evidence-input"
                  onChange={(event) => updateProjectDraft({ description: event.target.value })}
                  placeholder="What the project does and who it helps."
                  value={projectDraft.description}
                />
              </label>
              <div className="two-fields">
                <label className="field">
                  <span>GitHub repo</span>
                  <input
                    onChange={(event) => updateProjectDraft({ repo_url: event.target.value })}
                    placeholder="https://github.com/..."
                    type="text"
                    value={projectDraft.repo_url}
                  />
                </label>
                <label className="field">
                  <span>Demo/video</span>
                  <input
                    onChange={(event) => updateProjectDraft({ demo_url: event.target.value })}
                    placeholder="https://..."
                    type="text"
                    value={projectDraft.demo_url}
                  />
                </label>
              </div>
              <label className="field">
                <span>Tech stack</span>
                <input
                  onChange={(event) => updateProjectDraft({ tech: event.target.value })}
                  placeholder="React, Node.js, PostgreSQL"
                  type="text"
                  value={projectDraft.tech}
                />
              </label>
              <label className="field">
                <span>Resume bullets</span>
                <textarea
                  className="evidence-input"
                  onChange={(event) => updateProjectDraft({ bullets: event.target.value })}
                  placeholder="One bullet per line. Add outcomes or metrics where possible."
                  value={projectDraft.bullets}
                />
              </label>
              <button onClick={addProjectToLibrary} type="button">
                <Plus size={18} /> Add project
              </button>
              <ul className="list">
                {projectLibrary.map((project) => {
                  const projectId = project.id || gapId(project.name || project.description || "project");
                  return (
                  <li className="item project-card" key={projectId}>
                    <div>
                      <strong>{project.name}</strong>
                      {project.domain ? <span className="muted"> {project.domain}</span> : null}
                      <p>{project.description}</p>
                      <p className="muted">
                        {[project.tech, project.repo_url, project.demo_url].filter(Boolean).join(" | ")}
                      </p>
                    </div>
                    <button className="secondary icon-button" onClick={() => removeProjectFromLibrary(projectId)} type="button">
                      <Trash2 size={16} />
                    </button>
                  </li>
                  );
                })}
                {!projectLibrary.length ? <li className="item">No saved projects yet.</li> : null}
              </ul>
            </div>
          ) : null}

          {tab === "tracker" ? (
            <div className="panel stack">
              <h2><FileText size={16} /> Application Tracker</h2>
              <div className="metrics compact">
                <div className="metric">
                  <strong>{applicationSummary?.total ?? applications.length}</strong>
                  <span>Total</span>
                </div>
                <div className="metric">
                  <strong>{applicationSummary ? Math.round(applicationSummary.response_rate * 100) : "--"}%</strong>
                  <span>Response</span>
                </div>
                <div className="metric">
                  <strong>{applicationSummary ? Math.round(applicationSummary.interview_conversion_rate * 100) : "--"}%</strong>
                  <span>Interview</span>
                </div>
                <div className="metric">
                  <strong>{dueFollowUps.length}</strong>
                  <span>Follow-ups</span>
                </div>
              </div>

              {dueFollowUps.length ? (
                <div className="notice">
                  <strong>Due follow-ups</strong>
                  <p>
                    {followUpReminders.length
                      ? followUpReminders
                          .map((item) => `${item.application.company} - ${item.application.role}: ${item.reason}`)
                          .join(", ")
                      : dueFollowUps.map((item) => `${item.company} - ${item.role}`).join(", ")}
                  </p>
                </div>
              ) : null}

              <div className="actions">
                <button onClick={saveCurrentApplication} disabled={!state.score || busy} type="button">
                  <Save size={18} /> Save current analysis
                </button>
                <button className="secondary" onClick={refreshApplications} type="button">
                  Refresh
                </button>
              </div>

              <div className="tracker-form">
                <label className="field">
                  <span>Company</span>
                  <input
                    onChange={(event) => updateApplicationDraft({ company: event.target.value })}
                    placeholder="Company"
                    type="text"
                    value={applicationDraft.company}
                  />
                </label>
                <label className="field">
                  <span>Role</span>
                  <input
                    onChange={(event) => updateApplicationDraft({ role: event.target.value })}
                    placeholder="Role title"
                    type="text"
                    value={applicationDraft.role}
                  />
                </label>
                <label className="field">
                  <span>Status</span>
                  <select
                    onChange={(event) =>
                      updateApplicationDraft({ status: event.target.value as ApplicationStatus })
                    }
                    value={applicationDraft.status}
                  >
                    <option value="saved">Saved</option>
                    <option value="applied">Applied</option>
                    <option value="phone_screen">Phone screen</option>
                    <option value="interview">Interview</option>
                    <option value="offer">Offer</option>
                    <option value="rejected">Rejected</option>
                    <option value="withdrawn">Withdrawn</option>
                  </select>
                </label>
                <label className="field">
                  <span>Applied</span>
                  <input
                    onChange={(event) => updateApplicationDraft({ date_applied: event.target.value })}
                    type="date"
                    value={applicationDraft.date_applied}
                  />
                </label>
                <label className="field">
                  <span>Follow-up</span>
                  <input
                    onChange={(event) => updateApplicationDraft({ follow_up_date: event.target.value })}
                    type="date"
                    value={applicationDraft.follow_up_date}
                  />
                </label>
                <label className="field">
                  <span>Next action</span>
                  <input
                    onChange={(event) => updateApplicationDraft({ next_action: event.target.value })}
                    placeholder="Send application, follow up, prepare screen"
                    type="text"
                    value={applicationDraft.next_action}
                  />
                </label>
                <label className="field wide">
                  <span>Notes</span>
                  <textarea
                    className="evidence-input"
                    onChange={(event) => updateApplicationDraft({ notes: event.target.value })}
                    placeholder="Recruiter, referral, compensation, application link, or context."
                    value={applicationDraft.notes}
                  />
                </label>
                <button onClick={addManualApplication} disabled={busy} type="button">
                  <Plus size={18} /> Add application
                </button>
              </div>

              <ul className="list">
                {applications.map((application) => (
                  <li className="item tracker-card" key={application.id}>
                    <div>
                      <strong>{application.company}</strong>
                      <span className="muted"> {application.role}</span>
                      <p className="muted">
                        {[application.date_applied ? `Applied ${application.date_applied}` : null,
                          application.follow_up_date ? `Follow-up ${application.follow_up_date}` : null,
                          application.keyword_score != null ? `Score ${Math.round(application.keyword_score)}` : null]
                          .filter(Boolean)
                          .join(" | ")}
                      </p>
                      {application.next_action ? <p>{application.next_action}</p> : null}
                      {application.notes ? <p className="muted">{application.notes}</p> : null}
                      {application.missing_keywords.length ? (
                        <p className="muted">Missing: {application.missing_keywords.slice(0, 8).join(", ")}</p>
                      ) : null}
                      {followUpDrafts[application.id] ? (
                        <div className="draft-box">
                          <strong>{followUpDrafts[application.id].subject}</strong>
                          <textarea readOnly value={followUpDrafts[application.id].body} />
                          <p className="muted">
                            Next check: {followUpDrafts[application.id].recommended_next_follow_up_date}
                          </p>
                        </div>
                      ) : null}
                    </div>
                    <div className="tracker-actions">
                      <select
                        aria-label={`Status for ${application.company} ${application.role}`}
                        onChange={(event) =>
                          changeApplicationStatus(application.id, event.target.value as ApplicationStatus)
                        }
                        value={application.status}
                      >
                        <option value="saved">Saved</option>
                        <option value="applied">Applied</option>
                        <option value="phone_screen">Phone screen</option>
                        <option value="interview">Interview</option>
                        <option value="offer">Offer</option>
                        <option value="rejected">Rejected</option>
                        <option value="withdrawn">Withdrawn</option>
                      </select>
                      <button
                        className="secondary"
                        onClick={() => generateFollowUpDraft(application.id)}
                        type="button"
                      >
                        <Send size={16} /> Draft
                      </button>
                      <button
                        className="secondary"
                        onClick={() => markFollowedUp(application.id)}
                        type="button"
                      >
                        Done
                      </button>
                      <button
                        className="secondary icon-button"
                        onClick={() => removeApplication(application.id)}
                        type="button"
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </li>
                ))}
                {!applications.length ? <li className="item">No tracked applications yet.</li> : null}
              </ul>
            </div>
          ) : null}

          {tab === "dashboard" ? (
            <div className="panel stack">
              <h2><BarChart3 size={16} /> Weekly Dashboard</h2>
              <div className="metrics compact">
                <div className="metric">
                  <strong>{weeklyDashboard?.applications_sent ?? "--"}</strong>
                  <span>Sent this week</span>
                </div>
                <div className="metric">
                  <strong>{weeklyDashboard ? Math.round(weeklyDashboard.response_rate * 100) : "--"}%</strong>
                  <span>Response</span>
                </div>
                <div className="metric">
                  <strong>{weeklyDashboard ? Math.round(weeklyDashboard.interview_conversion_rate * 100) : "--"}%</strong>
                  <span>Interview</span>
                </div>
                <div className="metric">
                  <strong>{weeklyDashboard?.average_days_to_response ?? "--"}</strong>
                  <span>Days to response</span>
                </div>
              </div>
              {weeklyDashboard ? (
                <div className="dashboard-grid">
                  <div className="notice">
                    <strong>{weeklyDashboard.period_start} to {weeklyDashboard.period_end}</strong>
                    <p>
                      Follow-ups due: {weeklyDashboard.due_follow_ups_count}. Status mix:{" "}
                      {Object.entries(weeklyDashboard.status_counts ?? {})
                        .map(([status, count]) => `${status} ${count}`)
                        .join(", ") || "No sent applications logged."}
                    </p>
                  </div>
                  <ul className="list">
                    {(weeklyDashboard.diagnosis ?? []).map((item: string) => (
                      <li className="item" key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="multi-jd-tool">
                <label className="field">
                  <span>Target JD batch</span>
                  <textarea
                    onChange={(event) => setMultiJdText(event.target.value)}
                    placeholder="Paste 2-20 target job descriptions. Put --- on its own line between JDs."
                    value={multiJdText}
                  />
                </label>
                <div className="actions">
                  <button onClick={runMultiJdGapAnalysis} disabled={busy || !splitMultiJds.length} type="button">
                    <BarChart3 size={18} /> Analyze {splitMultiJds.length || ""} JDs
                  </button>
                  <button className="secondary" onClick={refreshApplications} type="button">
                    Refresh dashboard
                  </button>
                </div>
              </div>

              {multiJdResult ? (
                <div className="stack">
                  <div className="notice">
                    <strong>{multiJdResult.analyzed_count} target JDs analyzed</strong>
                    <p>{multiJdResult.recommendations.join(" ") || "No recurring gaps detected."}</p>
                  </div>
                  <ul className="list">
                    {multiJdResult.recurring_gaps.slice(0, 12).map((gap) => (
                      <li className="item analytics-gap" key={gap.term}>
                        <div>
                          <strong>{gap.term}</strong>
                          {gap.category ? <span className="muted"> {gap.category}</span> : null}
                          <p className="muted">
                            Missing {gap.missing_count} | Partial {gap.partial_count} | Covered {gap.covered_count}
                          </p>
                          {gap.sample_roles.length ? (
                            <p className="muted">Seen in: {gap.sample_roles.join(", ")}</p>
                          ) : null}
                        </div>
                        <span className="status warning">Priority {gap.priority_score}</span>
                      </li>
                    ))}
                    {!multiJdResult.recurring_gaps.length ? <li className="item">No recurring gaps found.</li> : null}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}

          {tab === "gaps" ? (
            <div className="panel">
              <h2><FileText size={16} /> Keyword Gap Report</h2>
              {tierThreeGaps.length ? (
                <div className="notice">
                  <strong>Private Tier 3 gaps</strong>
                  <p>
                    Paste one real evidence line for any gap you have actually learned or built, then fix it. The app will add that evidence as a project and re-run tailoring.
                  </p>
                  <button onClick={completeReadyGaps} disabled={busy} type="button">
                    Fix ready Tier 3 gaps
                  </button>
                </div>
              ) : null}
              <ul className="list">
                {privateGapReport.slice(0, 18).map((item: any) => (
                  <li className="item" key={`${item.term}-${item.best_match_score}-${item.tier}`}>
                    <strong>{item.term}</strong>{" "}
                    <span className={`status ${item.tier === 3 ? "failed" : item.tier === 2 ? "warning" : "passed"}`}>
                      Tier {item.tier}
                    </span>
                    <p className="muted">
                      {item.tier === 3
                        ? "No resume evidence found. Private gap only."
                        : `Evidence: ${item.evidence ?? "resume evidence found"}`}
                    </p>
                    {item.tier === 3 ? (
                      <div className="gap-task">
                        <p>{item.suggestion}</p>
                        <label className="field">
                          <span>Evidence to add to resume</span>
                          <textarea
                            className="evidence-input"
                            onChange={(event) => updateGapEvidence(item.term, event.target.value)}
                            placeholder={`Example: Built a ${item.term} project that...`}
                            value={gapEvidence[gapId(item.term)] ?? ""}
                          />
                        </label>
                        <div className="actions">
                          <input
                            aria-label={`Target date for ${item.term}`}
                            onChange={(event) => updateGapTask(item.term, { targetDate: event.target.value })}
                            type="date"
                            value={gapTasks[gapId(item.term)]?.targetDate ?? ""}
                          />
                          <button
                            className="secondary"
                            onClick={() => updateGapTask(item.term, { status: "in_progress" })}
                            type="button"
                          >
                            Mark in progress
                          </button>
                          <button
                            disabled={busy || !gapEvidence[gapId(item.term)]?.trim()}
                            onClick={() => completeGap(item.term)}
                            type="button"
                          >
                            Add evidence and fix gap
                          </button>
                        </div>
                        {gapTasks[gapId(item.term)] ? (
                          <p className="muted">
                            Status: {gapTasks[gapId(item.term)].status}
                            {gapTasks[gapId(item.term)].targetDate ? ` by ${gapTasks[gapId(item.term)].targetDate}` : ""}
                          </p>
                        ) : null}
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {tab === "ats" ? (
            <div className="panel">
              <h2><ShieldCheck size={16} /> ATS Checks</h2>
              <ul className="list">
                {checks.map((check: any) => (
                  <li className="item" key={check.code}>
                    <span className={`status ${check.status}`}>{check.status}</span>{" "}
                    <strong>{check.title}</strong>
                    <p>{check.message}</p>
                    {check.suggestion ? <p className="muted">{check.suggestion}</p> : null}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {tab === "rewrites" ? (
            <div className="panel">
              <h2><Sparkles size={16} /> Rewrite Review</h2>
              {suggestions.length ? (
                <button onClick={acceptAllSafe} type="button">
                  <ShieldCheck size={18} /> Accept safe
                </button>
              ) : null}
              <ul className="list">
                {suggestions.map((suggestion: any) => (
                  <li className="item diff" key={suggestion.target_id}>
                    <del>{suggestion.before}</del>
                    <ins>{suggestion.after}</ins>
                    <p className="muted">
                      Confidence {Math.round(suggestion.confidence * 100)}% via {suggestion.provider}
                    </p>
                    {suggestion.warnings?.map((warning: string) => (
                      <p className="error" key={warning}><AlertTriangle size={14} /> {warning}</p>
                    ))}
                    <div className="actions">
                      <button
                        className={acceptedRewrites[suggestion.target_id] ? "" : "secondary"}
                        onClick={() =>
                          setAcceptedRewrites((previous) => ({
                            ...previous,
                            [suggestion.target_id]: true
                          }))
                        }
                        type="button"
                      >
                        Accept
                      </button>
                      <button
                        className={!acceptedRewrites[suggestion.target_id] ? "secondary" : ""}
                        onClick={() =>
                          setAcceptedRewrites((previous) => ({
                            ...previous,
                            [suggestion.target_id]: false
                          }))
                        }
                        type="button"
                      >
                        Reject
                      </button>
                    </div>
                  </li>
                ))}
                {!suggestions.length && rewriteTargets.length ? <li className="item">Run analysis to generate rewrites.</li> : null}
              </ul>
            </div>
          ) : null}

          {tab === "prep" ? (
            <div className="panel stack">
              <h2><FileText size={16} /> Interview Prep</h2>
              <div className="actions">
                <button onClick={buildInterviewPrep} disabled={!state.jd || busy} type="button">
                  <Play size={18} /> Generate prep
                </button>
              </div>
              {interviewPrep ? (
                <>
                  <div className="prep-summary">
                    <div>
                      <strong>{interviewPrep.role_title || "Target role"}</strong>
                      <p className="muted">{interviewPrep.company_name || "Company not detected"}</p>
                    </div>
                    <div>
                      <span className="muted">Focus areas</span>
                      <p>{interviewPrep.focus_areas.slice(0, 10).join(", ") || "No focus areas detected."}</p>
                    </div>
                  </div>

                  {interviewPrep.evidence_gaps.length ? (
                    <div className="notice">
                      <strong>Evidence gaps</strong>
                      <p>{interviewPrep.evidence_gaps.join(", ")}</p>
                    </div>
                  ) : null}

                  <div className="prep-columns">
                    <section className="stack">
                      <h3>Behavioral</h3>
                      <ul className="list">
                        {interviewPrep.behavioral_questions.map((question) => (
                          <li className="item prep-card" key={question.id}>
                            <strong>{question.question}</strong>
                            <p className="muted">{question.rationale}</p>
                            {question.mapped_terms.length ? (
                              <p className="muted">Terms: {question.mapped_terms.join(", ")}</p>
                            ) : null}
                            <div className="star-grid">
                              <div><span>Situation</span><p>{question.answer_skeleton.situation}</p></div>
                              <div><span>Task</span><p>{question.answer_skeleton.task}</p></div>
                              <div><span>Action</span><p>{question.answer_skeleton.action.join(" ")}</p></div>
                              <div><span>Result</span><p>{question.answer_skeleton.result}</p></div>
                            </div>
                            {question.answer_skeleton.evidence ? (
                              <p className="muted">
                                Evidence: {question.answer_skeleton.evidence.source_type} {question.answer_skeleton.evidence.source_id}
                              </p>
                            ) : null}
                            {question.answer_skeleton.warnings.map((warning) => (
                              <p className="error" key={warning}><AlertTriangle size={14} /> {warning}</p>
                            ))}
                          </li>
                        ))}
                      </ul>
                    </section>
                    <section className="stack">
                      <h3>Technical</h3>
                      <ul className="list">
                        {interviewPrep.technical_questions.map((question) => (
                          <li className="item prep-card" key={question.id}>
                            <strong>{question.question}</strong>
                            <p className="muted">{question.rationale}</p>
                            {question.mapped_terms.length ? (
                              <p className="muted">Terms: {question.mapped_terms.join(", ")}</p>
                            ) : null}
                            <div className="star-grid">
                              <div><span>Situation</span><p>{question.answer_skeleton.situation}</p></div>
                              <div><span>Task</span><p>{question.answer_skeleton.task}</p></div>
                              <div><span>Action</span><p>{question.answer_skeleton.action.join(" ")}</p></div>
                              <div><span>Result</span><p>{question.answer_skeleton.result}</p></div>
                            </div>
                            {question.answer_skeleton.evidence ? (
                              <p className="muted">
                                Evidence: {question.answer_skeleton.evidence.source_type} {question.answer_skeleton.evidence.source_id}
                              </p>
                            ) : null}
                            {question.answer_skeleton.warnings.map((warning) => (
                              <p className="error" key={warning}><AlertTriangle size={14} /> {warning}</p>
                            ))}
                          </li>
                        ))}
                      </ul>
                    </section>
                  </div>
                </>
              ) : (
                <p className="muted">Run analysis, then generate prep from the parsed JD and resume evidence.</p>
              )}
            </div>
          ) : null}

          {tab === "profile" ? (
            <div className="panel stack">
              <h2><Sparkles size={16} /> Profile & Outreach</h2>
              <div className="profile-grid">
                <label className="field wide">
                  <span>Target titles</span>
                  <input
                    onChange={(event) => setTargetTitles(event.target.value)}
                    placeholder="Software Engineer, Full Stack Developer"
                    type="text"
                    value={targetTitles}
                  />
                </label>
                <label className="field">
                  <span>Recipient</span>
                  <input
                    onChange={(event) => setRecipientName(event.target.value)}
                    placeholder="Name"
                    type="text"
                    value={recipientName}
                  />
                </label>
                <label className="field">
                  <span>Recipient role</span>
                  <input
                    onChange={(event) => setRecipientRole(event.target.value)}
                    placeholder="Staff Engineer"
                    type="text"
                    value={recipientRole}
                  />
                </label>
                <label className="field">
                  <span>Company</span>
                  <input
                    onChange={(event) => setCompanyName(event.target.value)}
                    placeholder="Company"
                    type="text"
                    value={companyName}
                  />
                </label>
                <label className="field">
                  <span>Role</span>
                  <input
                    onChange={(event) => setRoleTitle(event.target.value)}
                    placeholder="Role"
                    type="text"
                    value={roleTitle}
                  />
                </label>
              </div>
              <div className="actions">
                <button onClick={buildLinkedInProfile} disabled={busy} type="button">
                  <Sparkles size={18} /> LinkedIn
                </button>
                <button onClick={buildOutreachMessage} disabled={busy} type="button">
                  <Send size={18} /> Outreach
                </button>
              </div>

              {linkedInSuggestion ? (
                <div className="draft-box">
                  <strong>LinkedIn headline</strong>
                  <textarea readOnly value={linkedInSuggestion.headline} />
                  <strong>About</strong>
                  <textarea readOnly value={linkedInSuggestion.about} />
                  <p className="muted">Keywords: {linkedInSuggestion.keyword_focus.join(", ")}</p>
                  {linkedInSuggestion.evidence_used.length ? (
                    <p className="muted">
                      Evidence: {linkedInSuggestion.evidence_used.map((item) => item.source_id).join(", ")}
                    </p>
                  ) : null}
                  {linkedInSuggestion.warnings.map((warning) => (
                    <p className="error" key={warning}><AlertTriangle size={14} /> {warning}</p>
                  ))}
                </div>
              ) : null}

              {outreachMessage ? (
                <div className="draft-box">
                  {outreachMessage.subject ? <strong>{outreachMessage.subject}</strong> : null}
                  <textarea readOnly value={outreachMessage.message} />
                  {outreachMessage.evidence_used.length ? (
                    <p className="muted">
                      Evidence: {outreachMessage.evidence_used.map((item) => item.source_id).join(", ")}
                    </p>
                  ) : null}
                  {outreachMessage.warnings.map((warning) => (
                    <p className="error" key={warning}><AlertTriangle size={14} /> {warning}</p>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}

          {tab === "export" ? (
            <div className="panel stack">
              <h2><Download size={16} /> Export</h2>
              <label className="field">
                <span>Download file name</span>
                <input
                  onChange={(event) => setExportFileName(event.target.value)}
                  placeholder="tailored-resume"
                  type="text"
                  value={exportFileName}
                />
              </label>
              <div className="two-fields">
                <label className="field">
                  <span>Company</span>
                  <input
                    onChange={(event) => setCompanyName(event.target.value)}
                    placeholder="Company name"
                    type="text"
                    value={companyName}
                  />
                </label>
                <label className="field">
                  <span>Role</span>
                  <input
                    onChange={(event) => setRoleTitle(event.target.value)}
                    placeholder="Role title"
                    type="text"
                    value={roleTitle}
                  />
                </label>
              </div>
              <button onClick={exportResume} disabled={!state.resume || busy}>
                <Upload size={18} /> Build DOCX and PDF
              </button>
              <button onClick={exportCoverLetter} disabled={!state.resume || !state.jd || busy}>
                <Send size={18} /> Build Cover Letter
              </button>
              <p className="muted">
                DOCX uploads keep the original resume template where possible. Only accepted rewrites are applied during export; private gaps are never written to the resume.
              </p>
              {state.export ? (
                <div className="stack">
                  <button onClick={() => downloadBase64(downloadName(exportFileName, "docx"), state.export.docx.mime_type, state.export.docx.base64_content)}>
                    <Download size={18} /> DOCX
                  </button>
                  <button onClick={() => downloadBase64(downloadName(exportFileName, "pdf"), state.export.pdf.mime_type, state.export.pdf.base64_content)}>
                    <Download size={18} /> PDF
                  </button>
                  <p className="muted">
                    Final self-check score: {Math.round(state.export.self_check.format_compliance_score * 100)}%
                  </p>
                </div>
              ) : null}
              {state.coverLetter ? (
                <div className="stack">
                  <p className="muted">Cover letter ready.</p>
                  <button onClick={() => downloadBase64(downloadName(exportFileName, "docx", "-cover-letter"), state.coverLetter.docx.mime_type, state.coverLetter.docx.base64_content)}>
                    <Download size={18} /> Cover Letter DOCX
                  </button>
                  <button onClick={() => downloadBase64(downloadName(exportFileName, "pdf", "-cover-letter"), state.coverLetter.pdf.mime_type, state.coverLetter.pdf.base64_content)}>
                    <Download size={18} /> Cover Letter PDF
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}
        </section>
      </section>
    </main>
  );
}
