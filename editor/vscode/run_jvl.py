"""Executor usado pelo comando "Executar" da extensão do VS Code.

Uso: python run_jvl.py <jvc.py> <arquivo.jvl> <executável>

Compila o arquivo com o jvc e, se não houver erro, roda o programa no próprio
terminal (a entrada é digitada ali). No fim imprime uma linha com o resultado
(sucesso, erro de compilação ou código de saída do programa) e espera um Enter
antes de terminar, para o terminal não fechar sozinho. Termina sempre com código 0:
assim o VS Code não mostra o aviso genérico "terminated with exit code".
"""
import os
import subprocess
import sys

CINZA, VERDE, VERMELHO, FIM = "\033[90m", "\033[32m", "\033[31m", "\033[0m"


def rodape(cor, texto):
    print(f"\n{cor}── {texto} ──{FIM}", flush=True)


def esperar_enter():
    """O VS Code fecha o terminal assim que o processo termina: espera o usuário."""
    print(f"{CINZA}Pressione Enter para fechar o terminal.{FIM}", end="", flush=True)
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        pass


def executar():
    jvc, fonte, exe = sys.argv[1:4]
    # compila (erros vão para a saída padrão, com linha e coluna)
    r = subprocess.run([sys.executable, jvc, fonte, "--no-ir", "-o", exe],
                       stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        rodape(VERMELHO, "compilação falhou")
        return 0
    print(f"{CINZA}── {os.path.basename(fonte)} compilado; executando ──{FIM}\n", flush=True)
    try:
        code = subprocess.run([exe]).returncode
    except KeyboardInterrupt:
        rodape(VERMELHO, "programa interrompido (Ctrl+C)")
        return 0
    if code == 0:
        rodape(VERDE, "programa terminou com sucesso (código 0)")
    else:
        rodape(VERMELHO, f"programa terminou com código {code}")
    return 0


def main():
    executar()
    esperar_enter()
    return 0


if __name__ == "__main__":
    sys.exit(main())
