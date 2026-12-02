"""Generate an offline API/symbol index without importing application modules."""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/architecture/API_SOURCE_INDEX.md"
AREAS = ("api", "app", "core", "agents", "tools", "schemas", "database/postgres")
METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def render():
    routes, modules = [], []
    for area in AREAS:
        for path in sorted((ROOT / area).rglob("*.py")):
            if any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(ROOT).parts):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            relative = path.relative_to(ROOT).as_posix()
            prefixes = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                    call = node.value
                    if isinstance(call.func, ast.Name) and call.func.id == "APIRouter":
                        prefix = next((literal(k.value) for k in call.keywords if k.arg == "prefix"), "")
                        for target in node.targets:
                            if isinstance(target, ast.Name):
                                prefixes.setdefault(target.id, set()).add(prefix)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in node.decorator_list:
                        if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                                and dec.func.attr in METHODS and dec.args):
                            continue
                        suffix = literal(dec.args[0])
                        if suffix is not None:
                            receiver = dec.func.value.id if isinstance(dec.func.value, ast.Name) else "?"
                            routes.append((relative, node.lineno, dec.func.attr.upper(), receiver, suffix, node.name))
            symbols = []
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                    symbols.append(f"{node.name}()")
                elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                    symbols.append(node.name)
                    symbols.extend(f"{node.name}.{child.name}()" for child in node.body
                                   if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and not child.name.startswith("_"))
            modules.append((relative, symbols))
            # Prefix values are resolved per file, never by importing the router.
            for index, item in enumerate(routes):
                if item[0] != relative:
                    continue
                choices = prefixes.get(item[3], {""})
                prefix = next(iter(choices)) if len(choices) == 1 else None
                routes[index] = (*item[:4], (prefix + item[4]) if prefix is not None else "[dynamic prefix]" + item[4], item[5])
    lines = ["# 離線 API 與函式入口索引", "",
             "由 `python scripts/catalog_source_api.py --write` 從 AST 產生，不匯入程式、不讀 .env、不啟動服務。",
             "這是原始碼定義索引；裝飾器不等於正式已掛載路由，include_router 的額外前綴、條件註冊與動態路由仍需核對 ASGI 入口。不得用本表推定無流量或刪除 API。", "",
             "正式 ASGI：`api.api_server:app`；路由：`app/api/routes/`；服務：`app/services/`；外部客戶端：`app/clients/`；資料庫：`database/postgres/repositories/`；共用生命週期：`core/`。", "",
             "## HTTP 定義", "", "| Method | Source path | Handler | Module |", "|---|---|---|---|"]
    for path, line, method, _, url, handler in sorted(routes, key=lambda r: (r[4], r[2], r[0])):
        lines.append(f"| {method} | `{url}` | `{handler}` | [{path}:{line}](../../{path}#L{line}) |")
    lines += ["", "## 模組公開函式與類別", "", "不把所有函式重新匯出成一個巨型模組；保留責任邊界與相容入口，避免循環匯入及額外初始化。", "", "| Module | Public definitions |", "|---|---|"]
    for path, symbols in modules:
        lines.append(f"| [{path}](../../{path}) | {'、'.join('`' + name + '`' for name in symbols) or '—'} |")
    lines += ["", "## Next.js 伺服器入口", "", "| Source | Exported methods |", "|---|---|"]
    frontend = ROOT.parent / "frontend"
    for path in sorted((frontend / "app").rglob("route.ts")):
        methods = re.findall(r"export\s+(?:(?:async\s+)?function|const)\s+(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\b", path.read_text())
        relative = path.relative_to(ROOT.parent).as_posix()
        lines.append(f"| [{relative}](../../../{relative}) | {', '.join(methods)} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = render()
    if args.write:
        OUTPUT.write_text(result, encoding="utf-8")
        print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    elif not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != result:
        raise SystemExit("API source index is stale; run with --write")
    else:
        print("API source index is current")
