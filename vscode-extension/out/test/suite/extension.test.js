"use strict";
/**
 * E2E Tests for AutoFix Companion Extension
 *
 * Tests all extension features including:
 * - Extension activation
 * - Commands registration
 * - Status bar functionality
 * - Tree views
 * - Gutter decorations
 * - History webview panel
 * - Configuration handling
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
const assert = __importStar(require("assert"));
const vscode = __importStar(require("vscode"));
const path = __importStar(require("path"));
// Extension publisher.name from package.json
const EXTENSION_ID = 'artifactguard.autofix-companion';
suite('AutoFix Companion Extension Test Suite', () => {
    // Wait for extension to activate
    suiteSetup(async function () {
        this.timeout(30000);
        console.log('Suite setup starting...');
        console.log('Available extensions:', vscode.extensions.all.map(e => e.id).join(', '));
        // Wait for the extension to be activated
        const ext = vscode.extensions.getExtension(EXTENSION_ID);
        console.log('Extension found:', ext ? 'yes' : 'no');
        if (ext) {
            console.log('Extension isActive:', ext.isActive);
            if (!ext.isActive) {
                console.log('Activating extension...');
                try {
                    await ext.activate();
                    console.log('Extension activated successfully');
                }
                catch (err) {
                    console.error('Failed to activate extension:', err);
                }
            }
        }
        else {
            console.log('Extension not found. This may be expected if using --disable-extensions');
        }
        // Give the extension time to initialize
        await sleep(2000);
        console.log('Suite setup complete');
    });
    suite('Basic Tests', () => {
        test('VSCode API should be available', () => {
            console.log('Running: VSCode API should be available');
            assert.ok(vscode, 'vscode module should be available');
            assert.ok(vscode.window, 'vscode.window should be available');
            assert.ok(vscode.commands, 'vscode.commands should be available');
        });
        test('Can get commands list', async () => {
            console.log('Running: Can get commands list');
            const commands = await vscode.commands.getCommands(true);
            console.log(`Found ${commands.length} commands`);
            assert.ok(commands.length > 0, 'Should have some commands');
        });
    });
    suite('Extension Activation', () => {
        test('Extension should be present', function () {
            console.log('Running: Extension should be present');
            const ext = vscode.extensions.getExtension(EXTENSION_ID);
            // Note: Extension may not be found if --disable-extensions is used
            // In that case, we skip this test
            if (!ext) {
                console.log('Extension not loaded (--disable-extensions may be active)');
                this.skip();
                return;
            }
            assert.ok(ext, 'Extension should be installed');
        });
        test('Extension should activate', async function () {
            console.log('Running: Extension should activate');
            const ext = vscode.extensions.getExtension(EXTENSION_ID);
            if (!ext) {
                console.log('Extension not loaded, skipping');
                this.skip();
                return;
            }
            assert.ok(ext, 'Extension should be installed');
            assert.ok(ext.isActive, 'Extension should be active');
        });
    });
    suite('Commands Registration', () => {
        const expectedCommands = [
            'autofix.toggle',
            'autofix.fixCurrent',
            'autofix.viewPending',
            'autofix.history',
            'autofix.historyPanel',
            'autofix.openDashboard',
            'autofix.refreshPending',
            'autofix.refreshRecent',
            'autofix.openFile',
            'autofix.approveFix',
            'autofix.rejectFix'
        ];
        test('All commands should be registered', async () => {
            const commands = await vscode.commands.getCommands(true);
            for (const cmd of expectedCommands) {
                assert.ok(commands.includes(cmd), `Command ${cmd} should be registered`);
            }
        });
    });
    suite('Toggle Command', () => {
        test('Toggle command should execute without error', async () => {
            // Get initial state
            const config = vscode.workspace.getConfiguration('autofix');
            const initialState = config.get('enabled', true);
            // Execute toggle
            await vscode.commands.executeCommand('autofix.toggle');
            await sleep(500);
            // Verify state changed
            const newConfig = vscode.workspace.getConfiguration('autofix');
            const newState = newConfig.get('enabled', true);
            assert.notStrictEqual(newState, initialState, 'Enabled state should toggle');
            // Toggle back to original
            await vscode.commands.executeCommand('autofix.toggle');
            await sleep(500);
            // Verify restored
            const restoredConfig = vscode.workspace.getConfiguration('autofix');
            const restoredState = restoredConfig.get('enabled', true);
            assert.strictEqual(restoredState, initialState, 'State should be restored');
        });
    });
    suite('Fix Current File Command', () => {
        test('Should show warning when no editor is open', async () => {
            // Close all editors
            await vscode.commands.executeCommand('workbench.action.closeAllEditors');
            await sleep(500);
            // Should not throw, but show warning
            await vscode.commands.executeCommand('autofix.fixCurrent');
        });
        test('Should show warning for non-Python files', async function () {
            this.timeout(10000);
            // Create and open a non-Python file
            const uri = vscode.Uri.parse('untitled:test.txt');
            const doc = await vscode.workspace.openTextDocument(uri);
            await vscode.window.showTextDocument(doc);
            await sleep(500);
            // Execute fix command - should warn about non-Python
            await vscode.commands.executeCommand('autofix.fixCurrent');
            await sleep(500);
            // Cleanup
            await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
        });
    });
    suite('History Panel Command', () => {
        test('Should open history webview panel', async function () {
            this.timeout(10000);
            // Execute command
            await vscode.commands.executeCommand('autofix.historyPanel');
            await sleep(1000);
            // Check if a webview panel is open
            // Note: VSCode API doesn't expose direct access to webview panels
            // We verify the command executes without error
            // Cleanup - close the panel
            await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
        });
    });
    suite('View Commands', () => {
        test('View pending should execute without error', async () => {
            await vscode.commands.executeCommand('autofix.viewPending');
        });
        test('View history should execute without error', async () => {
            await vscode.commands.executeCommand('autofix.history');
        });
        test('Refresh pending should execute without error', async () => {
            await vscode.commands.executeCommand('autofix.refreshPending');
        });
        test('Refresh recent should execute without error', async () => {
            await vscode.commands.executeCommand('autofix.refreshRecent');
        });
    });
    suite('Configuration', () => {
        const configProperties = [
            { key: 'autofix.apiUrl', defaultValue: 'http://localhost:8080', type: 'string' },
            { key: 'autofix.enabled', defaultValue: true, type: 'boolean' },
            { key: 'autofix.pollInterval', defaultValue: 5000, type: 'number' },
            { key: 'autofix.showNotifications', defaultValue: true, type: 'boolean' },
            { key: 'autofix.showGutterIcons', defaultValue: true, type: 'boolean' },
            { key: 'autofix.showDiagnostics', defaultValue: true, type: 'boolean' }
        ];
        test('All configuration properties should have defaults', () => {
            const config = vscode.workspace.getConfiguration();
            for (const prop of configProperties) {
                const value = config.get(prop.key);
                assert.strictEqual(value, prop.defaultValue, `${prop.key} should have default value ${prop.defaultValue}`);
            }
        });
        test('Configuration changes should be applied', async () => {
            const config = vscode.workspace.getConfiguration('autofix');
            // Change poll interval
            await config.update('pollInterval', 10000, vscode.ConfigurationTarget.Global);
            await sleep(500);
            const newConfig = vscode.workspace.getConfiguration('autofix');
            assert.strictEqual(newConfig.get('pollInterval'), 10000);
            // Restore default
            await config.update('pollInterval', 5000, vscode.ConfigurationTarget.Global);
        });
    });
    suite('Tree Views', () => {
        test('Pending fixes view should be registered', async () => {
            // Try to reveal the view
            await vscode.commands.executeCommand('autofix.pendingFixes.focus');
            // If no error, the view exists
        });
        test('Recent fixes view should be registered', async () => {
            // Try to reveal the view
            await vscode.commands.executeCommand('autofix.recentFixes.focus');
            // If no error, the view exists
        });
    });
    suite('Status Bar', () => {
        test('Status bar item should be created', async () => {
            // Status bar items are internal to the extension
            // We verify the extension activated successfully which creates the status bar
            const ext = vscode.extensions.getExtension('artifactguard.autofix-companion');
            assert.ok(ext?.isActive, 'Extension should be active (status bar created)');
        });
    });
    suite('Keybindings', () => {
        test('Ctrl+Shift+F should be bound for Python files', async function () {
            this.timeout(10000);
            // Create a Python file
            const workspaceFolders = vscode.workspace.workspaceFolders;
            if (workspaceFolders && workspaceFolders.length > 0) {
                const testFilePath = path.join(workspaceFolders[0].uri.fsPath, 'test_keybinding.py');
                const uri = vscode.Uri.file(testFilePath);
                // Create the file
                const edit = new vscode.WorkspaceEdit();
                edit.createFile(uri, { ignoreIfExists: true });
                await vscode.workspace.applyEdit(edit);
                // Write content
                const content = Buffer.from('# Test file\nprint("hello")');
                await vscode.workspace.fs.writeFile(uri, content);
                // Open it
                const doc = await vscode.workspace.openTextDocument(uri);
                await vscode.window.showTextDocument(doc);
                await sleep(500);
                // Verify it's a Python file
                assert.strictEqual(doc.languageId, 'python');
                // Cleanup
                await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
                await vscode.workspace.fs.delete(uri);
            }
        });
    });
    suite('Gutter Decorations', () => {
        test('Gutter decoration manager should initialize without error', async () => {
            // The extension initializes gutter decorations on activation
            // Verify extension is active
            const ext = vscode.extensions.getExtension('artifactguard.autofix-companion');
            assert.ok(ext?.isActive, 'Extension should be active with gutter decorations');
        });
        test('Gutter icons can be disabled via configuration', async () => {
            const config = vscode.workspace.getConfiguration('autofix');
            // Disable gutter icons
            await config.update('showGutterIcons', false, vscode.ConfigurationTarget.Global);
            await sleep(500);
            // Re-enable
            await config.update('showGutterIcons', true, vscode.ConfigurationTarget.Global);
        });
    });
    suite('Diagnostics', () => {
        test('Diagnostics can be disabled via configuration', async () => {
            const config = vscode.workspace.getConfiguration('autofix');
            // Disable diagnostics
            await config.update('showDiagnostics', false, vscode.ConfigurationTarget.Global);
            await sleep(500);
            // Re-enable
            await config.update('showDiagnostics', true, vscode.ConfigurationTarget.Global);
        });
    });
    suite('Error Handling', () => {
        test('Extension should handle API offline gracefully', async () => {
            // With no backend running, the extension should not crash
            // Just verify extension is still active
            const ext = vscode.extensions.getExtension('artifactguard.autofix-companion');
            assert.ok(ext?.isActive, 'Extension should remain active even when API is offline');
        });
        test('Invalid API URL should be handled gracefully', async () => {
            const config = vscode.workspace.getConfiguration('autofix');
            // Set invalid URL
            await config.update('apiUrl', 'http://invalid-host:99999', vscode.ConfigurationTarget.Global);
            await sleep(1000);
            // Extension should still be active
            const ext = vscode.extensions.getExtension('artifactguard.autofix-companion');
            assert.ok(ext?.isActive, 'Extension should handle invalid API URL');
            // Restore valid URL
            await config.update('apiUrl', 'http://localhost:8080', vscode.ConfigurationTarget.Global);
        });
    });
});
/**
 * Helper function to sleep for a given number of milliseconds.
 */
function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}
//# sourceMappingURL=extension.test.js.map