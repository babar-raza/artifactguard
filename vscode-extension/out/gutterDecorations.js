"use strict";
/**
 * Gutter decorations for pending review files.
 *
 * Provides visual indicators in the editor gutter showing which
 * files have pending fixes awaiting review (Gap Fix 13).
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
exports.PendingFixDiagnostics = exports.GutterDecorationManager = void 0;
const vscode = __importStar(require("vscode"));
/**
 * Manages gutter decorations for files with pending fixes.
 */
class GutterDecorationManager {
    /**
     * Check if gutter icons are enabled.
     */
    isEnabled() {
        const config = vscode.workspace.getConfiguration('autofix');
        return config.get('showGutterIcons', true);
    }
    constructor(api) {
        this.pendingFixesByFile = new Map();
        this.refreshInterval = null;
        this.disposables = [];
        this.api = api;
        // Create decoration types for different statuses
        this.decorationTypes = this.createDecorationTypes();
        // Listen for active editor changes
        this.disposables.push(vscode.window.onDidChangeActiveTextEditor(editor => {
            if (editor) {
                this.updateDecorations(editor);
            }
        }));
        // Listen for document changes
        this.disposables.push(vscode.workspace.onDidChangeTextDocument(event => {
            const editor = vscode.window.activeTextEditor;
            if (editor && editor.document === event.document) {
                this.updateDecorations(editor);
            }
        }));
        // Initial update
        this.refresh();
        // Start refresh interval
        this.startRefreshInterval();
    }
    /**
     * Create decoration types for different fix statuses.
     */
    createDecorationTypes() {
        return {
            // Pending fix - yellow/orange indicator
            pending: vscode.window.createTextEditorDecorationType({
                gutterIconPath: this.createGutterIcon('#f0ad4e', 'clock'),
                gutterIconSize: 'contain',
                overviewRulerColor: '#f0ad4e',
                overviewRulerLane: vscode.OverviewRulerLane.Left
            }),
            // Processing fix - blue spinning indicator
            processing: vscode.window.createTextEditorDecorationType({
                gutterIconPath: this.createGutterIcon('#5bc0de', 'sync'),
                gutterIconSize: 'contain',
                overviewRulerColor: '#5bc0de',
                overviewRulerLane: vscode.OverviewRulerLane.Left
            }),
            // Low severity (SEV 5-6) - subtle indicator
            lowSeverity: vscode.window.createTextEditorDecorationType({
                gutterIconPath: this.createGutterIcon('#999999', 'info'),
                gutterIconSize: 'contain',
                overviewRulerColor: '#999999',
                overviewRulerLane: vscode.OverviewRulerLane.Left
            }),
            // High severity (SEV 1-4) - prominent indicator
            highSeverity: vscode.window.createTextEditorDecorationType({
                gutterIconPath: this.createGutterIcon('#d9534f', 'warning'),
                gutterIconSize: 'contain',
                overviewRulerColor: '#d9534f',
                overviewRulerLane: vscode.OverviewRulerLane.Left
            })
        };
    }
    /**
     * Create a data URI for a gutter icon.
     */
    createGutterIcon(color, type) {
        let svgContent;
        switch (type) {
            case 'clock':
                svgContent = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
                    <circle cx="8" cy="8" r="7" fill="none" stroke="${color}" stroke-width="1.5"/>
                    <path d="M8 4v4l3 3" fill="none" stroke="${color}" stroke-width="1.5" stroke-linecap="round"/>
                </svg>`;
                break;
            case 'sync':
                svgContent = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
                    <path d="M8 2a6 6 0 1 0 6 6" fill="none" stroke="${color}" stroke-width="1.5" stroke-linecap="round"/>
                    <path d="M14 4l-2 4 4 2" fill="none" stroke="${color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>`;
                break;
            case 'info':
                svgContent = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
                    <circle cx="8" cy="8" r="6" fill="none" stroke="${color}" stroke-width="1.5"/>
                    <circle cx="8" cy="5" r="1" fill="${color}"/>
                    <path d="M8 7v4" stroke="${color}" stroke-width="1.5" stroke-linecap="round"/>
                </svg>`;
                break;
            case 'warning':
                svgContent = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
                    <path d="M8 2L1 14h14L8 2z" fill="none" stroke="${color}" stroke-width="1.5" stroke-linejoin="round"/>
                    <circle cx="8" cy="11" r="1" fill="${color}"/>
                    <path d="M8 6v3" stroke="${color}" stroke-width="1.5" stroke-linecap="round"/>
                </svg>`;
                break;
        }
        const encoded = Buffer.from(svgContent).toString('base64');
        return vscode.Uri.parse(`data:image/svg+xml;base64,${encoded}`);
    }
    /**
     * Start the refresh interval.
     */
    startRefreshInterval() {
        const config = vscode.workspace.getConfiguration('autofix');
        const interval = config.get('pollInterval', 5000);
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        this.refreshInterval = setInterval(() => {
            this.refresh();
        }, interval);
    }
    /**
     * Stop the refresh interval.
     */
    stopRefreshInterval() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    }
    /**
     * Refresh pending fixes data and update all visible editors.
     */
    async refresh() {
        // Skip if gutter icons are disabled
        if (!this.isEnabled()) {
            this.clearAllDecorations();
            return;
        }
        try {
            const pendingFixes = await this.api.getPendingFixes();
            // Group pending fixes by file path
            this.pendingFixesByFile.clear();
            for (const fix of pendingFixes) {
                const normalizedPath = this.normalizePath(fix.file_path);
                const existing = this.pendingFixesByFile.get(normalizedPath) || [];
                existing.push(fix);
                this.pendingFixesByFile.set(normalizedPath, existing);
            }
            // Update decorations for all visible editors
            for (const editor of vscode.window.visibleTextEditors) {
                this.updateDecorations(editor);
            }
        }
        catch (error) {
            // Silently fail - API might be offline
            console.error('Failed to refresh gutter decorations:', error);
        }
    }
    /**
     * Clear all decorations from all visible editors.
     */
    clearAllDecorations() {
        for (const editor of vscode.window.visibleTextEditors) {
            editor.setDecorations(this.decorationTypes.pending, []);
            editor.setDecorations(this.decorationTypes.processing, []);
            editor.setDecorations(this.decorationTypes.lowSeverity, []);
            editor.setDecorations(this.decorationTypes.highSeverity, []);
        }
        this.pendingFixesByFile.clear();
    }
    /**
     * Normalize file path for comparison.
     */
    normalizePath(filePath) {
        // Normalize path separators and case for cross-platform compatibility
        return filePath.toLowerCase().replace(/\\/g, '/');
    }
    /**
     * Update decorations for a specific editor.
     */
    updateDecorations(editor) {
        const document = editor.document;
        const normalizedPath = this.normalizePath(document.fileName);
        // Clear all decorations first
        editor.setDecorations(this.decorationTypes.pending, []);
        editor.setDecorations(this.decorationTypes.processing, []);
        editor.setDecorations(this.decorationTypes.lowSeverity, []);
        editor.setDecorations(this.decorationTypes.highSeverity, []);
        // Check if this file has pending fixes
        const fixes = this.pendingFixesByFile.get(normalizedPath);
        if (!fixes || fixes.length === 0) {
            return;
        }
        // Group fixes by type for decoration
        const pendingDecorations = [];
        const processingDecorations = [];
        const lowSeverityDecorations = [];
        const highSeverityDecorations = [];
        for (const fix of fixes) {
            // Create a decoration at line 0 (file-level indicator)
            // In a real scenario, we'd need line numbers from the API
            const range = new vscode.Range(0, 0, 0, 0);
            const decoration = {
                range,
                hoverMessage: this.createHoverMessage(fix)
            };
            // Categorize by status and severity
            if (fix.status === 'processing') {
                processingDecorations.push(decoration);
            }
            else if (fix.severity >= 5) {
                // SEV 5-6: Low severity (silent pending review)
                lowSeverityDecorations.push(decoration);
            }
            else if (fix.severity <= 4) {
                // SEV 1-4: High severity
                highSeverityDecorations.push(decoration);
            }
            else {
                pendingDecorations.push(decoration);
            }
        }
        // Apply decorations
        editor.setDecorations(this.decorationTypes.pending, pendingDecorations);
        editor.setDecorations(this.decorationTypes.processing, processingDecorations);
        editor.setDecorations(this.decorationTypes.lowSeverity, lowSeverityDecorations);
        editor.setDecorations(this.decorationTypes.highSeverity, highSeverityDecorations);
    }
    /**
     * Create hover message for a fix decoration.
     */
    createHoverMessage(fix) {
        const md = new vscode.MarkdownString();
        md.isTrusted = true;
        const statusIcon = fix.status === 'processing' ? '$(sync~spin)' : '$(clock)';
        md.appendMarkdown(`### ${statusIcon} AutoFix Pending\n\n`);
        md.appendMarkdown(`**Severity:** SEV-${fix.severity}\n\n`);
        md.appendMarkdown(`**Violation:** ${fix.violation_type}\n\n`);
        md.appendMarkdown(`**Status:** ${fix.status}\n\n`);
        // Add action links
        md.appendMarkdown(`---\n\n`);
        md.appendMarkdown(`[$(check) Approve](command:autofix.approveFix?${encodeURIComponent(JSON.stringify(fix.id))}) | `);
        md.appendMarkdown(`[$(x) Reject](command:autofix.rejectFix?${encodeURIComponent(JSON.stringify(fix.id))}) | `);
        md.appendMarkdown(`[$(eye) View Details](command:autofix.viewPending)`);
        return md;
    }
    /**
     * Get the count of files with pending fixes.
     */
    getPendingFilesCount() {
        return this.pendingFixesByFile.size;
    }
    /**
     * Get all files with pending fixes.
     */
    getPendingFiles() {
        return Array.from(this.pendingFixesByFile.keys());
    }
    /**
     * Check if a file has pending fixes.
     */
    hasPendingFixes(filePath) {
        const normalizedPath = this.normalizePath(filePath);
        return this.pendingFixesByFile.has(normalizedPath);
    }
    /**
     * Get pending fixes for a specific file.
     */
    getPendingFixesForFile(filePath) {
        const normalizedPath = this.normalizePath(filePath);
        return this.pendingFixesByFile.get(normalizedPath) || [];
    }
    /**
     * Dispose of all resources.
     */
    dispose() {
        this.stopRefreshInterval();
        // Dispose decoration types
        this.decorationTypes.pending.dispose();
        this.decorationTypes.processing.dispose();
        this.decorationTypes.lowSeverity.dispose();
        this.decorationTypes.highSeverity.dispose();
        // Dispose event listeners
        for (const disposable of this.disposables) {
            disposable.dispose();
        }
        this.pendingFixesByFile.clear();
    }
}
exports.GutterDecorationManager = GutterDecorationManager;
/**
 * Diagnostic collection for pending fixes.
 * Shows warnings/info in the Problems panel.
 */
