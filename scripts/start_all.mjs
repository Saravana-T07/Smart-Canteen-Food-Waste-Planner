import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");

const isWindows = process.platform === "win32";
const pythonCmd = process.env.PYTHON_CMD || "python";
const npmCmd = isWindows ? "npm.cmd" : "npm";

function prefixStream(stream, label) {
  let buffer = "";
  stream.on("data", (chunk) => {
    buffer += chunk.toString();
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line.length > 0) {
        process.stdout.write(`[${label}] ${line}\n`);
      }
    }
  });
  stream.on("end", () => {
    if (buffer.length > 0) {
      process.stdout.write(`[${label}] ${buffer}\n`);
    }
  });
}

const backend = spawn(
  pythonCmd,
  ["-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"],
  {
    cwd: backendDir,
    stdio: ["ignore", "pipe", "pipe"],
    shell: false,
  }
);

const frontend = isWindows
  ? spawn("cmd.exe", ["/d", "/s", "/c", "npm.cmd run dev"], {
      cwd: frontendDir,
      stdio: ["ignore", "pipe", "pipe"],
      shell: false,
    })
  : spawn("npm", ["run", "dev"], {
      cwd: frontendDir,
      stdio: ["ignore", "pipe", "pipe"],
      shell: false,
    });

prefixStream(backend.stdout, "backend");
prefixStream(backend.stderr, "backend");
prefixStream(frontend.stdout, "frontend");
prefixStream(frontend.stderr, "frontend");

let shuttingDown = false;

function killChild(child) {
  if (!child || child.killed || child.pid === undefined) return;
  if (isWindows) {
    spawn("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  } else {
    child.kill("SIGTERM");
  }
}

function shutdown(exitCode = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  killChild(backend);
  killChild(frontend);
  setTimeout(() => process.exit(exitCode), 300);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

backend.on("exit", (code) => {
  if (!shuttingDown) {
    process.stderr.write(`[start_all] backend exited with code ${code ?? 0}\n`);
    shutdown(code ?? 0);
  }
});

frontend.on("exit", (code) => {
  if (!shuttingDown) {
    process.stderr.write(`[start_all] frontend exited with code ${code ?? 0}\n`);
    shutdown(code ?? 0);
  }
});
