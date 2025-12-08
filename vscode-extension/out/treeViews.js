"use strict";
/**
 * Tree view providers for the AutoFix sidebar.
 *
 * Provides views for pending fixes and recent fix history.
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
exports.RecentFixesProvider = exports.PendingFixesProvider = void 0;
const vscode = __importStar(require("vscode"));
const path = __importStar(require("path"));
/**
 * Tree item for a pending fix.
 */
class PendingFixItem extends vscode.TreeItem {
    constructor(fix) {
        super(path.basename(fix.file_path), vscode.TreeItemCollapsibleState.None);
        this.fix = fix;
        this.description = `SEV-${fix.severity} • ${fix.violation_type}`;
        this.tooltip = new vscode.MarkdownString(`**File:** ${fix.file_path}\n\n` +
            `**Severity:** ${fix.severity}\n\n` +
            `**Violation:** ${fix.violation_type}\n\n` +
            `**Status:** ${fix.status}`);
        // Set icon based on status
        if (fix.status === 'processing') {
            this.iconPath = new vscode.ThemeIcon('sync~spin');
        }
        else {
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
    constructor(event) {
        super(event.file_path, vscode.TreeItemCollapsibleState.None);
        this.event = event;
        const status = event.success ? 'Success' : 'Failed';
        const duration = event.duration?.toFixed(2) || '0.00';
        this.description = `${status} • ${duration}s`;
        this.tooltip = new vscode.MarkdownString(`**File:** ${event.file_path}\n\n` +
            `**Time:** ${event.timestamp}\n\n` +
            `**Severity:** SEV-${event.severity}\n\n` +
            `**Status:** ${status}\n\n` +
            `**Duration:** ${duration}s\n\n` +
            `**Model:** ${event.model || 'unknown'}\n\n` +
            `**Template:** ${event.template || 'unknown'}`);
        // Set icon based on success
        if (event.success) {
            this.iconPath = new vscode.ThemeIcon('check', new vscode.ThemeColor('testing.iconPassed'));
        }
        else {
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
    constructor(message) {
        super(message, vscode.TreeItemCollapsibleState.None);
        this.contextValue = 'message';
    }
}
/**
 * Tree data provider for pending fixes.
 */
class PendingFixesProvider {
    constructor(api) {
        this.api = api;
        this._onDidChangeTreeData = new vscode.EventEmitter();
        this.onDidChangeTreeData = this._onDidChangeTreeData.event;
        this.pendingFixes = [];
        this.refresh();
    }
    /**
     * Refresh the tree view.
     */
    async refresh() {
        try {
            this.pendingFixes = await this.api.getPendingFixes();
        }
        catch {
            this.pendingFixes = [];
        }
        this._onDidChangeTreeData.fire();
    }
    /**
     * Get tree item for display.
     */
    getTreeItem(element) {
        return element;
    }
    /**
     * Get children for tree node.
     */
    async getChildren(element) {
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
exports.PendingFixesProvider = PendingFixesProvider;
/**
 * Tree data provider for recent fixes.
 */
class RecentFixesProvider {
    constructor(api) {
        this.api = api;
        this._onDidChangeTreeData = new vscode.EventEmitter();
        this.onDidChangeTreeData = this._onDidChangeTreeData.event;
        this.recentFixes = [];
        this.refresh();
    }
    /**
     * Refresh the tree view.
     */
    async refresh() {
        try {
            this.recentFixes = await this.api.getRecentEvents(20);
        }
        catch {
            this.recentFixes = [];
        }
        this._onDidChangeTreeData.fire();
    }
    /**
     * Get tree item for display.
     */
    getTreeItem(element) {
        return element;
    }
    /**
     * Get children for tree node.
     */
    async getChildren(element) {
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
exports.RecentFixesProvider = RecentFixesProvider;
//# sourceMappingURL=treeViews.js.map