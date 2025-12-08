/**
 * API client for communicating with the AutoFix dashboard.
 *
 * Provides methods for getting status, toggling auto-fix,
 * triggering fixes, and managing the fix queue.
 */

import axios, { AxiosInstance } from 'axios';
import * as vscode from 'vscode';

/**
 * Status of the auto-fix system.
 */
export interface AutoFixStatus {
    enabled: boolean;
    queueSize: number;
    pendingCount: number;
    processingCount: number;
    lastFix: LastFixInfo | null;
    successRate: number;
    totalAttempts: number;
}

/**
 * Information about the last fix.
 */
export interface LastFixInfo {
    file: string;
    confidence: number;
    timestamp: number;
    success: boolean;
    severity: number;
}

/**
 * Fix event from the system.
 */
export interface FixEvent {
    timestamp: string;
    file_path: string;
    severity: number;
    success: boolean;
    duration: number;
    model: string;
    template: string;
}

/**
 * Pending fix item.
 */
export interface PendingFix {
    id: string;
    file_path: string;
    severity: number;
    violation_type: string;
    added_at: number;
    status: 'pending' | 'processing';
}

/**
 * API client for the AutoFix dashboard.
 */
export class AutoFixAPI {
    private client: AxiosInstance;
    private _enabled: boolean = true;

    constructor() {
        const config = vscode.workspace.getConfiguration('autofix');
        const baseURL = config.get<string>('apiUrl', 'http://localhost:8080');

        this.client = axios.create({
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
    updateConfig(): void {
        const config = vscode.workspace.getConfiguration('autofix');
        const baseURL = config.get<string>('apiUrl', 'http://localhost:8080');
        this.client.defaults.baseURL = baseURL;
    }

    /**
     * Get the current status of the auto-fix system.
     */
    async getStatus(): Promise<AutoFixStatus> {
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
        } catch (error) {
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
    async isOnline(): Promise<boolean> {
        try {
            const response = await this.client.get('/health', { timeout: 2000 });
            return response.status === 200;
        } catch {
            return false;
        }
    }

    /**
     * Toggle the auto-fix system on/off.
     */
    async toggle(): Promise<boolean> {
        try {
            await this.client.post('/api/toggle');
            this._enabled = !this._enabled;
            return this._enabled;
        } catch {
            // Toggle local state if API fails
            this._enabled = !this._enabled;
            return this._enabled;
        }
    }

    /**
     * Set the enabled state directly.
     */
    setEnabled(enabled: boolean): void {
        this._enabled = enabled;
    }

    /**
     * Get the current enabled state.
     */
    get enabled(): boolean {
        return this._enabled;
    }

    /**
     * Request a fix for a specific file.
     */
    async fixFile(filePath: string): Promise<{ success: boolean; message: string }> {
        try {
            const response = await this.client.post('/api/fix', { file: filePath });
            return { success: true, message: response.data.message || 'Fix requested' };
        } catch (error: any) {
            const message = error.response?.data?.message || error.message || 'Failed to request fix';
            return { success: false, message };
        }
    }

    /**
     * Get recent fix events.
     */
    async getRecentEvents(limit: number = 20): Promise<FixEvent[]> {
        try {
            const response = await this.client.get(`/api/events/recent?limit=${limit}`);
            return response.data || [];
        } catch {
            return [];
        }
    }

    /**
     * Get pending fixes in the queue.
     */
    async getPendingFixes(): Promise<PendingFix[]> {
        try {
            const response = await this.client.get('/api/queue/pending');
            return response.data || [];
        } catch {
            return [];
        }
    }

    /**
     * Approve a pending fix.
     */
    async approveFix(fixId: string): Promise<boolean> {
        try {
            await this.client.post(`/api/fix/${fixId}/approve`);
            return true;
        } catch {
            return false;
        }
    }

    /**
     * Reject a pending fix.
     */
    async rejectFix(fixId: string): Promise<boolean> {
        try {
            await this.client.post(`/api/fix/${fixId}/reject`);
            return true;
        } catch {
            return false;
        }
    }

    /**
     * Get learning statistics.
     */
    async getLearningStats(): Promise<any> {
        try {
            const response = await this.client.get('/api/learning/stats');
            return response.data;
        } catch {
            return {};
        }
    }

    /**
     * Get metrics by severity.
     */
    async getMetricsBySeverity(): Promise<any> {
        try {
            const response = await this.client.get('/api/metrics/by_severity');
            return response.data;
        } catch {
            return {};
        }
    }

    /**
     * Get metrics by model.
     */
    async getMetricsByModel(): Promise<any> {
        try {
            const response = await this.client.get('/api/metrics/by_model');
            return response.data;
        } catch {
            return {};
        }
    }
}
