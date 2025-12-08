/**
 * Status bar component for AutoFix.
 *
 * Shows current status in the VS Code status bar with
 * queue size, success rate, and quick toggle functionality.
 */

import * as vscode from 'vscode';
import { AutoFixAPI, AutoFixStatus } from './api';

/**
 * Status bar item for AutoFix integration.
 */
export class AutoFixStatusBar {
    private statusBarItem: vscode.StatusBarItem;
    private api: AutoFixAPI;
    private pollInterval: NodeJS.Timeout | null = null;
    private lastStatus: AutoFixStatus | null = null;

    constructor(api: AutoFixAPI) {
        this.api = api;

        // Create status bar item on the right side
        this.statusBarItem = vscode.window.createStatusBarItem(
            vscode.StatusBarAlignment.Right,
            100
        );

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
    startPolling(): void {
        const config = vscode.workspace.getConfiguration('autofix');
        const interval = config.get<number>('pollInterval', 5000);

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
    stopPolling(): void {
        if (this.pollInterval) {
            clearInterval(this.pollInterval);
            this.pollInterval = null;
        }
    }

    /**
     * Update the status bar with current status.
     */
    async update(): Promise<void> {
        try {
            const status = await this.api.getStatus();
            this.lastStatus = status;
            this.render(status);
        } catch (error) {
            this.renderOffline();
        }
    }

    /**
     * Render the status bar based on current status.
     */
    private render(status: AutoFixStatus): void {
        const config = vscode.workspace.getConfiguration('autofix');
        const enabled = config.get<boolean>('enabled', true);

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
            } else if (status.queueSize > 0) {
                // Items in queue
                text = `$(clock) AutoFix (${status.queueSize})`;
                tooltip = `${status.queueSize} fix(es) pending`;
            } else {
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
        } else {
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
    private renderOffline(): void {
        this.statusBarItem.text = '$(warning) AutoFix Offline';
        this.statusBarItem.backgroundColor = new vscode.ThemeColor('statusBarItem.errorBackground');
        this.statusBarItem.tooltip = 'Cannot connect to AutoFix dashboard. Check if it is running.';
    }

    /**
     * Get the status bar item for disposal.
     */
    getStatusBarItem(): vscode.StatusBarItem {
        return this.statusBarItem;
    }

    /**
     * Get the last known status.
     */
    getLastStatus(): AutoFixStatus | null {
        return this.lastStatus;
    }

    /**
     * Dispose of resources.
     */
    dispose(): void {
        this.stopPolling();
        this.statusBarItem.dispose();
    }
}
