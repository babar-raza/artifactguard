/**
 * Tree view providers for the AutoFix sidebar.
 *
 * Provides views for pending fixes and recent fix history.
 */

import * as vscode from 'vscode';
import * as path from 'path';
import { AutoFixAPI, PendingFix, FixEvent } from './api';

/**
 * Tree item for a pending fix.
 */
class PendingFixItem extends vscode.TreeItem {
    constructor(
        public readonly fix: PendingFix
    ) {
        super(path.basename(fix.file_path), vscode.TreeItemCollapsibleState.None);

        this.description = `SEV-${fix.severity} • ${fix.violation_type}`;
        this.tooltip = new vscode.MarkdownString(
            `**File:** ${fix.file_path}\n\n` +
            `**Severity:** ${fix.severity}\n\n` +
            `**Violation:** ${fix.violation_type}\n\n` +
            `**Status:** ${fix.status}`
        );

        // Set icon based on status
        if (fix.status === 'processing') {
            this.iconPath = new vscode.ThemeIcon('sync~spin');
        } else {
            this.iconPath = new vscode.ThemeIcon('clock');
        }

        // Set context value for context menu
        this.contextValue = 'pendingFix';

        // Command to open the file
        this.command = {
            command: 'autofix.openFile',
            title: 'Open File',
            arguments: [fix.file_path]
        };
    }
}

/**
 * Tree item for a recent fix event.
 */
class RecentFixItem extends vscode.TreeItem {
    constructor(
        public readonly event: FixEvent
    ) {
        super(event.file_path, vscode.TreeItemCollapsibleState.None);

        const status = event.success ? 'Success' : 'Failed';
        const duration = event.duration?.toFixed(2) || '0.00';

        this.description = `${status} • ${duration}s`;
        this.tooltip = new vscode.MarkdownString(
            `**File:** ${event.file_path}\n\n` +
            `**Time:** ${event.timestamp}\n\n` +
            `**Severity:** SEV-${event.severity}\n\n` +
            `**Status:** ${status}\n\n` +
            `**Duration:** ${duration}s\n\n` +
            `**Model:** ${event.model || 'unknown'}\n\n` +
            `**Template:** ${event.template || 'unknown'}`
        );

        // Set icon based on success
        if (event.success) {
            this.iconPath = new vscode.ThemeIcon('check', new vscode.ThemeColor('testing.iconPassed'));
        } else {
            this.iconPath = new vscode.ThemeIcon('x', new vscode.ThemeColor('testing.iconFailed'));
        }

        // Set context value for context menu
        this.contextValue = 'recentFix';

        // Command to open the file
        this.command = {
            command: 'autofix.openFile',
            title: 'Open File',
            arguments: [event.file_path]
        };
    }
}

/**
 * Message item for empty states.
 */
class MessageItem extends vscode.TreeItem {
    constructor(message: string) {
        super(message, vscode.TreeItemCollapsibleState.None);
        this.contextValue = 'message';
    }
}

/**
 * Tree data provider for pending fixes.
 */
export class PendingFixesProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
    private _onDidChangeTreeData = new vscode.EventEmitter<vscode.TreeItem | undefined | null | void>();
    readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    private pendingFixes: PendingFix[] = [];

    constructor(private api: AutoFixAPI) {
        this.refresh();
    }

    /**
     * Refresh the tree view.
     */
    async refresh(): Promise<void> {
        try {
            this.pendingFixes = await this.api.getPendingFixes();
        } catch {
            this.pendingFixes = [];
        }
        this._onDidChangeTreeData.fire();
    }

    /**
     * Get tree item for display.
     */
    getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
        return element;
    }

    /**
     * Get children for tree node.
     */
    async getChildren(element?: vscode.TreeItem): Promise<vscode.TreeItem[]> {
        if (element) {
            return [];
        }

        // Check if API is online
        const isOnline = await this.api.isOnline();
        if (!isOnline) {
            return [new MessageItem('$(warning) Dashboard offline')];
        }

        if (this.pendingFixes.length === 0) {
            return [new MessageItem('$(check) No pending fixes')];
        }

        return this.pendingFixes.map(fix => new PendingFixItem(fix));
    }
}

/**
 * Tree data provider for recent fixes.
 */
export class RecentFixesProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
    private _onDidChangeTreeData = new vscode.EventEmitter<vscode.TreeItem | undefined | null | void>();
    readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    private recentFixes: FixEvent[] = [];

    constructor(private api: AutoFixAPI) {
        this.refresh();
    }

    /**
     * Refresh the tree view.
     */
    async refresh(): Promise<void> {
        try {
            this.recentFixes = await this.api.getRecentEvents(20);
        } catch {
            this.recentFixes = [];
        }
        this._onDidChangeTreeData.fire();
    }

    /**
     * Get tree item for display.
     */
    getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
        return element;
    }

    /**
     * Get children for tree node.
     */
    async getChildren(element?: vscode.TreeItem): Promise<vscode.TreeItem[]> {
        if (element) {
            return [];
        }

        // Check if API is online
        const isOnline = await this.api.isOnline();
        if (!isOnline) {
            return [new MessageItem('$(warning) Dashboard offline')];
        }

        if (this.recentFixes.length === 0) {
            return [new MessageItem('$(info) No recent fixes')];
        }

        return this.recentFixes.map(event => new RecentFixItem(event));
    }
}
