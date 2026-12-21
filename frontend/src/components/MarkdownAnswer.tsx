"use client";

import { type ReactNode, useMemo } from "react";

import type { CitationItem } from "@/lib/api";

/**
 * Safe, dependency-free Markdown renderer for Synaptix answers.
 *
 * Supports headings, paragraphs, ordered/unordered lists, real tables (horizontally
 * scrollable on small screens), fenced code blocks, inline code, blockquotes, links
 * and clickable citation chips (`[1]`). It tolerates incomplete Markdown while a
 * response is streaming and reconciles cleanly when the final answer arrives.
 */

type Block =
  | { type: "heading"; level: number; text: string }
  | { type: "paragraph"; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "code"; language: string; code: string }
  | { type: "table"; headers: string[]; rows: string[][] }
  | { type: "quote"; text: string }
  | { type: "hr" };

const HEADING_RE = /^(#{1,6})\s+(.*)$/;
const UL_RE = /^[-*+]\s+(.*)$/;
const OL_RE = /^\d+[.)]\s+(.*)$/;
const HR_RE = /^([-*_])(\s*\1){2,}$/;
const TABLE_SEP_RE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function isBlockStart(lines: string[], index: number): boolean {
  const raw = lines[index];
  const trimmed = raw.trim();
  if (!trimmed) return true;
  if (trimmed.startsWith("```")) return true;
  if (HEADING_RE.test(trimmed)) return true;
  if (HR_RE.test(trimmed)) return true;
  if (trimmed.startsWith(">")) return true;
  if (UL_RE.test(trimmed) || OL_RE.test(trimmed)) return true;
  if (
    trimmed.includes("|") &&
    index + 1 < lines.length &&
    TABLE_SEP_RE.test(lines[index + 1].trim())
  ) {
    return true;
  }
  return false;
}

export function parseMarkdown(content: string): Block[] {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();
    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block (tolerates a missing closing fence while streaming).
    if (trimmed.startsWith("```")) {
      const language = trimmed.slice(3).trim();
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push({ type: "code", language, code: codeLines.join("\n") });
      continue;
    }

    const heading = trimmed.match(HEADING_RE);
    if (heading) {
      blocks.push({
        type: "heading",
        level: heading[1].length,
        text: heading[2].trim(),
      });
      i += 1;
      continue;
    }

    if (HR_RE.test(trimmed)) {
      blocks.push({ type: "hr" });
      i += 1;
      continue;
    }

    // Markdown table: header row followed by a separator row.
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      TABLE_SEP_RE.test(lines[i + 1].trim())
    ) {
      const headers = splitTableRow(raw);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length) {
        const rowLine = lines[i].trim();
        if (!rowLine || !rowLine.includes("|")) break;
        if (HEADING_RE.test(rowLine) || rowLine.startsWith("```")) break;
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: "table", headers, rows });
      continue;
    }

    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push({ type: "quote", text: quoteLines.join(" ") });
      continue;
    }

    const ulMatch = trimmed.match(UL_RE);
    const olMatch = trimmed.match(OL_RE);
    if (ulMatch || olMatch) {
      const ordered = Boolean(olMatch);
      const items: string[] = [];
      while (i < lines.length) {
        const line = lines[i].trim();
        if (!line) break;
        const match = ordered ? line.match(OL_RE) : line.match(UL_RE);
        if (match) {
          items.push(match[1].trim());
          i += 1;
          continue;
        }
        // Continuation line of the previous list item.
        if (!isBlockStart(lines, i)) {
          items[items.length - 1] = `${items[items.length - 1]} ${line}`;
          i += 1;
          continue;
        }
        break;
      }
      blocks.push({ type: "list", ordered, items });
      continue;
    }

    // Paragraph: collect until a blank line or the next block.
    const paragraphLines = [trimmed];
    i += 1;
    while (i < lines.length && !isBlockStart(lines, i)) {
      paragraphLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ type: "paragraph", text: paragraphLines.join(" ") });
  }

  return blocks;
}

