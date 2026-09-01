const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const separator = path.includes("?") ? "&" : "?";
  const response = await fetch(`${API_BASE}${path}${separator}_=${Date.now()}`, {
    ...init,
    cache: "no-store"
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed with ${response.status}`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export async function parseResume(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<any>("/api/resume/parse", { method: "POST", body: form });
}

export async function parseJobDescription(rawText: string, allowRemote = false) {
  return request<any>("/api/jd/parse", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ raw_text: rawText, allow_remote: allowRemote })
  });
}

export async function analyzeMatch(resume: any, jobDescription: any) {
  return request<any>("/api/match/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume, job_description: jobDescription })
  });
}

export async function tailorResume(resume: any, jobDescription: any) {
  return request<any>("/api/tailor/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume, job_description: jobDescription })
  });
}

export async function fetchMasterBank() {
  return request<any>("/api/master-bank");
}

export async function importResumeToMasterBank(resume: any) {
  return request<any>("/api/master-bank/import-resume", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume, merge: true })
  });
}

export async function addMasterProject(project: any) {
  return request<any>("/api/master-bank/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project })
  });
}

export async function deleteMasterProject(projectId: string) {
  return request<any>(`/api/master-bank/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE"
  });
}

export async function fetchApplications() {
  return request<any>("/api/applications");
}

export async function fetchApplicationSummary() {
  return request<any>("/api/applications/summary");
}

export async function fetchWeeklyDashboard() {
  return request<any>("/api/analytics/weekly-dashboard");
}

export async function analyzeMultiJdGaps(
  rawJobDescriptions: string[],
  resume?: any,
  allowRemote = false
) {
  return request<any>("/api/analytics/multi-jd-gaps", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      raw_job_descriptions: rawJobDescriptions,
      resume: resume ?? null,
      allow_remote: allowRemote
    })
  });
}

export async function createApplication(application: any) {
  return request<any>("/api/applications", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(application)
  });
}

export async function updateApplication(applicationId: number, patch: any) {
  return request<any>(`/api/applications/${applicationId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch)
  });
}

export async function deleteApplication(applicationId: number) {
  return request<any>(`/api/applications/${applicationId}`, {
    method: "DELETE"
  });
}

export async function fetchDueFollowUps() {
  return request<any>("/api/follow-ups/due");
}

export async function draftFollowUp(applicationId: number, payload: any = {}) {
  return request<any>(`/api/follow-ups/${applicationId}/draft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
}

export async function completeFollowUp(applicationId: number, payload: any = {}) {
  return request<any>(`/api/follow-ups/${applicationId}/complete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
}

export async function checkAts(rawText: string, resume: any, parserWarnings: any[], filename?: string) {
  return request<any>("/api/ats/check", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      raw_text: rawText,
      resume,
      parser_warnings: parserWarnings,
      filename: filename ?? "resume.docx"
    })
  });
}

export async function calculateScore(resume: any, matchResult: any, atsResult: any) {
  return request<any>("/api/score/calculate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume, match_result: matchResult, ats_result: atsResult })
  });
}

export async function suggestRewrites(targets: any[]) {
  return request<any>("/api/rewrite/suggest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ targets, allow_remote: false })
  });
}

export async function buildExport(resume: any, templateFile?: File | null) {
  if (templateFile) {
    const form = new FormData();
    form.append("resume_json", JSON.stringify(resume));
    form.append("file", templateFile);
    return request<any>("/api/export/build-from-template", { method: "POST", body: form });
  }

  return request<any>("/api/export/build", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume })
  });
}

export async function buildCoverLetter(
  resume: any,
  jobDescription: any,
  gapReport: any[] = [],
  companyName?: string,
  roleTitle?: string
) {
  return request<any>("/api/cover-letter/build", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      resume,
      job_description: jobDescription,
      gap_report: gapReport,
      company_name: companyName || null,
      role_title: roleTitle || null
    })
  });
}

export async function generateInterviewPrep(
  jobDescription: any,
  resume?: any,
  maxBehavioral = 5,
  maxTechnical = 8
) {
  return request<any>("/api/interview-prep/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      job_description: jobDescription,
      resume: resume ?? null,
      max_behavioral: maxBehavioral,
      max_technical: maxTechnical
    })
  });
}

export async function optimizeLinkedInProfile(
  targetTitles: string[],
  resume?: any,
  jobDescription?: any
) {
  return request<any>("/api/profile/linkedin", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      target_titles: targetTitles,
      resume: resume ?? null,
      job_description: jobDescription ?? null
    })
  });
}

export async function generateOutreachMessage(payload: any) {
  return request<any>("/api/profile/outreach", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
}
