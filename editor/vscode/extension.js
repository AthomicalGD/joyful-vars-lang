// Extensão Joyful Vars:
//  * inicia o servidor de linguagem (jvl_lsp.py, em Python) para os arquivos .jvl;
//  * comando "Executar" (botão ▶ / Ctrl+F5): compila o arquivo e roda o programa
//    num terminal integrado, onde dá para digitar a entrada;
//  * comando "Ver LLVM IR": compila e abre o IR gerado ao lado do código.
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const vscode = require("vscode");
const { LanguageClient, TransportKind } = require("vscode-languageclient/node");

let client;
let extensionPath;

const isWin = process.platform === "win32";

function exists(p) {
  try { return fs.statSync(p).isFile(); } catch { return false; }
}

// Procura um arquivo do compilador (jvl_lsp.py, jvc.py): pastas abertas e
// pastas acima dos arquivos .jvl abertos.
function findInRepo(fileName, extraDirs = []) {
  const dirs = [...extraDirs, ...(vscode.workspace.workspaceFolders || []).map((f) => f.uri.fsPath)];
  for (const doc of vscode.workspace.textDocuments) {
    if (doc.languageId === "jvl" && doc.uri.scheme === "file") dirs.push(path.dirname(doc.uri.fsPath));
  }
  for (let dir of dirs) {
    for (;;) {
      const cand = path.join(dir, fileName);
      if (exists(cand)) return cand;
      const up = path.dirname(dir);
      if (up === dir) break;
      dir = up;
    }
  }
  return null;
}

function findServer() {
  const cfg = vscode.workspace.getConfiguration("joyfulVars").get("serverPath");
  return cfg || findInRepo("jvl_lsp.py");
}

// jvc.py fica na mesma pasta do jvl_lsp.py.
function findCompiler(docPath) {
  const server = findServer();
  if (server && exists(path.join(path.dirname(server), "jvc.py"))) {
    return path.join(path.dirname(server), "jvc.py");
  }
  return findInRepo("jvc.py", [path.dirname(docPath)]);
}

// Python: configuração, .venv na raiz do compilador ou python do sistema.
function findPython(root) {
  const cfg = vscode.workspace.getConfiguration("joyfulVars").get("pythonPath");
  if (cfg) return cfg;
  const venv = isWin
    ? path.join(root, ".venv", "Scripts", "python.exe")
    : path.join(root, ".venv", "bin", "python");
  if (exists(venv)) return venv;
  return isWin ? "python" : "python3";
}

// Executáveis e IR gerados pelos comandos ficam numa pasta temporária, para não
// espalhar binários pelo repositório.
function outputPath(docPath, ext) {
  const dir = path.join(os.tmpdir(), "joyful-vars");
  fs.mkdirSync(dir, { recursive: true });
  return path.join(dir, path.basename(docPath, ".jvl") + ext);
}

// Arquivo .jvl do editor ativo (ou do explorador, quando o comando vem do menu).
async function currentJvl(uri) {
  let doc;
  if (uri instanceof vscode.Uri) {
    doc = await vscode.workspace.openTextDocument(uri);
  } else {
    const ed = vscode.window.activeTextEditor;
    doc = ed && ed.document;
  }
  if (!doc || doc.languageId !== "jvl") {
    vscode.window.showWarningMessage("Joyful Vars: abra um arquivo .jvl para executar.");
    return null;
  }
  if (doc.uri.scheme !== "file") {
    vscode.window.showWarningMessage("Joyful Vars: salve o arquivo antes de executar.");
    return null;
  }
  if (doc.isDirty) await doc.save();
  const jvc = findCompiler(doc.uri.fsPath);
  if (!jvc) {
    vscode.window.showErrorMessage("Joyful Vars: jvc.py não encontrado. Abra a pasta do compilador no VS Code.");
    return null;
  }
  const root = path.dirname(jvc);
  return { file: doc.uri.fsPath, jvc, root, python: findPython(root) };
}

// ------------------------------------------------------------------ Executar
let runTerminal;

async function runFile(uri) {
  const t = await currentJvl(uri);
  if (!t) return;
  const exe = outputPath(t.file, isWin ? ".exe" : "");
  // O terminal roda o Python direto (sem shell): não há diferença de aspas entre
  // bash, PowerShell e cmd. O run_jvl.py compila com o jvc, mostra os erros se
  // houver, executa o programa (a entrada é digitada no próprio terminal) e
  // termina com uma linha de resultado, sem o aviso de "exit code" do VS Code.
  if (runTerminal) runTerminal.dispose();
  // hideFromUser: as extensões de Python (Python Environments) não "ativam" o
  // .venv em terminais assim; sem isso elas digitam "source .venv/bin/activate"
  // dentro do programa, que recebe o texto como entrada. O show() logo abaixo
  // mostra o terminal normalmente.
  runTerminal = vscode.window.createTerminal({
    name: `Joyful Vars: ${path.basename(t.file)}`,
    hideFromUser: true,
    shellPath: t.python,
    shellArgs: [path.join(extensionPath, "run_jvl.py"), t.jvc, path.basename(t.file), exe],
    cwd: path.dirname(t.file),
    env: { PYTHONIOENCODING: "utf-8" },
  });
  runTerminal.show();
}

// ------------------------------------------------------------------ Ver IR
async function showIr(uri) {
  const t = await currentJvl(uri);
  if (!t) return;
  const ll = outputPath(t.file, ".ll");
  const exe = outputPath(t.file, isWin ? ".exe" : "");
  const opt = vscode.workspace.getConfiguration("joyfulVars").get("irOptimization", 0);
  const args = [t.jvc, path.basename(t.file), "--no-ir", `-O${opt}`, "--ll", ll, "-o", exe];
  cp.execFile(t.python, args, { cwd: path.dirname(t.file), env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
    async (err, stdout, stderr) => {
      if (err) {
        const msg = (stdout || "").trim() || (stderr || "").trim() || String(err);
        vscode.window.showErrorMessage(`Joyful Vars: a compilação falhou.\n${msg}`, { modal: false });
        return;
      }
      const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(ll));
      await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.Beside, preview: false });
    });
}

// ------------------------------------------------------------------ ativação
function startServer(context) {
  const server = findServer();
  if (!server) {
    vscode.window.showWarningMessage(
      "Joyful Vars: jvl_lsp.py não encontrado. Abra a pasta do compilador ou defina joyfulVars.serverPath."
    );
    return;
  }
  const python = findPython(path.dirname(server));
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

function activate(context) {
  extensionPath = context.extensionPath;
  context.subscriptions.push(
    vscode.commands.registerCommand("joyfulVars.run", runFile),
    vscode.commands.registerCommand("joyfulVars.showIr", showIr),
    vscode.window.onDidCloseTerminal((t) => { if (t === runTerminal) runTerminal = undefined; })
  );
  startServer(context);
}

function deactivate() {
  return client ? client.stop() : undefined;
}

module.exports = { activate, deactivate };
