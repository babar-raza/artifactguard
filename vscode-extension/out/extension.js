"use strict";
/**
 * AutoFix Companion VSCode Extension
 *
 * Provides real-time status, controls, and fix review for the
 * ArtifactGuard auto-fix system directly within VS Code.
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
exports.activate = activate;
exports.deactivate = deactivate;
const vscode = __importStar(require("vscode"));
const api_1 = require("./api");
const statusBar_1 = require("./statusBar");
const treeViews_1 = require("./treeViews");
const gutterDecorations_1 = require("./gutterDecorations");
const historyWebview_1 = require("./historyWebview");
let api;
let statusBar;
let pendingFixesProvider;
let recentFixesProvider;
let gutterDecorationManager;
let pendingFixDiagnostics;
/**
 * Activate the extension.
 */
function activate(context) {
    console.log('AutoFix Companion is now active');
    // Initialize API client
    api = new api_1.AutoFixAPI();
    // Initialize status bar
    statusBar = new statusBar_1.AutoFixStatusBar(api);
    context.subscriptions.push(statusBar.getStatusBarItem());
    // Initialize tree view providers
    pendingFixesProvider = new treeViews_1.PendingFixesProvider(api);
    recentFixesProvider = new treeViews_1.RecentFixesProvider(api);
    // Register tree views
    context.subscriptions.push(vscode.window.registerTreeDataProvider('autofix.pendingFixes', pendingFixesProvider));
    context.subscriptions.push(vscode.window.registerTreeDataProvider('autofix.recentFixes', recentFixesProvider));
    // Initialize gutter decorations (Gap Fix 13 - pending review indicators)
    gutterDecorationManager = new gutterDecorations_1.GutterDecorationManager(api);
    context.subscriptions.push({ dispose: () => gutterDecorationManager.dispose() });
    // Initialize pending fix diagnostics (shows in Problems panel)
    pendingFixDiagnostics = new gutterDecorations_1.PendingFixDiagnostics(api);
    context.subscriptions.push({ dispose: () => pendingFixDiagnostics.dispose() });
    // Register commands
    registerCommands(context);
    // Watch for configuration changes
    context.subscriptions.push(vscode.workspace.onDidChangeConfiguration(e => {
        if (e.affectsConfiguration('autofix')) {
            api.updateConfig();
            statusBar.startPolling();
            gutterDecorationManager.startRefreshInterval();
            pendingFixDiagnostics.startRefreshInterval();
        }
    }));
    // Watch for Python file changes
    const fileWatcher = vscode.workspace.createFileSystemWatcher('**/*.py');
    context.subscriptions.push(fileWatcher);
    fileWatcher.onDidChange(() => {
        statusBar.update();
        gutterDecorationManager.refresh();
    });
    // Refresh tree views periodically
    setInterval(() => {
        pendingFixesProvider.refresh();
        recentFixesProvider.refresh();
    }, 10000);
}
/**
 * Register all commands.
 */
function registerCommands(context) {
    // Toggle auto-fix
    context.subscriptions.push(vscode.commands.registerCommand('autofix.toggle', async () => {
        const config = vscode.workspace.getConfiguration('autofix');
        const currentEnabled = config.get('enabled', true);
        await config.update('enabled', !currentEnabled, vscode.ConfigurationTarget.Global);
        const newState = !currentEnabled ? 'enabled' : 'disabled';
        vscode.window.showInformationMessage(`AutoFix ${newState}`);
        statusBar.update();
    }));
    // Fix current file
    context.subscriptions.push(vscode.commands.registerCommand('autofix.fixCurrent', async () => {
        const editor = vscode.window.activeTextEditor;
        if (!editor) {
            vscode.window.showWarningMessage('No active editor');
            return;
        }
        if (editor.document.languageId !== 'python') {
            vscode.window.showWarningMessage('AutoFix currently only supports Python files');
            return;
        }
        const filePath = editor.document.fileName;
        vscode.window.withProgress({
            location: vscode.ProgressLocation.Notification,
            title: 'AutoFix',
            cancellable: false
        }, async (progress) => {
            progress.report({ message: 'Requesting fix...' });
            const result = await api.fixFile(filePath);
            if (result.success) {
                vscode.window.showInformationMessage(`Fix requested for ${filePath}`);
            }
            else {
                vscode.window.showErrorMessage(`Failed to request fix: ${result.message}`);
            }
        });
    }));
    // View pending fixes
    context.subscriptions.push(vscode.commands.registerCommand('autofix.viewPending', async () => {
        // Focus the pending fixes view
        await vscode.commands.executeCommand('autofix.pendingFixes.focus');
        pendingFixesProvider.refresh();
    }));
    // View history
    context.subscriptions.push(vscode.commands.registerCommand('autofix.history', async () => {
        // Focus the recent fixes view
        await vscode.commands.executeCommand('autofix.recentFixes.focus');
        recentFixesProvider.refresh();
    }));
    // View detailed history in webview panel
    context.subscriptions.push(vscode.commands.registerCommand('autofix.historyPanel', () => {
        historyWebview_1.HistoryWebviewPanel.createOrShow(context.extensionUri, api);
    }));
    // Open dashboard
    context.subscriptions.push(vscode.commands.registerCommand('autofix.openDashboard', async () => {
        const config = vscode.workspace.getConfiguration('autofix');
        const apiUrl = config.get('apiUrl', 'http://localhost:8080');
        vscode.env.openExternal(vscode.Uri.parse(apiUrl));
    }));
    // Refresh pending fixes
    context.subscriptions.push(vscode.commands.registerCommand('autofix.refreshPending', () => {
        pendingFixesProvider.refresh();
    }));
    // Refresh recent fixes
    context.subscriptions.push(vscode.commands.registerCommand('autofix.refreshRecent', () => {
        recentFixesProvider.refresh();
    }));
    // Open file from tree view
    context.subscriptions.push(vscode.commands.registerCommand('autofix.openFile', (filePath) => {
        if (filePath) {
            vscode.workspace.openTextDocument(filePath).then(doc => {
                vscode.window.showTextDocument(doc);
            });
        }
    }));
    // Approve fix
    context.subscriptions.push(vscode.commands.registerCommand('autofix.approveFix', async (fixId) => {
        const success = await api.approveFix(fixId);
        if (success) {
            vscode.window.showInformationMessage('Fix approved');
            pendingFixesProvider.refresh();
        }
        else {
            vscode.window.showErrorMessage('Failed to approve fix');
        }
    }));
    // Reject fix
    context.subscriptions.push(vscode.commands.registerCommand('autofix.rejectFix', async (fixId) => {
        const success = await api.rejectFix(fixId);
        if (success) {
            vscode.window.showInformationMessage('Fix rejected');
            pendingFixesProvider.refresh();
        }
        else {
            vscode.window.showErrorMessage('Failed to reject fix');
        }
    }));
}
/**
 * Deactivate the extension.
 */
function deactivate() {
    if (statusBar) {
        statusBar.dispose();
    }
    if (gutterDecorationManager) {
        gutterDecorationManager.dispose();
    }
    if (pendingFixDiagnostics) {
        pendingFixDiagnostics.dispose();
    }
    console.log('AutoFix Companion deactivated');
}
//# sourceMappingURL=extension.js.map