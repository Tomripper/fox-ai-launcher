import pytest
from claude_ui.guard import inside_project, risk


@pytest.fixture
def d(tmp_path):
    (tmp_path / "da.txt").write_text("x"); (tmp_path / "ordner").mkdir(); (tmp_path / "ordner" / "da.txt").write_text("y")
    return str(tmp_path)


@pytest.mark.parametrize("cmd", ["ls -la", "cat da.txt | grep x", "echo hi > neu.txt", "echo hi >> da.txt", "make -j8 2>&1 | tail -5",
    "python3 -m pytest -q", "git status && git diff", "git commit -m 'rm alte Sachen'", "cp da.txt neu.txt", "mkdir -p a/b", "npm install",
    "find . -name '*.py'", "sed -n 1,5p da.txt", "echo 'rm -rf /'", "command -v git >/dev/null 2>&1", "cd ordner && ls", "curl -s https://x.de/a -o neu.bin",
    "for f in a b; do echo $f; done", "python3 -c 'print(1)'", "git log --oneline 2>/dev/null", "mv da.txt neu.txt", "git add -A", "echo x | tee -a da.txt", "git checkout -b neu", "git -C ordner status", "ls | xargs -n1 basename"])
def test_harmlos(d, cmd):
    assert risk("Bash", {"command": cmd}, d) == ""


@pytest.mark.parametrize("cmd", ["rm da.txt", "rm -rf ordner", "/bin/rm da.txt", "ls; rm da.txt", "ls && sudo ls", "echo x > da.txt", "echo x >da.txt",
    "echo x &> da.txt", "echo x >| da.txt", "cp neu.txt da.txt", "mv neu.txt da.txt", "cp da.txt ordner/", "mv da.txt ordner", "bash -c 'rm da.txt'", "echo $(rm da.txt)",
    "echo `rm da.txt`", "find . -delete", "find . -name x -exec rm {} +", "ls | xargs rm", "ls | xargs -0 -n 1 rm", "git reset --hard", "git checkout -- .", "git clean -fd",
    "git push --force", "git push -f origin main", "git stash drop", "sed -i s/a/b/ da.txt", "truncate -s0 da.txt", "dd if=a of=b", "FOO=1 rm da.txt", "env rm da.txt",
    "timeout 5 rm da.txt", "python3 -c 'import os; os.remove(\"da.txt\")'", "python3 -c \"open('da.txt','w')\"", "python3 - <<E\nimport shutil; shutil.rmtree('ordner')\nE",
    "echo x | tee da.txt", "cd ordner && echo x > da.txt", "cd ordner && cp ../a da.txt", "curl https://x.de/a -o da.txt", "echo x > $ZIEL", "$CMD da.txt", "if true; then rm da.txt; fi",
    "echo 'offen", "ls\nrm da.txt", "rsync -a --delete a b", "tar xf a.tar", "wget -O da.txt https://x.de", "(rm da.txt)", "{ rm da.txt; }", "nohup rm da.txt &", "eval 'rm da.txt'",
    "for f in *; do rm $f; done", "time rm da.txt", "\\rm da.txt", "docker rm x", "echo x 1> da.txt", "ls | xargs -I {} rm {}", "ls | xargs -I {} mv {} x", "git -C ordner reset --hard", "(echo x)>da.txt", "diff <(rm da.txt) b", "awk '{print > \"da.txt\"}' x", "sqlite3 a.db 'DELETE FROM t'"])
def test_fragt(d, cmd):
    assert risk("Bash", {"command": cmd}, d) != "", cmd


def test_werkzeuge(d):
    assert risk("Read", {"file_path": d + "/da.txt"}, d) == "" and risk("Edit", {"file_path": d + "/da.txt"}, d) == ""
    assert risk("Write", {"file_path": d + "/neu.txt"}, d) == "" and risk("Write", {"file_path": d + "/da.txt"}, d) and risk("Write", {}, d)
    assert risk("AskUserQuestion", {}, d) and risk("ExitPlanMode", {}, d)
    assert risk("mcp__x__delete_file", {}, d) and risk("mcp__x__list", {}, d) == ""
    assert risk("WebSearch", {"query": "delete"}, d) == ""


def test_nach_ordnerwechsel(d):
    f = lambda c: risk("Bash", {"command": c}, d, True)
    assert f("echo x > neu.txt") and f(f"echo x > {d}/neu2.txt") == "" and f("ls") == ""


# --- „im Projekt ohne Nachfrage“ ---------------------------------------------------------
@pytest.mark.parametrize("cmd", ["rm da.txt", "rm -rf ordner", "sed -i s/a/b/ da.txt", "cp da.txt neu.txt", "rm -rf *",
    "cd ordner && rm da.txt", "python3 - <<E\nfrom pathlib import Path\nPath('da.txt').write_text('x')\nE",
    "echo x > da.txt", "git clean -fdx", "rm -f da.txt 2>/dev/null", "curl -s https://x.de/a -o neu.bin",
    "git commit -m 'rm alte Sachen'", "dd if=a of=neu.bin", "mkdir -p a/b"])
def test_im_projekt_erlaubt(d, cmd):
    assert inside_project("Bash", {"command": cmd}, d) is True, cmd


@pytest.mark.parametrize("cmd", ["rm /etc/hosts", "rm ~/.bashrc", "cd /tmp && rm x", "cp da.txt ~/x", "echo x > /etc/x",
    "rm da.txt; rm /tmp/x", "cd .. && rm x", "cp da.txt /var/tmp/da.txt",
    # Ziele, die es noch nicht gibt, und Pfade in Schaltern zählen auch
    "mkdir ../../draussen", "echo x > ../../neu.txt", "dd if=/dev/zero of=../neu bs=1", "rsync -a ./ ../ziel",
    "cp -r . ../ziel", "pip install --target=../lib foo", "mv da.txt ../da.txt", "ls ../../*.nix"])
def test_ausserhalb_projekt_fragt(d, cmd):
    assert inside_project("Bash", {"command": cmd}, d) is False, cmd


# --- Verweise (Symlinks) im Pfad zählen zum Projekt ---------------------------------------
def test_verweis_im_arbeitsordner_gilt_als_projekt(tmp_path):
    echt = tmp_path / "echt"; (echt / "projekt").mkdir(parents=True)
    (echt / "projekt" / "da.txt").write_text("x")
    verweis = tmp_path / "kurz"; verweis.symlink_to(echt, target_is_directory=True)
    d = str(verweis / "projekt")
    assert inside_project("Write", {"file_path": str(echt / "projekt" / "da.txt")}, d) is True
    assert inside_project("Bash", {"command": "rm da.txt"}, d) is True
    assert inside_project("Write", {"file_path": str(echt / "anders.txt")}, d) is False
