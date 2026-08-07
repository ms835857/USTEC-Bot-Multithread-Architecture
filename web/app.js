/*
 * Frontend Dashboard Application Logic for USTEC_Tested_V1_Engine.
 * Real-Time SSE Stream Integration, Sliding Drawer Overlay, Strategy Details Modal, and Per-Strategy Heartbeats.
 */

const STRATEGIES_LIST = [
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
    { name: "Silver_Bullet", icon: "🥈", magic: 99981 },
];

const strategyMap = new Map();
let currentDetailStrategy = null;
let allTradesHistory = [];

// Initialize Strategy Grid Cards inside Sliding Drawer
function initStrategyGrid() {
    const container = document.getElementById("strategies-grid");
    container.innerHTML = "";

    STRATEGIES_LIST.forEach(strat => {
        strategyMap.set(strat.name, {
            ...strat,
            status: "SCANNING",
            lastAction: "Initializing strategy thread...",
            tradeCount: 0,
            position: null,
            heartbeatTime: "--:--:--",
            heartbeatTs: Date.now() / 1000
        });

        const card = document.createElement("div");
        card.className = "strategy-card running";
        card.id = `card-${strat.name}`;
        card.onclick = () => openStrategyDetailModal(strat.name);

        card.innerHTML = `
            <div class="strat-card-header">
                <div class="strat-title">
                    <span class="strat-icon">${strat.icon}</span>
                    <span>${strat.name}</span>
                </div>
                <span class="magic-badge">#${strat.magic}</span>
            </div>
            
            <div class="strat-card-body" style="display: flex; justify-content: space-between; align-items: center;">
                <div class="strat-status-pill scanning" id="pill-${strat.name}">
                    <span class="card-heartbeat-dot" id="dot-${strat.name}"></span>
                    <span id="pill-text-${strat.name}">NO POSITION</span>
                </div>
                <div class="card-heartbeat">
                    <span>❤️</span>
                    <span id="hb-time-${strat.name}">--:--:--</span>
                    <span id="hb-ago-${strat.name}">(0s)</span>
                </div>
            </div>

            <div class="strat-action-box" id="action-${strat.name}">
                Initializing thread loop...
            </div>

            <div class="strat-footer">
                <span>Magic ID: ${strat.magic}</span>
                <span id="trades-count-${strat.name}">Trades Today: 0</span>
            </div>
        `;

        container.appendChild(card);
    });
}

