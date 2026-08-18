const { app, BrowserWindow, Tray, Menu, nativeImage, ipcMain, Notification } = require('electron');
const path = require('path');
const { spawn, exec } = require('child_process');
const fs = require('fs');
const http = require('http');

let mainWindow = null;
let tray = null;
let pythonProcess = null;
let isQuitting = false;

/**
 * Resolves system Python executable path.
 * Per project specifications, uses system python directly.
 */
function getSystemPython() {
  const isWin = process.platform === 'win32';
  return isWin ? 'python' : 'python3';
}

/**
 * Proactively kills any orphaned process listening on port 8000.
 */
function killPort8000AndOrphans() {
  if (process.platform === 'win32') {
    try {
      const { execSync } = require('child_process');
      const cmd = `powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"`;
      execSync(cmd, { stdio: 'ignore' });
    } catch (e) {}
  }
}

/**
 * Spawns the web_server Python process.
 * Dynamically detects app.isPackaged to run bundled web_server.exe in production,
 * or system python web_server.py in development mode.
 */
function startPythonBackend() {
  killPort8000AndOrphans();

  let executable;
  let args = [];
  let workingDir = __dirname;

  if (app.isPackaged) {
    executable = path.join(process.resourcesPath, 'web_server', 'web_server.exe');
    workingDir = path.join(process.resourcesPath, 'web_server');
    console.log(`[Electron] App is packaged. Launching bundled sidecar binary: ${executable}`);
  } else {
    executable = getSystemPython();
    args = [path.join(__dirname, 'web_server.py')];
    console.log(`[Electron] App is in dev mode. Launching script: ${executable} ${args[0]}`);
  }

  pythonProcess = spawn(executable, args, {
    cwd: workingDir,
    shell: false,
    env: { ...process.env, PYTHONUNBUFFERED: '1' }
  });

  pythonProcess.stdout.on('data', (data) => {
    console.log(`[Python STDOUT] ${data.toString().trim()}`);
  });

  pythonProcess.stderr.on('data', (data) => {
    console.error(`[Python STDERR] ${data.toString().trim()}`);
  });

  pythonProcess.on('error', (err) => {
    console.error('[Electron] Failed to start Python process:', err);
  });

  pythonProcess.on('exit', (code, signal) => {
    console.log(`[Electron] Python process exited with code ${code} and signal ${signal}`);
  });
}

/**
 * Polls the web_server.py endpoint on port 8000 until active.
 */
function waitForWebServer(url, callback) {
  const maxRetries = 60;
  const interval = 500;
  let retries = 0;

  console.log(`[Electron] Waiting for web_server.py to become active at ${url}...`);

  const check = () => {
    const req = http.get(url, (res) => {
      if (res.statusCode) {
        console.log(`[Electron] Web server is live (status code: ${res.statusCode}).`);
        callback(true);
      } else {
        retry();
      }
    });

    req.on('error', () => {
      retry();
    });

    req.end();
  };

  const retry = () => {
    retries++;
    if (retries >= maxRetries) {
      console.error('[Electron] Timeout waiting for web server to start.');
      callback(false);
    } else {
      setTimeout(check, interval);
    }
  };

  check();
}

/**
 * Creates the primary Electron BrowserWindow.
 */
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1350,
    height: 900,
    minWidth: 1050,
    minHeight: 720,
    title: 'USTEC MT5 Trading Engine Console',
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });

  const indexPath = path.join(__dirname, 'web', 'index.html');
  mainWindow.loadFile(indexPath);

  // Enable F5 / Ctrl+R live reload & Ctrl+Shift+I DevTools for rapid UI iteration
  mainWindow.webContents.on('before-input-event', (event, input) => {
    if (input.type === 'keyDown') {
      if (input.key === 'F5' || (input.control && input.key.toLowerCase() === 'r')) {
        mainWindow.reload();
      } else if (input.control && input.shift && input.key.toLowerCase() === 'i') {
        mainWindow.webContents.toggleDevTools();
      }
    }
  });

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  // Close event: Ensure closing main window triggers app quit and process cleanup
  mainWindow.on('close', () => {
    if (!isQuitting) {
      isQuitting = true;
      app.quit();
    }
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

/**
 * Configures the System Tray icon and context menu.
 */
function createTray() {
  const iconPath = path.join(__dirname, 'web', 'favicon.ico');
  let icon;

  if (fs.existsSync(iconPath)) {
    icon = nativeImage.createFromPath(iconPath);
  } else {
    icon = nativeImage.createEmpty();
  }

  tray = new Tray(icon);
  tray.setToolTip('USTEC MT5 Trading Bot');

  const contextMenu = Menu.buildFromTemplate([
    {
      label: 'Show Dashboard',
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
        }
      }
    },
    {
      label: 'Hide Dashboard',
      click: () => {
        if (mainWindow) {
          mainWindow.hide();
        }
      }
    },
    { type: 'separator' },
    {
      label: 'Exit Application',
      click: () => {
        isQuitting = true;
        app.quit();
      }
    }
  ]);

  tray.setContextMenu(contextMenu);

  tray.on('double-click', () => {
    if (mainWindow) {
      if (mainWindow.isVisible()) {
        mainWindow.hide();
      } else {
        mainWindow.show();
        mainWindow.focus();
      }
    }
  });
}

/**
 * Safely terminates spawned Python process tree synchronously.
 */
function killPythonProcess() {
  if (!pythonProcess || pythonProcess.killed) return;

  const pid = pythonProcess.pid;
  console.log(`[Electron] Terminating Python process tree (PID: ${pid})...`);

  if (process.platform === 'win32') {
    try {
      const { execSync } = require('child_process');
      execSync(`taskkill /F /T /PID ${pid}`, { stdio: 'ignore' });
      console.log(`[Electron] Successfully killed Python process tree (PID ${pid}).`);
    } catch (e) {
      console.error(`[Electron] Taskkill error for PID ${pid}:`, e.message);
    }
  } else {
    try {
      pythonProcess.kill('SIGKILL');
    } catch (e) {}
  }
}

// IPC Handlers for preload bridge
ipcMain.handle('minimize-to-tray', () => {
  if (mainWindow) mainWindow.hide();
});

ipcMain.handle('show-window', () => {
  if (mainWindow) {
    mainWindow.show();
    mainWindow.focus();
  }
});

ipcMain.handle('quit-app', () => {
  isQuitting = true;
  app.quit();
});

ipcMain.handle('show-notification', (event, { title, body }) => {
  try {
    if (Notification.isSupported()) {
      new Notification({
        title: title || 'USTEC MT5 Trading Bot',
        body: body || '',
        icon: path.join(__dirname, 'web', 'favicon.ico')
      }).show();
    }
  } catch (e) {
    console.error('[Electron Notification Error]', e);
  }
});

// App Lifecycle Hooks
app.whenReady().then(() => {
  createTray();
  startPythonBackend();

  waitForWebServer('http://127.0.0.1:8000', (success) => {
    if (success) {
      createWindow();
    } else {
      console.error('[Electron] Starting window anyway after timeout waiting for server.');
      createWindow();
    }
  });

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('before-quit', () => {
  isQuitting = true;
  killPythonProcess();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
