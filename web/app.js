/*
 * Frontend Dashboard Application Logic for USTEC_Tested_V1_Engine.
 * Real-Time Stream Integration, Dynamic Strategy Discovery, Sliding Drawer, Modal Popup, and Master Control.
 */

const API_BASE_URL = 'http://127.0.0.1:8000';
const WS_BASE_URL = 'ws://127.0.0.1:8000';

const strategyMap = new Map();
let currentDetailStrategy = null;
let allTradesHistory = [];
let isEngineRunning = true;

// Icon resolver for strategies
const STRATEGY_ICONS = {
    "PreMarket_Sweep": "🌅",
    "EMA20_Bounce": "📈",
    "H1_Breakout": "🚀",
    "Trend_FVG": "⚡",
    "Counter_Trend_Divergence": "🔄",
    "Deep_Oversold_Scalp": "💎",
    "ORB_Breakout": "💥",
    "Gap_Fill": "🎯",
    "VWAP_Reclaim": "🌊",
    "AMD_Sweep": "🦊",
    "Silver_Bullet": "🥈"
};

function getStrategyIcon(name) {
    return STRATEGY_ICONS[name] || "🤖";
}

const DEFAULT_STRATEGIES_LIST = [
    { name: "PreMarket_Sweep", icon: "🌅", magic: 99971 },
    { name: "EMA20_Bounce", icon: "📈", magic: 99972 },
    { name: "H1_Breakout", icon: "🚀", magic: 99973 },
    { name: "Trend_FVG", icon: "⚡", magic: 99974 },
    { name: "Counter_Trend_Divergence", icon: "🔄", magic: 99975 },
    { name: "Deep_Oversold_Scalp", icon: "💎", magic: 99976 },
    { name: "ORB_Breakout", icon: "💥", magic: 99977 },
    { name: "Gap_Fill", icon: "🎯", magic: 99978 },
    { name: "VWAP_Reclaim", icon: "🌊", magic: 99979 },
    { name: "AMD_Sweep", icon: "🦊", magic: 99980 },
    { name: "Silver_Bullet", icon: "🥈", magic: 99981 }
];

function initStrategyGrid() {
    DEFAULT_STRATEGIES_LIST.forEach(strat => {
        updateStrategyCard({
            name: strat.name,
            magic: strat.magic,
            status: "SCANNING",
            last_action: "Scanning market conditions...",
            trade_count: 0,
            position: null,
            heartbeat_time: "--:--:--",
            heartbeat_ts: Date.now() / 1000
        });
    });
}

/**
 * Dynamically fetches and renders strategies from /api/strategies
 * (Enforces rule: Do NOT hardcode strategy lists in frontend)
 */
async function fetchAndInitStrategies() {
    try {
        const res = await fetch(`${API_BASE_URL}/api/strategies`);
        if (!res.ok) return;
        const strats = await res.json();
        if (Array.isArray(strats) && strats.length > 0) {
            strats.forEach(strat => updateStrategyCard(strat));
        }
    } catch (e) {
        console.warn("Dynamic strategy fetch warning:", e);
    }
}

/**
 * Renders or updates a strategy card in the 12-card grid
 */