const INLINE_RE =
  /`([^`]+)`|\*\*([^*]+)\*\*|\*([^*\n]+)\*|_([^_\n]+)_|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|\[(\d+)\]/g;

function renderInline(
  text: string,
  citations: CitationItem[],
  onCitationClick: ((citation: CitationItem) => void) | undefined,
  keyPrefix: string,
  depth = 0,
): ReactNode[] {
  if (depth > 4) return [text];
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  // Use a fresh regex for each call: renderInline recurses for bold/italic spans.
  // A shared global regex would have its lastIndex reset by the nested call,
  // which makes the outer loop repeat the same match forever.
  const matcher = new RegExp(INLINE_RE.source, "g");

  while ((match = matcher.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const key = `${keyPrefix}-${match.index}`;
    const [, code, bold, italicStar, italicUnderscore, linkText, linkHref, citeNum] = match;

    if (code !== undefined) {
      nodes.push(
        <code
          key={key}
          className="rounded bg-surface-elevated px-1 py-0.5 font-mono text-[0.85em] text-ink"
        >
          {code}
        </code>,
      );
    } else if (bold !== undefined) {
      nodes.push(
        <strong key={key} className="font-semibold text-ink">
          {renderInline(bold, citations, onCitationClick, key, depth + 1)}
        </strong>,
      );
    } else if (italicStar !== undefined || italicUnderscore !== undefined) {
      const inner = italicStar ?? italicUnderscore ?? "";
      nodes.push(
        <em key={key} className="text-ink-secondary">
          {renderInline(inner, citations, onCitationClick, key, depth + 1)}
        </em>,
      );
    } else if (linkText !== undefined && linkHref !== undefined) {
      nodes.push(
        <a
          key={key}
          href={linkHref}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-accent underline underline-offset-2"
        >
          {linkText}
        </a>,
      );
    } else if (citeNum !== undefined) {
      const chipNumber = Number(citeNum);
      const citation = citations.find((c) => c.chip_number === chipNumber);
      if (citation) {
        nodes.push(
          <button
            key={key}
            type="button"
            onClick={() => onCitationClick?.(citation)}
            title={`${citation.document_title} (Page ${citation.page_number})`}
            className="mx-0.5 inline-flex items-center rounded-md border border-accent/40 bg-accent/10 px-1.5 py-0.5 align-baseline text-[0.75em] font-semibold text-accent transition hover:bg-accent hover:text-accent-ink"
          >
            [{chipNumber}]
          </button>,
        );
      } else {
        nodes.push(match[0]);
      }
    } else {
      nodes.push(match[0]);
    }
    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function headingClass(level: number): string {
  if (level <= 1) return "mt-1 text-base font-semibold tracking-tight text-ink";
  if (level === 2) return "mt-2 text-[15px] font-semibold tracking-tight text-ink";
  return "mt-2 text-sm font-semibold tracking-tight text-ink";
}

export interface MarkdownAnswerProps {
  content: string;
  citations?: CitationItem[];
  onCitationClick?: (citation: CitationItem) => void;
  className?: string;
}

export function MarkdownAnswer({
  content,
  citations = [],
  onCitationClick,
  className = "",
}: MarkdownAnswerProps) {
  const blocks = useMemo(() => parseMarkdown(content), [content]);

  return (
    <div
      className={`min-w-0 break-words space-y-3 text-sm leading-relaxed text-ink ${className}`}
    >
      {blocks.map((block, idx) => {
        const key = `block-${idx}`;
        switch (block.type) {
          case "heading": {
            const Tag =
              block.level <= 1
                ? "h2"
                : block.level === 2
                  ? "h3"
                  : block.level === 3
                    ? "h4"
                    : "h5";
            return (
              <Tag key={key} className={headingClass(block.level)}>
                {renderInline(block.text, citations, onCitationClick, key)}
              </Tag>
            );
          }
          case "paragraph":
            return (
              <p key={key} className="text-sm leading-relaxed text-ink">
                {renderInline(block.text, citations, onCitationClick, key)}
              </p>
            );
          case "list": {
            const ListTag = block.ordered ? "ol" : "ul";
            return (
              <ListTag
                key={key}
                className={`space-y-1 pl-5 text-sm leading-relaxed text-ink ${
                  block.ordered ? "list-decimal" : "list-disc"
                }`}
              >
                {block.items.map((item, itemIdx) => (
                  <li key={`${key}-${itemIdx}`} className="marker:text-accent">
                    {renderInline(
                      item,
                      citations,
                      onCitationClick,
                      `${key}-${itemIdx}`,
                    )}
                  </li>
                ))}
              </ListTag>
            );
          }
          case "code":
            return (
              <div
                key={key}
                className="w-full max-w-full overflow-x-auto rounded-xl border border-border-subtle bg-canvas"
              >
                {block.language && (
                  <div className="border-b border-border-subtle px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                    {block.language}
                  </div>
                )}
                <pre className="p-3 text-xs leading-relaxed text-ink">
                  <code className="font-mono">{block.code}</code>
                </pre>
              </div>
            );
          case "table": {
            const columnCount = Math.max(
              block.headers.length,
              ...block.rows.map((r) => r.length),
              1,
            );
            return (
              <div
                key={key}
                className="my-2 w-full max-w-full overflow-x-auto rounded-xl border border-border-subtle"
              >
                <table className="w-full min-w-[420px] border-collapse text-left text-xs">
                  <thead className="bg-surface-elevated">
                    <tr>
                      {Array.from({ length: columnCount }).map((_, colIdx) => (
                        <th
                          key={`${key}-h-${colIdx}`}
                          scope="col"
                          className="whitespace-nowrap border-b border-border-subtle px-3 py-2 font-semibold text-ink"
                        >
                          {renderInline(
                            block.headers[colIdx] ?? "",
                            citations,
                            onCitationClick,
                            `${key}-h-${colIdx}`,
                          )}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    {block.rows.map((row, rowIdx) => (
                      <tr key={`${key}-r-${rowIdx}`} className="align-top">
                        {Array.from({ length: columnCount }).map((_, colIdx) => (
                          <td
                            key={`${key}-r-${rowIdx}-c-${colIdx}`}
                            className="whitespace-nowrap px-3 py-1.5 text-ink-secondary"
                          >
                            {renderInline(
                              row[colIdx] ?? "",
                              citations,
                              onCitationClick,
                              `${key}-r-${rowIdx}-c-${colIdx}`,
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }
          case "quote":
            return (
              <blockquote
                key={key}
                className="border-l-2 border-accent/60 pl-3 text-sm italic text-ink-secondary"
              >
                {renderInline(block.text, citations, onCitationClick, key)}
              </blockquote>
            );
          case "hr":
            return <hr key={key} className="my-3 border-border-subtle" />;
          default:
            return null;
        }
      })}
    </div>
  );
}
