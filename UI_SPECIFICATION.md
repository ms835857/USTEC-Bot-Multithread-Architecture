# UI & Dashboard Visual Design Specification

## 1. Visual Theme & Aesthetics
- **Color Palette:** Dark Slate/Obsidian background (`#0b0f19`), deep slate card panels (`#111827`), glowing cyan accents (`#06b6d4`), emerald for positive state (`#10b981`), and amber for warnings (`#f59e0b`).
- **Typography:** Monospace/Sans-serif high-contrast text for monetary metrics and timestamps.
- **Glassmorphism:** Cards must feature subtle border highlights and blurred dark panel overlays matching the USTEC reference layout.

## 2. Dashboard Layout Structure
- **Header Toolbar:** 
  - Engine Heartbeat live clock (`23:10:35`).
  - MT5 Connection indicator pill (`MT5 Connected`).
  - Account Number display (`Account: #1218016`).
  - Master Start/Stop Engine Button.
- **Top Metric Cards (4 Columns):**
  - Account Balance ($)
  - Account Equity ($)
  - Open P&L ($)
  - Active Strategies Counter (`X / 11 Active`).
- **Main View Panels (2 Columns):**
  - Left Panel: Active Open Positions Table (Ticket, Magic, Symbol, Lots, Entry, SL, TP, P&L).
  - Right Panel: Executed Trade History Log.

## 3. Live Strategy Monitor (Grid & Modal View)
- **Grid View:** 
  - Dynamic 12-card grid representing individual strategy threads (e.g., `PreMarket_Sweep`, `EMA20_Bounce`, `ORB_Breakout`).
  - Status badges per card: `BLOCKED` (Yellow), `POSITION ACTIVE` (Cyan), `NO POSITION` (Green), `DISABLED` (Gray).
  - Last heartbeat time elapsed indicator (`X seconds ago`).
- **Strategy Detail Modal Window:**
  - Clicking any card opens a modal popup overlay (`ORB_Breakout`).
  - Displays current setup/status message (`ORB Range Out of Bounds`).
  - Displays strategy-specific executed trade log table.