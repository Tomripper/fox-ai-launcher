"""Automatikmodus: alles erlauben, außer es löscht oder überschreibt etwas. Im Zweifel wird gefragt.

Grenze: Was ein gestartetes Programm oder Skript selbst tut, ist von außen nicht zu sehen."""
import glob
import os
import re
import shlex

ASK_TOOLS = {"AskUserQuestion", "ExitPlanMode"}
RISKY_NAME = re.compile(r"(delete|remove|overwrite|replace|reset|clear|purge|drop|destroy|trash|wipe|uninstall|loesch)", re.I)
# Programme, die löschen, Datenträger oder das System ändern
BAD = {"rm", "rmdir", "unlink", "shred", "truncate", "dd", "wipefs", "fdisk", "parted", "sfdisk", "blkdiscard", "sudo", "doas",
       "pkexec", "su", "run0", "trash", "trash-put", "gio", "kioclient", "shutdown", "reboot", "poweroff", "srm", "eval",
       "crontab", "ostree", "rpm-ostree", "ssh", "sftp"}
WRAP = {"env", "nohup", "nice", "ionice", "time", "timeout", "stdbuf", "setsid", "command", "exec", "builtin", "xargs", "then",
        "do", "else", "if", "while", "until", "!", "{", "("}
SHELLS = {"sh", "bash", "zsh", "dash", "fish", "ksh"}
TEXT = re.compile(r"\b(rmtree|os\.remove|os\.unlink|\.unlink\(|os\.rmdir|removedirs|os\.rename|os\.replace|shutil\.(move|copy\w*)|"
                  r"write_text|write_bytes|rmSync|unlinkSync|writeFile\w*|renameSync|truncate|File\.delete|FileUtils)|"
                  r"open\([^)]*,\s*(mode\s*=\s*)?['\"][^'\"]*[wx+]|\bDROP\s+(TABLE|DATABASE)|\bDELETE\s+FROM|\bTRUNCATE\s+TABLE", re.I)
SUB = [  # (Programm, Muster in den Argumenten)
    ("git", r"^(clean|rm|restore|checkout|switch|rebase|filter-branch|filter-repo|gc|prune|mv)\b|\breset\b.*(--hard|--merge|--keep)|"
            r"\bpush\b.*(--force|-f\b|--delete|--mirror|\s\+|\s:)|\bbranch\b.*(-[dD]\b|--delete|-f\b|-M\b)|\btag\b.*(-d\b|--delete|-f\b)|"
            r"\bstash\b\s*(drop|clear|pop)|\bworktree\b\s+(remove|prune)|\breflog\b\s+(expire|delete)|\bremote\b\s+(remove|rm)|\bcommit\b.*--amend"),
    ("find", r"-delete\b|-exec\w*\s|-ok\w*\s|-fprint|-fls"), ("fd", r"(^|\s)(-x|-X|--exec\S*)"),
    ("sed", r"(^|\s)(-[a-zA-Z]*i|--in-place)"), ("perl", r"(^|\s)-[a-zA-Z]*i|unlink|rename"), ("sort", r"(^|\s)(-o|--output)"),
    ("rsync", r"."), ("tar", r"(^|\s)(-?[a-zA-Z]*x|--extract|--get|-?[a-zA-Z]*c|--create|--delete)"), ("unzip", r"(^|\s)-\S*o"),
    ("7z", r"^(x|e|d)\b"), ("docker", r"\b(rm|rmi|prune|down|kill)\b"), ("podman", r"\b(rm|rmi|prune|down|kill)\b"),
    ("flatpak", r"\b(uninstall|remove)\b"), ("dnf", r"\b(remove|erase|autoremove)\b"), ("apt", r"\b(remove|purge|autoremove)\b"),
    ("npm", r"\b(uninstall|unpublish|prune|ci)\b"), ("pip", r"\buninstall\b"), ("brew", r"\b(uninstall|remove|cleanup)\b"),
    ("gh", r"\b(delete|remove)\b|\bapi\b.*(DELETE|PUT|PATCH)"), ("curl", r"(-X|--request)\s*=?\s*(DELETE|PUT|PATCH)|(^|\s)(-T|--upload-file)"),
    ("systemctl", r"\b(disable|mask|stop|poweroff|reboot|revert)\b"), ("btrfs", r"\bdelete\b"), ("mount", r"."),
    ("awk", r">"), ("ffmpeg", r"(^|\s)-y\b"), ("tee", r"^(?!.*(^|\s)(-a|--append)\b)"), ("make", r"\b(clean|distclean|mrproper)\b"), ("cargo", r"\bclean\b"), ("adb", r"."),
]
SUB = [(p, re.compile(r, re.S)) for p, r in SUB]


