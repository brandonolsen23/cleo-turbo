"""Static lineage extractor for Cleo Turbo.
Reads the repo and emits a lineage graph: page -> endpoint -> SQL -> table.column."""
import ast, glob, json, os, re
ROOT = "/sessions/wonderful-charming-cray/mnt/cleo-turbo"

# ---------------- tables (schema.py + migrations) ----------------
def cols_from_body(body):
    out, depth, cur = [], 0, ""
    for ch in body:
        if ch == '(': depth += 1
        if ch == ')': depth -= 1
        if ch == ',' and depth == 0: out.append(cur); cur = ""
        else: cur += ch
    out.append(cur)
    res = []
    for c in out:
        c = c.strip().split('--')[0].strip()
        if not c: continue
        first = c.split()[0].strip('"`[]')
        if first.upper() in ("PRIMARY","FOREIGN","UNIQUE","CHECK","CONSTRAINT"): continue
        if not re.match(r'^[A-Za-z_]\w*$', first): continue
        res.append(first)
    return res

def parse_tables():
    tables, origin = {}, {}
    files = [("cleo/database/schema.py","schema")] + \
            [(p.replace(ROOT+"/",""),"migration") for p in sorted(glob.glob(f"{ROOT}/cleo/database/migrations/*.py"))]
    for rel, kind in files:
        try: src = open(f"{ROOT}/{rel}", errors="ignore").read()
        except OSError: continue
        for m in re.finditer(r'CREATE TABLE(?:\s+IF NOT EXISTS)?\s+(\w+)\s*\((.*?)\n\s*\)', src, re.S|re.I):
            name, cols = m.group(1), cols_from_body(m.group(2))
            if name.lower() in ("for","if","select","as") or not cols: continue
            if name not in tables or len(cols) > len(tables[name]):
                tables[name] = cols; origin[name] = (rel, kind)
    return tables, origin

# ---------------- endpoints ----------------
SQLKW = re.compile(r'\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|FROM|JOIN)\b', re.I)
def strings_in(node):
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str): out.append(n.value)
        elif isinstance(n, ast.JoinedStr):
            out.append("".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value,str) else " {?} " for v in n.values))
    return out

def sql_facts(blob, tables):
    tbl, alias = set(), {}
    for m in re.finditer(r'\b(?:FROM|JOIN|INTO|UPDATE)\s+([A-Za-z_]\w*)(?:\s+(?:AS\s+)?([A-Za-z_]\w*))?', blob, re.I):
        t, a = m.group(1), m.group(2)
        if t not in tables: continue
        tbl.add(t); alias.setdefault(t, t)
        if a and a.upper() not in ("ON","WHERE","LEFT","INNER","OUTER","JOIN","GROUP","ORDER","LIMIT","SET","AS","USING","VALUES"):
            alias[a] = t
    cols = set()
    for m in re.finditer(r'\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b', blob):
        t = alias.get(m.group(1))
        if t and m.group(2) in tables.get(t, []): cols.add(f"{t}.{m.group(2)}")
    star = bool(re.search(r'SELECT\s+(?:DISTINCT\s+)?\*', blob, re.I))
    for t in tbl:
        for c in tables[t]:
            if star or re.search(r'(?<![\w.])'+re.escape(c)+r'(?![\w.])', blob): cols.add(f"{t}.{c}")
    return sorted(tbl), sorted(cols), star

def parse_prefixes():
    src = open(f"{ROOT}/cleo/web/app.py").read()
    imp = {}
    for m in re.finditer(r'from\s+\.routes(?:\.(\w+))?\s+import\s+([^\n]+)', src):
        mod, names = m.group(1), m.group(2)
        for part in names.split(','):
            part = part.strip().rstrip(')')
            if ' as ' in part:
                a, b = [x.strip() for x in part.split(' as ')]
                imp[b] = mod or a
            elif part: imp[part] = mod or part
    pref = {}
    for m in re.finditer(r'include_router\(\s*(\w+)\s*,\s*prefix\s*=\s*"([^"]*)"', src):
        mod = imp.get(m.group(1))
        if mod: pref[mod] = m.group(2)
        else: pref[m.group(1).replace("_router","")] = m.group(2)
    return pref

def parse_endpoints(tables, pref):
    eps = []
    for fn in sorted(os.listdir(f"{ROOT}/cleo/web/routes")):
        if not fn.endswith(".py") or fn == "__init__.py": continue
        mod = fn[:-3]
        try: tree = ast.parse(open(f"{ROOT}/cleo/web/routes/{fn}").read())
        except SyntaxError: continue
        for node in ast.walk(tree):
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)): continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call): continue
                f = dec.func
                if not (isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name) and f.value.id=="router"): continue
                sub = dec.args[0].value if dec.args and isinstance(dec.args[0],ast.Constant) else ""
                blob = "\n".join(s for s in strings_in(node) if SQLKW.search(s))
                t,c,star = sql_facts(blob, tables)
                eps.append({"id":f"{mod}.{node.name}","module":mod,"func":node.name,
                    "method":f.attr.upper(),"path":(pref.get(mod,"/api/"+mod)+sub) or "/",
                    "params":[a.arg for a in node.args.args if a.arg not in ("db","user")],
                    "tables":t,"columns":c,"select_star":star,"line":node.lineno,
                    "doc":(ast.get_docstring(node) or "").split("\n")[0],"has_sql":bool(blob.strip())})
    return eps

