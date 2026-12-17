import { Fragment, type ReactNode } from "react";
import { Link } from "react-router";

/** What Mags writes, as plain text with a little Markdown: paragraphs, short lists, bold, and
 * links to the app's own pages, such as [Settings](/admin/settings). A link anywhere else is
 * shown as its words only. */
export function MagsText({ text, onLink }: { text: string; onLink: () => void }) {
  const blocks = text.trim().split(/\n\s*\n/);
  return (
    <>
      {blocks.map((block, b) => {
        const lines = block.split("\n").filter((line) => line.trim());
        const items = lines.filter((line) => LIST.test(line));
        if (items.length > 0 && items.length === lines.length) {
          const List = NUMBERED.test(lines[0]) ? "ol" : "ul";
          return (
            <List key={b}>
              {lines.map((line, i) => (
                <li key={i}>{inline(line.replace(LIST, ""), onLink)}</li>
              ))}
            </List>
          );
        }
        return (
          <p key={b}>
            {lines.map((line, i) => (
              <Fragment key={i}>
                {i > 0 && <br />}
                {inline(LIST.test(line) ? `• ${line.replace(LIST, "")}` : line, onLink)}
              </Fragment>
            ))}
          </p>
        );
      })}
    </>
  );
}

const LIST = /^\s*(?:[-*•]|\d+[.)])\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;
// A link, or bold.
const INLINE = /\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*/g;

function inline(line: string, onLink: () => void): ReactNode[] {
  const parts: ReactNode[] = [];
  let at = 0;
  for (const match of line.matchAll(INLINE)) {
    const start = match.index ?? 0;
    if (start > at) parts.push(line.slice(at, start));
    const [, words, href, bold] = match;
    if (bold !== undefined) {
      parts.push(<strong key={start}>{bold}</strong>);
    } else if (href.startsWith("/") && !href.startsWith("//")) {
      parts.push(
        <Link key={start} to={href} onClick={onLink}>
          {words}
        </Link>,
      );
    } else {
      parts.push(words);
    }
    at = start + match[0].length;
  }
  if (at < line.length) parts.push(line.slice(at));
  return parts;
}
