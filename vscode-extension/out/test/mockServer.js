"use strict";
/**
 * Mock API Server for E2E Testing
 *
 * Provides a lightweight HTTP server that simulates the AutoFix
 * dashboard API for testing without the real backend.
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
exports.createMockServer = createMockServer;
exports.startMockServer = startMockServer;
exports.stopMockServer = stopMockServer;
const http = __importStar(require("http"));
/**
 * Mock data for testing
 */
const mockData = {
    recentEvents: [
        {
            timestamp: new Date().toISOString(),
            file_path: '/project/src/utils.py',
            severity: 3,
            success: true,
            duration: 1.5,
            model: 'qwen2.5-coder:7b',
            template: 'default'
        },
        {
            timestamp: new Date(Date.now() - 60000).toISOString(),
            file_path: '/project/src/main.py',
            severity: 2,
            success: false,
            duration: 2.3,
            model: 'qwen2.5-coder:7b',
            template: 'default'
        },
        {
            timestamp: new Date(Date.now() - 120000).toISOString(),
            file_path: '/project/tests/test_utils.py',
            severity: 5,
            success: true,
            duration: 0.8,
            model: 'qwen2.5-coder:1.5b',
            template: 'fast'
        }
    ],
    pendingFixes: [
        {
            id: 'fix-001',
            file_path: '/project/src/api.py',
            severity: 4,
            violation_type: 'E501',
            added_at: Date.now() - 30000,
            status: 'pending'
        },
        {
            id: 'fix-002',
            file_path: '/project/src/models.py',
            severity: 2,
            violation_type: 'F401',
            added_at: Date.now() - 15000,
            status: 'processing'
        }
    ],
    metrics: {
        success_rate: 87.5,
        total_attempts: 24,
        recent_events: []
    },
    queue: {
        size: 2,
        pending: 1,
        processing: 1
    }
};
// Initialize recent_events reference
mockData.metrics.recent_events = mockData.recentEvents;
/**
 * Create and start the mock API server.
 */
function createMockServer(_port = 8080) {
    const server = http.createServer((req, res) => {
        // Enable CORS
        res.setHeader('Access-Control-Allow-Origin', '*');
        res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
        res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
        res.setHeader('Content-Type', 'application/json');
        // Handle OPTIONS preflight
        if (req.method === 'OPTIONS') {
            res.writeHead(200);
            res.end();
            return;
        }
        const url = req.url || '/';
        try {
            // Route handling
            if (url === '/health') {
                res.writeHead(200);
                res.end(JSON.stringify({ status: 'ok' }));
            }
            else if (url === '/api/metrics/summary') {
                res.writeHead(200);
                res.end(JSON.stringify(mockData.metrics));
            }
            else if (url === '/api/queue/status') {
                res.writeHead(200);
                res.end(JSON.stringify(mockData.queue));
            }
            else if (url === '/api/queue/pending') {
                res.writeHead(200);
                res.end(JSON.stringify(mockData.pendingFixes));
            }
            else if (url.startsWith('/api/events/recent')) {
                const limitMatch = url.match(/limit=(\d+)/);
                const limit = limitMatch ? parseInt(limitMatch[1]) : 20;
                res.writeHead(200);
                res.end(JSON.stringify(mockData.recentEvents.slice(0, limit)));
            }
            else if (url === '/api/toggle' && req.method === 'POST') {
                res.writeHead(200);
                res.end(JSON.stringify({ enabled: true }));
            }
            else if (url === '/api/fix' && req.method === 'POST') {
                res.writeHead(200);
                res.end(JSON.stringify({
                    success: true,
                    message: 'Fix queued successfully'
                }));
            }
            else if (url.match(/\/api\/fix\/[\w-]+\/approve/) && req.method === 'POST') {
                // Remove the fix from pending
                const idMatch = url.match(/\/api\/fix\/([\w-]+)\/approve/);
                if (idMatch) {
                    mockData.pendingFixes = mockData.pendingFixes.filter(f => f.id !== idMatch[1]);
                    mockData.queue.size = mockData.pendingFixes.length;
                    mockData.queue.pending = mockData.pendingFixes.filter(f => f.status === 'pending').length;
                }
                res.writeHead(200);
                res.end(JSON.stringify({ success: true }));
            }
            else if (url.match(/\/api\/fix\/[\w-]+\/reject/) && req.method === 'POST') {
                // Remove the fix from pending
                const idMatch = url.match(/\/api\/fix\/([\w-]+)\/reject/);
                if (idMatch) {
                    mockData.pendingFixes = mockData.pendingFixes.filter(f => f.id !== idMatch[1]);
                    mockData.queue.size = mockData.pendingFixes.length;
                    mockData.queue.pending = mockData.pendingFixes.filter(f => f.status === 'pending').length;
                }
                res.writeHead(200);
                res.end(JSON.stringify({ success: true }));
            }
            else if (url === '/api/learning/stats') {
                res.writeHead(200);
                res.end(JSON.stringify({
                    templates: {
                        default: { attempts: 20, successes: 18 },
                        fast: { attempts: 4, successes: 3 }
                    }
                }));
            }
            else if (url === '/api/metrics/by_severity') {
                res.writeHead(200);
                res.end(JSON.stringify({
                    '1': { success_rate: 100, total: 2 },
                    '2': { success_rate: 75, total: 4 },
                    '3': { success_rate: 90, total: 10 },
                    '4': { success_rate: 80, total: 5 },
                    '5': { success_rate: 95, total: 3 }
                }));
            }
            else if (url === '/api/metrics/by_model') {
                res.writeHead(200);
                res.end(JSON.stringify({
                    'qwen2.5-coder:7b': { success_rate: 85, total: 20 },
                    'qwen2.5-coder:1.5b': { success_rate: 90, total: 4 }
                }));
            }
            else {
                res.writeHead(404);
                res.end(JSON.stringify({ error: 'Not found' }));
            }
        }
        catch (error) {
            res.writeHead(500);
            res.end(JSON.stringify({ error: 'Internal server error' }));
        }
    });
    return server;
}
/**
 * Start the mock server and return a promise that resolves when ready.
 */
function startMockServer(port = 8080) {
    return new Promise((resolve, reject) => {
        const server = createMockServer(port);
        server.on('error', (err) => {
            reject(err);
        });
        server.listen(port, () => {
            console.log(`Mock API server running on http://localhost:${port}`);
            resolve(server);
        });
    });
}
/**
 * Stop the mock server.
 */
function stopMockServer(server) {
    return new Promise((resolve) => {
        server.close(() => {
            console.log('Mock API server stopped');
            resolve();
        });
    });
}
// If run directly, start the server
if (require.main === module) {
    startMockServer(8080).then(() => {
        console.log('Mock server started. Press Ctrl+C to stop.');
    });
}
//# sourceMappingURL=mockServer.js.map