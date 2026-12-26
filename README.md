# USTEC MT5 Multi-Threaded Trading Bot 🤖📈

A robust, multi-threaded algorithmic trading engine built for MetaTrader 5 (MT5). This bot was migrated from a single-file monolithic structure into a scalable, highly-concurrent architecture that processes multiple trading strategies simultaneously without blocking. It includes a sleek, real-time Desktop application dashboard built with Electron and Server-Sent Events (SSE).

## 🚀 Features
- **Multi-Threaded Execution**: Each strategy runs in its own isolated daemon thread, preventing slow strategies from bottlenecking fast ones.
- **Thread-Safe MetaTrader IPC**: Implements robust thread-locking mechanisms (`threading.Lock()`) around MT5 Terminal interactions to avoid concurrent IPC crashes.
- **Dynamic Strategy Discovery**: Automatically detects and loads all trading strategies located in the `strategies/` folder using Python's `importlib` and `inspect` modules.
- **Real-Time Desktop Dashboard**: Beautiful glassmorphism dark-mode Electron app.
- **Zero-Polling Real-Time Updates**: Uses Server-Sent Events (SSE) to push sub-second market data, account equity, and trade execution updates directly to the UI without aggressive REST polling.
- **Master Control Engine**: Start, pause, or stop all active strategy scanners instantly from the desktop UI.

---

## 🛠️ Architecture Setup

The bot consists of two main components:
1. **Python Multi-Threaded Engine**: Handles the MT5 terminal API, market data analysis, and order execution. Built-in HTTP server provides REST endpoints and SSE streams.
2. **Electron Frontend Dashboard**: Provides a dynamic, local Desktop App UI built with HTML5, CSS3, and Vanilla JavaScript.

---

## 📋 Prerequisites

Before running the bot, ensure you have the following installed and configured on your Windows machine:

1. **MetaTrader 5 Terminal** 
   - Must be installed and running.
   - You must be logged into your brokerage account.
   - **CRITICAL**: The "Algo Trading" button on the top toolbar of the MT5 terminal **must be enabled (green)**.
   - Go to `Tools -> Options -> Expert Advisors` and check **"Allow algorithmic trading"**.
2. **Python 3.10+** (64-bit recommended)
3. **Node.js & npm** (For building and running the Electron Desktop app)

---

## ⚙️ Installation & Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/ms835857/USTEC-Bot-Multithread-Architecture.git
   cd USTEC-Bot-Multithread-Architecture
   ```

2. **Install Python Dependencies:**
   ```bash
   pip install MetaTrader5 pandas numpy
   ```
   *(Optionally, you can use a virtual environment)*

3. **Install Node/Electron Dependencies:**
   ```bash
   npm install
   ```

---

## 🖥️ Running the Desktop App Locally

For local development or standard execution, you don't need to rebuild the `.exe` every time you make a change.

Simply run the following command in the project directory:
```bash
npm run dev
```

**What this does:**
1. Kills any existing/stuck instances of the Python bot and Electron app.
2. Starts the Python Backend (`main.py`) which initializes MT5 and starts the built-in web server at `http://127.0.0.1:8000`.
3. Starts the Electron Desktop App wrapper to display the frontend.

### Live Reloading (Developer Feature)
If you make changes to the frontend (`web/app.js`, `web/styles.css`, etc.) while the app is running:
- Simply press `F5` or `Ctrl + R` while focused on the Desktop App to refresh the UI instantly.
- Press `Ctrl + Shift + I` to open Chrome Developer Tools inside the Electron app for debugging.

---

## 🏗️ Building the Standalone `.exe` Application

If you want to compile the Python code and Electron frontend into a single distributable Windows executable:

```bash
npm run build
```

This command will:
1. Use `PyInstaller` to freeze the Python engine and strategies into a binary backend.
2. Use `electron-builder` to package the UI and backend into a standalone application.
3. The final `.exe` will be generated in `dist-electron/win-unpacked/USTEC MT5 Trading Bot.exe`.

---

## 🧩 Adding New Strategies

Because the engine uses dynamic discovery, adding a new strategy is extremely simple:

1. Create a new Python file in the `strategies/` folder (e.g., `my_new_strategy.py`).
2. Subclass `BaseStrategy`.
3. Implement the `strategy_name`, `magic_number`, and `run_strategy_step` methods.
4. Restart the bot. The engine will automatically detect your new file, assign it a thread, and it will instantly appear in the Desktop App grid!

---

## ⚠️ Important Troubleshooting

- **Error: "MT5 Initialization Failed"** 
  Ensure the MetaTrader 5 terminal is currently open on your computer before launching the bot.
- **Error: "OrderSend failed, retcode=10027"** 
  AutoTrading is disabled. Click the "Algo Trading" button in the MT5 terminal to turn it green.
- **ValueError: not enough values to unpack** 
  Ensure that when calling helper functions (like `check_m5_reclaim_candle`), you unpack the exact number of variables that the tuple returns.

---

*Built with precision for institutional-grade execution.* 🚀

## Project guide

[Project brief](PRD.md) · [Run locally](docs/RUNBOOK.md) · [Architecture](docs/ARCHITECTURE.md) · [Review status](PROJECT_STATUS.md)

![Inspect strategies → Trace server events → Review the UI](docs/media/workflow.png)