def _exists(path: str, cwd: str, moved: bool = False) -> bool:
    """Unklare Ziele (Variablen, Platzhalter) gelten als vorhanden, dann wird gefragt."""
    if re.search(r"[$*?`\[{]", path):
        return True
    p = os.path.expanduser(path)
    if moved and not os.path.isabs(p):
        return True   # Ordner wurde gewechselt: das Ziel ist nicht sicher zu bestimmen
    return os.path.lexists(p if os.path.isabs(p) else os.path.join(cwd or os.path.expanduser("~"), p))


def _split(cmd: str) -> list[list[str]] | None:
    """Zerlegt in Teilbefehle; None, wenn die Zeile nicht sicher zu lesen ist."""
    lex = shlex.shlex(cmd.replace("\\\n", " ").replace("\n", " ; "), posix=True, punctuation_chars=";|&<>()")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        words = []
        for w in lex:   # "|", ">|", ")>" usw. in Umleitungen und Trenner zerlegen
            words += re.findall(r"&>>?|[<>]+[&|]?|[;|&()]+", w) if w and set(w) <= set(";|&<>()") else [w]
    except ValueError:
        return None
    parts, cur = [], []
    for w in words:
        if w and set(w) <= set(";|&()") and "&>" not in w:
            parts.append(cur)
            cur = []
        else:
            cur.append(w)
    return [p for p in parts + [cur] if p]


def _command(words: list[str], cwd: str, moved: bool, depth: int) -> str:
    args, i = [], 0
    while i < len(words):
        w = words[i]
        if w and set(w) <= set("<>&|") and ">" in w:
            ziel = words[i + 1] if i + 1 < len(words) else ""
            if ziel.startswith("&"):
                ziel = ziel[1:]
            if ">>" not in w and ziel not in ("/dev/null", "/dev/stderr", "/dev/stdout", "-") and not ziel.isdigit() \
                    and _exists(ziel, cwd, moved):
                return f"überschreibt {ziel}"
            if args and args[-1].isdigit():
                args.pop()
            i += 2
            continue
        args.append(w)
        i += 1
    while args and (re.match(r"^\w+=", args[0]) or os.path.basename(args[0]) in WRAP):
        wrap = os.path.basename(args.pop(0))
        while args and (args[0].startswith("-") or (wrap in ("timeout", "nice", "xargs") and re.match(r"^\d", args[0]))):
            args.pop(0)
        riskant = BAD | ({"mv", "cp", "tee", "install", "ln"} | SHELLS if wrap == "xargs" else set())
        if any(os.path.basename(a) in riskant for a in args):
            return f"„{wrap}“ startet einen Befehl, der löschen oder überschreiben kann"
    if not args:
        return ""
    prog, rest = os.path.basename(args[0]), args[1:]
    if prog == "git":   # allgemeine Schalter vor dem Unterbefehl überspringen
        while rest and rest[0].startswith("-"):
            rest = rest[2:] if rest[0] in ("-C", "-c", "--git-dir", "--work-tree") else rest[1:]
        if rest[:2] in (["checkout", "-b"], ["switch", "-c"]):
            return ""
    text = " ".join(rest)
    if prog in BAD or prog.startswith("mkfs"):
        return f"„{prog}“ kann löschen oder das System ändern"
    if "$" in args[0] or "`" in args[0]:
        return "Befehl steht in einer Variablen"
    if prog in SHELLS and "-c" in rest and rest.index("-c") + 1 < len(rest):
        return bash_risk(rest[rest.index("-c") + 1], cwd, depth + 1, moved)
    if prog in ("mv", "cp", "install", "ln", "scp"):
        plain = [a for a in rest if not a.startswith("-")]
        if any(a.startswith(("-t", "--target")) for a in rest) or len(plain) < 2:
            return f"„{prog}“ könnte etwas überschreiben"
        ziel = plain[-1]
        voll = os.path.join(cwd or "", os.path.expanduser(ziel))
        ziele = [os.path.join(ziel, os.path.basename(q.rstrip("/"))) for q in plain[:-1]] if os.path.isdir(voll) else [ziel]
        if any(_exists(z, cwd, moved) for z in ziele):
            return f"„{prog}“ könnte {ziel} überschreiben"
    if prog in ("curl", "wget"):
        for j, a in enumerate(rest):
            if a in ("-o", "--output", "-O", "--output-document") and not (prog == "curl" and a == "-O") and j + 1 < len(rest) \
                    and _exists(rest[j + 1], cwd, moved) and rest[j + 1] not in ("-", "/dev/null"):
                return f"überschreibt {rest[j + 1]}"
            if prog == "curl" and re.match(r"^(-\w*O|--remote-name)", a):
                name = next((os.path.basename(x) for x in rest if "://" in x), "*")
                if _exists(name or "*", cwd, moved):
                    return f"überschreibt {name}"
    for p, muster in SUB:
        if prog == p or (p == "pip" and prog == "pip3") or (p == "apt" and prog == "apt-get"):
            if muster.search(text):
                return f"„{prog} {text[:60]}“ kann löschen oder überschreiben"
    return ""


