"""Static reading of a data product's inputs from its nextdata/spec.py, and of its classification from EDP_DESIGN.

Nothing is executed. A small evaluator walks the Python syntax tree (`ast`) of the spec and of the modules it
imports from its own nextdata/ folder (layout.py and the like), and follows only what can be known from the text:
literals, f-strings, module constants (also imported ones), dicts, lists and tuples, subscripts, comprehensions,
`for` loops, simple local helper functions (assignments and a return), and environment lookups:
EDP_ENVIRONMENT becomes "{env}", `os.environ.get(KEY, "<default>")` gives its default, other keys come from
nextdata/.nxd-params.json. Every `data_product_input().source(<url>)` whose url cannot be known this way is an
issue (line and reason), never a silent gap.

What the forms are called in github/inputs.csv (`resolved_how`), first match wins:
  literal      the producer's name is written in the source(...) argument itself;
  env_default  the default of an environment lookup (os.environ.get / os.getenv / params().get);
  imported     a constant from another module of the nextdata folder (layout.py UPSTREAM tables);
  helper       a local function called once per upstream;
  constant     a constant of spec.py (including f-strings with {_ENVIRONMENT});
  params       a value of .nxd-params.json.

Privacy: the text is redacted before it is parsed (every `.user(...)` argument and every email address), and
only the producer name, port and input name of each input leave this module.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Callable
from dataclasses import dataclass

ENV = "{env}"
SPEC_PATH = "nextdata/spec.py"
PARAMS_PATH = "nextdata/.nxd-params.json"
DESIGN_RULES_PATH = "nextdata/edp_platform/design_rules.toml"

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_LOGIN = re.compile(r"\bargx-[A-Za-z0-9._-]+", re.IGNORECASE)
# .nxd-params.json keys never read (people): owner and consumer emails, consumer lists, users, admins, developers,
# members (consumer_type, a classification, is read).
_PERSONAL_KEY = re.compile(r"email|owner|user|admin|developer|member|consumers|consumer_list", re.IGNORECASE)
URL = re.compile(r"/data-product/(?:(?:\{env\}|dev|val|prod|demo)/)?(?P<name>[^/#\s]+)#/output/port/(?P<port>[^/#\s?]+)$")

STR_METHODS = {"lower", "upper", "strip", "rstrip", "lstrip", "replace", "removesuffix", "removeprefix", "format", "join", "split", "title"}
DICT_METHODS = {"items", "keys", "values", "get"}
HOW_ORDER = ["env_default", "imported", "helper", "constant", "params"]


def redact(text: str) -> str:
    """Every `.user(...)` argument (balanced parentheses) becomes "<redacted>" (line breaks kept, so line numbers
    stay right) and every email address becomes <email>."""
    out, i = [], 0
    while True:
        j = text.find(".user(", i)
        if j < 0:
            out.append(text[i:])
            break
        k, depth = j + 6, 1
        while k < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[k], 0)
            k += 1
        out.append(text[i:j] + '.user("<redacted>"' + "\n" * text[j:k].count("\n") + ")")
        i = k
    return _EMAIL.sub("<email>", "".join(out))


def scrub(text: str) -> str:
    """For a reason written to the inbox: no email address, no login."""
    return _LOGIN.sub("<login>", _EMAIL.sub("<email>", text))


# ---------------------------------------------------------------------------
# .nxd-params.json: the product's name, string parameters and EDP_DESIGN classification
# ---------------------------------------------------------------------------


@dataclass
class Params:
    values: dict[str, str]  # string parameters other than personal ones (for environment lookups)
    design: dict[str, str]  # EDP_DESIGN, string values only; read through DESIGN_FIELDS / the rules only

    @property
    def dp_name(self) -> str | None:
        return self.values.get("EDP_DP_NAME") or None


def parse_params(text: str | None) -> Params:
    try:
        raw = json.loads(text) if text else {}
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    values = {k: v for k, v in raw.items() if isinstance(v, str) and not _PERSONAL_KEY.search(k)}
    design = raw.get("EDP_DESIGN") if isinstance(raw.get("EDP_DESIGN"), dict) else {}
    return Params(values=values, design={k: v for k, v in design.items() if isinstance(v, str) and not _PERSONAL_KEY.search(k)})


# EDP_DESIGN classification fields and their allowed values -> data control framework term (the platform's
# nextdata/edp_platform/design_rules.toml, 2026-11-22). A repository's own design_rules.toml, when present, wins.
DESIGN_FIELDS: dict[str, dict[str, str]] = {
    "data_product_type": {"Source-aligned": "data_product_type_DPT1_source_aligned", "Aggregated": "data_product_type_DPT2_aggregated", "Consumer-aligned": "data_product_type_DPT3_consumer_aligned"},
    "consumer_type": {"Human": "consumer_type_CT1_human", "Machine": "consumer_type_CT2_machine", "Both": "consumer_type_CT3_both"},
    "confidentiality_level": {"Public": "confidentiality_C1_public", "Internal Use": "confidentiality_C2_internal", "Confidential": "confidentiality_C3_confidential", "Strictly Confidential": "confidentiality_C4_strictly_confidential"},
    "data_quality_integrity_level": {"Unobserved": "data_quality_integrity_DQI1_unobserved", "Incident-driven": "data_quality_integrity_DQI2_incident_driven", "Monitored": "data_quality_integrity_DQI3_monitored", "Diagnosable": "data_quality_integrity_DQI4_diagnosable"},
    "gxp_classification": {"Out of Scope": "gxp_classification_GxP1_out_of_scope", "Indirect": "gxp_classification_GxP2_indirect", "Direct": "gxp_classification_GxP3_direct"},
    "ai_act_tier": {"Minimal": "ai-act_tier_AIA1_minimal", "Limited": "ai-act_tier_AIA2_limited", "High": "ai-act_tier_AIA3_high", "Unacceptable": "ai-act_tier_AIA4_unacceptable"},
}


def design_fields(rules_text: str | None) -> dict[str, dict[str, str]]:
    """Classification fields (target glossary) of a design_rules.toml, else DESIGN_FIELDS."""
    import tomllib

    try:
        raw = tomllib.loads(rules_text) if rules_text else {}
    except tomllib.TOMLDecodeError:
        raw = {}
    out = {}
    for key, spec in (raw.get("fields") or {}).items():
        if isinstance(spec, dict) and spec.get("target") == "glossary" and spec.get("type", "string") == "string" and isinstance(spec.get("options"), dict) and not _PERSONAL_KEY.search(key):
            out[key] = {str(v): str(t) for v, t in spec["options"].items() if t}
    return out or DESIGN_FIELDS


def design_terms(design: dict[str, str], fields: dict[str, dict[str, str]]) -> list[str]:
    """The term id of each classification field set in EDP_DESIGN (values compared without case or outer spaces)."""
    terms = []
    for key, options in fields.items():
        value = (design.get(key) or "").strip().lower()
        hit = next((t for v, t in options.items() if v.strip().lower() == value), None) if value else None
        if hit:
            terms.append(hit)
    return terms


# ---------------------------------------------------------------------------
# The evaluator
# ---------------------------------------------------------------------------


class Unresolved(Exception):
    """The value cannot be known from the text."""


class _Thunk:
    def __init__(self, node, env, index=None):
        self.node, self.env, self.index, self.done, self.val, self.busy = node, env, index, False, None, False


class _Func:
    def __init__(self, node, env):
        self.node, self.env = node, env


class _Lazy:
    """A name imported from a module of the nextdata folder, read only when a source needs it."""

    def __init__(self, module: str, attr: str, importer: "_Module"):
        self.module, self.attr, self.importer = module, attr, importer


class _Marker:
    def __init__(self, name):
        self.name = name


OS, OS_ENVIRON, EDP, PARAMS_FN = _Marker("os"), _Marker("os.environ"), _Marker("edp"), _Marker("params")
_SKIP_MODULES = {"edp_platform", "nxd", "os", "typing", "__future__", "datetime", "json", "re", "pathlib", "string", "dataclasses", "enum", "collections", "functools", "itertools"}


class _Env:
    def __init__(self, parent=None, vars=None, module: "_Module | None" = None):
        self.parent, self.vars = parent, dict(vars or {})
        self.module = module or (parent.module if parent else None)

    def lookup(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return e.vars[name]
            if e.parent is None and e.module is not None:
                for star in e.module.stars:
                    mod = e.module.load(star)
                    if mod is not None and name in mod.env.vars and not name.startswith("_"):
                        return mod.env.vars[name]
            e = e.parent
        raise Unresolved(f"name {name} is not defined in the spec or the modules it imports")


class _Ctx:
    def __init__(self, params: dict[str, str], spec: "_Module"):
        self.params, self.spec, self.hows, self.depth = params, spec, set(), 0


class _Module:
    def __init__(self, path: str, text: str, loader: Callable[[str], "str | None"], cache: dict):
        self.path, self.text, self.loader, self.cache = path, text, loader, cache
        self.tree = ast.parse(text)
        self.stars: list[str] = []
        self.env = _Env(None, {"os": OS, "edp": EDP, "params": PARAMS_FN, "True": True, "False": False, "None": None}, module=self)
        self._build(self.tree.body)

    def load(self, module: str) -> "_Module | None":
        """A module of the nextdata folder by its import name; None when it is not there or does not parse."""
        if module in self.cache:
            return self.cache[module]
        self.cache[module] = None
        text = self.loader(module)
        if text:
            try:
                self.cache[module] = _Module(module, redact(text), self.loader, self.cache)
            except (SyntaxError, ValueError):
                self.cache[module] = None
        return self.cache[module]

    def _build(self, body):
        for st in body:
            if isinstance(st, ast.Assign):
                for t in st.targets:
                    self.bind(t, st.value)
            elif isinstance(st, ast.AnnAssign) and st.value is not None:
                self.bind(st.target, st.value)
            elif isinstance(st, ast.FunctionDef):
                self.env.vars[st.name] = _Func(st, self.env)
            elif isinstance(st, ast.ImportFrom) and st.module and st.level in (0, 1):
                top = st.module.split(".")[0]
                if top == "edp_platform":
                    for a in st.names:
                        if a.name == "edp":
                            self.env.vars[a.asname or "edp"] = EDP
                    continue
                if st.module.startswith("nxd.spec") or st.module == "nxd":
                    for a in st.names:
                        if a.name == "params":
                            self.env.vars[a.asname or "params"] = PARAMS_FN
                    continue
                if top in _SKIP_MODULES:
                    continue
                module = st.module.removeprefix("nextdata.")
                for a in st.names:
                    if a.name == "*":
                        self.stars.append(module)
                    else:
                        self.env.vars[a.asname or a.name] = _Lazy(module, a.name, self)
            elif isinstance(st, ast.Import):
                for a in st.names:
                    if a.name == "os":
                        self.env.vars[a.asname or "os"] = OS
            elif isinstance(st, ast.Try):
                self._build(st.body)

    def bind(self, target, value, env=None):
        env = env or self.env
        if isinstance(target, ast.Name):
            env.vars[target.id] = _Thunk(value, env)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for i, t in enumerate(target.elts):
                if isinstance(t, ast.Name):
                    env.vars[t.id] = _Thunk(value, env, i)


def _force(v, ctx: _Ctx):
    if isinstance(v, _Lazy):
        mod = v.importer.load(v.module)
        if mod is None:
            raise Unresolved(f"{v.attr} comes from {v.module}, which is not a readable module of the nextdata folder")
        if v.attr not in mod.env.vars:
            raise Unresolved(f"{v.module} does not define {v.attr}")
        ctx.hows.add("imported")
        return _force(mod.env.vars[v.attr], ctx)
    if isinstance(v, _Thunk):
        if not v.done:
            if v.busy:
                raise Unresolved("circular definition")
            v.busy = True
            try:
                val = _ev(v.node, v.env, ctx)
                if v.index is not None:
                    val = list(val)[v.index]
                v.val, v.done = val, True
            finally:
                v.busy = False
        ctx.hows.add("imported" if v.env.module is not ctx.spec else "constant")
        return v.val
    return v


def _env_value(key, default_node, env, ctx: _Ctx, has_default: bool):
    if key == "EDP_ENVIRONMENT":
        return ENV
    if has_default:
        ctx.hows.add("env_default")
        return _ev(default_node, env, ctx)
    if key in ctx.params:
        ctx.hows.add("params")
        return ctx.params[key]
    raise Unresolved(f"environment variable {key} has no default and is not in .nxd-params.json")


def _ev(node, env, ctx: _Ctx):
    ctx.depth += 1
    if ctx.depth > 400:
        raise Unresolved("evaluation too deep")
    try:
        return _eval(node, env, ctx)
    finally:
        ctx.depth -= 1


def _eval(node, env, ctx: _Ctx):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value))
            else:
                x = _ev(v.value, env, ctx)
                if not isinstance(x, (str, int, float)):
                    raise Unresolved("an f-string part is not a plain value")
                out.append(str(x))
        return "".join(out)
    if isinstance(node, ast.Name):
        return _force(env.lookup(node.id), ctx)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        vals = []
        for e in node.elts:
            if isinstance(e, ast.Starred):
                vals.extend(_ev(e.value, env, ctx))
            else:
                vals.append(_ev(e, env, ctx))
        return tuple(vals) if isinstance(node, ast.Tuple) else vals
    if isinstance(node, ast.Dict):
        d = {}
        for k, v in zip(node.keys, node.values):
            if k is None:
                d.update(_ev(v, env, ctx))
            else:
                d[_ev(k, env, ctx)] = _ev(v, env, ctx)
        return d
    if isinstance(node, ast.Subscript):
        base = node.value
        if isinstance(base, ast.Attribute) and base.attr == "environ" and isinstance(base.value, ast.Name) and _force(env.lookup(base.value.id), ctx) is OS:
            return _env_value(_ev(node.slice, env, ctx), None, env, ctx, False)
        b, k = _ev(base, env, ctx), _ev(node.slice, env, ctx)
        if not isinstance(b, (str, list, tuple, dict)):
            raise Unresolved("subscript of a value that is not static")
        try:
            return b[k]
        except (KeyError, IndexError, TypeError) as exc:
            raise Unresolved(f"subscript failed: {type(exc).__name__}") from None
    if isinstance(node, ast.Attribute):
        b = _ev(node.value, env, ctx)
        if b is EDP:
            if node.attr == "environment":
                return ENV
            if node.attr == "name":
                return _env_value("EDP_DP_NAME", None, env, ctx, False)
            raise Unresolved(f"edp.{node.attr} is not static")
        if b is OS and node.attr == "environ":
            return OS_ENVIRON
        raise Unresolved(f"attribute .{node.attr} is not static")
    if isinstance(node, ast.BinOp):
        left, right = _ev(node.left, env, ctx), _ev(node.right, env, ctx)
        if isinstance(node.op, ast.Add) and type(left) is type(right) and isinstance(left, (str, list, tuple, int, float)):
            return left + right
        if isinstance(node.op, ast.Mod) and isinstance(left, str):
            return left % right
        raise Unresolved("unsupported operator")
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
        out = []
        for local in _comp_scopes(node.generators, env, ctx):
            if isinstance(node, ast.DictComp):
                out.append((_ev(node.key, local, ctx), _ev(node.value, local, ctx)))
            else:
                out.append(_ev(node.elt, local, ctx))
        return dict(out) if isinstance(node, ast.DictComp) else out
    if isinstance(node, ast.Call):
        return _call(node, env, ctx)
    if isinstance(node, ast.IfExp):
        raise Unresolved("a conditional expression")
    raise Unresolved(f"unsupported expression {type(node).__name__}")


def _iter(value):
    if isinstance(value, (list, tuple, str)):
        return list(value)
    if isinstance(value, dict):
        return list(value)
    raise Unresolved("loop over a value that is not static")


def _comp_scopes(generators, env, ctx):
    scopes = [env]
    for g in generators:
        nxt = []
        for s in scopes:
            for item in _iter(_ev(g.iter, s, ctx)):
                local = _Env(s)
                _bind_value(g.target, item, local)
                if all(_ev(c, local, ctx) for c in g.ifs):
                    nxt.append(local)
        scopes = nxt
    return scopes


def _bind_value(target, value, env):
    if isinstance(target, ast.Name):
        env.vars[target.id] = value
    elif isinstance(target, (ast.Tuple, ast.List)):
        for t, v in zip(target.elts, list(value)):
            _bind_value(t, v, env)
    else:
        raise Unresolved("unsupported loop target")


def _is_params_call(n, env):
    if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)):
        return False
    try:
        return env.lookup(n.func.id) is PARAMS_FN
    except Unresolved:
        return False


def _call(node, env, ctx):
    f = node.func
    if isinstance(f, ast.Attribute):
        base = PARAMS_FN if _is_params_call(f.value, env) else _ev(f.value, env, ctx)
        if (base is OS_ENVIRON and f.attr == "get") or (base is OS and f.attr == "getenv") or (base is PARAMS_FN and f.attr in ("require", "get")):
            if not node.args:
                raise Unresolved("environment lookup without a key")
            key = _ev(node.args[0], env, ctx)
            return _env_value(key, node.args[1] if len(node.args) > 1 else None, env, ctx, len(node.args) > 1)
        if isinstance(base, str) and f.attr in STR_METHODS:
            args = [_ev(a, env, ctx) for a in node.args]
            kw = {k.arg: _ev(k.value, env, ctx) for k in node.keywords if k.arg}
            return getattr(base, f.attr)(*args, **kw)
        if isinstance(base, dict) and f.attr in DICT_METHODS:
            r = getattr(base, f.attr)(*[_ev(a, env, ctx) for a in node.args])
            return r if f.attr == "get" else list(r)
        raise Unresolved(f"call to .{f.attr}() is not static")
    if isinstance(f, ast.Name):
        builtins = {"str": str, "tuple": tuple, "list": list, "sorted": sorted}
        if f.id in builtins and node.args:
            return builtins[f.id](_ev(node.args[0], env, ctx))
        if f.id == "dict":
            d = dict(_ev(node.args[0], env, ctx)) if node.args else {}
            d.update({k.arg: _ev(k.value, env, ctx) for k in node.keywords if k.arg})
            return d
        target = _force(env.lookup(f.id), ctx)
        if target is PARAMS_FN:
            return PARAMS_FN
        if isinstance(target, _Func):
            ctx.hows.add("helper")
            return _run_func(target, node, env, ctx)
        raise Unresolved(f"call to {f.id}() is not static")
    raise Unresolved("unsupported call")


def _bind_args(fdef, callnode, env, ctx, outer):
    a = fdef.args
    names = [x.arg for x in a.posonlyargs + a.args]
    local = _Env(outer)
    defaults = dict(zip(names[len(names) - len(a.defaults):], a.defaults))
    pos = []
    for x in callnode.args:
        if isinstance(x, ast.Starred):
            try:
                pos.extend(_ev(x.value, env, ctx))
            except Unresolved:
                pass  # star-args (models, expectations) are not needed for the source
        else:
            pos.append(_Thunk(x, env))
    for n, v in zip(names, pos):
        local.vars[n] = v
    if a.vararg:
        local.vars[a.vararg.arg] = tuple(pos[len(names):])
    for k in callnode.keywords:
        if k.arg:
            local.vars[k.arg] = _Thunk(k.value, env)
    for n in names:
        if n not in local.vars and n in defaults:
            local.vars[n] = _Thunk(defaults[n], outer)
    for k, d in zip(a.kwonlyargs, a.kw_defaults):
        if k.arg not in local.vars and d is not None:
            local.vars[k.arg] = _Thunk(d, outer)
    return local


def _run_func(fn, callnode, env, ctx):
    local = _bind_args(fn.node, callnode, env, ctx, fn.env)
    for st in fn.node.body:
        if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant):
            continue  # docstring
        if isinstance(st, ast.Assign):
            value = _ev(st.value, local, ctx)
            for t in st.targets:
                _bind_value(t, value, local)
            continue
        if isinstance(st, ast.Return) and st.value is not None:
            return _ev(st.value, local, ctx)
        raise Unresolved(f"function {fn.node.name} has a {type(st).__name__} statement")
    raise Unresolved(f"function {fn.node.name} returns nothing")


# ---------------------------------------------------------------------------
# Scanning a spec
# ---------------------------------------------------------------------------


def _parents(tree):
    p = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            p[c] = n
    return p


def _chain_has(n, fname: str) -> bool:
    """Whether a method chain a().b().c() contains a call to fname."""
    while True:
        if isinstance(n, ast.Call):
            f = n.func
            if (isinstance(f, ast.Name) and f.id == fname) or (isinstance(f, ast.Attribute) and f.attr == fname and isinstance(f.value, ast.Name)):
                return True
            if isinstance(f, ast.Attribute):
                n = f.value
                continue
            return False
        if isinstance(n, ast.Attribute):
            n = n.value
            continue
        return False


def _scopes_at(node, mod: _Module, par, ctx, depth=0) -> list[_Env]:
    """Every environment under which the expression at node is evaluated: the module, each loop iteration, each
    call site of the enclosing function."""
    if depth > 6:
        raise Unresolved("call nesting too deep")
    child, cur = node, par.get(node)
    while cur is not None:
        if isinstance(cur, (ast.For, ast.AsyncFor)) and child in cur.body:
            outs = []
            for s in _scopes_at(cur, mod, par, ctx, depth + 1):
                for item in _iter(_ev(cur.iter, s, ctx)):
                    local = _Env(s)
                    _bind_value(cur.target, item, local)
                    outs.append(local)
            return outs
        if isinstance(cur, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)) and child not in cur.generators:
            outs = []
            for s in _scopes_at(cur, mod, par, ctx, depth + 1):
                outs += _comp_scopes(cur.generators, s, ctx)
            return outs
        if isinstance(cur, ast.Lambda):
            raise Unresolved("the source is inside a lambda")
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sites = [c for c in ast.walk(mod.tree) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == cur.name]
            if not sites:
                raise Unresolved(f"function {cur.name} is never called directly")
            ctx.hows.add("helper")
            outs = []
            for cs in sites:
                for s in _scopes_at(cs, mod, par, ctx, depth + 1):
                    local = _bind_args(cur, cs, s, ctx, mod.env)
                    for st in cur.body:  # local assignments before the source, read lazily
                        if isinstance(st, ast.Assign) and st.lineno < node.lineno:
                            for t in st.targets:
                                mod.bind(t, st.value, local)
                    local.vars["__callsite__"] = (cs, s)
                    outs.append(local)
            return outs
        child, cur = cur, par.get(cur)
    return [mod.env]


def _input_name(node, par, env, ctx):
    """The first argument of the enclosing .input(NAME, ...) call, if any."""
    child, cur = node, par.get(node)
    while cur is not None and not isinstance(cur, (ast.FunctionDef, ast.Module)):
        if isinstance(cur, ast.Call) and isinstance(cur.func, ast.Attribute) and cur.func.attr == "input" and cur.args and child in cur.args[1:]:
            try:
                value = _ev(cur.args[0], env, ctx)
                return value if isinstance(value, str) else None
            except Unresolved:
                return None
        child, cur = cur, par.get(cur)
    site = env.vars.get("__callsite__") if isinstance(env, _Env) else None
    if site is not None:
        return _input_name(site[0], par, site[1], ctx)
    return None


@dataclass
class SpecInput:
    line: int
    producer: str  # the producer's data product name, e.g. dp-ops-crm
    port: str
    input_name: str | None
    how: str  # literal | env_default | imported | helper | constant | params


@dataclass
class SpecIssue:
    line: int | None
    reason: str


def scan_spec(text: str, loader: Callable[[str], "str | None"] = lambda m: None, params: dict[str, str] | None = None) -> tuple[list[SpecInput], list[SpecIssue]]:
    """The inputs a spec declares with data_product_input().source(...), and the sources that cannot be known.

    loader(module) returns the text of a module of the nextdata folder (`layout`, `transform.layout`) or None.
    """
    params = params or {}
    text = redact(text)
    try:
        mod = _Module("spec", text, loader, {})
    except (SyntaxError, ValueError) as exc:
        return [], [SpecIssue(getattr(exc, "lineno", None), f"spec.py does not parse ({type(exc).__name__})")]
    par = _parents(mod.tree)
    inputs: list[SpecInput] = []
    issues: list[SpecIssue] = []
    seen: set[tuple] = set()
    for n in ast.walk(mod.tree):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "source" and _chain_has(n.func.value, "data_product_input")):
            continue
        if not n.args:
            issues.append(SpecIssue(n.lineno, "data_product_input().source() has no argument"))
            continue
        src = n.args[0]
        ctx = _Ctx(params, mod)
        try:
            scopes = _scopes_at(n, mod, par, ctx)
        except Unresolved as exc:
            issues.append(SpecIssue(n.lineno, str(exc)))
            continue
        except RecursionError:
            issues.append(SpecIssue(n.lineno, "too deeply nested to follow"))
            continue
        for s in scopes:
            c2 = _Ctx(params, mod)
            c2.hows |= ctx.hows
            try:
                val = _ev(src, s, c2)
            except Unresolved as exc:
                issues.append(SpecIssue(n.lineno, str(exc)))
                continue
            except (RecursionError, TypeError, ValueError, AttributeError) as exc:
                issues.append(SpecIssue(n.lineno, f"cannot follow the value ({type(exc).__name__})"))
                continue
            if not isinstance(val, str):
                issues.append(SpecIssue(n.lineno, "the source is not a string"))
                continue
            m = URL.search(val)
            if not m:
                issues.append(SpecIssue(n.lineno, f"the source does not have the form /data-product/<name>#/output/port/<port>: {val[:120]}"))
                continue
            name, port = m.group("name"), m.group("port")
            if re.search(r"[<>{}@]", name + port):
                issues.append(SpecIssue(n.lineno, f"placeholder in the source: {val[:120]}"))
                continue
            segment = ast.get_source_segment(text, src) or ""
            how = "literal" if name in segment else next((h for h in HOW_ORDER if h in c2.hows), "constant")
            iname = _input_name(n, par, s, c2)
            key = (name, port, iname)
            if key in seen:
                continue
            seen.add(key)
            inputs.append(SpecInput(line=n.lineno, producer=name, port=port, input_name=iname, how=how))
    issues = [SpecIssue(i.line, scrub(i.reason)) for i in issues]
    return inputs, list({(i.line, i.reason): i for i in issues}.values())


def literal_name(text: str | None) -> str | None:
    """data_product(name="...") written as a literal, for a repository without .nxd-params.json."""
    m = re.search(r"data_product\(\s*name\s*=\s*[\"']([^\"']+)[\"']", text or "")
    return m.group(1) if m else None
