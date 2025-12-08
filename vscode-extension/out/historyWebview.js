"use strict";
/**
 * Webview panel for detailed fix history.
 *
 * Provides a rich interface for viewing, filtering, and analyzing
 * fix history with sorting, filtering, and statistics.
 */
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.HistoryWebviewPanel = void 0;
const vscode = __importStar(require("vscode"));
/**
 * Manages the fix history webview panel.
 */
class HistoryWebviewPanel {
    /**
     * Create or show the history panel.
     */
    static createOrShow(extensionUri, api) {
        const column = vscode.window.activeTextEditor
            ? vscode.window.activeTextEditor.viewColumn
            : undefined;
        // If panel exists, show it
        if (HistoryWebviewPanel.currentPanel) {
            HistoryWebviewPanel.currentPanel.panel.reveal(column);
            HistoryWebviewPanel.currentPanel.refresh();
            return;
        }
        // Create new panel
        const panel = vscode.window.createWebviewPanel(HistoryWebviewPanel.viewType, 'AutoFix History', column || vscode.ViewColumn.One, {
            enableScripts: true,
            retainContextWhenHidden: true,
            localResourceRoots: [vscode.Uri.joinPath(extensionUri, 'resources')]
        });
        HistoryWebviewPanel.currentPanel = new HistoryWebviewPanel(panel, extensionUri, api);
    }
    constructor(panel, extensionUri, api) {
        this.disposables = [];
        this.refreshInterval = null;
        this.panel = panel;
        this.extensionUri = extensionUri;
        this.api = api;
        // Set initial HTML content
        this.updateContent();
        // Start auto-refresh
        this.startAutoRefresh();
        // Listen for disposal
        this.panel.onDidDispose(() => this.dispose(), null, this.disposables);
        // Handle messages from the webview
        this.panel.webview.onDidReceiveMessage(async (message) => {
            switch (message.command) {
                case 'refresh':
                    await this.refresh();
                    break;
                case 'openFile': {
                    const doc = await vscode.workspace.openTextDocument(message.filePath);
                    await vscode.window.showTextDocument(doc);
                    break;
                }
                case 'exportCsv':
                    await this.exportToCsv();
                    break;
                case 'openDashboard': {
                    const config = vscode.workspace.getConfiguration('autofix');
                    const apiUrl = config.get('apiUrl', 'http://localhost:8080');
                    vscode.env.openExternal(vscode.Uri.parse(apiUrl));
                    break;
                }
            }
        }, null, this.disposables);
    }
    /**
     * Start auto-refresh interval.
     */
    startAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        // Refresh every 30 seconds
        this.refreshInterval = setInterval(() => {
            this.refresh();
        }, 30000);
    }
    /**
     * Refresh the panel content.
     */
    async refresh() {
        await this.updateContent();
    }
    /**
     * Update the webview content.
     */
    async updateContent() {
        const events = await this.api.getRecentEvents(100);
        const stats = await this.calculateStats(events);
        const metricsBySeverity = await this.api.getMetricsBySeverity();
        const metricsByModel = await this.api.getMetricsByModel();
        this.panel.webview.html = this.getHtmlContent(events, stats, metricsBySeverity, metricsByModel);
    }
    /**
     * Calculate statistics from events.
     */
    async calculateStats(events) {
        const now = Date.now();
        const oneHourAgo = now - (60 * 60 * 1000);
        const oneDayAgo = now - (24 * 60 * 60 * 1000);
        const successful = events.filter(e => e.success).length;
        const failed = events.filter(e => !e.success).length;
        const total = events.length;
        const durations = events.filter(e => e.duration > 0).map(e => e.duration);
        const avgDuration = durations.length > 0
            ? durations.reduce((a, b) => a + b, 0) / durations.length
            : 0;
        const lastHour = events.filter(e => {
            const ts = new Date(e.timestamp).getTime();
            return ts >= oneHourAgo;
        }).length;
        const lastDay = events.filter(e => {
            const ts = new Date(e.timestamp).getTime();
            return ts >= oneDayAgo;
        }).length;
        return {
            total,
            successful,
            failed,
            successRate: total > 0 ? (successful / total) * 100 : 0,
            avgDuration,
            lastHour,
            lastDay
        };
    }
    /**
     * Export history to CSV.
     */
    async exportToCsv() {
        const events = await this.api.getRecentEvents(1000);
        if (events.length === 0) {
            vscode.window.showWarningMessage('No events to export');
            return;
        }
        // Build CSV content
        const headers = ['Timestamp', 'File', 'Severity', 'Success', 'Duration (s)', 'Model', 'Template'];
        const rows = events.map(e => [
            e.timestamp,
            e.file_path,
            `SEV-${e.severity}`,
            e.success ? 'Yes' : 'No',
            e.duration?.toFixed(2) || '0.00',
            e.model || 'unknown',
            e.template || 'unknown'
        ]);
        const csvContent = [
            headers.join(','),
            ...rows.map(row => row.map(cell => `"${cell}"`).join(','))
        ].join('\n');
        // Prompt for save location
        const uri = await vscode.window.showSaveDialog({
            defaultUri: vscode.Uri.file('autofix_history.csv'),
            filters: {
                'CSV files': ['csv'],
                'All files': ['*']
            }
        });
        if (uri) {
            await vscode.workspace.fs.writeFile(uri, Buffer.from(csvContent, 'utf-8'));
            vscode.window.showInformationMessage(`Exported ${events.length} events to ${uri.fsPath}`);
        }
    }
    /**
     * Generate HTML content for the webview.
     */
    getHtmlContent(events, stats, metricsBySeverity, metricsByModel) {
        const nonce = this.getNonce();
        // Generate event rows
        const eventRows = events.map(e => {
            const statusClass = e.success ? 'success' : 'failed';
            const statusIcon = e.success ? '&#10003;' : '&#10007;';
            const duration = e.duration?.toFixed(2) || '0.00';
            return `
                <tr class="${statusClass}" data-file="${this.escapeHtml(e.file_path)}" data-severity="${e.severity}">
                    <td class="status-cell"><span class="status-icon ${statusClass}">${statusIcon}</span></td>
                    <td class="file-cell">
                        <a href="#" onclick="openFile('${this.escapeHtml(e.file_path)}')" title="${this.escapeHtml(e.file_path)}">
                            ${this.escapeHtml(this.getFileName(e.file_path))}
                        </a>
                    </td>
                    <td class="severity-cell sev-${e.severity}">SEV-${e.severity}</td>
                    <td class="timestamp-cell">${this.formatTimestamp(e.timestamp)}</td>
                    <td class="duration-cell">${duration}s</td>
                    <td class="model-cell">${this.escapeHtml(e.model || 'unknown')}</td>
                    <td class="template-cell">${this.escapeHtml(e.template || 'default')}</td>
                </tr>
            `;
        }).join('');
        // Generate severity breakdown
        const severityBreakdown = Object.entries(metricsBySeverity || {}).map(([sev, data]) => {
            const rate = data?.success_rate || 0;
            return `<div class="metric-item"><span class="metric-label">SEV-${sev}:</span> <span class="metric-value">${rate.toFixed(1)}%</span></div>`;
        }).join('') || '<div class="metric-item">No data available</div>';
        // Generate model breakdown
        const modelBreakdown = Object.entries(metricsByModel || {}).map(([model, data]) => {
            const rate = data?.success_rate || 0;
            return `<div class="metric-item"><span class="metric-label">${model}:</span> <span class="metric-value">${rate.toFixed(1)}%</span></div>`;
        }).join('') || '<div class="metric-item">No data available</div>';
        return `<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}';">
    <title>AutoFix History</title>
    <style nonce="${nonce}">
        :root {
            --success-color: #4caf50;
            --failed-color: #f44336;
            --warning-color: #ff9800;
            --info-color: #2196f3;
            --border-color: var(--vscode-panel-border);
            --bg-color: var(--vscode-editor-background);
            --fg-color: var(--vscode-editor-foreground);
            --hover-bg: var(--vscode-list-hoverBackground);
            --selected-bg: var(--vscode-list-activeSelectionBackground);
        }

        * {
            box-sizing: border-box;
        }

        body {
            font-family: var(--vscode-font-family);
            font-size: var(--vscode-font-size);
            color: var(--fg-color);
            background-color: var(--bg-color);
            margin: 0;
            padding: 16px;
        }

        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            padding-bottom: 16px;
            border-bottom: 1px solid var(--border-color);
        }

        .header h1 {
            margin: 0;
            font-size: 1.5em;
            font-weight: 500;
        }

        .header-actions {
            display: flex;
            gap: 8px;
        }

        .btn {
            background: var(--vscode-button-background);
            color: var(--vscode-button-foreground);
            border: none;
            padding: 6px 12px;
            cursor: pointer;
            border-radius: 3px;
            font-size: 13px;
        }

        .btn:hover {
            background: var(--vscode-button-hoverBackground);
        }

        .btn-secondary {
            background: var(--vscode-button-secondaryBackground);
            color: var(--vscode-button-secondaryForeground);
        }

        .btn-secondary:hover {
            background: var(--vscode-button-secondaryHoverBackground);
        }

        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }

        .stat-card {
            background: var(--vscode-input-background);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 16px;
            text-align: center;
        }

        .stat-value {
            font-size: 2em;
            font-weight: bold;
            margin-bottom: 4px;
        }

        .stat-value.success { color: var(--success-color); }
        .stat-value.failed { color: var(--failed-color); }
        .stat-value.rate { color: var(--info-color); }

        .stat-label {
            font-size: 0.85em;
            opacity: 0.8;
        }

        .breakdown-section {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }

        .breakdown-card {
            background: var(--vscode-input-background);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 16px;
        }

        .breakdown-card h3 {
            margin: 0 0 12px 0;
            font-size: 1em;
            font-weight: 500;
        }

        .metric-item {
            display: flex;
            justify-content: space-between;
            padding: 4px 0;
            border-bottom: 1px solid var(--border-color);
        }

        .metric-item:last-child {
            border-bottom: none;
        }

        .filter-bar {
            display: flex;
            gap: 12px;
            margin-bottom: 16px;
            flex-wrap: wrap;
        }

        .filter-group {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .filter-group label {
            font-size: 0.9em;
        }

        select, input[type="text"] {
            background: var(--vscode-input-background);
            color: var(--vscode-input-foreground);
            border: 1px solid var(--vscode-input-border);
            padding: 4px 8px;
            border-radius: 3px;
        }

        .table-container {
            overflow-x: auto;
            border: 1px solid var(--border-color);
            border-radius: 6px;
        }

        table {
            width: 100%;
            border-collapse: collapse;
        }

        th, td {
            padding: 10px 12px;
            text-align: left;
            border-bottom: 1px solid var(--border-color);
        }

        th {
            background: var(--vscode-input-background);
            font-weight: 500;
            position: sticky;
            top: 0;
            cursor: pointer;
        }

        th:hover {
            background: var(--hover-bg);
        }

        tr:hover {
            background: var(--hover-bg);
        }

        tr.success td:first-child { border-left: 3px solid var(--success-color); }
        tr.failed td:first-child { border-left: 3px solid var(--failed-color); }

        .status-icon {
            font-weight: bold;
        }
        .status-icon.success { color: var(--success-color); }
        .status-icon.failed { color: var(--failed-color); }

        .file-cell a {
            color: var(--vscode-textLink-foreground);
            text-decoration: none;
        }
        .file-cell a:hover {
            text-decoration: underline;
        }

        .severity-cell {
            font-weight: 500;
        }
        .sev-1, .sev-2 { color: var(--failed-color); }
        .sev-3, .sev-4 { color: var(--warning-color); }
        .sev-5, .sev-6 { color: var(--info-color); }

        .timestamp-cell {
            font-size: 0.9em;
            opacity: 0.9;
        }

        .empty-state {
            text-align: center;
            padding: 40px;
            opacity: 0.7;
        }

        .hidden {
            display: none !important;
        }

        .last-updated {
            font-size: 0.85em;
            opacity: 0.7;
            margin-top: 16px;
            text-align: right;
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>AutoFix History</h1>
        <div class="header-actions">
            <button class="btn btn-secondary" onclick="exportCsv()">Export CSV</button>
            <button class="btn btn-secondary" onclick="openDashboard()">Open Dashboard</button>
            <button class="btn" onclick="refresh()">Refresh</button>
        </div>
    </div>

    <div class="stats-grid">
        <div class="stat-card">
            <div class="stat-value">${stats.total}</div>
            <div class="stat-label">Total Fixes</div>
        </div>
        <div class="stat-card">
            <div class="stat-value success">${stats.successful}</div>
            <div class="stat-label">Successful</div>
        </div>
        <div class="stat-card">
            <div class="stat-value failed">${stats.failed}</div>
            <div class="stat-label">Failed</div>
        </div>
        <div class="stat-card">
            <div class="stat-value rate">${stats.successRate.toFixed(1)}%</div>
            <div class="stat-label">Success Rate</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">${stats.avgDuration.toFixed(2)}s</div>
            <div class="stat-label">Avg Duration</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">${stats.lastHour}</div>
            <div class="stat-label">Last Hour</div>
        </div>
    </div>

    <div class="breakdown-section">
        <div class="breakdown-card">
            <h3>Success Rate by Severity</h3>
            ${severityBreakdown}
        </div>
        <div class="breakdown-card">
            <h3>Success Rate by Model</h3>
            ${modelBreakdown}
        </div>
    </div>

    <div class="filter-bar">
        <div class="filter-group">
            <label>Status:</label>
            <select id="statusFilter" onchange="applyFilters()">
                <option value="all">All</option>
                <option value="success">Successful</option>
                <option value="failed">Failed</option>
            </select>
        </div>
        <div class="filter-group">
            <label>Severity:</label>
            <select id="severityFilter" onchange="applyFilters()">
                <option value="all">All</option>
                <option value="1">SEV-1</option>
                <option value="2">SEV-2</option>
                <option value="3">SEV-3</option>
                <option value="4">SEV-4</option>
                <option value="5">SEV-5</option>
                <option value="6">SEV-6</option>
            </select>
        </div>
        <div class="filter-group">
            <label>Search:</label>
            <input type="text" id="searchFilter" placeholder="Filter by filename..." oninput="applyFilters()">
        </div>
    </div>

    <div class="table-container">
        <table id="historyTable">
            <thead>
                <tr>
                    <th onclick="sortTable(0)">Status</th>
                    <th onclick="sortTable(1)">File</th>
                    <th onclick="sortTable(2)">Severity</th>
                    <th onclick="sortTable(3)">Timestamp</th>
                    <th onclick="sortTable(4)">Duration</th>
                    <th onclick="sortTable(5)">Model</th>
                    <th onclick="sortTable(6)">Template</th>
                </tr>
            </thead>
            <tbody>
                ${eventRows || '<tr class="empty-state"><td colspan="7">No fix history available</td></tr>'}
            </tbody>
        </table>
    </div>

    <div class="last-updated">
        Last updated: ${new Date().toLocaleString()}
    </div>

    <script nonce="${nonce}">
        const vscode = acquireVsCodeApi();

        function refresh() {
            vscode.postMessage({ command: 'refresh' });
        }

        function openFile(filePath) {
            vscode.postMessage({ command: 'openFile', filePath: filePath });
        }

        function exportCsv() {
            vscode.postMessage({ command: 'exportCsv' });
        }

        function openDashboard() {
            vscode.postMessage({ command: 'openDashboard' });
        }

        function applyFilters() {
            const statusFilter = document.getElementById('statusFilter').value;
            const severityFilter = document.getElementById('severityFilter').value;
            const searchFilter = document.getElementById('searchFilter').value.toLowerCase();

            const rows = document.querySelectorAll('#historyTable tbody tr[data-file]');

            rows.forEach(row => {
                let show = true;

                // Status filter
                if (statusFilter !== 'all') {
                    const isSuccess = row.classList.contains('success');
                    if (statusFilter === 'success' && !isSuccess) show = false;
                    if (statusFilter === 'failed' && isSuccess) show = false;
                }

                // Severity filter
                if (severityFilter !== 'all') {
                    const rowSeverity = row.getAttribute('data-severity');
                    if (rowSeverity !== severityFilter) show = false;
                }

                // Search filter
                if (searchFilter) {
                    const filePath = row.getAttribute('data-file').toLowerCase();
                    if (!filePath.includes(searchFilter)) show = false;
                }

                row.classList.toggle('hidden', !show);
            });
        }

        let sortDirection = {};

        function sortTable(columnIndex) {
            const table = document.getElementById('historyTable');
            const tbody = table.querySelector('tbody');
            const rows = Array.from(tbody.querySelectorAll('tr[data-file]'));

            // Toggle sort direction
            sortDirection[columnIndex] = !sortDirection[columnIndex];
            const ascending = sortDirection[columnIndex];

            rows.sort((a, b) => {
                const aValue = a.cells[columnIndex].textContent.trim();
                const bValue = b.cells[columnIndex].textContent.trim();

                // Handle numeric sorting for duration
                if (columnIndex === 4) {
                    const aNum = parseFloat(aValue);
                    const bNum = parseFloat(bValue);
                    return ascending ? aNum - bNum : bNum - aNum;
                }

                // Handle severity sorting
                if (columnIndex === 2) {
                    const aNum = parseInt(aValue.replace('SEV-', ''));
                    const bNum = parseInt(bValue.replace('SEV-', ''));
                    return ascending ? aNum - bNum : bNum - aNum;
                }

                // String comparison for other columns
                return ascending
                    ? aValue.localeCompare(bValue)
                    : bValue.localeCompare(aValue);
            });

            // Re-append sorted rows
            rows.forEach(row => tbody.appendChild(row));
        }
    </script>
</body>
</html>`;
    }
    /**
     * Generate a nonce for CSP.
     */
    getNonce() {
        let text = '';
        const possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
        for (let i = 0; i < 32; i++) {
            text += possible.charAt(Math.floor(Math.random() * possible.length));
        }
        return text;
    }
    /**
     * Escape HTML special characters.
     */
    escapeHtml(text) {
        return text
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }
    /**
     * Get filename from path.
     */
    getFileName(filePath) {
        return filePath.split(/[/\\]/).pop() || filePath;
    }
    /**
     * Format timestamp for display.
     */
    formatTimestamp(timestamp) {
        try {
            const date = new Date(timestamp);
            return date.toLocaleString();
        }
        catch {
            return timestamp;
        }
    }
    /**
     * Dispose of the panel.
     */
    dispose() {
        HistoryWebviewPanel.currentPanel = undefined;
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        this.panel.dispose();
        while (this.disposables.length) {
            const disposable = this.disposables.pop();
            if (disposable) {
                disposable.dispose();
            }
        }
    }
}
exports.HistoryWebviewPanel = HistoryWebviewPanel;
HistoryWebviewPanel.viewType = 'autofix.historyPanel';
//# sourceMappingURL=historyWebview.js.map