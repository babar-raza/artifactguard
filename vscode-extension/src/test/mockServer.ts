/**
 * Mock API Server for E2E Testing
 *
 * Provides a lightweight HTTP server that simulates the AutoFix
 * dashboard API for testing without the real backend.
 */

import * as http from 'http';

interface MockFixEvent {
    timestamp: string;
    file_path: string;
    severity: number;
    success: boolean;
    duration: number;
    model: string;
    template: string;
}

interface MockPendingFix {
    id: string;
    file_path: string;
    severity: number;
    violation_type: string;
    added_at: number;
    status: 'pending' | 'processing';
}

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
    ] as MockFixEvent[],

    pendingFixes: [
        {
            id: 'fix-001',
            file_path: '/project/src/api.py',
            severity: 4,
            violation_type: 'E501',
            added_at: Date.now() - 30000,
            status: 'pending' as const
        },
        {
            id: 'fix-002',
            file_path: '/project/src/models.py',
            severity: 2,
            violation_type: 'F401',
            added_at: Date.now() - 15000,
            status: 'processing' as const
        }
    ] as MockPendingFix[],

    metrics: {
        success_rate: 87.5,
        total_attempts: 24,
        recent_events: [] as MockFixEvent[]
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
export function createMockServer(_port: number = 8080): http.Server {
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
        } catch (error) {
            res.writeHead(500);
            res.end(JSON.stringify({ error: 'Internal server error' }));
        }
    });

    return server;
}

/**
 * Start the mock server and return a promise that resolves when ready.
 */
export function startMockServer(port: number = 8080): Promise<http.Server> {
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
export function stopMockServer(server: http.Server): Promise<void> {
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
