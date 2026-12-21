"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  BarChart3,
  BookOpen,
  Briefcase,
  FileDown,
  GitCompare,
  GraduationCap,
  HelpCircle,
  Lightbulb,
  MessageSquareText,
  Microscope,
  Settings,
  UploadCloud,
  Workflow,
} from "lucide-react";

import { WorkspaceShell } from "@/components/WorkspaceShell";

export default function UserGuidePage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const sections = [
    {
      id: "getting-started",
      icon: UploadCloud,
      title: "1. Getting Started",
      body: [
        "Synaptix helps you turn long PDFs, Word documents, notes, and spreadsheets into clear summaries, verified answers, and visual charts.",
        "After signing in, you work inside a private Workspace. All uploaded files, conversations, and charts stay separated inside that workspace.",
        "Supported file formats (up to 50 MB each): PDF, Word (.docx), Text (.txt), Markdown (.md), CSV (.csv), and Excel (.xlsx).",
        "When you upload a document, Synaptix reads its pages, detects section headings and tables, prepares a concise summary, and indexes passages for question answering.",
      ],
    },
    {
      id: "documents",
      icon: BookOpen,
      title: "2. My Documents & Document Detail",
      body: [
        "Visit My Documents to browse, filter, download, or remove uploaded files.",
        "Status labels tell you what stage your file is in: 'Reading...' means extraction is running; 'Ready' means the summary, outline, and search index are complete.",
        "Click any document to open Document Detail: the left column displays readable text organized by page, while the right column shows the Executive Summary, Key Findings, clickable Document Outline, and Extracted Tables.",
        "Use 'Ask About This Document' at the top right to jump straight into a focused Q&A session scoped to that file.",
      ],
    },
    {
      id: "assistant",
      icon: MessageSquareText,
      title: "3. AI Assistant & Source Verification",
      body: [
        "Type a natural question such as 'What is the main objective?', 'What methodology does this document describe?', 'What are the key findings?', or 'What limitations are mentioned?'.",
        "Use the 'Document Scope' panel on the left to restrict questions to specific files, or leave all documents unchecked to search your entire workspace.",
        "Every factual answer attaches numbered citations such as [1] Page 2. Click any citation badge to inspect the exact source quote and jump back to the original document.",
        "Honesty guarantee: If your uploaded files do not contain enough evidence to answer a question, Synaptix tells you clearly rather than guessing. When external LLM API keys are not configured, Synaptix clearly labels responses as direct passage extraction.",
      ],
    },
    {
      id: "insights",
      icon: Lightbulb,
      title: "4. Insights",
      body: [
        "Open Insights and click 'Refresh Key Findings' to gather notable statements, figures, and document counts across your workspace in one summary report.",
        "Click any document link inside a finding card to review the full document context.",
      ],
    },
    {
      id: "data-studio",
      icon: BarChart3,
      title: "5. Data Studio & Charts",
      body: [
        "Whenever you upload a CSV, Excel file, or PDF containing structured tables, those tables appear automatically in Data Studio.",
        "Choose a Category / X-Axis column (such as Quarter, Region, or Category), choose a Value column, pick how to summarize it (Average, Total, Count, Minimum, or Maximum), and select Bar, Line, Scatter, or Pie.",
        "Data Studio executes calculations on your tabular data directly and shows both an interactive chart and a summary table.",
      ],
    },
    {
      id: "compare-workflows",
      icon: GitCompare,
      title: "6. Compare, Workflows & Exports",
      body: [
        "Compare Documents lets you select 2 or more files and inspect how each addresses specific topics side by side with page numbers.",
        "Workflows let you save repeatable multi-step document review recipes and run them across your library.",
        "Exports turns your workspace documents and findings into downloadable PDF reports, Markdown briefings, structured JSON, or CSV metrics.",
      ],
    },
    {
      id: "settings-account",
      icon: Settings,
      title: "7. Settings, Themes & Account",
      body: [
        "In Settings -> Appearance, switch cleanly between Royal Silver (Light), Neutral Dark, or Follow System Appearance. Every chart and panel updates automatically.",
        "In Settings -> Preferences, choose your primary usage profile (Student, Corporate Professional, or Academic Researcher) or reopen the first-time welcome walkthrough.",
        "In Settings -> Account (or the sidebar bottom button), click Sign Out anytime to end your browser session and return safely to the Sign-In screen.",
      ],
    },
  ];

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="User Guide"
      subtitle="Step-by-step help for getting the most out of Synaptix"
    >
      <div className="mb-8 rounded-2xl border border-border-subtle bg-surface p-6 shadow-card">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-surface-elevated px-3 py-1 text-xs font-semibold text-accent">
              <HelpCircle className="h-3.5 w-3.5" />
              <span>Synaptix Help Center</span>
            </div>
            <h2 className="text-xl font-semibold text-ink">
              Welcome to Your Complete Document Intelligence Guide
            </h2>
            <p className="text-sm leading-relaxed text-ink-secondary">
              Everything you need to upload files, verify AI answers with page
              citations, explore spreadsheet charts, and export polished reports.
            </p>
          </div>
          <Link
            href={`/w/${workspaceId}/dashboard`}
            className="rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95"
          >
            Back to Home
          </Link>
        </div>
      </div>

      {/* Audience Workflows */}
      <section className="mb-8 grid gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
            <GraduationCap className="h-4 w-4 text-accent" />
            <span>For Students</span>
          </div>
          <ul className="space-y-1.5 text-xs leading-relaxed text-ink-secondary">
            <li>• Upload lecture slides, textbooks, and study PDFs.</li>
            <li>• Review chapter outlines and key definitions quickly.</li>
            <li>• Ask questions to prepare revision notes with page links.</li>
            <li>• Compare readings side by side before exams.</li>
          </ul>
        </div>

        <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
            <Briefcase className="h-4 w-4 text-accent" />
            <span>For Corporate Teams</span>
          </div>
          <ul className="space-y-1.5 text-xs leading-relaxed text-ink-secondary">
            <li>• Analyze quarterly reports, briefs, and spreadsheets.</li>
            <li>• Verify figures quickly via clickable source quotes.</li>
            <li>• Compare vendor proposals and policy documents.</li>
            <li>• Export PDF or Markdown briefings for meetings.</li>
          </ul>
        </div>

        <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
            <Microscope className="h-4 w-4 text-accent" />
            <span>For Researchers</span>
          </div>
          <ul className="space-y-1.5 text-xs leading-relaxed text-ink-secondary">
            <li>• Inspect paper objectives, methodologies, and limits.</li>
            <li>• Extract tabular benchmarks straight into Data Studio.</li>
            <li>• Compare findings across multiple studies in one matrix.</li>
            <li>• Check citation evidence before quoting results.</li>
          </ul>
        </div>
      </section>

      {/* Guide Chapters */}
      <div className="space-y-5">
        {sections.map((sec) => {
          const Icon = sec.icon;
          return (
            <section
              key={sec.id}
              id={sec.id}
              className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card"
            >
              <div className="mb-3 flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-surface-elevated text-accent">
                  <Icon className="h-4 w-4" />
                </div>
                <h3 className="text-base font-semibold text-ink">
                  {sec.title}
                </h3>
              </div>
              <ul className="space-y-2 text-sm leading-relaxed text-ink-secondary">
                {sec.body.map((para, i) => (
                  <li key={i}>{para}</li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>

      {/* Quick Shortcuts */}
      <div className="mt-8 flex flex-wrap gap-3 rounded-2xl border border-border-subtle bg-surface p-5 shadow-card text-xs">
        <Link
          href={`/w/${workspaceId}/library`}
          className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 font-medium text-ink hover:border-border-strong"
        >
          <BookOpen className="h-3.5 w-3.5 text-accent" />
          <span>Go to My Documents</span>
        </Link>
        <Link
          href={`/w/${workspaceId}/assistant`}
          className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 font-medium text-ink hover:border-border-strong"
        >
          <MessageSquareText className="h-3.5 w-3.5 text-accent" />
          <span>Open AI Assistant</span>
        </Link>
        <Link
          href={`/w/${workspaceId}/workflows`}
          className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 font-medium text-ink hover:border-border-strong"
        >
          <Workflow className="h-3.5 w-3.5 text-accent" />
          <span>Open Workflows</span>
        </Link>
        <Link
          href={`/w/${workspaceId}/exports`}
          className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 font-medium text-ink hover:border-border-strong"
        >
          <FileDown className="h-3.5 w-3.5 text-accent" />
          <span>Export a Report</span>
        </Link>
      </div>
    </WorkspaceShell>
  );
}
