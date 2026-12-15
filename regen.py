"""Rewrite the README scenario table and Results block from program output.

# prevents: README numbers drifting from what evaluate.py and verify.py print
Run: /usr/bin/python3 -I regen.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(script, *args):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, script)] + list(args),
                       capture_output=True, text=True, cwd=HERE, timeout=600)
    if p.returncode != 0:
        sys.stderr.write(p.stdout + p.stderr)
        raise SystemExit("regen: %s exited %d" % (script, p.returncode))
    return p.stdout.rstrip("\n")


def main():
    path = os.path.join(HERE, "README.md")
    text = open(path).read()
    table = run("evaluate.py", "--table")
    lines = text.split("\n")
    i = lines.index("## Scenarios") + 2
    j = i
    while j < len(lines) and lines[j].startswith("|"):
        j += 1
    lines[i:j] = table.split("\n")
    text = "\n".join(lines)
    head = "## Results\n\n```\n"
    a = text.index(head) + len(head)
    b = text.index("\n```", a)
    text = text[:a] + run("verify.py") + text[b:]
    with open(path, "w") as f:
        f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