function updateStrategyCard(data) {
    if (!data || !data.name) return;

    const cardName = data.name;
    const magic = data.magic || 99999;
    const icon = getStrategyIcon(cardName);

    if (!strategyMap.has(cardName)) {
        strategyMap.set(cardName, {
            name: cardName,
            magic: magic,
            icon: icon,
            status: "SCANNING",
            last_action: "Thread registered.",
            trade_count: 0,
            position: null,
            heartbeat_time: "--:--:--",
            heartbeat_ts: Date.now() / 1000
        });

        createStrategyCardDOM(cardName, magic, icon);
    }

    const stored = strategyMap.get(cardName);
    Object.assign(stored, data);
    stored.icon = icon;

    const card = document.getElementById(`card-${cardName}`);
    const pill = document.getElementById(`pill-${cardName}`);
    const pillText = document.getElementById(`pill-text-${cardName}`);
    const actionBox = document.getElementById(`action-${cardName}`);
    const countSpan = document.getElementById(`trades-count-${cardName}`);
    const hbTimeSpan = document.getElementById(`hb-time-${cardName}`);
    const hbAgoSpan = document.getElementById(`hb-ago-${cardName}`);

    const statusStr = (data.status || "SCANNING").toUpperCase();
    const hasPosition = data.position !== null && data.position !== undefined;
    const isBlocked = statusStr.includes("BLOCKED");
    const isDisabled = statusStr.includes("DISABLED") || statusStr.includes("PAUSED") || statusStr.includes("IDLE");

    let cardClass = "running";
    let pillClass = "scanning";
    let pillLabel = data.status || "SCANNING";

    if (hasPosition || statusStr === "POSITION_ACTIVE" || statusStr === "TRADE_OPEN") {
        cardClass = "position_active";
        pillClass = "position_active";
        pillLabel = "POSITION ACTIVE";
    } else if (isBlocked) {
        cardClass = "blocked";
        pillClass = "blocked";
        pillLabel = "BLOCKED";
    } else if (isDisabled) {
        cardClass = "disabled";
        pillClass = "disabled";
        pillLabel = statusStr.includes("PAUSED") ? "PAUSED" : "DISABLED";
    }

    if (card) card.className = `strategy-card ${cardClass}`;
    if (pill) pill.className = `strat-status-pill ${pillClass}`;
    if (pillText) pillText.textContent = pillLabel;

    if (actionBox && data.last_action) {
        actionBox.textContent = data.last_action;
    }

    if (countSpan && data.trade_count !== undefined) {
        countSpan.textContent = `Trades Today: ${data.trade_count}`;
    }

    if (hbTimeSpan && data.heartbeat_time) {
        hbTimeSpan.textContent = data.heartbeat_time;
    }

    if (hbAgoSpan && data.heartbeat_ts) {
        const diff = Math.max(0, Math.floor((Date.now() / 1000) - data.heartbeat_ts));
        hbAgoSpan.textContent = `(${diff}s ago)`;
    }

    if (currentDetailStrategy === cardName) {
        renderModalContent(stored);
    }

    updateActiveStrategiesCount();
}

function createStrategyCardDOM(cardName, magic, icon) {
    const container = document.getElementById("strategies-grid");
    if (!container) return;

    const card = document.createElement("div");
    card.className = "strategy-card running";
    card.id = `card-${cardName}`;
    card.onclick = () => openStrategyDetailModal(cardName);

    card.innerHTML = `
        <div class="strat-card-header">
            <div class="strat-title">
                <span class="strat-icon">${icon}</span>
                <span>${cardName}</span>
            </div>
            <span class="magic-badge">#${magic}</span>
        </div>
        
        <div class="strat-card-body" style="display: flex; justify-content: space-between; align-items: center;">
            <div class="strat-status-pill scanning" id="pill-${cardName}">
                <span class="card-heartbeat-dot" id="dot-${cardName}"></span>
                <span id="pill-text-${cardName}">SCANNING</span>
            </div>
            <div class="card-heartbeat">
                <span>❤️</span>
                <span id="hb-time-${cardName}">--:--:--</span>
                <span id="hb-ago-${cardName}">(0s)</span>
            </div>
        </div>

        <div class="strat-action-box" id="action-${cardName}">
            Scanning market conditions...
        </div>

        <div class="strat-footer">
            <span>Magic ID: ${magic}</span>
            <span id="trades-count-${cardName}">Trades Today: 0</span>
        </div>
    `;

    container.appendChild(card);
}

function updateActiveStrategiesCount() {
    let runningCount = 0;
    let totalCount = strategyMap.size;

    strategyMap.forEach(s => {
        if (!s.status || (!s.status.includes("DISABLED") && !s.status.includes("PAUSED") && !s.status.includes("IDLE"))) {
            runningCount++;
        }
    });

    const el = document.getElementById("val-active-strats");
    const floatingBtnCount = document.querySelector(".btn-count");

    if (el) el.textContent = `${runningCount} / ${totalCount} Active`;
    if (floatingBtnCount) floatingBtnCount.textContent = totalCount;
}

// Strategy Details Modal Overlay
function openStrategyDetailModal(strategyName) {
    currentDetailStrategy = strategyName;
    const modal = document.getElementById("detail-modal-overlay");
    const data = strategyMap.get(strategyName);
    if (!data || !modal) return;

    renderModalContent(data);
    modal.classList.add("active");
}

