import { cpp } from "@codemirror/lang-cpp";
import { java } from "@codemirror/lang-java";
import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";
import type { LanguageSupport } from "@codemirror/language";
import { highlightCode, tagHighlighter, tags } from "@lezer/highlight";

const SUPPORT: Record<string, () => LanguageSupport> = {
  python,
  node: () => javascript(),
  java,
  cpp,
  c: cpp,
};

export function languageSupport(id: string): LanguageSupport {
  return (SUPPORT[id] ?? python)();
}

export const codeColors = tagHighlighter([
  { tag: [tags.keyword, tags.modifier, tags.operatorKeyword, tags.processingInstruction], class: "tok-keyword" },
  { tag: [tags.string, tags.special(tags.string), tags.character], class: "tok-string" },
  { tag: [tags.number, tags.bool, tags.null], class: "tok-number" },
  { tag: tags.comment, class: "tok-comment" },
  { tag: [tags.function(tags.variableName), tags.function(tags.definition(tags.variableName))], class: "tok-function" },
]);

export interface CodeSpan {
  text: string;
  className: string;
}

export function highlightLines(code: string, language: string): CodeSpan[][] {
  const lines: CodeSpan[][] = [[]];
  highlightCode(
    code,
    languageSupport(language).language.parser.parse(code),
    codeColors,
    (text, className) => lines[lines.length - 1].push({ text, className }),
    () => lines.push([])
  );
  return lines;
}
