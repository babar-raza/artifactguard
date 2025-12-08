"use strict";
/**
 * API Integration Tests
 *
 * Tests the AutoFixAPI client against the mock server.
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
const assert = __importStar(require("assert"));
const mockServer_1 = require("../mockServer");
// Import axios for direct API testing
const axios_1 = __importDefault(require("axios"));
suite('API Integration Tests', () => {
    let mockServer;
    const API_URL = 'http://localhost:18080'; // Use different port to avoid conflicts
    suiteSetup(async function () {
        this.timeout(10000);
        try {
            mockServer = await (0, mockServer_1.startMockServer)(18080);
        }
        catch (err) {
            console.error('Failed to start mock server:', err);
            throw err;
        }
    });
    suiteTeardown(async () => {
        if (mockServer) {
            await (0, mockServer_1.stopMockServer)(mockServer);
        }
    });
    suite('Health Check', () => {
        test('Should return healthy status', async () => {
            const response = await axios_1.default.get(`${API_URL}/health`);
            assert.strictEqual(response.status, 200);
            assert.strictEqual(response.data.status, 'ok');
        });
    });
    suite('Metrics Summary', () => {
        test('Should return metrics summary', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/metrics/summary`);
            assert.strictEqual(response.status, 200);
            assert.ok('success_rate' in response.data);
            assert.ok('total_attempts' in response.data);
            assert.ok('recent_events' in response.data);
        });
        test('Success rate should be a number between 0 and 100', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/metrics/summary`);
            const rate = response.data.success_rate;
            assert.ok(typeof rate === 'number');
            assert.ok(rate >= 0 && rate <= 100);
        });
    });
    suite('Queue Status', () => {
        test('Should return queue status', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/queue/status`);
            assert.strictEqual(response.status, 200);
            assert.ok('size' in response.data);
            assert.ok('pending' in response.data);
            assert.ok('processing' in response.data);
        });
        test('Queue counts should be non-negative', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/queue/status`);
            assert.ok(response.data.size >= 0);
            assert.ok(response.data.pending >= 0);
            assert.ok(response.data.processing >= 0);
        });
    });
    suite('Pending Fixes', () => {
        test('Should return pending fixes array', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/queue/pending`);
            assert.strictEqual(response.status, 200);
            assert.ok(Array.isArray(response.data));
        });
        test('Pending fixes should have required fields', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/queue/pending`);
            for (const fix of response.data) {
                assert.ok('id' in fix, 'Fix should have id');
                assert.ok('file_path' in fix, 'Fix should have file_path');
                assert.ok('severity' in fix, 'Fix should have severity');
                assert.ok('violation_type' in fix, 'Fix should have violation_type');
                assert.ok('status' in fix, 'Fix should have status');
            }
        });
    });
    suite('Recent Events', () => {
        test('Should return recent events', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/events/recent?limit=10`);
            assert.strictEqual(response.status, 200);
            assert.ok(Array.isArray(response.data));
        });
        test('Events should have required fields', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/events/recent?limit=10`);
            for (const event of response.data) {
                assert.ok('timestamp' in event, 'Event should have timestamp');
                assert.ok('file_path' in event, 'Event should have file_path');
                assert.ok('severity' in event, 'Event should have severity');
                assert.ok('success' in event, 'Event should have success');
            }
        });
        test('Should respect limit parameter', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/events/recent?limit=2`);
            assert.ok(response.data.length <= 2);
        });
    });
    suite('Fix Actions', () => {
        test('Should accept fix request', async () => {
            const response = await axios_1.default.post(`${API_URL}/api/fix`, {
                file: '/test/file.py'
            });
            assert.strictEqual(response.status, 200);
            assert.ok(response.data.success);
        });
        test('Should accept approve request', async () => {
            const response = await axios_1.default.post(`${API_URL}/api/fix/test-id/approve`);
            assert.strictEqual(response.status, 200);
            assert.ok(response.data.success);
        });
        test('Should accept reject request', async () => {
            const response = await axios_1.default.post(`${API_URL}/api/fix/test-id/reject`);
            assert.strictEqual(response.status, 200);
            assert.ok(response.data.success);
        });
    });
    suite('Toggle', () => {
        test('Should toggle autofix', async () => {
            const response = await axios_1.default.post(`${API_URL}/api/toggle`);
            assert.strictEqual(response.status, 200);
            assert.ok('enabled' in response.data);
        });
    });
    suite('Learning Stats', () => {
        test('Should return learning stats', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/learning/stats`);
            assert.strictEqual(response.status, 200);
            assert.ok('templates' in response.data);
        });
    });
    suite('Metrics Breakdown', () => {
        test('Should return metrics by severity', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/metrics/by_severity`);
            assert.strictEqual(response.status, 200);
            assert.ok(typeof response.data === 'object');
        });
        test('Should return metrics by model', async () => {
            const response = await axios_1.default.get(`${API_URL}/api/metrics/by_model`);
            assert.strictEqual(response.status, 200);
            assert.ok(typeof response.data === 'object');
        });
    });
    suite('Error Handling', () => {
        test('Should return 404 for unknown endpoints', async () => {
            try {
                await axios_1.default.get(`${API_URL}/api/unknown`);
                assert.fail('Should have thrown');
            }
            catch (error) {
                assert.strictEqual(error.response.status, 404);
            }
        });
    });
});
//# sourceMappingURL=api.test.js.map