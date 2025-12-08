"use strict";
/**
 * Standalone API Test Runner
 *
 * Tests the extension's API client against the REAL backend server.
 * Run with: npm run test:api
 *
 * Prerequisites:
 * 1. Start the ArtifactGuard backend: python -m src.cli daemon --port 8080
 * 2. Run: npm run compile && npm run test:api
 */
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const axios_1 = __importDefault(require("axios"));
const API_URL = process.env.AUTOFIX_API_URL || 'http://localhost:8080';
const results = [];
async function runTest(name, testFn) {
    const start = Date.now();
    try {
        await testFn();
        results.push({
            name,
            passed: true,
            duration: Date.now() - start
        });
        console.log(`  \x1b[32m✓\x1b[0m ${name} (${Date.now() - start}ms)`);
    }
    catch (error) {
        results.push({
            name,
            passed: false,
            error: error.message,
            duration: Date.now() - start
        });
        console.log(`  \x1b[31m✗\x1b[0m ${name}`);
        console.log(`    \x1b[31m${error.message}\x1b[0m`);
    }
}
function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}
async function main() {
    console.log('\n\x1b[1mAutoFix API Integration Tests\x1b[0m');
    console.log(`Testing against: ${API_URL}\n`);
    // Check if server is running
    console.log('\x1b[1mConnectivity\x1b[0m');
    try {
        await axios_1.default.get(`${API_URL}/health`, { timeout: 5000 });
        console.log(`  \x1b[32m✓\x1b[0m Server is reachable\n`);
    }
    catch (error) {
        console.log(`  \x1b[31m✗\x1b[0m Server is not reachable at ${API_URL}`);
        console.log(`\n\x1b[33mMake sure the backend is running:\x1b[0m`);
        console.log(`  cd .. && python -m src.cli daemon --port 8080\n`);
        process.exit(1);
    }
    // Health Check Tests
    console.log('\x1b[1mHealth Check\x1b[0m');
    await runTest('GET /health returns 200', async () => {
        const response = await axios_1.default.get(`${API_URL}/health`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
    });
    // Metrics Tests
    console.log('\n\x1b[1mMetrics API\x1b[0m');
    await runTest('GET /api/metrics/summary returns valid data', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/metrics/summary`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert('success_rate' in response.data, 'Missing success_rate');
        assert('total_attempts' in response.data, 'Missing total_attempts');
    });
    await runTest('GET /api/metrics/by_severity returns breakdown', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/metrics/by_severity`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert(typeof response.data === 'object', 'Expected object');
    });
    await runTest('GET /api/metrics/by_model returns breakdown', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/metrics/by_model`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert(typeof response.data === 'object', 'Expected object');
    });
    // Queue Tests
    console.log('\n\x1b[1mQueue API\x1b[0m');
    await runTest('GET /api/queue/status returns valid data', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/queue/status`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert('size' in response.data || 'pending' in response.data, 'Missing queue info');
    });
    await runTest('GET /api/queue/pending returns array', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/queue/pending`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert(Array.isArray(response.data), 'Expected array');
    });
    // Events Tests
    console.log('\n\x1b[1mEvents API\x1b[0m');
    await runTest('GET /api/events/recent returns array', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/events/recent?limit=10`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert(Array.isArray(response.data), 'Expected array');
    });
    await runTest('GET /api/events/recent respects limit', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/events/recent?limit=5`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        assert(response.data.length <= 5, `Expected max 5, got ${response.data.length}`);
    });
    // Learning Stats
    console.log('\n\x1b[1mLearning API\x1b[0m');
    await runTest('GET /api/learning/stats returns data', async () => {
        const response = await axios_1.default.get(`${API_URL}/api/learning/stats`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
    });
    // Toggle Test (careful - this changes state)
    console.log('\n\x1b[1mToggle API\x1b[0m');
    await runTest('POST /api/toggle executes without error', async () => {
        const response = await axios_1.default.post(`${API_URL}/api/toggle`);
        assert(response.status === 200, `Expected 200, got ${response.status}`);
        // Toggle back
        await axios_1.default.post(`${API_URL}/api/toggle`);
    });
    // Fix Request Test
    console.log('\n\x1b[1mFix Request API\x1b[0m');
    await runTest('POST /api/fix accepts request', async () => {
        try {
            const response = await axios_1.default.post(`${API_URL}/api/fix`, {
                file: '/nonexistent/test.py'
            });
            // Either succeeds or returns structured error
            assert(response.status === 200 || response.status === 400, 'Unexpected status');
        }
        catch (error) {
            // 400/404 is acceptable for non-existent file
            if (error.response) {
                assert(error.response.status === 400 || error.response.status === 404, `Unexpected error status: ${error.response.status}`);
            }
            else {
                throw error;
            }
        }
    });
    // Summary
    console.log('\n\x1b[1m' + '='.repeat(50) + '\x1b[0m');
    const passed = results.filter(r => r.passed).length;
    const failed = results.filter(r => !r.passed).length;
    const total = results.length;
    if (failed === 0) {
        console.log(`\x1b[32m✓ All ${total} tests passed\x1b[0m\n`);
    }
    else {
        console.log(`\x1b[31m✗ ${failed}/${total} tests failed\x1b[0m`);
        console.log(`\x1b[32m✓ ${passed}/${total} tests passed\x1b[0m\n`);
        console.log('\x1b[1mFailed Tests:\x1b[0m');
        for (const result of results.filter(r => !r.passed)) {
            console.log(`  - ${result.name}: ${result.error}`);
        }
        console.log('');
        process.exit(1);
    }
}
main().catch(err => {
    console.error('Test runner error:', err);
    process.exit(1);
});
//# sourceMappingURL=apiTest.js.map