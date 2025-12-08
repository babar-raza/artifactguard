"use strict";
/**
 * Status bar component for AutoFix.
 *
 * Shows current status in the VS Code status bar with
 * queue size, success rate, and quick toggle functionality.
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
exports.AutoFixStatusBar = void 0;
const vscode = __importStar(require("vscode"));
/**
 * Status bar item for AutoFix integration.
 */
class AutoFixStatusBar {
    constructor(api) {
        this.pollInterval = null;
        this.lastStatus = null;
        this.api = api;
        // Create status bar item on the right side
        this.statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
        this.statusBarItem.command = 'autofix.toggle';
        this.statusBarItem.show();
        // Initial update
        this.update();
        // Start polling
        this.startPolling();
    }
    /**
     * Start polling for status updates.
     */
    startPolling() {
        const config = vscode.workspace.getConfiguration('autofix');
        const interval = config.get('pollInterval', 5000);
        if (this.pollInterval) {
            clearInterval(this.pollInterval);
        }
        this.pollInterval = setInterval(() => {
            this.update();
        }, interval);
    }
    /**
     * Stop polling for status updates.
     */
    stopPolling() {
        if (this.pollInterval) {
            clearInterval(this.pollInterval);
            this.pollInterval = null;
        }
    }
    /**
     * Update the status bar with current status.
     */
    async update() {
        try {
            const status = await this.api.getStatus();
            this.lastStatus = status;
            this.render(status);
        }
        catch (error) {
            this.renderOffline();
        }
    }
    /**
     * Render the status bar based on current status.
     */
    render(status) {
        const config = vscode.workspace.getConfiguration('autofix');
        const enabled = config.get('enabled', true);
        if (!enabled) {
            this.statusBarItem.text = '$(x) AutoFix Disabled';
            this.statusBarItem.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
            this.statusBarItem.tooltip = 'Click to enable AutoFix';
            return;
        }
        // Check if online
        if (!status.enabled && status.queueSize === 0 && status.totalAttempts === 0) {
            this.renderOffline();
            return;
        }
        // Build status text
        let text = '';
        let tooltip = '';
        if (status.enabled) {
            if (status.processingCount > 0) {
                // Currently processing
                text = `$(sync~spin) AutoFix`;
                if (status.queueSize > 0) {
                    text += ` (${status.queueSize})`;
                }
                tooltip = `Processing ${status.processingCount} fix(es)`;
            }
            else if (status.queueSize > 0) {
                // Items in queue
                text = `$(clock) AutoFix (${status.queueSize})`;
                tooltip = `${status.queueSize} fix(es) pending`;
            }
            else {
                // Idle
                text = '$(check) AutoFix';
                tooltip = 'AutoFix is running';
            }
            // Add success rate to tooltip
            if (status.totalAttempts > 0) {
                tooltip += `\nSuccess rate: ${status.successRate.toFixed(1)}% (${status.totalAttempts} attempts)`;
            }
            // Add last fix info
            if (status.lastFix) {
                const icon = status.lastFix.success ? '$(check)' : '$(x)';
                tooltip += `\nLast fix: ${status.lastFix.file} ${icon}`;
            }
            this.statusBarItem.backgroundColor = undefined;
        }
        else {
            text = '$(x) AutoFix Off';
            tooltip = 'Click to enable AutoFix';
            this.statusBarItem.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
        }
        this.statusBarItem.text = text;
        this.statusBarItem.tooltip = tooltip;
    }
    /**
     * Render offline status.
     */
    renderOffline() {
        this.statusBarItem.text = '$(warning) AutoFix Offline';
        this.statusBarItem.backgroundColor = new vscode.ThemeColor('statusBarItem.errorBackground');
        this.statusBarItem.tooltip = 'Cannot connect to AutoFix dashboard. Check if it is running.';
    }
    /**
     * Get the status bar item for disposal.
     */
    getStatusBarItem() {
        return this.statusBarItem;
    }
    /**
     * Get the last known status.
     */
    getLastStatus() {
        return this.lastStatus;
    }
    /**
     * Dispose of resources.
     */
    dispose() {
        this.stopPolling();
        this.statusBarItem.dispose();
    }
}
exports.AutoFixStatusBar = AutoFixStatusBar;
//# sourceMappingURL=statusBar.js.map