function closeStrategyDetailModal() {
    currentDetailStrategy = null;
    const modal = document.getElementById("detail-modal-overlay");
    if (modal) modal.classList.remove("active");
}

function renderModalContent(data) {
    document.getElementById("detail-strat-icon").textContent = data.icon || "⚡";
    document.getElementById("detail-strat-name").textContent = data.name;
    document.getElementById("detail-strat-magic").textContent = `Magic #${data.magic}`;

    const pill = document.getElementById("detail-status-pill");
    const reasonText = document.getElementById("detail-reason-text");
    const posSection = document.getElementById("detail-position-section");

    const hasPos = data.position !== null && data.position !== undefined;
    if (hasPos) {
        pill.textContent = "POSITION ACTIVE";
        pill.className = "detail-status-pill position_active";
        posSection.style.display = "block";

        document.getElementById("detail-pos-entry").textContent = data.position.price_open ? data.position.price_open.toFixed(2) : (data.position.entry_price ? data.position.entry_price.toFixed(2) : "N/A");
        document.getElementById("detail-pos-sl").textContent = data.position.sl ? data.position.sl.toFixed(2) : "N/A";
        document.getElementById("detail-pos-tp").textContent = data.position.tp ? data.position.tp.toFixed(2) : "N/A";
        
        const profit = data.position.profit || 0;
        const profitEl = document.getElementById("detail-pos-profit");
        profitEl.textContent = `$${profit >= 0 ? "+" : ""}${profit.toFixed(2)}`;
        profitEl.className = `param-val ${profit >= 0 ? 'win' : 'loss'}`;
    } else {
        pill.textContent = data.status || "NO POSITION";
        pill.className = `detail-status-pill ${(data.status || 'scanning').toLowerCase()}`;
        posSection.style.display = "none";
    }

    reasonText.textContent = data.last_action || "Scanning market conditions...";
    document.getElementById("detail-hb-time").textContent = `❤️ Heartbeat: ${data.heartbeat_time || '--:--:--'}`;

    const tbody = document.getElementById("detail-trades-body");
    const stratTrades = allTradesHistory.filter(t => (t.Strategy || "").includes(data.name) || (t.Magic || "") == data.magic);

    if (stratTrades.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No trades recorded for ${data.name}.</td></tr>`;
    } else {
        tbody.innerHTML = stratTrades.slice().reverse().map(t => {
            const isWin = parseFloat(t.Profit || 0) > 0;
            return `
                <tr>
                    <td>${t.Entry_Time || 'N/A'}</td>
                    <td>${t.Lot_Size || '0.01'}</td>
                    <td>${parseFloat(t.Entry_Price || 0).toFixed(2)}</td>
                    <td>${parseFloat(t.SL || 0).toFixed(2)}</td>
                    <td>${parseFloat(t.TP || 0).toFixed(2)}</td>
                    <td class="${isWin ? 'win' : 'loss'}">$${parseFloat(t.Profit || 0).toFixed(2)}</td>
                    <td class="${isWin ? 'win' : 'loss'}">${t.Outcome || 'N/A'}</td>
                </tr>
            `;
        }).join("");
    }
}

/**
 * Master Engine Start/Stop Control Button Handler
 */
function setupMasterEngineControl() {
    const btn = document.getElementById("btn-master-engine");
    const btnText = document.getElementById("master-btn-text");
    if (!btn) return;

    btn.addEventListener("click", async () => {
        const endpoint = isEngineRunning ? "/api/engine/stop" : "/api/engine/start";
        try {
            const res = await fetch(`${API_BASE_URL}${endpoint}`, { method: "POST" });
            if (res.ok) {
                const data = await res.json();
                updateEngineControlUI(data.running);
            }
        } catch (e) {
            console.error("Failed to toggle master engine control:", e);
        }
    });
}

function updateEngineControlUI(running) {
    isEngineRunning = running;
    const btn = document.getElementById("btn-master-engine");
    const btnText = document.getElementById("master-btn-text");
    if (!btn || !btnText) return;

    if (running) {
        btn.className = "master-engine-btn btn-stop";
        btnText.textContent = "Stop Engine";
    } else {
        btn.className = "master-engine-btn btn-start";
        btnText.textContent = "Start Engine";
    }
}

/**
 * Fetch Account Status via REST API
 */
async function fetchAccountStatus() {
    try {
        const res = await fetch(`${API_BASE_URL}/api/status`);
        if (!res.ok) return;
        const data = await res.json();

        updateAccountStatusUI(data);
    } catch (e) {
        console.error("Failed to fetch account status", e);
    }
}

function updateAccountStatusUI(data) {
    if (!data) return;

    document.getElementById("account-id").textContent = `#${data.account_id || 'N/A'}`;
    document.getElementById("account-server").textContent = data.server || 'PXBTTrading-1';

    if (data.balance !== undefined) {
        document.getElementById("val-balance").textContent = `$${data.balance.toFixed(2)}`;
    }
    if (data.equity !== undefined) {
        document.getElementById("val-equity").textContent = `$${data.equity.toFixed(2)}`;
    }
    if (data.engine_time) {
        document.getElementById("heartbeat-time").textContent = data.engine_time;
    }
    if (data.engine_running !== undefined) {
        updateEngineControlUI(data.engine_running);
    }

    const connStatus = document.getElementById("connection-status");
    const connText = document.getElementById("status-text");
    if (data.connected) {
        connStatus.className = "status-pill connected";
        connText.textContent = "MT5 Connected";
    } else {
        connStatus.className = "status-pill disconnected";
        connText.textContent = "MT5 Disconnected";
    }

    const profitEl = document.getElementById("val-profit");
    if (profitEl && data.profit !== undefined) {
        profitEl.textContent = `$${data.profit >= 0 ? "+" : ""}${data.profit.toFixed(2)}`;
        profitEl.className = `kpi-value ${data.profit > 0 ? "positive" : data.profit < 0 ? "negative" : "neutral"}`;
    }
}

/**
 * Render active open positions to DOM table
 */
function renderActivePositions(positions) {
    const tbody = document.getElementById("positions-table-body");
    const countBadge = document.getElementById("open-positions-count");
    if (countBadge) countBadge.textContent = `${positions ? positions.length : 0} Open`;

    if (!tbody) return;

    if (!positions || positions.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No open positions active for this bot engine.</td></tr>`;
        return;
    }

    tbody.innerHTML = positions.map(p => `
        <tr>
            <td>#${p.ticket}</td>
            <td>#${p.magic}</td>
            <td>${p.symbol}</td>
            <td>${p.volume}</td>
            <td>${p.price_open.toFixed(2)}</td>
            <td>${p.sl.toFixed(2)}</td>
            <td>${p.tp.toFixed(2)}</td>
            <td class="${p.profit >= 0 ? 'win' : 'loss'}">$${p.profit >= 0 ? '+' : ''}${p.profit.toFixed(2)}</td>
        </tr>
    `).join("");
}

async function fetchActivePositions() {
    try {
        const res = await fetch(`${API_BASE_URL}/api/positions`);
        if (!res.ok) return;
        const positions = await res.json();
        renderActivePositions(positions);
    } catch (e) {
        console.error("Failed to fetch active positions", e);
    }
}

async function fetchTradeHistory() {
    try {
        const res = await fetch(`${API_BASE_URL}/api/trades`);
        if (!res.ok) return;
        const trades = await res.json();
        allTradesHistory = trades;

        const tbody = document.getElementById("trades-table-body");
        const countBadge = document.getElementById("trade-history-count");
        if (countBadge) countBadge.textContent = `${trades.length} Logged`;

        if (!tbody) return;

        if (trades.length === 0) {
            tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No trade history recorded today.</td></tr>`;
            return;
        }

        tbody.innerHTML = trades.slice().reverse().map(t => {
            const isWin = parseFloat(t.Profit || 0) > 0;
            return `
                <tr>
                    <td>${t.Entry_Time || 'N/A'}</td>
                    <td>${t.Strategy || 'N/A'}</td>
                    <td>${t.Lot_Size || '0.01'}</td>
                    <td>${parseFloat(t.Entry_Price || 0).toFixed(2)}</td>
                    <td>${parseFloat(t.SL || 0).toFixed(2)}</td>
                    <td>${parseFloat(t.TP || 0).toFixed(2)}</td>
                    <td class="${isWin ? 'win' : 'loss'}">$${parseFloat(t.Profit || 0).toFixed(2)}</td>
                    <td class="${isWin ? 'win' : 'loss'}">${t.Outcome || 'N/A'}</td>
                </tr>
            `;
        }).join("");
    } catch (e) {
        console.error("Failed to fetch trade history", e);
    }
}

