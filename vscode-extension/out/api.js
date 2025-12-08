"use strict";
/**
 * API client for communicating with the AutoFix dashboard.
 *
 * Provides methods for getting status, toggling auto-fix,
 * triggering fixes, and managing the fix queue.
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
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.AutoFixAPI = void 0;
const axios_1 = __importDefault(require("axios"));
const vscode = __importStar(require("vscode"));
/**
 * API client for the AutoFix dashboard.
 */
class AutoFixAPI {
    constructor() {
        this._enabled = true;
        const config = vscode.workspace.getConfiguration('autofix');
        const baseURL = config.get('apiUrl', 'http://localhost:8080');
        this.client = axios_1.default.create({
            baseURL,
            timeout: 5000,
            headers: {
                'Content-Type': 'application/json'
            }
        });
    }
    /**
     * Update the base URL from configuration.
     */
    updateConfig() {
        const config = vscode.workspace.getConfiguration('autofix');
        const baseURL = config.get('apiUrl', 'http://localhost:8080');
        this.client.defaults.baseURL = baseURL;
    }
    /**
     * Get the current status of the auto-fix system.
     */
    async getStatus() {
        try {
            const [summaryRes, queueRes] = await Promise.all([
                this.client.get('/api/metrics/summary'),
                this.client.get('/api/queue/status')
            ]);
            const summary = summaryRes.data;
            const queue = queueRes.data;
            return {
                enabled: this._enabled,
                queueSize: queue.size || 0,
                pendingCount: queue.pending || 0,
                processingCount: queue.processing || 0,
                successRate: summary.success_rate || 0,
                totalAttempts: summary.total_attempts || 0,
                lastFix: summary.recent_events?.[0] ? {
                    file: summary.recent_events[0].file_path,
                    confidence: 0.85, // Default confidence
                    timestamp: Date.now(),
                    success: summary.recent_events[0].success,
                    severity: summary.recent_events[0].severity
                } : null
            };
        }
        catch (error) {
            // Return offline status
            return {
                enabled: false,
                queueSize: 0,
                pendingCount: 0,
                processingCount: 0,
                lastFix: null,
                successRate: 0,
                totalAttempts: 0
            };
        }
    }
    /**
     * Check if the API is reachable.
     */
    async isOnline() {
        try {
            const response = await this.client.get('/health', { timeout: 2000 });
            return response.status === 200;
        }
        catch {
            return false;
        }
    }
    /**
     * Toggle the auto-fix system on/off.
     */
    async toggle() {
        try {
            await this.client.post('/api/toggle');
            this._enabled = !this._enabled;
            return this._enabled;
        }
        catch {
            // Toggle local state if API fails
            this._enabled = !this._enabled;
            return this._enabled;
        }
    }
    /**
     * Set the enabled state directly.
     */
    setEnabled(enabled) {
        this._enabled = enabled;
    }
    /**
     * Get the current enabled state.
     */
    get enabled() {
        return this._enabled;
    }
    /**
     * Request a fix for a specific file.
     */
    async fixFile(filePath) {
        try {
            const response = await this.client.post('/api/fix', { file: filePath });
            return { success: true, message: response.data.message || 'Fix requested' };
        }
        catch (error) {
            const message = error.response?.data?.message || error.message || 'Failed to request fix';
            return { success: false, message };
        }
    }
    /**
     * Get recent fix events.
     */
    async getRecentEvents(limit = 20) {
        try {
            const response = await this.client.get(`/api/events/recent?limit=${limit}`);
            return response.data || [];
        }
        catch {
            return [];
        }
    }
    /**
     * Get pending fixes in the queue.
     */
    async getPendingFixes() {
        try {
            const response = await this.client.get('/api/queue/pending');
            return response.data || [];
        }
        catch {
            return [];
        }
    }
    /**
     * Approve a pending fix.
     */
    async approveFix(fixId) {
        try {
            await this.client.post(`/api/fix/${fixId}/approve`);
            return true;
        }
        catch {
            return false;
        }
    }
    /**
     * Reject a pending fix.
     */
    async rejectFix(fixId) {
        try {
            await this.client.post(`/api/fix/${fixId}/reject`);
            return true;
        }
        catch {
            return false;
        }
    }
    /**
     * Get learning statistics.
     */
    async getLearningStats() {
        try {
            const response = await this.client.get('/api/learning/stats');
            return response.data;
        }
        catch {
            return {};
        }
    }
    /**
     * Get metrics by severity.
     */
    async getMetricsBySeverity() {
        try {
            const response = await this.client.get('/api/metrics/by_severity');
            return response.data;
        }
        catch {
            return {};
        }
    }
    /**
     * Get metrics by model.
     */
    async getMetricsByModel() {
        try {
            const response = await this.client.get('/api/metrics/by_model');
            return response.data;
        }
        catch {
            return {};
        }
    }
}
exports.AutoFixAPI = AutoFixAPI;
//# sourceMappingURL=api.js.map