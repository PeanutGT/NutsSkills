"""Stdlib unittest suite:  python -m unittest discover -s tests -v"""
import shutil, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import repo_map  # noqa: E402


def make_repo(files):
    root = Path(tempfile.mkdtemp())
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body).lstrip(), encoding="utf-8")
    return root


class Base(unittest.TestCase):
    files = {}

    def setUp(self):
        self.root = make_repo(self.files)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.map = repo_map.build_map(self.root)

    def section(self, rel):
        """The lines of the map that belong to one file's section."""
        lines = self.map.splitlines()
        start = lines.index(next(l for l in lines if l.startswith(f"## {rel} ")))
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        return "\n".join(lines[start:end])


class PythonTest(Base):
    files = {
        "shop/__init__.py": "",
        "shop/models.py": """
            from dataclasses import dataclass

            @dataclass
            class Item:
                name: str
                def label(self, upper=False):
                    return self.name
                def _hidden(self):
                    pass
        """,
        "shop/cart.py": """
            from shop.models import Item
            from .models import Item as I2

            def total(path, *, rounding=2):
                return 0

            async def fetch(url):
                return url

            def _private():
                pass
        """,
        "tests/test_cart.py": """
            import shop.cart

            assert shop.cart.total("x") == 0
        """,
        "tests/test_import_only.py": """
            import shop.cart
        """,
        "broken.py": "def oops(:\n",
    }

    def test_lists_classes_methods_and_functions_with_signatures(self):
        models = self.section("shop/models.py")
        self.assertIn("class Item", models)
        self.assertIn(".label(self, upper=False)", models)
        cart = self.section("shop/cart.py")
        self.assertIn("def total(path, *, rounding=2)", cart)
        self.assertIn("async def fetch(url)", cart)

    def test_hides_private_names(self):
        self.assertNotIn("_private", self.map)
        self.assertNotIn("_hidden", self.map)

    def test_resolves_absolute_and_relative_imports_to_files(self):
        self.assertIn("imports: shop/models.py", self.section("shop/cart.py"))

    def test_reverse_index_shows_who_uses_a_file(self):
        self.assertIn("used by: shop/cart.py", self.section("shop/models.py"))
        self.assertIn("used by: tests/test_cart.py", self.section("shop/cart.py"))

    def test_syntax_error_does_not_crash(self):
        self.assertIn("## broken.py ", self.map)

    def test_find_reports_definition_and_users(self):
        out = repo_map.find(self.root, "total")
        self.assertIn("shop/cart.py:", out)
        self.assertIn("def total", out)
        self.assertIn("tests/test_cart.py:3", out)

    def test_find_lists_only_files_that_mention_the_symbol(self):
        """An importer that never uses the symbol is a false lead, not a reference."""
        self.assertNotIn("test_import_only", repo_map.find(self.root, "total"))

    def test_find_lists_references_inside_the_defining_file(self):
        out = repo_map.find(self.root, "Item")
        self.assertIn("shop/cart.py:1", out)


class SiblingImportTest(Base):
    """Scripts run from their own folder import siblings by bare name: `import common`."""
    files = {
        "tool/scripts/common.py": "def load():\n    pass\n",
        "tool/scripts/cli.py": "import common\nfrom common import load\n",
        "other/common.py": "def unrelated():\n    pass\n",
    }

    def test_resolves_bare_imports_to_the_sibling_file(self):
        self.assertIn("imports: tool/scripts/common.py", self.section("tool/scripts/cli.py"))
        self.assertIn("used by: tool/scripts/cli.py", self.section("tool/scripts/common.py"))

    def test_does_not_link_a_same_named_file_elsewhere(self):
        self.assertNotIn("used by", self.section("other/common.py"))


class JavaScriptTest(Base):
    files = {
        "src/api.ts": """
            import { helper } from './util';
            import React from 'react';
            export async function getUser(id: string): Promise<User> { return helper(id); }
            export class Client {}
            export const makeClient = (url: string) => new Client();
            export interface User { id: string }
            export default function main() {}
        """,
        "src/util.js": """
            export function helper(x) { return x; }
        """,
        "node_modules/pkg/index.js": "export function shouldNotAppear() {}\n",
    }

    def test_lists_exported_symbols(self):
        api = self.section("src/api.ts")
        for name in ("getUser", "class Client", "makeClient", "interface User", "main"):
            self.assertIn(name, api)

    def test_resolves_relative_imports_and_ignores_packages(self):
        api = self.section("src/api.ts")
        self.assertIn("imports: src/util.js", api)
        self.assertNotIn("react", api.split("imports:")[-1])

    def test_skips_vendored_dirs(self):
        self.assertNotIn("shouldNotAppear", self.map)