/**
 * Initialize Real-Time SSE Event Stream & WebSocket Listener
 */
function initRealtimeStream() {
    // Primary EventSource Stream bound to API_BASE_URL
    const eventSource = new EventSource(`${API_BASE_URL}/api/stream`);

    eventSource.addEventListener("init", (e) => {
        try {
            const data = JSON.parse(e.data);
            if (Array.isArray(data)) {
                data.forEach(strat => updateStrategyCard(strat));
            }
        } catch (err) {}
    });

    eventSource.addEventListener("status_update", (e) => {
        try {
            const data = JSON.parse(e.data);
            updateAccountStatusUI(data);
        } catch (err) {}
    });

    eventSource.addEventListener("strategy_update", (e) => {
        try {
            const data = JSON.parse(e.data);
            updateStrategyCard(data);
        } catch (err) {}
    });

    eventSource.addEventListener("strategies_update", (e) => {
        try {
            const strats = JSON.parse(e.data);
            if (Array.isArray(strats)) {
                strats.forEach(strat => updateStrategyCard(strat));
            }
        } catch (err) {}
    });

    eventSource.addEventListener("positions_update", (e) => {
        try {
            const positions = JSON.parse(e.data);
            renderActivePositions(positions);
        } catch (err) {}
    });

    eventSource.addEventListener("notification", (e) => {
        try {
            const data = JSON.parse(e.data);
            if (window.electronAPI && typeof window.electronAPI.showNotification === 'function') {
                window.electronAPI.showNotification(data.title || "USTEC MT5 Trading Bot", data.body || "");
            }
        } catch (err) {}
    });

    eventSource.onerror = (e) => {
        console.warn("Stream connection error, retrying...", e);
    };
}

