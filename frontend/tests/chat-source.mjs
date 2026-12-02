import { readFileSync } from "node:fs";
import ts from "typescript";
const read = (path) =>
  readFileSync(new URL("../" + path, import.meta.url), "utf8");

export function readChatSource() {
  return [
    "app/chat/page.tsx",
    "hooks/use-chat-session.tsx",
    "hooks/use-chat-generation.ts",
    "hooks/use-chat-request-flow.ts",
    "lib/chat/message-history.ts",
    "lib/chat/request-control.ts",
    "lib/chat/pending-request.ts",
    "components/chat/ChatWorkspace.tsx",
  ]
    .map(read)
    .join("\n");
}

export function readMessageFormatter() {
  return [
    "lib/chat/recommendation-evidence.ts",
    "components/chat/MessageContent.tsx",
  ]
    .map((path) => {
      const source = read(path);
      const file = ts.createSourceFile(
        path,
        source,
        ts.ScriptTarget.Latest,
        true,
        ts.ScriptKind.TSX,
      );
      // No browser/app imports execute in the pure rendering tests.
      return file.statements
        .filter((node) => !ts.isImportDeclaration(node))
        .map((node) => node.getText(file))
        .join("\n");
    })
    .join("\n");
}