// Update single strategy card DOM with heartbeat and position active vs no position status
function updateStrategyCard(data) {
    const cardName = data.name;
    const card = document.getElementById(`card-${cardName}`);
    const pill = document.getElementById(`pill-${cardName}`);
    const pillText = document.getElementById(`pill-text-${cardName}`);
    const actionBox = document.getElementById(`action-${cardName}`);
    const countSpan = document.getElementById(`trades-count-${cardName}`);
    const hbTimeSpan = document.getElementById(`hb-time-${cardName}`);
    const hbAgoSpan = document.getElementById(`hb-ago-${cardName}`);

    if (strategyMap.has(cardName)) {
        const stored = strategyMap.get(cardName);
        Object.assign(stored, data);
    }

    const statusStr = (data.status || "RUNNING").toUpperCase();
    const hasPosition = data.position !== null && data.position !== undefined;
    const isBlocked = statusStr.includes("BLOCKED");
    const isDisabled = statusStr.includes("DISABLED");

    let cardClass = "running";
    let pillClass = "running";
    let pillLabel = "NO POSITION";

    if (hasPosition || statusStr === "POSITION_ACTIVE" || statusStr === "TRADE_OPEN") {
        cardClass = "position_active";
        pillClass = "position_active";
        pillLabel = "POSITION ACTIVE";
        fetchActivePositions(); // Instant fetch position table on trade active event
    } else if (isBlocked) {
        cardClass = "blocked";
        pillClass = "blocked";
        pillLabel = "BLOCKED";
    } else if (isDisabled) {
        cardClass = "disabled";
        pillClass = "disabled";
        pillLabel = "DISABLED";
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

    // Update open modal if currently viewing this strategy
    if (currentDetailStrategy === cardName) {
        renderModalContent(strategyMap.get(cardName));
    }

    updateActiveStrategiesCount();
}

function updateActiveStrategiesCount() {
    let runningCount = 0;
    let totalCount = STRATEGIES_LIST.length;

    strategyMap.forEach(s => {
        if (!s.status || (!s.status.includes("DISABLED") && !s.status.includes("IDLE"))) {
            runningCount++;
        }
    });

    const el = document.getElementById("val-active-strats");
    if (el) {
        el.textContent = `${runningCount} / ${totalCount} Active`;
    }
}

// Open Strategy Detail Modal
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

        document.getElementById("detail-pos-entry").textContent = data.position.entry_price ? data.position.entry_price.toFixed(2) : "N/A";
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

    // Filter trades history for this strategy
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

// Fetch REST Account Status
async function fetchAccountStatus() {
    try {
        const res = await fetch("/api/status");
        if (!res.ok) return;
        const data = await res.json();

        document.getElementById("account-id").textContent = `#${data.account_id}`;
        document.getElementById("account-server").textContent = data.server;

        document.getElementById("val-balance").textContent = `$${data.balance.toFixed(2)}`;
        document.getElementById("val-equity").textContent = `$${data.equity.toFixed(2)}`;

        if (data.engine_time) {
            document.getElementById("heartbeat-time").textContent = data.engine_time;
        }

        const profitEl = document.getElementById("val-profit");
        profitEl.textContent = `$${data.profit >= 0 ? "+" : ""}${data.profit.toFixed(2)}`;
        profitEl.className = `kpi-value ${data.profit > 0 ? "positive" : data.profit < 0 ? "negative" : "neutral"}`;
    } catch (e) {
        console.error("Failed to fetch account status", e);
    }
}

// Render active positions array to DOM table
function renderActivePositions(positions) {
    const tbody = document.getElementById("positions-table-body");
    document.getElementById("open-positions-count").textContent = `${positions.length} Open`;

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

// Fetch REST Active Positions (Strictly Filtered to Engine Magic Numbers)
async function fetchActivePositions() {
    try {
        const res = await fetch("/api/positions");
        if (!res.ok) return;
        const positions = await res.json();
        renderActivePositions(positions);
    } catch (e) {
        console.error("Failed to fetch active positions", e);
    }
}

// Fetch REST Trade History
async function fetchTradeHistory() {
    try {
        const res = await fetch("/api/trades");
        if (!res.ok) return;
        const trades = await res.json();
        allTradesHistory = trades;

        const tbody = document.getElementById("trades-table-body");
        document.getElementById("trade-history-count").textContent = `${trades.length} Logged`;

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

// Initialize Real-Time SSE Stream
function initSSEStream() {
    const eventSource = new EventSource("/api/stream");

    eventSource.addEventListener("init", (e) => {
        const data = JSON.parse(e.data);
        data.forEach(strat => updateStrategyCard(strat));
    });

    eventSource.addEventListener("strategy_update", (e) => {
        const data = JSON.parse(e.data);
        updateStrategyCard(data);
    });

    eventSource.addEventListener("positions_update", (e) => {
        const positions = JSON.parse(e.data);
        renderActivePositions(positions);
    });

    eventSource.onerror = (e) => {
        console.warn("SSE connection error, retrying...", e);
    };
}

// Setup Floating Action Button & Sliding Drawer Handlers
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
            } else if (overlay.classList.contains("active")) {
                closeOverlay();
            }
        }
    });
}

// Sub-second Heartbeat Timer update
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
    initSSEStream();

    fetchStrategies();
    fetchAccountStatus();
    fetchActivePositions();
    fetchTradeHistory();

    setInterval(fetchStrategies, 2000);
    setInterval(fetchAccountStatus, 2000);
    setInterval(fetchActivePositions, 1000);
    setInterval(fetchTradeHistory, 3000);
});