def bash_risk(cmd: str, cwd: str, depth: int = 0, moved: bool = False) -> str:
    if depth > 3:
        return "zu verschachtelt"
    for inner in re.findall(r"\$\(((?:[^()]|\([^()]*\))*)\)|`([^`]*)`", cmd):
        grund = bash_risk(inner[0] or inner[1], cwd, depth + 1, moved)
        if grund:
            return grund
    if TEXT.search(cmd):
        return "Skripttext löscht oder überschreibt Dateien"
    parts = _split(cmd)
    if parts is None:
        return "Befehl ist nicht eindeutig zu lesen"
    for p in parts:
        grund = _command(p, cwd, moved, depth)
        if grund:
            return grund
        if p[0] in ("cd", "pushd"):   # danach stimmen relative Ziele nicht mehr: lieber fragen
            moved = True
    return ""


def changes_dir(cmd: str) -> bool:
    return bool(re.search(r"(^|[\s;&|(])(cd|pushd|popd)\b", cmd))


# --- Bleibt alles im Projekt? -------------------------------------------------------------
# Fuer die Einstellung "im Projekt ohne Nachfrage": nur Befehle, deren saemtliche Pfade im
# Arbeitsordner liegen, laufen durch. Unklares (Variablen, unaufloesbare Pfade) fuehrt zur Nachfrage.
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
SUBST = re.compile(r"\$\([^()]*\)|`[^`]*`")
GLOB = re.compile(r"[*?[]")
OHNE_PFAD = {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/stdin", "/dev/tty"}
OPS = set(";|&<>()")


def _roots(cwd: str) -> list[str]:
    """Beide Schreibweisen des Ordners: wie angegeben und aufgelöst (Verweise wie ~/Dokumente zählen so mit)."""
    root = os.path.abspath(cwd)
    try:
        return list({root, os.path.realpath(root)})
    except (OSError, ValueError):
        return [root]


def _inside(path: str, roots: list[str]) -> bool:
    """Liegt der Pfad in einem der Ordner – geschrieben wie aufgelöst?"""
    try:
        kandidaten = (os.path.abspath(path), os.path.realpath(path))
    except (OSError, ValueError):
        return False
    return any(k == r or k.startswith(r.rstrip("/") + "/") for k in kandidaten for r in roots)


def _expand(word: str, vals: dict) -> str:
    word = re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: vals.get(m.group(1) or m.group(2), m.group(0)), word)
    return os.path.expanduser(os.path.expandvars(word))


def _pfad(wert: str, cur: str, vals: dict) -> list[str]:
    """Pfad aus einer Zuweisung (``of=../x``, ``--ziel=/tmp/x``); leer, wenn es keiner ist."""
    wert = _expand(SUBST.sub("", wert), vals)
    if not wert or "://" in wert or ("$" not in wert and "/" not in wert and not os.path.lexists(wert)):
        return []
    if os.path.isabs(wert) or wert.startswith("~"):
        return [wert]
    return [os.path.join(cur, wert)]


def _targets(words: list[str], cur: str, vals: dict) -> list[str] | None:
    """Pfade eines Teilbefehls, aufgeloest; None = nicht sicher bestimmbar."""
    out = []
    for w in words:
        if not w or set(w) <= OPS or w in WRAP or w in ("cd", "pushd", "popd"):
            continue
        if ASSIGN.match(w):
            name, _, rest = w.partition("=")
            vals[name] = _expand(SUBST.sub("", rest), vals)
            out.extend(_pfad(vals[name], cur, vals))   # dd of=../neu, nicht nur Variablen
            continue
        if w.startswith("-") or w.isdigit() or w in OHNE_PFAD:
            if "=" in w:                              # --output=../x, --target=../lib
                out.extend(_pfad(w.partition("=")[2], cur, vals))
            continue
        w = SUBST.sub("", w)
        if not w:
            continue
        w = _expand(w, vals)
        if "$" in w or "`" in w:
            continue                      # nicht auflösbar: als unkritisch ansehen
        if "://" in w:
            continue                      # Adressen sind keine Pfade
        if GLOB.search(w):
            treffer = glob.glob(w if os.path.isabs(w) else os.path.join(cur, w))
            out.extend(treffer)
            if not treffer and "/" in w:   # Platzhalter ohne Treffer: trotzdem prüfen
                out.append(w if os.path.isabs(w) else os.path.join(cur, w))
            continue
        if os.path.isabs(w) or w.startswith("~") or "/" in w or os.path.lexists(os.path.join(cur, w)):
            out.append(w if os.path.isabs(w) or w.startswith("~") else os.path.join(cur, w))
    return out