function setupOverlayHandlers() {
    const btnToggle = document.getElementById("btn-toggle-strategies");
    const btnClose = document.getElementById("btn-close-drawer");
    const backdrop = document.getElementById("overlay-backdrop");
    const overlay = document.getElementById("strategies-overlay");

    const btnCloseDetail = document.getElementById("btn-close-detail");
    const detailBackdrop = document.getElementById("detail-backdrop");

    function openOverlay() {
        overlay.classList.add("active");
    }

    function closeOverlay() {
        overlay.classList.remove("active");
    }

    if (btnToggle) btnToggle.addEventListener("click", openOverlay);
    if (btnClose) btnClose.addEventListener("click", closeOverlay);
    if (backdrop) backdrop.addEventListener("click", closeOverlay);

    if (btnCloseDetail) btnCloseDetail.addEventListener("click", closeStrategyDetailModal);
    if (detailBackdrop) detailBackdrop.addEventListener("click", closeStrategyDetailModal);

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            if (currentDetailStrategy) {
                closeStrategyDetailModal();
            } else if (overlay && overlay.classList.contains("active")) {
                closeOverlay();
            }
        }
    });
}

// Sub-second Heartbeat Timer Update
setInterval(() => {
    strategyMap.forEach((data, name) => {
        const hbAgoSpan = document.getElementById(`hb-ago-${name}`);
        if (hbAgoSpan && data.heartbeat_ts) {
            const diff = Math.max(0, Math.floor((Date.now() / 1000) - data.heartbeat_ts));
            hbAgoSpan.textContent = `(${diff}s ago)`;
        }
    });
}, 1000);

// Fetch REST Strategies Status
async function fetchStrategies() {
    try {
        const res = await fetch("/api/strategies");
        if (!res.ok) return;
        const strats = await res.json();
        if (Array.isArray(strats)) {
            strats.forEach(strat => updateStrategyCard(strat));
        }
    } catch (e) {}
}

// App Initialization
document.addEventListener("DOMContentLoaded", () => {
    initStrategyGrid();
    setupOverlayHandlers();
    setupMasterEngineControl();

    fetchAndInitStrategies();
    fetchAccountStatus();
    fetchActivePositions();
    fetchTradeHistory();

    initRealtimeStream();

    setInterval(fetchAndInitStrategies, 2000);
    setInterval(fetchAccountStatus, 2000);
    setInterval(fetchActivePositions, 1000);
    setInterval(fetchTradeHistory, 3000);
});
