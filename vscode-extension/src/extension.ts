/**
 * AutoFix Companion VSCode Extension
 *
 * Provides real-time status, controls, and fix review for the
 * ArtifactGuard auto-fix system directly within VS Code.
 */

import * as vscode from 'vscode';
import { AutoFixAPI } from './api';
import { AutoFixStatusBar } from './statusBar';
import { PendingFixesProvider, RecentFixesProvider } from './treeViews';
import { GutterDecorationManager, PendingFixDiagnostics } from './gutterDecorations';
import { HistoryWebviewPanel } from './historyWebview';

let api: AutoFixAPI;
let statusBar: AutoFixStatusBar;
let pendingFixesProvider: PendingFixesProvider;
let recentFixesProvider: RecentFixesProvider;
let gutterDecorationManager: GutterDecorationManager;
let pendingFixDiagnostics: PendingFixDiagnostics;

/**
 * Activate the extension.
 */
export function activate(context: vscode.ExtensionContext) {
    console.log('AutoFix Companion is now active');

    // Initialize API client
    api = new AutoFixAPI();

    // Initialize status bar
    statusBar = new AutoFixStatusBar(api);
    context.subscriptions.push(statusBar.getStatusBarItem());

    // Initialize tree view providers
    pendingFixesProvider = new PendingFixesProvider(api);
    recentFixesProvider = new RecentFixesProvider(api);

    // Register tree views
    context.subscriptions.push(
        vscode.window.registerTreeDataProvider('autofix.pendingFixes', pendingFixesProvider)
    );
    context.subscriptions.push(
        vscode.window.registerTreeDataProvider('autofix.recentFixes', recentFixesProvider)
    );

    // Initialize gutter decorations (Gap Fix 13 - pending review indicators)
    gutterDecorationManager = new GutterDecorationManager(api);
    context.subscriptions.push({ dispose: () => gutterDecorationManager.dispose() });

    // Initialize pending fix diagnostics (shows in Problems panel)
    pendingFixDiagnostics = new PendingFixDiagnostics(api);
    context.subscriptions.push({ dispose: () => pendingFixDiagnostics.dispose() });

    // Register commands
    registerCommands(context);

    // Watch for configuration changes
    context.subscriptions.push(
        vscode.workspace.onDidChangeConfiguration(e => {
            if (e.affectsConfiguration('autofix')) {
                api.updateConfig();
                statusBar.startPolling();
                gutterDecorationManager.startRefreshInterval();
                pendingFixDiagnostics.startRefreshInterval();
            }
        })
    );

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
function registerCommands(context: vscode.ExtensionContext): void {
    // Toggle auto-fix
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.toggle', async () => {
            const config = vscode.workspace.getConfiguration('autofix');
            const currentEnabled = config.get<boolean>('enabled', true);

            await config.update('enabled', !currentEnabled, vscode.ConfigurationTarget.Global);

            const newState = !currentEnabled ? 'enabled' : 'disabled';
            vscode.window.showInformationMessage(`AutoFix ${newState}`);

            statusBar.update();
        })
    );

    // Fix current file
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.fixCurrent', async () => {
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
                } else {
                    vscode.window.showErrorMessage(`Failed to request fix: ${result.message}`);
                }
            });
        })
    );

    // View pending fixes
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.viewPending', async () => {
            // Focus the pending fixes view
            await vscode.commands.executeCommand('autofix.pendingFixes.focus');
            pendingFixesProvider.refresh();
        })
    );

    // View history
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.history', async () => {
            // Focus the recent fixes view
            await vscode.commands.executeCommand('autofix.recentFixes.focus');
            recentFixesProvider.refresh();
        })
    );

    // View detailed history in webview panel
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.historyPanel', () => {
            HistoryWebviewPanel.createOrShow(context.extensionUri, api);
        })
    );

    // Open dashboard
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.openDashboard', async () => {
            const config = vscode.workspace.getConfiguration('autofix');
            const apiUrl = config.get<string>('apiUrl', 'http://localhost:8080');

            vscode.env.openExternal(vscode.Uri.parse(apiUrl));
        })
    );

    // Refresh pending fixes
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.refreshPending', () => {
            pendingFixesProvider.refresh();
        })
    );

    // Refresh recent fixes
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.refreshRecent', () => {
            recentFixesProvider.refresh();
        })
    );

    // Open file from tree view
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.openFile', (filePath: string) => {
            if (filePath) {
                vscode.workspace.openTextDocument(filePath).then(doc => {
                    vscode.window.showTextDocument(doc);
                });
            }
        })
    );

    // Approve fix
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.approveFix', async (fixId: string) => {
            const success = await api.approveFix(fixId);
            if (success) {
                vscode.window.showInformationMessage('Fix approved');
                pendingFixesProvider.refresh();
            } else {
                vscode.window.showErrorMessage('Failed to approve fix');
            }
        })
    );

    // Reject fix
    context.subscriptions.push(
        vscode.commands.registerCommand('autofix.rejectFix', async (fixId: string) => {
            const success = await api.rejectFix(fixId);
            if (success) {
                vscode.window.showInformationMessage('Fix rejected');
                pendingFixesProvider.refresh();
            } else {
                vscode.window.showErrorMessage('Failed to reject fix');
            }
        })
    );
}

/**
 * Deactivate the extension.
 */
export function deactivate() {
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