class PendingFixDiagnostics {
    constructor(api) {
        this.refreshInterval = null;
        this.api = api;
        this.diagnosticCollection = vscode.languages.createDiagnosticCollection('autofix-pending');
        // Initial refresh
        this.refresh();
        // Start refresh interval
        this.startRefreshInterval();
    }
    /**
     * Check if diagnostics are enabled.
     */
    isEnabled() {
        const config = vscode.workspace.getConfiguration('autofix');
        return config.get('showDiagnostics', true);
    }
    /**
     * Start the refresh interval.
     */
    startRefreshInterval() {
        const config = vscode.workspace.getConfiguration('autofix');
        const interval = config.get('pollInterval', 5000);
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        this.refreshInterval = setInterval(() => {
            this.refresh();
        }, interval);
    }
    /**
     * Stop the refresh interval.
     */
    stopRefreshInterval() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    }
    /**
     * Refresh diagnostics from pending fixes.
     */
    async refresh() {
        // Skip if diagnostics are disabled
        if (!this.isEnabled()) {
            this.diagnosticCollection.clear();
            return;
        }
        try {
            const pendingFixes = await this.api.getPendingFixes();
            // Clear existing diagnostics
            this.diagnosticCollection.clear();
            // Group by file
            const diagnosticsByFile = new Map();
            for (const fix of pendingFixes) {
                const uri = vscode.Uri.file(fix.file_path);
                const uriString = uri.toString();
                const existing = diagnosticsByFile.get(uriString) || [];
                // Create diagnostic at line 0 (file-level)
                // In production, we'd get line numbers from the API
                const range = new vscode.Range(0, 0, 0, 100);
                const severity = fix.severity <= 4
                    ? vscode.DiagnosticSeverity.Warning
                    : vscode.DiagnosticSeverity.Information;
                const diagnostic = new vscode.Diagnostic(range, `[AutoFix] Pending ${fix.violation_type} fix (SEV-${fix.severity})`, severity);
                diagnostic.source = 'AutoFix';
                diagnostic.code = {
                    value: fix.id,
                    target: vscode.Uri.parse(`command:autofix.viewPending`)
                };
                existing.push(diagnostic);
                diagnosticsByFile.set(uriString, existing);
            }
            // Apply diagnostics to each file
            for (const [uriString, diagnostics] of diagnosticsByFile) {
                const uri = vscode.Uri.parse(uriString);
                this.diagnosticCollection.set(uri, diagnostics);
            }
        }
        catch (error) {
            // Silently fail - API might be offline
            console.error('Failed to refresh pending fix diagnostics:', error);
        }
    }
    /**
     * Dispose of resources.
     */
    dispose() {
        this.stopRefreshInterval();
        this.diagnosticCollection.dispose();
    }
}
exports.PendingFixDiagnostics = PendingFixDiagnostics;
//# sourceMappingURL=gutterDecorations.js.map