class GoTest(Base):
    files = {
        "main.go": """
            package main

            type Server struct{}

            func (s *Server) Start(port int) error { return nil }

            func main() {}
        """,
    }

    def test_lists_types_and_funcs(self):
        go = self.section("main.go")
        self.assertIn("type Server struct", go)
        self.assertIn("func (s *Server) Start(port int) error", go)


class GraphTest(Base):
    # models <- cart <- checkout <- api ;  cart <- report ; util is unused ; tests/test_cart.py imports cart only
    files = {
        "shop/__init__.py": "",
        "shop/models.py": "class Item:\n    pass\n\nclass Coupon:\n    pass\n",
        "shop/cart.py": "from shop.models import Item, Coupon\n\ndef total(items):\n    return [Item()]\n",
        "shop/checkout.py": "from shop.cart import total\n\ndef pay():\n    return total([])\n",
        "shop/api.py": "from shop.checkout import pay\n\ndef handle():\n    return pay()\n",
        "shop/report.py": "from shop import cart\n\ndef daily():\n    return cart.total([])\n",
        "shop/coupons.py": "from shop.models import Coupon\n\ndef apply(c: Coupon):\n    return c\n",
        "shop/util.py": "def helper():\n    return 1\n",
    }

    def test_impact_of_a_file_lists_dependents_by_distance(self):
        out = repo_map.impact(self.root, "shop/models.py")
        self.assertIn("1 hop: shop/cart.py, shop/coupons.py", out)
        self.assertIn("2 hops: shop/checkout.py", out)
        self.assertIn("3 hops: shop/api.py", out)

    def test_impact_of_a_symbol_starts_from_files_that_mention_it(self):
        out = repo_map.impact(self.root, "Item")
        self.assertIn("shop/models.py:1", out)
        self.assertIn("1 hop: shop/cart.py", out)
        self.assertNotIn("shop/coupons.py", out)

    def test_impact_stops_at_depth_and_says_how_many_are_left(self):
        out = repo_map.impact(self.root, "shop/models.py", depth=1)
        self.assertNotIn("shop/checkout.py", out)
        self.assertIn("more beyond 1 hop", out)

    def test_impact_of_an_unused_file_says_nothing_depends_on_it(self):
        self.assertIn("nothing in this repo imports", repo_map.impact(self.root, "shop/util.py"))

    def test_impact_of_unknown_target(self):
        self.assertIn("not a file or public symbol", repo_map.impact(self.root, "Nope"))

    def test_path_shows_each_import_step_with_direction(self):
        out = repo_map.path(self.root, "shop/api.py", "shop/models.py")
        self.assertEqual(out.splitlines()[1:], [
            "shop/api.py",
            "  imports shop/checkout.py",
            "  imports shop/cart.py",
            "  imports shop/models.py",
        ])

    def test_path_goes_against_import_direction_too(self):
        out = repo_map.path(self.root, "shop/report.py", "shop/coupons.py")
        self.assertIn("imported by shop/coupons.py", out)

    def test_path_accepts_symbols(self):
        self.assertIn("shop/checkout.py", repo_map.path(self.root, "handle", "total"))

    def test_no_path(self):
        self.assertIn("no import path", repo_map.path(self.root, "shop/util.py", "shop/models.py"))

    def test_cli_impact_and_path(self):
        run = lambda *a: subprocess.run([sys.executable, str(SCRIPTS / "repo_map.py"), str(self.root), *a],
                                        capture_output=True, text=True)
        r = run("--impact", "shop/cart.py", "--depth", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 hop: shop/checkout.py, shop/report.py", r.stdout)
        r = run("--path", "shop/api.py", "shop/models.py")
        self.assertIn("imports shop/models.py", r.stdout)


def two_groups():
    """Two tightly linked groups of 8 files (a*, b*), joined by one import a1 -> b1, plus a lone file."""
    files = {"lonely.py": "X = 1\n"}
    for g in "ab":
        for i in range(8):
            deps = {f"{g}0", f"{g}{(i + 1) % 8}", f"{g}{(i + 2) % 8}"} - {f"{g}{i}"}
            files[f"{g}/{g}{i}.py"] = "".join(f"import {d}\n" for d in sorted(deps))
    files["a/a1.py"] += "from b import b1\n"
    return files


class ClusterTest(Base):
    files = two_groups()

    def test_hubs_ranks_by_links(self):
        out = repo_map.hubs(self.root, 3)
        first = out.splitlines()[1]
        self.assertTrue(first.startswith("a/a0.py") or first.startswith("b/b0.py"), out)
        self.assertEqual(len(out.splitlines()), 4)

    def test_clusters_split_the_two_groups(self):
        out = repo_map.clusters(self.root)
        blocks = [l for l in out.splitlines() if l.startswith("Cluster ")]
        self.assertEqual(len(blocks), 2, out)
        self.assertIn("a/ (8 files)", out)
        self.assertIn("b/ (8 files)", out)
        self.assertIn("not linked by imports: 1 file", out)

    def test_clusters_are_stable(self):
        self.assertEqual(repo_map.clusters(self.root), repo_map.clusters(self.root))

    def test_mermaid_of_a_cluster(self):
        out = repo_map.mermaid(self.root, "1")
        self.assertTrue(out.startswith("graph LR"))
        self.assertIn("-->", out)
        self.assertNotIn("lonely", out)

    def test_mermaid_of_a_file_shows_its_neighbours(self):
        out = repo_map.mermaid(self.root, "a/a1.py")
        self.assertIn('"a/a1.py"', out)
        self.assertIn('"b/b1.py"', out)


class SmallRepoClusterTest(GraphTest):
    def test_small_repo_is_not_clustered(self):
        self.assertIn("too few", repo_map.clusters(self.root))

    def test_hubs_on_small_repo(self):
        self.assertIn("shop/cart.py", repo_map.hubs(self.root))


class CliTest(Base):
    files = {"a.py": "def f():\n    pass\n"}

    def test_writes_map_file_and_reports_size(self):
        out = self.root / ".nuts" / "repo-map.md"
        r = subprocess.run([sys.executable, str(SCRIPTS / "repo_map.py"), str(self.root)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("def f()", out.read_text(encoding="utf-8"))
        self.assertIn("chars", r.stdout)

    def test_map_does_not_include_itself(self):
        subprocess.run([sys.executable, str(SCRIPTS / "repo_map.py"), str(self.root)], capture_output=True)
        self.assertNotIn(".nuts", repo_map.build_map(self.root))


class BlindSpotTest(unittest.TestCase):
    def repo(self, files, git=False):
        root = make_repo(files)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        if git:
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        return root

    def test_package_below_the_repo_root_is_resolved(self):
        root = self.repo({"backend/app/__init__.py": "", "backend/app/models.py": "class Item: pass\n",
                          "backend/app/api.py": "from app.models import Item\n"})
        self.assertIn("backend/app/api.py", repo_map.impact(root, "backend/app/models.py"))

    def test_tsconfig_path_alias_is_resolved(self):
        root = self.repo({"tsconfig.json": '{ // c\n "compilerOptions": {"paths": {"@/*": ["./src/*"],}}}\n',
                          "src/db.ts": "export function open() {}\n", "src/app.ts": 'import { open } from "@/db"\n'})
        self.assertIn("1 hop: src/app.ts", repo_map.impact(root, "src/db.ts"))

    def test_unconfigured_alias_is_reported_not_denied(self):
        root = self.repo({"src/db.ts": "export function open() {}\n", "src/app.ts": 'import { open } from "@/db"\n'})
        out = repo_map.impact(root, "src/db.ts")
        self.assertIn('src/app.ts ("@/db")', out)
        self.assertNotIn("nothing in this repo imports it", out)

    def test_unresolved_language_says_importers_are_unknown(self):
        root = self.repo({"pkg/db.go": "package pkg\nfunc Open() {}\n",
                          "main.go": 'package main\nimport "x/pkg"\nfunc main() { pkg.Open() }\n'})
        out = repo_map.impact(root, "pkg/db.go")
        self.assertIn("not resolved for .go", out)
        self.assertIn("main.go", out)
        self.assertNotIn("nothing in this repo imports it", out)
        self.assertIn("main.go:3", repo_map.find(root, "Open"))

    def test_non_ascii_names_and_deleted_files_in_a_git_repo(self):
        root = self.repo({"報表.py": "def run(): pass\n", "gone.py": "x = 1\n"}, git=True)
        (root / "gone.py").unlink()
        text = repo_map.build_map(root)
        self.assertIn("## 報表.py", text)
        self.assertNotIn("gone.py", text)


if __name__ == "__main__":
    unittest.main()
