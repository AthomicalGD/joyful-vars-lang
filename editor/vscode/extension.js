// Cliente da extensão: inicia o servidor de linguagem (jvl_lsp.py, em Python)
// e o liga aos arquivos .jvl abertos no VS Code.
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");
const { LanguageClient, TransportKind } = require("vscode-languageclient/node");

let client;

const isWin = process.platform === "win32";

function exists(p) {
  try { return fs.statSync(p).isFile(); } catch { return false; }
}

// Procura o jvl_lsp.py: configuração, raiz das pastas abertas e pastas acima
// dos arquivos .jvl já abertos.
function findServer() {
  const cfg = vscode.workspace.getConfiguration("joyfulVars").get("serverPath");
  if (cfg) return cfg;
  const dirs = (vscode.workspace.workspaceFolders || []).map((f) => f.uri.fsPath);
  for (const doc of vscode.workspace.textDocuments) {
    if (doc.languageId === "jvl" && doc.uri.scheme === "file") dirs.push(path.dirname(doc.uri.fsPath));
  }
  for (let dir of dirs) {
    for (;;) {
      const cand = path.join(dir, "jvl_lsp.py");
      if (exists(cand)) return cand;
      const up = path.dirname(dir);
      if (up === dir) break;
      dir = up;
    }
  }
  return null;
}

// Python: configuração, .venv ao lado do servidor ou python do sistema.
function findPython(serverPath) {
  const cfg = vscode.workspace.getConfiguration("joyfulVars").get("pythonPath");
  if (cfg) return cfg;
  const root = path.dirname(serverPath);
  const venv = isWin
    ? path.join(root, ".venv", "Scripts", "python.exe")
    : path.join(root, ".venv", "bin", "python");
  if (exists(venv)) return venv;
  return isWin ? "python" : "python3";
}

function activate(context) {
  const server = findServer();
  if (!server) {
    vscode.window.showWarningMessage(
      "Joyful Vars: jvl_lsp.py não encontrado. Abra a pasta do compilador ou defina joyfulVars.serverPath."
    );
    return;
  }
  const python = findPython(server);
  const run = {
    command: python,
    args: [server],
    transport: TransportKind.stdio,
    options: { cwd: path.dirname(server) },
  };
  client = new LanguageClient(
    "joyfulVars",
    "Joyful Vars",
    { run, debug: run },
    { documentSelector: [{ language: "jvl" }] }
  );
  client.start().catch((err) => {
    vscode.window.showErrorMessage(
      `Joyful Vars: não foi possível iniciar o servidor com "${python}". ` +
      `Instale as dependências (pip install -r requirements.txt) ou defina joyfulVars.pythonPath. ${err}`
    );
  });
  context.subscriptions.push({ dispose: () => client && client.stop() });
}

function deactivate() {
  return client ? client.stop() : undefined;
}

module.exports = { activate, deactivate };
