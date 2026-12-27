#!/usr/bin/env python3
"""Build a compact map of a repository: files, public symbols with signatures, and who imports whom.

Reading the map first lets an agent open only the files it needs instead of grepping and reading
the whole tree. Stdlib only; Python is parsed with ast, other languages with line-based patterns.

Usage:  python repo_map.py [ROOT]                 -> writes ROOT/.nuts/repo-map.md
        python repo_map.py [ROOT] --stdout        -> prints the map
        python repo_map.py [ROOT] --find NAME     -> where NAME is defined and which files use it
        python repo_map.py [ROOT] --impact X      -> files that can break if X (file or symbol) changes
        python repo_map.py [ROOT] --path A B      -> shortest import chain between two files or symbols
        python repo_map.py [ROOT] --hubs [N]      -> the files most others depend on or reach into
        python repo_map.py [ROOT] --clusters      -> groups of files that import each other
        python repo_map.py [ROOT] --mermaid X     -> Mermaid diagram of cluster number X or of file X and its neighbours
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import posixpath
import re
import subprocess
import sys
from dataclasses import dataclass, field
from collections import deque
from pathlib import Path

SKIP_DIRS = {".git", ".hg", ".svn", ".nuts", "node_modules", "__pycache__", ".venv", "venv", "env",
             "dist", "build", "out", "target", "vendor", ".next", ".nuxt", ".tox", ".mypy_cache",
             ".pytest_cache", "coverage", ".idea", ".vscode"}
JS_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
LANG_EXT = {".py", ".go", ".rs", ".java", ".kt", ".cs", ".rb", ".php", ".swift", *JS_EXT}
MAX_SYMBOLS = 40
MIN_CLUSTER_FILES = 15  # below this, folders already tell the structure

# (pattern, group holding the symbol name); the symbol text is the matched line up to "{" or "=>".
JS_PATTERNS = [
    re.compile(r"^export\s+(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)\s*(?:<[^>]*>)?\([^)]*\)(?:\s*:\s*[^{]+)?"),
    re.compile(r"^(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(\w+)"),
    re.compile(r"^export\s+(?:const|let|var)\s+(\w+)"),
    re.compile(r"^export\s+(?:declare\s+)?(?:interface|type|enum)\s+(\w+)"),
    re.compile(r"^(?:async\s+)?function\s*\*?\s*(\w+)\s*\([^)]*\)"),
]
JS_IMPORT = re.compile(r"""(?:from\s+|import\s*\(?\s*|require\(\s*)['"]([^'"]+)['"]""")
OTHER_PATTERNS = {
    ".go": [re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*\(.*?(?=\s*\{|$)"),
            re.compile(r"^type\s+(\w+)\s+(?:struct|interface)\b")],
    ".rs": [re.compile(r"^\s*pub(?:\([^)]*\))?\s+(?:async\s+)?fn\s+(\w+)[^{;]*"),
            re.compile(r"^\s*pub(?:\([^)]*\))?\s+(?:struct|enum|trait)\s+(\w+)")],
    ".java": [re.compile(r"^\s*public\s+(?:\w+\s+)*(?:class|interface|enum|record)\s+(\w+)"),
              re.compile(r"^\s*public\s+(?:static\s+|final\s+|abstract\s+|synchronized\s+)*[\w<>\[\],\s]+\s+(\w+)\s*\([^)]*\)")],
    ".kt": [re.compile(r"^\s*(?:data\s+|sealed\s+|abstract\s+|open\s+)*(?:class|interface|object)\s+(\w+)"),
            re.compile(r"^\s*(?:suspend\s+)?fun\s+(?:<[^>]*>\s*)?(\w+)\s*\([^)]*\)[^{=]*")],
    ".cs": [re.compile(r"^\s*public\s+(?:\w+\s+)*(?:class|interface|enum|struct|record)\s+(\w+)"),
            re.compile(r"^\s*public\s+(?:static\s+|async\s+|virtual\s+|override\s+)*[\w<>\[\],?\s]+\s+(\w+)\s*\([^)]*\)")],
    ".rb": [re.compile(r"^\s*(?:class|module)\s+([\w:]+)"), re.compile(r"^\s*def\s+([\w.?!]+)[^\n]*")],
    ".php": [re.compile(r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait)\s+(\w+)"),
             re.compile(r"^\s*(?:public\s+)?(?:static\s+)?function\s+(\w+)\s*\([^)]*\)")],
    ".swift": [re.compile(r"^\s*(?:public\s+|open\s+)?(?:final\s+)?(?:class|struct|protocol|enum)\s+(\w+)"),
               re.compile(r"^\s*(?:public\s+|open\s+)?(?:static\s+)?func\s+(\w+)\s*\([^)]*\)[^{]*")],
}


@dataclass
class Symbol:
    name: str
    text: str
    line: int


@dataclass
class FileInfo:
    rel: str
    lines: int
    symbols: list[Symbol] = field(default_factory=list)
    raw_imports: list[str] = field(default_factory=list)
    imports: set[str] = field(default_factory=set)
    used_by: set[str] = field(default_factory=set)
    unresolved: list[str] = field(default_factory=list)  # imports that may point inside the repo


def is_public(name: str) -> bool:
    return not name.startswith("_") or name == "__init__"


# ---------- file discovery ----------

def list_files(root: Path) -> list[str]:
    rels: list[str] = []
    if (root / ".git").exists():
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            # -z keeps non-ASCII names unquoted; a tracked file may already be deleted
            rels = [f for f in r.stdout.split("\0") if f and (root / f).is_file()]
    if not rels:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info"))
            for f in filenames:
                rels.append(Path(dirpath, f).relative_to(root).as_posix())
    return sorted(r for r in rels
                  if Path(r).suffix in LANG_EXT and not SKIP_DIRS & set(r.split("/")[:-1]))


# ---------- extraction ----------

def python_symbols(text: str, rel: str) -> tuple[list[Symbol], list[str]]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        syms = [Symbol(m.group(2), m.group(0).strip().rstrip(":"), text.count("\n", 0, m.start()) + 1)
                for m in re.finditer(r"^(class|def)\s+(\w+).*$", text, re.M) if is_public(m.group(2))]
        return syms, []

    def sig(node) -> str:
        kind = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
        ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        return f"{kind} {node.name}({ast.unparse(node.args)}){ret}"

    syms: list[Symbol] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and is_public(node.name):
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            syms.append(Symbol(node.name, f"class {node.name}" + (f"({bases})" if bases else ""), node.lineno))
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_public(sub.name):
                    prefix = "  .async " if isinstance(sub, ast.AsyncFunctionDef) else "  ."
                    syms.append(Symbol(sub.name, prefix + sig(sub).split("def ", 1)[1], sub.lineno))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_public(node.name):
            syms.append(Symbol(node.name, sig(node), node.lineno))

    package = rel.rsplit("/", 1)[0].replace("/", ".") if "/" in rel else ""
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".") if package else []
                parts = parts[:len(parts) - (node.level - 1)] if node.level > 1 else parts
                base = ".".join(p for p in [*parts, base] if p)
            imports.append(base)
            imports += [f"{base}.{a.name}" if base else a.name for a in node.names]
    return syms, imports


def pattern_symbols(text: str, patterns) -> list[Symbol]:
    syms: list[Symbol] = []
    for i, line in enumerate(text.splitlines(), 1):
        for pat in patterns:
            m = pat.match(line)
            if m and is_public(m.group(1)):
                body = re.split(r"\s*(?:\{|=>)\s*", m.group(0), maxsplit=1)[0].strip().rstrip(";")
                syms.append(Symbol(m.group(1), body, i))
                break
    return syms


def extract(root: Path, rel: str) -> FileInfo:
    text = (root / rel).read_text(encoding="utf-8", errors="replace")
    info = FileInfo(rel, text.count("\n") + (0 if text.endswith("\n") or not text else 1))
    ext = Path(rel).suffix
    if ext == ".py":
        info.symbols, info.raw_imports = python_symbols(text, rel)
    elif ext in JS_EXT:
        info.symbols = pattern_symbols(text, JS_PATTERNS)
        info.raw_imports = JS_IMPORT.findall(text)
    else:
        info.symbols = pattern_symbols(text, OTHER_PATTERNS.get(ext, []))
    return info


# ---------- import resolution ----------

def python_module_index(files: dict[str, FileInfo]) -> dict[str, str]:
    index: dict[str, str] = {}
    for rel in files:
        if not rel.endswith(".py"):
            continue
        mod = rel[:-3].removesuffix("/__init__").replace("/", ".")
        index[mod] = rel
        if mod.startswith("src."):
            index.setdefault(mod[4:], rel)
    return index


def resolve_js(rel: str, spec: str, files: dict[str, FileInfo]) -> str | None:
    base = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
    stem = base.rsplit(".", 1)[0] if base.endswith(JS_EXT) else base
    for cand in (base, *(stem + e for e in JS_EXT), *(f"{base}/index{e}" for e in JS_EXT)):
        if cand in files:
            return cand
    return None


def python_rooted_index(files: dict[str, FileInfo]) -> dict[str, list[str]]:
    """Module names counted from the folder above the top package, e.g. backend/app/x.py -> app.x."""
    index: dict[str, list[str]] = {}
    for rel in files:
        if not rel.endswith(".py"):
            continue
        top = posixpath.dirname(rel)
        while top and posixpath.join(top, "__init__.py") in files:
            top = posixpath.dirname(top)
        if top:
            mod = rel[len(top) + 1:-3].removesuffix("/__init__").replace("/", ".")
            index.setdefault(mod, []).append(rel)
    return index


def nearest(rel: str, candidates: list[str]) -> str | None:
    """The candidate sharing the most folders with the importer; None when that is a tie."""
    def shared(other: str) -> int:
        common = posixpath.commonpath([posixpath.dirname(rel), posixpath.dirname(other)])
        return len(common.split("/")) if common else 0

    ranked = sorted(candidates, key=shared, reverse=True)
    if not ranked or (len(ranked) > 1 and shared(ranked[0]) == shared(ranked[1])):
        return None
    return ranked[0]


def ts_aliases(config: Path) -> list[tuple[str, list[str]]]:
    """compilerOptions.paths of a tsconfig/jsconfig as (pattern, targets relative to its folder)."""
    text = config.read_text(encoding="utf-8-sig", errors="replace")
    # strings are matched first so that "@/*" is not taken for the start of a comment
    text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or "", text, flags=re.S)
    try:
        options = json.loads(re.sub(r",(\s*[}\]])", r"\1", text)).get("compilerOptions", {})
        base = options.get("baseUrl", ".")
        return [(k, [posixpath.join(base, v) for v in vs]) for k, vs in options.get("paths", {}).items()]
    except (ValueError, AttributeError, TypeError):
        return []


def resolve_alias(root: Path, rel: str, spec: str, files: dict[str, FileInfo], cache: dict) -> str | None:
    folder = posixpath.dirname(rel)
    while True:
        if folder not in cache:
            found = next((c for n in ("tsconfig.json", "jsconfig.json") if (c := root / folder / n).is_file()), None)
            cache[folder] = ts_aliases(found) if found else []
        for pattern, targets in cache[folder]:
            head, star, tail = pattern.partition("*")
            if spec == pattern or (star and spec.startswith(head) and spec.endswith(tail)):
                middle = spec[len(head):len(spec) - len(tail)] if star else ""
                for t in targets:
                    hit = resolve_js(posixpath.join(folder, "_"), t.replace("*", middle), files)
                    if hit:
                        return hit
        if not folder:
            return None
        folder = posixpath.dirname(folder)


def link(root: Path, files: dict[str, FileInfo]) -> None:
    py_index = python_module_index(files)
    rooted = python_rooted_index(files)
    aliases: dict = {}
    for rel, info in files.items():
        # scripts run from their own folder import siblings by bare name (`import common`)
        sibling = rel.rsplit("/", 1)[0].replace("/", ".") + "." if "/" in rel else ""
        for imp in info.raw_imports:
            if rel.endswith(JS_EXT):
                if imp.startswith("."):
                    target = resolve_js(rel, imp, files)
                else:
                    target = resolve_alias(root, rel, imp, files, aliases)
                unsure = "/" in imp  # a bare name is a package
            else:
                target = py_index.get(imp) or py_index.get(sibling + imp) or nearest(rel, rooted.get(imp, []))
                unsure = "." in imp
            if target and target != rel:
                info.imports.add(target)
                files[target].used_by.add(rel)
            elif not target and unsure:
                info.unresolved.append(imp)


def scan(root: Path) -> dict[str, FileInfo]:
    files = {rel: extract(root, rel) for rel in list_files(root)}
    link(root, files)
    return files


def resolves_imports(rel: str) -> bool:
    return rel.endswith((".py", *JS_EXT))


# ---------- output ----------

def build_map(root: Path, files: dict[str, FileInfo] | None = None) -> str:
    root = Path(root)
    files = files if files is not None else scan(root)
    n_syms = sum(len(f.symbols) for f in files.values())
    out = [f"# Repo map: {root.resolve().name}",
           f"{len(files)} files, {n_syms} public symbols. Read this first; open only the files you need.", ""]
    for rel, info in files.items():
        out.append(f"## {rel} ({info.lines} lines)")
        out += [f"- {s.text}" for s in info.symbols[:MAX_SYMBOLS]]
        if len(info.symbols) > MAX_SYMBOLS:
            out.append(f"- … {len(info.symbols) - MAX_SYMBOLS} more")
        if info.imports:
            out.append("imports: " + ", ".join(sorted(info.imports)))
        if info.used_by:
            out.append("used by: " + ", ".join(sorted(info.used_by)))
        out.append("")
    return "\n".join(out)


def find(root: Path, name: str) -> str:
    files = scan(Path(root))
    hits = [(info, s) for info in files.values() for s in info.symbols if s.name == name]
    if not hits:
        return f"'{name}' is not a public symbol in this repo (try grep for private or dynamic names)."
    word = re.compile(rf"\b{re.escape(name)}\b")
    out = []
    for info, s in hits:
        out.append(f"{info.rel}:{s.line}  {s.text.strip()}")
        # only importers that actually mention the name; an import alone is a false lead
        refs = []
        # without import resolution, every file of the same language is a candidate
        others = info.used_by if resolves_imports(info.rel) else {
            r for r in files if r != info.rel and Path(r).suffix == Path(info.rel).suffix}
        for rel in [info.rel, *sorted(others)]:
            text = (Path(root) / rel).read_text(encoding="utf-8", errors="replace")
            refs += [f"{rel}:{i}" for i, line in enumerate(text.splitlines(), 1)
                     if word.search(line) and not (rel == info.rel and i == s.line)]
        if refs:
            shown = refs[:MAX_SYMBOLS]
            more = f" … {len(refs) - len(shown)} more" if len(refs) > len(shown) else ""
            out.append("  referenced at: " + ", ".join(shown) + more)
    return "\n".join(out)


# ---------- graph queries ----------

def mentions(root: Path, rel: str, name: str) -> list[int]:
    word = re.compile(rf"\b{re.escape(name)}\b")
    text = (root / rel).read_text(encoding="utf-8", errors="replace")
    return [i for i, line in enumerate(text.splitlines(), 1) if word.search(line)]


def resolve_target(files: dict[str, FileInfo], target: str) -> list[tuple[str, Symbol | None]]:
    """A file path, or every file that defines a public symbol with this name."""
    rel = target.replace("\\", "/").removeprefix("./")
    if rel in files:
        return [(rel, None)]
    return [(info.rel, s) for info in files.values() for s in info.symbols if s.name == target]


def blind_spots(root: Path, files: dict[str, FileInfo], starts: list[tuple[str, Symbol | None]]) -> list[str]:
    """Why the import graph may be missing users of the target."""
    notes: list[str] = []
    for rel, sym in starts:
        suffix = Path(rel).suffix
        if not resolves_imports(rel):
            names = [sym.name] if sym else [s.name for s in files[rel].symbols]
            hits = [r for r in files if r != rel and Path(r).suffix == suffix
                    and any(mentions(root, r, n) for n in names)]
            notes.append(f"Imports are not resolved for {suffix} files, so who uses {rel} is unknown. "
                         + ("Text matches (unconfirmed): " + ", ".join(hits[:MAX_SYMBOLS]) if hits else "Search with grep."))
            continue
        stem = Path(rel).stem
        if stem in ("index", "__init__"):
            stem = Path(rel).parent.name
        js = rel.endswith(JS_EXT)
        maybe = [f'{r} ("{spec}")' for r, info in files.items() if r.endswith(JS_EXT) == js
                 for spec in info.unresolved
                 if (spec.rsplit("/" if js else ".", 1)[-1].split(".")[0] == stem)]
        if maybe:
            notes.append(f"May also import {rel} (import not resolved): " + ", ".join(maybe[:MAX_SYMBOLS]))
    return list(dict.fromkeys(notes))


def impact(root: Path, target: str, depth: int = 3) -> str:
    root = Path(root)
    files = scan(root)
    starts = resolve_target(files, target)
    if not starts:
        return f"'{target}' is not a file or public symbol in this repo (try grep for private or dynamic names)."
    seen = {rel for rel, _ in starts}
    # a symbol only reaches importers that mention it; a file reaches every importer
    frontier = sorted({u for rel, sym in starts for u in files[rel].used_by
                       if sym is None or mentions(root, u, sym.name)} - seen)
    heads = [f"{rel}:{sym.line}  {sym.text.strip()}" for rel, sym in starts if sym]
    out = [f"Impact of {target}" + (": " + "; ".join(heads) if heads else "")]
    hop, total = 1, 0
    while frontier and hop <= depth:
        out.append(f"{hop} hop{'s' if hop > 1 else ''}: " + ", ".join(frontier))
        total += len(frontier)
        seen.update(frontier)
        frontier = sorted({u for rel in frontier for u in files[rel].used_by} - seen)
        hop += 1
    notes = blind_spots(root, files, starts)
    if total == 0:
        if notes:
            return "\n".join([out[0], "no importers found through resolved imports; this does not mean it is unused.", *notes])
        return out[0] + "\nnothing in this repo imports it (it may still be loaded dynamically, by config, or from outside)."
    if frontier:
        rest = set(frontier)
        while frontier:
            frontier = sorted({u for rel in frontier for u in files[rel].used_by} - seen - rest)
            rest.update(frontier)
        out.append(f"… {len(rest)} more beyond {depth} hop{'s' if depth > 1 else ''} (raise --depth)")
    out.append(f"{total} file(s) within {min(depth, hop - 1)} hop(s). Imports only: dynamic calls and config are not seen.")
    out += notes
    return "\n".join(out)


def path(root: Path, source: str, dest: str) -> str:
    files = scan(Path(root))
    a = [rel for rel, _ in resolve_target(files, source)]
    b = {rel for rel, _ in resolve_target(files, dest)}
    for name, hit in ((source, a), (dest, b)):
        if not hit:
            return f"'{name}' is not a file or public symbol in this repo."
    prev: dict[str, tuple[str, str] | None] = {rel: None for rel in a}
    queue = deque(a)
    while queue:
        cur = queue.popleft()
        if cur in b:
            steps = []
            while prev[cur]:
                parent, how = prev[cur]
                steps.append(f"  {how} {cur}")
                cur = parent
            return "\n".join([f"Import path {source} -> {dest} ({len(steps)} step(s)):", cur, *reversed(steps)])
        for nxt, how in [*((n, "imports") for n in sorted(files[cur].imports)),
                         *((n, "imported by") for n in sorted(files[cur].used_by))]:
            if nxt not in prev:
                prev[nxt] = (cur, how)
                queue.append(nxt)
    unknown = sorted({Path(r).suffix for r in [*a, *b] if not resolves_imports(r)})
    why = f"imports are not resolved for {', '.join(unknown)} files" if unknown else "they may be linked dynamically"
    return f"no import path between {source} and {dest} ({why}; try grep)."


def neighbours(files: dict[str, FileInfo], rel: str) -> set[str]:
    return files[rel].imports | files[rel].used_by


def hubs(root: Path, n: int = 10) -> str:
    files = scan(Path(root))
    ranked = sorted((f for f in files.values() if f.imports or f.used_by),
                    key=lambda f: (-len(f.used_by), -len(f.imports), f.rel))[:n]
    if not ranked:
        return "No imports were resolved between files in this repo."
    return "\n".join([f"Top {len(ranked)} files by links (used by = files that import it):",
                      *(f"{f.rel}  used by {len(f.used_by)}, imports {len(f.imports)}" for f in ranked)])


def find_clusters(files: dict[str, FileInfo]) -> list[list[str]]:
    """Greedy modularity merging on the undirected import graph (deterministic: ties go to the lower ids)."""
    nodes = sorted(rel for rel in files if neighbours(files, rel))
    idx = {rel: i for i, rel in enumerate(nodes)}
    members = {i: [rel] for i, rel in enumerate(nodes)}
    w: dict[int, dict[int, int]] = {i: {} for i in members}
    for rel in nodes:
        for dep in files[rel].imports:
            i, j = idx[rel], idx[dep]
            w[i][j] = w[i].get(j, 0) + 1
            w[j][i] = w[j].get(i, 0) + 1
    deg = {i: sum(w[i].values()) for i in w}
    two_m = sum(deg.values())
    while two_m:
        best = None
        for i in w:
            for j, c in w[i].items():
                if i < j:
                    gain = c / two_m - deg[i] * deg[j] / (two_m * two_m)
                    if best is None or gain > best[0]:
                        best = (gain, i, j)
        if best is None or best[0] <= 0:
            break
        _, i, j = best
        for k, c in w.pop(j).items():
            del w[k][j]
            if k != i:
                w[i][k] = w[i].get(k, 0) + c
                w[k][i] = w[k].get(i, 0) + c
        deg[i] += deg.pop(j)
        members[i] += members.pop(j)
    return sorted((sorted(g) for g in members.values()), key=lambda g: (-len(g), g[0]))


def cluster_name(members: list[str]) -> str:
    prefix = posixpath.commonpath(members) if len(members) > 1 else posixpath.dirname(members[0])
    if prefix and prefix not in members:
        return prefix + "/"
    tops: dict[str, int] = {}
    for m in members:
        top = m.split("/", 1)[0] + "/" if "/" in m else "(root)"
        tops[top] = tops.get(top, 0) + 1
    return "mostly " + max(sorted(tops), key=lambda t: tops[t])


def clusters(root: Path) -> str:
    files = scan(Path(root))
    groups = find_clusters(files)
    linked = sum(len(g) for g in groups)
    if linked < MIN_CLUSTER_FILES:
        return (f"Only {linked} files are linked by imports: too few to cluster. "
                "Use the folder layout, --hubs, or the map instead.")
    where = {rel: i for i, g in enumerate(groups, 1) for rel in g}
    out = [f"{len(groups)} clusters of files that import each other (imports only; dynamic links are not seen):"]
    for i, g in enumerate(groups, 1):
        name = cluster_name(g)
        out.append(f"Cluster {i}: {name} ({len(g)} files)")
        cut = len(name) if name.endswith("/") and not name.startswith("mostly ") else 0
        shown = [rel[cut:] for rel in g[:MAX_SYMBOLS]]
        out.append("  " + ", ".join(shown) + (f" … {len(g) - len(shown)} more" if len(g) > len(shown) else ""))
        links: dict[int, int] = {}
        for rel in g:
            for nb in files[rel].imports:
                if where[nb] != i:
                    links[where[nb]] = links.get(where[nb], 0) + 1
        if links:
            out.append("  imports from: " + ", ".join(f"cluster {j} ({k})" for j, k in sorted(links.items())))
    alone = len(files) - linked
    if alone:
        out.append(f"not linked by imports: {alone} file{'s' if alone != 1 else ''}")
    return "\n".join(out)


def mermaid(root: Path, target: str) -> str:
    files = scan(Path(root))
    if target.isdigit():
        groups = find_clusters(files)
        if not 1 <= int(target) <= len(groups):
            return f"There is no cluster {target}; run --clusters to see the numbers."
        members = set(groups[int(target) - 1])
    else:
        hits = [rel for rel, _ in resolve_target(files, target)]
        if not hits:
            return f"'{target}' is not a cluster number, file, or public symbol in this repo."
        members = set(hits).union(*(neighbours(files, h) for h in hits))
    ids = {rel: f"n{i}" for i, rel in enumerate(sorted(members))}
    out = ["graph LR"]
    out += [f'  {ids[rel]}["{rel}"]' for rel in sorted(members)]
    out += [f"  {ids[rel]} --> {ids[dep]}" for rel in sorted(members) for dep in sorted(files[rel].imports) if dep in members]
    return "\n".join(out)


def source_chars(root: Path, files: dict[str, FileInfo]) -> int:
    return sum((root / rel).stat().st_size for rel in files)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Compact map of a repository for coding agents.")
    ap.add_argument("root", nargs="?", default=".", type=Path)
    ap.add_argument("--out", type=Path, help="default: ROOT/.nuts/repo-map.md")
    ap.add_argument("--stdout", action="store_true", help="print the map instead of writing a file")
    ap.add_argument("--find", metavar="NAME", help="show where NAME is defined and which files use it")
    ap.add_argument("--impact", metavar="X", help="files that import X (file or symbol), directly or through others")
    ap.add_argument("--depth", type=int, default=3, help="hops for --impact (default 3)")
    ap.add_argument("--path", nargs=2, metavar=("A", "B"), help="shortest import chain between A and B")
    ap.add_argument("--hubs", nargs="?", const=10, type=int, metavar="N", help="top N most-linked files (default 10)")
    ap.add_argument("--clusters", action="store_true", help="groups of files that import each other")
    ap.add_argument("--mermaid", metavar="X", help="Mermaid graph of cluster number X, or of file/symbol X and its neighbours")
    a = ap.parse_args(argv)
    root = a.root.resolve()
    if a.find:
        print(find(root, a.find))
        return 0
    if a.impact:
        print(impact(root, a.impact, a.depth))
        return 0
    if a.path:
        print(path(root, *a.path))
        return 0
    if a.hubs:
        print(hubs(root, a.hubs))
        return 0
    if a.clusters:
        print(clusters(root))
        return 0
    if a.mermaid:
        print(mermaid(root, a.mermaid))
        return 0
    files = scan(root)
    text = build_map(root, files)
    if a.stdout:
        print(text)
        return 0
    out = a.out or root / ".nuts" / "repo-map.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    src = source_chars(root, files)
    ratio = f", {src / len(text):.1f}x smaller" if text else ""
    print(f"wrote {out}: {len(text)} chars vs {src} chars of source{ratio}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
