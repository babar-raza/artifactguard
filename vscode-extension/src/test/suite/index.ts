/**
 * Test suite index for Mocha test runner.
 *
 * Configures Mocha and loads all test files.
 */

import * as path from 'path';
import Mocha from 'mocha';
import { glob } from 'glob';

export async function run(): Promise<void> {
    console.log('===== Test Suite Starting =====');

    // Create the mocha test
    const mocha = new Mocha({
        ui: 'tdd',      // Use TDD style (suite/test) to match VSCode extension test conventions
        color: true,
        timeout: 60000, // 60 seconds timeout for E2E tests
        slow: 10000,    // Mark tests as slow if > 10 seconds
        reporter: 'spec' // Use spec reporter for better output
    });

    const testsRoot = path.resolve(__dirname, '.');
    console.log('Tests root:', testsRoot);

    try {
        // Find all test files
        const files = await glob('**/**.test.js', { cwd: testsRoot });
        console.log('Found test files:', files);

        // Add files to the test suite
        files.forEach((f: string) => {
            console.log('Adding test file:', f);
            mocha.addFile(path.resolve(testsRoot, f));
        });

        // Run the mocha test
        return new Promise<void>((resolve, reject) => {
            console.log('Running mocha tests...');
            mocha.run((failures: number) => {
                console.log(`===== Tests completed with ${failures} failures =====`);
                if (failures > 0) {
                    reject(new Error(`${failures} tests failed.`));
                } else {
                    resolve();
                }
            });
        });
    } catch (err) {
        console.error('Error loading test files:', err);
        throw err;
    }
}