# ---------------- frontend ----------------
def norm(p):
    p = p.split('?')[0].split('`')[0]
    p = re.sub(r'\$\{[^}]*\}', '{}', p)
    p = re.sub(r'\{[^}]*\}', '{}', p)
    return re.sub(r'/+$','', p) or '/'

def parse_types():
    src = open(f"{ROOT}/frontend/src/types/index.ts").read()
    out = {}
    for m in re.finditer(r'export\s+interface\s+(\w+)[^{]*\{(.*?)\n\}', src, re.S):
        fields = re.findall(r'^\s*(\w+)\??\s*:', m.group(2), re.M)
        out[m.group(1)] = fields
    return out

CALL_RE = re.compile(r'\b(fetchApi|postApi|mutateApi)\s*(?:<\s*([^>]+?)\s*>)?\s*\(\s*[`"\']([^`"\']+)')

def scan_modules():
    """Every .tsx/.ts under src that calls the API, plus its local imports."""
    mods = {}
    for p in glob.glob(f"{ROOT}/frontend/src/**/*.ts*", recursive=True):
        rel = p.replace(ROOT+"/frontend/src/","")
        if rel.startswith("types/"): continue
        try: src = open(p, errors="ignore").read()
        except OSError: continue
        calls = [{"fn":m.group(1),"type":(m.group(2) or "").strip(),"path":norm("/api"+m.group(3))}
                 for m in CALL_RE.finditer(src)]
        imports = []
        for m in re.finditer(r'import\s+(?:[\w{},*\s]+?)\s*from\s*[\'"](\.[^\'"]+)[\'"]', src):
            base = os.path.normpath(os.path.join(os.path.dirname(rel), m.group(1)))
            imports.append(base)
        mods[os.path.splitext(rel)[0]] = {"file":rel,"calls":calls,"imports":imports,
                                          "lines":src.count("\n")+1}
    return mods

def parse_pages(types):
    pages = []
    for p in sorted(glob.glob(f"{ROOT}/frontend/src/pages/*.tsx")):
        name = os.path.basename(p)[:-4]
        src = open(p, errors="ignore").read()
        calls = []
        for m in re.finditer(r'\b(fetchApi|postApi|mutateApi)\s*(?:<\s*([^>]+?)\s*>)?\s*\(\s*[`"\']([^`"\']+)', src):
            calls.append({"fn":m.group(1),"type":(m.group(2) or "").strip(),"path":norm("/api"+m.group(3))})
        # which typed object fields the page reads
        refs = {}
        for m in re.finditer(r'useState<\s*([\w<>\[\]|\s]+?)\s*(?:\|\s*null)?\s*>\s*\(', src):
            pass
        for var, fld in re.findall(r'\b(\w+)\.(\w+)\b', src):
            refs.setdefault(var, set()).add(fld)
        pages.append({"page":name,"file":f"frontend/src/pages/{name}.tsx",
                      "lines":src.count("\n")+1,"calls":calls,
                      "refs":{k:sorted(v) for k,v in refs.items()}})
    return pages

tables, origin = parse_tables()
pref = parse_prefixes()
eps = parse_endpoints(tables, pref)
types = parse_types()
pages = parse_pages(types)
mods = scan_modules()

# resolve page -> (own + transitively imported) API calls
def reachable(start, seen=None):
    seen = seen or set()
    if start in seen or start not in mods: return seen
    seen.add(start)
    for imp in mods[start]["imports"]: reachable(imp, seen)
    return seen
for pg in pages:
    key = "pages/" + pg["page"]
    chain = reachable(key)
    via = []
    for m in sorted(chain):
        if m == key: continue
        for c in mods[m]["calls"]:
            via.append({**c, "via": mods[m]["file"]})
    pg["indirect_calls"] = via

# join pages -> endpoints
epath = {}
for e in eps: epath.setdefault(norm(e["path"]), []).append(e["id"])
linked = unlinked = 0
for pg in pages:
    for c in pg["calls"] + pg.get("indirect_calls", []):
        c["endpoints"] = epath.get(c["path"], [])
        if c["endpoints"]: linked += 1
        else: unlinked += 1

json.dump({"tables":tables,"table_origin":origin,"endpoints":eps,"types":types,"pages":pages,"modules":mods},
          open("/tmp/lin/graph.json","w"), indent=1)
print(f"tables              {len(tables)}   (schema {sum(1 for v in origin.values() if v[1]=='schema')}, migrations {sum(1 for v in origin.values() if v[1]=='migration')})")
print(f"columns             {sum(len(v) for v in tables.values())}")
print(f"endpoints           {len(eps)}")
print(f"  tables resolved   {sum(1 for e in eps if e['tables'])}")
print(f"  SQL but no table  {sum(1 for e in eps if e['has_sql'] and not e['tables'])}")
print(f"  no SQL at all     {sum(1 for e in eps if not e['has_sql'])}")
print(f"TS interfaces       {len(types)}")
print(f"pages               {len(pages)}")
print(f"  API call sites    {linked+unlinked}  (matched {linked}, unmatched {unlinked})")
print(f"  direct            {sum(len(p['calls']) for p in pages)}")
print(f"  via components    {sum(len(p.get('indirect_calls',[])) for p in pages)}")
reached = {e for p in pages for c in p['calls']+p.get('indirect_calls',[]) for e in c['endpoints']}
print(f"endpoints reached from a page : {len(reached)} of {len(eps)}")
print(f"endpoints NEVER called by UI  : {len(eps)-len(reached)}")
