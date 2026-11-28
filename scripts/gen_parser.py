"""Gera o parser Python3 a partir de grammar/Lang.g4.

Procura um Java 11+ (variável JAVA, ~/.jre/*/bin/java ou o 'java' do PATH) e
o jar completo do ANTLR 4.13.2 (variável ANTLR_JAR ou ~/.m2, onde o
antlr4-tools o baixa). Se não achar, delega para o comando 'antlr4' do
pacote antlr4-tools.

Uso:  python scripts/gen_parser.py
"""
import glob
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRAMMAR = os.path.join(ROOT, "grammar", "Lang.g4")
OUT = os.path.join(ROOT, "compiler", "generated")
VERSION = "4.13.2"


def java_major(java):
    try:
        out = subprocess.run([java, "-version"], capture_output=True, text=True).stderr
    except OSError:
        return 0
    # 'java version "1.8.0_461"' ou 'openjdk version "11.0.2"'
    for line in out.splitlines():
        if "version" in line and '"' in line:
            v = line.split('"')[1]
            parts = v.split(".")
            return int(parts[1]) if parts[0] == "1" else int(parts[0])
    return 0


def find_java():
    cands = []
    if os.environ.get("JAVA"):
        cands.append(os.environ["JAVA"])
    home = os.path.expanduser("~")
    for exe in ("java.exe", "java"):
        cands += sorted(glob.glob(os.path.join(home, ".jre", "*", "bin", exe)), reverse=True)
    if shutil.which("java"):
        cands.append(shutil.which("java"))
    for c in cands:
        if java_major(c) >= 11:
            return c
    return None


def find_jar():
    if os.environ.get("ANTLR_JAR"):
        return os.environ["ANTLR_JAR"]
    p = os.path.join(os.path.expanduser("~"), ".m2", "repository", "org", "antlr",
                     "antlr4", VERSION, f"antlr4-{VERSION}-complete.jar")
    return p if os.path.exists(p) else None


def main():
    os.makedirs(OUT, exist_ok=True)
    args = ["-Dlanguage=Python3", "-visitor", "-no-listener",
            "-o", OUT, "-Xexact-output-dir", GRAMMAR]
    java, jar = find_java(), find_jar()
    if java and jar:
        cmd = [java, "-jar", jar] + args
    else:
        cmd = ["antlr4", "-v", VERSION] + args
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)
    open(os.path.join(OUT, "__init__.py"), "a").close()
    print("parser gerado em", OUT)


if __name__ == "__main__":
    sys.exit(main())
