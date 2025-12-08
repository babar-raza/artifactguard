/**
 * Test runner for VSCode extension E2E tests.
 *
 * This script downloads and launches a VSCode instance,
 * then runs the test suite inside it.
 */

import * as path from 'path';
import * as fs from 'fs';
import { runTests, downloadAndUnzipVSCode } from '@vscode/test-electron';

async function main() {
    try {
        // The folder containing the Extension Manifest package.json
        const extensionDevelopmentPath = path.resolve(__dirname, '../../');

        // The path to the extension test script
        const extensionTestsPath = path.resolve(__dirname, './suite/index');

        // Path to a workspace for testing
        const testWorkspacePath = path.resolve(__dirname, '../../test-workspace');

        // Create test workspace if it doesn't exist
        if (!fs.existsSync(testWorkspacePath)) {
            fs.mkdirSync(testWorkspacePath, { recursive: true });
            console.log('Created test workspace:', testWorkspacePath);
        }

        console.log('Extension Development Path:', extensionDevelopmentPath);
        console.log('Extension Tests Path:', extensionTestsPath);
        console.log('Test Workspace Path:', testWorkspacePath);

        // Use a specific stable version to avoid compatibility issues
        const vscodeVersion = '1.85.0';
        console.log('Using VSCode version:', vscodeVersion);

        // Download VSCode first to verify it works
        const vscodeExecutablePath = await downloadAndUnzipVSCode(vscodeVersion);
        console.log('VSCode executable path:', vscodeExecutablePath);

        // Download VS Code, unzip it and run the integration tests
        // Note: We do NOT use --disable-extensions as that would prevent our extension from loading
        await runTests({
            vscodeExecutablePath,
            extensionDevelopmentPath,
            extensionTestsPath,
            launchArgs: [
                testWorkspacePath,         // Open test workspace
                '--disable-gpu',           // Helps with CI environments
                '--disable-workspace-trust' // Skip workspace trust dialog
            ]
        });

        console.log('Tests completed successfully!');
    } catch (err) {
        console.error('Failed to run tests:', err);
        process.exit(1);
    }
}

main();