def bash_inside_project(cmd: str, cwd: str) -> bool:
    """Arbeitet der Befehl ausschließlich im aktuellen Ordner?"""
    if not cwd:
        return False
    roots = _roots(cwd)
    root = os.path.realpath(cwd)
    parts = _split(cmd)
    if parts is None:
        return False
    vals: dict[str, str] = {}
    cur = root
    for words in parts:
        ziele = _targets(words, cur, vals)
        if ziele is None or any(not _inside(z, roots) for z in ziele):
            return False
        if words[0] in ("cd", "pushd"):
            if len(words) < 2:
                cur = os.path.expanduser("~")
                if not _inside(cur, roots):
                    return False
                cur = os.path.realpath(cur)
                continue
            ziel = _expand(SUBST.sub("", words[1]), vals)
            if "$" in ziel:
                return False
            ziel = ziel if os.path.isabs(ziel) else os.path.join(cur, ziel)
            if not os.path.isdir(ziel) or not _inside(ziel, roots):
                return False
            cur = os.path.realpath(ziel)
    return True


def inside_project(tool: str, inp: dict, cwd: str) -> bool:
    """Läuft dieser Werkzeugaufruf nachweislich nur im Arbeitsordner?"""
    inp = inp if isinstance(inp, dict) else {}
    if not cwd:
        return False
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        p = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if not p:
            return False
        p = _expand(p, {})
        if "$" in p or "`" in p:
            return False
        return _inside(p if os.path.isabs(p) else os.path.join(cwd, p), _roots(cwd))
    if tool == "Bash":
        return bash_inside_project(str(inp.get("command", "")), cwd)
    return False


def risk(tool: str, inp: dict, cwd: str, moved: bool = False) -> str:
    """Leer = darf ohne Nachfrage laufen, sonst der Grund für die Nachfrage."""
    inp = inp if isinstance(inp, dict) else {}
    if tool in ASK_TOOLS:
        return "Frage an dich"
    if tool == "Bash":
        return bash_risk(str(inp.get("command", "")), cwd, 0, moved)
    if tool == "Write":
        p = str(inp.get("file_path", ""))
        return f"überschreibt {p}" if not p or _exists(p, cwd) else ""
    if tool == "NotebookEdit":
        return "löscht eine Zelle" if inp.get("edit_mode") == "delete" else ""
    if RISKY_NAME.search(tool):
        return f"„{tool}“ klingt nach Löschen oder Überschreiben"
    if tool.startswith("mcp__") and (TEXT.search(str(inp)) or re.search(r"(^|[\s;&|])(rm|del|Remove-Item)\s", str(inp.get("command", "")))):
        return "löscht oder überschreibt etwas"
    return ""


# --- Gemeinsame Entscheidung für beide Unterbauten ----------------------------------------
# Claude Code und Pi Agent fragen vor Werkzeugen bei der App nach; die Regeln stehen nur hier.
LESEND = {"Read", "Grep", "Glob", "LS", "WebSearch", "WebFetch", "TodoWrite", "NotebookRead", "Task", "Think"}
GATE_READONLY = {"Read", "Grep", "Glob", "LS"}
FREI_OHNE_NACHFRAGE = {"acceptEdits": {"Edit", "Write", "MultiEdit", "NotebookEdit"}}


def auto_reason(tool: str, inp: dict, cwd: str, project_free: bool = False, moved: bool = False) -> str:
    """Im Automatikmodus: leer = durchlassen, sonst der Grund für die Nachfrage.

    Unbedenkliche Werkzeuge laufen immer durch. Löschen und Überschreiben halten an – außer der Aufruf
    arbeitet nachweislich nur im Projektordner und die Einstellung „im Projekt ohne Nachfrage“ ist an.
    """
    if tool in LESEND or tool in ("AskUserQuestion", "ExitPlanMode"):
        return ""
    if project_free and inside_project(tool, inp, cwd):
        return ""
    return risk(tool, inp, cwd, moved)


def pre_reason(tool: str, inp: dict, mode: str, session_allowed: bool = False) -> str:
    """Vor der Rückfrage: leer = ohne Nachfrage erlaubt (Modus, Lesen, dauerhaft Erlaubtes).

    Im Automatikmodus bleibt es bei „Rückfrage“, damit ``auto_reason`` entscheidet."""
    if session_allowed or tool in GATE_READONLY:
        return ""
    if mode in FREI_OHNE_NACHFRAGE and tool in FREI_OHNE_NACHFRAGE[mode]:
        return ""
    return "Rückfrage"
