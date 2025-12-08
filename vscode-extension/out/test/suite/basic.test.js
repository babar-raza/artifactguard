"use strict";
/**
 * Basic sanity tests to verify test infrastructure works.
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
const fs = __importStar(require("fs"));
// Write output to a file so we can see what's happening
// Use an absolute path that we know works
const logFile = 'C:/Users/prora/OneDrive/Documents/GitHub/artifactguard/vscode-extension/test-output.log';
function log(message) {
    const timestamp = new Date().toISOString();
    const line = `[${timestamp}] ${message}\n`;
    fs.appendFileSync(logFile, line);
    console.log(message);
}
suite('Basic Sanity Tests', () => {
    suiteSetup(() => {
        // Clear log file
        fs.writeFileSync(logFile, '=== Test Started ===\n');
        log('Basic Sanity Tests - suiteSetup');
    });
    test('Test 1: Assert true', () => {
        log('Running Test 1: Assert true');
        assert.ok(true, 'true should be truthy');
        log('Test 1 passed');
    });
    test('Test 2: VSCode API available', () => {
        log('Running Test 2: VSCode API available');
        assert.ok(vscode, 'vscode should be defined');
        assert.ok(vscode.workspace, 'vscode.workspace should be defined');
        log('Test 2 passed');
    });
    test('Test 3: Get extensions', () => {
        log('Running Test 3: Get extensions');
        const exts = vscode.extensions.all;
        log(`Found ${exts.length} extensions`);
        assert.ok(exts.length >= 0, 'Should have extensions array');
        log('Test 3 passed');
    });
    suiteTeardown(() => {
        log('Basic Sanity Tests - suiteTeardown');
        log('=== Test Completed ===');
    });
});
//# sourceMappingURL=basic.test.js.map